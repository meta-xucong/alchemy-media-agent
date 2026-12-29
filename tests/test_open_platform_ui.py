"""Use the public shells and real download files, without any production requests."""
import hashlib
from pathlib import Path
import re
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import expect

from test_api_access_keys import native
from test_api_access_ui import browser, open_ui, EVIDENCE


STATIC = Path(__file__).resolve().parents[1] / "src_skeleton/app/static"


def mcp_download_url():
    package = STATIC / "downloads/alchemy-api-mcp-v1.zip"
    version = hashlib.sha256(package.read_bytes()).hexdigest()[:16]
    return f"https://ui.test/static/downloads/{package.name}?v={version}"


@pytest.mark.parametrize("path", ["/?desktop=1", "/h5", "/api-access", "/admin/api-access", "/mcp-download"])
def test_install_instructions_share_package_revision(native, browser, path):
    page, calls, errors = open_ui(native, browser, width=390 if path == "/h5" else 1280,
                                  path=path, admin=path.startswith("/admin"))
    try:
        for lang in ("zh-CN", "en"):
            page.locator("[data-alchemy-language]").select_option(lang)
            instructions = page.evaluate("alchemyMcpInstallInstructions(location.origin)")
            assert [word for word in instructions.split() if ".zip" in word] == [mcp_download_url()]
            assert "alchemy_list_capabilities" in instructions
        assert not any(url.endswith(".zip") for _, url in calls)
        assert not errors
    finally:
        page.close()


@pytest.fixture
def key_history(native):
    # An active key can be older than a whole page of revoked keys.
    for i in range(21):
        native.clock[0] += 1
        key = native.store.create(101, "x" * 50 if i == 20 else f"Key {i}")["key"]
        if 0 < i < 20:
            native.store.revoke(key["id"], owner_id=101, actor_id=101)
    return native


@pytest.mark.parametrize("path,width,lang", [
    ("/?desktop=1", 1280, "zh-CN"), ("/h5", 390, "en"),
    ("/api-access", 1280, "en"), ("/api-access", 360, "zh-CN"),
    ("/admin/api-access", 390, "en"),
])
def test_key_history_scrolls_in_place_and_keeps_older_keys_reachable(key_history, browser, path, width, lang):
    inline = path in ("/?desktop=1", "/h5")
    page, calls, errors = open_ui(key_history, browser, width=width, path=path, admin=path.startswith("/admin"))
    try:
        page.set_viewport_size({"width": width, "height": 780})
        page.locator("[data-alchemy-language]").select_option(lang)
        if inline:
            page.locator("#mobileHeaderAccountBtn" if path == "/h5" else "#headerAccountBtn").click()
            page.locator("#accountOpenAccessBtn").click()
        listing = page.locator("#accountAccessKeyList" if inline else "#keyList")
        rows = listing.locator("article")
        expect(rows).to_have_count(20)
        size = listing.evaluate("el => [el.clientHeight, el.scrollHeight, el.scrollWidth - el.clientWidth]")
        assert 180 <= size[0] <= 390 and size[1] > size[0] and size[2] <= 1, size
        expect(listing).to_have_accessible_name(re.compile("keys|密钥", re.I))
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        listing.screenshot(path=str(EVIDENCE / f"scroll-{'account' if inline else 'keys'}-{width}-{lang}.png"))
        listing.focus()
        listing.press("End")
        expect(rows.last).to_be_in_viewport()
        assert listing.evaluate("el => el.scrollTop > 0")
        pager = page.locator("#accountAccessKeyPagination" if inline else "#keyPagination")
        expect(pager).to_be_visible()
        expect(pager).to_contain_text("21")
        previous, following = pager.get_by_role("button").all()
        expect(previous).to_be_disabled()
        if lang == "en":
            expect(following).to_have_text("Next page")
        following.click()
        expect(rows).to_have_count(1)
        expect(rows.first.locator("strong")).to_have_text("Key 0")
        expect(following).to_be_disabled()
        assert listing.evaluate("el => el.clientHeight") == size[0]
        assert listing.evaluate("el => el.scrollTop") == 0
        expect(rows.first.get_by_role("button")).to_be_enabled()
        previous.click()
        expect(rows).to_have_count(20)
        assert listing.evaluate("el => el.scrollTop") == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not [method for method, url in calls if url.startswith("/api/access/") and method != "GET"]
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("inline", [False, True])
def test_key_history_keeps_last_good_page_and_returns_to_new_key(key_history, browser, inline):
    failed = False
    def fail_once(route, _page):
        nonlocal failed
        if not failed and "/api/access/keys?offset=20" in route.request.url:
            failed = True
            route.fulfill(status=503, content_type="application/json", body="{}")
            return True

    page, calls, errors = open_ui(key_history, browser, path="/h5" if inline else "/api-access",
                                  width=390, failure=fail_once)
    try:
        if inline:
            page.locator("#mobileHeaderAccountBtn").click()
            page.locator("#accountOpenAccessBtn").click()
        listing = page.locator("#accountAccessKeyList" if inline else "#keyList")
        rows = listing.locator("article")
        notice = page.locator("#accountAccessNotice" if inline else "#accessAlert")
        following = page.locator("#accountAccessNextKeys" if inline else "#nextKeys")
        expect(rows).to_have_count(20)
        following.click()
        expect(notice).to_contain_text("503")
        expect(rows).to_have_count(20)
        following.click()
        expect(rows).to_have_count(1)
        expect(notice).to_be_hidden()
        with page.expect_response(lambda r: "/api/access/keys?offset=20" in r.url):
            page.locator("#accountAccessRefreshBtn" if inline else "#refreshKeys").click()
        expect(rows.first.locator("strong")).to_have_text("Key 0")
        key_history.clock[0] += 1
        if not inline:
            page.locator(".access-options summary").click()
        page.locator("#accountAccessKeyName" if inline else "#keyName").fill("New key")
        page.locator("#accountAccessCreateBtn" if inline else "#createKeyButton").click()
        expect(page.locator("#accountAccessSecretDialog" if inline else "#secretDialog")).to_be_visible()
        page.keyboard.press("Escape")
        expect(rows.first.locator("strong")).to_have_text("New key")
        assert listing.evaluate("el => el.scrollTop") == 0
        assert [c for c in calls if c[0] == "POST" and c[1].startswith("/api/access/")] == [("POST", "/api/access/keys")]
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("width,lang,theme", [
    (1280, "zh-CN", "light"), (390, "zh-CN", "light"),
    (320, "en", "dark"), (1280, "en", "dark"),
])
def test_public_platform_sections_no_auth_or_generation(native, browser, width, lang, theme):
    page, calls, errors = open_ui(native, browser, width=width, token="", path="/open-platform")
    page.set_default_timeout(5000)
    try:
        page.emulate_media(color_scheme=theme)
        page.locator("[data-alchemy-language]").select_option(lang)
        expect(page.locator("html")).to_have_attribute("lang", lang)
        EVIDENCE.mkdir(parents=True, exist_ok=True)

        def check(section):
            expect(page.locator(".platform-links [aria-current]")).to_have_attribute("href", "#" + section)
            expect(page.locator("[data-section]:visible")).to_have_count(1)
            expect(page.locator("[data-section]:visible")).to_have_attribute("data-section", section)
            page.screenshot(path=str(EVIDENCE / f"platform-{section}-{lang}-{width}.png"), full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            if lang == "en":
                assert not re.search(r"[\u4e00-\u9fff]", page.locator("main").inner_text())

        check("mcp")
        page.locator("[data-section=mcp] summary").click()
        expect(page.locator("#mcpEnv")).to_contain_text("ALCHEMY_PRODUCT_API_BASE_URL=https://ui.test")
        if lang == "en":
            assert not re.search(r"[\u4e00-\u9fff]", page.locator("main").inner_text())
        page.locator("#copyMcpInstallInstructions").click()
        instructions = page.evaluate("window.__clipboardValue")
        download = page.locator("[data-section=mcp] a[download]").evaluate("el => el.href")
        assert download == mcp_download_url()
        assert [word for word in instructions.split() if ".zip" in word] == [download]
        assert "alchemy_list_capabilities" in instructions
        page.locator(".platform-links [href='#api']").click()
        page.locator("#keySetup summary").click()
        expect(page.locator("#keyCommand")).to_have_text("read -rs ALCHEMY_API_KEY && export ALCHEMY_API_KEY")
        check("api")
        page.locator("#copyApiCheck").click()
        command = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/api/access/capabilities" in command
        assert "$ALCHEMY_API_KEY" in command and "POST" not in command
        page.locator("#apiShell").select_option("powershell")
        expect(page.locator("#keyCommand")).to_contain_text('Read-Host "Alchemy API key" -AsSecureString')
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        expect(page.locator("#apiCheckStatus")).to_be_hidden()
        page.locator("#copyApiCheck").click()
        command = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/api/access/capabilities" in command
        assert "$env:ALCHEMY_API_KEY" in command and "Invoke-RestMethod" in command and "POST" not in command
        page.locator("#apiQuery").select_option("balance")
        label = page.locator("#apiQuery option:checked")
        expect(label).to_have_attribute("label", "Current account balance" if lang == "en" else "账户实时余额")
        page.screenshot(path=str(EVIDENCE / f"platform-balance-{lang}-{width}.png"), full_page=True)
        for shell, prefix in [("powershell", "Invoke-RestMethod"), ("bash", "curl")]:
            page.locator("#apiShell").select_option(shell)
            page.locator("#copyApiCheck").click()
            command = page.evaluate("window.__clipboardValue")
            assert "https://ui.test/api/access/balance" in command and "capabilities" not in command
            assert prefix in command and "ALCHEMY_API_KEY" in command and "POST" not in command
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {value:undefined})")
        page.locator("#copyApiCheck").click()
        assert page.evaluate("getSelection().toString()") == command
        page.locator("[data-section=api] [href='#developer']").click()
        check("developer")
        assert page.locator("#offlineExamples").inner_text().splitlines() == [
            f"node run.mjs {product}" for product in ("v1", "v2", "v3", "lab")
        ]
        assert all("--generate" not in cmd for cmd in page.locator("[data-section=developer] pre").all_inner_texts())
        expect(page.locator("[data-section=developer]")).to_contain_text("--resume")
        expect(page.locator("[data-section=developer]")).to_contain_text("node check.mjs --balance")
        expect(page.locator("[data-section=developer]")).to_contain_text(
            "V2 originals directly from the main site" if lang == "en" else "V2 原图由主站直接提供"
        )
        guide = "ALCHEMY_DEVELOPER_API" + (".en" if lang == "en" else "") + ".md"
        for name in ("alchemy-developer-kit.zip", "ALCHEMY_OPENAPI.json", guide):
            link = page.locator(f'[data-section=developer] a[href*="{name}"]:visible')
            expect(link).to_have_attribute("href", re.compile(r"\?v=[a-f0-9]+$"))
            assert link.get_attribute("download") is not None
        page.go_back()
        expect(page.locator("[data-section=api]")).to_be_visible()
        page.go_forward()
        expect(page.locator("[data-section=developer]")).to_be_visible()
        page.reload()
        expect(page.locator("[data-section=developer]")).to_be_visible()
        assert not any(path.startswith("/api/") or method != "GET" for method, path in calls)
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("path,width", [("/open-platform", 1280), ("/open-platform", 320), ("/mcp-download", 390)])
def test_existing_integration_upgrade_is_local_and_bilingual(native, browser, path, width):
    page, calls, errors = open_ui(native, browser, width=width, token="private-session-marker",
                                  path=path + "#developer")
    page.set_default_timeout(5000)
    try:
        page.set_viewport_size({"width": width, "height": 800})
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        panel = page.locator(".platform-upgrade")
        action = panel.locator("#copyUpgrade")
        status = panel.locator("#upgradeStatus")
        fallback = panel.locator("#upgradeManual")
        guide = panel.locator("#upgradeGuide")
        expect(guide).not_to_have_attribute("open", "")
        expect(action).to_be_in_viewport()
        guide.locator("summary").click()
        for lang in ("zh-CN", "en", "zh-CN"):
            en = lang == "en"
            page.locator("[data-alchemy-language]").select_option(lang)
            expect(action).to_have_accessible_name("Copy upgrade instructions for Codex" if en else "复制升级指令给 Codex")
            expect(fallback).to_be_hidden()
            expect(status).to_be_hidden()
            expect(panel.locator("#upgradeSteps")).to_contain_text("Custom HTTP clients" if en else "自建请求客户端")
            assert bool(re.search(r"[\u4e00-\u9fff]", panel.inner_text())) != en
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            assert action.evaluate("e=>e.getBoundingClientRect().height>=44 && e.scrollWidth<=e.clientWidth+1")
            page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{writeText:async v=>window.__clipboardValue=v}})")
            action.click()
            expect(status).to_contain_text("Copied" if en else "已复制")
            prompt = page.evaluate("window.__clipboardValue")
            kit = page.locator("#developerKit").evaluate("e=>e.href")
            doc = page.locator('[data-section="developer"] a[href*="ALCHEMY_DEVELOPER_API"]:visible').evaluate("e=>e.href")
            assert (".en.md?v=" in doc) == en
            assert [line for line in prompt.splitlines() if line.startswith("https://")] == [kit, doc]
            assert re.search(r"alchemy-developer-kit\.zip\?v=[0-9a-f]{16}$", kit)
            assert ("Do not generate images" if en else "不要生图") in prompt
            assert "private-session-marker" not in prompt and "alk_live_" not in prompt and "--generate" not in prompt
            assert bool(re.search(r"[\u4e00-\u9fff]", prompt)) != en
            with page.expect_download() as saved:
                panel.locator("#upgradeDownload").click()
            assert saved.value.suggested_filename == f"Alchemy-API-upgrade-{lang}.txt"
            guide_text = saved.value.path().read_text(encoding="utf-8-sig")
            assert guide_text == prompt
            assert bool(re.search(r"[\u4e00-\u9fff]", guide_text)) != en
            # The UI, saved guide and both copy methods must teach the same recovery contract.
            rendered = panel.locator("#upgradeSteps").inner_text()
            rotation = ("Rotate API keys", "same account", "different account", "legacy orders",
                        "fingerprint", "original idempotency key") if en else (
                        "轮换 API 密钥", "同账号", "不同账号", "旧订单", "指纹", "原幂等键")
            ownership = ("tenant", "customer", "duplicate mapping") if en else ("租户", "客户", "重复关联")
            for term in (*rotation, *ownership, "ownership.mjs", "authorizeOrder", "ownersOf", "bindOwner",
                         "customer-orders.mjs", "readOrder", "downloadOrderOriginal", "sqlite-orders.mjs",
                         "ownersOfSubmission", "bindTask", "ses_lab_", "X-Alchemy-Image-Key",
                         "GET /v1/sessions/{session_id}/image-submissions\n", "GET /v1/image/jobs/{job_id}?read_only=true",
                         "GET /api/v2/image/jobs/{job_id}", "image_job", "revision_run",
                         "GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}",
                         "GET /api/v3/creative-agent/jobs/{job_id}/export",
                         "GET /api/lab/rare-style-explorer/sessions/{session_id}",
                         "originalCacheKey(link, outputId)",
                         "GET /v1/order-ownership", "GET /api/v2/order-ownership", "GET /api/lab/order-ownership",
                         "GET /api/v3/creative-agent/order-ownership", "proof=history", "X-Alchemy-Order-Key",
                         "GET /api/access/capabilities", "user_id", "surfaces"):
                assert all(term in text for text in (rendered, prompt, guide_text))
            for paragraph in panel.locator("#upgradeSteps p").all_text_contents():
                assert paragraph in prompt and paragraph in guide_text
            for term in (kit, doc, "ALCHEMY_INGRESS_IPS=45.113.1.228,140.235.39.200", "TLS SNI",
                         "V1", "V2", "V3", "Lab", "Idempotency-Key", "node check.mjs --live",
                         "GET /api/v2/creative/submissions/{uuid}", "500", "POST"):
                assert term in prompt and term in guide_text
            page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText:async()=>{throw Error('blocked')}}})")
            action.click()
            expect(status).to_contain_text("selected" if en else "已选中")
            expect(fallback).to_have_value(prompt)
            assert fallback.evaluate("e=>e.readOnly && e.selectionStart===0 && e.selectionEnd===e.value.length")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            panel.screenshot(path=str(EVIDENCE / f"upgrade-{lang}-{width}.png"))
        page.locator(".platform-links [href='#api']").click()
        page.locator(".platform-links [href='#developer']").click()
        expect(fallback).to_be_hidden()
        expect(status).to_be_hidden()
        assert not any(url.startswith("/api/") or method != "GET" for method, url in calls)
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("section", ["v2-template-guide", "api-retry-guide", "developer-guide"])
def test_kit_opens_requested_example_not_just_key_management(native, browser, section):
    page, calls, errors = open_ui(native, browser, width=390, path="/open-platform#developer")
    try:
        page.locator(f'a[href="/api-access#{section}"]').click()
        expect(page.locator(f"#{section}")).to_have_js_property("open", True)
        expect(page.locator(f"#{section} summary")).to_be_in_viewport()
        assert not [method for method, path in calls if method != "GET"]
        assert not errors
    finally:
        page.close()


def test_browser_downloads_match_packaged_files(native, browser):
    # Chromium's download manager uses a separate request outside page.route().
    # Serve only public static files and the platform page on a loopback socket.
    async def public(scope, receive, send):
        assert scope["method"] == "GET" and (
            scope["path"] in {"/open-platform", "/favicon.ico"} or scope["path"].startswith("/static/")
        )
        await native.main.app(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(public, lifespan="off", log_config=None, access_log=False))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        page = browser.new_page(accept_downloads=True)
        page.set_default_timeout(5000)
        try:
            deadline = time.monotonic() + 5
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(.02)
            assert server.started
            page.goto(origin + "/open-platform")
            for name in ["alchemy-api-mcp-v1.zip", "alchemy-developer-kit.zip",
                         "ALCHEMY_OPENAPI.json", "ALCHEMY_DEVELOPER_API.md", "ALCHEMY_DEVELOPER_API.en.md"]:
                if name == "alchemy-developer-kit.zip":
                    page.locator('.platform-links [href="#developer"]').click()
                if name.endswith(".en.md"):
                    page.locator("[data-alchemy-language]").select_option("en")
                with page.expect_download() as download:
                    page.locator(f'a[download][href*="{name}"]:visible').click()
                assert download.value.path().read_bytes() == (STATIC / "downloads" / name).read_bytes()
        finally:
            page.close()
            server.should_exit = True
            thread.join(timeout=5)
