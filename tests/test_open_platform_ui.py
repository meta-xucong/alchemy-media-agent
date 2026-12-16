"""Use the public shells and real download files, without any production requests."""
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
        assert "alchemy-api-mcp-v1.zip" in instructions and "alchemy_list_capabilities" in instructions
        page.locator(".platform-links [href='#api']").click()
        check("api")
        page.locator("#copyApiCheck").click()
        command = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/api/access/capabilities" in command
        assert "$ALCHEMY_API_KEY" in command and "POST" not in command
        page.locator("#apiShell").select_option("powershell")
        expect(page.locator("#apiCheckStatus")).to_be_hidden()
        page.locator("#copyApiCheck").click()
        command = page.evaluate("window.__clipboardValue")
        assert "https://ui.test/api/access/capabilities" in command
        assert "$env:ALCHEMY_API_KEY" in command and "Invoke-RestMethod" in command and "POST" not in command
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {value:undefined})")
        page.locator("#copyApiCheck").click()
        assert page.evaluate("getSelection().toString()") == command
        page.locator("[data-section=api] [href='#developer']").click()
        check("developer")
        guide = "ALCHEMY_DEVELOPER_API" + (".en" if lang == "en" else "") + ".md"
        for name in ("alchemy-developer-kit.zip", guide):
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
                         "ALCHEMY_DEVELOPER_API.md", "ALCHEMY_DEVELOPER_API.en.md"]:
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
