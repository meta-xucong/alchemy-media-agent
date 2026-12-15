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
