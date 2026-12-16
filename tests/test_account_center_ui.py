"""Account-center UI regression coverage for the desktop and H5 entry points."""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from test_api_access_keys import native

EVIDENCE = Path(os.environ.get("ACCOUNT_CENTER_TEST_EVIDENCE", ".pytest_cache/account-center-ui"))


@pytest.fixture(scope="module")
def account_browser():
    with sync_playwright() as playwright:
        executable = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        browser = playwright.chromium.launch(**({"executable_path": str(executable)} if executable.exists() else {}))
        yield browser
        browser.close()


@pytest.mark.parametrize("mobile", [False, True])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_account_center_opens_and_contains_api_mcp(native, account_browser, mobile, theme):
    page = account_browser.new_page(
        viewport={"width": 390 if mobile else 1280, "height": 960}, color_scheme=theme,
    )
    page.add_init_script("""localStorage.setItem('alchemy_veyra_access_token','session-a');
      window.__clipboardValue = '';
      Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (value) => { window.__clipboardValue = value; } } });""")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def route_handler(route):
        request = route.request
        parsed = urlsplit(request.url)
        assert parsed.hostname == "ui.test"
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        if parsed.path.startswith("/api/v2/"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"items": [], "rules": []}))
            return
        result = native.client.request(
            request.method,
            path,
            headers=request.all_headers(),
            content=request.post_data,
        )
        route.fulfill(
            status=result.status_code,
            body=result.content,
            headers={key: value for key, value in result.headers.items() if key.lower() not in {"content-length", "content-encoding"}},
        )

    page.route("**/*", route_handler)
    try:
        page.goto("https://ui.test/h5" if mobile else "https://ui.test/?desktop=1")
        expect(page.locator(".brand-wordmark h1")).to_have_text("Alchemy")
        expect(page.locator("html")).to_have_attribute("data-alchemy-theme", theme)
        page.locator("#mobileHeaderAccountBtn" if mobile else "#headerAccountBtn").click()
        account = page.locator('[data-mobile-view="account"]' if mobile else ".account-center-dialog")
        expect(account).to_be_visible()
        expect(page.locator("#accountOverviewPanel")).to_be_visible()
        assert account.evaluate("el => getComputedStyle(el).backgroundColor") != "rgba(0, 0, 0, 0)"
        if theme == "dark":
            assert page.locator(".account-kpi").first.evaluate(
                "el => Math.max(...getComputedStyle(el).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number)) < 90"
            )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(EVIDENCE / f"{'h5' if mobile else 'desktop'}-{theme}-account-overview.png"), full_page=True)

        page.locator("#accountOpenAccessBtn").click()
        expect(page.locator("#accountAccessPanel")).to_be_visible()
        expect(page.locator("#accountAccessState")).to_have_text("已接入")
        expect(page.locator("#accountAccessCreateBtn")).to_be_enabled()
        creation = page.locator("#accountAccessKeyForm .v2-key-mode")
        expect(creation.locator("select")).to_have_value("compact")
        expect(creation.locator(".v2-mode-note")).to_have_text("二次开发专用")
        expect(creation.locator(".v2-mode-note")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.screenshot(path=str(EVIDENCE / f"{'h5' if mobile else 'desktop'}-{theme}-api-mcp.png"), full_page=True)

        page.locator("#accountAccessKeyForm").evaluate("form => form.requestSubmit()")
        expect(page.locator("#accountAccessSecretDialog")).to_be_visible()
        assert native.store.list(owner_id=101)["items"][0]["expires_at"] is None
        secret = page.locator("#accountAccessSecretInput").input_value()
        assert secret.startswith("alk_")
        page.locator("[data-account-access-copy-api]").click()
        expect(page.locator("[data-account-access-copy-api]")).to_have_text("已复制 ✓")
        api_example = page.locator("#accountAccessManualCopy").input_value()
        assert "/api/v3/creative-agent/projects" in api_example
        assert r'title: "API \u751f\u56fe\u793a\u4f8b"' in api_example
        assert "/jobs" in api_example and "/planning-operations/" in api_example
        assert secret not in api_example and "process.env.ALCHEMY_API_KEY" in api_example
        assert "job_ids?.at(-1)" not in api_example
        expect(page.locator("#accountAccessSecretFeedback")).to_have_text("已复制到剪贴板。")
        assert "/api/v3/creative-agent/projects" in page.evaluate("window.__clipboardValue")
        page.locator("[data-account-access-copy-mcp]").click()
        expect(page.locator("[data-account-access-copy-mcp]")).to_have_text("已复制 ✓")
        install = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/static/downloads/alchemy-api-mcp-v1.zip" in install
        assert "https://ui.test/mcp-download/guide.md" in install
        assert secret not in install
        page.locator("[data-account-access-copy-mcp-env]").click()
        expect(page.locator("[data-account-access-copy-mcp-env]")).to_have_text("已复制 ✓")
        mcp = json.loads(page.locator("#accountAccessManualCopy").input_value())
        assert mcp["env"]["ALCHEMY_PRODUCT_API_BASE_URL"] == "https://ui.test"
        assert mcp["env"]["ALCHEMY_PRODUCT_SESSION_TOKEN"] == secret
        assert json.loads(page.evaluate("window.__clipboardValue"))["env"]["ALCHEMY_PRODUCT_SESSION_TOKEN"] == secret
        page.locator("[data-account-access-close-secret]").first.click()
        expect(page.locator("#accountAccessSecretDialog")).not_to_be_visible()
        assert page.locator("#accountAccessSecretInput").input_value() == ""
        assert secret not in page.content()

        row = page.locator("#accountAccessKeyList .v2-key-mode")
        expect(row.locator(".v2-mode-note")).to_be_visible()
        assert native.store.resolve(secret)["v2_response_mode"] == "compact"
        page.locator("#accountAccessKeyList").screenshot(path=str(EVIDENCE / f"keys-{mobile}-{theme}.png"))
        row.locator("select").select_option("full")
        expect(row.get_by_role("status")).to_have_text("已保存")
        expect(row.locator(".v2-mode-note")).not_to_be_visible()
        assert native.store.resolve(secret)["v2_response_mode"] == "full"
        creation.locator("select").select_option("full")
        page.select_option("#accountAccessKeyLifetime", "90")
        page.locator("#accountAccessKeyForm").evaluate("form => form.requestSubmit()")
        expect(page.locator("#accountAccessSecretDialog")).to_be_visible()
        listed_keys = native.store.list(owner_id=101)["items"]
        assert any(item["expires_at"] is not None for item in listed_keys)
        assert len(listed_keys) == 2 and all(item["v2_response_mode"] == "full" for item in listed_keys)
        page.locator("[data-account-access-close-secret]").first.click()
        assert not errors, errors
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
def test_home_only_exposes_account_center_api_mcp_entry(native, account_browser, mobile):
    page = account_browser.new_page(viewport={"width": 390 if mobile else 1280, "height": 900})
    page.add_init_script("localStorage.setItem('alchemy_veyra_access_token','session-a');")

    def route_handler(route):
        request = route.request
        parsed = urlsplit(request.url)
        assert parsed.hostname == "ui.test"
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        if parsed.path.startswith("/api/v2/"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"items": [], "rules": []}))
            return
        result = native.client.request(request.method, path, headers=request.all_headers(), content=request.post_data)
        route.fulfill(status=result.status_code, body=result.content, headers={key: value for key, value in result.headers.items() if key.lower() not in {"content-length", "content-encoding"}})

    page.route("**/*", route_handler)
    try:
        page.goto("https://ui.test/h5" if mobile else "https://ui.test/?desktop=1")
        expect(page.locator("a[data-account-open='access']")).to_have_count(0)
        page.locator("#mobileHeaderAccountBtn" if mobile else "#headerAccountBtn").click()
        page.locator("#accountOpenAccessBtn").click()
        if mobile:
            expect(page.locator('[data-mobile-view="account"]')).to_be_visible()
        else:
            expect(page.locator("#accountCenterTitle")).to_be_visible()
        expect(page.locator("#accountAccessPanel")).to_be_visible()
        expect(page.locator("#accountAccessState")).to_have_text("已接入")
        for section in ("mcp", "api", "developer"):
            expect(page.locator(f'#accountAccessPanel a[href="/open-platform#{section}"]')).to_be_visible()
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
        page.locator("[data-account-access-copy-address]").click()
        expect(page.locator("#accountAccessNotice")).to_contain_text("地址已选中")
        assert page.locator("#accountAccessServiceAddress").evaluate(
            "el => el.selectionStart === 0 && el.selectionEnd === el.value.length")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
def test_frontend_language_switch_preserves_draft_and_option_values(native, account_browser, mobile):
    page = account_browser.new_page(viewport={"width": 375 if mobile else 1440, "height": 900})

    def route_handler(route):
        parsed = urlsplit(route.request.url)
        assert parsed.hostname == "ui.test"
        if parsed.path.startswith("/api/"):
            route.fulfill(status=401, json={"detail": "Offline UI test"})
            return
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        response = native.client.get(path)
        route.fulfill(status=response.status_code, body=response.content,
                      content_type=response.headers.get("content-type"))

    page.route("**/*", route_handler)
    try:
        page.goto("https://ui.test/h5" if mobile else "https://ui.test/?desktop=1")
        picker = page.locator("[data-alchemy-language]")
        expect(picker).to_have_value("zh-CN")
        page.evaluate("""() => {
          document.querySelector('#v1SimplePromptInput').value = '示例草稿';
          const fixture = document.createElement('div');
          fixture.innerHTML = '<p id="locale-history" data-alchemy-preserve>已完成</p>'
            + '<p id="locale-status">正在读取 V2 设置和案例。</p>'
            + '<select id="locale-choice"><option>删除</option><option value="off">关闭</option></select>';
          document.body.append(fixture);
        }""")

        picker.select_option("en")
        expect(page.locator("html")).to_have_attribute("lang", "en")
        expect(picker).to_have_attribute("aria-label", "Interface language")
        expect(page.locator("#v1SimplePromptInput")).to_have_value("示例草稿")
        expect(page.locator("#locale-history")).to_have_text("已完成")
        expect(page.locator("#locale-status")).to_have_text("Loading V2 settings and cases.")
        expect(page.locator("#locale-choice")).to_have_value("删除")
        expect(page.locator("#locale-choice option").first).to_have_attribute("label", "Delete")
        expect(page.locator("#locale-choice option[value=off]")).to_have_attribute("label", "Off")
        assert page.locator("#locale-status").evaluate("(node) => AlchemyLocale.sourceText(node)") == "正在读取 V2 设置和案例。"
        page.locator("#locale-status").evaluate("(node) => { node.textContent = '已完成'; }")
        expect(page.locator("#locale-status")).to_have_text("Completed")

        # Exercise the real renderers after startup, including template data supplied by the API.
        page.evaluate("""() => {
          updateLabNotice('已载入 620 个稀有风格预设。');
          labState.styles = [{id: 'M001', display_name: '液态铬金属', category: '材质与表面质感',
            short_description: '镜面流体、柔软金属褶皱、强高光'}];
          renderLabStyles();
          AlchemyLocale.showPlan(document.querySelector('#v2PromptPlan'), ['已完成', '提示词转换']);
        }""")
        expect(page.locator("#labNoticeBar")).to_have_text("Loaded 620 rare style presets.")
        expect(page.locator(".lab-style-card strong").first).to_have_text("Liquid chrome")
        expect(page.locator("#v2PromptPlan span").first).to_have_text("已完成")
        assert page.locator("#v2PromptPlan").text_content().splitlines()[-1].isascii()
        # An installed browser translator may localize free-form model notes.
        # Late replies must not overwrite a new card, a prompt, or a language change.
        page.evaluate("""() => {
          window.noteQueue = [];
          Object.defineProperty(window, 'Translator', {configurable: true, value: {
            availability: async () => 'available',
            create: async () => ({translate: text => new Promise(resolve => noteQueue.push({text, resolve}))})
          }});
          const note = document.querySelector('#lightboxV2ReviewReason');
          note.textContent = '瓶盖有一道划痕。';
          document.querySelector('#locale-history').textContent = '只画小猫';
        }""")
        page.wait_for_function("noteQueue.length === 1")
        page.evaluate("""() => {
          document.querySelector('#lightboxV2ReviewReason').textContent = '标签模糊。';
          noteQueue.shift().resolve('The cap is scratched.');
        }""")
        page.wait_for_function("noteQueue.length === 1")
        page.evaluate("noteQueue.shift().resolve('The label is blurry.')")
        expect(page.locator("#lightboxV2ReviewReason")).to_have_text("The label is blurry.")
        expect(page.locator("#locale-history")).to_have_text("只画小猫")
        page.locator("#lightboxV2ReviewReason").evaluate("(node) => { node.textContent = '缺一块标签。'; }")
        page.wait_for_function("noteQueue.length === 1")
        if not mobile:
            page.evaluate("""() => {
              v3State.templateCatalogStatus = 'ready';
              v3State.templates = [
                ['general', '通用模板'], ['ecommerce', '电商模板'], ['photographer', '摄影师模板'],
                ['brand_ip', '品牌 IP 模板'], ['private_domain', '私域模板'], ['new_media', '新媒体模板']
              ].map(([id, display_name], index) => ({template_id: id + '_template', display_name,
                project_can_create_jobs: index < 2, description: index === 0
                  ? '适合海报、封面、活动图和品牌视觉，先把项目风格跑通。'
                  : '这个方向还在规划中，当前可以先用通用模板继续做图。'}));
              renderV3HomeTemplateChooser();
            }""")
            cards = page.locator("#v3TemplateChooser")
            expect(cards.locator(".v3-template-choice")).to_have_count(6)
            expect(cards).to_contain_text("E-commerce template")
            assert not any("\u3400" <= char <= "\u9fff" for char in cards.text_content())

        picker.select_option("zh-CN")
        page.evaluate("noteQueue.shift().resolve('Part of the label is missing.')")
        expect(page.locator("#lightboxV2ReviewReason")).to_have_text("缺一块标签。")
        expect(page.locator("#locale-status")).to_have_text("已完成")
        expect(page.locator("#labNoticeBar")).to_have_text("已载入 620 个稀有风格预设。")
        expect(page.locator(".lab-style-card strong").first).to_have_text("液态铬金属")
        if not mobile:
            expect(cards).to_contain_text("电商模板")
        assert page.locator("#locale-choice option").first.get_attribute("label") is None
        picker.select_option("en")
        # Two cases share a title but their sign text differs, including punctuation.
        page.evaluate("""() => {
          const filter = v2FacetButton(v2DisplayLabel('typography'), 'typography', 578);
          filter.id = 'locale-filter';
          document.body.append(filter);
          window.previewLocaleCase = (id, promptText, catalogPreview) => openImageLightbox({
            id, promptText, catalogPreview, title: '可口可乐百事雪碧品牌 KV 对比',
            url: '/static/showcase/city-poster.jpg'
          });
        }""")
        expect(page.locator("#locale-filter")).to_have_text("Typography 578")
        prompt = page.locator("#lightboxPromptText")
        for case_id, sign in [
            ("case_github_evolinkai_ui_0007_f2d13d", "今晚直播，欢迎来参亦菲畅聊！"),
            ("case_github_evolinkai_ui_0037_524587", "今晚直播,欢迎来参亦菲畅聊!"),
        ]:
            original = "9:16 的图片比例，生成一张抖音直播的截图，里面是 刘亦菲 在直播，刘亦菲 手里拿着牌子，牌子里写着 " + sign
            if "," in sign:
                original = original.replace("，", ",")
            page.evaluate("args => previewLocaleCase(...args)", [case_id, original, True])
            expect(prompt).to_contain_text("Create a 9:16 抖音 livestream screenshot")
            expect(prompt).to_contain_text(sign)
            assert prompt.evaluate("el => AlchemyLocale.sourceText(el)") == original
            expect(page.locator("#lightboxTitle")).to_have_text("Comparing Key Visuals for 可口可乐, 百事 and 雪碧")
            assert page.evaluate("noteQueue.length") == 0
            picker.select_option("zh-CN")
            expect(prompt).to_have_text(original)
            expect(page.locator("#locale-filter")).to_have_text("文字版式 578")
            picker.select_option("en")
            expect(prompt).to_contain_text(sign)
            page.evaluate("args => previewLocaleCase(...args)", [case_id, original, False])
            expect(prompt).to_have_text(original)
        page.goto("https://ui.test/mcp-download")
        expect(page.locator("[data-alchemy-language]")).to_have_value("en")
        expect(page.locator("h1")).to_have_text("Open Platform")
        expect(page.locator("#downloadTitle")).to_have_text("Connect Alchemy to Codex")
        assert page.locator("a[href*='guide.md']:visible").get_attribute("href").startswith(
            "/mcp-download/guide.md?lang=en"
        )
        assert page.evaluate("alchemyMcpInstallInstructions(location.origin)").startswith("Help me install")
        guide = page.evaluate("fetch('/mcp-download/guide.md?lang=en').then(response => response.text())")
        assert guide.startswith("# Alchemy API MCP setup for Codex")
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
def test_account_access_accepts_existing_session_cookie(native, account_browser, mobile):
    page = account_browser.new_page(viewport={"width": 390 if mobile else 1280, "height": 900})
    key = native.store.create(101, "App")
    page.context.add_cookies([{"name": "alchemy_veyra_session", "value": "session-a", "domain": "ui.test", "path": "/"}])

    def route_handler(route):
        request = route.request
        parsed = urlsplit(request.url)
        assert parsed.hostname == "ui.test"
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        if parsed.path.startswith("/api/v2/"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"items": [], "rules": []}))
            return
        result = native.client.request(request.method, path, headers=request.all_headers(), content=request.post_data)
        route.fulfill(status=result.status_code, body=result.content, headers={key: value for key, value in result.headers.items() if key.lower() not in {"content-length", "content-encoding"}})

    page.route("**/*", route_handler)
    try:
        page.goto("https://ui.test/h5" if mobile else "https://ui.test/?desktop=1")
        page.locator("#mobileHeaderAccountBtn" if mobile else "#headerAccountBtn").click()
        page.locator("#accountOpenAccessBtn").click()
        expect(page.locator("#accountAccessState")).to_have_text("已接入")
        expect(page.locator("#accountAccessCreateBtn")).to_be_enabled()
        page.locator("[data-alchemy-language]").select_option("en", force=True)
        form = page.locator("#accountAccessKeyForm")
        expect(form.locator(".v2-mode-note")).to_have_text("For custom integrations only")
        expect(form.locator(".v2-key-mode select")).to_have_accessible_name("V2 response")
        expect(page.locator("#accountAccessPanel .v2-mode-help")).to_contain_text("Choose Full")
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        form.screenshot(path=str(EVIDENCE / f"key-form-en-{mobile}.png"))
        assert form.locator("select").evaluate_all("""controls => controls.every(el => {
            const css = getComputedStyle(el);
            const space = el.clientHeight - parseFloat(css.paddingBlockStart) - parseFloat(css.paddingBlockEnd);
            return space >= parseFloat(css.fontSize) * 1.2;
        })""")
        row = page.locator("#accountAccessKeyList .v2-key-mode")
        expect(row.locator(".v2-mode-note")).to_have_text("For custom integrations only")
        row.locator("select").select_option("full")
        expect(row.get_by_role("status")).to_have_text("Saved")
        assert native.store.resolve(key["secret"])["v2_response_mode"] == "full"
        assert form.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    finally:
        page.close()
