"""Browse the shipped web, H5 and packaged MCP surfaces using a fake account."""
from __future__ import annotations

import base64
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
CATALOG = "/api/v2/structured-templates"
REFERENCES = CATALOG + "/references"
GALLERY = CATALOG + "/media/"
GRID = "/api/v2/case-thumbnails/grid/images/poster/fixture.jpg"
PREVIEW = "/api/v2/case-thumbnails/preview/images/poster/fixture.jpg"
PREVIEW_FIXTURE = APP / "static/codex-lab-chrome-v1.jpg"
LEGACY = {
    "case_id": "case_legacy_fixture",
    "title": "Legacy Studio Poster",
    "category": "poster",
    "summary": "Independent legacy result",
    "preview_url": GRID,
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
def gallery(tmp_path_factory):
    storage = tmp_path_factory.mktemp("structured-case-gallery")
    fixture = """
import io, json, sys, tarfile
from pathlib import Path
from PIL import Image
from scripts import build_structured_case_gallery as builder
from app.services.structured_case_gallery import reference_payload, media_file

storage = Path(sys.argv[1])
buffer = io.BytesIO()
Image.new("RGB", (1150, 650), "#91cbf9").save(buffer, "PNG")
raw = buffer.getvalue()
builder.ORIGINALS_DATA = storage / "fixture-originals.json"
builder.ORIGINALS_DATA.write_text(json.dumps({
    "532": {"path": "data/images/fixture.png", "git_blob": builder._git_blob_digest(raw), "author": "Fixture Artist"}
}), encoding="utf-8")
source = storage / "case-source.tar.gz"
with tarfile.open(source, "w:gz") as archive:
    member = tarfile.TarInfo("fixture/data/images/fixture.png")
    member.size = len(raw)
    archive.addfile(member, io.BytesIO(raw))
builder.prepare_gallery(storage, source_archive=source)
catalog = reference_payload(storage)
paths = {
    row["media"][variant + "_url"]: str(media_file(storage, catalog["media_version"], row["source_id"], variant))
    for row in catalog["cases"] for variant in ("grid", "preview")
}
sample = next(row["media"]["sample"] for row in catalog["cases"] if row["source_id"] == 532)
for key, variant in (("grid_url", "sample-grid"), ("original_url", "original")):
    paths[sample[key]] = str(media_file(storage, catalog["media_version"], 532, variant))
print(json.dumps([catalog, paths], ensure_ascii=True))
"""
    payload = json.loads(subprocess.check_output([
        sys.executable, "-c", fixture, str(storage),
    ], cwd=ROOT / "custom_media_agent_2_0"))
    references, paths = payload
    assert references["total"] == references["media_total"] == 453 and references["original_total"] == 1
    assert len(paths) == len(set(paths.values())) == 908
    return references, paths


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
def test_web_and_h5_keep_old_library_and_select_structured_case(browser, catalog, gallery, path, width):
    context = browser.new_context(
        viewport={"width": width, "height": 850}, is_mobile=width == 390, has_touch=width == 390,
        service_workers="block",
    )
    context.add_init_script(f"localStorage.setItem('alchemy_veyra_access_token', {json.dumps(KEY)});")
    reads, writes, errors = [], [], []
    selection = find_case(catalog, "case_structured_532")
    references, gallery_paths = gallery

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
        elif url.path == CATALOG:
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            # A transient failure leaves the separate legacy catalog usable.
            if reads.count(url.path) == 1:
                route.fulfill(status=503)
            else:
                route.fulfill(json=catalog)
        elif url.path == REFERENCES:
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            route.fulfill(json=references)
        elif url.path in {GRID, PREVIEW}:
            route.fulfill(path=PREVIEW_FIXTURE, content_type="image/jpeg")
        elif url.path in gallery_paths:
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            image_file = gallery_paths[url.path]
            route.fulfill(path=image_file, content_type=mimetypes.guess_type(image_file)[0] or "image/webp")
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
        assert CATALOG not in reads and REFERENCES not in reads and PREVIEW not in reads
        page.get_by_role("button", name="放大预览 " + LEGACY["title"]).press("Enter")
        expect(page.get_by_role("dialog", name=LEGACY["title"])).to_be_visible()
        expect(page.locator("#lightboxImage")).to_have_js_property("complete", True)
        page.wait_for_function("document.querySelector('#lightboxImage').naturalWidth > 0")
        assert PREVIEW in reads
        expect(page.locator("#v2SelectedTemplateLabel")).not_to_contain_text(LEGACY["title"])
        page.get_by_role("button", name="关闭大图预览").click()
        legacy_action = "选择模板" if width == 390 else "选择"
        page.locator("#v2TemplateGrid").get_by_role("button", name=legacy_action, exact=True).click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(LEGACY["title"])
        new.click()
        expect(page.get_by_role("button", name="重新加载")).to_be_visible()
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        new.click()
        expect(page.get_by_role("button", name="可用模板 66")).to_be_visible()
        expect(page.locator(".sv2-card")).to_have_count(12)
        page.get_by_role("button", name="加载更多（12/66）").click()
        expect(page.locator(".sv2-card")).to_have_count(24)
        page.get_by_role("combobox", name="按模板用途筛选").select_option("product-commerce-visual")
        expect(page.locator(".sv2-card")).to_have_count(3)
        page.get_by_role("searchbox", name="搜索版式").fill("六格商品")
        expect(page.locator(".sv2-card")).to_have_count(1)
        assert REFERENCES not in reads
        preview_button = page.get_by_role("button", name="放大预览 六格商品故事")
        preview_button.click()
        zoom = page.get_by_role("dialog", name="六格商品故事")
        expect(zoom).to_be_visible()
        expect(zoom.get_by_text("可替换", exact=True)).to_be_visible()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(LEGACY["title"])
        page.keyboard.press("Escape")
        expect(zoom).not_to_be_visible()
        expect(preview_button).to_be_focused()
        preview_button.click()
        subject = page.locator("#v2SubjectInput")
        subject.evaluate("(field) => { field.value = 'Herbal soda'; }")
        zoom.get_by_role("button", name="选用 六格商品故事").click()
        expect(zoom).not_to_be_visible()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(selection["title"])
        expect(page.locator("#v2NoticeBar")).to_contain_text(selection["title"])
        expect(subject).to_have_value("Herbal soda")
        if width == 390:
            expect(page.locator("#mobileV2TemplateSummary")).to_contain_text(selection["title"])
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(selection["title"])
        new.click()
        expect(page.locator("[data-structured-case-id='case_structured_532']")).to_have_text("已选用")
        page.get_by_role("button", name="原案例 453").click()
        expect(page.locator(".sv2-reference")).to_have_count(24)
        page.locator(".sv2-reference").first.evaluate("(card) => { card.dataset.paginationProbe = 'retained'; }")
        page.get_by_role("button", name="加载更多（24/453）").click()
        expect(page.locator(".sv2-reference")).to_have_count(48)
        expect(page.locator(".sv2-reference").first).to_have_attribute("data-pagination-probe", "retained")
        if width == 1280:
            for loaded in range(48, 453, 24):
                page.get_by_role("button", name=f"加载更多（{loaded}/453）").evaluate("(button) => button.click()")
            expect(page.locator(".sv2-reference")).to_have_count(453)
            expect(page.get_by_role("button", name="加载更多")).not_to_be_visible()
        assert not any(url.startswith(GALLERY) and url.endswith("/preview") for url in reads)
        search = page.get_by_role("searchbox", name="搜索原案例")
        search.fill(LEGACY["title"])
        expect(page.locator(".sv2-reference")).to_have_count(0)
        search.fill("#532")
        expect(page.locator(".sv2-reference")).to_have_count(1)
        reference = next(row for row in references["cases"] if row["source_id"] == 532)
        gallery_zoom = page.get_by_role("dialog", name=reference["title"])
        trigger = page.get_by_role("button", name="放大预览 " + reference["title"])
        trigger.scroll_into_view_if_needed()
        expect(trigger.locator("img")).to_have_js_property("naturalWidth", 512)
        expect(page.locator(".sv2-reference")).to_contain_text("Alchemy 示意")
        trigger.click()
        expect(gallery_zoom.locator("img").last).to_have_js_property("naturalWidth", 1280)
        expect(gallery_zoom.locator("figcaption")).to_have_text("Alchemy 示意")
        assert reference["media"]["preview_url"] in reads
        gallery_zoom.get_by_role("button", name="看可用版式").click()
        expect(zoom).to_be_visible()
        expect(zoom.get_by_role("link", name="查看原案例")).to_have_attribute("href", selection["source_url"])
        zoom.get_by_role("button", name="关闭").click()
        sample = reference["media"]["sample"]
        assert sample["grid_url"] not in reads and sample["original_url"] not in reads
        page.get_by_role("button", name="展示样图").click()
        trigger.scroll_into_view_if_needed()
        expect(trigger.locator("img")).to_have_js_property("naturalWidth", 512)
        expect(page.locator(".sv2-reference")).to_contain_text("原样图")
        assert sample["grid_url"] in reads and sample["original_url"] not in reads
        trigger.click()
        expect(gallery_zoom.locator("img").last).to_have_js_property("naturalWidth", 1150)
        expect(gallery_zoom.locator("figcaption")).to_contain_text("Fixture Artist")
        gallery_zoom.get_by_role("button", name="关闭").click()
        assert reads.count(sample["original_url"]) == 1
        page.get_by_role("button", name="显示示意图").click()
        expect(search).to_have_value("#532")
        expect(page.locator(".sv2-reference")).to_contain_text("Alchemy 示意")
        usable = {item["source_id"] for group in catalog["groups"] for item in group["cases"]}
        raw_only = next(row for row in references["cases"] if row["source_id"] not in usable)
        search.fill(f"#{raw_only['source_id']}")
        expect(page.locator(".sv2-reference")).to_have_count(1)
        page.get_by_role("button", name="放大预览 " + raw_only["title"]).click()
        only = page.get_by_role("dialog", name=raw_only["title"])
        expect(only.get_by_role("link", name="查看原案例")).to_have_attribute("href", raw_only["source_url"])
        expect(only.get_by_role("button", name="看可用版式")).to_have_count(0)
        only.get_by_role("button", name="关闭").click()
        page.get_by_role("button", name="可用模板 66").click()
        page.get_by_role("searchbox", name="搜索版式").fill("六格商品")
        expect(preview_button.locator(".sv2-diagram")).to_be_visible()
        page.get_by_role("button", name="展示样图").click()
        preview_button.scroll_into_view_if_needed()
        expect(preview_button.locator("img")).to_have_js_property("naturalWidth", 512)
        assert reads.count(sample["original_url"]) == 1
        preview_button.click()
        expect(zoom.locator("img").last).to_have_js_property("naturalWidth", 1150)
        expect(zoom.get_by_text("可替换", exact=True)).to_be_visible()
        zoom.get_by_role("button", name="关闭").click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(selection["title"])
        expect(page.locator("#v2TemplateGrid")).not_to_be_visible()
        assert reads.count(REFERENCES) == 1
        assert errors == []
        assert writes == []
    finally:
        context.close()


def test_packaged_workbench_brings_structured_id_ratio_and_count_to_draft(browser, catalog, gallery):
    references, gallery_paths = gallery
    reference = next(row for row in references["cases"] if row["source_id"] == 532)
    response = subprocess.check_output([
        sys.executable, "-c",
        "import json; from alchemy_api_mcp.server import dispatch;"
        "print(json.dumps(dispatch({'id':1,'method':'resources/read','params':"
        "{'uri':'ui://alchemy/workbench.html'}})['result']['contents'][0]['text']))",
    ], env={**os.environ, "PYTHONPATH": str(BUNDLE)})
    packaged_panel = json.loads(response)
    host = """<style>iframe {display:block; width:100%; height:710px; border:0}</style>
    <textarea id="composer"></textarea><iframe src="/panel" sandbox="allow-scripts allow-same-origin"></iframe><script>
      const catalog = CATALOG_FIXTURE;
      const references = REFERENCES_FIXTURE;
      const legacy = LEGACY_FIXTURE;
      const media = MEDIA_FIXTURE;
      window.receipts = [];
      addEventListener("message", async ({source, data}) => {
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
            : path === "/api/v2/structured-templates/references" ? references
            : path.startsWith("/api/v2/templates/page") ? {items:[legacy]}
            : path === "/api/v2/prompt-cases/search" ? {cases:[legacy]}
            : path.startsWith("/api/v2/case-thumbnails/") ? media
            : path.startsWith("/api/v2/structured-templates/media/") ? await (await fetch(
              "/gallery-fixture?" + encodeURIComponent(path)
            )).json()
            : path === "/api/lab/rare-style-explorer/styles" ? {styles:[]} : null;
          result = payload ? {content:[{type:"text",text:JSON.stringify(payload)}]} : {isError:true};
        } else if (data.method === "ui/message") {
          document.querySelector("#composer").value = data.params.content[0].text;
        }
        source.postMessage({jsonrpc:"2.0",id:data.id,result},"*");
      });
    </script>""".replace("CATALOG_FIXTURE", json.dumps(catalog)).replace("REFERENCES_FIXTURE", json.dumps(references)) \
        .replace("LEGACY_FIXTURE", json.dumps(LEGACY)).replace("MEDIA_FIXTURE", json.dumps({
            "mime_type": "image/jpeg", "image_base64": base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode("ascii"),
        }))
    context = browser.new_context(viewport={"width": 920, "height": 800}, service_workers="block")
    context.add_init_script("""window.toolsForTest = {};
        Object.defineProperty(document, "modelContext", {value: { registerTool(tool) { toolsForTest[tool.name] = tool; } }});""")
    requests = []
    errors = []

    def fixture(route):
        requests.append(route.request.url)
        path = urlsplit(route.request.url).path
        if path == "/desktop-fixture":
            route.fulfill(body=host, content_type="text/html; charset=utf-8")
        elif path == "/panel":
            route.fulfill(body=packaged_panel, content_type="text/html; charset=utf-8")
        elif path == "/gallery-fixture":
            from urllib.parse import unquote
            media_path = unquote(urlsplit(route.request.url).query)
            image_file = Path(gallery_paths[media_path])
            route.fulfill(json={
                "mime_type": mimetypes.guess_type(image_file.name)[0] or "image/webp",
                "image_base64": base64.b64encode(image_file.read_bytes()).decode("ascii"),
            })
        else:
            route.abort()

    context.route("**/*", fixture)
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(ORIGIN + "/desktop-fixture")
        panel = page.frame_locator("iframe")
        expect(panel.locator("#catalog")).to_contain_text(LEGACY["title"])
        execute_search = "(body, query) => window.toolsForTest.alchemy_find_cards.execute({query})"
        matches = panel.locator("body").evaluate(execute_search, "Studio")
        assert [item["id"] for item in matches["cards"]] == [LEGACY["case_id"]]
        page.wait_for_function("(path) => window.receipts.every(row => row.params?.arguments?.path !== path)", arg=PREVIEW)
        panel.get_by_role("button", name="放大预览 " + LEGACY["title"]).click()
        legacy_zoom = panel.get_by_role("dialog", name=LEGACY["title"])
        expect(legacy_zoom.locator("img")).to_be_visible()
        expect(legacy_zoom.locator("figcaption")).to_have_text("")
        expect(panel.locator("#selected")).not_to_contain_text(LEGACY["title"])
        legacy_zoom.get_by_role("button", name="关闭").click()
        panel.get_by_role("button", name="选用 " + LEGACY["title"]).click()
        expect(panel.locator("#selected")).to_contain_text(LEGACY["title"])
        panel.get_by_role("tab", name="结构化模板").click()
        expect(panel.get_by_role("button", name="可用模板 66")).to_be_visible()
        reads_before_search = page.evaluate("window.receipts.filter(row => row.method === 'tools/call').length")
        matches = panel.locator("body").evaluate(execute_search, "六格商品")
        assert matches["library"] == "structured" and [item["id"] for item in matches["cards"]] == ["case_structured_532"]
        assert page.evaluate("window.receipts.filter(row => row.method === 'tools/call').length") == reads_before_search
        panel.get_by_role("button", name="原案例 453").click()
        expect(panel.locator(".sv2-reference")).to_have_count(24)
        panel.get_by_role("button", name="加载更多（24/453）").click()
        expect(panel.locator(".sv2-reference")).to_have_count(48)
        previously_read = page.evaluate("window.receipts.filter(row => row.method === 'tools/call').map(row => row.params.arguments.path)")
        assert not any(url.startswith(GALLERY) and url.endswith("/preview") for url in previously_read)
        assert (panel.locator("body").evaluate(execute_search, LEGACY["title"]))["cards"] == []
        matches = panel.locator("body").evaluate(execute_search, "#532")
        assert [item["template_id"] for item in matches["cards"]] == ["case_structured_532"]
        trigger = panel.get_by_role("button", name="放大预览 " + reference["title"])
        trigger.scroll_into_view_if_needed()
        expect(trigger.locator("img")).to_have_js_property("naturalWidth", 512)
        trigger.click()
        gallery_zoom = panel.get_by_role("dialog", name=reference["title"])
        expect(gallery_zoom.locator("img").last).to_have_js_property("naturalWidth", 1280)
        expect(gallery_zoom.locator("figcaption")).to_have_text("Alchemy 示意")
        gallery_zoom.get_by_role("button", name="看可用版式").click()
        zoom = panel.get_by_role("dialog", name="六格商品故事")
        expect(zoom).to_be_visible()
        zoom.get_by_role("link", name="查看原案例").click()
        page.wait_for_function("window.receipts.some(row => row.method === 'ui/open-link')")
        opened = page.evaluate("window.receipts.find(row => row.method === 'ui/open-link').params.url")
        assert opened == find_case(catalog, "case_structured_532")["source_url"]
        zoom.get_by_role("button", name="选用 六格商品故事").click()
        expect(panel.locator("#selected")).to_contain_text("六格商品故事")
        sample = reference["media"]["sample"]
        receipt_paths = "window.receipts.filter(row => row.method === 'tools/call').map(row => row.params.arguments.path)"
        assert sample["grid_url"] not in page.evaluate(receipt_paths)
        assert sample["original_url"] not in page.evaluate(receipt_paths)
        panel.get_by_role("button", name="展示样图").click()
        trigger.scroll_into_view_if_needed()
        expect(trigger.locator("img")).to_have_js_property("naturalWidth", 512)
        assert sample["grid_url"] in page.evaluate(receipt_paths)
        assert sample["original_url"] not in page.evaluate(receipt_paths)
        trigger.click()
        expect(gallery_zoom.locator("img").last).to_have_js_property("naturalWidth", 1150)
        gallery_zoom.get_by_role("button", name="关闭").click()
        assert page.evaluate(receipt_paths).count(sample["original_url"]) == 1
        panel.get_by_role("button", name="显示示意图").click()
        panel.locator('[data-product="lab"]').click()
        expect(panel.get_by_role("tab", name="结构化模板")).not_to_be_visible()
        expect(panel.locator("#search")).to_be_visible()
        panel.locator('[data-product="v2"]').click()
        panel.get_by_role("button", name="可用模板 66").click()
        panel.get_by_role("searchbox", name="搜索版式").fill("六格商品")
        expect(panel.locator('[data-structured-case-id="case_structured_532"]')).to_have_text("已选用")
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
        allowed = {"/api/access/capabilities", CATALOG, REFERENCES, PREVIEW, GRID,
                   "/api/v2/prompt-cases/search", "/api/lab/rare-style-explorer/styles"}
        catalog_calls = page.evaluate(receipt_paths)
        assert all(path in allowed or path in gallery_paths or path.startswith("/api/v2/templates/page") for path in catalog_calls)
        assert catalog_calls.count(REFERENCES) == catalog_calls.count(PREVIEW) == 1
        assert catalog_calls.count(reference["media"]["preview_url"]) == 1
        assert catalog_calls.count("/api/v2/prompt-cases/search") == 1
        assert all("/api/" not in url for url in requests)
        assert errors == []
    finally:
        context.close()
