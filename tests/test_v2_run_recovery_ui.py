"""Offline, real browser controls. No renderer or live account."""
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_api_access_keys import native
from test_api_access_ui import browser, open_ui


@pytest.mark.parametrize("width,lang", [(1280, "en"), (360, "zh-CN"), (1280, "zh-CN"), (390, "en")])
@pytest.mark.parametrize("mode", ["v2", "v2Simple"])
def test_accepted_then_status_forbidden_restores_original(native, browser, width, lang, mode):
    desktop = width > 600
    simple = mode == "v2Simple"
    posts, reads = [], []
    run = {"run_id": "run_accepted", "status": "queued", "generation_jobs": []}
    online = False

    def fixture(route, _page):
        req = route.request
        url = urlsplit(req.url).path
        if url == "/api/v2/veyra/session-cookie":
            route.fulfill(json={"ok": True})
        elif url.startswith("/api/v2/") and req.method != "GET":
            posts.append(url)
            if url == "/api/v2/creative/runs/async":
                route.fulfill(status=202, json=run)
            else:
                route.abort("failed")
        elif url.startswith("/api/v2/creative/"):
            reads.append(url)
            if online:
                route.fulfill(json={**run, "status": "completed"})
            else:
                route.fulfill(status=403, json={})
        elif url == "/api/v2/veyra/me":
            route.fulfill(json={"user": {"user_id": 101, "role": "user"}})
        else:
            return False
        return True

    page, _, errors = open_ui(native, browser, width=width, path="/?desktop=1" if desktop else "/h5", failure=fixture)
    page.set_default_timeout(6500)

    def enter():
        page.wait_for_function("() => veyraState.account && veyraAccountUser(veyraState.account)?.user_id === 101")
        page.locator("[data-alchemy-language]").select_option(lang)
        page.evaluate("switchTab('v2')")
        page.evaluate("mode => setSimpleMode('v2', mode)", "simple" if simple else "professional")
        if not desktop and not simple:
            page.evaluate("expandH5AdvancedPanel('v2')")
        page.wait_for_function("!v2State.loading")

    try:
        enter()
        panel = page.locator("#" + mode + "ReceiptActions")
        primary = page.locator("#" + mode + "RunBtn")
        page.locator("#" + mode + "PromptInput").fill("do not persist")
        primary.click()
        expect(panel).to_be_visible()
        expect(primary).to_be_hidden()
        expect(panel.locator("span")).to_have_text("Task accepted. Check its progress here." if lang == "en"
                                                   else "原任务已受理，可继续查询进度。")
        assert page.evaluate("sessionStorage.getItem('alchemy.receipt.v2.101')") == "run:run_accepted"
        assert reads == ["/api/v2/creative/runs/run_accepted"]
        page.reload()
        enter()
        expect(panel).to_be_visible()
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth+1 && el.getBoundingClientRect().right <= innerWidth+1")
        online = True
        panel.locator("button").first.click()
        page.wait_for_function("v2State.currentRun?.status === 'completed' && !v2State.submitting")
        expect(panel).to_have_count(0)
        expect(primary).to_be_visible()
        assert page.evaluate("sessionStorage.getItem('alchemy.receipt.v2.101')") is None
        assert posts == ["/api/v2/creative/runs/async"]
        assert reads == ["/api/v2/creative/runs/run_accepted"] * 2
        assert not errors
    finally:
        page.close()
