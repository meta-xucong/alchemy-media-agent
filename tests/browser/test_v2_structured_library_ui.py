"""Browse the shipped web, H5 and packaged MCP surfaces using a fake account."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import pytest
from PIL import Image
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
CARD_ID = base64.urlsafe_b64encode(b"poster/fixture.jpg").decode("ascii").rstrip("=")
CARD_GRID = f"/api/v2/case-thumbnails/grid/id/{CARD_ID}"
CARD_PREVIEW = f"/api/v2/case-thumbnails/preview/id/{CARD_ID}"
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
REVIEW_DOWNLOAD = "/api/v2/outputs/review-fixture/download"
V1_HISTORY_DOWNLOAD = "/v1/outputs/review-fixture/download"
LEGACY_BROWSER = """delete AbortSignal.timeout; delete AbortSignal.any;
    delete AbortSignal.prototype.reason; delete Array.prototype.at; delete Object.hasOwn;"""


@pytest.fixture
def native_download_origin():
    pixels = PREVIEW_FIXTURE.read_bytes()
    media_type = mimetypes.guess_type(PREVIEW_FIXTURE.name)[0]

    class DownloadHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path not in {REVIEW_DOWNLOAD, V1_HISTORY_DOWNLOAD}:
                self.send_error(404)
                return
            if url.path == REVIEW_DOWNLOAD and parse_qs(url.query).get("direct") != ["true"]:
                self.send_response(302)
                self.send_header("Location", "http://media.unreachable.invalid/original")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(pixels)))
            self.end_headers()
            self.wfile.write(pixels)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), DownloadHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("width,height", [(320, 640), (390, 844), (1366, 768)])
@pytest.mark.parametrize("product", ["v1", "v2"])
def test_account_history_download_after_media_retirement(browser, native_download_origin, product, width, height):
    mobile = width < 600
    folder, script = ("mobile_static", "mobile.js") if mobile else ("static", "app.js")
    directory = APP / folder
    html = re.sub(r"<script\b[^>]*\bsrc=[^>]*></script>", "", (directory / "index.html").read_text(encoding="utf-8"))
    origin = native_download_origin
    is_v1 = product == "v1"
    original = V1_HISTORY_DOWNLOAD if is_v1 else REVIEW_DOWNLOAD
    expected = origin + original + ("" if is_v1 else "?direct=true")
    old_root = "v1/generated_images" if is_v1 else "v2/outputs"
    item = {
        "id" if is_v1 else "output_id": "review-fixture",
        "account_history_source": product,
        "prompt": "An old account history entry with a very long prompt. " * 60,
        "download_url": f"https://media.unreachable.invalid/dl/{old_root}/job/review-fixture.png",
        "preview_url": "/preview",
        "thumbnail_url": "/thumbnail",
        "format": PREVIEW_FIXTURE.suffix.lstrip("."),
    }
    outside = []

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname == "media.unreachable.invalid":
            outside.append(url.hostname)
        if f"{url.scheme}://{url.netloc}" != origin or route.request.method != "GET":
            return route.abort()
        if url.path == "/":
            return route.fulfill(body=html, content_type="text/html; charset=utf-8")
        if url.path == original:
            return route.continue_()
        if url.path in {"/preview", "/thumbnail"}:
            return route.fulfill(path=PREVIEW_FIXTURE)
        if url.path.startswith(("/static/", "/mobile-static/")) and url.path.endswith(".css"):
            return route.fulfill(path=APP / url.path.lstrip("/").replace("mobile-static/", "mobile_static/"))
        return route.abort()

    with browser.new_context(viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=mobile) as ctx:
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.route("**/*", serve)
        page.goto(origin)
        page.evaluate("origin => { window.ALCHEMY_V2_MEDIA_BASE = origin + '/api/v2'; }", origin)
        page.add_script_tag(content=(directory / script).read_text(encoding="utf-8"))
        page.evaluate("item => { bindControls(); openAccountHistoryLightbox(item); }", item)
        expect(page.locator("#lightboxImage")).not_to_have_js_property("naturalWidth", 0)
        link = page.locator("#lightboxDownload")
        expect(link).to_have_js_property("href", expected)
        link.scroll_into_view_if_needed()
        box = link.bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= width + 1
        assert 0 <= box["y"] and box["y"] + box["height"] <= height + 1
        with page.expect_download() as download:
            link.tap() if mobile else link.click()
        assert download.value.path().read_bytes() == PREVIEW_FIXTURE.read_bytes()
        assert not outside


@pytest.mark.parametrize("width", [320, 390, 1280], ids=["narrow-h5", "h5", "desktop"])
def test_v2_cards_and_preview_keep_long_review_separate_from_actions(browser, native_download_origin, width):
    mobile = width < 600
    folder, script, url_prefix = ("mobile_static", "mobile.js", "/mobile-static/") if mobile else (
        "static", "app.js", "/static/"
    )
    directory = APP / folder
    html = re.sub(r"<script\b[^>]*\bsrc=[^>]*></script>", "", (directory / "index.html").read_text(encoding="utf-8"))
    image_url = "/api/v2/image/history/review-fixture/preview"
    thumb_url = "/api/v2/image/history/review-fixture/thumbnail"
    origin = native_download_origin
    pixels = PREVIEW_FIXTURE.read_bytes()
    reason = "Verify the reference placement and preserve the requested layout. " * 10 + "检查版式与标识位置。" + "A" * 128
    output = {
        "output_id": "review-fixture",
        "created_at": "2026-12-07T09:21:00Z",
        "preview_url": image_url,
        "thumbnail_url": thumb_url,
        "download_url": REVIEW_DOWNLOAD,
        "format": "jpeg",
        "prompt": "重新设计菜单海报",
        "review": {"analysis_mode": "vision_model", "decision": "needs_review", "revision_directives": [reason]},
    }

    def route_request(route):
        url = urlsplit(route.request.url)
        if f"{url.scheme}://{url.netloc}" != origin or route.request.method != "GET":
            route.abort()
        elif url.path == "/":
            route.fulfill(body=html, content_type="text/html; charset=utf-8")
        elif url.path in {image_url, thumb_url, "/share/poster"}:
            route.fulfill(body=pixels, content_type="image/jpeg")
        elif url.path == REVIEW_DOWNLOAD:
            route.continue_()
        elif url.path == "/static/alchemy-appearance.css":
            route.fulfill(path=APP / "static/alchemy-appearance.css", content_type="text/css")
        elif url.path.startswith(url_prefix) and url.path.endswith(".css"):
            route.fulfill(path=directory / url.path.removeprefix(url_prefix), content_type="text/css")
        else:
            route.abort()

    with browser.new_context(viewport={"width": width, "height": 680}, is_mobile=mobile, has_touch=mobile) as context:
        page = context.new_page()
        page.set_default_timeout(4000)
        page.route("**/*", route_request)
        page.goto(origin)
        page.evaluate("origin => { window.ALCHEMY_V2_MEDIA_BASE = origin + '/api/v2'; }", origin)
        page.add_script_tag(content=(directory / script).read_text(encoding="utf-8"))
        page.evaluate("bindControls()")
        page.evaluate("""item => {
            document.querySelector("[data-panel].active")?.classList.remove("active");
            const panel = document.querySelector("#v2Tab");
            panel.hidden = false;
            panel.classList.add("active");
            renderV2History([item, {
                ...item,
                output_id: "review-without-reason",
                review: { analysis_mode: "vision_model", decision: "pass" },
            }]);
        }""", output)
        cards = page.locator("#v2HistoryGrid .v2-history-card")
        card_details = cards.first.locator("details")
        summary = card_details.locator("summary")
        trigger = summary.get_by_text("原因", exact=True)
        expect(trigger).to_have_css("font-size", "10px")
        expect(summary).to_have_accessible_name("需确认，查看审核原因")
        expect(card_details.locator("p")).to_be_hidden()
        expect(cards.last.locator("details")).to_have_count(0)
        assert 24 <= summary.bounding_box()["height"] <= 28
        first_meta = cards.first.locator(".v2-history-meta").bounding_box()
        last_meta = cards.last.locator(".v2-history-meta").bounding_box()
        assert abs(first_meta["height"] - last_meta["height"]) <= 1
        summary.tap() if mobile else summary.press("Enter")
        expect(card_details.locator("p")).to_be_visible()
        expect(card_details.locator("p")).to_have_text(reason)
        assert card_details.evaluate("element => element.scrollWidth <= element.clientWidth")
        summary.tap() if mobile else summary.press("Enter")
        expect(card_details.locator("p")).to_be_hidden()

        review = page.locator("#lightboxV2Review")
        status = review.locator("#lightboxV2ReviewStatus")
        details = review.locator("details")
        prompt = page.locator("#lightboxPromptBtn")
        download = page.locator("#lightboxDownload")
        for open_lightbox in (
            "item => openV2HistoryLightbox(item)",
            "item => { renderV2Outputs([item], { prompt_plan: { prompt: item.prompt } }); "
            "document.querySelector('#v2Outputs .v2-live-preview').click(); }",
        ):
            page.evaluate(open_lightbox, output)
            expect(page.locator("#lightboxImage")).not_to_have_js_property("naturalWidth", 0)
            assert prompt.bounding_box()["height"] < 90, "Long review stretched the prompt action"
            expect(status).to_have_text("视觉审核需确认，图片已保留")
            expect(details.locator("p")).to_be_hidden()
            assert details.evaluate("element => element.open") is False
            expect(prompt).not_to_contain_text("Verify the reference placement")
            assert download.bounding_box()["height"] < 90

            details.locator("summary").click()
            expect(details.locator("p")).to_have_text(reason)
            assert details.evaluate("element => element.scrollWidth <= element.clientWidth")
            assert download.bounding_box()["height"] < 90
            prompt.tap() if mobile else prompt.click()
            expect(page.locator("#lightboxPromptText")).to_contain_text(output["prompt"])
            expect(page.locator("#lightboxPromptText")).to_be_in_viewport()
            page.locator("#closePromptPanelBtn").click()
            share_button = page.locator("#lightboxActionBar").get_by_role("button", name="分享", exact=True)
            share_button.tap() if mobile else share_button.click()
            share = page.locator(".share-poster-sheet")
            expect(share.locator("img")).not_to_have_js_property("naturalWidth", 0)
            poster_url = share.locator("img").get_attribute("src")
            assert parse_qs(urlsplit(poster_url).query)["image"] == [origin + REVIEW_DOWNLOAD + "?direct=true"]
            share.get_by_role("button", name="关闭", exact=True).click()
            expect(share).to_have_count(0)

            expect(download).to_have_attribute("href", origin + REVIEW_DOWNLOAD + "?direct=true")
            with page.expect_download() as received:
                download.tap() if mobile else download.click()
            assert received.value.path().read_bytes() == pixels
            expect(download).to_have_text("下载原图")
            page.locator("#closeImageLightboxBtn").click()

        page.evaluate("item => openV2HistoryLightbox(item)", {
            **output, "review": {"analysis_mode": "vision_model", "decision": "pass"},
        })
        expect(status).to_have_text("视觉审核通过")
        expect(details).to_be_hidden()
        assert details.evaluate("element => element.open") is False


@pytest.fixture(scope="module")
def catalog():
    return json.loads(subprocess.check_output([
        sys.executable, "-c",
        "import json; from app.services.structured_templates import structured_template_catalog; "
        "print(json.dumps(structured_template_catalog(), ensure_ascii=True))",
    ], cwd=ROOT / "custom_media_agent_2_0"))


@pytest.fixture(scope="module")
def search_pages():
    """Use the V2 ranker offline, never route searches to a running service."""
    return json.loads(subprocess.check_output([
        sys.executable, "-B", "-c", """
import json,sys
from app.services.evolink_search import search_evolink_cases
from app.schemas import EvolinkCaseSearchRequest
pages={}
for q, facet in json.load(sys.stdin):
    cursor=None
    for _ in range(2):
        result = search_evolink_cases(EvolinkCaseSearchRequest(
            query_text=q, library="structured", facet=facet, cursor=cursor, limit=24))
        pages.setdefault(q,{}).setdefault(facet,{})[cursor or ""] = result.model_dump(mode="json")
        cursor=result.next_cursor
        if not cursor: break
print(json.dumps(pages,ensure_ascii=True))
"""], cwd=ROOT / "custom_media_agent_2_0", input=json.dumps([
        [text, ""] for text in [LEGACY["title"], "六宫格柠檬饮料微缩广告", "#340", "#52", "海报",
                                "电商主图", "山脊人像", "Cloud balloon ridge travel portrait"]
    ] + [[text, "product-commerce-visual"] for text in [LEGACY["title"], "六宫格柠檬饮料微缩广告"]]).encode()))


@pytest.fixture(scope="module")
def gallery(tmp_path_factory):
    storage = tmp_path_factory.mktemp("structured-case-gallery")
    references = json.loads(subprocess.check_output([
        sys.executable, "-c",
        "import json; from app.services.structured_templates import structured_case_references; "
        "print(json.dumps(structured_case_references(), ensure_ascii=True))",
    ], cwd=ROOT / "custom_media_agent_2_0"))
    for row in references["cases"]:
        row["media"] = None
    sample = {
        "kind": "original",
        "author": "Fixture Artist",
        "grid_url": GALLERY + "aabbccddeeff0011/532/sample-grid",
        "original_url": GALLERY + "aabbccddeeff0011/532/original",
    }
    reference = next(row for row in references["cases"] if row["source_id"] == 532)
    illustration_path = GALLERY + "aabbccddeeff0011/532/grid"
    reference["media"] = {"kind": "illustration", "grid_url": illustration_path, "sample": sample}
    with Image.new("RGB", (512, 289), "#bc99d3") as image:
        image.save(storage / "grid.webp")
    with Image.new("RGB", (1150, 650), "#91cbf9") as image:
        image.save(storage / "original.png")
        image.thumbnail((512, 640))
        image.save(storage / "sample-grid.webp")
    return references, {
        illustration_path: str(storage / "grid.webp"),
        sample["grid_url"]: str(storage / "sample-grid.webp"),
        sample["original_url"]: str(storage / "original.png"),
    }


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        executable = os.environ.get("ALCHEMY_TEST_CHROMIUM_EXECUTABLE")
        browser = pw.chromium.launch(headless=True, executable_path=executable)
        yield browser
        browser.close()


@pytest.mark.parametrize("width", [360, 1280])
def test_gallery_previews_reserve_the_same_space_without_aspect_ratio(browser, width):
    css = (APP / "static/v2-structured-library.css").read_text(encoding="utf-8")
    page = browser.new_page(offline=True, viewport={"width": width, "height": 800})
    try:
        boxes = []
        for legacy in (False, True):
            page.set_content('<div class="v2-gallery-grid">' + "".join(
                f'<article class="v2-gallery-card {kind}"><button class="v2-gallery-preview"><img></button>'
                '<button class="v2-gallery-select">Select</button></article>'
                for kind in ("v2-template-card", "sv2-card")) + "</div>")
            # Simulate both the unknown property and the negative feature query.
            page.add_style_tag(content=css.replace("aspect-ratio:", "unsupported-ratio:") if legacy else css)
            geometry = page.locator(".v2-gallery-preview").evaluate_all("""items => items.map(el => {
                const {width, height, bottom} = el.getBoundingClientRect();
                return [width, height, el.firstChild.offsetHeight, el.nextElementSibling.getBoundingClientRect().top - bottom];
            })""")
            for w, h, img_h, gap in geometry:
                assert w > 100 and h == pytest.approx(w * 1.25, abs=1)
                assert img_h == pytest.approx(h, abs=1) and gap >= -1
            boxes.append(geometry)
        for modern, legacy in zip(*boxes):
            assert modern == pytest.approx(legacy, abs=1)
    finally:
        page.close()


def test_thumbnail_address_preserves_version_and_read_scope(browser):
    page = browser.new_page(offline=True)
    try:
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        for variant in ("grid", "preview"):
            for name in ("ad-creative_case174/output.jpg", "portrait_0181/Photo-2.WEBP"):
                path = f"/api/v2/case-thumbnails/{variant}/images/{name}?v=abc-123"
                key = base64.urlsafe_b64encode(name.encode()).decode().rstrip("=")
                target = f"/api/v2/case-thumbnails/{variant}/id/{key}?v=abc-123"
                assert page.evaluate("""url => {
                    const map = globalThis.v2ThumbnailTransportUrl || (x => x);
                    return [map(url), map(map(url)), isV2CardGrid(map(url))];
                }""", path) == [target, target, variant == "grid"]
        for path in ("/api/v2/case-assets/images/poster/fixture.jpg", GALLERY + "0123456789abcdef/101/grid",
                     GRID.replace("poster", ".."), GRID.replace(".jpg", ".svg"), "https://other.test" + GRID):
            assert page.evaluate("url => v2ThumbnailTransportUrl(url)", path) == path
    finally:
        page.close()


@pytest.mark.parametrize("legacy", [False, True], ids=["modern", "without-abort-reason"])
def test_catalog_recovers_stalled_headers_and_body_once_without_replaying_writes(browser, legacy):
    """Replay the two device stalls without waiting for OS socket timeouts."""
    page = browser.new_page(offline=True, service_workers="block")
    page.clock.install()
    if legacy:
        assert page.evaluate("delete AbortSignal.prototype.reason && !('reason' in new AbortController().signal)")
    page.add_script_tag(path=APP / "static/v2-structured-library.js")
    try:
        page.evaluate("""grid => {
            window.read = window.fetchV2CatalogRead || fetch;
            window.run = (mode, url = '/api/v2/prompt-cases/search', method = 'POST', owned = true) => {
                window.calls = []; window.ended = null; window.active = true;
                window.parentRead = new AbortController();
                Object.defineProperty(navigator, 'onLine', {configurable:true, value:mode !== 'offline'});
                window.fetch = async (path, init) => {
                    calls.push([path, init.body, init.headers.Authorization, init.signal]);
                    if (mode === 'hang') return new Promise(() => {});
                    if (mode === 'twice') throw new TypeError('network down');
                    if (typeof mode === 'number') return new Response('error', {status:mode});
                    if (calls.length === 1) {
                        if (mode === 'headers') return new Promise(() => {});
                        if (mode === 'cut') return new Response('{"cases":');
                        if (mode === 'offline') throw new TypeError('offline');
                        if (mode === 'partial' || mode === 'slow') {
                            return new Response(new ReadableStream({start(c) {
                                window.part = () => c.enqueue(new Uint8Array([1]));
                                window.finish = () => c.close();
                                part();
                            }}), {headers:{'Content-Type':'image/webp','Content-Length':'4'}});
                        }
                        throw new TypeError('disconnected');
                    }
                    return path === grid ? new Response('data', {headers:{'Content-Type':'image/webp'}})
                        : Response.json({cases:[1]});
                };
                read(url, {method, signal:owned ? parentRead.signal : undefined, headers:{Authorization:'test-only'},
                    body:method === 'POST' ? '{"query_text":"one"}' : undefined}, () => active)
                    .then(async r => {window.ended = !r.ok ? r.status :
                        url === grid ? (await r.blob()).size : (await r.json()).cases[0]})
                    .catch(e => {window.ended = e?.name || 'missing reason'});
            };
        }""", GRID)
        assert page.evaluate("typeof window.fetchV2CatalogRead") == "function"
        for mode in ("headers", "cut", "partial", "reset"):
            page.evaluate("([mode, grid]) => mode === 'partial' ? run(mode, grid, 'GET') : run(mode)", [mode, GRID])
            page.clock.run_for(6500)
            assert page.evaluate("[ended, calls.length, calls[0][3].aborted]") == [4 if mode == "partial" else 1, 2, True]
            assert page.evaluate("JSON.stringify(calls[0].slice(0,3)) === JSON.stringify(calls[1].slice(0,3))")
        page.evaluate("run('headers'); dispatchEvent(new Event('offline'))")
        page.clock.run_for(500)
        assert page.evaluate("[ended, calls.length]") == [1, 2]
        page.evaluate("grid => run('slow', grid, 'GET')", GRID)
        for _ in range(3):
            page.clock.run_for(1500)
            page.evaluate("part()")
        page.evaluate("finish()")
        assert page.evaluate("[ended, calls.length]") == [4, 1]
        page.evaluate("run('offline')")
        page.clock.run_for(5000)
        assert page.evaluate("calls.length") == 1
        page.evaluate("dispatchEvent(new Event('online'))")
        page.clock.run_for(200)
        assert page.evaluate("[ended, calls.length]") == [1, 2]
        for stop in ("parentRead.abort()", "window.active = false"):
            page.evaluate("run('headers')")
            page.evaluate(stop)
            page.clock.run_for(15000)
            assert page.evaluate("[ended, calls.length]") == ["AbortError", 1]
        for status in (401, 403, 409, 422, 429, 503):
            page.evaluate("n => run(n)", status)
            page.clock.run_for(200)
            assert page.evaluate("[ended, calls.length]") == [status, 1]
        for path, method in [("/api/v2/generations", "POST"), (GRID, "POST"),
                             (PREVIEW, "GET"), ("/api/v2/assets", "POST")]:
            page.evaluate("args => run('reset', ...args)", [path, method])
            page.clock.run_for(1000)
            assert page.evaluate("[ended, calls.length]") == ["TypeError", 1]
        # Reads without a UI owner and shared grid slots remain bounded.
        page.evaluate("run('twice', undefined, 'POST', false)")
        page.clock.run_for(30000)
        assert page.evaluate("[ended, calls.length]") == ["TypeError", 2]
        page.evaluate("run('hang', undefined, 'POST', false)")
        page.clock.run_for(30000)
        assert page.evaluate("[ended, calls.length]") == ["TimeoutError", 2]
        page.evaluate("grid => run('hang', grid, 'GET')", GRID)
        page.clock.run_for(30000)
        assert page.evaluate("[ended, calls.length]") == ["TimeoutError", 2]
        page.evaluate("grid => run('partial', grid, 'GET')", GRID)
        page.evaluate("parentRead.abort()")
        page.clock.run_for(4000)
        assert page.evaluate("[ended, calls.length]") == ["AbortError", 1]
    finally:
        page.close()


def test_catalog_reopens_after_real_socket_closes_mid_response(browser):
    """Send headers and half a body over loopback, then close the connection."""
    path = "/api/v2/prompt-cases/search"
    bodies = []
    hints = []
    downloads = []
    pixels = PREVIEW_FIXTURE.read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, content, mime, cut=False):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content[:len(content) // 2] if cut else content)

        def do_GET(self):
            if self.path == "/":
                self.reply(b"<body></body>", "text/html")
            elif self.path == GRID:
                downloads.append(self.headers.get("X-Alchemy-Grid"))
                self.reply(pixels, "image/jpeg", len(downloads) == 1)
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != path:
                return self.send_error(404)
            bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
            hints.append((self.headers.get("X-Alchemy-Search-Card"), self.headers.get("Authorization")))
            if hints[-1][0]:
                self.reply(b'{"cases":[123],"lead_card":{"webp":"' + b'x' * 1024 + b'"}}', "application/json", True)
            else:
                self.reply(b'{"cases":[123]}', "application/json")

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        page = browser.new_page(service_workers="block")
        try:
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.add_script_tag(path=APP / "static/v2-structured-library.js")
            result = page.evaluate("""async ([path, grid]) => {
                const headers = new Headers({"X-Alchemy-Search-Card":"card-v1",Authorization:"Bearer local"});
                const page = await fetchV2CatalogRead(path, {method:"POST", body:'{"query_text":"coffee"}',headers});
                if (!headers.has("X-Alchemy-Search-Card")) throw Error("mutated caller headers");
                const image = await fetchV2CatalogRead(grid, {headers:{"X-Alchemy-Grid":"card-v1"}});
                const bitmap = await createImageBitmap(await image.blob());
                return [(await page.json()).cases,bitmap.width,bitmap.height];
            }""", [path, GRID])
            with Image.open(BytesIO(pixels)) as photo:
                assert result == [[123], *photo.size]
            assert bodies == [b'{"query_text":"coffee"}'] * 2
            assert hints == [("card-v1", "Bearer local"), (None, "Bearer local")]
            assert downloads == ["card-v1"] * 2
        finally:
            page.close()
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("mobile", [True, False])
def test_v2_stalled_grid_releases_slot_and_retries_in_place(browser, mobile):
    page = browser.new_page(viewport={"width": 390 if mobile else 1340, "height": 900},
                            offline=True, is_mobile=mobile, has_touch=mobile)
    page.set_default_timeout(4000)
    page.set_content("""<meta name="viewport" content="width=device-width, initial-scale=1">
            <main data-v2-library><div data-v2-library-tabs></div><div data-v2-legacy-library>
            <article class="v2-gallery-card" style="width:150px"><button class="v2-gallery-preview"><img></button>
            <button class="v2-gallery-select">Select</button></article></div>
            <div data-v2-structured-library></div></main>""")
    page.add_style_tag(path=APP / "static/v2-structured-library.css")
    page.add_script_tag(path=APP / "static/v2-structured-library.js")
    try:
        page.evaluate("""([grid, full, data]) => {
            const target = document.querySelector('.v2-gallery-preview');
            window.attempts = []; window.outcome = []; window.clicked = [];
            target.onclick = () => clicked.push("preview");
            document.querySelector('.v2-gallery-select').onclick = () => clicked.push("choice");
            const lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected: () => null,
                resolveMedia: async url => {
                    attempts.push(url);
                    if (attempts.length === 1) throw new DOMException('stalled', 'TimeoutError');
                    return { url: data };
                },
            });
            document.getElementById("v2-library-tab-legacy").click();
            lib.observeThumbnail(target, target.querySelector("img"), grid, {
                fallback: full, onResult: ok => outcome.push(ok)
            });
        }""", [GRID, PREVIEW, "data:image/jpeg;base64," + base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode()])
        page.wait_for_function("attempts.length > 0")
        assert page.evaluate("attempts") == [GRID]
        page.locator(".v2-gallery-select").click()
        again = page.locator(".sv2-reload-grid")
        preview = page.locator(".v2-gallery-preview").bounding_box()
        box = again.bounding_box()
        assert preview["y"] <= box["y"] and box["y"] + box["height"] <= preview["y"] + preview["height"]
        again.tap() if mobile else again.click()
        page.wait_for_function("outcome.at(-1) === true")
        expect(again).to_have_count(0)
        page.locator(".v2-gallery-preview").click()
        assert page.evaluate("[attempts, clicked]") == [[GRID, GRID], ["choice", "preview"]]
    finally:
        page.close()


@pytest.mark.parametrize("legacy", [False, True])
def test_active_catalog_search_recovers_after_consecutive_timeouts(browser, legacy):
    page = browser.new_page(offline=True)
    try:
        page.clock.install()
        if legacy:
            page.evaluate(LEGACY_BROWSER)
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""() => {
            window.online = true;
            Object.defineProperty(navigator, "onLine", {get:()=>online});
            window.start = (stopAt) => {
                window.calls=[]; window.result=null; window.controller=new AbortController();
                window.fetch = async (url, init) => {
                    calls.push([url,init.body,init.cache]);
                    if(calls.length<stopAt) return new Promise(()=>{});
                    return Response.json({cases:[7]});
                };
                fetchV2CatalogRead("/api/v2/prompt-cases/search", {
                    method:"POST",body:'{"similar_case_id":"case_test"}',signal:controller.signal,
                }).then(r=>r.json()).then(x=>window.result=x.cases[0], e=>window.result=e.name);
            };
            start(4);
        }""")
        page.clock.run_for(12000)
        assert page.evaluate("[calls.length,result]") == [2, None]
        page.evaluate("window.online=false")
        page.clock.run_for(30000)
        assert page.evaluate("calls.length") == 2
        page.evaluate("window.online=true; dispatchEvent(new Event('online'))")
        page.clock.run_for(23000)
        assert page.evaluate("[calls.length,result,new Set(calls.map(c=>c[1])).size,calls[3][2]]") == [4, 7, 1, "no-store"]
        page.evaluate("start(8)")
        page.clock.run_for(11500)
        page.evaluate("controller.abort(); dispatchEvent(new Event('online'))")
        page.clock.run_for(65000)
        assert page.evaluate("[calls.length,result]") == [2, "AbortError"]
    finally:
        page.close()


def test_deferred_grid_can_complete_on_a_consistently_slow_connection(browser):
    page = browser.new_page(offline=True)
    try:
        page.clock.install()
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""grid=>{
            window.calls=[]; window.size=0;
            Object.defineProperty(navigator,'onLine',{value:true});
            window.fetch = async (url, init)=>{
                calls.push(init.cache);
                await new Promise(resolve=>setTimeout(resolve,9000));
                return new Response('slow', {headers:{'content-type':'image/webp'}});
            };
            fetchV2CatalogRead(grid,{signal:new AbortController().signal},()=>true,true)
              .then(r=>r.blob()).then(b=>window.size=b.size,()=>window.size=-1);
        }""", GRID)
        page.clock.run_for(11500)
        assert page.evaluate("[calls,size]") == [["no-store"], 4]
    finally:
        page.close()


@pytest.mark.parametrize("mode", ["warm", "other-id", "other-path", "broken", "old-api", "clear-pending"])
def test_only_matching_search_card_saves_the_first_read(browser, mode):
    pixels = BytesIO()
    Image.new("RGB", (13, 9), "blue").save(pixels, format="WEBP")
    page = browser.new_page(offline=True)
    try:
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""([grid,webp,mode])=>{
            const url=grid.replace('/grid/','/');
            const first={case_id:'case_first',title:'Alpha',preview_url:url};
            window.reads=[];window.queries=[];window.picked=null;
            const lib=window.lib=mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected:()=>picked, select:row=>{picked=row.case_id},
                resolveMedia:async path=>{
                    reads.push(path); return {url:'data:image/webp;base64,'+webp};
                },
                searchPage:async (body,signal,headers)=>{
                    queries.push([body,headers]);
                    const response={cases:[],related_cases:[first],total:0};
                    if(mode!=='old-api'&&queries.length===1)response.lead_card={
                        case_id:mode==='other-id'?'case_second':first.case_id,
                        preview_url:mode==='other-path'?url+'0':url,
                        webp:mode==='broken'?webp.slice(0,24):webp,
                    };
                    return response;
                }
            });
            document.querySelector('#v2-library-tab-all').click();
        }""", [GRID, base64.b64encode(pixels.getvalue()).decode(), mode])
        card = page.locator(".sv2-discovery article")
        for i in range(3):
            if i == 2:
                page.evaluate("lib.clearTileCache()")
            if mode == "clear-pending" and i == 0:
                page.evaluate("""async () => {
                    const root = document.querySelector("main");
                    root.hidden = true;
                    await lib.search('example');
                    lib.clearTileCache();
                    root.hidden = false;
                }""")
            else:
                page.evaluate("lib.search('example')")
            expect(card.locator("img")).to_be_visible(timeout=3000)
            assert card.locator("img").evaluate("img=>img.naturalWidth") == 13
            assert page.evaluate("reads.length") == (0 if mode == "warm" else 1) + (i == 2)
            hint = page.evaluate("queries[queries.length-1][1]?.['X-Alchemy-Search-Card']")
            assert hint == ("card-v1,case_first" if i == 1 else "card-v1")
            assert page.evaluate("queries.every(([b])=>b.query_text==='example'&&!('lead_card' in b))")
        card.locator(".v2-gallery-select").click()
        assert page.evaluate("picked") == "case_first"
        card.locator(".v2-gallery-preview").click()
        expect(page.locator("dialog img")).to_be_visible()
        assert page.evaluate("reads.at(-1)") == PREVIEW
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
def test_v2_result_alignment_does_not_download_discarded_neighbors(browser, mobile):
    page = browser.new_page(offline=True, viewport={"width": 360 if mobile else 1366, "height": 760},
                            is_mobile=mobile, has_touch=mobile)
    try:
        page.clock.install()
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""([grid, raw]) => {
            window.IntersectionObserver = undefined;
            window.reads = [];
            window.epoch = 1;
            window.lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected: () => null, mediaEpoch: () => epoch, onSearchDemand: () => {},
                searchPage: async ({query_text, similar_case_id}) => {
                    if (similar_case_id) await new Promise(done => setTimeout(done, 900));
                    const names = similar_case_id ? ['follow', 'neighbor'] : [query_text, 'side'];
                    const cases = names.map(id => ({case_id:'case_'+id,
                        preview_url:grid.replace('/grid/','/').replace('fixture',id)}));
                    return {cases, lead_card:{...cases[0],webp:raw}};
                },
                resolveMedia: async (path, {signal}) => {
                    reads.push(path);
                    return {url:'data:image/webp;base64,'+raw};
                }
            });
            document.querySelector('#v2-library-tab-all').click();
        }""", [GRID, _tile_webp()])
        cards = page.locator(".sv2-discovery article img")
        for name in ("first", "second", "first"):
            page.evaluate("name => lib.search(name)", name)
            expect(cards.first).to_be_visible()
            page.evaluate("document.dispatchEvent(new Event('scroll'))")
            assert page.evaluate("reads") == []
        page.clock.fast_forward(1000)
        expect(cards.nth(1)).to_be_visible()
        assert page.evaluate("reads") == [GRID.replace("fixture", "side")]
        page.evaluate("lib.search('second')")
        expect(cards.nth(1)).to_be_visible()
        assert page.evaluate("reads.length") == 1
        # A slow visual response needs more than the text search grace period.
        # Intentional browsing immediately wakes the list on either surface.
        page.locator(".sv2-discovery .sv2-similar").first.evaluate("button => button.click()")
        page.clock.run_for(930)
        expect(cards.first).to_be_visible()
        page.clock.run_for(330)
        assert page.evaluate("reads.length") == 1
        page.evaluate("type => document.dispatchEvent(new Event(type))", "touchmove" if mobile else "wheel")
        expect(cards.nth(1)).to_be_visible()
        assert page.evaluate("reads.at(-1)") == GRID.replace("fixture", "neighbor")
    finally:
        page.close()


@pytest.mark.parametrize("stop", ["reuse", "inline", "decoding", "signout", "tab"])
def test_only_inflight_visible_grid_can_finish_during_a_new_search(browser, stop):
    page = browser.new_page(offline=True)
    try:
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""([path, raw]) => {
            window.IntersectionObserver = undefined;
            window.reads = [];
            window.epoch = 1;
            const card = name => ({case_id:'case_'+name, preview_url:path.replace('/grid/','/').replace('fixture',name)});
            window.lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected: () => null, mediaEpoch: () => epoch, onSearchDemand: () => {},
                searchPage: async ({query_text}) => {
                    const cases = [card(query_text), card('neighbor'), card('other')];
                    if (query_text === 'next') await new Promise(done => window.complete = done);
                    return {cases, lead_card:{...cases[0],webp:raw}};
                },
                resolveMedia: (url, {signal}) => new Promise(done => {
                    const blob = new Blob([Uint8Array.from(atob(raw), c => c.charCodeAt(0))], {type:'image/webp'});
                    reads.push({url, signal, finish: () => done({url:URL.createObjectURL(blob), objectUrl:true, blob})});
                })
            });
            document.querySelector('#v2-library-tab-all').click();
            return lib.search('old');
        }""", [GRID, _tile_webp()])
        page.wait_for_function("reads.length === 2")
        page.evaluate("""async stop => {
            const decode = HTMLImageElement.prototype.decode;
            if (stop === 'decoding') {
                let start;
                const ready = new Promise(resolve => start = resolve);
                const gate = new Promise(resolve => window.releaseDecode = resolve);
                HTMLImageElement.prototype.decode = async function () {
                    start();
                    await gate;
                    return decode.call(this);
                };
                reads[0].finish();
                await ready;
                HTMLImageElement.prototype.decode = decode;
            }
            window.pending = lib.search('next');
            if (stop === 'inline') {
                complete();
                await pending;
            }
            if (stop === 'signout') { epoch++; lib.clearTileCache(); }
            if (stop === 'tab') document.querySelector('#v2-library-tab-legacy').click();
            window.aborted = reads.filter(x => x.signal.aborted).length;
            if (stop === 'decoding') releaseDecode();
            else reads[0].finish();
            reads[1].finish();
        }""", stop)
        reuse = stop in ("reuse", "inline", "decoding")
        assert page.evaluate("aborted") == (0 if reuse else 2)
        page.evaluate("complete(); pending")
        if reuse:
            expect(page.locator(".sv2-discovery article img:visible")).to_have_count(3)
            assert page.evaluate("reads.length") == 2
        else:
            assert not page.locator('[data-discovery-choice="case_next"]').count()
    finally:
        page.close()


@pytest.mark.parametrize("mobile", [False, True])
@pytest.mark.parametrize("outcome", ["reuse", "promote", "abandon", "version", "retry", "timeout"])
def test_search_grid_single_flight_across_slow_searches(browser, mobile, outcome):
    """Run the actual shared media queue. A stalled neighbor must not own the next lead."""
    page = browser.new_page(offline=True, viewport={"width": 360 if mobile else 1366, "height": 760},
                            is_mobile=mobile, has_touch=mobile)
    page.set_default_timeout(5000)
    try:
        page.clock.install()
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                          <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        src = (APP / ("mobile_static/mobile.js" if mobile else "static/app.js")).read_text(encoding="utf-8")
        start = src.index("const protectedMediaQueue" if mobile else "const v3ProtectedMediaQueue")
        end = src.index("\n}", src.index("async function resolveAuthenticatedMediaSource(", start)) + 2
        page.add_script_tag(content=src[start:end] + """
            const state = {historyAuthEpoch: 1};
            function getVeyraToken() { return 'fixture'; }
            function mediaUrlNeedsAuthenticatedFetch() { return true; }
        """)
        page.evaluate("""([raw, mode]) => {
            window.IntersectionObserver = undefined;
            window.reads = []; window.hints = []; window.chosen = null;
            const tile = name => ({case_id:'case_'+name, index_version:'v1',
                preview_url:'/api/v2/case-thumbnails/images/poster/'+name+'.jpg'});
            const bytes = Uint8Array.from(atob(raw), c => c.charCodeAt(0));
            window.fetch = async (url, args) => {
                const name = atob(url.split('/id/')[1].split('?')[0]).split('/')[1].split('.')[0];
                const req = {name,url,signal:args.signal};
                reads.push(req);
                const body = new ReadableStream({start(c) {
                    c.enqueue(bytes.slice(0, 8));
                    req.done = () => { c.enqueue(bytes.slice(8)); c.close(); };
                    req.fail = () => c.error(new TypeError('connection lost'));
                    if (name !== 'side' || reads.filter(x=>x.name==='side').length>1) req.done();
                }});
                return new Response(body,{headers:{'Content-Type':'image/webp'}});
            };
            window.lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected:()=>chosen, select:r=>{chosen=r.case_id},
                mediaEpoch:()=>state.historyAuthEpoch, onSearchDemand:reserveV2SearchSlot,
                thumbnailEndpoint:(path, kind, version)=>'/api/v2/case-thumbnails/'+kind+'/'+path+'?v='+version,
                resolveMedia:resolveAuthenticatedMediaSource,
                searchPage:async({query_text:q}, signal, headers)=>{
                    const hint=headers['X-Alchemy-Search-Card'].split(',');
                    hints.push(hint);
                    if(q==='first')return {cases:['first','side','queued'].map(tile),lead_card:{...tile('first'),webp:raw}};
                    if(q==='other')return {cases:[tile('other')]};
                    if(mode==='promote')return {cases:[tile('side')],
                        lead_card:hint.includes('case_side')?null:{...tile('side'),webp:raw}};
                    return {cases:[tile('next'),{...tile('side'),index_version:mode==='version'?'v2':'v1'}]};
                },
            });
            document.querySelector('#v2-library-tab-all').click();
            return lib.search('first');
        }""", [_tile_webp(), outcome])
        page.wait_for_function("reads.length > 0")
        page.evaluate("lib.search('other')")
        images = page.locator(".sv2-discovery article img")
        expect(images.first).to_be_visible()
        page.clock.run_for(800)
        assert page.evaluate("reads.map(r=>r.name)") == ["side", "other"]
        assert not page.evaluate("reads[0].signal.aborted")
        if outcome == "abandon":
            page.clock.run_for(5000)
            assert page.evaluate("reads[0].signal.aborted && reads.length === 2")
            return
        page.evaluate("lib.search('next')")
        page.clock.run_for(900)
        if outcome == "version":
            page.evaluate("reads[0].done()")
            expect(images.nth(1)).to_be_visible()
            assert page.evaluate("reads.filter(r=>r.name==='side').map(r=>r.url.split('?')[1])") == ["v=v1", "v=v2"]
            return
        if outcome == "promote":
            assert page.evaluate("hints.at(-1).includes('case_side')")
        assert page.evaluate("reads.filter(x=>x.name==='side').length") == 1
        if outcome == "timeout":
            page.clock.run_for(2000)
            assert page.evaluate("reads[0].signal.aborted")
        else:
            page.evaluate("reads[0].fail()" if outcome == "retry" else "reads[0].done()")
        expect(images.last).to_be_visible()
        assert page.evaluate("reads.filter(x=>x.name==='side').length") == (2 if outcome in ("retry", "timeout") else 1)
        page.locator('[data-discovery-choice="case_side"]').click()
        assert page.evaluate("chosen") == "case_side"
    finally:
        page.close()


def _tile_webp():
    pixels = BytesIO()
    Image.new("RGB", (9, 6), "blue").save(pixels, format="WEBP")
    return base64.b64encode(pixels.getvalue()).decode()


def test_search_card_hints_stay_bounded_while_small_tiles_remain_local(browser):
    pixels = BytesIO()
    Image.new("RGB", (9, 6), "blue").save(pixels, format="WEBP")
    page = browser.new_page(offline=True)
    try:
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""webp => {
            window.IntersectionObserver = undefined;
            window.epoch = 1;
            window.fetched = 0;
            window.version = "v1";
            window.now = 0;
            performance.now = () => now;
            window.lib = mountV2StructuredLibrary(document.querySelector("main"), {
                getSelected: () => null, mediaEpoch: () => epoch,
                thumbnailEndpoint: (asset, kind, rev) => "/api/v2/case-thumbnails/" + kind + "/" + asset + "?v=" + rev,
                resolveMedia: async () => {
                    fetched++;
                    if (!window.fullSize) return {url:"data:image/webp;base64," + webp};
                    const bytes = new Uint8Array(128 * 1024);
                    bytes.set(Uint8Array.from(atob(webp), ch => ch.charCodeAt(0)));
                    const blob = new Blob([bytes], {type:"image/webp"});
                    return {blob, objectUrl:true, url:URL.createObjectURL(blob)};
                },
                searchPage: async ({query_text: id}, signal, headers) => {
                    window.hint = headers["X-Alchemy-Search-Card"].split(",");
                    return {cases:[{case_id:"case_" + id, index_version:version,
                        preview_url:"/api/v2/case-thumbnails/images/poster/" + id + ".jpg"}]};
                }
            });
            document.querySelector("#v2-library-tab-all").click();
        }""", base64.b64encode(pixels.getvalue()).decode())

        def search(i):
            page.evaluate("id => lib.search(String(id))", i)
            expect(page.locator(".sv2-discovery article img")).to_be_visible(timeout=3000)
            return page.evaluate("hint")

        for i in range(32):
            search(i)
        assert search(0) == ["card-v1", *(f"case_{i}" for i in range(32))]
        assert page.evaluate("fetched") == 32
        search(32)
        hints = search(1)
        assert len(hints) == 33 and "case_1" not in hints and {"case_0", "case_32"} <= set(hints)
        # A byte-bounded local hit can outlive the 32-ID on-wire hint list.
        assert page.evaluate("fetched") == 33
        page.evaluate("version = 'v2'")
        search(1)  # Same ordinary asset path, but the underlying asset changed.
        assert page.evaluate("fetched") == 34
        assert search(1).count("case_1") == 1
        page.evaluate("epoch++")
        assert search(1) == ["card-v1"]
        page.evaluate("now += 60000")
        assert search(1) == ["card-v1"]
        assert page.evaluate("fetched") == 36
        page.evaluate("epoch++; window.fullSize = true; fetched = 0")
        for i in range(33):
            search(i)
        search(32)
        assert page.evaluate("fetched") == 33
        search(0)  # Exactly 32 full-size blobs fit the original 4 MiB.
        assert page.evaluate("fetched") == 34
    finally:
        page.close()


@pytest.mark.parametrize("action", ["recover", "clear", "auth", "hidden", "http", "manual"])
def test_recovering_visible_grid_yields_slot_and_respects_owner(browser, action):
    page = browser.new_page(offline=True)
    try:
        page.clock.install()
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library>
            <article class="v2-gallery-card"><button><img hidden></button></article>
            <article class="v2-gallery-card"><button><img hidden></button></article></div>
            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""([grid,data,action])=>{
            Object.defineProperty(navigator,'onLine',{value:true});
            window.IntersectionObserver=undefined;
            window.epoch=1; window.calls=[]; window.done=[];
            window.root=document.querySelector('main');
            window.lib=mountV2StructuredLibrary(root, {
                getSelected:()=>null, mediaEpoch:()=>epoch, thumbnailConcurrency:1,
                resolveMedia:async path=>{
                    calls.push(path);
                    if(calls.length===1){
                        if(action==="http") throw Object.assign(new Error("denied"),{status:403});
                        throw new DOMException("timeout","TimeoutError");
                    }
                    return {url:data};
                },
            });
            document.querySelectorAll("article button").forEach((el,i)=>{
                lib.observeThumbnail(el,el.firstChild,grid+"?i="+i,{
                    searchLead:i===0, searchTile:true, onResult:ok=>done.push([i,ok]),
                });
            });
        }""", [GRID, "data:image/jpeg;base64," + base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode(), action])
        page.wait_for_function("done.some(([i,ok])=>i===1 && ok)", polling=50, timeout=3000)
        assert page.evaluate("calls.length") == 2
        page.evaluate({
            "clear": "lib.clearThumbnails(root)",
            "auth": "epoch++",
            "manual": "document.querySelector('.sv2-reload-grid').click()",
            "hidden": "root.hidden=true",
            "http": "dispatchEvent(new Event('online'))",
            "recover": "void 0",
        }[action])
        page.clock.run_for(20000)
        if action in ("recover", "manual"):
            assert page.evaluate("calls") == [GRID+"?i=0", GRID+"?i=1", GRID+"?i=0"]
            page.wait_for_function("done.some(([i,ok])=>i===0 && ok)", timeout=3000)
            expect(page.locator(".sv2-reload-grid")).to_have_count(0)
        else:
            assert page.evaluate("calls.length") == 2
    finally:
        page.close()


def test_v2_hidden_catalog_does_not_restart_a_pending_search(browser):
    page = browser.new_page(offline=True, service_workers="block")
    page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                        <div data-v2-structured-library></div></main>""")
    page.add_script_tag(path=APP / "static/v2-structured-library.js")
    try:
        result = page.evaluate("""async () => {
            const calls = [];
            const lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected: () => null,
                load: async () => ({groups:[]}),
                searchPage: (body,signal) => new Promise(done => calls.push({signal,done}))
            });
            const tab = id => document.getElementById("v2-library-tab-" + id).click();
            tab("all");
            const old = lib.search("one");
            tab("structured");
            calls[0].done({cases:[]});
            await old;
            const next = lib.search("two");
            await Promise.resolve();
            lib.suspend();
            calls[1].done({cases:[]});
            await next;
            tab("all");
            const last = lib.search("three");
            lib.clearTileCache();
            calls[2].done({cases:[]});
            await last;
            return calls.map(c => c.signal.aborted);
        }""")
        assert result == [True, True, True]
    finally:
        page.close()


@pytest.mark.parametrize("entry,pending", [("/h5", None), ("/mobile", None), ("/h5?module=v2", "v2")])
def test_h5_signed_out_entry_reaches_login(browser, entry, pending):
    """Load the actual H5 shell without a session. No production requests."""
    with browser.new_context(is_mobile=True, has_touch=True, offline=True, service_workers="block") as ctx:
        writes = []

        def serve(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.method != "GET":
                writes.append((request.method, path))
                return route.abort()
            if not request.url.startswith(ORIGIN + "/"):
                return route.abort()
            if path in ("/h5", "/mobile"):
                return route.fulfill(path=APP / "mobile_static/index.html", content_type="text/html; charset=utf-8")
            if path.startswith(("/mobile-static/", "/static/")):
                file = APP / path.lstrip("/").replace("mobile-static/", "mobile_static/")
                return route.fulfill(path=file) if file.is_file() else route.fulfill(status=404)
            if path.endswith("/veyra/auth-policy"):
                return route.fulfill(json={"enabled": True, "require_ui_auth": True, "login_base_url": ORIGIN})
            if path.endswith("/veyra/me"):
                return route.fulfill(status=401, json={"detail": "not signed in"})
            if path == "/login":
                return route.fulfill(content_type="text/html", body="<title>Login</title>")
            return route.fulfill(status=404)

        ctx.route("**/*", serve)
        page = ctx.new_page()
        page.goto(ORIGIN + entry, wait_until="domcontentloaded")
        page.wait_for_url(ORIGIN + "/login?**", timeout=5000)
        assert "target%3Dalchemy-mobile" in page.url
        assert page.evaluate("sessionStorage.getItem('alchemy_pending_module_route_v1')") == pending
        assert not writes


@pytest.mark.parametrize("width,phase", [(320, "pending"), (374, "release"), (430, "retry")])
def test_h5_first_touch_during_v2_bootstrap(browser, width, phase):
    """Exercise real hit testing, including a response between touchstart and touchend."""
    ctx = browser.new_context(
        viewport={"width": width, "height": 738}, device_scale_factor=3.25,
        is_mobile=True, has_touch=True, offline=True, service_workers="block",
    )
    ctx.add_init_script(f"localStorage.setItem('alchemy_veyra_access_token', '{KEY}')")
    held, writes, errors = {}, [], []
    response = {"total": 1, "items": [LEGACY], "has_more": False, "index_version": "test"}

    def serve(route):
        req = route.request
        path = urlsplit(req.url).path
        if not req.url.startswith(ORIGIN + "/"):
            return route.abort()
        if req.method == "POST" and path.endswith("/session-cookie"):
            return route.fulfill(json={"ok": True})
        if req.method != "GET":
            writes.append((req.method, path))
            return route.abort()
        if path == "/h5":
            return route.fulfill(path=APP / "mobile_static/index.html", content_type="text/html; charset=utf-8")
        if path.startswith(("/mobile-static/", "/static/")):
            file = APP / path.lstrip("/").replace("mobile-static/", "mobile_static/")
            return route.fulfill(path=file) if file.is_file() else route.fulfill(status=404)
        if path.endswith("/templates/page"):
            if "page" in held:
                return route.fulfill(json=response)
            held["page"] = route
            return
        if path.endswith("/runtime/model-settings"):
            held["settings"] = route
            return
        if path.endswith("/templates/index"):
            return route.fulfill(json={"total": 1, "facets": [], "index_version": "test"})
        if path == CARD_GRID:
            return route.fulfill(path=PREVIEW_FIXTURE, content_type="image/jpeg")
        if "/history" in path:
            return route.fulfill(json={"items": [], "total": 0})
        return route.fulfill(json={"authenticated": True, "user_id": 1, "providers": [], "enabled": False})

    try:
        ctx.route("**/*", serve)
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(8000)
        page.goto(ORIGIN + "/h5?module=v2", wait_until="domcontentloaded")
        page.wait_for_function('v2State.loading && activePanelName() === "v2"')
        button = page.locator('[data-mobile-open="v2-cases"]')
        button.scroll_into_view_if_needed()
        button.wait_for(state="visible")
        button.evaluate("el => el.scrollIntoView({behavior: 'instant', block: 'center'})")
        button.tap(trial=True)
        point = button.evaluate("""el => {
          const r = el.getBoundingClientRect(), x = r.left + r.width/2, y = r.top + r.height/2;
          if (!el.contains(document.elementFromPoint(x,y))) throw Error("entry covered");
          return {x,y};
        }""")
        expect(page.locator("#v2RunBtn")).to_be_disabled()
        touch = ctx.new_cdp_session(page)
        touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]})
        if phase == "release":
            held["page"].fulfill(json=response)
            held["settings"].fulfill(json={})
            page.wait_for_function("v2State.loaded")
            assert button.evaluate("""(el, {x,y}) => el.contains(document.elementFromPoint(x,y))""", point)
        touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        expect(page.locator("body")).to_have_attribute("data-mobile-active-surface", "v2-cases")
        grid = page.locator("#v2TemplateGrid")
        if phase != "release":
            expect(grid.get_by_role("status")).to_be_visible()
            if phase == "retry":
                held["page"].fulfill(status=503, json={"detail": "unavailable"})
                grid.locator(".empty-v2-message button").tap()
            else:
                held["page"].fulfill(json=response)
            expect(grid.locator("article")).to_have_count(1)
            expect(page.locator("#v2RunBtn")).to_be_disabled()
            held["settings"].fulfill(json={})
        page.wait_for_function("v2State.loaded")
        expect(page.locator("body")).to_have_attribute("data-mobile-active-surface", "v2-cases")
        expect(grid.locator("article")).to_have_count(1)
        expect(page.locator("#v2RunBtn")).to_be_enabled()
        assert not writes and not errors
    finally:
        ctx.close()


def find_case(catalog, case_id):
    return next(card for group in catalog["groups"] for card in group["cases"] if card["case_id"] == case_id)


def library_script(surface):
    if surface == "mcp":
        with ZipFile(BUNDLE) as bundle:
            return bundle.read("alchemy_api_mcp/workbench_assets/v2-structured-library.js").decode()
    return (APP / "static/v2-structured-library.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("surface", ["desktop", "h5", "mcp"])
def test_structured_grids_only_need_the_directory_for_originals(browser, catalog, gallery, surface):
    page = browser.new_page(viewport={"width": 1366 if surface == "desktop" else 370, "height": 812},
                            has_touch=surface == "h5")
    page.set_default_timeout(5000)
    page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                        <div data-v2-structured-library></div></main>""")
    page.add_script_tag(content=library_script(surface))
    references, _ = gallery
    row = next(item for item in references["cases"] if item["source_id"] == 532)
    media = row["media"]
    sample = media["sample"]
    item = dict(find_case(catalog, "case_structured_532"), preview_url=sample["grid_url"])
    try:
        page.evaluate("""({item, row, url}) => {
            window.reads = [];
            window.picked = null;
            const lib = mountV2StructuredLibrary(document.querySelector('main'), {
                getSelected: () => picked, select: card => { window.picked = card.case_id; },
                searchPage: async () => ({cases:[item], total:1}),
                load: async () => ({groups: [{id:'pack', title:'Pack', cases:[item]}]}),
                loadReferences: async () => { reads.push('directory'); return {cases:[row]}; },
                resolveMedia: async (path, options) => { reads.push([path, options.searchLead]); return {url}; },
            });
            document.querySelector('#v2-library-tab-all').click();
            return lib.search('#532');
        }""", {"item": item, "row": row,
               "url": "data:image/jpeg;base64," + base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode()})
        expect(page.locator(".sv2-discovery .sv2-visual img")).to_be_visible()
        assert page.evaluate("reads") == [[sample["grid_url"], True]]
        page.locator('[data-discovery-choice="case_structured_532"]').click()
        page.wait_for_function("picked === 'case_structured_532'")
        page.locator("#v2-library-tab-structured").click()
        expect(page.locator(".sv2-illustration")).to_be_visible()
        assert page.evaluate("reads") == [[sample["grid_url"], True], [media["grid_url"], False]]
        trigger = page.locator('[data-illustration-source="532"]')
        if surface == "desktop":
            trigger.hover()
            expect(trigger).to_have_attribute("data-sample-visible", "")
            assert page.evaluate("reads.at(-1)") == [sample["grid_url"], False]
        assert "directory" not in page.evaluate("reads")
        trigger.tap() if surface == "h5" else trigger.click()
        expect(page.locator("figcaption")).to_contain_text(sample["author"])
        assert page.evaluate("reads.slice(-2)") == ["directory", [sample["original_url"], False]]
        assert page.evaluate("picked") == item["case_id"]
    finally:
        page.close()


@pytest.mark.parametrize("surface", ["desktop", "h5", "mcp"])
def test_repeat_tiles_reuse_only_live_decoded_grids(browser, surface):
    pixels = BytesIO()
    Image.new("RGB", (4, 3), "blue").save(pixels, format="PNG")
    page = browser.new_page()
    page.set_default_timeout(8000)
    try:
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                          <div data-v2-structured-library></div></main><section style="height:90px"></section>""")
        page.add_script_tag(content=library_script(surface))
        page.evaluate("""({panel, encoded}) => {
            window.reads = 0;
            window.epoch = 0;
            window.broken = false;
            window.offset = 0;
            const clock = performance.now.bind(performance);
            performance.now = () => clock() + offset;
            const main = document.querySelector("main");
            const slot = document.querySelector("section");
            window.lib = mountV2StructuredLibrary(main, {
                getSelected: () => null, mediaEpoch: () => epoch,
                resolveMedia: async () => {
                    reads++;
                    const base = broken ? 'YWJj' : encoded;
                    if (panel) return {url:'data:image/png;base64,' + base};
                    const blob = new Blob([Uint8Array.from(atob(base), c => c.charCodeAt(0))], {type:'image/png'});
                    return {url:URL.createObjectURL(blob), objectUrl:true, blob};
                }
            });
            window.draw = path => new Promise(done => {
                lib.clearThumbnails(slot);
                const img = document.createElement("img");
                slot.replaceChildren(img);
                lib.observeThumbnail(slot, img, path, {
                    searchTile:true, searchLead:true,
                    onResult: ok => done([ok,reads,img.naturalWidth,img.src])
                });
            });
        }""", {"panel": surface == "mcp", "encoded": base64.b64encode(pixels.getvalue()).decode()})
        first = page.evaluate("draw", GRID)
        second = page.evaluate("draw", GRID)
        assert first[:3] == second[:3] == [True, 1, 4]
        if surface != "mcp":
            assert first[3] != second[3]  # Never recycle the previous card's revoked URL.
        page.evaluate("epoch++")
        assert page.evaluate("draw", GRID)[:3] == [True, 2, 4]
        page.evaluate("offset += 61000")
        assert page.evaluate("draw", GRID)[:3] == [True, 3, 4]
        assert page.evaluate("draw", PREVIEW)[:3] == [True, 4, 4]
        assert page.evaluate("draw", PREVIEW)[:3] == [True, 5, 4]
        page.evaluate("lib.clearTileCache(); broken = true")
        assert page.evaluate("draw", GRID)[:2] == [False, 6]
        page.evaluate("broken = false")
        assert page.evaluate("draw", GRID)[:3] == [True, 7, 4]
        page.evaluate("lib.setAvailable(false); lib.setAvailable(true)")
        assert page.evaluate("draw", GRID)[:3] == [True, 8, 4]
    finally:
        page.close()


@pytest.mark.parametrize("surface", ["desktop", "h5", "mcp"])
def test_v2_thumbnail_priority_across_queries_and_tabs(browser, surface):
    """Hold the transport open to observe dispatch order, not network completion order."""
    script = library_script(surface)
    slots = 1 if surface == "mcp" else 2
    page = browser.new_page(viewport={"width": 1366 if surface == "desktop" else 370, "height": 812},
                            has_touch=surface == "h5")
    page.set_default_timeout(5000)
    page.set_content("""<style>.v2-gallery-grid {display:grid;grid-template-columns:1fr 1fr}
                        .sv2-visual {display:block;width:100px;height:100px}</style>
                        <main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                        <div data-v2-structured-library></div></main>""")
    page.add_script_tag(content=script)
    try:
        page.evaluate("""({slots, fixture, gallery, url}) => {
            window.reads = [];
            window.picked = null;
            window.settle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            window.tab = name => document.querySelector('#v2-library-tab-' + name).click();
            window.lib = mountV2StructuredLibrary(document.querySelector('main'), {
                thumbnailConcurrency: slots, getSelected: () => picked,
                onSearchDemand: (needed, lead) => { window.searchDemand = needed; window.leadPending = lead; },
                select: row => { window.picked = row.case_id; },
                loadReferences: () => new Promise(resolve => {
                    window.releaseIndex = () => resolve({cases: [{source_id: 101,
                        media: {sample: {grid_url: gallery + 'first.webp'}}}]});
                }),
                searchPage: async ({query_text: q}) => {
                    if (q === 'fail') throw Error('offline');
                    if (q === 'empty') return {cases: [], total: 0};
                    const cases = Array.from({length: 30}, (_, i) => ({...fixture,
                        case_id: 'case_' + q + i, preview_url: fixture.preview_url.replace('fixture', q + i)}));
                    if (q === 'mixed') cases.unshift({case_id:'case_structured_101', title:'First',
                        preview_url: gallery + '12345678abcdef12/305/sample-grid'}); // wrong id, use directory
                    return {cases, total: cases.length};
                },
                // A panel read already sent to the host can finish even after cancellation.
                resolveMedia: (path, {signal, searchLead}) => new Promise(resolve => {
                    reads.push({path, signal, searchLead, finish: () => resolve({url})});
                }),
            });
            tab('all');
            return lib.search('old');
        }""", {"slots": slots, "fixture": LEGACY, "gallery": GALLERY,
               "url": "data:image/jpeg;base64," + base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode()})
        page.wait_for_function("reads.length > 0")
        assert page.evaluate("searchDemand")
        page.evaluate("settle()")
        # Even with two slots, the next tile must not compete for bandwidth
        # before the search lead has decoded (or failed / been cancelled).
        assert page.evaluate("reads.map(x => x.path)") == [GRID.replace("fixture", "old0")]
        page.evaluate("lib.search('mixed')")
        assert page.evaluate("reads.every(x => x.signal.aborted)")
        page.evaluate("reads.forEach(x => x.finish())")
        page.wait_for_function("!!window.releaseIndex")
        page.evaluate("settle()")
        # Keep a slot for the first card, but don't block an independent ordinary
        # result on the desktop and phone while the media index is outstanding.
        assert page.evaluate("reads.length") == slots
        assert page.evaluate("leadPending")
        if slots > 1:
            assert page.evaluate("reads.at(-1).path") == GRID.replace("fixture", "mixed0")
        page.evaluate("releaseIndex()")
        page.wait_for_function("n => reads.length === n + 1", arg=slots)
        assert page.evaluate("reads.at(-1).path") == GALLERY + "first.webp"
        assert not page.evaluate("leadPending")
        assert page.evaluate("reads.filter(x => !x.signal.aborted && x.searchLead).map(x => x.path)") == [
            GALLERY + "first.webp"]
        page.evaluate("reads.at(-1).finish()")
        expect(page.locator(".sv2-discovery .sv2-visual img").first).to_be_visible()
        page.wait_for_function("n => reads.length > n + 1", arg=slots)
        page.evaluate("tab('legacy')")
        assert not page.evaluate("searchDemand")
        assert page.evaluate("n => reads.every((x,i) => i === n || x.signal.aborted)", slots)
        page.evaluate("reads.forEach(x => x.finish())")
        page.evaluate("settle()")
        count = page.evaluate("reads.length")
        page.evaluate("tab('all')")
        page.wait_for_function("n => reads.length > n", arg=count)
        assert page.evaluate("n => reads[n].path", count) == GRID.replace("fixture", "mixed0")
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_function("n => reads.slice(n).every(x => x.signal.aborted)", arg=count)
        page.evaluate("reads.forEach(x => x.finish())")
        page.wait_for_function("() => /mixed2[0-9][.]jpg$/.test(reads.at(-1).path)")
        assert page.evaluate("reads.every(x => !x.path.includes('preview/'))")
        page.locator('[data-discovery-choice="case_mixed29"]').click()
        assert page.evaluate("picked") == "case_mixed29"
        for query in ("empty", "fail", ""):
            page.evaluate("query => lib.search(query)", query)
            assert not page.evaluate("searchDemand")
            assert not page.evaluate("leadPending")
            assert page.evaluate("picked") == "case_mixed29"
    finally:
        page.close()


@pytest.mark.parametrize("surface", ["desktop", "h5", "mcp"])
def test_v2_search_cancels_superseded_reads_and_retries_only_on_click(browser, surface):
    page = browser.new_page(viewport={"width": 1366 if surface == "desktop" else 370, "height": 800})
    try:
        page.set_content("<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>"
                         "<div data-v2-structured-library></div></main>")
        page.add_script_tag(content=library_script(surface))
        result = page.evaluate("""async () => {
            const calls = [];
            let stale;
            const lib = mountV2StructuredLibrary(document.querySelector("main"), {
                getSelected: () => null,
                searchPage: async (body, signal) => {
                    calls.push(body.query_text);
                    if (calls.length === 1) {
                        stale = signal;
                        await new Promise(resolve => signal.addEventListener("abort", resolve, {once:true}));
                        throw signal.reason;
                    }
                    if (calls.length === 2) throw Object.assign(new Error(), {readFailure:"timeout"});
                    return {cases:[], total:0};
                }
            });
            document.querySelector("#v2-library-tab-all").click();
            const old = lib.search("old");
            await lib.search("new");
            const status = document.querySelector(".sv2-discovery .sv2-status");
            const before = [calls.length, stale.aborted, status.textContent];
            status.querySelector("button").click();
            await old;
            return {before, calls, grid: [
                "/api/v2/case-thumbnails/grid/images/set/img.jpg",
                "/api/v2/structured-templates/media/1234567890abcdef/101/sample-grid",
                "/api/v2/structured-templates/media/1234567890abcdef/305/original",
                "/api/v2/case-thumbnails/preview/images/set/img.jpg",
                "/api/v2/image/history/1/thumbnail"
            ].map(isV2CardGrid)};
        }""")
        assert result["before"][:2] == [2, True] and "搜索超时" in result["before"][2]
        assert result["calls"] == ["old", "new", "new"]
        assert result["grid"] == [True, True, False, False, False]
    finally:
        page.close()


@pytest.mark.parametrize("slots", [1, 2])
def test_v2_lead_keeps_a_dispatch_slot_before_its_first_visibility_notification(browser, slots):
    page = browser.new_page()
    try:
        page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                            <div data-v2-structured-library></div></main>""")
        page.add_script_tag(path=APP / "static/v2-structured-library.js")
        page.evaluate("""({legacy, slots}) => {
            window.reads = [];
            const targets = [];
            window.IntersectionObserver = class {
                constructor(notify) {
                    window.reveal = (...ids) => notify(ids.map(i => ({target:targets[i], isIntersecting:true})));
                }
                observe(target) { targets.push(target); }
                unobserve() {}
            };
            const cases = [0,1,2].map(i => ({...legacy, case_id:'case_' + i,
                preview_url:legacy.preview_url.replace('fixture','item' + i)}));
            const lib = mountV2StructuredLibrary(document.querySelector('main'), {
                thumbnailConcurrency: slots, getSelected: () => null, searchPage: async () => ({cases, total:3}),
                resolveMedia: path => new Promise(() => reads.push(path)),
            });
            document.querySelector('#v2-library-tab-all').click();
            return lib.search('test');
        }""", {"legacy": LEGACY, "slots": slots})
        page.evaluate("reveal(1, 2)")
        assert page.evaluate("reads.length") == slots - 1
        page.evaluate("reveal(0)")
        assert page.evaluate("reads.at(-1)") == GRID.replace("fixture", "item0")
        assert page.evaluate("reads.length") == slots
    finally:
        page.close()


def test_v2_thumbnail_index_failure_does_not_block_selection_or_other_results(browser):
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                        <div data-v2-structured-library></div></main>""")
    page.add_script_tag(path=APP / "static/v2-structured-library.js")
    try:
        page.evaluate("""({legacy, url}) => {
            window.attempts = 0;
            window.picked = null;
            const item = {source_id: 101, case_id: 'case_structured_101', title: 'First'};
            const lib = mountV2StructuredLibrary(document.querySelector('main'), {
                thumbnailConcurrency: 1, getSelected: () => picked,
                select: row => { window.picked = row.case_id; },
                searchPage: async () => ({cases:[item, legacy], total:2}),
                load: async () => ({groups: [{id:'pack', title:'Pack', cases:[item]}]}),
                loadReferences: async () => { window.attempts++; throw Error('unavailable'); },
                resolveMedia: async () => ({url}),
            });
            document.querySelector('#v2-library-tab-all').click();
            return lib.search('mixed');
        }""", {"legacy": LEGACY, "url": "data:image/jpeg;base64," + base64.b64encode(PREVIEW_FIXTURE.read_bytes()).decode()})
        expect(page.locator(".sv2-discovery .sv2-visual img").last).to_be_visible()
        assert page.evaluate("attempts") == 1
        page.locator('[data-discovery-choice="case_structured_101"]').click()
        page.wait_for_function("picked === 'case_structured_101'")
    finally:
        page.close()


@pytest.mark.parametrize("surface", ["desktop", "h5", "mcp"])
def test_v2_image_search_avoids_recompressing_only_clean_small_jpegs(browser, surface):
    """Capture the real file picker payload without a catalog server or account."""
    script = (APP / "static/v2-structured-library.js").read_text(encoding="utf-8")
    if surface == "mcp":
        with ZipFile(BUNDLE) as bundle:
            script = bundle.read("alchemy_api_mcp/workbench_assets/v2-structured-library.js").decode()
    page = browser.new_page(viewport={"width": 1366 if surface == "desktop" else 370, "height": 812},
                            has_touch=surface == "h5")
    page.set_content("""<main><div data-v2-library-tabs></div><div data-v2-legacy-library></div>
                        <div data-v2-structured-library></div></main>""")
    page.add_script_tag(content=script)
    page.evaluate("""() => {
        window.sent = [];
        mountV2StructuredLibrary(document.querySelector('main'), {
            getSelected: () => null,
            searchPage: async body => { sent.push(body); return {cases: [], total: 0}; }
        });
        document.querySelector('#v2-library-tab-all').click();
    }""")
    picker = page.locator(".sv2-discovery input[type=file]")

    def upload(raw, mime="image/jpeg"):
        count = page.evaluate("sent.length")
        picker.set_input_files({"name": "sample.jpg", "mimeType": mime, "buffer": raw})
        page.wait_for_function("n => sent.length > n", arg=count, timeout=5000)
        assert page.evaluate("sent.length") == count + 1
        return base64.b64decode(page.evaluate("sent.at(-1).image_base64"), validate=True)

    def encode(size=(512, 269), fmt="JPEG", **kwargs):
        out = BytesIO()
        with Image.open(PREVIEW_FIXTURE) as image:
            image.convert("RGB").resize(size).save(out, fmt, **kwargs)
        return out.getvalue()

    try:
        clean = encode(quality=96)
        assert upload(clean) == clean
        # An app segment, comment or trailer can contain private details.
        extra = b"private-location"
        for marker in (0xE1, 0xED, 0xFE):
            segment = bytes([255, marker]) + (len(extra) + 2).to_bytes(2, "big") + extra
            assert extra not in upload(clean[:2] + segment + clean[2:])
        assert extra not in upload(clean + extra)
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = extra.decode()
        rotated = upload(encode(exif=exif))
        assert extra not in rotated
        with Image.open(BytesIO(rotated)) as result:
            assert result.size == (269, 512) and not result.getexif()
        with Image.open(BytesIO(upload(encode((1200, 900))))) as result:
            assert result.size == (512, 384)
        for mime in ("image/png", "image/jpeg"):
            with Image.open(BytesIO(upload(encode(fmt="PNG"), mime))) as result:
                assert result.format == "JPEG"
        # Leaving the tab during asynchronous work must discard the pending image.
        page.evaluate("""() => {
            const read = File.prototype.arrayBuffer;
            File.prototype.arrayBuffer = async function () {
                const raw = await read.call(this);
                document.querySelector('#v2-library-tab-legacy').click();
                return raw;
            };
        }""")
        count = page.evaluate("sent.length")
        picker.set_input_files({"name": "sample.jpg", "mimeType": "image/jpeg", "buffer": clean})
        expect(page.locator("#v2-library-tab-legacy")).to_have_attribute("aria-selected", "true")
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        assert page.evaluate("sent.length") == count
    finally:
        page.close()


def assert_image_first_card(card):
    expect(card.locator(".v2-gallery-preview")).to_have_css("aspect-ratio", "4 / 5")
    expect(card.locator(".v2-gallery-caption .v2-gallery-title")).to_be_visible()
    choice = card.locator(".v2-gallery-caption .v2-gallery-select")
    expect(choice).to_be_visible()
    assert choice.bounding_box()["height"] >= 44
    assert choice.locator(".v2-gallery-choice-label").bounding_box()["height"] < 28


def check_discovery(ui, mobile=False, *, check_preview=False):
    def press(node):
        node.tap() if mobile else node.click()
    press(ui.get_by_role("tab", name="综合搜索"))
    panel = ui.locator(".sv2-discovery")
    expect(panel).to_be_visible()
    field = panel.locator("input[type=search]")
    field.fill("#340")
    press(panel.get_by_role("button", name="搜索", exact=True))
    match = panel.locator(".sv2-hits [data-discovery-choice=case_structured_340]")
    expect(match).to_be_visible()
    # A filtered reference must use its own case ID, never the previous selection.
    press(panel.locator("summary"))
    panel.locator("select").nth(1).select_option("cream")
    expect(panel.locator(".sv2-related")).to_contain_text(LEGACY["title"])
    assert panel.evaluate("(root) => root.scrollWidth <= root.clientWidth + 2")
    if panel.locator(".sv2-related .v2-gallery-select").is_enabled():
        press(panel.locator(".sv2-related .v2-gallery-select"))
    expect(panel.locator(".sv2-related .v2-gallery-select")).to_have_attribute("aria-pressed", "true")
    press(panel.locator(".sv2-hits .sv2-similar"))
    expect(panel.locator(".sv2-related h4.sv2-heading")).to_have_text("相似设计")
    expect(panel.locator(".sv2-hits")).to_be_hidden()
    expect(field).to_have_value("")
    if check_preview:
        thumb = panel.locator(".sv2-related .v2-gallery-preview")
        thumb.scroll_into_view_if_needed()
        expect(thumb.locator("img")).to_be_visible()
        with ui.expect_request(lambda r: urlsplit(r.url).path == CARD_PREVIEW):
            press(thumb)
        ui.locator("dialog[open]").evaluate("node => node.close()")
    panel.locator("input[type=file]").set_input_files(PREVIEW_FIXTURE)
    variants = panel.locator(".sv2-variants")
    press(variants.locator("summary"))
    expect(variants).to_contain_text(LEGACY["case_id"])
    expect(variants.locator(".v2-gallery-select")).to_have_attribute("aria-pressed", "true")
    expect(panel.locator(".sv2-related .v2-gallery-card")).to_have_count(1)
    match = panel.locator(".sv2-related [data-discovery-choice=case_structured_340]")
    press(match)
    expect(match).to_have_attribute("aria-pressed", "true")
    press(variants.locator(".v2-gallery-select"))
    expect(match).to_have_attribute("aria-pressed", "false")
    press(match)
    expect(match).to_have_attribute("aria-pressed", "true")
    assert panel.evaluate("(root) => root.scrollWidth <= root.clientWidth + 2")
    press(panel.get_by_role("button", name="清除搜索"))
    expect(panel.locator(".sv2-related")).to_be_hidden()
    panel.locator("input[type=file]").set_input_files(PREVIEW_FIXTURE)
    expect(variants).to_be_visible()
    press(ui.get_by_role("tab", name="结构化模板"))
    press(ui.get_by_role("tab", name="综合搜索"))
    expect(panel.locator(".sv2-related")).to_be_hidden()
    expect(panel.get_by_role("button", name="清除搜索")).to_be_hidden()


def check_multirow_selection(page, mobile, rows, reads, old, new):
    grid = page.locator("#v2TemplateGrid")
    cards = grid.locator(".v2-gallery-card")
    size = len(rows) // 2

    def choose(card, case_id):
        button = card.locator(".v2-gallery-select")
        button.scroll_into_view_if_needed()
        assert card.evaluate("""card => {
            const rect = selector => card.querySelector(selector).getBoundingClientRect();
            const preview = rect('.v2-gallery-preview'), choice = rect('.v2-gallery-select');
            return preview.bottom <= choice.top + 1 && choice.bottom <= card.getBoundingClientRect().bottom + 1;
        }"""), "The preview must not cover the selection button or push it outside the card"
        button.tap() if mobile else button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        page.wait_for_function("id => v2State.selectedTemplateDetail?.case_id === id", arg=case_id)
        assert page.evaluate("v2State.selectedTemplateId") == case_id
        assert f"/api/v2/prompt-cases/{case_id}" in reads

    expect(cards).to_have_count(size)
    choose(cards.first, rows[0]["case_id"])
    if not mobile:
        assert grid.evaluate("el => el.scrollHeight > el.clientHeight")
    more = grid.locator(".v2-template-load-more button")
    more.tap() if mobile else more.click()
    expect(cards).to_have_count(len(rows))
    choose(cards.last, rows[-1]["case_id"])
    page.locator("#v2TemplateSearch").fill("poster")
    page.locator("#v2TemplateSearchBtn").click()
    expect(cards).to_have_count(size)
    expect(cards.first.locator(".v2-case-match")).to_be_visible()
    choose(cards.last, rows[size - 1]["case_id"])
    new.click()
    page.get_by_role("button", name="重新加载").click()
    structured = page.locator(".sv2-card")
    expect(structured).to_have_count(24)
    for card in (structured.first, structured.last):
        case_id = card.locator("[data-structured-case-id]").get_attribute("data-structured-case-id")
        choose(card, case_id)
    old.click()
    choose(cards.first, rows[0]["case_id"])


@pytest.mark.parametrize(("width", "height", "multirow"), [
    (1280, 850, False), (390, 850, False),
    (1366, 768, True), (1920, 1080, True), (390, 844, True), (320, 640, True),
])
def test_web_and_h5_keep_old_library_and_select_structured_case(browser, catalog, gallery, search_pages, width, height, multirow):
    mobile = width <= 390
    path = "/h5?module=v2" if mobile else "/?module=v2"
    size = 10 if mobile else 16
    rows = [LEGACY] + [
        dict(LEGACY, case_id=f"case_test_{i}", title=f"Poster {i} " + "long title " * (i % 7))
        for i in range(1, 2 * size)
    ] if multirow else [LEGACY]
    details = {row["case_id"]: row for row in rows}
    details.update({row["case_id"]: {**row, "prompt_atoms": {}, "is_active": True}
                    for group in catalog["groups"] for row in group["cases"]})
    context = browser.new_context(
        viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=mobile,
        service_workers="block",
    )
    context.add_init_script(f"localStorage.setItem('alchemy_veyra_access_token', {json.dumps(KEY)});")
    if not multirow:
        context.add_init_script(LEGACY_BROWSER)
    reads, writes, errors = [], [], []
    selection = find_case(catalog, "case_structured_532")
    new_case = find_case(catalog, "case_structured_340")
    references, gallery_paths = gallery
    media = next(item["media"] for item in references["cases"] if item["source_id"] == 532)
    sample = media["sample"]
    held_thumbnails = []
    held_searches = []
    searches = []
    revisions = {}

    def route_request(route):
        request = route.request
        url = urlsplit(request.url)
        if f"{url.scheme}://{url.netloc}" != ORIGIN:
            route.abort()
            return
        if request.method == "POST" and url.path == "/api/v2/veyra/session-cookie":
            route.fulfill(json={"ok": True})
            return
        if request.method == "POST" and url.path == "/api/v2/prompt-cases/search":
            body = request.post_data_json
            if body.get("library") == "all":
                assert body["related_limit"] > 0
                image = body.get("image_base64")
                if image:
                    assert base64.b64decode(image, validate=True).startswith(b"\xff\xd8")
                    assert "similar_case_id" not in body
                if body.get("similar_case_id"):
                    assert body["similar_case_id"] == "case_structured_340"
                if image or body.get("similar_case_id"):
                    assert not body["query_text"] and not body["visual_filters"]
                    similar = dict(LEGACY, index_version="catalog:revision-2")
                    route.fulfill(json={"cases": [], "related_cases": [new_case if image else similar],
                                        "first_match_variants": [LEGACY] if image else [], "total": 0})
                else:
                    assert body["query_text"] == "#340"
                    route.fulfill(json={"cases": [new_case], "related_cases": [LEGACY] if body["visual_filters"] == ["cream"] else [], "total": 1})
            elif body.get("library") == "structured":
                assert body["limit"] == 24
                searches.append(body)
                q = body["query_text"]
                if q == "山脊人像":
                    held_searches.append(route)
                    return
                if q == "海报" and body.get("cursor") and sum(bool(s.get("cursor")) for s in searches) == 1:
                    route.fulfill(status=409, json={"detail": {"error_code": "case_search_index_changed"}})
                    return
                if q == "电商主图" and sum(s["query_text"] == q for s in searches) == 1:
                    route.fulfill(status=503, json={"detail": "offline transient failure"})
                    return
                route.fulfill(json=search_pages[q][body.get("facet") or ""][body.get("cursor") or ""])
            else:
                assert multirow
                route.fulfill(json={"cases": [dict(row, why_selected="Matched poster. " * 12) for row in rows[:size]],
                                    "total": size, "facets": []})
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
            offset = int(parse_qs(url.query).get("cursor", ["0"])[0])
            more = offset + size < len(rows)
            route.fulfill(json={"items": rows[offset:offset + size], "total": len(rows), "has_more": more,
                                "next_cursor": str(offset + size) if more else None, "index_version": "legacy-fixture"})
        elif url.path == "/api/v2/templates/index":
            route.fulfill(json={"total": len(rows), "facets": [], "index_version": "legacy-fixture"})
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
        elif url.path in {CARD_GRID, CARD_PREVIEW}:
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            revisions[url.path] = url.query
            route.fulfill(path=PREVIEW_FIXTURE, content_type="image/jpeg")
        elif url.path in gallery_paths:
            assert request.headers.get("authorization") == f"Bearer {KEY}"
            if width == 1280 and url.path == sample["grid_url"]:
                held_thumbnails.append(route)
                return
            image_file = gallery_paths[url.path]
            route.fulfill(path=image_file, content_type=mimetypes.guess_type(image_file)[0] or "image/webp")
        elif url.path.startswith("/api/v2/prompt-cases/") and url.path.split("/")[-1] in details:
            route.fulfill(json=details[url.path.split("/")[-1]])
        elif "/history" in url.path:
            route.fulfill(json={"items": [], "total": 0})
        else:
            route.fulfill(json={"enabled": False, "authenticated": True, "user_id": 1, "providers": []})

    context.route("**/*", route_request)
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(ORIGIN + path)
        page.wait_for_function("v2State.loaded && !v2State.loading")
        notice = page.locator("#v2NoticeBar")
        expect(notice).to_be_hidden()
        if mobile:
            panel = page.locator("#v2Tab .v2-agent-area")
            prompt = panel.locator("#v2PromptInput")
            generate = panel.locator("#v2RunBtn")
            for control in (prompt, generate):
                assert control.bounding_box()["x"] - panel.bounding_box()["x"] >= 12
            mode = page.locator("#v2Tab .mode-switch-row")
            assert mode.get_by_role("radio", name="极简模式").bounding_box()["x"] - mode.bounding_box()["x"] >= 12
            expect(panel.locator("#v2SelectedTemplateLabel")).to_be_hidden()
            page.evaluate("message => updateV2Notice(message, 'error')", "案例暂时无法读取。")
            expect(notice).to_be_visible()
            expect(notice).to_have_text("案例暂时无法读取。")
            assert notice.bounding_box()["x"] - panel.bounding_box()["x"] >= 12
            page.evaluate("updateV2Notice('')")
            expect(notice).to_be_hidden()
            page.locator('[data-mobile-open="v2-cases"]').click()
        old = page.get_by_role("tab", name="案例库", exact=True)
        new = page.get_by_role("tab", name="结构化模板")
        expect(old).to_have_attribute("aria-selected", "true")
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        if multirow:
            check_multirow_selection(page, mobile, rows, reads, old, new)
            if width == 320:
                check_discovery(page, mobile)
            assert not writes and not errors
            return
        legacy_card = page.locator("#v2TemplateGrid .v2-gallery-card")
        assert_image_first_card(legacy_card)
        expect(legacy_card.locator("img")).to_have_css("object-fit", "contain")
        assert CATALOG not in reads and REFERENCES not in reads and CARD_PREVIEW not in reads
        assert CARD_GRID in reads and GRID not in reads
        page.get_by_role("button", name="放大预览 " + LEGACY["title"]).press("Enter")
        expect(page.get_by_role("dialog", name=LEGACY["title"])).to_be_visible()
        expect(page.locator("#lightboxImage")).to_have_js_property("complete", True)
        page.wait_for_function("document.querySelector('#lightboxImage').naturalWidth > 0")
        assert CARD_PREVIEW in reads and PREVIEW not in reads
        expect(page.locator("#v2SelectedTemplateLabel")).not_to_contain_text(LEGACY["title"])
        page.get_by_role("button", name="关闭大图预览").click()
        legacy_card.get_by_role("button", name="选用 " + LEGACY["title"], exact=True).click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(LEGACY["title"])
        new.click()
        expect(page.get_by_role("button", name="重新加载")).to_be_visible()
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        new.click()
        cards = page.locator(".sv2-card")
        expect(cards).to_have_count(24)
        expect(page.get_by_role("group", name="浏览方式")).to_have_count(0)
        for label in ("展示样图", "显示示意图", "可用模板", "原案例"):
            expect(page.get_by_role("button", name=label, exact=True)).to_have_count(0)
        cards.first.evaluate("(card) => { card.dataset.paginationProbe = 'retained'; }")
        page.get_by_role("button", name="加载更多（24/453）").evaluate("(button) => button.click()")
        expect(cards).to_have_count(48)
        expect(cards.first).to_have_attribute("data-pagination-probe", "retained")
        if width == 1280:
            for loaded in range(48, 453, 24):
                page.get_by_role("button", name=f"加载更多（{loaded}/453）").evaluate("(button) => button.click()")
            expect(cards).to_have_count(453)
            expect(page.get_by_role("button", name="加载更多")).not_to_be_visible()
        assert sample["grid_url"] not in reads and sample["original_url"] not in reads

        search = page.get_by_role("searchbox", name="搜索结构化模板")
        search.fill("海报")
        total = search_pages["海报"][""][""]["total"]
        load_more = page.get_by_role("button", name=f"加载更多（24/{total}）")
        with page.expect_response(lambda r: r.status == 409 and r.url.endswith("/prompt-cases/search")):
            load_more.evaluate("(button) => button.click()")
        expect(load_more).to_be_enabled()
        assert [s.get("cursor") for s in searches] == [None, search_pages["海报"][""][""]["next_cursor"], None]
        load_more.evaluate("(button) => button.click()")
        expect(cards).to_have_count(48)
        assert searches[-1]["cursor"] == search_pages["海报"][""][""]["next_cursor"]
        assert cards.locator("[data-structured-case-id]").evaluate_all(
            "(nodes) => new Set(nodes.map(n => n.dataset.structuredCaseId)).size") == 48
        search.fill("电商主图")
        expect(page.locator("[data-v2-structured-library] .sv2-status")).to_have_text("结构化模板加载失败。")
        expect(cards).to_have_count(0)
        retry = page.get_by_role("button", name="重新加载")
        if mobile:
            retry.tap()
        else:
            retry.click()
            # The retry button is replaced by cards. Move off the gallery
            # before the separate hover-preview assertion later in this test.
            search.hover()
        expect(cards).to_have_count(search_pages["电商主图"][""][""]["total"])
        search.fill("")
        expect(cards).to_have_count(24)
        with page.expect_request(lambda r: r.url.endswith("/prompt-cases/search")):
            search.fill("山脊人像")
        search.fill("Cloud balloon ridge travel portrait")
        expect(cards.locator("[data-structured-case-id]")).to_have_attribute("data-structured-case-id", "case_structured_529")
        search.fill("#52")
        expect(cards.locator("[data-structured-case-id]")).to_have_attribute("data-structured-case-id", "case_structured_52")
        held_searches.pop().fulfill(json=search_pages["山脊人像"][""][""])
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        expect(cards.locator("[data-structured-case-id]")).to_have_attribute("data-structured-case-id", "case_structured_52")
        search.fill(LEGACY["title"])
        expect(page.locator("[data-v2-structured-library] .sv2-status")).to_have_text("没有匹配结果。")
        expect(cards).to_have_count(0)
        facet = page.get_by_role("combobox", name="按模板用途筛选")
        facet.select_option("product-commerce-visual")
        search.fill("六宫格柠檬饮料微缩广告")
        expect(cards).to_have_count(1)
        assert searches[-1]["facet"] == "product-commerce-visual"
        assert reads.count(REFERENCES) == 1
        trigger = page.get_by_role("button", name="放大预览 六格商品故事")
        assert_image_first_card(cards.first)
        illustration = trigger.locator(".sv2-illustration")
        original_thumb = trigger.locator(".sv2-sample-thumb")
        expect(illustration).to_have_js_property("naturalWidth", 512)
        expect(illustration).to_be_visible()
        expect(trigger).to_have_attribute("data-illustration-state", "ready")
        expect(trigger.locator(".sv2-diagram")).to_have_count(0)
        expect(illustration).to_have_css("object-fit", "contain")
        expect(original_thumb).not_to_be_visible()
        assert media["grid_url"] in reads and sample["original_url"] not in reads
        if width == 1280:
            with page.expect_request(lambda request: urlsplit(request.url).path == sample["grid_url"]):
                trigger.hover()
            assert sample["original_url"] not in reads
            search.hover()
            assert len(held_thumbnails) == 1
            held_thumbnails.pop().fulfill(path=gallery_paths[sample["grid_url"]], content_type="image/webp")
            expect(original_thumb).to_have_js_property("naturalWidth", 512)
            expect(original_thumb).to_have_js_property("naturalHeight", 289)
            expect(illustration).to_have_js_property("naturalHeight", 289)
            expect(original_thumb).to_have_css("object-fit", "contain")
            expect(illustration).to_be_visible()
            expect(original_thumb).not_to_be_visible()
            trigger.hover()
            expect(original_thumb).to_be_visible()
            expect(illustration).not_to_be_visible()
            assert reads.count(sample["grid_url"]) == 1
            search.hover()
            expect(illustration).to_be_visible()
            assert sample["original_url"] not in reads
            trigger.click()
        else:
            trigger.tap()
            assert sample["grid_url"] not in reads
        zoom = page.get_by_role("dialog", name="六格商品故事")
        expect(zoom.locator("img").last).to_have_js_property("naturalWidth", 1150)
        expect(zoom.locator("figcaption")).to_contain_text("Fixture Artist")
        expect(zoom.get_by_text("可替换", exact=True)).to_be_visible()
        expect(zoom.get_by_role("link", name="查看原案例")).to_have_attribute("href", selection["source_url"])
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(LEGACY["title"])
        if width == 390:
            zoom.locator("[data-structured-case-id]").click()
            expect(zoom).not_to_be_visible()
            expect(cards.locator("[data-structured-case-id]")).to_be_disabled()
        else:
            zoom.get_by_role("button", name="关闭").click()
        assert reads.count(sample["original_url"]) == 1

        facet.select_option("")
        search.fill("#340")
        expect(cards).to_have_count(1)
        expect(cards.locator("h4")).to_have_text(new_case["title"])
        subject = page.locator("#v2SubjectInput")
        subject.evaluate("(field) => { field.value = 'Herbal soda'; }")
        cards.get_by_role("button", name=f"选用 {new_case['title']}").click()
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(new_case["title"])
        expect(subject).to_have_value("Herbal soda")
        if width == 390:
            expect(page.locator("#mobileV2TemplateSummary")).to_contain_text(new_case["title"])
        old.click()
        expect(page.locator("#v2TemplateGrid")).to_contain_text(LEGACY["title"])
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(new_case["title"])
        new.click()
        expect(search).to_have_value("#340")
        expect(page.locator("[data-structured-case-id='case_structured_340']")).to_have_text("已选用")
        check_discovery(page, mobile, check_preview=True)
        assert revisions == {CARD_GRID: "v=catalog%3Arevision-2", CARD_PREVIEW: "v=catalog%3Arevision-2"}
        expect(subject).to_have_value("Herbal soda")
        expect(page.locator("#v2SelectedTemplateLabel")).to_contain_text(new_case["title"])
        assert errors == []
        assert writes == []
    finally:
        context.close()


@pytest.fixture(scope="module")
def packaged_panel():
    response = subprocess.check_output([
        sys.executable, "-c",
        "import json; from alchemy_api_mcp.server import dispatch;"
        "print(json.dumps(dispatch({'id':1,'method':'resources/read','params':"
        "{'uri':'ui://alchemy/workbench.html'}})['result']['contents'][0]['text']))",
    ], env={**os.environ, "PYTHONPATH": str(BUNDLE)})
    return json.loads(response)


@pytest.mark.parametrize("packaged", [True, False], ids=["mcp", "web"])
@pytest.mark.parametrize("expanded", [False, True], ids=["default", "advanced"])
def test_bilingual_workbench_geometry(browser, packaged_panel, packaged, expanded):
    """Same controls, rows and card bounds before and after a live language switch."""
    static = APP / "static"
    responses = {
        "/api/access/capabilities": {"surfaces": ["v1", "v2", "v3", "lab"]},
        "/api/v2/templates/page": {"items": [
            {**LEGACY, "case_id": f"case_{i}", "preview_url": GRID if i == 0 and not packaged else "", "title": title}
            for i, title in enumerate(["Studio", "A long title for the gallery " * 5, "Modern poster"])
        ]},
        "/api/v3/creative-agent/workbench-projects": {"projects": []},
        "/api/lab/rare-style-explorer/styles": {"styles": [{"id": "test", "display_name": "Studio"}]},
    }
    host = """<style>body{margin:0}iframe{width:100%;height:100vh;display:block;border:0}</style>
    <iframe src="/panel"></iframe><script>
    const data = FIXTURES;
    addEventListener("message", ({source, data:r}) => {
      if (!r.id) return;
      let result = {hostCapabilities:{message:{text:{}},experimental:{"openai/message":{}}}};
      if (r.method !== "ui/initialize") {
        if (r.params.name !== "alchemy_workbench_catalog") throw Error(r.method);
        const row = data[r.params.arguments.path.split("?")[0]];
        if (!row) throw Error(r.params.arguments.path);
        result = {content:[{type:"text", text:JSON.stringify(row)}]};
      }
      source.postMessage({jsonrpc:"2.0", id:r.id, result}, "*");
    });
    </script>""".replace("FIXTURES", json.dumps(responses))
    context = browser.new_context(service_workers="block", offline=True)
    errors = []

    def serve(route):
        path = urlsplit(route.request.url).path
        if path == "/":
            route.fulfill(body=host if packaged else (static / "codex-workbench.html").read_text(encoding="utf-8"),
                          content_type="text/html; charset=utf-8")
        elif packaged and path == "/panel":
            route.fulfill(body=packaged_panel, content_type="text/html; charset=utf-8")
        elif not packaged and path.startswith("/static/"):
            asset = static / path.removeprefix("/static/")
            mime = "application/javascript" if asset.suffix in {".js", ".mjs"} else mimetypes.guess_type(path)[0]
            route.fulfill(path=asset, content_type=mime)
        elif not packaged and path == "/api/access/workbench/exchange":
            route.fulfill(json={"access": "fixture", **responses["/api/access/capabilities"]})
        elif not packaged and path == CARD_GRID:
            assert route.request.headers["authorization"] == "Bearer fixture"
            assert route.request.headers["x-alchemy-grid"] == "card-v1"
            route.fulfill(path=PREVIEW_FIXTURE, content_type="image/jpeg")
        elif not packaged and path in responses and route.request.method == "GET":
            route.fulfill(json=responses[path])
        else:
            errors.append(path)
            route.abort()

    context.route("**/*", serve)
    page = context.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        if not packaged and expanded:
            page.add_init_script(LEGACY_BROWSER)
        page.goto(ORIGIN + "/#ticket=fixture")
        frame = page.frame_locator("iframe") if packaged else page
        picker = frame.locator("[data-alchemy-language]")
        frame.locator("#workspace").wait_for()
        for mode in ("v2", "v1", "v3", "lab"):
            frame.locator(f'[data-product="{mode}"]').click()
            if mode in ("v2", "lab"):
                frame.locator("#catalog .card").first.wait_for()
            if mode == "v2" and not packaged:
                page.wait_for_function("document.querySelector('#catalog .card img')?.naturalWidth > 0", timeout=3000)
                if expanded:
                    frame.locator("#v2-library-tab-legacy").press("End")
                    expect(frame.locator("#v2-library-tab-all")).to_be_focused()
                    frame.locator("#v2-library-tab-all").press("Home")
                    expect(frame.locator("#v2-library-tab-legacy")).to_be_focused()
            if expanded and not frame.locator("#advanced").evaluate("node => node.open"):
                frame.locator("#advanced-label").click()
            for width in (916, 320, 360, 390, 430, 462, 475, 494, 535, 600, 768, 865, 904, 1024, 1280):
                page.set_viewport_size({"width": width, "height": 840})
                boxes = []
                for lang in ("zh-CN", "en"):
                    picker.select_option(lang)
                    expect(frame.locator("html")).to_have_attribute("lang", lang)
                    boxes.append(frame.locator("main").evaluate("""root => {
                      const out = {};
                      const nodes = root.querySelectorAll('header, h1, nav, header button, header select, .library, .draft, #search input, #search button, .sv2-tab, .card, .v2-gallery-select, #generation select, #generation input, #import, #v3-create, #v3-continue');
                      nodes.forEach((e,i) => {
                        if (!e.checkVisibility()) return;
                        const {x,y,width:w,height:h} = e.getBoundingClientRect();
                        if (!w) return;
                        if (e.scrollWidth > e.clientWidth + 1) throw Error('overflow: '+e.outerHTML.slice(0,90));
                        const bounds = e.tagName === 'H1' ? [x,y,h] : [x,y,w,h];
                        out[i+':'+(e.id || e.className || e.tagName)] = bounds.map(Math.round);
                      });
                      const doc = root.ownerDocument.documentElement;
                      if (doc.scrollWidth > doc.clientWidth) throw Error('page overflow');
                      return out;
                    }"""))
                assert boxes[0] == boxes[1], (mode, width, {k: (v, boxes[1].get(k)) for k, v in boxes[0].items()
                                                          if v != boxes[1].get(k)})
        assert errors == []
    finally:
        context.close()


def test_packaged_workbench_brings_structured_id_ratio_and_count_to_draft(browser, catalog, gallery, packaged_panel, search_pages):
    references, gallery_paths = gallery
    reference = next(row for row in references["cases"] if row["source_id"] == 532)
    host = """<style>iframe {display:block; width:100%; height:710px; border:0}</style>
    <textarea id="composer"></textarea><iframe src="/panel" sandbox="allow-scripts allow-same-origin"></iframe><script>
      const catalog = CATALOG_FIXTURE;
      const references = REFERENCES_FIXTURE;
      const legacy = LEGACY_FIXTURE;
      const media = MEDIA_FIXTURE;
      const pages = SEARCH_PAGES;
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
          const body = data.params.arguments.body;
          const payload = path === "/api/access/capabilities" ? {surfaces:["v2","lab"]}
            : path === "/api/v2/structured-templates" ? catalog
            : path === "/api/v2/structured-templates/references" ? references
            : path.startsWith("/api/v2/templates/page") ? {items:[legacy]}
            : path === "/api/v2/prompt-cases/search" && body.library === "all"
              ? {cases:body.query_text ? pages["#340"][""][""].cases : [],
                 first_match_variants:body.image_base64 ? [legacy] : [],
                 related_cases:body.image_base64 ? pages["#340"][""][""].cases :
                   (body.similar_case_id || body.visual_filters.includes("cream") ? [legacy] : []), total:1}
            : path === "/api/v2/prompt-cases/search" ? (body.library === "structured"
                ? pages[body.query_text][body.facet || ""][body.cursor || ""] : {cases:[legacy]})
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
        .replace("SEARCH_PAGES", json.dumps(search_pages)).replace("LEGACY_FIXTURE", json.dumps(LEGACY)).replace("MEDIA_FIXTURE", json.dumps({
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
        picker = panel.locator("[data-alchemy-language]")
        for lang, heading in (("en", "Image Workbench"), ("zh-CN", "生图工作台")):
            picker.select_option(lang)
            expect(panel.locator("html")).to_have_attribute("lang", lang)
            expect(panel.locator("h1")).to_have_text(heading)
            expect(panel.locator("#ratio-label")).to_have_text("Aspect ratio" if lang == "en" else "画幅")
        assert requests == [ORIGIN + "/desktop-fixture", ORIGIN + "/panel"]
        expect(picker).to_have_css("border-radius", "999px")
        legacy_columns = {}
        for width in (360, 494, 920):
            page.set_viewport_size({"width": width, "height": 800})
            columns = panel.locator("#catalog").evaluate("(grid) => getComputedStyle(grid).gridTemplateColumns")
            assert len(columns.split()) >= 3, (width, columns)
            legacy_columns[width] = columns

        legacy_card = panel.locator("#catalog .v2-gallery-card")
        assert_image_first_card(legacy_card)
        expect(legacy_card.locator("img")).to_have_css("object-fit", "contain")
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
        cards = panel.locator(".sv2-card")
        expect(cards).to_have_count(24)
        structured_grid = panel.locator(".sv2-content .v2-gallery-grid")
        for width, columns in legacy_columns.items():
            page.set_viewport_size({"width": width, "height": 800})
            expect(structured_grid).to_have_css("grid-template-columns", columns)
            assert cards.nth(2).bounding_box()["y"] == pytest.approx(cards.first.bounding_box()["y"], abs=1)
            assert panel.locator("html").evaluate("(root) => root.scrollWidth === root.clientWidth")
        expect(panel.get_by_role("group", name="浏览方式")).to_have_count(0)
        panel.get_by_role("button", name="加载更多（24/453）").evaluate("(button) => button.click()")
        expect(cards).to_have_count(48)
        receipt_paths = "window.receipts.filter(row => row.method === 'tools/call').map(row => row.params.arguments.path)"
        sample = reference["media"]["sample"]
        reads = page.evaluate(receipt_paths)
        assert sample["grid_url"] not in reads and sample["original_url"] not in reads
        assert (panel.locator("body").evaluate(execute_search, LEGACY["title"]))["cards"] == []
        for text in ("Cloud balloon ridge travel portrait", "电商主图", "#52"):
            rows = panel.locator("body").evaluate(execute_search, text)["cards"]
            assert [row["id"] for row in rows] == [x["case_id"] for x in search_pages[text][""][""]["cases"]]
        matches = panel.locator("body").evaluate(execute_search, reference["title"])
        assert [item["id"] for item in matches["cards"]] == ["case_structured_532"]
        assert matches["cards"][0]["source_id"] == 532
        search = panel.get_by_role("searchbox", name="搜索结构化模板")
        trigger = panel.get_by_role("button", name="放大预览 六格商品故事")
        assert_image_first_card(cards.first)
        illustration = trigger.locator(".sv2-illustration")
        original_thumb = trigger.locator(".sv2-sample-thumb")
        expect(illustration).to_have_js_property("naturalWidth", 512)
        expect(illustration).to_be_visible()
        trigger.hover()
        expect(original_thumb).to_have_js_property("naturalWidth", 512)
        expect(original_thumb).to_be_visible()
        expect(illustration).not_to_be_visible()
        assert sample["original_url"] not in page.evaluate(receipt_paths)
        search.hover()
        expect(illustration).to_be_visible()
        trigger.click()
        zoom = panel.get_by_role("dialog", name="六格商品故事")
        expect(zoom.locator("img").last).to_have_js_property("naturalWidth", 1150)
        expect(zoom.locator("figcaption")).to_contain_text("Fixture Artist")
        expect(panel.locator("#selected")).to_contain_text(LEGACY["title"])
        zoom.get_by_role("link", name="查看原案例").click()
        page.wait_for_function("window.receipts.some(row => row.method === 'ui/open-link')")
        opened = page.evaluate("window.receipts.find(row => row.method === 'ui/open-link').params.url")
        assert opened == find_case(catalog, "case_structured_532")["source_url"]
        zoom.get_by_role("button", name="关闭").click()
        assert page.evaluate(receipt_paths).count(sample["original_url"]) == 1

        new_case = find_case(catalog, "case_structured_340")
        matches = panel.locator("body").evaluate(execute_search, "#340")
        assert [card["id"] for card in matches["cards"]] == ["case_structured_340"]
        cards.get_by_role("button", name=f"选用 {new_case['title']}").click()
        expect(panel.locator("#selected")).to_contain_text(new_case["title"])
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
        assert parameters["template_case_id"] == "case_structured_340"
        assert parameters["aspect_ratio"] == "2:3" and parameters["count"] == 2
        allowed = {"/api/access/capabilities", CATALOG, REFERENCES, PREVIEW, GRID,
                   "/api/v2/prompt-cases/search", "/api/lab/rare-style-explorer/styles"}
        catalog_calls = page.evaluate(receipt_paths)
        assert all(path in allowed or path in gallery_paths
                   or path.startswith("/api/v2/templates/page") for path in catalog_calls)
        assert catalog_calls.count(REFERENCES) == catalog_calls.count(PREVIEW) == 1
        assert catalog_calls.count(sample["grid_url"]) == catalog_calls.count(sample["original_url"]) == 1
        queries = page.evaluate("""window.receipts.filter(r => r.method === 'tools/call'
            && r.params.arguments.path === '/api/v2/prompt-cases/search')
            .map(r => r.params.arguments.body.query_text)""")
        assert queries == ["Studio", LEGACY["title"], "Cloud balloon ridge travel portrait",
                           "电商主图", "#52", reference["title"], "#340"]
        page.set_viewport_size({"width": 340, "height": 820})
        check_discovery(panel)
        picker.select_option("en")
        expect(panel.get_by_role("tab", name="Explore")).to_be_visible()
        expect(panel.locator(".sv2-discovery")).to_contain_text("Image search")
        assert panel.locator(".sv2-discovery").evaluate("(node) => node.scrollWidth <= node.clientWidth + 2")
        assert len(page.evaluate("window.receipts.filter(row => row.method === 'ui/message')")) == 1
        assert all("/api/" not in url for url in requests)
        assert errors == []
    finally:
        context.close()
