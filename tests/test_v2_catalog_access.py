"""V2 catalog reads use fresh authority without serializing work behind a slow lookup."""
import asyncio
import sqlite3
import threading
import time

import httpx

from app.services import veyra_auth as auth
from test_api_access_keys import create, headers, native
from test_account_verification import account, upstream

SEARCH = "/api/v2/prompt-cases/search"
GRID = "/api/v2/case-thumbnails/grid/images/poster_case1/output.jpg"


def test_catalog_account_stall_uses_the_existing_retry_and_reports_phases(native, upstream, monkeypatch):
    token = create(native)["secret"]
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "offline-fixture-only")
    calls, replies = upstream
    monkeypatch.setattr(native.main, "load_account", auth.load_account)
    forwarded = []

    async def stall():
        await calls[0].extensions["trace"]("connection.connect_tcp.started", {})
        await asyncio.sleep(5.25)
        return account()

    async def proxy(self, method, url, **kw):
        forwarded.append(method)
        return httpx.Response(200, json={"ok": True})

    replies.extend([stall, account()])
    monkeypatch.setattr(native.main.httpx.AsyncClient, "request", proxy)
    result = native.client.post(SEARCH, json={}, headers=headers(token))
    assert result.status_code == 200 and forwarded == ["POST"]
    assert len(calls) == 2 and all(c.method == "GET" for c in calls)
    timing = result.headers["server-timing"]
    values = {entry.split(";")[0]: float(entry.split("=")[1]) for entry in timing.split(", ")}
    assert 0 < values["gw_connect"] <= values["gw_account"] < 3000
    assert values["gw_key"] + values["gw_usage"] + values["gw_account"] <= values["gw_pre"] + .3
    assert "gw_route" in values and token not in timing


def test_search_requires_a_fresh_active_account_after_transient_failure(native, upstream, monkeypatch):
    token = create(native)["secret"]
    calls, replies = upstream
    monkeypatch.setattr(native.main, "load_account", auth.load_account)
    replies.extend([httpx.ReadTimeout("dropped"), account(status="disabled")])

    async def forbidden(*args):
        raise AssertionError("inactive account reached search")

    monkeypatch.setattr(native.main, "_proxy_v2_request", forbidden)
    result = native.client.post(SEARCH, json={}, headers=headers(token))
    assert result.status_code == 403 and len(calls) == 2
    assert all(c.method == "GET" for c in calls)


def test_search_and_grid_coalesce_only_inflight_not_permissions(native, monkeypatch):
    one, two = create(native)["secret"], create(native, name="other")["secret"]
    entered, release = asyncio.Event(), asyncio.Event()
    seen = []

    async def verify(user):
        seen.append(user)
        entered.set()
        await release.wait()
        return auth.VeyraAccount(user_id=user, status="active")

    async def proxy(path, request):
        return {"ok": True}

    monkeypatch.setattr(native.main, "load_account", verify)
    monkeypatch.setattr(native.main, "_proxy_v2_request", proxy)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=native.main.app),
                                     base_url="https://ui.test") as browser:
            a = asyncio.create_task(browser.get(GRID, headers=headers(one)))
            await entered.wait()
            b = asyncio.create_task(browser.post(SEARCH, json={}, headers=headers(two)))
            await asyncio.sleep(.08)
            release.set()
            first, second = await asyncio.gather(a, b)
            assert [first.status_code, second.status_code] == [200, 200]
            assert "gw_join;dur=" in second.headers["server-timing"]
            assert seen == [101]
            assert (await browser.post(SEARCH, json={}, headers=headers(two))).status_code == 200
            assert seen == [101, 101]

    asyncio.run(asyncio.wait_for(exercise(), 5))


def _timings(response):
    return {pair.split(";")[0]: float(pair.split("=")[1])
            for pair in response.headers["server-timing"].split(", ")}


def test_catalog_distinguishes_db_write_wait_from_account(native, monkeypatch):
    token = create(native)["secret"]
    gate = threading.Event()
    record = native.store.record_use

    def use(*a, **kw):
        gate.set()
        return record(*a, **kw)

    async def proxy(path, request):
        return {"ok": True}

    monkeypatch.setattr(native.store, "record_use", use)
    monkeypatch.setattr(native.main, "_proxy_v2_request", proxy)
    lock = sqlite3.connect(native.store.path, check_same_thread=False)
    lock.execute("BEGIN IMMEDIATE")

    def release():
        gate.wait(timeout=2)
        time.sleep(.32)
        lock.close()

    worker = threading.Thread(target=release)
    worker.start()
    try:
        response = native.client.post(SEARCH, json={}, headers=headers(token))
    finally:
        worker.join()
    values = _timings(response)
    assert response.status_code == 200 and gate.is_set()
    assert values["gw_usage"] >= 300 and values["gw_usage"] > values["gw_account"]
    assert values["gw_loop_lag"] < values["gw_usage"] / 2


def test_catalog_loop_block_and_key_failure_remain_attributable(native, monkeypatch):
    token = create(native)["secret"]

    async def block(user):
        time.sleep(.35)  # synthetic loop stall, no network
        return auth.VeyraAccount(user_id=user, status="disabled")

    monkeypatch.setattr(native.main, "load_account", block)
    result = native.client.post(SEARCH, json={}, headers=headers(token))
    values = _timings(result)
    assert result.status_code == 403 and values["gw_loop_lag"] >= 120
    assert values["gw_account"] >= 330 and values["gw_route"] < values["gw_account"]

    def unavailable(*args, **kwargs):
        time.sleep(.025)
        raise sqlite3.OperationalError("busy")

    monkeypatch.setattr(native.store, "resolve", unavailable)
    result = native.client.post(SEARCH, json={}, headers=headers(token))
    assert result.status_code == 503 and _timings(result)["gw_key"] >= 20


def test_failed_catalog_lookup_keeps_network_phase(native, upstream, monkeypatch):
    token = create(native)["secret"]
    calls, replies = upstream
    monkeypatch.setattr(native.main, "load_account", auth.load_account)

    async def fail():
        await calls[-1].extensions["trace"]("connection.start_tls.started", {})
        await asyncio.sleep(.02)
        raise httpx.ReadTimeout("offline")

    replies.extend([fail, fail])
    result = native.client.post(SEARCH, json={}, headers=headers(token))
    values = _timings(result)
    assert result.status_code == 502 and len(calls) == 2
    assert 30 <= values["gw_tls"] <= values["gw_account"]
