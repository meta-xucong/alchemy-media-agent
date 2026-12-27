"""Offline HTTP contract checks for the shipped Codex MCP. No provider or production account."""
from io import BytesIO
import json
from unittest.mock import Mock
from uuid import UUID

import pytest

from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools, VersionedToolError

KEY = "12345678-1234-4123-a123-1234567890ab"
PROMPT = "生成带实物饮品图片的菜单，将菜单明细缩小展示。\n备注：雪天 小甜品配咖啡更搭哦\n3Km内满68元包运"
V1 = [{"asset_id": "menu", "role": "subject_reference", "preservation": "strict", "notes": "保留菜单明细"},
      {"asset_id": "style", "role": "style_reference", "notes": "只参考配色", "strength": 0.6}]
V2 = [{"asset_id": "menu", "role": "subject_reference", "reference_mode": "extract_content"},
      {"asset_id": "style", "role": "style_reference", "reference_mode": "style_only", "notes": "palette only"}]
LAB = [{"asset_id": "menu", "role": "subject_reference", "constraint_strength": "strong", "notes": "原始明细"}]
RUN = {"run_id": "run_original", "status": "queued"}
SESSION = {"session": {"id": "lab_original", "status": "queued"}}


def selection(product, ratio="3:4", **kwargs):
    params = ({"images_per_style": 1, "target_count": 1, "selected_style_ids": ["M002"]} if product == "lab"
              else {"count": 1, **({"project_id": "project"} if product == "v3" else {})})
    return dict(selection={"selection_id": KEY, "settings_version": 2,
                           "parameters": {"product": product, "aspect_ratio": ratio, **params}},
                user_confirmed=True, prompt=PROMPT, **kwargs)


@pytest.mark.parametrize("product,responses,expected", [
    ("v1", [{"session_id": "session"}, {"session_id": "session", "job_id": "job"}, {"id": "job", "status": "ready"}], "job"),
    ("v2", [{"run_id": "run_original"}, RUN], "run_original"),
    ("v3", [{"project_id": "project"}, {"project_id": "project", "operation_id": "op"}], "op"),
    ("lab", [SESSION], "lab_original"),
])
def test_recover_selection_without_submitting(client, product, responses, expected):
    client._request.side_effect = responses
    args = {"product": product, "selection_id": KEY.upper()}
    result = client.call("alchemy_get_workbench_run", args)
    assert result["run_id"] == expected
    calls = client._request.call_args_list
    assert len(calls) == len(responses) and all(c.args[0] == "GET" for c in calls)
    assert calls[0].args[1].endswith("/" + KEY)
    with pytest.raises(VersionedToolError):
        client.call("alchemy_get_workbench_run", {**args, "run_id": "different"})


def test_v3_recovered_run_poll_cannot_start_generation(client):
    client._request.side_effect = [{"operation_id": "op1", "job_id": "job1"}, {"job_id": "job1", "status": "planned"}]
    client.call("alchemy_get_workbench_run", {"product":"v3", "project_id":"p1", "run_id":"op1"})
    client._request.assert_called_with("GET", "/api/v3/creative-agent/jobs/job1?read_only=true&view=compact")


def test_recover_existing_project_rejects_another_parent(client):
    client._request.return_value = {"project_id": "other", "operation_id": "op"}
    with pytest.raises(VersionedToolError):
        client.call("alchemy_get_workbench_run", {"product":"v3", "project_id":"p1", "selection_id":KEY})
    client._request.assert_called_once_with("GET", "/api/v3/creative-agent/projects/p1/job-submissions/" + KEY)


@pytest.fixture
def client():
    tools = VersionedTools("https://offline.invalid", "fixture", opener=Mock())
    tools._request = Mock()
    return tools


@pytest.mark.parametrize("revision", [False, True])
def test_standalone_v1_key_survives_unknown_result_and_session_boundary(client, revision):
    args = {"selection_id":KEY.upper()}
    if revision:
        args.update(job_id="source", output_id="out1", feedback="blue")
    else:
        args.update(session_id="other_session", prompt="blue")
    client._request.side_effect = VersionedToolError("product_api_unavailable", outcome_unknown=True)
    with pytest.raises(VersionedToolError) as exc:
        client.call("alchemy_v1_revise_image" if revision else "alchemy_v1_create_image_job", args)
    assert exc.value.as_dict()["selection_id"] == KEY
    assert client._request.call_count == 1 and client._request.call_args.args[2]["idempotency_key"] == KEY
    client._request.reset_mock()
    receipt = {"session_id":"other_session", "job_id":"exact"}
    job = {"session_id":"other_session", "id":"exact", "status":"ready"}
    client._request.side_effect = [receipt, job, receipt, job]
    lookup = {"session_id":"other_session", "selection_id":KEY}
    assert client.call("alchemy_v1_get_image_job", lookup)["id"] == "exact"
    assert client.call("alchemy_get_workbench_run", {"product":"v1", **lookup})["run_id"] == "exact"
    assert [call.args for call in client._request.call_args_list] == [
        ("GET", "/v1/sessions/other_session/image-submissions/" + KEY),
        ("GET", "/v1/image/jobs/exact?read_only=true"),
    ] * 2
    client._request.side_effect = [receipt, {**job, "id":"another"}]
    with pytest.raises(VersionedToolError, match="mismatch"):
        client.call("alchemy_v1_get_image_job", lookup)
    with pytest.raises(VersionedToolError):
        client.call("alchemy_v1_get_image_job", {**lookup, "job_id":"another"})


def test_standalone_v1_session_receipt_and_read_only_job(client):
    client._request.side_effect = [{"id":"s"}, {"session_id":"s"}, {"id":"j","status":"ready"}]
    assert client.call("alchemy_v1_create_session", {"project_id":"p", "selection_id":KEY})["id"] == "s"
    assert client._request.call_args.kwargs == {"submission_id":KEY}
    assert client.call("alchemy_v1_get_image_job", {"session_selection_id":KEY})["session_id"] == "s"
    assert client._request.call_args.args == ("GET", "/v1/session-submissions/"+KEY)
    client.call("alchemy_v1_get_image_job", {"job_id":"j"})
    assert client._request.call_args.args == ("GET", "/v1/image/jobs/j?read_only=true")


@pytest.mark.parametrize("parent", ["original_output", "unrelated"])
def test_revision_lookup_rejects_a_key_for_another_source(client, parent):
    client._request.side_effect = [
        {"id":"base", "session_id":"s", "outputs":[{"id":"original_output"}]},
        {"session_id":"s", "job_id":"revision"},
        {"id":"revision", "session_id":"s", "version_parent_id":parent, "status":"ready"},
    ]
    lookup = lambda: client.call("alchemy_v1_get_image_job", {"source_job_id":"base","selection_id":KEY})
    if parent == "unrelated":
        with pytest.raises(VersionedToolError, match="mismatch"):
            lookup()
    else:
        assert lookup()["id"] == "revision"
    assert len(client._request.call_args_list) == 3
    assert all(call.args[0] == "GET" for call in client._request.call_args_list)


@pytest.mark.parametrize("workbench", [False, True])
def test_references_keep_order_and_purpose(client, workbench):
    client._request.side_effect = ([{"id": "session"}] if workbench else []) + [
        {"id": "job", "status": "queued"}, RUN, SESSION]
    if workbench:
        for product, refs in (("v1", {"asset_intents": V1}), ("v2", {"assets": V2}), ("lab", {"lab_reference_assets": LAB})):
            client.call("alchemy_generate_workbench", selection(product, **refs))
    else:
        client.call("alchemy_v1_create_image_job", {"session_id": "session", "prompt": PROMPT, "asset_intents": V1})
        client.call("alchemy_v2_create_creative_run", {"user_prompt": PROMPT, "assets": V2, "selection_id": KEY})
        client.call("alchemy_lab_create_session", {"idea": PROMPT, "reference_assets": LAB, "selection_id": KEY})
    v1, v2, lab = client._request.call_args_list[-3:]
    assert v1.args[2]["asset_mode"] == "advanced" and v1.args[2]["asset_intents"] == V1
    assert not v1.args[2].get("asset_ids")
    assert v2.args[1] == "/api/v2/creative/runs/async" and v2.args[2]["assets"] == V2
    assert v2.kwargs["submission_id"] == lab.kwargs["submission_id"] == KEY
    assert lab.args[2]["reference_assets"] == LAB and lab.args[2]["reference_mode"] == "guided"
    assert v1.args[2]["prompt"] == v2.args[2]["user_prompt"] == lab.args[2]["idea"] == PROMPT


@pytest.mark.parametrize("workbench", [False, True])
@pytest.mark.parametrize("refs", [{"assets": V2}, {"asset_ids": ["menu", "style"]}])
def test_v2_mcp_edit_base_is_explicit_and_part_of_this_selection(client, workbench, refs):
    def call(source):
        if workbench:
            return client.call("alchemy_generate_workbench", selection("v2", **refs, edit_source_asset_id=source))
        return client.call("alchemy_v2_create_creative_run", {
            "user_prompt": PROMPT, "selection_id": KEY, **refs, "edit_source_asset_id": source})

    with pytest.raises(VersionedToolError, match="v2_edit_source_unavailable"):
        call("absent")
    assert not client._request.called
    client._request.return_value = RUN
    call("menu")
    client._request.assert_called_once()
    sent = client._request.call_args
    assert sent.args[2]["edit_source_asset_id"] == "menu"
    assert sent.args[2]["assets"] == next(iter(refs.values()))
    assert sent.kwargs["submission_id"] == KEY


def test_v2_workbench_reports_source_failure_without_restarting(client):
    client._request.return_value = {**RUN, "status": "failed", "generation_jobs": [],
        "failure_code": "v2_edit_source_required", "next_actions": ["private-provider-message"]}
    result = client.call("alchemy_get_workbench_run", {"product": "v2", "run_id": RUN["run_id"]})
    assert result["terminal"] and not result["outputs"]
    assert result["error"]["code"] == "v2_edit_source_required"
    assert "edit_source_asset_id" in result["error"]["message"] and "private" not in str(result)
    assert client._request.call_count == 1 and client._request.call_args.args[0] == "GET"
    with pytest.raises(VersionedToolError):
        client.call("alchemy_generate_workbench", selection("v1", asset_ids=["menu"], edit_source_asset_id="menu"))
    assert client._request.call_count == 1


def test_old_ids_and_direct_jobs(client):
    client._request.return_value = RUN
    client.call("alchemy_generate_workbench", selection("v2", "2:3", asset_ids=["menu"]))
    assert client._request.call_args.args[2]["assets"] == ["menu"]
    client.call("alchemy_v2_create_creative_run", {"user_prompt": PROMPT, "asset_ids": ["menu"]})
    assert client._request.call_args.args[2]["assets"] == ["menu"]
    client._request.side_effect = [
        {"asset_id": "menu", "role": "subject_reference", "mime_type": "image/jpeg", "status": "ready"},
        {"job_id": "job"},
    ]
    client.call("alchemy_v2_create_image_job", {"prompt": PROMPT, "asset_ids": ["menu"]})
    assert client._request.call_args_list[-2].args == ("GET", "/api/v2/uploads/menu")
    assert client._request.call_args.args[1] == "/api/v2/image/jobs"
    item, = client._request.call_args.args[2]["input_images"]
    assert item["asset_id"] == "menu" and item["provider_input_required"] and item["mime_type"] == "image/jpeg"


@pytest.mark.parametrize("asset", [{"asset_id": "other", "status": "ready"}, {"asset_id": "menu", "status": "stored"}])
def test_direct_v2_stops_before_unbound_job(client, asset):
    client._request.return_value = asset
    with pytest.raises(VersionedToolError):
        client.call("alchemy_v2_create_image_job", {"prompt": PROMPT, "assets": V2})
    client._request.assert_called_once_with("GET", "/api/v2/uploads/menu")


@pytest.mark.parametrize("product,refs", [
    ("v1", dict(asset_intents=V1, asset_ids=["id"])), ("v2", dict(assets=V2, asset_ids=["id"])),
    ("v3", dict(assets=V2)), ("v1", dict(assets=V2)), ("lab", dict(asset_ids=["id"])),
    ("lab", dict(lab_reference_assets=[{"asset_id": "id", "storage_path": "bad"}])),
    ("v1", dict(asset_intents=[dict(V1[0], strength=2)])),
])
def test_mixed_or_invalid_refs_fail_before_even_creating_session(client, product, refs):
    with pytest.raises(VersionedToolError):
        client.call("alchemy_generate_workbench", selection(product, "1:1", **refs))
    client._request.assert_not_called()


def test_old_v2_read_fallback_never_resubmits_or_hides_auth_failures(client):
    client._request.side_effect = [VersionedToolError("unsupported_view", http_status=422), RUN,
                                   VersionedToolError("forbidden", http_status=403)]
    args = {"product": "v2", "run_id": RUN["run_id"]}
    assert client.call("alchemy_get_workbench_run", args)["run_id"] == RUN["run_id"]
    with pytest.raises(VersionedToolError, match="forbidden"):
        client.call("alchemy_get_workbench_run", args)
    assert [entry.args for entry in client._request.call_args_list] == [
        ("GET", "/api/v2/creative/runs/run_original?view=" + view)
        for view in ("compact", "full", "compact")
    ]


@pytest.mark.parametrize("product", ["v1", "v2", "v3"])
def test_uncertain_workbench_creation_does_not_resend(product):
    opener = Mock()
    opener.open.side_effect = ([BytesIO(b'{"id":"session"}')] if product == "v1" else []) + [TimeoutError()]
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    with pytest.raises(VersionedToolError) as exc:
        client.call("alchemy_generate_workbench", selection(product, asset_ids=["asset"]))
    error = exc.value.as_dict()
    assert error["outcome_unknown"] and not error["automatic_retry"] and error["selection_id"] == KEY
    assert "alchemy_get_workbench_run" in error["instruction"]
    assert opener.open.call_count == (2 if product == "v1" else 1)
    request = opener.open.call_args.args[0]
    assert (request.get_header("Idempotency-key") or json.loads(request.data)["idempotency_key"]) == KEY


@pytest.mark.parametrize("tool,arguments,receipt,resource", [
    ("alchemy_v2_create_creative_run", {"user_prompt": PROMPT}, RUN, "creative/runs"),
    ("alchemy_v2_create_image_job", {"prompt": PROMPT}, {"job_id": "job_original"}, "image/jobs"),
])
@pytest.mark.parametrize("lost", [False, True])
def test_direct_v2_transport_loss_follows_original_with_get_only(tool, arguments, receipt, resource, lost):
    opener = Mock()
    field = "job_id" if resource == "image/jobs" else "run_id"
    identifier = receipt[field]
    reads = ([TimeoutError()] if lost else []) + [
        BytesIO(json.dumps({field:identifier, "status":"queued"}).encode()),
        BytesIO(json.dumps({field:identifier, "status":"generating"}).encode())]
    opener.open.side_effect = reads
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    result = client.call(tool, arguments)
    key = result["selection_id"]
    assert UUID(key).version == 4
    assert result[field] == identifier and result["status"] == "generating"
    assert "Do not resubmit" in result["follow_up"]
    first, *rest = [entry.args[0] for entry in opener.open.call_args_list]
    assert first.get_method() == "POST" and first.get_header("Idempotency-key") == key
    assert first.full_url == "https://offline.invalid/api/v2/" + resource
    paths = (["creative/submissions/" + key] if lost else []) + [resource + "/" + identifier]
    assert [(req.get_method(), req.full_url) for req in rest] == [
        ("GET", "https://offline.invalid/api/v2/" + path) for path in paths]


def test_direct_v2_unavailable_receipt_preserves_original_key_and_does_not_repost():
    opener = Mock()
    opener.open.side_effect = [TimeoutError(), TimeoutError(), TimeoutError()]
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    with pytest.raises(VersionedToolError) as exc:
        client.call("alchemy_v2_create_creative_run", {"user_prompt": PROMPT})
    error = exc.value.as_dict()
    assert error["outcome_unknown"] and not error["automatic_retry"]
    key = error["selection_id"]
    assert UUID(key).version == 4
    first, lookup, again = [entry.args[0] for entry in opener.open.call_args_list]
    assert first.get_header("Idempotency-key") == key
    assert lookup.get_method() == "GET" and lookup.full_url.endswith("/creative/submissions/" + key)
    assert again.get_method() == "GET" and again.full_url == lookup.full_url


@pytest.mark.parametrize("reply", [{"job_id":"other"}, {"run_id":"one", "job_id":"two"}])
def test_direct_v2_wrong_receipt_kind_is_not_followed(reply):
    opener = Mock()
    opener.open.side_effect = [TimeoutError(), BytesIO(json.dumps(reply).encode())]
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    with pytest.raises(VersionedToolError) as exc:
        client.call("alchemy_v2_create_creative_run", {"user_prompt": PROMPT})
    assert exc.value.as_dict()["selection_id"]
    assert opener.open.call_count == 2


def test_v2_asset_submission_uses_single_durable_key_and_no_job_write():
    opener = Mock()
    opener.open.side_effect = [TimeoutError(), BytesIO(json.dumps(RUN).encode())]
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    args = {"user_prompt": PROMPT, "assets": V2}
    with pytest.raises(VersionedToolError) as exc:
        client.call("alchemy_v2_create_creative_run", args)
    assert opener.open.call_count == 1
    key = exc.value.as_dict()["selection_id"]
    result = client.call("alchemy_v2_create_creative_run", {**args, "selection_id": key})
    assert result["run_id"] == RUN["run_id"] and result["selection_id"] == key
    first, replay = [entry.args[0] for entry in opener.open.call_args_list]
    assert first.data == replay.data
    assert first.full_url == replay.full_url == "https://offline.invalid/api/v2/creative/runs/async"
    assert first.get_header("Idempotency-key") == replay.get_header("Idempotency-key") == key


@pytest.mark.parametrize("workbench", [False, True])
def test_lost_lab_ack_has_one_post_and_read_only_recovery(workbench):
    opener = Mock()
    opener.open.side_effect = [TimeoutError(), BytesIO(json.dumps(SESSION).encode())]
    client = VersionedTools("https://offline.invalid", "fixture", opener=opener)
    with pytest.raises(VersionedToolError) as exc:
        if workbench:
            client.call("alchemy_generate_workbench", selection("lab", "2:3", lab_reference_assets=LAB))
        else:
            client.call("alchemy_lab_create_session", {"idea": PROMPT, "reference_assets": LAB})
    result = exc.value.as_dict()
    assert result["outcome_unknown"] and not result["automatic_retry"] and "alchemy_lab_get_session" in result["instruction"]
    key = result["selection_id"]
    assert UUID(key).version == 4 and (not workbench or key == KEY)
    assert client.call("alchemy_lab_get_session", {"selection_id": key}) == SESSION
    write, read = [call.args[0] for call in opener.open.call_args_list]
    assert write.method == "POST" and write.get_header("Idempotency-key") == key
    assert read.method == "GET" and read.full_url.endswith("/submissions/" + key)
    with pytest.raises(VersionedToolError):
        client.call("alchemy_lab_get_session", {"selection_id": key, "session_id": "other"})
    assert opener.open.call_count == 2


@pytest.mark.parametrize("status,flag", [("ready", False), ("failed", True), ("skipped", None), (None, None)])
def test_review_is_distinct_from_job_status(client, status, flag):
    review = {"review_status": status, "checks": {"source_copy": {"score": 0 if flag else 1}}} if status else None
    v1 = {"id": "job", "status": "ready", "outputs": [{"id": "out", "visual_review": review}]}
    lab = {"session": {"id": "job", "status": "completed", "variants": [
        {"id": "v", "asset": {"output_id": "out", "review": review}}]},
        "board": {"groups": [{"cards": [{"variant_id": "v", "image_url": "/image"}]}]}}
    for p, raw in (("v1", v1), ("lab", lab)):
        client._request.return_value = raw
        result = client.call("alchemy_get_workbench_run", {"product": p, "run_id": "job"})
        item, = result["outputs"]
        assert result["terminal"] and item["review"] == review and item["needs_review"] is flag


@pytest.mark.parametrize("product", ["v1", "v2", "v3", "lab"])
@pytest.mark.parametrize("ratio", ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9"])
def test_ratio_presets_are_not_fixed_pixel_requests(client, product, ratio):
    from app.services.canvas_intent import exact_canvas_size
    client._request.side_effect = {
        "v1": [{"id": "session"}, {"id": "job"}], "v2": [RUN], "lab": [SESSION],
        "v3": [{"metadata": {"current_operation": {"operation_id": "op"}}}],
    }[product]
    client.call("alchemy_generate_workbench", selection(product, ratio))
    body = client._request.call_args.args[2]
    if product == "lab":
        assert body["aspect_ratio"] == {"1:1": "square", "2:3": "portrait", "3:2": "landscape"}.get(ratio, ratio)
    elif product == "v1":
        assert body["size_mode"] == "aspect" and body["size"] == exact_canvas_size(ratio)
    elif product == "v2":
        assert "size" not in body["output"] and body["output"]["aspect_ratio"] == exact_canvas_size(ratio)
    else:
        assert body["metadata"] == body["auto_generate"]["metadata"]
        assert body["metadata"]["requested_image_size"] == exact_canvas_size(ratio)
