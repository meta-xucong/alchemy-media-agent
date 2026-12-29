"""Public developer boundary tests with only synthetic accounts and local stubs."""
import json

import httpx
import pytest

from original_fixture import PNG
from test_api_access_keys import create, headers, native


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/v2/runtime/model-settings"), ("GET", "/api/v2/task-queue/status"),
    ("POST", "/api/v2/resource-providers/p/sync"), ("POST", "/api/v2/veyra/session-cookie"),
    ("POST", "/api/v2/future/control"), ("DELETE", "/v1/image/jobs/job_a"),
    ("PUT", "/api/lab/unknown"), ("POST", "/api/access/capabilities"),
])
def test_only_product_operations_can_be_delegated(method, path):
    from app.api_access import key_allows
    assert not key_allows(method, path, ["v1", "v2", "v3", "lab"])


def test_v3_upload_role_diagnostics_for_legacy_clients(native):
    key = create(native, "session-admin")["secret"]
    for lang, hint in [("en", "omit"), ("zh", "省略")]:
        response = native.client.post("/api/v3/creative-agent/uploads",
            headers={**headers(key), "Accept-Language": lang},
            json={"filename": "s.png", "mime_type": "image/png", "size_bytes": 123, "role": "secret-role"})
        assert response.status_code == 400 and "secret-role" not in response.text
        d = response.json()["diagnostic"]
        assert d["code"] == "v3_upload_role_invalid" and d["action"] == "fix_request"
        assert d["fields"][0]["path"] == "body.role"
        assert hint in d["message"].lower()


def test_admin_key_and_catalog_grant_are_account_limited(native, monkeypatch):
    key = create(native, "session-admin")["secret"]
    monkeypatch.setattr(native.main, "_v3_job_owner_id", lambda job:101)
    monkeypatch.setattr(native.main.v3_route_handlers, "get_job_export", lambda job:{
        "manifest":{"generated_assets":[{"output_id":"out_1","file_path":"private","download_url":"external"}]}})
    path = "/api/v3/creative-agent/jobs/job_a/export"
    assert native.client.get(path,headers=headers(key)).status_code == 404
    res = native.client.get(path,headers=headers(create(native)["secret"]))
    assert res.status_code == 200
    assert res.json()["manifest"]["generated_assets"] == [
        {"output_id":"out_1","download_url":"/api/v3/creative-agent/outputs/out_1/download"}]


def test_bridge_strips_untrusted_identity_and_cookie(native, monkeypatch):
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET","offline-test")
    captured = {}
    async def send(_self, _method, _url, **opts):
        captured.update(opts["headers"])
        return httpx.Response(200,json={"run_id":"r"})
    monkeypatch.setattr(httpx.AsyncClient, "request", send)
    key = create(native)["secret"]
    h = dict(headers(key), cookie="private", **{"X-Alchemy-Access-Extra":"untrusted"})
    assert native.client.get("/api/v2/creative/submissions/12345678-1234-4123-a123-1234567890ab",headers=h).status_code==200
    assert not {"cookie","x-alchemy-access-extra","authorization"}.intersection(str(k).lower() for k in captured)


RUN = "/api/v2/creative/runs"
PRIVATE = "private-validation-sample"


@pytest.mark.parametrize("query", ["", "?direct=true", "?direct=false", "?direct=1&direct=0&version=2"])
def test_key_download_stays_on_origin_even_after_media_sync(native, monkeypatch, query):
    from urllib.parse import parse_qs, urlsplit

    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "offline-test")
    path = "/api/v2/outputs/out_old/download"
    requests = []

    async def send(client, verb, url, **opts):
        assert not client.follow_redirects and verb == "GET"
        params = parse_qs(urlsplit(url).query)
        requests.append(params)
        if params.get("direct") != ["true"]:
            return httpx.Response(302, headers={"Location": "https://media.invalid/private"})
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=PNG)

    monkeypatch.setattr(httpx.AsyncClient, "request", send)
    key = create(native)["secret"]
    response = native.client.get(path + query, headers=headers(key), follow_redirects=False)
    assert response.status_code == 200 and response.content == PNG
    assert response.headers["x-alchemy-original-bytes"] == str(len(PNG))
    assert response.headers["x-request-id"] and "location" not in response.headers
    assert requests == [{"direct": ["true"], **({"version": ["2"]} if "version" in query else {})}]
    browser = native.client.get(path + query, headers=headers(), follow_redirects=False)
    assert browser.status_code == 200 and browser.content == PNG
    assert "location" not in browser.headers
    assert requests[1:] == requests[:1]


def test_browser_original_does_not_forward_a_legacy_redirect(native, monkeypatch):
    async def redirect(client, verb, url, **opts):
        assert not client.follow_redirects
        return httpx.Response(302, headers={"Location": "https://media.invalid/private"})

    monkeypatch.setattr(httpx.AsyncClient, "request", redirect)
    result = native.client.get("/api/v2/outputs/out_old/download", headers=headers(), follow_redirects=False)
    assert result.status_code == 502 and "location" not in result.headers
    assert "media.invalid" not in result.text


def test_unexpected_download_redirect_never_exposes_location_or_repeats(proxy):
    result = proxy(httpx.Response(302, headers={"Location": "https://media.invalid/" + PRIVATE}),
                   path="/api/v2/outputs/out_a/download", follow_redirects=False)
    assert result.status_code == 502 and "location" not in result.headers
    diagnostic = result.json()["diagnostic"]
    assert diagnostic["code"] == "v2_download_redirect"
    assert diagnostic["request_id"] == result.headers["x-request-id"]
    assert diagnostic["action"] == "retry_read"


@pytest.fixture
def proxy(native, monkeypatch):
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "offline-test")
    key = create(native)["secret"]
    calls = []

    def request(reply, method="GET", path=RUN + "/run_a", **kwargs):
        async def send(_self, verb, _url, **opts):
            calls.append(verb)
            if isinstance(reply, Exception):
                raise reply
            return reply
        monkeypatch.setattr(httpx.AsyncClient, "request", send)
        count = len(calls)
        response = native.client.request(method, path, headers=headers(key), **kwargs)
        assert calls[count:] == [method]
        assert key not in response.text and PRIVATE not in response.text
        return response

    return request


def test_identity_and_ambiguous_headers_do_not_dispatch(native):
    key = create(native)["secret"]
    for auth, code in [
        (headers("alk_live_bad"), "api_key_invalid"),
        ({"X-API-Key": key}, "invalid_authorization"),
        ({"Authorization": "Basic " + key}, "invalid_authorization"),
        (list(headers(key).items()) + [("Authorization", "Bearer session-a")], "invalid_authorization"),
        (list(headers(key).items()) + [("Idempotency-Key", "a"), ("Idempotency-Key", "b")], "invalid_submission_id"),
    ]:
        res = native.client.post(RUN + "/async", headers=auth, json={})
        assert res.status_code in {401, 422}
        data = res.json()["diagnostic"]
        assert data["code"] == code and key not in res.text and data["hint"]
        assert data["request_id"] == res.headers["x-request-id"]
    res = native.client.get("/api/v2/task-queue/status", headers=headers(key))
    assert res.status_code == 403 and res.json()["diagnostic"]["action"] == "check_access"


def test_validation_shows_locations_not_values(proxy):
    bad = [{"type": "string_too_long", "loc": ["body", "assets", 0, "note"],
            "input": PRIVATE, "msg": PRIVATE, "ctx": {"max_length": 80, "secret": PRIVATE}},
           {"type": "missing", "loc": ["body", "prompt"], "input": PRIVATE}]
    r = proxy(httpx.Response(422, json={"detail": bad}), "POST", RUN + "/async", json={})
    d = r.json()["diagnostic"]
    assert isinstance(r.json()["detail"], list)
    assert d["fields"][0]["path"] == "body.assets[0].note"
    assert "80" in d["fields"][0]["reason"] and d["fields"][1]["path"] == "body.prompt"
    assert d["fields"][0]["limit"] == 80 and "limit" not in d["fields"][1]
    assert PRIVATE not in json.dumps(d)
    assert d["stage"] == "validation" and d["action"] == "fix_request"
    assert d["product"] == "v2" and d["http_status"] == 422


def test_field_bounds_are_only_finite_public_constraints():
    from app.developer_api import _fields
    from app.developer_messages import translate
    fields = _fields([{"type": kind, "loc": ["body", "count"], "ctx": {key: n, "secret": PRIVATE}}
                      for kind, key, n in [
                          ("greater_than_equal", "ge", 1), ("less_than", "lt", 0.5),
                          ("greater_than", "gt", 0), ("too_short", "min_length", 2),
                          ("less_than_equal", "le", PRIVATE), ("greater_than_equal", "ge", False),
                          ("less_than", "lt", float("inf")), ("missing", "le", 22),
                      ]])
    assert [f.get("limit") for f in fields] == [1, 0.5, 0, 2, None, None, None, None]
    diagnostic = {"fields": fields, "code": "request_validation_error", "action": "fix_request"}
    translate(diagnostic)
    assert diagnostic["fields"][0]["reason"] == "Minimum 1"
    assert diagnostic["fields"][2]["reason"].endswith(" 0")
    assert PRIVATE not in json.dumps(diagnostic, allow_nan=False)


@pytest.mark.parametrize("reply,status,code,action", [
    (httpx.Response(422, json={"detail": "Idempotency-Key must be a UUIDv4. " + PRIVATE}),
     422, "invalid_submission_id", "fix_request"),
    (httpx.Response(409, json={"detail": "This Idempotency-Key already belongs to a different request."}),
     409, "idempotency_conflict", "check_original"),
    (httpx.Response(429, json={"detail": {"error_code": "task_queue_full", "message": PRIVATE}},
                    headers={"Retry-After": "30"}), 429, "task_queue_full", "check_original"),
    (httpx.Response(413, text=PRIVATE), 413, "request_too_large", "fix_request"),
    (httpx.Response(502, html=PRIVATE), 502, "bad_gateway", "check_original"),
    (httpx.Response(200, html=PRIVATE), 502, "v2_invalid_response", "check_original"),
    (httpx.Response(202, content=b'{"run_', headers={"Content-Type": "application/json"}),
     502, "v2_invalid_response", "check_original"),
    (httpx.ReadTimeout(PRIVATE), 504, "v2_proxy_timeout", "check_original"),
    (ValueError(PRIVATE), 500, "internal_error", "check_original"),
])
def test_no_repost_on_ambiguous_submission(proxy, reply, status, code, action):
    res = proxy(reply, "POST", RUN + "/async", json={})
    assert res.status_code == status
    d = res.json()["diagnostic"]
    assert (d["code"], d["action"]) == (code, action)
    assert d["request_id"] == res.headers["x-request-id"] and d["message"] and d["hint"]
    if status == 429:
        assert d["retry_after_seconds"] == int(res.headers["retry-after"]) == 30
    if status == 422:
        assert isinstance(res.json()["detail"], str) and "crypto.randomUUID()" in res.json()["detail"]


def test_failed_job_with_success_http_and_review_only(proxy):
    output = {"output_id": "out_a", "review": {"decision": "failed"}}
    job = {"job_id": "job_a", "outputs": [output], "status": "succeeded"}
    body = {"run_id": "run_a", "status": "completed", "generation_jobs": [job]}
    ok = proxy(httpx.Response(200, json=body))
    assert ok.json() == body
    job.update(status="failed", error={"error_code": "provider_timeout", "detail": {"traceback": PRIVATE},
                                       "message": PRIVATE})
    body.update(status="failed", next_actions=[PRIVATE])
    r = proxy(httpx.Response(200, json=body))
    assert r.status_code == 200
    d = r.json()["diagnostic"]
    assert d["code"] == "provider_timeout" and d["task_id"] == "run_a"
    assert d["request_id"] != ok.headers["x-request-id"]
    assert r.json()["generation_jobs"][0]["outputs"] == [output]


@pytest.mark.parametrize("code", ["v2_edit_source_required", "v2_edit_source_unavailable",
                                  "v2_reference_unavailable", "v2_reference_not_bound"])
@pytest.mark.parametrize("method,status", [("POST", 202), ("GET", 200)])
def test_v2_binding_failure_keeps_safe_targeted_advice(proxy, code, method, status):
    body = {"run_id": "run_a", "status": "failed", "failure_code": code,
            "generation_jobs": [], "next_actions": [PRIVATE]}
    response = proxy(httpx.Response(status, json=body), method=method,
                     path=RUN if method == "POST" else RUN + "/run_a?view=compact")
    task = response.json()
    diag = task["diagnostic"]
    assert response.status_code == status and diag["code"] == code
    assert diag["task_id"] == "run_a" and task["next_actions"] == [diag["message"]]
    if code == "v2_reference_not_bound":
        assert diag["stage"] == "planning" and diag["action"] == "check_original"
    else:
        assert diag["stage"] == "validation" and diag["action"] == "fix_request"
        field = "edit_source_asset_id" if "edit_source" in code else "assets"
        assert diag["fields"][0]["path"] == "body." + field
        assert field in diag["hint"]


def test_v2_legacy_edit_failure_english_and_untrusted_text():
    from app.developer_api import _project
    legacy = "请上传并选定要修改的原图，或选用一张历史图片。若要生成新图，请写明新图需求。"
    scope = {"method": "GET", "path": RUN + "/run_a", "headers": [(b"accept-language", b"en-US")]}
    body = {"run_id": "run_a", "status": "failed", "generation_jobs": [], "next_actions": [legacy]}
    def project(data):
        result = _project(json.dumps(data).encode(), 200, {}, scope, "v2", "req1")
        return json.loads(result.body)
    result = project(body)
    d = result["diagnostic"]
    assert d["code"] == "v2_edit_source_required" and "edit_source_asset_id" in d["hint"]
    assert d["message"].isascii() and d["fields"][0]["reason"].isascii()
    assert result["next_actions"] == [d["message"]]
    forged = project({**body, "next_actions": [legacy + PRIVATE], "failure_code": PRIVATE})
    assert forged["diagnostic"]["code"] == "task_failed" and PRIVATE not in json.dumps(forged)
    child = project({**body, "failure_code": "v2_edit_source_required", "generation_jobs": [
        {"status": "failed", "error": {"error_code": "provider_timeout"}}]})
    assert child["diagnostic"]["code"] == "provider_timeout"
    assert child["diagnostic"]["action"] == "check_original"


def test_original_is_not_reencoded_or_wrapped(proxy):
    response = proxy(httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"}),
                     path="/api/v2/outputs/out_a/download")
    assert response.content == PNG and response.headers["content-type"] == "image/png"
    assert "no-store" in response.headers["cache-control"]


@pytest.mark.parametrize("body", [
    {"id": "a", "status": "generating", "error": {"detail": {"state": "billing_finalization_paused"}}},
    {"run_id": "a", "status": "failed", "generation_jobs": [
        {"status": "failed", "error": {"detail": {"state": "billing_finalization_paused"}}}]},
    {"job_id": "a", "status": "generated", "metadata": {"image_billing": {"status": "pending", "resume_required": True}}},
    {"session": {"id": "a", "status": "running", "variants": [
        {"status": "running", "error": {"detail": {"state": "billing_finalization_paused"}}}]}},
])
def test_paused_settlement_is_not_a_reason_to_regenerate(body):
    from app.developer_api import _task_issue
    assert _task_issue(body) == ("billing_finalization_paused", "a")


def test_lab_partial_and_legacy_error_are_safe():
    from app.developer_api import _task_issue
    error = {"code": "internal", "message": PRIVATE, "detail": {"reason": PRIVATE, "traceback": PRIVATE}}
    data = {"session": {"id": "s1", "status": "partial_success", "errors": [error],
                        "progress": {"message": PRIVATE}}, "board": {"errors": [error.copy()]}}
    assert _task_issue(data) == ("task_partial", "s1")
    assert PRIVATE not in str(data)


def test_lost_receipt_and_large_success_are_read_only(proxy):
    missing = proxy(httpx.Response(404, json={"detail": {"error_code": "submission_not_found"}}),
                    path="/api/v2/creative/submissions/12345678-1234-4123-a123-1234567890ab")
    assert missing.json()["diagnostic"]["action"] == "check_original"
    large = {"run_id": "r", "status": "completed", "full": "a" * 1_100_000}
    assert proxy(httpx.Response(200, json=large)).json() == large


def test_non_key_browser_keeps_native_shape(native, monkeypatch):
    from fastapi.responses import JSONResponse
    async def upstream(*args):
        return JSONResponse({"detail": "browser"}, status_code=422)
    monkeypatch.setattr(native.main, "_proxy_v2_request", upstream)
    res = native.client.get(RUN + "/r", headers=headers())
    assert res.json() == {"detail": "browser"}
    assert "x-request-id" not in res.headers


@pytest.mark.parametrize("lang", ["zh-CN","en"])
@pytest.mark.parametrize("path,body,field,hint", [
    ("/v1/sessions/session1/messages",
     {"target":"image", "text":"demo", "preferences":{"target_count":0}},
     "body.preferences.target_count", "preferences.count"),
    ("/api/v3/creative-agent/projects/project1/jobs",
     {"user_input":"demo","metadata":{"requested_image_size":"1152x1536"},
      "auto_generate":{"metadata":{"require_real_images":True},"image_options":{"size":"1024x1024"}}},
     "body.auto_generate.image_options.size", "image_options.size"),
])
def test_misplaced_and_conflicting_choices_stop_before_admission(native, monkeypatch, lang, path, body, field, hint):
    def forbidden(*args, **kwargs):
        pytest.fail("An invalid request must not open a job, queue work or reach settlement")
    monkeypatch.setattr(native.main, "_require_v3_project_visible", lambda *_: 101)
    monkeypatch.setattr(native.main, "_admit_v1_image", forbidden)
    monkeypatch.setattr(native.main.v3_route_handlers, "begin_project_planning_operation", forbidden)
    monkeypatch.setattr(native.main, "_start_v3_project_planning_background", forbidden)
    key = native.store.create(101, "rejections", ["v1", "v3"])["secret"]
    res = native.client.post(path, headers={**headers(key), "Accept-Language":lang}, json=body)
    assert res.status_code == 422
    diagnostic = res.json()["diagnostic"]
    assert diagnostic["action"] == "fix_request"
    assert diagnostic["fields"][0]["path"] == field
    assert hint in diagnostic["fields"][0]["reason"]


def test_public_resources_track_the_actual_downloads(native):
    import hashlib
    import re
    auth = headers(create(native)["secret"])
    resources = native.client.get("/api/access/capabilities", headers=auth).json()
    files = {"developer_guide":"ALCHEMY_DEVELOPER_API.md","developer_guide_en":"ALCHEMY_DEVELOPER_API.en.md",
             "openapi":"ALCHEMY_OPENAPI.json", "developer_kit":"alchemy-developer-kit.zip"}
    for field, name in files.items():
        version = hashlib.sha256((native.main.STATIC_DIR / "downloads" / name).read_bytes()).hexdigest()[:16]
        assert resources[field] == f"/static/downloads/{name}?v={version}"
        assert native.client.get(resources[field]).status_code == 200
    for field in ("developer_guide","developer_guide_en"):
        text = native.client.get(resources[field]).text
        links = re.findall(r"https://alchemy\.aiself\.vip(/[^)\s]+alchemy-developer-kit\.zip)", text)
        assert links and "/static/downloads/alchemy-developer-kit.zip" not in links
        for url in links:
            res = native.client.get(url, follow_redirects=False)
            assert res.status_code == 307 and res.headers["location"] == resources["developer_kit"]
            assert "no-store" in res.headers["cache-control"]
    assert native.client.get("/static/downloads/alchemy-developer-kit.zip").status_code == 200


def test_public_guide_and_recovery_spec_are_reachable(native):
    from pathlib import Path
    import yaml
    key = create(native)["secret"]
    capabilities = native.client.get("/api/access/capabilities", headers=headers(key)).json()
    link = capabilities["developer_guide"]
    guide = native.client.get(link)
    assert guide.status_code == 200
    assert "X-Request-ID" in guide.text and "ALCHEMY_API_KEY" in guide.text
    assert link in native.client.get("/api-access").text
    path = Path(__file__).resolve().parents[1] / "custom_media_agent_2_0_docs/specs/openapi.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    from app.api_access import key_allows
    for verb, route in [
        ("post", "/uploads"), ("put", "/uploads/{asset_id}/content"),
        ("post", "/uploads/{asset_id}/complete"), ("get", "/uploads/{asset_id}"),
        ("post", "/prompt-cases/search"), ("post", "/creative/runs/async"),
        ("get", "/creative/submissions/{submission_id}"), ("get", "/creative/runs/{run_id}"),
        ("get", "/outputs/{output_id}/download"),
    ]:
        assert spec["paths"][route][verb]["security"] == [{"ApiKey": []}]
        path = route.format(asset_id="asset1", run_id="run1", submission_id="submission1", output_id="out1")
        assert key_allows(verb.upper(), "/api/v2" + path, ["v2"])
    schemas = spec["components"]["schemas"]
    assets = schemas["CreateCreativeRunRequest"]["properties"]["assets"]["items"]["oneOf"]
    assert {"type": "string"} in assets
    assert {"$ref": "#/components/schemas/CreativeRunAssetInput"} in assets
    item = schemas["CreativeRunAssetInput"]
    assert item["required"] == ["asset_id"]
    assert "extract_content" in item["properties"]["reference_mode"]["enum"]
    assert "notes" in item["properties"]
    parameter = spec["components"]["parameters"]["SubmissionKey"]
    assert parameter["name"] == "Idempotency-Key" and parameter["required"] is False
    for endpoint in ("/creative/runs", "/creative/runs/async", "/image/jobs",
                     "/outputs/{output_id}/revisions", "/outputs/{output_id}/revisions/async"):
        operation = spec["paths"][endpoint]["post"]
        assert operation["security"] == [{"ApiKey": []}]
        assert {"$ref": "#/components/parameters/SubmissionKey"} in operation["parameters"]
        assert "409" in operation["responses"] and "422" in operation["responses"]
        assert key_allows("POST", "/api/v2" + endpoint.format(output_id="out1"), ["v2"])
    recovery = spec["paths"]["/creative/submissions/{submission_id}"]
    receipt = recovery["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    assert receipt["oneOf"] == [{"required": ["run_id"]}, {"required": ["job_id"]}]
    assert list(recovery) == ["get"]
    assert set(recovery["get"]["responses"]) == {"200", "401", "404", "422"}
    download = spec["paths"]["/outputs/{output_id}/download"]["get"]
    direct, = [p for p in download["parameters"] if p["name"] == "direct"]
    assert direct["in"] == "query" and direct["schema"] == {"type": "boolean", "default": True}


def test_template_rule_preserves_the_public_type_and_correct_entry_point(proxy):
    detail = [{"type": "template_requires_creative_run", "loc": ["body"], "input": PRIVATE}]
    res = proxy(httpx.Response(422, json={"detail": detail}), "POST", "/api/v2/image/jobs", json={})
    assert res.json()["detail"][0]["type"] == detail[0]["type"]
    d = res.json()["diagnostic"]
    assert d["code"] == detail[0]["type"]
    assert "POST /api/v2/creative/runs/async" in d["message"]


def test_auth_failure_without_key_and_retry_after_read(native, proxy):
    res = native.client.get("/api/access/capabilities")
    assert res.status_code == 401 and res.json()["diagnostic"]["action"] == "check_access"
    busy = proxy(httpx.Response(503, json={"detail": {"error_code": "local_database_busy"}},
                                headers={"Retry-After": "5"}))
    assert busy.json()["diagnostic"]["action"] == "retry_read"
    assert busy.headers["retry-after"] == "5"


@pytest.mark.parametrize("reason", ["codex_image_tool_arguments_rejected", "api_not_submitted", "api_execution_unknown"])
def test_preserve_legacy_v2_workbench_attention(proxy, reason):
    job = {"status": "failed", "error": {"error_code": "bridge_terminal", "message": PRIVATE,
                                          "detail": {"attention_code": reason}}}
    data = {"run_id": "run_a", "status": "failed", "generation_jobs": [job]}
    result = proxy(httpx.Response(200, json=data)).json()
    err = result["generation_jobs"][0]["error"]
    assert err["error_code"] == "bridge_terminal"
    assert err["detail"]["attention_code"] == reason
    assert result["diagnostic"]["code"] == "bridge_" + reason
    assert result["diagnostic"]["message"] == err["message"]


@pytest.mark.parametrize("language,expected", [("zh", "画幅"), ("en", "aspect ratio")])
@pytest.mark.parametrize("legacy", [False, True])
def test_v2_terminal_canvas_diagnostic_matches_failed_child(language, expected, legacy):
    from app.developer_api import _project
    state = "bridge_canvas_mismatch"
    job = {"job_id": "job_a", "run_id": "run_a", "status": "failed", "error": {
        "error_code": "bridge_terminal", "retryable": False, "message": PRIVATE,
        "detail": {"state": state, "raw": PRIVATE}}}
    run = {"run_id": "run_a", "status": "failed", "failure_code": None if legacy else state,
           "next_actions": [PRIVATE], "generation_jobs": [job]}
    scope = {"method": "GET", "path": RUN + "/run_a",
             "headers": [(b"accept-language", language.encode())]}

    def read():
        result = _project(json.dumps(run).encode(), 200, {}, scope, "v2", "request_id")
        assert result.status_code == 200 and PRIVATE not in result.body.decode()
        return json.loads(result.body)

    data = read()
    d = data["diagnostic"]
    assert d["code"] == data["failure_code"] == state and d["stage"] == "delivery"
    assert d["task_id"] == "run_a" and d["action"] == "check_original" and expected in d["message"]
    err = data["generation_jobs"][0]["error"]
    assert err["error_code"] == "bridge_terminal" and err["retryable"] is False
    assert err["message"] == d["message"] == data["next_actions"][0]
    job["run_id"] = "run_b"
    assert read()["diagnostic"]["code"] == "bridge_terminal"
    job["run_id"] = "run_a"
    job["error"]["detail"]["state"] = "other_internal_state"
    assert read()["diagnostic"]["code"] == "bridge_terminal"


def test_v3_terminal_planning_preserves_code():
    from app.developer_api import _task_issue
    op = {"terminal": True, "state": "failed", "operation_id": "op_x", "failure_code": "planning_request_invalid"}
    assert _task_issue(op) == ("planning_request_invalid", "op_x")


def test_v3_source_guidance_needs_a_terminal_original_planning_receipt():
    from app.developer_api import _project, _task_issue
    code = "source_image_required"
    op = {"terminal": True, "state": "planning_failed", "operation_id": "op_x", "failure_code": code}
    failure = {"failure_code": code, "status": "blocked", "owner": "v3_product_api_runtime",
               "failure_family": "capability_activation", "provider_request_started": False}
    job = {"job_id": "job_x", "status": "blocked", "metadata": {"generation_lifecycle_failure": failure}}
    for response in (op, {"metadata": {"current_operation": op}}, job):
        scope = {"method": "GET", "path": "/api/v3/creative-agent/jobs/job_x",
                 "headers": [(b"accept-language", b"en-US")]}
        diagnostic = json.loads(_project(json.dumps(response).encode(), 200, {}, scope, "v3", "req1").body)["diagnostic"]
        assert diagnostic["code"] == code and diagnostic["stage"] == "planning"
        assert diagnostic["action"] == "fix_request" and "original image" in diagnostic["message"]
    failure["provider_request_started"] = True
    assert _task_issue(job, "v3") == ("task_blocked", "job_x")
    assert _task_issue({"status": "failed", "error": {"code": code}}, "v1") == ("task_failed", None)
    assert _task_issue({**op, "terminal": False, "state": "planning"}, "v3") is None


@pytest.mark.parametrize("getter,route", [("get_asset", "/v1/assets/a"), ("get_lab_upload", "/api/lab/uploads/a")])
def test_api_key_cannot_claim_unattributed_browser_upload(native, monkeypatch, getter, route):
    from types import SimpleNamespace
    asset = SimpleNamespace(asset_id="a", veyra_user_id=None)
    monkeypatch.setattr(native.main, getter, lambda name: asset)
    auth = headers(create(native)["secret"])
    assert native.client.get(route, headers=auth).status_code == 403
    assert native.client.get(route, headers=headers()).status_code == 200
    asset.veyra_user_id = 101
    assert native.client.get(route, headers=auth).status_code == 200
    asset.veyra_user_id = 202
    assert native.client.get(route, headers=auth).status_code == 403


def test_lab_reference_rejected_before_admission(native, monkeypatch):
    from app.services import alchemy_lab as lab
    from app.services import alchemy_lab_reference_policy as policy
    from types import SimpleNamespace

    def unexpected(*args, **kwargs):
        pytest.fail("No Lab work should be admitted")

    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", SimpleNamespace(acquire=unexpected))
    monkeypatch.setattr(policy, "get_lab_upload", lambda _: SimpleNamespace(veyra_user_id=101, status="stored"))
    result = native.client.post("/api/lab/rare-style-explorer/sessions", headers=headers(create(native)["secret"]),
                                json={"idea": "test", "reference_assets": [{"asset_id": "a"}]})
    assert result.status_code == 422
    assert result.json()["diagnostic"]["fields"][0]["path"] == "body.reference_assets[0].asset_id"


def test_missing_reference_index_is_reported_by_gateway(proxy):
    detail = {"error_code": "asset_not_ready", "fields": [
        {"loc": ["body", "input_images", 1, "asset_id"], "type": "asset_not_ready"}
    ]}
    result = proxy(httpx.Response(422, json={"detail": detail}), "POST", "/api/v2/image/jobs", json={})
    d = result.json()["diagnostic"]
    assert d["code"] == "asset_not_ready"
    assert d["fields"][0]["path"] == "body.input_images[1].asset_id"


def test_lab_valid_reference_checked_only_before_first_admission(monkeypatch, tmp_path):
    import asyncio
    from app.services.alchemy_lab_uploads_models import LabAssetConsent, LabUploadedAsset
    from threading import BoundedSemaphore
    from app.services import alchemy_lab as lab
    from app.services import alchemy_lab_reference_policy as policy

    scheduled = []
    reads = []
    store = lab.AlchemyLabStore(tmp_path / "lab.sqlite3")
    capacity = BoundedSemaphore(1)
    monkeypatch.setattr(lab, "lab_store", store)
    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", capacity)
    monkeypatch.setattr(lab, "_should_run_inline", lambda _: False)

    def schedule(session_id, **kwargs):
        scheduled.append(session_id)
        capacity.release()

    def upload(asset_id):
        reads.append(asset_id)
        return LabUploadedAsset(asset_id=asset_id, filename="test.png", size_bytes=10, mime_type="image/png",
                                status="ready", veyra_user_id=101, created_at="t", updated_at="t",
                                role="subject_reference", consent=LabAssetConsent(user_confirmed_rights=True))

    monkeypatch.setattr(policy, "lab_uploaded_asset_path", lambda _: tmp_path / "test.png")
    monkeypatch.setattr(lab, "_schedule_exploration_session", schedule)
    monkeypatch.setattr(policy, "get_lab_upload", upload)
    body = lab.ExplorationRequest(idea="test", reference_assets=[{"asset_id": "a"}], target_count=1)
    options = dict(veyra_user_id=101, submission_id="12345678-1234-4123-a123-1234567890ab", require_owned_references=True)

    async def exercise():
        first = await lab.create_exploration_session(body, **options)
        monkeypatch.setattr(policy, "get_lab_upload", lambda _: pytest.fail("A replay cannot revalidate an old upload"))
        assert (await lab.create_exploration_session(body, **options)).id == first.id
        assert scheduled == [first.id] and reads == ["a"]

    asyncio.run(exercise())


def test_v1_unavailable_provider_is_a_terminal_diagnostic():
    from app.developer_api import _task_issue
    assert _task_issue({"id": "job_a", "status": "provider_not_configured"}) == ("provider_not_configured", "job_a")


def test_successful_task_read_correlates_size_without_logging_input(proxy, caplog):
    import logging
    with caplog.at_level(logging.INFO, logger="app.developer_api"):
        result = proxy(httpx.Response(200, json={"status": "completed", "run_id": "run_a", "full": "x" * 174000}),
                       path=RUN + "/run_a?test=" + PRIVATE)
    logs = "\n".join(r.getMessage() for r in caplog.records if r.name == "app.developer_api")
    assert result.headers["x-request-id"] in logs
    assert f"bytes={len(result.content)}" in logs and "elapsed_ms=" in logs and "status=200" in logs
    assert PRIVATE not in logs and "alk_live_" not in logs and "run_a" not in logs
