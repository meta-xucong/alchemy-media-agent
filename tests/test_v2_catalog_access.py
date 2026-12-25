"""V2 catalog reads use fresh authority without serializing work behind a slow lookup."""
import asyncio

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
            assert [x.status_code for x in await asyncio.gather(a, b)] == [200, 200]
            assert seen == [101]
            assert (await browser.post(SEARCH, json={}, headers=headers(two))).status_code == 200
            assert seen == [101, 101]

    asyncio.run(asyncio.wait_for(exercise(), 5))
