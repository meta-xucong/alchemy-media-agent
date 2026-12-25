"""Read-only integration of the catalog timing boundary with the real gateway."""
import logging
import re
import ssl

import httpx
import pytest
from fastapi.testclient import TestClient


PATH = "/api/v2/prompt-cases/search"


def test_only_http_catalog_reuses_verification_settings_not_clients(monkeypatch):
    from app import main

    class LocalClient:
        def __init__(self, **options):
            self.options = options

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, url, *, content, headers):
            calls.append((self, headers))
            return httpx.Response(200, json={})

    calls = []
    monkeypatch.setattr(main.httpx, "AsyncClient", LocalClient)
    client = TestClient(main.app)
    for cookie in ("a", "b"):
        assert client.post(PATH, json={}, headers={"cookie": "account=" + cookie}).status_code == 200
    assert client.get("/api/v2/health").status_code == 200
    assert client.get("/api/v2/case-thumbnails/grid/images/demo/output.jpg").status_code == 200
    assert client.get("/api/v2/structured-templates/media/0123456789abcdef/3/sample-grid").status_code == 200
    monkeypatch.setattr(main, "_v2_proxy_target_url", lambda *_: "https://upstream.invalid" + PATH)
    assert client.post(PATH, json={}).status_code == 200
    assert len(calls) == 6
    (first, a), (second, b), (other, _), (grid, _), (sample, _), (https, _) = calls
    assert first is not second and a["cookie"] == "account=a" and b["cookie"] == "account=b"
    assert a["x-request-id"] != b["x-request-id"]
    verifier = first.options["verify"]
    assert verifier is second.options["verify"]
    assert verifier is grid.options["verify"] is sample.options["verify"]
    assert verifier.check_hostname and verifier.verify_mode == ssl.CERT_REQUIRED
    assert "verify" not in other.options and "verify" not in https.options
    assert first.options["follow_redirects"] is False


def test_catalog_correlates_timing_without_leaking_search_or_credentials(monkeypatch, caplog):
    from app import main

    sent = []
    payload = b'{"query_text":"private_query"}'

    async def reply(self, method, url, *, content, headers):
        sent.append((content, headers))
        return httpx.Response(200, content=b'{"total":0}', headers={
            "server-timing": "v2_index;dur=12.5, v2_rank;dur=6.0",
            "x-request-id": "untrusted",
        })

    monkeypatch.setattr(main.httpx.AsyncClient, "request", reply)
    client = TestClient(main.app)
    caplog.set_level(logging.INFO)
    response = client.post(PATH, content=payload, headers={"X-Request-ID": "untrusted", "cookie": "s=local"})
    assert response.status_code == 200 and response.content == b'{"total":0}'
    rid = response.headers["x-request-id"]
    assert re.fullmatch("[a-f0-9]{32}", rid)
    assert len(sent) == 1 and sent[0][0] == payload and sent[0][1]["x-request-id"] == rid
    stages = response.headers["server-timing"]
    for segment in ("gw_pre", "gw_body", "gw_forward", "gw_setup", "gw_total", "v2_index", "v2_rank"):
        assert f"{segment};dur=" in stages
    assert "private_query" not in stages and "private_query" not in caplog.text
    assert rid in caplog.text and "s=local" not in caplog.text
    second = client.post(PATH, content=payload)
    assert second.headers["x-request-id"] != rid
    assert client.get("/api/v2/health").headers["server-timing"] == "v2_index;dur=12.5, v2_rank;dur=6.0"


@pytest.mark.parametrize("stop", ["complete", "disconnect", "timeout"])
def test_upload_pause_is_not_search_time(monkeypatch, caplog, stop):
    import asyncio
    from app import main, case_search_timing

    now = [0.]
    calls, replies = [], []
    monkeypatch.setattr(case_search_timing, "perf_counter", lambda: now[0])
    caplog.set_level(logging.WARNING)

    async def fake_request(self, method, url, *, content, headers):
        calls.append(content)
        now[0] += .25
        if stop == "timeout":
            raise httpx.ReadTimeout("private_timeout")
        return httpx.Response(200, json={}, headers={"server-timing": "v2_rank;dur=10.0"})

    monkeypatch.setattr(main.httpx.AsyncClient, "request", fake_request)
    chunks = iter([{"type":"http.request", "body":b"private", "more_body":True},
                   {"type":"http.disconnect"} if stop == "disconnect"
                   else {"type":"http.request", "body":b"secret", "more_body":False}])

    async def receive():
        msg = next(chunks)
        if not msg.get("more_body"):
            now[0] += 31
        return msg

    async def send(message):
        replies.append(message)

    async def dispatch(scope, receive, send):
        from starlette.requests import Request
        from starlette.requests import ClientDisconnect
        from fastapi import HTTPException
        from starlette.responses import Response
        now[0] += .125
        try:
            out = await main._proxy_v2_request("prompt-cases/search", Request(scope, receive))
        except ClientDisconnect:
            return
        except HTTPException as exc:
            out = Response(status_code=exc.status_code)
        await out(scope, receive, send)

    scope = {"type":"http", "method":"POST", "path":PATH, "query_string":b"", "headers":[],
             "scheme":"http", "server":("localhost", 80), "state":{"developer_request_id":"a"*32}}
    asyncio.run(case_search_timing.CaseSearchTiming(dispatch)(scope, receive, send))
    assert "gw_body;dur=31000.0" in caplog.text and "private" not in caplog.text
    assert "a"*32 in caplog.text and "secret" not in caplog.text
    if stop == "disconnect":
        assert not replies and not calls and "499" in caplog.text
    else:
        assert calls == [b"privatesecret"]
        assert replies[0]["status"] == (502 if stop == "timeout" else 200)
        headers = dict(replies[0]["headers"])
        assert headers[b"x-request-id"] == b"a"*32
        assert b"gw_forward;dur=250.0" in headers[b"server-timing"]
        assert b"gw_pre;dur=125.0" in headers[b"server-timing"]
        assert b"gw_total;dur=31375.0" in headers[b"server-timing"]
