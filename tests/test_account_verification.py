"""Offline tests of Alchemy's read-only account verification boundary."""
import asyncio
import logging

import httpx
import pytest

from app.services import veyra_auth as bridge
from test_api_access_keys import create, headers, native


def account(owner=101, status="active", **kwargs):
    return httpx.Response(200, json={"data": {"user_id": owner, "status": status, **kwargs}},
                          headers={"Set-Cookie": "private=must-not-propagate"})


@pytest.fixture
def upstream(monkeypatch):
    monkeypatch.setattr(bridge.settings, "veyra_auth_enabled", True)
    monkeypatch.setattr(bridge.settings, "veyra_internal_token", "private-upstream-token")
    monkeypatch.setattr(bridge.settings, "veyra_sub2api_base_url", "https://accounts.test")
    calls, replies = [], []

    async def respond(request):
        calls.append(request)
        assert request.url.host == "accounts.test" and "cookie" not in request.headers
        assert request.headers["X-Veyra-Internal-Token"] == "private-upstream-token"
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return await reply()
        return reply

    monkeypatch.setattr(bridge, "_bridge_transport", lambda: httpx.MockTransport(respond))
    return calls, replies


@pytest.mark.parametrize("first", [
    httpx.ConnectTimeout("private-upstream-token"), httpx.ReadTimeout("read"),
    httpx.ReadError("reset"), httpx.RemoteProtocolError("interrupted"),
    httpx.Response(502), httpx.Response(503), httpx.Response(504),
])
def test_transient_verification_repeats_only_account_get(native, upstream, monkeypatch, first, caplog):
    key = create(native)["secret"]
    monkeypatch.setattr(native.main, "load_account", bridge.load_account)
    calls, replies = upstream
    replies.extend([first, account()])
    with caplog.at_level(logging.WARNING):
        r = native.client.get("/api/v3/creative-agent/projects", headers=headers(key))
    assert r.status_code == 200 and native.calls == [101]
    assert [(x.method, x.url.path) for x in calls] == [("GET", "/api/veyra/internal/users/101/account")] * 2
    assert "account_lookup" in caplog.text
    assert "private-upstream-token" not in caplog.text and key not in caplog.text


@pytest.mark.parametrize("failure", [
    httpx.Response(401), httpx.Response(403), httpx.Response(429),
    httpx.Response(503, headers={"Retry-After": "60"}),
    httpx.Response(200, text="invalid"), httpx.Response(200, json={"data": {"user_id": "bad"}}),
    httpx.Response(302, headers={"Location": "https://elsewhere.test/"}), httpx.PoolTimeout("busy"),
])
def test_definitive_or_invalid_answers_never_retry(upstream, failure):
    calls, replies = upstream
    replies.append(failure)
    with pytest.raises(bridge.VeyraAuthError):
        asyncio.run(bridge.load_account(101))
    assert len(calls) == 1


@pytest.mark.parametrize("last,expected", [(account(202), 403), (account(status="disabled"), 403),
                                           (httpx.ReadTimeout("private-upstream-token"), 502)])
def test_no_stale_grant_or_route_after_failure(native, upstream, monkeypatch, last, expected):
    key = create(native)["secret"]
    monkeypatch.setattr(native.main, "load_account", bridge.load_account)
    calls, replies = upstream
    replies.extend([account(), httpx.ConnectError("first"), last])
    url = "/api/v3/creative-agent/projects"
    assert native.client.get(url, headers=headers(key)).status_code == 200
    r = native.client.get(url, headers=headers(key))
    assert r.status_code == expected and native.calls == [101] and len(calls) == 3
    assert "private-upstream-token" not in r.text
    if expected == 502:
        assert r.json()["diagnostic"]["code"] == "account_verification_unavailable"


def test_original_deadline_includes_both_attempts_and_slow_reads(upstream, monkeypatch):
    calls, replies = upstream
    monkeypatch.setattr(bridge.settings, "veyra_request_timeout_seconds", 0.25)

    async def stall():
        await asyncio.sleep(4)

    async def exercise():
        replies.extend([stall, account(), stall, stall])
        assert (await bridge.load_account(101)).user_id == 101
        with pytest.raises(bridge.VeyraAuthError):
            await bridge.load_account(101)
        assert len(calls) == 4

    asyncio.run(asyncio.wait_for(exercise(), timeout=1.5))


def test_balance_reads_wallet_without_debit_or_stale_fallback(native, upstream, monkeypatch):
    key = create(native)["secret"]
    monkeypatch.setattr(native.main, "load_account", bridge.load_account)
    calls, replies = upstream
    replies.extend([account(balance="13.025"), account(), account(balance=False),
                    account(balance="NaN"), account(balance=0), account(202, balance=9)])
    url = "/api/access/balance"
    auth = {**headers(key), "Accept-Language": "en"}
    assert native.client.get(url, headers=auth).json() == {"balance": 13.025}
    for _ in range(3):
        res = native.client.get(url, headers=auth)
        assert res.status_code == 502 and "balance" not in res.json()
        assert res.json()["diagnostic"]["code"] == "balance_unavailable"
        assert res.headers["content-language"] == "en"
    assert native.client.get(url, headers=auth).json() == {"balance": 0}
    assert native.client.get(url, headers=auth).status_code == 403
    assert [(x.method, x.url.path) for x in calls] == [("GET", "/api/veyra/internal/users/101/account")] * 6


def test_wallet_precheck_distinguishes_unavailable_from_insufficient(upstream):
    calls, replies = upstream
    replies.extend([account(), account(balance=0), account(balance=1.25)])
    with pytest.raises(bridge.VeyraAuthError, match="balance is unavailable"):
        asyncio.run(bridge.ensure_sufficient_balance(user_id=101, amount=1.25))
    with pytest.raises(bridge.VeyraInsufficientBalance):
        asyncio.run(bridge.ensure_sufficient_balance(user_id=101, amount=1.25))
    assert asyncio.run(bridge.ensure_sufficient_balance(user_id=101, amount=1.25)).balance == 1.25
    assert [x.method for x in calls] == ["GET"] * 3


def test_pool_does_not_share_credentials_or_cache_accounts(upstream):
    calls, replies = upstream
    replies.extend([account(), account(202), account(status="disabled")])

    async def exercise():
        await bridge.start_account_client()
        try:
            assert (await bridge.load_account(101)).user_id == 101
            assert (await bridge.load_account(202)).user_id == 202
            assert (await bridge.load_account(101)).status == "disabled"
        finally:
            await bridge.close_account_client()

    asyncio.run(exercise())
    assert len(calls) == 3


def test_only_simultaneous_key_reads_share_verification_and_recheck_revoke(native, monkeypatch):
    first, second = create(native)["secret"], create(native, name="Other")["secret"]
    third = create(native, token="session-b")["secret"]
    pending = asyncio.Event()
    seen = []

    async def check(owner):
        seen.append(owner)
        if owner == 101:
            await pending.wait()
        return bridge.VeyraAccount(user_id=owner, status="active")

    monkeypatch.setattr(native.main, "load_account", check)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=native.main.app), base_url="https://ui.test") as c:
            async def read(k):
                return await c.get("/api/v3/creative-agent/projects", headers=headers(k))

            a = asyncio.create_task(read(first))
            b = asyncio.create_task(read(second))
            while not seen:
                await asyncio.sleep(0.005)
            assert (await read(third)).status_code == 200
            await asyncio.sleep(0.08)
            identity = native.store.resolve(first)
            native.store.revoke(identity["id"], owner_id=101, actor_id=101)
            pending.set()
            assert (await a).status_code in {401, 403}
            assert (await b).status_code == 200
            assert seen.count(101) == seen.count(202) == 1
            assert (await read(second)).status_code == 200 and seen.count(101) == 2

    asyncio.run(asyncio.wait_for(exercise(), timeout=5))


@pytest.mark.parametrize("prepared", [True, False])
def test_ledger_history_does_not_repeat_verified_key_lookup(native, upstream, monkeypatch, tmp_path, prepared):
    from app.repositories.history_index import prepare_history_index
    from app.storage.local import LocalMediaStore

    store = LocalMediaStore(tmp_path / "history")
    monkeypatch.setattr(native.main, "media_store", store)
    if prepared:
        prepare_history_index(store)
    key = create(native)["secret"]
    monkeypatch.setattr(native.main, "load_account", bridge.load_account)
    calls, replies = upstream
    replies.append(account(role="admin"))
    response = native.client.get("/v1/image/history?limit=1", headers=headers(key))
    assert len(calls) == 1
    if prepared:
        assert response.status_code == 200 and response.json()["items"] == []
    else:
        # Key callers receive the public retry contract, never SQLite details.
        assert response.status_code == 503 and "history_index_unavailable" not in response.text
        diagnostic = response.json()["diagnostic"]
        assert (diagnostic["code"], diagnostic["action"]) == ("service_unavailable", "retry_read")


def test_disconnect_does_not_cancel_other_account_waiters(native, monkeypatch):
    key = create(native)["secret"]
    entered, release = asyncio.Event(), asyncio.Event()
    seen = []

    async def delayed(owner):
        seen.append(owner)
        entered.set()
        await release.wait()
        return bridge.VeyraAccount(user_id=owner, status="active")

    monkeypatch.setattr(native.main, "load_account", delayed)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=native.main.app), base_url="https://ui.test") as c:
            def read():
                return asyncio.create_task(c.get("/api/access/capabilities", headers=headers(key)))

            earlier = read()
            await entered.wait()
            later = read()
            await asyncio.sleep(0.05)
            earlier.cancel()
            with pytest.raises(asyncio.CancelledError):
                await earlier
            release.set()
            assert (await later).status_code == 200 and seen == [101]

    asyncio.run(asyncio.wait_for(exercise(), timeout=5))


def test_account_retry_never_applies_to_debit(upstream):
    calls, replies = upstream
    replies.append(httpx.ReadTimeout("interrupted"))
    with pytest.raises(bridge.VeyraAuthError):
        asyncio.run(bridge.debit_balance(user_id=101, amount=1, idempotency_key="unchanged",
                                         source="isolated", reference_id="offline"))
    assert [(r.method, r.url.path) for r in calls] == [("POST", "/api/veyra/internal/billing/debit")]


def test_real_pool_reuses_connection_and_logs_the_failed_phase(monkeypatch, caplog):
    # Local HTTP only. The first connection stops after receiving the request.
    connections = []

    async def serve(reader, writer):
        connections.append(writer)
        try:
            while True:
                await reader.readuntil(b"\r\n\r\n")
                if writer is connections[0]:
                    return
                body = b'{"data":{"user_id":101,"status":"active"}}'
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()

    async def exercise():
        async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            monkeypatch.setattr(bridge.settings, "veyra_sub2api_base_url", f"http://127.0.0.1:{port}")
            monkeypatch.setattr(bridge.settings, "veyra_auth_enabled", True)
            monkeypatch.setattr(bridge.settings, "veyra_internal_token", "test-secret")
            await bridge.start_account_client()
            try:
                for _ in range(2):
                    assert (await bridge.load_account(101)).status == "active"
            finally:
                await bridge.close_account_client()

    asyncio.run(asyncio.wait_for(exercise(), timeout=5))
    assert len(connections) == 2
    assert "phase=receive_response_headers" in caplog.text
    assert "test-secret" not in caplog.text
