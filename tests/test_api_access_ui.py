"""Isolated Chrome UI tests using real key HTTP routes, not production accounts."""
from pathlib import Path
from urllib.parse import urlsplit
import json
import re
import os
import pytest
from playwright.sync_api import sync_playwright, expect
from test_api_access_keys import native, create, headers

EVIDENCE = Path(os.environ.get("API_ACCESS_TEST_EVIDENCE", ".pytest_cache/api-access-ui"))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        executable = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        instance = playwright.chromium.launch(**({"executable_path":str(executable)} if executable.exists() else {}))
        yield instance
        instance.close()


def open_ui(native, browser, *, admin=False, width=1280, token=None, failure=None, path=None):
    page = browser.new_page(viewport={"width":width,"height":960})
    token = token if token is not None else ("session-admin" if admin else "session-a")
    page.add_init_script("localStorage.setItem('alchemy_veyra_access_token',"+json.dumps(token)+"); window.__clipboardValue=''; Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async value=>{window.__clipboardValue=value;}}});")
    calls, errors = [], []
    page.on("pageerror", lambda error:errors.append(str(error)))
    def route_handler(route):
        req=route.request; parsed=urlsplit(req.url)
        assert parsed.hostname == "ui.test", "Unexpected external network request"
        path=parsed.path+("?"+parsed.query if parsed.query else "")
        calls.append((req.method,parsed.path))
        if failure and failure(route,page): return
        if parsed.path.startswith("/api/v2/"):
            route.fulfill(status=200,content_type="application/json",body='{"rules":[]}'); return
        result=native.client.request(req.method,path,headers=req.all_headers(),content=req.post_data)
        route.fulfill(status=result.status_code,body=result.content,
            headers={k:v for k,v in result.headers.items() if k.lower() not in {"content-length","content-encoding"}})
    page.route("**/*",route_handler)
    page.goto("https://ui.test"+(path or ("/admin/api-access" if admin else "/api-access")))
    return page,calls,errors


@pytest.mark.parametrize("width",[1280,390])
def test_user_create_native_copy_revoke_and_responsive_layout(native,browser,width):
    page,calls,errors=open_ui(native,browser,width=width)
    try:
        expect(page.get_by_text("默认永久有效，也可选择有限期限")).to_be_visible()
        expect(page.locator("#createKeyButton")).to_be_enabled()
        expect(page.locator("#keyList .access-key")).to_have_count(0)
        page.locator("#v2-template-guide summary").click()
        example = page.locator("#v2-api-submit-example")
        expect(example).to_contain_text("async function alchemyJson")
        expect(example).to_contain_text("recoverV2Task")
        expect(example).to_contain_text("downloadV2Original")
        expect(page.locator("#v2-template-guide")).to_contain_text("/download?direct=true")
        expect(page.locator("#v2-template-guide")).to_contain_text("node run.mjs v2 --resume order-v2")
        expect(example).to_contain_text("?view=compact")
        expect(example).to_contain_text('key: randomUUID()')
        expect(example).to_contain_text('"Idempotency-Key": task.key')
        page.locator("#api-retry-guide summary").click()
        expect(page.locator("#v1-lab-api-submit-example")).to_contain_text("idempotency_key: randomUUID()")
        page.locator(".access-options summary").click()
        page.select_option("#keyLifetime", "90")
        page.evaluate("document.getElementById('createKeyForm').requestSubmit(); document.getElementById('createKeyForm').requestSubmit();")
        expect(page.locator("#secretDialog")).to_be_visible()
        secret=page.locator("#newSecret").input_value()
        assert re.fullmatch(r"alk_(?:v3|live)_[A-Za-z0-9_-]{43}", secret)
        assert len([x for x in calls if x==("POST","/api/access/keys")])==1
        page.click("#copySecret")
        expect(page.locator("#copySecret")).to_have_text("已复制 ✓")
        assert page.locator("#manualCopy").input_value()==secret
        assert page.evaluate("window.__clipboardValue")==secret
        page.locator("#secretDialog details summary").click()
        page.click("#copyApi")
        expect(page.locator("#copyApi")).to_have_text("已复制 ✓")
        api_example=page.locator("#manualCopy").input_value()
        assert "创建或恢复项目" in api_example
        assert "/api/v3/creative-agent/projects" in api_example
        assert r'title: "API \u751f\u56fe\u793a\u4f8b"' in api_example
        assert "/jobs" in api_example
        assert secret not in api_example
        assert "process.env.ALCHEMY_API_KEY" in api_example
        assert "body_interrupted" in api_example and "request_id" in api_example
        assert "auto_generate" in api_example
        assert '["--generate", "--resume"].includes(mode)' in api_example
        assert "No request sent" in api_example
        assert api_example.count('headers: { "Idempotency-Key":') == 2
        assert "randomUUID()" in api_example
        assert 'readFile(taskFile, "utf8")' in api_example
        assert 'flag: "wx"' in api_example
        assert "/planning-operations/" in api_example
        assert "/export" in api_example
        assert page.evaluate("window.__clipboardValue") == api_example
        page.click("#copyMcp")
        expect(page.locator("#copyMcp")).to_have_text("已复制 ✓")
        install = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/static/downloads/alchemy-api-mcp-v1.zip" in install
        assert "https://ui.test/mcp-download/guide.md" in install
        assert "alchemy_list_capabilities" in install
        assert secret not in install
        page.click("#copyMcpEnv")
        expect(page.locator("#copyMcpEnv")).to_have_text("已复制 ✓")
        config=json.loads(page.locator("#manualCopy").input_value())
        assert config["env"]["ALCHEMY_PRODUCT_SESSION_TOKEN"]==secret
        assert config["env"]["ALCHEMY_PRODUCT_API_BASE_URL"]=="https://ui.test"
        assert json.loads(page.evaluate("window.__clipboardValue")) == config
        assert native.store.list(owner_id=101)["items"][0]["expires_at"] is not None
        page.click("#closeSecret")
        expect(page.locator("#secretDialog")).not_to_be_visible()
        assert page.locator("#newSecret").input_value()==""
        assert page.evaluate("JSON.stringify(localStorage)").find(secret)==-1
        assert page.evaluate("JSON.stringify(sessionStorage)").find(secret)==-1
        expect(page.locator(".access-key")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        EVIDENCE.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(EVIDENCE/f"user-{width}.png"),full_page=True)
        page.locator(".access-key button").click()
        page.click("#cancelRevoke")
        assert native.store.list(owner_id=101)["summary"]["active"]==1
        page.locator(".access-key button").click(); page.click("#confirmRevoke")
        expect(page.locator(".access-key .revoked")).to_be_visible()
        assert native.client.get("/api/v3/creative-agent/projects",headers=headers(secret)).status_code==401
        assert not errors,errors
    finally: page.close()


@pytest.mark.parametrize("width",[1280,390])
def test_admin_listing_search_revoke_and_no_plaintext(native,browser,width):
    result=create(native,name="<img src=x onerror=alert(1)>")
    create(native,"session-b","Another")
    page,calls,errors=open_ui(native,browser,admin=True,width=width)
    try:
        expect(page.locator(".access-key")).to_have_count(2)
        expect(page.locator("#keyList .v2-mode-note")).to_have_count(2)
        expect(page.locator("#keyList .v2-mode-note").first).to_have_text("二次开发专用")
        expect(page.locator("#keyList .v2-key-mode select")).to_have_count(0)
        expect(page.locator("#createPanel")).not_to_be_visible()
        assert page.locator("#keyList img").count()==0
        assert result["secret"] not in page.content()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        EVIDENCE.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(EVIDENCE/f"admin-{width}.png"),full_page=True)
        page.fill("#keySearch","101"); page.locator("#adminSearch").evaluate("f=>f.requestSubmit()")
        expect(page.locator(".access-key")).to_have_count(1)
        page.locator(".access-key button").click();page.click("#confirmRevoke")
        expect(page.locator(".access-key .revoked")).to_be_visible()
        assert native.store.list(owner_id=101)["summary"]["active"]==0
        assert not errors,errors
    finally:page.close()


@pytest.mark.parametrize("width", [360, 1280])
def test_v2_mode_roundtrip_and_english_ui(native, browser, width):
    page, calls, errors = open_ui(native, browser, width=width)
    try:
        form = page.locator("#createKeyForm .v2-key-mode")
        expect(form.locator("select")).to_have_value("compact")
        expect(form.locator(".v2-mode-note")).to_have_text("二次开发专用")
        form.locator("select").select_option("full")
        expect(form.locator(".v2-mode-note")).not_to_be_visible()
        page.locator("#createKeyButton").click()
        expect(page.locator("#secretDialog")).to_be_visible()
        secret = page.locator("#newSecret").input_value()
        assert native.store.resolve(secret)["v2_response_mode"] == "full"
        page.keyboard.press("Escape")
        row = page.locator("#keyList .v2-key-mode")
        expect(row.locator("select")).to_have_value("full")
        page.locator("[data-alchemy-language]").select_option("en")
        row.locator("select").select_option("compact")
        expect(row.get_by_role("status")).to_have_text("Saved")
        expect(row.locator(".v2-mode-note")).to_have_text("For custom integrations only")
        assert native.store.resolve(secret)["v2_response_mode"] == "compact"
        page.reload()
        expect(row.locator("select")).to_have_value("compact")
        expect(row.locator("option:checked")).to_have_attribute("label", "Compact")
        expect(page.locator("#developer-guide summary")).to_have_text("Developer setup and troubleshooting")
        page.locator("#developer-guide summary").click()
        expect(page.locator("#developer-guide a:visible")).to_have_attribute("href", re.compile(r"^/static/downloads/ALCHEMY_DEVELOPER_API\.en\.md\?v=[a-f0-9]{16}$"))
        expect(page.locator("#developer-guide")).to_contain_text("Only --generate")
        for section in ("v2-template-guide", "api-retry-guide"):
            page.locator(f"#{section} summary").click()
            visible = page.locator(f"#{section}").inner_text()
            assert not re.search(r"[\u4e00-\u9fff]", visible)
        assert "recoverV2Task" in page.locator("#v2-api-submit-example").text_content()
        expect(page.locator("#developer-guide")).to_contain_text("output ID and request ID")
        expect(page.locator("#v2-template-guide")).to_contain_text("Reject redirects")
        expect(page.locator("#v2-api-submit-example")).to_contain_text("Download redirect blocked")
        assert "async function alchemyJson" in page.locator("#v1-lab-api-submit-example").text_content()
        expect(row.locator(".v2-mode-note")).to_be_visible()
        assert row.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        page.locator("#keyList").screenshot(path=str(EVIDENCE / f"mode-en-{width}.png"))
        assert len([p for m, p in calls if m == "PUT" and p.endswith("/v2-response-mode")]) == 1
        assert not errors, errors
    finally:
        page.close()


def test_failed_mode_change_restores_last_confirmed_value(native, browser):
    result = create(native)
    def reject(route, page):
        if route.request.method == "PUT":
            route.fulfill(status=503, json={"detail": {"code": "key_service_unavailable"}})
            return True
    page, calls, errors = open_ui(native, browser, failure=reject)
    try:
        row = page.locator("#keyList .v2-key-mode")
        row.locator("select").select_option("full")
        expect(row.get_by_role("status")).to_have_text("更改未确认，请刷新列表。")
        expect(row.locator("select")).to_have_value("compact")
        expect(row.locator(".v2-mode-note")).to_be_visible()
        assert native.store.resolve(result["secret"])["v2_response_mode"] == "compact"
        assert sum(m == "PUT" for m, p in calls) == 1
        assert not errors, errors
    finally:
        page.close()


def test_expired_login_blocks_creation_with_clear_login_action(native,browser):
    page,_,errors=open_ui(native,browser,token="expired")
    try:
        expect(page.locator("#loginLink")).to_be_visible()
        expect(page.locator("#createKeyButton")).to_be_disabled()
        assert native.store.list(owner_id=None)["total"]==0
        assert not errors
    finally:page.close()


def test_user_cannot_open_admin_data(native,browser):
    create(native,"session-b")
    page,_,errors=open_ui(native,browser,admin=True,token="session-a")
    try:
        expect(page.locator("#accessAlert")).to_be_visible()
        expect(page.locator("#adminSummary")).not_to_be_visible()
        assert page.locator(".access-key").count()==0
        assert not errors
    finally:page.close()


def test_create_failure_is_not_retried_or_shown_as_success(native,browser):
    def failure(route,page):
        if route.request.method=="POST" and urlsplit(route.request.url).path=="/api/access/keys":
            route.fulfill(status=503,content_type="application/json",body='{"detail":{"code":"key_service_unavailable"}}');return True
    page,calls,errors=open_ui(native,browser,failure=failure)
    try:
        expect(page.locator("#createKeyButton")).to_be_enabled();page.click("#createKeyButton")
        expect(page.locator("#accessAlert")).to_be_visible()
        expect(page.locator("#accessAlert")).to_contain_text("HTTP 503")
        expect(page.locator("#accessAlert")).to_contain_text("key_service_unavailable")
        expect(page.locator("#secretDialog")).not_to_be_visible()
        assert len([x for x in calls if x==("POST","/api/access/keys")])==1
        assert native.store.list(owner_id=None)["total"]==0
        assert not errors
    finally:page.close()


@pytest.mark.parametrize("navigation",[False,True])
def test_switch_account_while_creating_does_not_reveal_previous_secret(native,browser,navigation):
    def switch(route,page):
        if route.request.method=="POST" and urlsplit(route.request.url).path=="/api/access/keys":
            if navigation:
                page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'));")
            else:
                page.evaluate("localStorage.removeItem('alchemy_veyra_access_token'); window.dispatchEvent(new StorageEvent('storage',{key:'alchemy_veyra_access_token'}));")
        return False
    page,calls,errors=open_ui(native,browser,failure=switch)
    try:
        expect(page.locator("#createKeyButton")).to_be_enabled();page.click("#createKeyButton")
        if not navigation:
            expect(page.locator("#loginLink")).to_be_visible()
        expect(page.locator("#createKeyButton")).to_be_disabled()
        expect(page.locator("#secretDialog")).not_to_be_visible()
        assert page.locator("#newSecret").input_value()==""
        assert not errors
    finally:page.close()


def test_admin_billing_page_contains_live_key_overview(native,browser):
    create(native)
    page,_,errors=open_ui(native,browser,admin=True)
    try:
        page.goto("https://ui.test/admin/billing")
        expect(page.locator("#apiAdminOverview .access-stat")).to_have_count(3)
        assert page.locator('a[href="/admin/api-access"]').count()==1
        EVIDENCE.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(EVIDENCE/"billing-overview.png"),full_page=True)
        assert not errors
    finally:page.close()


@pytest.mark.parametrize("mobile,width",[(True,320),(True,390),(False,1280)])
def test_home_header_keeps_account_entry_without_legacy_api_link(browser,mobile,width):
    root=Path(__file__).resolve().parents[1]/"src_skeleton/app"
    folder=root/("mobile_static" if mobile else "static")
    html=(folder/"index.html").read_text(encoding="utf-8")
    header=html[html.index('<header class="lux-header">'):html.index("</header>")+len("</header>")]
    css=(folder/("mobile.css" if mobile else "styles.css")).read_text(encoding="utf-8")
    page=browser.new_page(viewport={"width":width,"height":900})
    page.route("**/*",lambda route:route.abort())
    try:
        page.set_content('<html><head><meta charset="utf-8"><style>'+css+'</style></head><body><div class="app-shell">'+header+'</div></body></html>')
        assert page.locator('a[href="/api-access"]').count()==0
        account_button=page.locator("#mobileHeaderAccountBtn" if mobile else "#headerAccountBtn")
        expect(account_button).to_be_visible()
        installer = page.get_by_role("link", name="开放平台")
        expect(installer).to_have_attribute("href", "/open-platform")
        expect(installer).to_be_in_viewport()
        box=account_button.bounding_box()
        assert box["x"]>=0 and box["x"]+box["width"]<=width
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    finally:page.close()


def test_public_mcp_install_can_be_copied_without_an_account(native, browser):
    page, calls, errors = open_ui(native, browser, width=320, token="", path="/mcp-download")
    try:
        button = page.locator("#copyMcpInstallInstructions")
        button.click()
        expect(page.locator("#mcpInstallCopyFeedback")).to_have_text("已复制。请粘贴到 Codex 会话。")
        copied = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/static/downloads/alchemy-api-mcp-v1.zip" in copied
        assert "https://ui.test/mcp-download/guide.md" in copied
        assert "本机 MCP 设置" in copied
        assert not any(path.startswith("/api/access/") for _, path in calls)
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
        button.click()
        manual = page.locator("#mcpInstallManualCopy")
        expect(manual).to_be_visible()
        expect(manual).to_have_value(copied)
        overflow = page.evaluate("""() => [...document.querySelectorAll('body *')]
          .filter((element) => element.getBoundingClientRect().right > innerWidth + 1)
          .map((element) => element.id || element.tagName)""")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), overflow
        assert not errors, errors
    finally:
        page.close()
