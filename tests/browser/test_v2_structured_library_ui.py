"""Browse the shipped web, H5 and packaged MCP surfaces using a fake account."""
from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "src_skeleton/app"
BUNDLE = APP / "static/downloads/alchemy-api-mcp-v1.zip"
ORIGIN = "https://v2-catalog.test"
LEGACY = {
    "case_id": "case_legacy_fixture",
    "title": "Legacy Studio Poster",
    "category": "poster",
    "summary": "Independent legacy result",
    "is_active": True,
}
KEY = "synthetic-v2-catalog-browser"


@pytest.fixture(scope="module")
def catalog():
    return json.loads(subprocess.check_output([
        sys.executable, "-c",
        "import json; from app.services.structured_templates import structured_template_catalog; "
        "print(json.dumps(structured_template_catalog(), ensure_ascii=True))",
    ], cwd=ROOT / "custom_media_agent_2_0"))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        executable = os.environ.get("ALCHEMY_TEST_CHROMIUM_EXECUTABLE")
        browser = pw.chromium.launch(headless=True, executable_path=executable)
        yield browser
        browser.close()


def find_case(catalog, case_id):
    return next(card for group in catalog["groups"] for card in group["cases"] if card["case_id"] == case_id)


@pytest.mark.parametrize(("path", "width"), [("/?module=v2", 1280), ("/h5?module=v2", 390)])
def test_web_and_h5_keep_old_library_and_select_structured_case(browser, catalog, path, width):
    context = browser.new_context(viewport={"width": width, "height": 850}, service_workers="block")
    context.add_init_script(f"localStorage.setItem('alchemy_veyra_access_token', {json.dumps(KEY)});")
    reads, writes, errors = [], [], []
    selection = find_case(catalog, "case_structured_532")

    def route_request(route):
        request = route.request
        url = urlsplit(request.url)
        if f"{url.scheme}://{url.netloc}" != ORIGIN:
            route.abort()
            return
        if request.method == "POST" and url.path == "/api/v2/veyra/session-cookie":
            route.fulfill(json={"ok": True})
            return
        if request.method not in {"GET", "HEAD"}:
            writes.append(url.path)
            route.fulfill(status=405)
            return
        if url.path in {"/", "/h5"}:
            folder = "mobile_static" if url.path == "/h5" else "static"
            route.fulfill(path=APP / folder / "index.html", content_type="text/html; charset=utf-8")
            return
        for prefix, folder in [("/static/", "static"), ("/mobile-static/", "mobile_static")]:
            if url.path.startswith(prefix):
                asset = (APP / folder / url.path.removeprefix(prefix)).resolve()
                if asset.is_relative_to(APP / folder) and asset.is_file():
                    mime_type = mimetypes.guess_type(asset.name)[0]
                    route.fulfill(path=asset, content_type=mime_type)
                else:
                    route.fulfill(status=404)
                return
        reads.append(url.path)
        if url.path == "/api/v2/templates/page":
            route.fulfill(json={"items": [LEGACY], "total": 1, "index_version": "legacy-fixture"})
        elif url.path == "/api/v2/templates/index":
            route.fulfill(json={"total": 1, "facets": [], "index_version": "legacy-fixture"})
        elif url.path == "/api/v2/structured-templates":
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            # A transient failure leaves the separate legacy catalog usable.
            if reads.count(url.path) == 1:
                route.fulfill(status=503)
            else:
                route.fulfill(json=catalog)
        elif url.path.endswith("/" + LEGACY["case_id"]):
            route.fulfill(json=LEGACY)
        elif url.path.endswith("/" + selection["case_id"]):
            route.fulfill(json={**selection, "prompt_atoms": {}, "is_active": True})
        elif "/history" in url.path:
            route.fulfill(json={"items": [], "total": 0})
        else:
            route.fulfill(json={"enabled": False, "authenticated": True, "user_id": 1, "providers": []})

    context.route("**/*", route_request)
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(ORIGIN + path)
        if width == 390:
            page.locator('[data-mobile-open="v2-cases"]').click()
        old = page.get_by_role("tab", name="案例库", exact=True)
        new = page.get_by_role("tab", name="结构化模板")
        expect(old).to_have_attribute("aria-selected", "true")
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        assert "/api/v2/structured-templates" not in reads
        legacy_action = "选择模板" if width == 390 else "选择"
        page.locator("#v2TemplateGrid").get_by_role("button", name=legacy_action, exact=True).click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(LEGACY["title"])
        new.click()
        expect(page.get_by_role("button", name="重新加载")).to_be_visible()
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        new.click()
        topic = page.locator('[data-structured-group="product-commerce-visual"]')
        expect(topic).to_be_visible()
        topic.click()
        expect(page.get_by_role("img", name="六格商品故事版式示意", exact=False)).to_be_visible()
        subject = page.locator("#v2SubjectInput")
        subject.evaluate("(field) => { field.value = 'Herbal soda'; }")
        page.locator('[data-structured-case-id="case_structured_532"]').click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(selection["title"])
        expect(page.locator("#v2NoticeBar")).to_contain_text(selection["title"])
        expect(subject).to_have_value("Herbal soda")
        if width == 390:
            expect(page.locator("#mobileV2TemplateSummary")).to_contain_text(selection["title"])
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(selection["title"])
        new.click()
        expect(page.locator("[data-structured-case-id='case_structured_532']")).to_have_text("已选择")
        page.get_by_role("button", name="全部案例").click()
        expect(page.locator(".sv2-card")).to_have_count(12)
        page.get_by_role("button", name="加载更多").last.click()
        expect(page.locator(".sv2-card")).to_have_count(24)
        page.get_by_role("searchbox", name="搜索结构化模板").fill("六格商品")
        expect(page.locator(".sv2-card")).to_have_count(1)
        assert errors == []
        assert writes == []
    finally:
        context.close()


def test_packaged_workbench_brings_structured_id_ratio_and_count_to_draft(browser, catalog):
    response = subprocess.check_output([
        sys.executable, "-c",
        "import json; from alchemy_api_mcp.server import dispatch;"
        "print(json.dumps(dispatch({'id':1,'method':'resources/read','params':"
        "{'uri':'ui://alchemy/workbench.html'}})['result']['contents'][0]['text']))",
    ], env={**os.environ, "PYTHONPATH": str(BUNDLE)})
    packaged_panel = json.loads(response)
    host = """<textarea id="composer"></textarea><iframe src="/panel" sandbox="allow-scripts allow-same-origin"></iframe><script>
      const catalog = CATALOG_FIXTURE;
      const legacy = LEGACY_FIXTURE;
      window.receipts = [];
      addEventListener("message", ({source, data}) => {
        if (source !== document.querySelector("iframe").contentWindow || data?.jsonrpc !== "2.0") return;
        receipts.push(data);
        if (data.id == null) return;
        let result = {};
        if (data.method === "ui/initialize") {
          result = {hostCapabilities:{message:{text:{}},experimental:{"openai/message":{}}}};
        } else if (data.method === "tools/call") {
          const path = data.params.arguments.path;
          const payload = path === "/api/access/capabilities" ? {surfaces:["v2","lab"]}
            : path === "/api/v2/structured-templates" ? catalog
            : path.startsWith("/api/v2/templates/page") ? {items:[legacy]}
            : path === "/api/lab/rare-style-explorer/styles" ? {styles:[]} : null;
          result = payload ? {content:[{type:"text",text:JSON.stringify(payload)}]} : {isError:true};
        } else if (data.method === "ui/message") {
          document.querySelector("#composer").value = data.params.content[0].text;
        }
        source.postMessage({jsonrpc:"2.0",id:data.id,result},"*");
      });
    </script>""".replace("CATALOG_FIXTURE", json.dumps(catalog)).replace("LEGACY_FIXTURE", json.dumps(LEGACY))
    context = browser.new_context(service_workers="block")
    requests = []
    errors = []

    def fixture(route):
        requests.append(route.request.url)
        path = urlsplit(route.request.url).path
        if path == "/desktop-fixture":
            route.fulfill(body=host, content_type="text/html; charset=utf-8")
        elif path == "/panel":
            route.fulfill(body=packaged_panel, content_type="text/html; charset=utf-8")
        else:
            route.abort()

    context.route("**/*", fixture)
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(ORIGIN + "/desktop-fixture")
        panel = page.frame_locator("iframe")
        expect(panel.locator("#catalog")).to_contain_text(LEGACY["title"])
        panel.get_by_role("tab", name="结构化模板").click()
        panel.locator('[data-structured-group="product-commerce-visual"]').click()
        first = panel.locator(".sv2-card").filter(has_text="六格商品故事")
        first.get_by_text("版式和替换项").click()
        first.get_by_role("link", name="查看参考来源").click()
        page.wait_for_function("window.receipts.some(row => row.method === 'ui/open-link')")
        opened = page.evaluate("window.receipts.find(row => row.method === 'ui/open-link').params.url")
        assert opened == find_case(catalog, "case_structured_532")["source_url"]
        first.locator('[data-structured-case-id="case_structured_532"]').click()
        expect(panel.locator("#selected")).to_contain_text("六格商品故事")
        panel.locator('[data-product="lab"]').click()
        expect(panel.get_by_role("tab", name="结构化模板")).not_to_be_visible()
        expect(panel.locator("#search")).to_be_visible()
        panel.locator('[data-product="v2"]').click()
        expect(panel.locator('[data-structured-case-id="case_structured_532"]')).to_have_text("已选择")
        panel.locator("#ratio").select_option("2:3")
        panel.locator("#count").fill("2")
        panel.locator("#count").blur()
        panel.locator("#import").click()
        expect(panel.locator("#run-notice")).to_contain_text("等待你编辑或发送")
        expect(page.locator("#composer")).not_to_have_value("")
        messages = page.evaluate("window.receipts.filter(row => row.method === 'ui/message')")
        assert len(messages) == 1
        assert messages[0]["params"]["_meta"]["openai/message"] == {"target": "active", "send": False}
        parameters = json.loads(page.locator("#composer").input_value().split("\n")[-1])["parameters"]
        assert parameters["template_case_id"] == "case_structured_532"
        assert parameters["aspect_ratio"] == "2:3" and parameters["count"] == 2
        allowed = {"/api/access/capabilities", "/api/v2/structured-templates", "/api/lab/rare-style-explorer/styles"}
        catalog_calls = page.evaluate("window.receipts.filter(row => row.method === 'tools/call').map(row => row.params.arguments.path)")
        assert all(path in allowed or path.startswith("/api/v2/templates/page") for path in catalog_calls)
        assert all("/api/" not in url for url in requests)
        assert errors == []
    finally:
        context.close()
