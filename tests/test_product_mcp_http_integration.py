"""MCP -> existing FastAPI routes; isolated native stores, no paid providers."""
import io
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from services.alchemy_codex_local_adapter.product_tools import API, ProductTools, ProductToolError, _compact


class NativeOpener:
    def __init__(self, client):
        self.client, self.calls = client, []

    def open(self, request, timeout):
        self.calls.append(request)
        url = urlsplit(request.full_url)
        response = self.client.request(request.method, url.path + ("?" + url.query if url.query else ""),
            content=request.data, headers=dict(request.header_items()), follow_redirects=False)
        if response.status_code >= 300:
            raise HTTPError(request.full_url, response.status_code, "HTTP error", response.headers, io.BytesIO(response.content))
        return io.BytesIO(response.content)


@pytest.fixture
def native(tmp_path, monkeypatch):
    for key, folder in [("ALCHEMY_V3_JOB_DIR", "jobs"), ("ALCHEMY_V3_PROJECT_DIR", "projects"),
                        ("ALCHEMY_V3_OUTPUT_DIR", "outputs"), ("ALCHEMY_V3_UPLOAD_DIR", "uploads")]:
        monkeypatch.setenv(key, str(tmp_path / folder))
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    import app.main as main
    from app.config import settings
    from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import _service
    from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
    from alchemy_creative_agent_3_0.tests.test_v3_product_api_minimal_ux import _install_local_pixel_review_fixture
    service = _service(tmp_path)
    _install_local_pixel_review_fixture(service, tmp_path)
    handlers = V3ProductRouteHandlers(service=service)
    monkeypatch.setattr(main, "v3_route_handlers", handlers)
    monkeypatch.setattr(main, "v3_output_store", service.output_store)
    monkeypatch.setattr(settings, "veyra_auth_enabled", True)
    monkeypatch.setattr(settings, "veyra_internal_token", "test-only-session-secret")
    monkeypatch.setattr(settings, "veyra_sub2api_base_url", "https://sub2api.test.invalid")
    def verify(token):
        if token not in {"session-a", "session-b"}:
            raise HTTPException(401, detail={"code": "session_invalid"})
        return 101 if token == "session-a" else 202
    monkeypatch.setattr(main, "verify_session_token", verify)
    async def load_test_account(user_id):
        return SimpleNamespace(user_id=user_id, role="member", status="active")
    monkeypatch.setattr(main, "_veyra_account", load_test_account)
    pending = []
    # Queue boundary is observed, never dispatched to a real worker/provider.
    monkeypatch.setattr(main, "_start_v3_project_planning_background", lambda *args: pending.append(args) or True)
    http = TestClient(main.app)
    opener = NativeOpener(http)
    return SimpleNamespace(main=main, service=service, handlers=handlers, http=http, opener=opener,
        tools=ProductTools("https://testserver", "session-a", opener=opener), pending=pending, tmp=tmp_path)


def test_v1_mcp_upload_compatibility_uses_the_same_owner_guard(native, monkeypatch):
    import app.main as main
    from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools

    ref = native.tmp / "source.png"
    Image.new("RGB", (32, 32), (80, 110, 140)).save(ref)
    monkeypatch.setattr(main, "create_asset_upload", lambda *a, **kw: {"asset_id": "asset_file"})
    monkeypatch.setattr(main, "get_asset", lambda key: SimpleNamespace(id=key, veyra_user_id=101))
    monkeypatch.setattr(main, "_asset_owner_id", lambda key: 101)
    monkeypatch.setattr(main, "store_asset_content", lambda key, body: SimpleNamespace(id=key, status="stored"))
    monkeypatch.setattr(main, "complete_asset_upload", lambda key: {"id": key, "status": "ready"})
    client = VersionedTools("https://testserver", "session-a", opener=native.opener)
    item = client.call("alchemy_v1_upload_asset", {"file_path": str(ref), "user_confirmed_rights": True})
    assert item["status"] == "ready" and item["asset_id"] == "asset_file"
    for prefix in ("/v1/assets/", "/v1/assets/upload-url/"):
        for method, tail, data in (("PUT", "content", {"content_base64":"eA=="}), ("POST", "complete", {})):
            url = prefix + "asset_file/" + tail
            for token, code in [("session-b", 403), ("session-a", 200)]:
                assert native.http.request(method, url, headers={"Authorization": f"Bearer {token}"}, json=data).status_code == code
    assert not native.pending


def test_old_generation_names_accept_explicit_keys_and_never_wake_on_lookup(native, monkeypatch):
    from uuid import uuid4
    parent_key, key = str(uuid4()), str(uuid4())
    project = native.tools.call("alchemy_create_project", {"user_goal":"Fixture", "selection_id":parent_key})
    project_id = project["project"]["project_id"]
    assert native.tools.call("alchemy_get_generation", {"selection_id":parent_key})["project_id"] == project_id
    args = {"project_id":project_id, "user_input":"Poster", "selection_id":key}
    created = native.tools.call("alchemy_create_generation", args)
    operation = created["metadata"]["current_operation"]["operation_id"]
    assert native.opener.calls[-1].get_header("Idempotency-key") == key
    assert native.tools.call("alchemy_create_generation", args)["metadata"]["current_operation"]["operation_id"] == operation
    assert len(native.pending) == 1
    monkeypatch.setattr(native.main, "_read_full_v3_project", lambda *a: pytest.fail("active full read"))
    start = len(native.opener.calls)
    other = ProductTools("https://testserver", "session-a", opener=native.opener)
    found = other.call("alchemy_get_generation", {"project_id":project_id, "selection_id":key})
    assert found["operation_id"] == operation and found["project_id"] == project_id
    other.call("alchemy_get_generation", {"project_id":project_id})
    assert all(req.method == "GET" for req in native.opener.calls[start:])
    assert len(native.pending) == 1


def test_v3_compact_view_is_passive_and_preserves_settlement_and_failures(native, monkeypatch):
    from alchemy_settlement import with_settlement
    import json
    async def owner(*a):
        return 101
    monkeypatch.setattr(native.main, "_require_v3_job_read_visible", owner)
    monkeypatch.setattr(native.handlers, "get_job", lambda *a: pytest.fail("active read"))
    monkeypatch.setattr(native.main, "_recover_v3_planned_auto_generation", lambda *a: pytest.fail("activation"))
    query = API + "/jobs/job_a"
    data = {"job_id":"job_a", "status":"planned", "metadata":{
        "project_id":"p", "operation_id":"op", "delivery_settling":True,
        "image_billing":{"status":"pending", "resume_required":True, "private_balance":123},
        "generation_lifecycle_failure":{"owner":"v3_product_api_runtime", "failure_code":"source_image_required",
            "status":"blocked", "failure_family":"capability_activation","provider_request_started":False},
        "post_generation_review":{"quality_assessment":"pass"}, "internal_plan":"z"*775827},
        "asset_series":[{"asset_id":"a", "output_id":"o", "download_url":API + "/outputs/o/download"}]}
    monkeypatch.setattr(native.handlers, "read_job_status", lambda j:data)
    full = native.http.get(query+"?read_only=true").json()
    assert full == data
    for suffix in ("?read_only=true&view=compact", "?view=compact"):
        view = native.http.get(query+suffix).json()
        assert len(json.dumps(view)) < 2048 and "private_balance" not in str(view)
        assert view["metadata"]["delivery_settling"] is True
        assert view["metadata"]["generation_lifecycle_failure"]["owner"] == "v3_product_api_runtime"
        assert with_settlement("v3", view, _compact(view)) == with_settlement("v3", full, _compact(full))
    assert not native.pending


def test_v3_upload_role_contract_matches_store_and_developer_errors(native):
    from alchemy_creative_agent_3_0.app.product_api.assets import _ROLE_ALIASES
    from alchemy_creative_agent_3_0.app.product_api.contracts import V3AssetUploadCreateRequest
    from services.alchemy_codex_local_adapter.product_tools import PRODUCT_TOOL_SCHEMAS
    tool = next(t for t in PRODUCT_TOOL_SCHEMAS if t["name"] == "alchemy_upload_asset")
    roles = tool["inputSchema"]["properties"]["role"]["enum"]
    assert set(roles) == set(_ROLE_ALIASES)
    assert set(V3AssetUploadCreateRequest.model_json_schema()["properties"]["role"]["enum"]) == {*roles, None}
    assert {"subject_reference", "portrait_identity", "nonhuman_subject_identity", "unknown_reference"} <= set(roles)
    assert all(a.value in roles for a in _ROLE_ALIASES.values())
    response = native.http.post(API + "/uploads", headers={"Authorization": "Bearer session-a"},
        json={"filename": "source.png", "mime_type": "image/png", "size_bytes": 123, "role": "general"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "v3_upload_role_invalid"
    assert not native.pending


def test_native_upload_project_and_planning_roundtrip(native):
    path = native.tmp / "reference.png"
    Image.new("RGB", (32, 32), (80, 110, 140)).save(path)
    asset = native.tools.call("alchemy_upload_asset", {"file_path": str(path), "role": "product_reference"})
    assert asset["status"] == "ready"
    assert native.service.get_uploaded_asset(asset["asset_id"]).veyra_user_id == 101
    created = native.tools.call("alchemy_create_project", {"user_goal": "Clean silver product photo", "uploaded_asset_ids": [asset["asset_id"]]})
    project_id = created["project"]["project_id"]
    assert native.handlers.project_service.project_store.get_project(project_id).metadata["veyra_user_id"] == 101
    response = native.tools.call("alchemy_create_generation", {"project_id": project_id,
        "user_input": "Clean product photo, no people.", "uploaded_asset_ids": [asset["asset_id"]], "requested_image_count": 1})
    assert response["status"] == "planning" and response["job_id"] == ""
    operation_id = response["metadata"]["current_operation"]["operation_id"]
    assert operation_id
    assert len(native.pending) == 1
    args = native.pending[0]
    assert args[0] == project_id and args[1] == operation_id
    assert args[2]["metadata"]["veyra_user_id"] == 101
    assert args[3]["metadata"]["veyra_user_id"] == 101
    assert args[3]["quality_mode"] == "standard"
    status = native.tools.call("alchemy_get_generation", {"project_id": project_id})
    raw = native.http.get(API + f"/projects/{project_id}", headers={"Authorization": "Bearer session-a"}).json()
    assert status == {**_compact(raw), "project_id": project_id}
    assert operation_id in json.dumps(status)
    assert not any(req.full_url.endswith("/generate") for req in native.opener.calls)
    assert len(native.pending) == 1


@pytest.mark.parametrize("token,expected", [("session-b", 404), ("expired", 401)])
def test_native_account_checks_reject_other_owner_and_expired_session(native, token, expected):
    project = native.tools.call("alchemy_create_project", {"user_goal": "Owned project"})["project"]
    other = ProductTools("https://testserver", token, opener=native.opener)
    with pytest.raises(ProductToolError) as error:
        other.call("alchemy_get_generation", {"project_id": project["project_id"]})
    assert error.value.http_status == expected
    with pytest.raises(ProductToolError) as error:
        other.call("alchemy_create_generation", {"project_id": project["project_id"], "user_input": "No access"})
    assert error.value.http_status == expected
    assert not native.pending


def test_native_upload_foreign_reference_is_denied_before_task_start(native):
    path = native.tmp / "source.png"
    Image.new("RGB", (32, 32)).save(path)
    source = native.tools.call("alchemy_upload_asset", {"file_path": str(path)})
    other = ProductTools("https://testserver", "session-b", opener=native.opener)
    with pytest.raises(ProductToolError) as error:
        other.call("alchemy_create_project", {"user_goal": "foreign reference", "uploaded_asset_ids": [source["asset_id"]]})
    assert error.value.http_status == 404
    assert not native.pending


def test_list_and_selection_keep_native_review_facts_and_exact_binding(native, monkeypatch):
    project_id = native.tools.call("alchemy_create_project", {"user_goal": "Owned project"})["project"]["project_id"]
    rows = {"items": [{"project_id": project_id, "job_id": "job1", "output_id": "good",
        "download_url": API + "/outputs/good/download", "metadata": {"public_delivery_state": "ready"}}],
        "review_items": [{"project_id": project_id, "job_id": "job1", "output_id": "held",
            "metadata": {"review_status": "manual_review", "quality_failure": False}}],
        "project_output_counts": {project_id: 1}, "project_review_counts": {project_id: 1}}
    calls = []
    def list_outputs(_limit, owner, _compact, scoped_project, _surface, _project_ids):
        assert owner == 101 and scoped_project == project_id
        return rows
    monkeypatch.setattr(native.handlers, "get_project_outputs", list_outputs)
    listed = native.tools.call("alchemy_list_outputs", {"project_id": project_id})
    assert listed["items"] == rows["items"]
    assert listed["review_items"] == rows["review_items"]
    def select(p, j, payload):
        calls.append((p, j, payload))
        return {"job_id": j, "status": "generated", "metadata": {"selection_held": True, "hold_reason": "output_unavailable"}}
    monkeypatch.setattr(native.handlers, "post_project_job_select", select)
    selection = {"project_id": project_id, "job_id": "job1", "selected_output_ids": ["held"]}
    # A list projection alone cannot authorize a write to the underlying Job.
    with pytest.raises(ProductToolError, match="v3_resource_not_found"):
        native.tools.call("alchemy_select_outputs", selection)
    assert not calls
    projects = native.handlers.project_service.project_store
    project = projects.get_project(project_id)
    project.job_ids.append("job1")
    projects.save_project(project)
    record = SimpleNamespace(job_id="job1", request=SimpleNamespace(
        metadata={"project_id": project_id, "veyra_user_id": 101}))
    monkeypatch.setattr(native.service, "get_job_record", lambda jid: record if jid == "job1" else None)
    selected = native.tools.call("alchemy_select_outputs", selection)
    assert selected["metadata"]["selection_held"] is True
    assert calls == [(project_id, "job1", {"selected_output_ids": ["held"]})]
    assert not native.pending


def test_write_transport_uses_same_web_request_and_never_touches_billing_in_adapter(native):
    project_id = native.tools.call("alchemy_create_project", {"user_goal": "Billing route parity"})["project"]["project_id"]
    args = {"project_id": project_id, "user_input": "Exact instruction", "quality_mode": "strict",
            "requested_image_count": 2, "requested_image_size": "1024x1024"}
    native.tools.call("alchemy_create_generation", args)
    request = native.opener.calls[-1]
    assert request.method == "POST" and request.full_url.endswith(f"/projects/{project_id}/jobs")
    assert json.loads(request.data)["auto_generate"]["quality_mode"] == "strict"
    assert len(native.pending) == 1
    assert native.pending[0][3]["metadata"]["veyra_user_id"] == 101
    # The backend owns billing; this observes the identical dispatch boundary,
    # not a claim of a live balance debit or settlement test.
    import services.alchemy_codex_local_adapter.product_tools as module
    assert not any(term in module.__dict__ for term in ("debit_balance", "V3BalanceAdapter", "GenerationRouter"))


def test_controlled_native_job_review_outputs_and_selection_flow(native, monkeypatch):
    from alchemy_creative_agent_3_0.app.generation_router import GenerationRouter, MockGenerationProvider
    from alchemy_creative_agent_3_0.app.llm_brain.adapter import V3LLMBrainAdapter
    from alchemy_creative_agent_3_0.app.llm_brain.providers import claude_planning_operation_id
    from alchemy_creative_agent_3_0.tests.ecommerce_test_support import EcommerceRemoteBrainTestProvider
    provider = MockGenerationProvider()
    calls = []
    original_generate = provider.generate
    def generate(request):
        # A metadata-only mock cannot stand in for pixel delivery. Materialize
        # deterministic pixels in the isolated native output store, just as a
        # Provider would; the existing shared review still decides delivery.
        import base64
        calls.append(request)
        response = original_generate(request)
        pixels = io.BytesIO()
        Image.new("RGB", (32, 32), (80, 100, 130)).save(pixels, format="PNG")
        candidates = []
        for candidate in response.candidates:
            record = native.service.output_store.save_base64_output(
                job_id=request.metadata["job_id"], candidate_id=candidate.candidate_id,
                asset_id=candidate.asset_id, provider="offline_pixel_fixture", model="fixture",
                encoded_image=base64.b64encode(pixels.getvalue()).decode("ascii"),
                metadata={"project_id": request.metadata["project_id"],
                          "veyra_user_id": request.metadata["veyra_user_id"]})
            candidates.append(candidate.model_copy(update={"is_mock": False, "uri": record.download_url,
                "metadata": {**candidate.metadata, "output_id": record.output_id,
                    "download_url": record.download_url, "preview_url": record.preview_url}}))
        return response.model_copy(update={"candidates": candidates})
    monkeypatch.setattr(provider, "generate", generate)
    native.service.scenario_runtime.generation_router = GenerationRouter(provider=provider)
    native.service.scenario_runtime.llm_brain_adapter = V3LLMBrainAdapter(provider=EcommerceRemoteBrainTestProvider())
    # Execute the existing worker inline; retain its typed continuation,
    # ownership, metadata sanitation and review boundary rather than bypassing it.
    monkeypatch.setattr(native.main, "_v3_generation_executor", SimpleNamespace(
        submit=lambda function, *args: function(*args)))
    project_id = native.tools.call("alchemy_create_project", {"user_goal": "A neutral product photograph, no people"})["project"]["project_id"]
    created = native.tools.call("alchemy_create_generation", {"project_id": project_id,
        "user_input": "A neutral product photograph, no people", "requested_image_count": 1})
    operation_id = created["metadata"]["current_operation"]["operation_id"]
    planned_operations = []
    post_project_job = native.main.v3_route_handlers.post_project_job

    def observe_planning_operation(project_id, payload):
        planned_operations.append(claude_planning_operation_id.get())
        return post_project_job(project_id, payload)

    monkeypatch.setattr(native.main.v3_route_handlers, "post_project_job", observe_planning_operation)
    native.main._run_v3_project_planning_background(*native.pending.pop())
    assert planned_operations == [operation_id]
    assert claude_planning_operation_id.get() is None
    project = native.tools.call("alchemy_get_generation", {"project_id": project_id})
    job_id = project["project"]["job_ids"][-1]
    job = native.tools.call("alchemy_get_generation", {"job_id": job_id})
    assert job["status"] == "generated", job
    from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools
    workbench = VersionedTools("https://testserver", "session-a", opener=native.opener)
    count = len(calls)
    result = workbench.call("alchemy_get_workbench_run", {
        "product":"v3", "run_id":operation_id, "project_id":project_id,
    })
    assert result["terminal"] and result["job_id"] == job_id
    assert len(calls) == count
    assert all(request.method == "GET" for request in native.opener.calls[-3:])
    assert native.opener.calls[-1].full_url.endswith(f"/jobs/{job_id}/export?include_review=true")
    outputs = native.tools.call("alchemy_list_outputs", {"project_id": project_id})
    ids = [item["output_id"] for item in outputs["items"]]
    assert [item["output_id"] for item in result["outputs"] if not item["needs_review"]] == ids
    assert len(ids) == 1, {"final_delivery": job.get("metadata", {}).get("final_delivery"),
        "review": job.get("metadata", {}).get("post_generation_review"), "outputs": outputs,
        "records": [{"id": r.output_id, "owner": r.metadata.get("veyra_user_id")} for r in native.service.output_store.list_by_job(job_id)]}
    selected = native.tools.call("alchemy_select_outputs", {"project_id": project_id,
        "job_id": job_id, "selected_output_ids": ids})
    assert not selected.get("metadata", {}).get("selection_held"), selected
    assert len(calls) == 1
    before = len(calls)
    native.tools.call("alchemy_get_generation", {"job_id": job_id})
    native.tools.call("alchemy_list_outputs", {"project_id": project_id})
    assert len(calls) == before
    for item in outputs["items"]:
        response = native.http.get(item["download_url"], headers={"Authorization": "Bearer session-a"})
        assert response.status_code == 200 and response.content
    assert not any(request.full_url.endswith("/generate") for request in native.opener.calls)
