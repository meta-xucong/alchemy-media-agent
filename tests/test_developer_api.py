"""Public developer boundary tests with only synthetic accounts and local stubs."""
import httpx
import pytest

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
    assert d["stage"] == "validation" and d["action"] == "fix_request"
    assert d["product"] == "v2" and d["http_status"] == 422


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


def test_binary_is_not_decoded_or_wrapped(proxy):
    response = proxy(httpx.Response(200, content=b"bytes", headers={"Content-Type": "image/png"}),
                     path="/api/v2/outputs/out_a/download")
    assert response.content == b"bytes" and response.headers["content-type"] == "image/png"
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
