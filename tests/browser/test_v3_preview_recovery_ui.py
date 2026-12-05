"""Run the shipped V3 image viewers against intercepted, synthetic assets only."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re
from urllib.parse import urlsplit

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright


APP = Path(__file__).resolve().parents[2] / "src_skeleton" / "app"
ORIGIN = "https://alchemy-v3-images.test"
OUTPUT = "/api/v3/creative-agent/outputs/v3_output_fixture"
THUMB = f"{OUTPUT}/thumbnail"
PREVIEW = f"{OUTPUT}/preview"
WEBP_PREVIEW = f"{PREVIEW}?format=webp"
ORIGINAL = f"{OUTPUT}/download"
ITEM = {
    "project_id": "preview-project",
    "output_id": "v3_output_fixture",
    "thumbnail_url": THUMB,
    "preview_url": PREVIEW,
    "download_url": ORIGINAL,
}


def image_bytes(width: int, image_format: str = "PNG") -> bytes:
    with BytesIO() as stream:
        Image.new("RGB", (width, width), "green").save(stream, format=image_format)
        return stream.getvalue()


@pytest.fixture(scope="module")
def browser():
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(executable_path=str(chrome) if chrome.exists() else None)
        yield instance
        instance.close()


@pytest.fixture
def image_page(browser):
    contexts = []

    def open_page(mobile, failure):
        context = browser.new_context(viewport={"width": 420, "height": 900} if mobile else None)
        contexts.append(context)
        page = context.new_page()
        directory = APP / ("mobile_static" if mobile else "static")
        html = re.sub(r"<script\b[^>]*\bsrc=[^>]*></script>", "", (directory / "index.html").read_text(encoding="utf-8"))
        script = (directory / ("mobile.js" if mobile else "app.js")).read_text(encoding="utf-8")
        pixels = {THUMB: image_bytes(32), WEBP_PREVIEW: image_bytes(96, "WEBP"), ORIGINAL: image_bytes(160)}
        requests = []
        offline = {"value": False}

        def route_image(route):
            url = urlsplit(route.request.url)
            if f"{url.scheme}://{url.netloc}" != ORIGIN or route.request.method != "GET":
                route.abort()
                return
            if url.path == "/":
                route.fulfill(body=html, content_type="text/html")
                return
            resource = f"{url.path}?{url.query}" if url.query else url.path
            if resource not in pixels:
                route.abort()
                return
            requests.append(resource)
            if resource == WEBP_PREVIEW and requests.count(WEBP_PREVIEW) == 1:
                if failure == "timeout":
                    return
                if failure == "offline":
                    route.abort("internetdisconnected")
                    return
                if failure == "not-found":
                    route.fulfill(status=404)
                    return
            if offline["value"]:
                route.abort("internetdisconnected")
                return
            mime_type = "image/webp" if resource == WEBP_PREVIEW else "image/png"
            route.fulfill(body=pixels[resource], content_type=mime_type)

        page.route("**/*", route_image)
        page.goto(ORIGIN, wait_until="domcontentloaded")
        page.add_script_tag(content=script)
        page.evaluate("""() => {
          Object.defineProperty(navigator, 'onLine', { get: () => !window.fixtureOffline });
          bindControls();
          if (typeof setupMobileV3Adapter === 'function') {
            ensureMobileLayers();
            setupMobileV3Adapter();
          }
        }""")
        return page, requests, offline, pixels[ORIGINAL]

    yield open_page
    for context in contexts:
        context.close()


def open_viewer(page, mobile, item=ITEM):
    helper = "openMobileV3OutputLightbox" if mobile else "openV3OutputLightbox"
    page.evaluate(f"item => {helper}(item)", item)


def restore_connection(page):
    page.evaluate("() => { window.fixtureOffline = false; window.dispatchEvent(new Event('online')); }")


def test_h5_v3_gallery_reuses_loaded_thumbnail_while_preview_recovers(image_page):
    page, requests, _, _ = image_page(True, "offline")
    page.evaluate(
        """item => {
          const project = {project_id: item.project_id, status: 'active', primary_template_id: 'general_template'};
          mobileV3State.currentProject = project;
          mobileV3State.outputs = [item];
          document.querySelector("#mobileV3ProjectDetail").hidden = false;
          openMobileSurface('v3-project-detail');
          renderMobileV3ProjectOutputs(project);
        }""",
        ITEM,
    )
    tile = page.locator("#mobileV3OutputGrid [data-mobile-v3-gallery-preview]")
    thumbnail = tile.locator("img")
    expect(thumbnail).to_have_js_property("naturalWidth", 32, timeout=4000)
    thumbnail_src = thumbnail.get_attribute("src")
    assert thumbnail_src.startswith("blob:")
    assert requests.count(THUMB) == 1

    page.evaluate("window.fixtureOffline = true")
    with page.expect_event("requestfailed", predicate=lambda request: request.url.endswith(WEBP_PREVIEW), timeout=3500):
        tile.click(timeout=4500)
    preview = page.locator("#lightboxImage")
    expect(preview).to_have_js_property("naturalWidth", 32, timeout=4000)
    expect(preview).to_have_attribute("src", thumbnail_src)
    assert requests.count(THUMB) == 1
    assert requests.count(WEBP_PREVIEW) == 1
    assert ORIGINAL not in requests

    restore_connection(page)
    expect(preview).to_have_js_property("naturalWidth", 96, timeout=5000)
    assert requests.count(WEBP_PREVIEW) == 2
    assert requests.count(THUMB) == 1
    assert ORIGINAL not in requests
    page.locator("#closeImageLightboxBtn").click()
    assert page.evaluate("src => fetch(src).then(response => response.ok)", thumbnail_src)


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "h5"])
@pytest.mark.parametrize("failure", ["timeout", "offline"])
def test_v3_lightbox_retries_only_preview_and_downloads_original_on_click(image_page, mobile, failure):
    page, requests, _, original = image_page(mobile, failure)
    page.clock.install()
    page.evaluate("offline => { window.fixtureOffline = offline; }", failure == "offline")
    open_viewer(page, mobile)
    expect(page.locator("#lightboxImage")).to_have_js_property("naturalWidth", 32, timeout=4000)
    assert requests.count(WEBP_PREVIEW) == 1
    assert ORIGINAL not in requests

    if failure == "offline":
        page.clock.fast_forward(10_000)
        assert requests.count(WEBP_PREVIEW) == 1
        restore_connection(page)
    else:
        page.clock.fast_forward(45_000)
        assert requests.count(WEBP_PREVIEW) == 1
        page.clock.fast_forward(16_000)
        page.clock.run_for(1500)

    expect(page.locator("#lightboxImage")).to_have_js_property("naturalWidth", 96, timeout=5000)
    assert requests.count(WEBP_PREVIEW) == 2
    assert ORIGINAL not in requests
    with page.expect_download() as received:
        page.locator("#lightboxDownload").click()
    assert received.value.path().read_bytes() == original
    assert requests.count(ORIGINAL) == 1


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "h5"])
def test_missing_v3_preview_never_reads_original_automatically(image_page, mobile):
    page, requests, _, original = image_page(mobile, "not-found")
    page.clock.install()
    legacy_item = {key: value for key, value in ITEM.items() if key != "download_url"}
    with page.expect_response(lambda response: response.url.endswith(WEBP_PREVIEW) and response.status == 404):
        open_viewer(page, mobile, legacy_item)
    expect(page.locator("#lightboxImage")).to_have_js_property("naturalWidth", 32)
    restore_connection(page)
    page.clock.fast_forward(5000)
    assert requests.count(WEBP_PREVIEW) == 1
    assert ORIGINAL not in requests
    with page.expect_download() as received:
        page.locator("#lightboxDownload").click()
    assert received.value.path().read_bytes() == original


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "h5"])
def test_closing_v3_lightbox_cancels_offline_preview_recovery(image_page, mobile):
    page, requests, _, _ = image_page(mobile, "offline")
    page.evaluate("window.fixtureOffline = true")
    with page.expect_event("requestfailed", predicate=lambda request: request.url.endswith(WEBP_PREVIEW), timeout=3500):
        open_viewer(page, mobile)
    page.locator("#closeImageLightboxBtn").click()
    restore_connection(page)
    assert requests.count(WEBP_PREVIEW) == 1
    assert ORIGINAL not in requests
    expect(page.locator("#imageLightbox")).to_be_hidden()


@pytest.mark.parametrize("return_offline", [False, True], ids=["connected", "reconnect"])
def test_h5_return_from_failed_v3_lightbox_restores_known_home_cover(image_page, return_offline):
    page, requests, offline, _ = image_page(True, "offline")
    page.evaluate(
        """item => {
          const project = {
            project_id: item.project_id, status: 'active', primary_template_id: 'general_template',
            title: 'Existing project', visible_output_count: 1, visible_output_count_known: true,
            latest_thumbnail_urls: [item.thumbnail_url],
          };
          document.body.dataset.activeModule = 'v3';
          document.querySelectorAll('[data-panel]').forEach(panel => {
            panel.hidden = panel.dataset.panel !== 'v3';
            panel.classList.toggle('active', !panel.hidden);
          });
          mobileV3State.projects = [project];
          mobileV3State.loaded = true;
          mobileV3State.currentProject = project;
          renderMobileV3ProjectCards();
        }""",
        ITEM,
    )
    cover = page.locator("#mobileV3ProjectGrid img[data-mobile-v3-home-thumb]")
    cover.scroll_into_view_if_needed()
    expect(cover).to_have_js_property("naturalWidth", 32, timeout=4000)
    page.evaluate("openMobileSurface('v3-project-detail')")
    page.evaluate("window.fixtureOffline = true")
    offline["value"] = True
    with page.expect_event(
        "requestfailed", predicate=lambda request: urlsplit(request.url).path in (PREVIEW, ORIGINAL), timeout=3500,
    ):
        open_viewer(page, True)
    page.locator("#closeImageLightboxBtn").click()
    offline["value"] = return_offline
    if not return_offline:
        restore_connection(page)
    if return_offline:
        with page.expect_event("requestfailed", predicate=lambda request: request.url.endswith(THUMB), timeout=3500):
            page.locator('[data-mobile-view="v3-project-detail"] .mobile-back-button').click()
            cover.scroll_into_view_if_needed()
        offline["value"] = False
        restore_connection(page)
    else:
        page.locator('[data-mobile-view="v3-project-detail"] .mobile-back-button').click()

    expect(cover).to_have_js_property("naturalWidth", 32, timeout=4500)
    assert requests.count(WEBP_PREVIEW) == 1
    assert ORIGINAL not in requests
