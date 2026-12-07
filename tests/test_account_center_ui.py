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
        assert "/jobs" in api_example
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

        page.select_option("#accountAccessKeyLifetime", "90")
        page.locator("#accountAccessKeyForm").evaluate("form => form.requestSubmit()")
        expect(page.locator("#accountAccessSecretDialog")).to_be_visible()
        listed_keys = native.store.list(owner_id=101)["items"]
        assert any(item["expires_at"] is not None for item in listed_keys)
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
        expect(page.locator('#accountAccessPanel a[href="/mcp-download"]')).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
def test_account_access_accepts_existing_session_cookie(native, account_browser, mobile):
    page = account_browser.new_page(viewport={"width": 390 if mobile else 1280, "height": 900})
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
    finally:
        page.close()
