"""Both real shells and session storage. Block every V2/Lab write at the browser boundary."""
from urllib.parse import urlsplit
from uuid import UUID

import pytest
from playwright.sync_api import expect

from test_api_access_keys import native
from test_api_access_ui import browser, open_ui, EVIDENCE


@pytest.mark.parametrize("width,lang", [(1280, "en"), (360, "zh-CN"), (1280, "zh-CN"), (390, "en")])
@pytest.mark.parametrize("mode", ["lab", "v2", "v2Simple"])
def test_lost_submission_refresh_only_reads_original(native, browser, width, lang, mode):
    desktop = width > 600
    lab = mode == "lab"
    simple = mode == "v2Simple"
    product = "lab" if lab else "v2"
    path = "/?desktop=1" if desktop else "/h5"
    submit = "/api/lab/rare-style-explorer/sessions" if lab else "/api/v2/creative/runs/async"
    read = "/api/lab/rare-style-explorer/submissions/" if lab else "/api/v2/creative/submissions/"
    posts, lookups = [], []
    online = False

    def fixture(route, _page):
        req = route.request
        url = urlsplit(req.url).path
        if url == "/api/v2/veyra/session-cookie":
            route.fulfill(json={"ok": True})
        elif req.method != "GET" and url.startswith(("/api/v2/", "/api/lab/")):
            posts.append((url, req.headers.get("idempotency-key")))
            route.abort("failed")
        elif url.startswith(read):
            lookups.append(url)
            if online:
                route.fulfill(json=({"session": {"id": "lab_orig", "status": "completed"},
                                     "board": {"groups": [], "status": "completed"}} if lab else {"run_id": "run_orig"}))
            else:
                route.fulfill(status=503, json={})
        elif url == "/api/v2/creative/runs/run_orig":
            route.fulfill(json={"run_id": "run_orig", "status": "completed", "generation_jobs": []})
        elif url == "/api/v2/veyra/me":
            route.fulfill(json={"user": {"user_id": 101, "role": "user"}})
        elif url.startswith("/api/lab/"):
            route.fulfill(json={"styles": [], "items": []})
        else:
            return False
        return True

    page, _, errors = open_ui(native, browser, width=width, path=path, failure=fixture)
    page.set_default_timeout(5000)

    def enter():
        page.wait_for_function("() => veyraState.account && veyraAccountUser(veyraState.account)?.user_id === 101")
        page.locator("[data-alchemy-language]").select_option(lang)
        if lab:
            page.evaluate("openLabModule()")
            page.wait_for_function("labState.loaded && !labState.loading")
        else:
            page.evaluate("switchTab('v2')")
            page.evaluate("mode => setSimpleMode('v2', mode)", "simple" if simple else "professional")
            if not desktop and not simple:
                page.evaluate("expandH5AdvancedPanel('v2')")
            page.wait_for_function("!v2State.loading")

    try:
        enter()
        prompt = page.locator("#labIdeaInput" if lab else "#" + mode + "PromptInput")
        primary = page.locator("#labGenerateBtn" if lab else "#" + mode + "RunBtn")
        panel = page.locator("#" + mode + "ReceiptActions")
        prompt.fill("offline placeholder")
        primary.click()
        expect(panel).to_be_visible(timeout=9000)
        assert len(posts) == 1 and posts[0][0] == submit and UUID(posts[0][1]).version == 4, posts
        assert lookups == [read + posts[0][1]]
        assert not page.evaluate("JSON.stringify(sessionStorage).includes('offline placeholder')")
        page.reload()
        enter()
        expect(panel).to_be_visible()
        expect(primary).to_be_hidden()
        check, another = panel.locator("button").all()
        expect(check).to_have_text("Check again" if lang == "en" else "继续查询")
        expect(another).to_have_text("Start a new task" if lang == "en" else "新建另一张")
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth+1 && el.getBoundingClientRect().right <= innerWidth+1")
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        panel.screenshot(path=str(EVIDENCE / f"receipt-{mode}-{width}-{lang}.png"))
        if not desktop:
            # Compare both buttons in one frame, even if the style catalog above moves.
            tops = panel.locator("button").evaluate_all("buttons => buttons.map(b => b.getBoundingClientRect().top)")
            assert len(tops) == 2 and abs(tops[0] - tops[1]) <= 2, tops
        page.once("dialog", lambda dialog: dialog.dismiss())
        another.click()
        expect(panel).to_be_visible()
        online = True
        check.click()
        expect(panel).to_have_count(0)
        expect(primary).to_be_visible()
        page.wait_for_function("labState.currentSession?.id === 'lab_orig'" if lab else "v2State.currentRun?.run_id === 'run_orig'")
        assert lookups == [read + posts[0][1]] * 2
        assert len(posts) == 1
        if width == 360:
            # Another deliberate action with identical input receives a new key.
            online = False
            prompt.fill("offline placeholder")
            expect(primary).to_be_enabled()
            primary.click()
            expect(panel).to_be_visible(timeout=9000)
            assert len(posts) == 2 and posts[0][1] != posts[1][1]
            page.once("dialog", lambda dialog: dialog.accept())
            panel.locator("button").last.click()
            expect(panel).to_have_count(0)
            expect(primary).to_be_visible()
            assert len(posts) == 2  # Leaving recovery never sends a paid request.
        assert not errors
    finally:
        page.close()
