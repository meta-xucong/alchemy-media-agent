"""Key preferences apply to one read through the gateway, never to generation."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest

from app.services.api_keys import ApiKeyStore
from test_api_access_keys import create, headers, native


def mode_route(result):
    return f"/api/access/keys/{result['key']['id']}/v2-response-mode"


def test_key_preference_is_owner_only_and_does_not_rotate(native):
    issued = create(native)
    token = issued["secret"]
    path = mode_route(issued)
    assert issued["key"]["v2_response_mode"] == "compact"
    for who, write, status in (("session-a", False, 403), ("session-b", True, 404), (token, True, 403)):
        res = native.client.put(path, headers=headers(who, write=write), json={"mode": "full"})
        assert res.status_code == status
    evil = {**headers(write=True), "Origin": "https://different.test"}
    assert native.client.put(path, json={"mode": "full"}, headers=evil).status_code == 403
    for body in ({"mode": "other"}, {"mode": "full", "owner_id": 101}):
        assert native.client.put(path, headers=headers(write=True), json=body).status_code == 422
    assert native.store.resolve(token)["v2_response_mode"] == "compact"
    for mode in ("full", "full", "compact"):
        res = native.client.put(path, headers=headers(write=True), json={"mode": mode})
        assert res.status_code == 200 and token not in res.text
        assert res.json()["key"] == {**issued["key"], "v2_response_mode": mode}
        assert ApiKeyStore(native.store.path, clock=native.store.clock).resolve(token)["v2_response_mode"] == mode
        for endpoint, auth in (("keys", "session-a"), ("admin/keys", "session-admin")):
            listed = native.client.get("/api/access/" + endpoint, headers=headers(auth))
            assert listed.json()["items"][0]["v2_response_mode"] == mode and token not in listed.text


def test_key_mode_is_restricted_to_live_v2_keys(native):
    def change(key):
        return native.client.put(mode_route(key), headers=headers(write=True), json={"mode": "compact"})
    assert native.client.post("/api/access/keys", headers=headers(write=True),
                              json={"v2_response_mode": "small"}).status_code == 422
    limited = native.store.create(101, "legacy", surfaces=["v3"])
    assert change(limited).status_code == 409
    expired = native.store.create(101, "temp", expires_in_days=30)
    native.clock[0] += 32 * 86400
    assert change(expired).status_code == 409
    revoked = create(native)
    native.store.revoke(revoked["key"]["id"], owner_id=101, actor_id=101)
    assert change(revoked).status_code == 409


def test_existing_database_stays_full_across_concurrent_opens(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    token = "alk_live_" + "Z" * 43
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE access_keys (
            id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
            digest TEXT UNIQUE NOT NULL, masked TEXT NOT NULL,
            created_at REAL NOT NULL, expires_at REAL NOT NULL,
            revoked_at REAL, revoked_by INTEGER, last_used_at REAL,
            request_count INTEGER NOT NULL DEFAULT 0, surfaces TEXT NOT NULL)""")
        db.execute("""INSERT INTO access_keys
            (id,owner_id,name,digest,masked,created_at,expires_at,request_count,surfaces)
            VALUES ('key_a',101,'old',?,'***',1,0,36,'["v2"]')""", (hashlib.sha256(token.encode()).hexdigest(),))
    with ThreadPoolExecutor(max_workers=5) as pool:
        identities = list(pool.map(lambda _: ApiKeyStore(path).resolve(token), range(10)))
    assert all(i["v2_response_mode"] == "full" and i["surfaces"] == ["v2"] for i in identities)
    assert ApiKeyStore(path).list(owner_id=101)["items"][0]["request_count"] == 36


def test_real_key_resolution_and_gateway_only_default_v2_run_reads(native, monkeypatch):
    import httpx

    compact = create(native)
    full = native.client.post("/api/access/keys", headers=headers(write=True),
                              json={"v2_response_mode": "full"}).json()
    calls = []

    async def intercept(self, method, url, **kwargs):
        calls.append((method, urlsplit(url), kwargs["headers"]))
        if urlsplit(url).path.endswith("/download"):
            from original_fixture import PNG
            return httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"})
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "gateway-bridge-test")
    monkeypatch.setattr(httpx.AsyncClient, "request", intercept)
    run = "/api/v2/creative/runs/run_example"

    def get(path, token):
        res = native.client.get(path, headers=headers(token))
        assert res.status_code == 200
        if token.startswith("alk_"):
            assert "authorization" not in calls[-1][2]
        return parse_qs(calls[-1][1].query, keep_blank_values=True)

    assert get(run + "?lang=zh&x=1&x=2", compact["secret"]) == {"view": ["compact"], "lang": ["zh"], "x": ["1", "2"]}
    assert get(run + "?view=full", compact["secret"]) == {"view": ["full"]}
    assert get(run + "?view=", compact["secret"]) == {"view": [""]}
    assert get(run + "?view=compact", full["secret"]) == {"view": ["compact"]}
    assert get(run, full["secret"]).get("view", ["full"]) == ["full"]
    assert not get(run, "session-a")
    for path in ("/api/v2/templates", "/api/v2/image/jobs/job_1"):
        assert not get(path, compact["secret"])
    # Download transport and the default task view are independent.
    download = "/api/v2/outputs/out_a/download"
    for key in (compact, full):
        assert get(download, key["secret"]) == {"direct": ["true"]}
    assert get(download, "session-a") == {"direct": ["true"]}
    assert native.client.post("/api/v2/creative/runs/async", json={}, headers=headers(compact["secret"])).is_success
    assert calls[-1][1].query == ""
    for endpoint in ("creative/runs", "creative/runs/async", "image/jobs",
                     "outputs/out_a/revisions", "outputs/out_a/revisions/async"):
        for credential in (full["secret"], compact["secret"], "session-a"):
            key = "12345678-1234-4123-a123-1234567890ab"
            response = native.client.post("/api/v2/" + endpoint, json={},
                headers={**headers(credential), "Idempotency-Key": key})
            assert response.is_success
            assert calls[-1][2]["idempotency-key"] == key
            expected = "compact" if credential == compact["secret"] and endpoint != "image/jobs" else None
            assert calls[-1][2].get("x-alchemy-access-run-view") == expected
    for mode in ("full", "compact"):
        changed = native.client.put(mode_route(compact), headers=headers(write=True), json={"mode": mode})
        assert changed.is_success
        assert get(run, compact["secret"]).get("view", ["full"]) == [mode]
        assert get(run, full["secret"]).get("view", ["full"]) == ["full"]
