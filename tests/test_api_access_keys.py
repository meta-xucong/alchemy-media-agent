"""Real key lifecycle against original HTTP auth with isolated account fixtures."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
import io
import json
import sqlite3
import threading
import time
from types import SimpleNamespace
from urllib.error import HTTPError
import httpx
import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from app.services.api_keys import ApiKeyStore, KeyAccessError


def test_v3_api_key_allows_only_project_generation_route():
    from app.api_access import key_allows

    base = "/api/v3/creative-agent/projects/project-1/jobs/job-1"
    assert key_allows("POST", f"{base}/generate", ["v3"])
    assert not key_allows("POST", f"{base}/cancel", ["v3"])
    assert not key_allows("PUT", f"{base}/generate", ["v3"])


@pytest.fixture
def native(tmp_path, monkeypatch):
    import app.main as main
    import app.api_access as access
    from app.services.veyra_auth import VeyraAccount, VeyraAuthUnauthorized
    clock = [2000000000.0]
    store = ApiKeyStore(tmp_path / "keys.sqlite3", clock=lambda: clock[0])
    monkeypatch.setattr(access, "key_store", lambda: store)
    monkeypatch.setattr(main.settings, "veyra_auth_enabled", True)
    states = {101: "active", 202: "active", 999: "active"}
    def verify(token):
        if token not in {"session-a", "session-b", "session-admin"}:
            raise VeyraAuthUnauthorized("invalid")
        return {"session-a": 101, "session-b": 202, "session-admin": 999}[token]
    async def account(owner):
        return VeyraAccount(user_id=owner, email=f"user{owner}@example.test",
            role="admin" if owner == 999 else "user", balance=10, status=states[owner])
    monkeypatch.setattr(main, "verify_session_token", verify)
    monkeypatch.setattr(main, "load_account", account)
    calls = []
    def projects(limit, owner, cursor, view, *, project_headers=None):
        calls.append(owner)
        if view == "summary":
            assert project_headers == []
        return {"items": [], "owner": owner}
    monkeypatch.setattr(main.v3_route_handlers, "get_projects", projects)
    monkeypatch.setattr(main.v3_route_handlers.project_service.project_store, "list_project_headers", lambda: [])
    client = TestClient(main.app, base_url="https://ui.test")
    return SimpleNamespace(client=client, store=store, clock=clock, states=states, main=main, calls=calls)


def headers(token="session-a", *, write=False):
    return {"Authorization": "Bearer " + token, **({"X-Alchemy-UI": "api-access", "Origin": "https://ui.test"} if write else {})}


@pytest.mark.parametrize("product", ["v1", "v2", "v3", "lab"])
def test_balance_uses_one_live_owner_read_per_request(native, monkeypatch, product):
    key = native.store.create(101, "balance", [product])["secret"]
    calls = []
    amounts = iter([0, 7.025])

    async def account(owner):
        calls.append(owner)
        return SimpleNamespace(user_id=owner, status="active", email="private@example.test",
                               role="admin", balance=next(amounts))

    monkeypatch.setattr(native.main, "load_account", account)
    for expected in (0, 7.025):
        response = native.client.get("/api/access/balance?user_id=202", headers=headers(key))
        assert response.status_code == 200
        assert response.json() == {"balance": expected}
        assert "no-store" in response.headers["cache-control"]
    assert calls == [101, 101] and not native.calls
    assert native.client.get("/api/access/me", headers=headers(key)).status_code == 403
    assert native.client.post("/api/access/balance", headers=headers(key)).status_code == 403


def test_balance_requires_an_active_account_key(native):
    url = "/api/access/balance"
    created = native.store.create(101, "balance", ["v2"])
    secret, key_id = created["secret"], created["key"]["id"]
    grant, _ = native.store.exchange_workbench_ticket(native.store.issue_workbench_ticket(key_id))
    assert native.client.get(url).status_code == 401
    assert native.client.get(url, headers=headers("session-b")).status_code == 401
    assert native.client.get(url, headers=headers(grant)).status_code == 403
    native.states[101] = "disabled"
    assert native.client.get(url, headers=headers(secret)).status_code == 403
    native.states[101] = "active"
    native.store.revoke(key_id, owner_id=101, actor_id=101)
    assert native.client.get(url, headers=headers(secret)).status_code == 401


@pytest.mark.parametrize("invalid", [None, True, float("nan"), float("inf")])
def test_missing_balance_is_never_reported_as_zero(native, monkeypatch, invalid):
    async def account(owner):
        return SimpleNamespace(user_id=owner, status="active", balance=invalid)

    monkeypatch.setattr(native.main, "load_account", account)
    key = native.store.create(101, "balance", ["lab"])["secret"]
    res = native.client.get("/api/access/balance", headers=headers(key))
    assert res.status_code == 502
    assert res.json()["diagnostic"]["code"] == "balance_unavailable"
    assert "balance" not in res.json()


def test_native_idempotency_parameters_describe_the_supported_routes(native):
    spec = native.main.app.openapi()
    paths = spec["paths"]
    for path in ("/v1/sessions", "/api/v3/creative-agent/projects",
                 "/api/v3/creative-agent/projects/{project_id}/jobs", "/api/lab/rare-style-explorer/sessions"):
        parameters = paths[path]["post"]["parameters"]
        key = next(item for item in parameters if item["name"] == "Idempotency-Key")
        assert key["in"] == "header" and key["required"] is False
        assert "UUID v4" in key["description"]
        assert key["schema"]["format"] == "uuid"
        assert "[0-9a-fA-F]" in key["schema"]["pattern"]
    jobs = spec["components"]["schemas"]["CreateImageJobRequest"]["properties"]
    assert "same" in jobs["idempotency_key"]["description"]


def test_v1_public_image_retry_only_schedules_one_job_with_a_legacy_key(native, tmp_path, monkeypatch):
    from app.repositories.memory import MemoryRepository
    from app.services import image_service, session_service

    repository = MemoryRepository(tmp_path / "v1-retry.sqlite3")
    monkeypatch.setattr(native.main, "repository", repository)
    monkeypatch.setattr(image_service, "repository", repository)
    monkeypatch.setattr(session_service, "repository", repository)
    scheduled = []

    async def simulate_generation(job_id, *_args, **_kwargs):
        scheduled.append(job_id)

    monkeypatch.setattr(native.main, "run_submitted_image_job", simulate_generation)
    monkeypatch.setattr(image_service, "_emit_image_events", lambda _job: None)
    auth = headers(native.store.create(101, "v1-retry", ["v1"])["secret"])
    session_body = {"project_id": "v1-api-retry"}
    bad = native.client.post("/v1/sessions", headers={**auth, "Idempotency-Key": "wrong"}, json=session_body)
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "invalid_submission_id"
    assert "crypto.randomUUID()" in bad.json()["detail"]["message"]
    uuid = "12345678-1234-4123-a123-1234567890ab"
    created = native.client.post(
        "/v1/sessions", headers={**auth, "Idempotency-Key": uuid.upper()}, json=session_body,
    )
    restored = native.client.post("/v1/sessions", headers={**auth, "Idempotency-Key": uuid}, json=session_body)
    assert created.status_code == restored.status_code == 200
    assert created.json()["id"] == restored.json()["id"]
    payload = {"session_id": created.json()["id"], "prompt": "Offline retry", "idempotency_key": "legacy-order-123"}
    first = native.client.post("/v1/image/jobs", headers=auth, json=payload)
    replay = native.client.post("/v1/image/jobs", headers=auth, json=payload)
    assert first.status_code == replay.status_code == 200
    assert replay.json()["id"] == first.json()["id"]
    assert scheduled == [first.json()["id"]]


def test_workbench_grant_is_single_use_scoped_and_revocable(native, monkeypatch):
    async def v2_catalog(path, request):
        assert path in {
            "templates/page", "structured-templates/references",
            "case-thumbnails/grid/images/a/b.jpg", "case-thumbnails/preview/images/a/b.jpg",
            "case-thumbnails/grid/id/YS9iLmpwZw", "case-thumbnails/preview/id/YS9iLmpwZw",
            "structured-templates/media/0123456789abcdef/532/grid",
        }
        assert request.state.alchemy_api_user_id == 101
        assert request.state.alchemy_api_key_surfaces == ["v2"]
        assert not request.state.alchemy_api_user_is_admin
        return JSONResponse({"items": []})

    monkeypatch.setattr(native.main, "_proxy_v2_request", v2_catalog)
    key = native.store.create(101, "v2-workbench", ["v2"])
    root = "/api/access/workbench"
    assert native.client.post(root + "/open", headers=headers()).status_code == 401
    no_scope = native.store.create(101, "v3-only", ["v3"])["secret"]
    assert native.client.post(root + "/open", headers=headers(no_scope)).status_code == 200
    opened = native.client.post(root + "/open", headers=headers(key["secret"]))
    assert opened.status_code == 200 and opened.headers["cache-control"] == "no-store"
    start = opened.json()["open_path"]
    assert start.startswith("/codex-workbench#ticket=awt_") and key["secret"] not in start
    ticket = start.partition("#ticket=")[2]
    exchanged = native.client.post(root + "/exchange", json={"ticket": ticket})
    assert exchanged.status_code == 200 and exchanged.json()["surfaces"] == ["v2"]
    assert native.client.post(root + "/exchange", json={"ticket": ticket}).status_code == 401
    lease_headers = headers(exchanged.json()["access"])
    assert native.client.get("/api/v2/templates/page", headers=lease_headers).status_code == 200
    assert native.client.get("/api/v2/case-thumbnails/grid/images/a/b.jpg", headers=lease_headers).status_code == 200
    assert native.client.get("/api/v2/case-thumbnails/preview/images/a/b.jpg", headers=lease_headers).status_code == 200
    alias = "/api/v2/case-thumbnails/grid/id/YS9iLmpwZw"
    assert native.client.get(alias, headers=lease_headers).status_code == 200
    assert native.client.get(alias.replace("grid", "preview"), headers=lease_headers).status_code == 200
    assert native.client.get(alias.replace("grid", "original"), headers=lease_headers).status_code == 403
    assert native.client.get(alias + "/extra", headers=lease_headers).status_code == 403
    assert native.client.post(alias, headers=lease_headers, json={}).status_code == 403
    assert native.client.get("/api/v2/structured-templates/references", headers=lease_headers).status_code == 200
    assert native.client.post("/api/v2/structured-templates/references", headers=lease_headers, json={}).status_code == 403
    gallery_grid = "/api/v2/structured-templates/media/0123456789abcdef/532/grid"
    assert native.client.get(gallery_grid, headers=lease_headers).status_code == 200
    assert native.client.get(gallery_grid, headers=headers(no_scope)).status_code == 403
    assert native.client.post(gallery_grid, headers=lease_headers, json={}).status_code == 403
    assert native.client.get("/api/lab/rare-style-explorer/styles", headers=lease_headers).status_code == 403
    assert native.client.post("/api/lab/rare-style-explorer/styles/search", headers=lease_headers, json={"query_text": "chrome"}).status_code == 403
    assert native.client.get("/api/v3/creative-agent/workbench-projects", headers=lease_headers).status_code == 403
    assert native.client.post("/api/v2/creative/runs/async", headers=lease_headers, json={}).status_code == 403
    assert native.client.post("/api/lab/rare-style-explorer/sessions", headers=lease_headers, json={}).status_code == 403
    assert native.client.get("/api/v2/image/history", headers=lease_headers).status_code == 403
    native.store.revoke(key["key"]["id"], owner_id=101, actor_id=101)
    assert native.client.get("/api/v2/templates/page", headers=lease_headers).status_code == 401


def test_workbench_lab_grant_searches_styles_without_generation_access(native, monkeypatch):
    async def match_styles(body, presets):
        assert body.query_text == "chrome"
        assert body.family_filter == "material"
        return {"styles": [], "source": "local"}

    monkeypatch.setattr(native.main, "search_lab_styles", match_styles)
    bearer = headers(native.store.create(101, "lab-workbench", ["lab"])["secret"])
    root = "/api/access/workbench"
    ticket = native.client.post(root + "/open", headers=bearer).json()["open_path"].partition("#ticket=")[2]
    lease = native.client.post(root + "/exchange", json={"ticket": ticket}).json()
    path = "/api/lab/rare-style-explorer"
    access = headers(lease["access"])
    results = native.client.post(path + "/styles/search", headers=access, json={"query_text": "chrome", "family_filter": "material"})
    assert results.json() == {"styles": [], "source": "local"}
    assert native.client.post(path + "/sessions", headers=access, json={"idea": "chrome"}).status_code == 403


def test_workbench_v3_project_picker_reads_title_and_saved_controls_without_private_fields(native, monkeypatch):
    def projects(limit, owner, cursor, view):
        assert (limit, owner, cursor, view) == (24, 101, None, "summary")
        return {"projects": [
            {"project_id": "project_basic", "title": "Basic", "primary_template_id": "general_template", "goal": "private",
             "generation_preferences": {"general": {"requested_image_count": 3, "requested_image_size": "1024x1536",
                                                    "variation_mode": "creative_exploration", "private_field": "hidden"}}},
            {"project_id": "project_photo", "title": "Photo", "primary_template_id": "photographer_template"},
        ]}

    monkeypatch.setattr(native.main.v3_route_handlers, "get_projects", projects)
    key = native.store.create(101, "v3-workbench", ["v3"])
    root = "/api/access/workbench"
    start = native.client.post(root + "/open", headers=headers(key["secret"])).json()["open_path"]
    lease = native.client.post(root + "/exchange", json={"ticket": start.split("#ticket=")[1]}).json()
    assert lease["surfaces"] == ["v3"]
    scope = headers(lease["access"])
    base = "/api/v3/creative-agent"
    result = native.client.get(base + "/workbench-projects", headers=scope)
    assert result.json() == {"projects": [{"id": "project_basic", "title": "Basic", "generation_preferences": {
        "requested_image_count": 3, "requested_image_size": "1024x1536", "variation_mode": "creative_exploration",
    }}]}
    assert result.headers["cache-control"] == "private, no-store"
    assert native.client.get(base + "/projects", headers=scope).status_code == 403
    assert native.client.get(base + "/projects/project_basic/planning-operations/operation", headers=scope).status_code == 403
    assert native.client.post(base + "/projects", headers=scope, json={}).status_code == 403


def test_workbench_v3_http_replays_the_original_operation_after_terminal(native, monkeypatch):
    from alchemy_creative_agent_3_0.app.project_mode import InMemoryProjectStore
    from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
    from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService

    product = V3ProductApiService()
    handlers = V3ProductRouteHandlers(service=product, project_store=InMemoryProjectStore())
    monkeypatch.setattr(native.main, "v3_route_handlers", handlers)
    scheduled = []
    monkeypatch.setattr(native.main, "_start_v3_project_planning_background", lambda *args: not scheduled.append(args))
    key = native.store.create(101, "v3-workbench", ["v3"])["secret"]
    owner = {**headers(key), "Idempotency-Key": "12345678-1234-4123-a123-1234567890ab"}
    base = "/api/v3/creative-agent/projects"
    request = {"user_goal": "A blue poster"}
    invalid = native.client.post(base, headers={**owner, "Idempotency-Key": "invalid"}, json=request)
    assert invalid.status_code == 422 and invalid.json()["detail"]["code"] == "invalid_submission_id"
    assert "crypto.randomUUID()" in invalid.json()["detail"]["message"]
    upper_owner = {**owner, "Idempotency-Key": owner["Idempotency-Key"].upper()}
    first = native.client.post(base, headers=upper_owner, json=request)
    assert first.status_code == 200
    project_id = first.json()["project"]["project_id"]
    assert native.client.post(base, headers=owner, json=request).json()["project"]["project_id"] == project_id
    path = f"{base}/{project_id}/jobs"
    owner = {**owner, "Idempotency-Key": "12345678-1234-4123-a123-1234567890cd"}
    request = {"user_input": "A blue poster", "auto_generate": {"metadata": {"require_real_images": True}}}
    invalid_job = native.client.post(path, headers={**owner, "Idempotency-Key": "invalid"}, json=request)
    assert invalid_job.status_code == 422 and invalid_job.json()["detail"]["code"] == "invalid_submission_id"
    assert scheduled == []
    upper_owner = {**owner, "Idempotency-Key": owner["Idempotency-Key"].upper()}
    opened = native.client.post(path, headers=upper_owner, json=request)
    assert opened.status_code == 200
    operation = opened.json()["metadata"]["current_operation"]["operation_id"]
    from alchemy_creative_agent_3_0.app.project_mode.service import _DOC277_PRIVATE_PLANNING_NAMESPACE
    private = handlers.project_service.project_store.list_private_records(project_id, _DOC277_PRIVATE_PLANNING_NAMESPACE)
    assert private[0]["submission_keyed"] is True and "submission_keyed" not in opened.text
    assert native.client.post(path, headers=owner, json=request).json()["metadata"]["current_operation"]["operation_id"] == operation
    handlers.project_service.fail_project_planning_operation(project_id, operation, failure_code="test_failure")
    terminal = native.client.post(path, headers=owner, json=request)
    assert terminal.json()["metadata"]["current_operation"]["terminal"] is True
    assert len(scheduled) == 1
    assert native.client.get(f"{base}/{project_id}/planning-operations/{operation}", headers=owner).json()["terminal"] is True
    unkeyed = native.client.post(path, headers=headers(key), json=request)
    assert unkeyed.status_code == 200 and "submission_keyed" not in unkeyed.text
    private = handlers.project_service.project_store.list_private_records(project_id, _DOC277_PRIVATE_PLANNING_NAMESPACE)
    assert private[-1]["submission_keyed"] is False


def test_v3_legacy_sync_planning_does_not_parse_unused_idempotency_header(native, monkeypatch):
    called = []
    monkeypatch.setattr(native.main, "_require_v3_project_visible", lambda *_: 101)

    def plan(project_id, payload):
        called.append((project_id, payload["user_input"]))
        return {"job_id": "sync_job"}

    monkeypatch.setattr(native.main.v3_route_handlers, "post_project_job", plan)
    auth = headers(native.store.create(101, "v3-sync", ["v3"])["secret"])
    result = native.client.post(
        "/api/v3/creative-agent/projects/existing/jobs",
        headers={**auth, "Idempotency-Key": "legacy-header"},
        json={"user_input": "Offline plan only"},
    )
    assert result.status_code == 200 and result.json()["job_id"] == "sync_job"
    assert called == [("existing", "Offline plan only")]


def test_expired_or_concurrently_exchanged_workbench_ticket(tmp_path):
    clock = [0.]
    store = ApiKeyStore(tmp_path / "keys.sqlite3", clock=lambda: clock[0])
    key = store.create(101, surfaces=["lab"], name="workbench")["key"]["id"]
    stale = store.issue_workbench_ticket(key)
    clock[0] += 120
    with pytest.raises(KeyAccessError):
        store.exchange_workbench_ticket(stale)
    ticket = store.issue_workbench_ticket(key)

    def exchange(_):
        try:
            return store.exchange_workbench_ticket(ticket)[0]
        except KeyAccessError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        tokens = [token for token in pool.map(exchange, range(2)) if token]
    assert len(tokens) == 1
    assert store.resolve_workbench_access(tokens[0])["owner_id"] == 101
    clock[0] += 1800
    with pytest.raises(KeyAccessError):
        store.resolve_workbench_access(tokens[0])


def test_lab_same_key_concurrent_retries_run_one_session(native, monkeypatch, tmp_path):
    from app.services import alchemy_lab as lab

    store = lab.AlchemyLabStore(tmp_path / "lab-admission.sqlite3")
    monkeypatch.setattr(lab, "lab_store", store)
    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", threading.BoundedSemaphore(2))
    monkeypatch.setattr(lab, "_should_run_inline", lambda _: True)

    both_arrived = threading.Barrier(2)
    ran = []

    async def build(body, *, veyra_user_id, session_id):
        await asyncio.to_thread(both_arrived.wait, 4)
        return lab.ExplorationSession(
            id=session_id, request=body, veyra_user_id=veyra_user_id, status="queued",
            created_at="2026-12-06T00:00:00Z", updated_at="2026-12-06T00:00:00Z",
        )

    async def run(session_id, **_):
        ran.append(session_id)
        return store.get(session_id)

    async def projection(session):
        return {"id": session.id}

    monkeypatch.setattr(lab, "_build_exploration_session", build)
    monkeypatch.setattr(lab, "run_exploration_session", run)
    monkeypatch.setattr(native.main, "public_exploration_session_with_bridge_status", projection)
    auth = headers(native.store.create(101, "lab-retry", ["lab"])["secret"])
    path = "/api/lab/rare-style-explorer/sessions"
    key = "12345678-1234-4123-a123-1234567890ab"
    body = {"idea": "Offline LAB fixture"}

    def send(value):
        return native.client.post(path, headers={**auth, "Idempotency-Key": value}, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, replay = pool.map(send, (key.upper(), key))
    assert first.status_code == replay.status_code == 200
    assert first.json()["session"]["id"] == replay.json()["session"]["id"]
    assert ran == [first.json()["session"]["id"]]
    conflict = native.client.post(
        path, headers={**auth, "Idempotency-Key": key}, json={"idea": "Different request"},
    )
    assert conflict.status_code == 409


def test_lab_submission_header_is_optional_for_old_callers_and_injected_for_mcp(native, monkeypatch):
    calls = []

    async def submit(_, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="queued")

    async def projection(_):
        return {"id": "lab_test"}

    monkeypatch.setattr(native.main, "create_exploration_session", submit)
    monkeypatch.setattr(native.main, "public_exploration_session_with_bridge_status", projection)
    monkeypatch.setattr(native.main, "comparison_board", lambda _: {})
    key = native.store.create(101, "lab", ["lab"])["secret"]
    auth = headers(key)
    api = "/api/lab/rare-style-explorer/sessions"
    body = {"idea": "A cup"}
    assert native.client.post(api, headers=auth, json=body).status_code == 200
    invalid = {**auth, "Idempotency-Key": "not-a-uuid"}
    rejected = native.client.post(api, headers=invalid, json=body)
    assert rejected.status_code == 422 and rejected.json()["detail"]["code"] == "invalid_submission_id"
    assert "crypto.randomUUID()" in rejected.json()["detail"]["message"]
    valid = "12345678-1234-4123-a123-1234567890ab"
    assert native.client.post(api, headers={**auth, "Idempotency-Key": valid}, json=body).status_code == 200
    assert calls == [{"veyra_user_id": 101}, {"veyra_user_id": 101, "submission_id": valid}]


@pytest.mark.parametrize("cancel_read", [False, True])
def test_slow_v3_full_detail_keeps_h5_v2_and_health_responsive(native, monkeypatch, cancel_read):
    main = native.main
    monkeypatch.setattr(main, "_shell_asset_version_cache", {})
    route = "/api/v3/creative-agent/projects/project-heavy"
    entered = threading.Event()
    release = threading.Event()
    delete_entered = threading.Event()
    finish_order = []

    async def allowed(*_args):
        return 101

    def full(project_id, owner, view):
        assert (project_id, owner, view) == ("project-heavy", 101, "full")
        entered.set()
        deadline = time.monotonic() + 10
        while not release.is_set() and time.monotonic() < deadline:
            sum(range(20_000))
        finish_order.append("full")
        return {"project": {"project_id": project_id, "job_ids": []}, "context": {"preserved": True}}

    def deleted(project_id):
        assert project_id == "project-heavy"
        delete_entered.set()
        finish_order.append("delete")
        return {"deleted": True}

    def gallery(_limit, _owner, _compact, project_id, surface, _project_ids, cover_only=False):
        assert project_id == "project-heavy"
        assert not cover_only
        if surface != "delivery_preview":
            finish_order.append("gallery")
        return {"items": [{"output_id": "out-retained"}]}

    def timeline(project_id, owner):
        assert (project_id, owner) == ("project-heavy", 101)
        finish_order.append("timeline")
        return {"items": []}

    async def v2_upstream(path, _request):
        assert path == "veyra/history"
        return JSONResponse({"items": [{"output_id": "out-retained"}]})

    monkeypatch.setattr(main, "_require_v3_project_read_visible", allowed)
    monkeypatch.setattr(main, "_require_v3_project_delete_visible", allowed)
    monkeypatch.setattr(main.v3_route_handlers, "get_project", full)
    monkeypatch.setattr(main.v3_route_handlers, "delete_project", deleted)
    monkeypatch.setattr(main.v3_route_handlers, "get_project_outputs", gallery)
    monkeypatch.setattr(main.v3_route_handlers, "get_project_timeline", timeline)
    monkeypatch.setattr(main, "_proxy_v2_request", v2_upstream)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="https://ui.test") as client:
            detail = asyncio.create_task(client.get(route, headers=headers()))
            try:
                assert await asyncio.to_thread(entered.wait, 2)
                urls = ("/healthz", "/api/v2/veyra/history", "/h5?ticket=fixture",
                        "/api/v3/creative-agent/project-outputs?project_id=project-heavy&surface=delivery_preview")
                checks = [asyncio.create_task(client.get(url, headers=headers()), name=url) for url in urls]
                _, pending = await asyncio.wait(checks, timeout=2)
                assert not pending, [task.get_name() for task in pending]
                health, history, h5, preview = [task.result() for task in checks]
                assert health.json()["ok"] is True
                assert history.json()["items"] == [{"output_id": "out-retained"}]
                assert h5.status_code in {200, 302, 303, 307}
                assert preview.json()["items"] == [{"output_id": "out-retained"}]
                assert not detail.done()
                if cancel_read:
                    detail.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await detail
                deletion = asyncio.create_task(client.delete(route, headers=headers()))
                gallery_read = asyncio.create_task(client.get(
                    "/api/v3/creative-agent/project-outputs?project_id=project-heavy", headers=headers(),
                ))
                timeline_read = asyncio.create_task(client.get(route + "/timeline", headers=headers()))
                await asyncio.sleep(0.05)
                assert not delete_entered.is_set() and not gallery_read.done() and not timeline_read.done()
            finally:
                release.set()
            if not cancel_read:
                assert (await detail).json()["context"] == {"preserved": True}
            assert (await deletion).json() == {"deleted": True}
            assert (await gallery_read).json()["items"] == [{"output_id": "out-retained"}]
            assert (await timeline_read).json() == {"items": []}

    asyncio.run(exercise())
    assert finish_order[0] == "full"
    assert set(finish_order[1:]) == {"delete", "gallery", "timeline"}


def create(native, token="session-a", name="Test key"):
    response = native.client.post("/api/access/keys", headers=headers(token, write=True), json={"name": name})
    assert response.status_code == 200, response.text
    return response.json()


def test_complete_key_lifecycle_and_no_plaintext_persistence(native):
    result = create(native)
    key, secret = result["key"], result["secret"]
    assert native.store.resolve(secret)["owner_id"] == 101
    assert secret.encode() not in native.store.path.read_bytes()
    listed = native.client.get("/api/access/keys", headers=headers())
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    assert secret not in listed.text and "digest" not in listed.text
    response = native.client.get("/api/v3/creative-agent/projects", headers=headers(secret))
    assert response.status_code == 200 and response.json()["owner"] == 101
    assert native.calls == [101]
    item = native.store.list(owner_id=101)["items"][0]
    assert item["request_count"] == 1 and item["last_used_at"]
    revoked = native.client.post(f"/api/access/keys/{key['id']}/revoke", headers=headers(write=True))
    assert revoked.status_code == 200 and revoked.json()["key"]["status"] == "revoked"
    assert native.client.get("/api/v3/creative-agent/projects", headers=headers(secret)).status_code == 401
    assert native.calls == [101]


def test_key_defaults_to_permanent_and_optional_expiry_is_enforced(native):
    permanent = create(native)
    assert permanent["key"]["expires_at"] is None
    assert permanent["key"]["status"] == "active"
    capabilities = native.client.get("/api/access/capabilities", headers=headers()).json()
    assert capabilities["default_lifetime_days"] is None
    assert capabilities["available_lifetime_days"] == [30, 90, 180, 365]
    native.clock[0] += 20 * 365 * 86400
    assert native.store.resolve(permanent["secret"])["owner_id"] == 101

    finite = native.client.post(
        "/api/access/keys",
        headers=headers(write=True),
        json={"name": "Finite", "expires_in_days": 30},
    )
    assert finite.status_code == 200, finite.text
    assert finite.json()["key"]["expires_at"] is not None
    assert finite.json()["key"]["status"] == "active"
    native.clock[0] += 30 * 86400
    assert native.client.get("/api/v3/creative-agent/projects", headers=headers(finite.json()["secret"])).status_code == 401


@pytest.mark.parametrize("browse_compute", [False, True], ids=["inline-browse", "compute-browse"])
def test_admin_can_read_and_delete_foreign_v3_projects_but_cannot_archive_them(native, monkeypatch, tmp_path, browse_compute):
    captured = {}

    def projects(limit, owner, cursor, view):
        captured["project_owner"] = owner
        return {"projects": [], "owner": owner}

    def outputs(*args, **kwargs):
        owner = kwargs.get("owner_user_id", args[1] if len(args) > 1 else None)
        captured["output_owner"] = owner
        return {"items": [], "owner": owner}

    compute = object() if browse_compute else None

    async def computed_outputs(service, pool, **kwargs):
        assert service is native.main.v3_route_handlers.project_service
        assert pool is compute
        captured["used_compute"] = True
        return outputs(**kwargs)

    monkeypatch.setattr(native.main, "_v3_browse_compute", compute)
    monkeypatch.setattr(native.main, "run_output_browse", computed_outputs)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_projects", projects)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_project_outputs", outputs)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_history", lambda _limit, owner: {"owner": owner})
    history = native.client.get("/api/v3/creative-agent/history", headers=headers("session-admin"))
    assert history.status_code == 200 and history.json()["owner"] is None
    assert native.client.get("/api/v3/creative-agent/projects", headers=headers("session-admin")).status_code == 200
    assert captured["project_owner"] is None
    assert native.client.get("/api/v3/creative-agent/project-outputs", headers=headers("session-admin")).status_code == 200
    assert captured["output_owner"] is None
    assert captured.get("used_compute", False) is browse_compute

    monkeypatch.setattr(native.main, "_v3_project_owner_id", lambda _project_id: 101)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_project", lambda project_id, owner_user_id, view: {
        "project": {"project_id": project_id, "job_ids": []},
        "owner_user_id": owner_user_id,
    })
    project = native.client.get("/api/v3/creative-agent/projects/foreign-project", headers=headers("session-admin"))
    assert project.status_code == 200, project.text
    assert project.json()["owner_user_id"] is None
    assert native.client.get("/api/v3/creative-agent/projects/foreign-project", headers=headers("session-b")).status_code == 404
    assert native.client.post("/api/v3/creative-agent/projects/foreign-project/archive", headers=headers("session-admin")).status_code == 404

    deleted = []
    monkeypatch.setattr(native.main.v3_route_handlers, "delete_project", lambda project_id: deleted.append(project_id) or {
        "project_id": project_id, "deleted": True,
    })
    admin_delete = native.client.delete("/api/v3/creative-agent/projects/foreign-project", headers=headers("session-admin"))
    assert admin_delete.status_code == 200, admin_delete.text
    assert admin_delete.json()["deleted"] is True
    assert deleted == ["foreign-project"]
    denied_delete = native.client.delete("/api/v3/creative-agent/projects/foreign-project", headers=headers("session-b"))
    assert denied_delete.status_code == 404
    assert deleted == ["foreign-project"]

    image = tmp_path / "foreign.png"
    image.write_bytes(b"image")
    monkeypatch.setattr(native.main, "_v3_output_owner_id", lambda _output_id: 202)
    monkeypatch.setattr(native.main.v3_output_store, "file_for_variant", lambda *_args: (image, "image/png", "foreign.png"))
    image_response = native.client.get("/api/v3/creative-agent/outputs/foreign-output/preview", headers=headers("session-admin"))
    assert image_response.status_code == 200
    assert image_response.content == b"image"
    assert native.client.get("/api/v3/creative-agent/outputs/foreign-output/preview", headers=headers("session-a")).status_code == 404

    monkeypatch.setattr(native.main, "_v3_uploaded_asset_owner_id", lambda _asset_id: 202)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_upload", lambda asset_id: {"asset_id": asset_id})
    assert native.client.get("/api/v3/creative-agent/uploads/foreign-asset", headers=headers("session-admin")).status_code == 200
    assert native.client.get("/api/v3/creative-agent/uploads/foreign-asset", headers=headers("session-a")).status_code == 404

    monkeypatch.setattr(native.main, "_v3_job_owner_id", lambda _job_id: 202)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_job", lambda job_id: {"job_id": job_id, "metadata": {}})
    assert native.client.get("/api/v3/creative-agent/jobs/foreign-job", headers=headers("session-admin")).status_code == 200
    assert native.client.get("/api/v3/creative-agent/jobs/foreign-job", headers=headers("session-a")).status_code == 404


def test_admin_can_read_foreign_slot_delivery_projections(native, monkeypatch):
    monkeypatch.setattr(native.main, "_v3_project_owner_id", lambda _project_id: 101)
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_project_ecommerce_slot_delivery",
        lambda project_id, job_id, slot_id: {"project_id": project_id, "slot_id": slot_id},
    )
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_project_photography_role_delivery",
        lambda project_id, job_id, role_id: {"project_id": project_id, "role_id": role_id},
    )

    ecommerce = native.client.get(
        "/api/v3/creative-agent/projects/foreign-project/jobs/root-job/ecommerce-slots/hero/delivery",
        headers=headers("session-admin"),
    )
    photography = native.client.get(
        "/api/v3/creative-agent/projects/foreign-project/jobs/root-job/photography-roles/portrait/delivery",
        headers=headers("session-admin"),
    )
    assert ecommerce.status_code == 200, ecommerce.text
    assert photography.status_code == 200, photography.text
    assert native.client.get(
        "/api/v3/creative-agent/projects/foreign-project/jobs/root-job/ecommerce-slots/hero/delivery",
        headers=headers("session-b"),
    ).status_code == 404


def test_admin_can_read_cross_account_visual_asset_library(native, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_visual_assets_for_admin",
        lambda: {"visual_assets": [{"visual_asset_id": "asset-from-another-user"}]},
    )
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_visual_asset_for_admin",
        lambda asset_id: {"visual_asset": {"visual_asset_id": asset_id}},
    )
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_visual_assets",
        lambda owner_scope: captured.update(owner_scope=owner_scope) or {"visual_assets": []},
    )

    admin_list = native.client.get("/api/v3/creative-agent/visual-assets", headers=headers("session-admin"))
    admin_detail = native.client.get(
        "/api/v3/creative-agent/visual-assets/asset-from-another-user",
        headers=headers("session-admin"),
    )
    assert admin_list.status_code == 200
    assert admin_list.json()["visual_assets"][0]["visual_asset_id"] == "asset-from-another-user"
    assert admin_detail.status_code == 200
    assert admin_detail.json()["visual_asset"]["visual_asset_id"] == "asset-from-another-user"

    user_list = native.client.get("/api/v3/creative-agent/visual-assets", headers=headers("session-b"))
    assert user_list.status_code == 200
    assert captured["owner_scope"] == "v3_user_202"


def test_admin_job_read_does_not_start_foreign_auto_generation(native, monkeypatch):
    monkeypatch.setattr(native.main, "_v3_job_owner_id", lambda _job_id: 202)
    monkeypatch.setattr(
        native.main.v3_route_handlers,
        "get_job",
        lambda job_id: {"job_id": job_id, "status": "planned", "metadata": {"project_id": "foreign-project"}},
    )
    recovered = []
    monkeypatch.setattr(
        native.main,
        "_recover_v3_planned_auto_generation",
        lambda project_id, status: recovered.append((project_id, status)) or status,
    )

    admin = native.client.get("/api/v3/creative-agent/jobs/foreign-job", headers=headers("session-admin"))
    assert admin.status_code == 200, admin.text
    assert recovered == []

    owner = native.client.get("/api/v3/creative-agent/jobs/foreign-job", headers=headers("session-b"))
    assert owner.status_code == 200, owner.text
    assert len(recovered) == 1


def test_v3_only_reads_private_handoff_intent_for_planned_status(native, monkeypatch):
    reads = []
    admitted = []
    service = native.main.v3_route_handlers.service
    intent = {"quality_mode": "standard", "metadata": {"require_real_images": True}}
    record = SimpleNamespace(job_id="job-follow", status="planned", request=SimpleNamespace(
        metadata={"_v3_auto_generation_intent": intent, "project_id": "project-1"}))
    monkeypatch.setattr(native.main.v3_route_handlers.project_service, "project_lists_job", lambda *_: True)
    monkeypatch.setattr(service.job_store, "get", lambda job_id: reads.append(job_id) or record)
    monkeypatch.setattr(native.main, "_start_v3_project_generation_background", lambda *args: admitted.append(args) or True)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_job", lambda job_id: {"job_id": job_id, "status": "generating"})

    for state in ("generating", "finalizing", "generated", "failed"):
        status = {"job_id": "job-follow", "status": state}
        assert native.main._recover_v3_planned_auto_generation("project-1", status) is status
    assert reads == admitted == []

    recovered = native.main._recover_v3_planned_auto_generation("project-1", {"job_id": "job-follow", "status": "planned"})
    assert reads == ["job-follow"]
    assert admitted == [("project-1", "job-follow", intent)]
    assert recovered["metadata"]["background_generation_recovered"] is True

    # A browser or MCP may still project planned after a worker finished.
    # Never use that stale intent to reopen the completed record.
    record.status = "generated"
    stale = {"job_id": "job-follow", "status": "planned", "metadata": record.request.metadata}
    assert native.main._recover_v3_planned_auto_generation("project-1", stale) is stale
    assert reads == ["job-follow", "job-follow"] and len(admitted) == 1


@pytest.mark.parametrize("method,path", [("GET","/api/access/keys"),("POST","/api/access/keys"),
    ("GET","/api/access/admin/keys"),("GET","/v1/admin/retention/settings"),
    ("GET","/api/v3/creative-agent/mcp-materializations/handoff"),
    ("POST","/api/v3/creative-agent/visual-assets"),("POST","/api/v2/veyra/login")])
def test_keys_cannot_manage_credentials_admin_or_handoff(native, method, path):
    key = create(native, "session-admin")["secret"]
    assert native.client.request(method,path,headers=headers(key,write=True),json={}).status_code == 403


def test_old_session_still_calls_product_routes(native):
    assert native.client.get("/api/v3/creative-agent/projects",headers=headers()).json()["owner"] == 101


def test_unified_key_exposes_capabilities_and_allowed_legacy_surfaces(native, monkeypatch):
    key = create(native)["secret"]
    capabilities = native.client.get("/api/access/capabilities", headers=headers(key))
    assert capabilities.status_code == 200
    body = capabilities.json()
    assert body["surfaces"] == ["lab", "v1", "v2", "v3"]
    assert "alchemy_v1_create_image_job" in body["mcp"]["v1"]
    captured = {}

    async def fake_proxy(path, request):
        captured["path"] = path
        captured["user_id"] = request.state.alchemy_api_user_id
        captured["surfaces"] = request.state.alchemy_api_key_surfaces
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": True})

    monkeypatch.setattr(native.main, "_proxy_v2_request", fake_proxy)
    response = native.client.get("/api/v2/image/history", headers=headers(key))
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert captured == {"path": "image/history", "user_id": 101, "surfaces": ["lab", "v1", "v2", "v3"]}


def test_old_v3_key_row_does_not_gain_new_surfaces(native):
    old_token = "alk_v3_" + "A" * 43
    import hashlib
    with native.store._db() as db:
        db.execute(
            "INSERT INTO access_keys (id,owner_id,name,digest,masked,created_at,expires_at) VALUES (?,?,?,?,?,?,?)",
            ("key_old", 101, "old", hashlib.sha256(old_token.encode()).hexdigest(), "alk_v3_A...AAAA", native.clock[0], native.clock[0] + 86400),
        )
    assert native.store.resolve(old_token)["surfaces"] == ["v3"]
    assert native.client.get("/api/access/capabilities", headers=headers(old_token)).json()["surfaces"] == ["v3"]
    assert native.client.get("/api/access/balance", headers=headers(old_token)).json() == {"balance": 10}
    assert native.client.get("/api/lab/modules", headers=headers(old_token)).status_code == 403


@pytest.mark.parametrize("token", ["bad", "", "session-expired"])
def test_bad_session_cannot_create_keys(native, token):
    response = native.client.post("/api/access/keys", headers=headers(token,write=True),json={})
    assert response.status_code == 401
    assert native.store.list(owner_id=None)["total"] == 0


def test_foreign_key_and_admin_boundaries(native):
    result = create(native)
    assert native.client.get("/api/access/keys",headers=headers("session-b")).json()["items"] == []
    assert native.client.get("/api/access/admin/keys",headers=headers()).status_code == 403
    assert native.client.post(f"/api/access/keys/{result['key']['id']}/revoke",headers=headers("session-b",write=True)).status_code == 404
    admin = native.client.get("/api/access/admin/keys",headers=headers("session-admin"))
    assert admin.status_code == 200 and result["secret"] not in admin.text
    assert admin.json()["items"][0]["owner_id"] == 101
    revoked = native.client.post(f"/api/access/admin/keys/{result['key']['id']}/revoke", headers=headers("session-admin",write=True))
    assert revoked.status_code == 200
    assert native.client.get("/api/v3/creative-agent/projects",headers=headers(result["secret"])).status_code == 401


def test_inactive_account_and_expiry_are_enforced(native):
    result = native.client.post(
        "/api/access/keys",
        headers=headers(write=True),
        json={"name": "Expires", "expires_in_days": 90},
    ).json()
    native.states[101] = "disabled"
    assert native.client.get("/api/v3/creative-agent/projects",headers=headers(result["secret"])).status_code == 403
    assert native.client.post("/api/access/keys",headers=headers(write=True),json={}).status_code == 403
    native.states[101] = "active"
    native.clock[0] += 90*86400
    assert native.client.get("/api/v3/creative-agent/projects",headers=headers(result["secret"])).status_code == 401
    assert native.store.list(owner_id=101)["items"][0]["status"] == "expired"


def test_disabled_login_never_turns_key_into_anonymous_access(native, monkeypatch):
    key = create(native)["secret"]
    monkeypatch.setattr(native.main.settings,"veyra_auth_enabled",False)
    assert native.client.get("/api/v3/creative-agent/projects",headers=headers(key)).status_code == 503
    assert native.client.post("/api/access/keys",headers=headers(write=True),json={}).status_code == 503
    assert native.calls == []


@pytest.mark.parametrize("origin", ["https://evil.test", "null", "https://ui.test.evil.test"])
def test_cross_origin_cannot_create_or_revoke(native, origin):
    auth = headers(write=True); auth["Origin"] = origin
    assert native.client.post("/api/access/keys",headers=auth,json={}).status_code == 403
    assert native.store.list(owner_id=None)["total"] == 0


def test_cookie_session_management_requires_ui_write_header(native):
    native.client.cookies.set(native.main.settings.veyra_session_cookie_name,"session-a")
    assert native.client.post("/api/access/keys",json={}).status_code == 403
    assert native.client.post("/api/access/keys",headers={"X-Alchemy-UI":"api-access","Origin":"https://ui.test"},json={}).status_code == 200


def test_keys_do_not_grant_other_accounts_jobs(native, monkeypatch):
    key = create(native)["secret"]
    monkeypatch.setattr(native.main.v3_route_handlers.service, "get_job_record",
        lambda job_id: SimpleNamespace(job_id=job_id, request=SimpleNamespace(metadata={"veyra_user_id":202})))
    assert native.client.get("/api/v3/creative-agent/jobs/job_foreign",headers=headers(key)).status_code == 404


def test_key_limit_is_transactional(native):
    def attempt(_):
        try: native.store.create(101,"Concurrent"); return True
        except KeyAccessError as exc: assert exc.code == "active_key_limit"; return False
    native.store.list(owner_id=101)
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt,range(12))) == 5
    assert native.store.list(owner_id=101)["summary"]["active"] == 5


def test_revocation_checked_after_account_lookup(native):
    result = create(native)
    identity = native.store.resolve(result["secret"])
    native.store.revoke(identity["id"],owner_id=101,actor_id=101)
    with pytest.raises(KeyAccessError): native.store.record_use(identity["id"])


@pytest.mark.parametrize("body", [{"owner_id":202},{"name":"x"*51},{"name":"bad\nname"},{"name":1},{"expires_in_days":45}])
def test_creation_does_not_accept_owner_or_invalid_names(native, body):
    assert native.client.post("/api/access/keys",headers=headers(write=True),json=body).status_code in {400,422}
    assert native.store.list(owner_id=None)["total"] == 0


def test_admin_search_is_literal_and_paginated(native):
    create(native, name="100%_name")
    create(native,"session-b",name="another")
    result = native.client.get("/api/access/admin/keys?q=%25_",headers=headers("session-admin"))
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 1
    assert native.client.get("/api/access/admin/keys?q=202",headers=headers("session-admin")).json()["total"] == 1


def test_mcp_adapter_uses_new_key_without_login_or_billing_fork(native):
    from services.alchemy_codex_local_adapter.product_tools import ProductTools
    key = create(native)["secret"]
    class Opener:
        def open(self, request, timeout):
            response = native.client.request(request.method,request.full_url,headers=dict(request.header_items()),content=request.data)
            if response.status_code >= 400:
                raise HTTPError(request.full_url,response.status_code,"test",response.headers,io.BytesIO(response.content))
            return io.BytesIO(response.content)
    tools = ProductTools("https://ui.test",key,opener=Opener())
    # A real authenticated HTTP call, not a key-shaped test session.
    tools._request("GET","/projects?view=summary")
    assert native.calls == [101]


def test_storage_failure_returns_safe_message(native, monkeypatch):
    import app.api_access as access
    class Broken:
        def list(self, **kwargs): raise sqlite3.OperationalError("private-db-path")
    monkeypatch.setattr(access,"key_store",lambda:Broken())
    result = native.client.get("/api/access/keys",headers=headers())
    assert result.status_code == 503 and "private-db-path" not in result.text


def test_key_and_session_use_identical_existing_async_generation_entry(native, monkeypatch):
    key=create(native)["secret"]
    seen=[]
    monkeypatch.setattr(native.main,"_v3_project_owner_id",lambda project_id:101)
    monkeypatch.setattr(native.main.v3_route_handlers,"begin_project_planning_operation",
        lambda project_id,payload,**kwargs:{"operation_id":"operation_same","state":"planning"})
    monkeypatch.setattr(native.main,"_start_v3_project_planning_background",
        lambda project_id,operation,payload,auto: seen.append((project_id,operation,payload,auto)) or True)
    body={"user_input":"One silver product photo", "metadata":{"veyra_user_id":202},
          "auto_generate":{"quality_mode":"standard","metadata":{"require_real_images":True}}}
    for credential in ["session-a",key]:
        response=native.client.post("/api/v3/creative-agent/projects/project_owned/jobs",headers=headers(credential),json=body)
        assert response.status_code==200
        assert response.json()["metadata"]["current_operation"]["operation_id"]=="operation_same"
    assert len(seen)==2 and seen[0]==seen[1]
    assert seen[0][2]["metadata"]["veyra_user_id"]==101
    assert seen[0][3]["metadata"]["veyra_user_id"]==101


def test_invalid_key_never_falls_back_to_valid_cookie(native):
    native.client.cookies.set(native.main.settings.veyra_session_cookie_name,"session-a")
    response=native.client.get("/api/v3/creative-agent/projects",headers=headers("alk_v3_"+"A"*43))
    assert response.status_code==401 and native.calls==[]


def test_account_bridge_failure_does_not_allow_key_through(native,monkeypatch):
    from app.services.veyra_auth import VeyraAuthError
    key=create(native)["secret"]
    async def unavailable(owner): raise VeyraAuthError("private bridge address")
    monkeypatch.setattr(native.main,"load_account",unavailable)
    response=native.client.get("/api/v3/creative-agent/projects",headers=headers(key))
    assert response.status_code==502
    assert native.calls==[] and "private bridge" not in response.text
