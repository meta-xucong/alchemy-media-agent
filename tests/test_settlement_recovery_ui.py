"""Real browser shells, synthetic settlement state, intercepted product traffic."""
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_api_access_keys import native
from test_api_access_ui import browser, open_ui

LAB = "/api/lab/rare-style-explorer/sessions/s1"
V3 = "/api/v3/creative-agent/jobs/pj1"
HELD = {"detail":{"state":"billing_finalization_paused"}}


@pytest.mark.parametrize("width,lang", [(360, "zh-CN"), (1280, "en")])
@pytest.mark.parametrize("product,action", [
    ("V1", "/v1/image/jobs/j1/resume"),
    ("V2", "/api/v2/image/jobs/v2j/resume?settlement_only=true"),
    ("V3", V3 + "/resume"),
    ("Lab", LAB + "/resume?job_id=child"),
])
def test_only_user_action_releases_paused_original(native, browser, width, lang, product, action):
    reads, writes = [], []

    def intercept(route, _):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if path == "/v1/sessions" and req.method == "POST":
            # The shell opens an empty V1 conversation on login even on the other tabs.
            route.fulfill(json={"id":"empty_session"})
        elif path == "/api/v2/veyra/session-cookie":
            route.fulfill(json={"ok": True})
        elif path == "/api/v2/veyra/me":
            route.fulfill(json={"user":{"user_id":101, "role":"user"}})
        elif req.method != "GET" and path.startswith(("/v1/", "/api/v2/", "/api/v3/", "/api/lab/")):
            writes.append(path + ("?" + url.query if url.query else ""))
            route.fulfill(json={"ok": True})
        elif path == LAB:
            reads.append(path)
            phase = "completed" if writes else "running"
            variants = [] if writes else [{"status":"running","id":"v","provider_metadata":{"job_id":"child"},"error":HELD}]
            route.fulfill(json={"session":{"id":"s1","status":phase,"variants":variants},
                                "board":{"session_id":"s1","groups":[],"status":phase}})
        elif path == V3:
            reads.append(path)
            job = {"job_id":"pj1","status":"failed"} if writes else {
                "job_id":"pj1","status":"generated","metadata":{"image_billing":{"status":"pending","resume_required":True}}}
            route.fulfill(json=job)
        elif path == "/v1/image/jobs/j1":
            reads.append(path)
            route.fulfill(json={"id":"j1","status":"ready","outputs":[{"id":"out1"}]})
        elif path.startswith("/api/lab/"):
            route.fulfill(json={"styles":[],"items":[]})
        else:
            return False
        return True

    page, _, errors = open_ui(native, browser, width=width, path="/h5" if width < 600 else "/?desktop=1", failure=intercept)
    page.set_default_timeout(5000)
    try:
        page.wait_for_function("() => veyraState.account && veyraAccountUser(veyraState.account)?.user_id === 101")
        page.locator("[data-alchemy-language]").select_option(lang)
        page.evaluate("""([product, error, mobile]) => {
          // Accelerate only this isolated page's polling timers.
          const timer = window.setTimeout;
          window.setTimeout = (cb, ms, ...args) => timer(cb, ms >= 500 && ms <= 6000 ? 60 : ms, ...args);
          if (product === 'V1') void waitForV1ImageJob({id:"j1",status:"generating",error});
          if (product === 'V2') syncAlchemySettlement('V2', {run_id:"run1",status:"failed",
            generation_jobs:[{job_id:"v2j",run_id:"run1",status:"failed",error}]}, v2Request);
          if (product === 'V3') {
            const poll = mobile ? recoverMobileV3GeneratedJob('p1','pj1',{followToTerminal:true})
              : recoverV3GeneratedJob('p1','pj1',new Error("fixture"),{followToTerminal:true});
            poll.catch(() => {});
          }
          if (product === 'Lab') {
            labState.currentSession = {id:"s1",status:"running"};
            scheduleLabPolling();
          }
        }""", [product, HELD, width < 600])
        button = page.locator("aside.global-toast button").first
        expect(button).to_be_visible(timeout=6500)
        expect(button).to_have_text("Resume settlement" if lang == "en" else "继续结算")
        assert button.evaluate("el => el.closest('aside').scrollWidth <= el.closest('aside').clientWidth")
        page.wait_for_timeout(350)
        assert not writes and reads == {"Lab":[LAB], "V3":[V3]}.get(product, [])
        with page.expect_response(lambda res: "/resume" in res.url):
            button.click()
        if product != "V2":
            expect(button).to_have_count(0, timeout=6500)
        else:
            expect(button).to_be_disabled()
        assert writes == [action]
        assert not errors
    finally:
        page.close()
