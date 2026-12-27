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


def image_bytes(width: int, image_format: str = "PNG", *, height: int | None = None) -> bytes:
    with BytesIO() as stream:
        Image.new("RGB", (width, height or width), "green").save(stream, format=image_format)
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

    def open_page(mobile, failure, *, with_layout=False):
        context = browser.new_context(viewport={"width": 420, "height": 900} if mobile else None)
        contexts.append(context)
        page = context.new_page()
        directory = APP / ("mobile_static" if mobile else "static")
        html = re.sub(r"<script\b[^>]*\bsrc=[^>]*></script>", "", (directory / "index.html").read_text(encoding="utf-8"))
        script = (directory / ("mobile.js" if mobile else "app.js")).read_text(encoding="utf-8")
        pixels = {
            THUMB: image_bytes(32),
            f"{THUMB}?portrait": image_bytes(32, height=48),
            f"{THUMB}?landscape": image_bytes(32, height=18),
            WEBP_PREVIEW: image_bytes(96, "WEBP"),
            ORIGINAL: image_bytes(160),
        }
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
            if with_layout and url.path.endswith(".css"):
                for prefix, folder in (("/static/", "static"), ("/mobile-static/", "mobile_static")):
                    if url.path.startswith(prefix):
                        css = APP / folder / url.path.removeprefix(prefix)
                        if css.is_file():
                            route.fulfill(path=css, content_type="text/css; charset=utf-8")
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


def open_project_gallery(page):
    # Mixed rows like a real project, with both short and very long review explanations.
    page.evaluate("""item => {
      const project = {project_id: item.project_id, title: 'Studio · Portraits', status: 'active',
        primary_template_id: 'general_template', goal: 'Artwork '.repeat(18)};
      const outputs = Array.from({length: 15}, (_, i) => ({
        ...item, output_id: 'image_' + i, status: 'generated',
        thumbnail_url: item.thumbnail_url + ['', '?portrait', '?landscape'][i % 3],
        title: i === 2 ? 'Image 3' : 'Portrait ' + (i + 1) + ' — ' + 'description'.repeat(i),
        created_at: new Date(Date.UTC(2026, 11, 27, 8, 30-i)).toISOString(),
        metadata: {primary_provenance: {route: i % 4 === 3 ? 'api' : 'bridge'}},
        ...([2, 3, 7, 12].includes(i) ? {review_only: true, delivery_state: 'review_only',
          review_reason: i === 3 ? 'Check colors.' : '画面细节需要核对。'.repeat(50) +
            'NoBreak'.repeat(75) + ' <b>last</b>'} : {})
      }));
      v3State.projects = [project];
      v3State.projectOutputs = outputs.filter(o => !o.review_only);
      v3State.projectReviewOutputs = outputs.filter(o => o.review_only);
      openV3ProjectHistoryModal(project.project_id);
    }""", ITEM)


@pytest.mark.parametrize("width,height,english,columns", [
    (1399, 822, False, 5), (1280, 800, True, 5), (1024, 690, True, 4),
    (850, 680, False, 3), (580, 760, False, 2), (360, 740, True, 1),
])
def test_web_project_gallery_keeps_review_text_inside_equal_frames(image_page, width, height, english, columns):
    page, requests, _, _ = image_page(False, None, with_layout=True)
    page.set_viewport_size({"width": width, "height": height})
    if english:
        page.evaluate("localStorage.setItem('alchemy.ui.locale', 'en')")
        for name in ("alchemy-locale-en.js", "alchemy-locale.js"):
            page.add_script_tag(path=APP / "static" / name)
    open_project_gallery(page)
    grid = page.locator("#v3ProjectHistoryGrid")
    cards = grid.locator(".v3-project-history-image-card")
    expect(cards).to_have_count(15)
    for i, height_px in enumerate((32, 48, 18)):
        image = cards.nth(i).locator("img")
        image.scroll_into_view_if_needed()
        expect(image).to_have_js_property("naturalHeight", height_px)
        expect(image).to_have_css("object-fit", "contain")

    def frames():
        return cards.evaluate_all("""cards => cards.map(card => {
          const image = card.querySelector('.v3-project-history-image');
          const meta = card.querySelector('.v3-project-history-image-meta');
          const rect = el => [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight];
          return {box: rect(card), image: rect(image), meta: rect(meta),
            overflow: [card, meta, ...meta.children].some(el => el.scrollWidth > el.clientWidth + 1)};
        })""")

    before = frames()
    assert len({row["box"][0] for row in before}) == columns
    assert max(row["box"][3] for row in before) - min(row["box"][3] for row in before) <= 1
    assert not any(row["overflow"] for row in before)
    assert all(abs(row["image"][2] - row["image"][3]) <= 1 for row in before)
    assert grid.evaluate("el => el.scrollWidth === el.clientWidth && el.scrollHeight > el.clientHeight")
    assert page.locator(".v3-project-history-dialog").evaluate("el => el.scrollWidth === el.clientWidth")
    expect(grid.locator("details")).to_have_count(4)
    expect(grid.locator("details[open]")).to_have_count(0)
    review = grid.locator("article.review-only").first
    review.evaluate("el => el.scrollIntoView({block:'center'})")
    assert review.locator("strong").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    toggle = review.locator("summary")
    expect(toggle).to_contain_text("For review only" if english else "原因")
    scroll = grid.evaluate("el => el.scrollTop")
    toggle.click()
    panel = review.locator(".v3-review-copy")
    expect(panel).to_be_visible()
    expect(panel).to_contain_text("<b>last</b>")
    assert panel.evaluate("""el => {
      const bounds = el.getBoundingClientRect();
      const image = el.closest('article').querySelector('button').getBoundingClientRect();
      return el.clientHeight >= 3 * parseFloat(getComputedStyle(el).lineHeight) &&
        el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth &&
        bounds.top > image.top + 40 && bounds.bottom <= image.bottom + 1 &&
        bounds.left >= image.left - 1 && bounds.right <= image.right + 1;
    }""")
    panel.hover()
    page.mouse.wheel(0, 120)
    page.wait_for_function("document.querySelector('#v3ProjectHistoryGrid details[open] .v3-review-copy').scrollTop > 0")
    assert grid.evaluate("el => el.scrollTop") == scroll
    panel.focus()
    panel.press("End")
    page.wait_for_function("""() => {
      const el = document.querySelector('#v3ProjectHistoryGrid details[open] .v3-review-copy');
      return el && el.scrollTop + el.clientHeight >= el.scrollHeight - 1;
    }""", timeout=2500)
    assert frames() == before
    assert grid.evaluate("el => el.scrollTop") == scroll
    panel.press("Escape")
    expect(toggle).to_be_focused()
    expect(panel).to_be_hidden()
    expect(grid).to_be_visible()
    toggle.press("Enter")
    expect(panel).to_be_visible()
    toggle.click()
    expect(panel).to_be_hidden()
    assert frames() == before
    short = grid.locator("article.review-only").nth(1)
    short.locator("summary").click()
    expect(short.locator(".v3-review-copy")).to_have_text("Check colors.")
    assert short.locator(".v3-review-copy").evaluate("el => el.scrollHeight === el.clientHeight")
    assert frames() == before
    assert ORIGINAL not in requests and WEBP_PREVIEW not in requests
    short.locator(".v3-project-history-image").click(position={"x": 20, "y": 20})
    expect(page.locator("#imageLightbox")).to_be_visible()


@pytest.mark.parametrize("width,ecommerce", [(1440, False), (1024, False), (360, False), (1200, True), (360, True)])
def test_web_v3_project_download_stays_visible_and_aligned(image_page, width, ecommerce):
    page, requests, _, original = image_page(False, None, with_layout=True)
    page.set_viewport_size({"width": width, "height": 900})
    page.evaluate("""({item, commerce}) => {
      document.body.dataset.activeModule = 'v3';
      document.querySelectorAll('[data-panel]').forEach(el => {
        el.hidden = el.dataset.panel !== 'v3';
        el.classList.toggle('active', !el.hidden);
      });
      v3State.currentProject = {project_id: item.project_id, status: 'active',
        primary_template_id: commerce ? 'ecommerce_template' : 'general_template',
        metadata: {continuity_anchor: {state: 'active', active_continuity_anchor: {output_id: 'chosen'}}}};
      v3State.projectOutputs = ['first', 'chosen', 'other'].map((id, i) => ({
        ...item, output_id: id, delivery_state: 'final_delivery', status: 'generated',
        metadata: {primary_provenance: {route: 'bridge'}},
        project_goal: 'Long title '.repeat(i * 20), certification_state: 'certified',
        review_mode: i === 2 ? 'unbroken'.repeat(40) : 'hybrid'
      }));
      v3State.view = 'workspace';
      els.v3HomeView.hidden = true;
      els.v3WorkspaceView.hidden = false;
      renderV3ProjectOutputBoard();
    }""", {"item": ITEM, "commerce": ecommerce})
    cards = page.locator("#v3ProjectOutputBoard .v3-project-output-tile")
    expect(cards).to_have_count(3)
    expect(cards.locator(".v3-result-download")).to_have_count(3)
    selected = page.locator("#v3ProjectOutputBoard .v3-project-output-tile.selected")
    expect(selected).to_have_count(1)
    expect(selected.locator('[data-v3-output-action="select"]')).to_have_count(0)
    for locale in ("zh-CN", "en"):
        if locale == "en":
            page.evaluate("localStorage.setItem('alchemy.ui.locale', 'en')")
            for name in ("alchemy-locale-en.js", "alchemy-locale.js"):
                page.add_script_tag(path=APP / "static" / name)
        expect(selected.locator(".v3-result-download")).to_have_text("Download" if locale == "en" else "下载")
        positions = cards.evaluate_all("""cards => cards.map(c => {
          const box=c.getBoundingClientRect(), get=q=>c.querySelector(q);
          const button=get('.v3-result-download'), b=button.getBoundingClientRect();
          const actions=get('.v3-output-actions'), a=actions.getBoundingClientRect();
          const container=button.parentElement.getBoundingClientRect();
          return {left:b.left-box.left, top:b.top-box.top, actions:a.top-box.top, height:box.height,
            clipped:b.bottom>container.bottom+1 || b.right>box.right || b.left<box.left ||
              c.scrollWidth>c.clientWidth+1 || actions.scrollWidth>actions.clientWidth+1 ||
              button.scrollWidth>button.clientWidth+1};
        })""")
        assert not any(row["clipped"] for row in positions), positions
        for key in ("left", "top", "actions", "height"):
            assert max(r[key] for r in positions) - min(r[key] for r in positions) <= 1, positions
    assert ORIGINAL not in requests
    with page.expect_download(timeout=6000) as event:
        selected.locator(".v3-result-download").click()
        offsets = cards.evaluate_all("""cs => cs.map(c => {
          const b = c.querySelector('.v3-result-download').getBoundingClientRect();
          return b.left - c.getBoundingClientRect().left;
        })""")
        assert max(offsets) - min(offsets) <= 1, offsets
    assert event.value.path().read_bytes() == original
    assert requests.count(ORIGINAL) == 1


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


def test_h5_discloses_only_clipped_review_reasons_in_the_card(image_page):
    page, requests, _, _ = image_page(True, None, with_layout=True)
    page.set_viewport_size({"width": 320, "height": 900})
    long_reason = "The product title covers the cap. Move the title up and leave some space."
    reviews = [
        {**ITEM, "output_id": "long-reason", "review_only": True, "review_reason": long_reason},
        {**ITEM, "output_id": "short-reason", "review_only": True, "review_reason": "标题略暗。"},
    ]
    page.evaluate(
        """items => {
          const project = {project_id: items[0].project_id, status: 'active', primary_template_id: 'general_template'};
          mobileV3State.currentProject = project;
          mobileV3State.reviewOutputs = items;
          document.querySelector("#mobileV3ProjectDetail").hidden = false;
          renderMobileV3ProjectOutputs(project);
          openMobileSurface('v3-project-detail');
        }""",
        reviews,
    )
    cards = page.locator("article.review-only")
    long_card = cards.filter(has=page.locator('[data-mobile-v3-gallery-preview="long-reason"]'))
    short_card = cards.filter(has=page.locator('[data-mobile-v3-gallery-preview="short-reason"]'))
    reason = long_card.locator(".v3-mobile-output-copy > span")
    expand = long_card.get_by_role("button", name="展开原因")
    collapse = long_card.get_by_role("button", name="收起原因")
    clipped = "node => node.scrollHeight > node.clientHeight + 1"
    expect(long_card.locator("img")).to_have_js_property("naturalWidth", 32)
    assert reason.evaluate(clipped)
    expect(expand).to_be_visible(timeout=2500)
    expect(expand).to_have_attribute("aria-expanded", "false")
    expect(expand).to_have_attribute("aria-controls", reason.get_attribute("id"))
    expect(short_card.get_by_role("button", name="展开原因")).to_have_count(0)
    padding = "node => [getComputedStyle(node).paddingLeft, getComputedStyle(node).paddingRight]"
    assert long_card.evaluate(padding) == ["12px", "12px"]
    before = list(requests)
    writes = []
    page.on("request", lambda req: writes.append(req.method) if req.method != "GET" else None)

    expand.click()
    expect(collapse).to_have_attribute("aria-expanded", "true")
    expect(reason).to_have_text(long_reason)
    assert not reason.evaluate(clipped)
    assert long_card.evaluate(padding) == ["12px", "12px"]
    expect(page.locator("#imageLightbox")).to_be_hidden()
    assert not writes and requests == before

    page.evaluate("renderMobileV3ProjectOutputs()")
    expect(collapse).to_be_visible()
    expect(collapse).to_be_focused()
    assert not reason.evaluate(clipped)
    collapse.click()
    expect(expand).to_be_visible()
    assert reason.evaluate(clipped)

    page.set_viewport_size({"width": 430, "height": 900})
    expect(expand).to_have_count(0)
    assert not reason.evaluate(clipped)
    page.set_viewport_size({"width": 320, "height": 900})
    expect(expand).to_be_visible()
    assert reason.evaluate(clipped)
    assert not writes and WEBP_PREVIEW not in requests and ORIGINAL not in requests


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


def assert_generation_modes_visible(group, selector, title="生成方式"):
    expect(group).to_be_visible()
    assert group.evaluate("el => !el.closest('details') && !el.querySelector('summary')")
    expect(group.get_by_text(title, exact=True)).to_be_visible()
    options = group.locator(selector)
    expect(options).to_have_count(5)
    for option in options.all():
        expect(option).to_be_visible()
        assert option.evaluate("""el => {
          const box = el.getBoundingClientRect();
          return box.left >= -1 && box.right <= window.innerWidth + 1 &&
            el.scrollWidth <= el.clientWidth + 1 &&
            [...el.children].every(label => label.scrollHeight <= label.clientHeight + 1);
        }""")


def check_english_modes(page, group, selector):
    page.evaluate("localStorage.setItem('alchemy.ui.locale', 'en')")
    for name in ("alchemy-locale-en.js", "alchemy-locale.js"):
        page.add_script_tag(path=APP / "static" / name)
    assert_generation_modes_visible(group, selector, "Generation method")
    assert not re.search(r"[\u4e00-\u9fff]", group.inner_text())
    page.evaluate("""window.dispatchEvent(new StorageEvent('storage',
        {key:'alchemy.ui.locale', newValue:'zh-CN'}))""")
    assert_generation_modes_visible(group, selector)


@pytest.mark.parametrize("width", [360, 420])
def test_h5_generation_modes_visible_when_composer_opens(image_page, width):
    page, _, _, _ = image_page(True, None, with_layout=True)
    page.set_viewport_size({"width": width, "height": 840})
    page.evaluate("""() => {
      mobileV3State.currentProject = {project_id: "existing", primary_template_id: "general_template"};
      openMobileSurface("v3-compose");
      updateMobileV3ControlState();
    }""")
    group = page.locator("#mobileV3ComposePanel [aria-labelledby='mobileV3ModeTitle']")
    assert_generation_modes_visible(group, "[data-mobile-v3-mode]")
    for button in group.locator("[data-mobile-v3-mode]").all():
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(group.locator('[aria-pressed="true"]')).to_have_count(1)
    check_english_modes(page, group, "[data-mobile-v3-mode]")


@pytest.mark.parametrize("width", [1464, 420], ids=["desktop", "narrow-web"])
def test_v3_workspace_does_not_use_a_photo_slot_for_the_delivery_summary(image_page, width):
    page, _, _, _ = image_page(False, None, with_layout=True)
    page.set_viewport_size({"width": width, "height": 900})
    project = {
        "project_id": ITEM["project_id"], "primary_template_id": "general_template",
        "title": "Saved fixture project", "status": "active", "job_ids": ["layout-job"],
    }
    delivered = {**ITEM, "job_id": "layout-job", "status": "generated",
                 "metadata": {"primary_provenance": {"route": "bridge"}}}
    review = {
        **delivered, "output_id": "review-sibling", "review_only": True, "delivery_state": "review_only",
        "review_reason": "The headline overlaps the subject.",
        "metadata": {"delivery_attempt_index": 1, "delivery_final_attempt_index": 1},
    }
    job = {
        "job_id": "layout-job", "status": "generated", "scenario": {"scenario_id": "general_creative"},
        "asset_series": [delivered, review], "metadata": {"requested_image_count": 2},
    }
    page.evaluate("""({project, delivered}) => {
      document.body.dataset.activeModule = "v3";
      document.querySelectorAll("[data-panel]").forEach(panel => {
        panel.hidden = panel.dataset.panel !== "v3";
        panel.classList.toggle("active", !panel.hidden);
      });
      v3State.projects = [project, {...project, project_id: "empty-project", job_ids: [], visible_output_count: 0}];
      v3State.imageHistory = [delivered];
      v3State.projectsHasMore = true;
      renderV3History();
    }""", {"project": project, "delivered": delivered})
    home = page.locator("#v3HistoryList")
    assert home.locator("[data-v3-history-load-more]").count() == 1
    empty_cover = home.locator('article[data-v3-history-project-group="empty-project"] .v3-history-project-preview')
    assert empty_cover.evaluate("node => node.tagName") == "DIV"
    cover = home.locator("button.v3-history-project-preview")
    cover_img = cover.locator("img")
    cover.scroll_into_view_if_needed()
    expect(cover_img).to_have_js_property("naturalWidth", 32)
    cover_box, cover_image_box = cover.bounding_box(), cover_img.bounding_box()
    assert cover_box["height"] > 90
    assert abs(cover_box["x"] - cover_image_box["x"]) <= 1
    assert abs(cover_box["y"] - cover_image_box["y"]) <= 1
    assert abs(cover_box["width"] - cover_image_box["width"]) <= 2

    page.evaluate("""project => {
      v3State.currentProject = project;
      v3State.view = "workspace";
      els.v3HomeView.hidden = true;
      els.v3WorkspaceView.hidden = false;
      renderV3ProjectDetail();
      renderV3Job(null);
    }""", project)
    entry = page.locator("#v3StepCards [data-v3-step]")
    delete_project = page.get_by_role("button", name="删除项目", exact=True)
    expect(delete_project).to_be_visible()
    expect(page.get_by_text("管理项目", exact=True)).to_have_count(0)
    expect(page.locator("#v3JobStatus")).to_be_hidden()
    entry_box, delete_box = entry.bounding_box(), delete_project.bounding_box()
    assert abs(entry_box["y"] - delete_box["y"]) <= 1
    assert abs(entry_box["height"] - delete_box["height"]) <= 1

    writes = []
    confirmations = []

    def dismiss_confirmation(dialog):
        confirmations.append(dialog.message)
        dialog.dismiss()

    page.on("request", lambda request: writes.append(request.method) if request.method != "GET" else None)
    page.on("dialog", dismiss_confirmation)
    delete_project.click()
    assert "此操作不可恢复" in confirmations[-1]
    assert not writes
    entry.click()
    prompt = page.locator("#v3PromptInput")
    expect(prompt).to_be_focused()
    expect(page.locator("#v3ProgressPanel")).to_be_hidden()
    expect(page.locator(".v3-results-panel")).to_be_hidden()
    expect(page.locator("#v3AssetList")).to_be_hidden()
    expect(page.locator("#v3PhotographyRoleBoard")).to_be_hidden()
    mode = page.locator("#v3GenerationModeDetails")
    assert_generation_modes_visible(mode, "[data-v3-variation-mode]")
    mode.locator('[data-v3-variation-mode="creative_exploration"]').click()
    expect(mode.locator("#v3VariationModeSummary")).to_have_text("创意探索模式")
    check_english_modes(page, mode, "[data-v3-variation-mode]")
    page.evaluate("v3State.selectedScenario = 'ecommerce'; renderV3ScenarioState()")
    expect(mode).to_be_hidden()
    page.evaluate("v3State.selectedScenario = 'general_creative'; renderV3ScenarioState()")
    assert_generation_modes_visible(mode, "[data-v3-variation-mode]")
    page.locator("#v3CountInput").select_option("4")
    assert page.evaluate("v3CurrentGenerationSettings().count") == 4

    page.evaluate("""({job, delivered, review}) => {
      v3State.currentJob = job;
      v3State.projectOutputs = [delivered];
      v3State.projectReviewOutputs = [review];
      renderV3Job(job);
    }""", {"job": job, "delivered": delivered, "review": review})
    panel = page.locator("#v3ProjectSubpage")
    board = page.locator("#v3ResultBoard")
    cards = board.locator(".v3-result-card")
    expect(cards).to_have_count(2)
    expect(page.locator("#v3JobStatus")).to_be_hidden()
    expect(page.locator(".v3-delivery-callout")).to_contain_text("已交付 1 / 2 张")
    expect(cards.nth(0)).to_contain_text("RenderBridge")
    expect(cards.nth(1)).to_contain_text(review["review_reason"])
    expect(cards.nth(1).locator("[data-v3-result-action]")).to_have_count(0)
    expect(cards.nth(0).locator("img")).to_have_css("object-fit", "contain")
    expect(cards.nth(1).locator("img")).to_have_js_property("naturalWidth", 32)
    reason = cards.nth(1).locator(".v3-review-copy")
    expect(reason).to_be_hidden()
    download = cards.nth(1).locator("[data-v3-download-url]")
    download_top = download.evaluate("el => el.offsetTop")
    cards.nth(1).locator("summary").click()
    expect(reason).to_be_visible()
    assert download.evaluate("el => el.offsetTop") == download_top
    expect(page.locator("#imageLightbox")).to_be_hidden()
    cards.nth(1).locator("summary").click()
    message, main, sibling, grid = [
        element.bounding_box() for element in
        (board.locator(".v3-result-delivery-summary"), cards.nth(0), cards.nth(1), board)
    ]
    assert abs(message["width"] - grid["width"]) <= 1
    assert abs(message["x"] - main["x"]) <= 1 and message["y"] < main["y"]
    if width > 760:
        assert abs(main["y"] - sibling["y"]) <= 1
        assert main["x"] < sibling["x"]
        assert abs(main["height"] - sibling["height"]) <= 1
    else:
        assert abs(main["x"] - sibling["x"]) <= 1
        assert sibling["y"] >= main["y"] + main["height"]
    assert panel.evaluate("node => node.scrollWidth === node.clientWidth")

    progress = panel.locator("#v3ProgressPanel")
    meter = progress.locator(".run-progress-meter")
    expect(meter).to_be_hidden()
    page.evaluate("""() => {
      setV3Busy(true);
      startV3Progress("uploading", "Preparing the request");
      setV3Progress("planning", "Planning the next image");
    }""")
    expect(meter).to_be_visible()
    expect(progress.locator("#v3SummaryTitle")).to_have_text("理解需求")
    assert progress.locator("#v3ProgressFill").evaluate("node => node.style.width") == "38%"
    page.evaluate("""() => {
      clearV3Progress();
      setV3Busy(false);
      renderV3Job(v3State.currentJob);
    }""")
    expect(meter).to_be_hidden()

    page.get_by_role("button", name="查看本次结果").click()
    expect(panel).to_have_attribute("data-v3-scene", "review")
    expect(panel.locator(".v3-composer-panel")).to_be_hidden()
    expect(panel.locator(".v3-results-panel")).to_be_visible()
    page.evaluate("renderV3ProjectDetail()")
    expect(panel).to_have_attribute("data-v3-scene", "review")
    remove = cards.nth(0).get_by_role("button", name="从项目成果移除")
    expect(remove).to_be_visible()
    expect(cards.nth(0).get_by_text("更多", exact=True)).to_have_count(0)
    remove.click()
    assert "从当前项目成果中移除这张图" in confirmations[-1]
    assert len(confirmations) == 2 and not writes
    page.locator("#v3CloseSubpageBtn").click()
    expect(panel).to_be_hidden()
    expect(entry).to_be_focused()
    project_review = page.locator("#v3ProjectOutputBoard .v3-review-output-tile")
    expect(project_review.locator(".v3-review-copy")).to_be_hidden()
    project_review.locator("summary").click()
    expect(project_review.locator(".v3-review-copy")).to_be_visible()
    expect(project_review.locator(".v3-review-copy")).to_have_text(review["review_reason"])
    expect(page.locator("#imageLightbox")).to_be_hidden()
    assert not writes

    page.evaluate("job => renderV3Job({...job, status: 'generating'})", job)
    expect(page.locator("#v3JobStatus")).to_be_visible()
    expect(page.locator("#v3JobStatus")).to_have_text("生成中")
    page.evaluate("job => renderV3Job({...job, metadata: {image_billing: {status: 'pending'}}})", job)
    expect(page.locator("#v3JobStatus")).to_have_text("确认扣费")
    page.evaluate("job => renderV3Job({...job, status: 'failed'})", job)
    expect(page.locator("#v3JobStatus")).to_have_text("失败")
    page.evaluate("() => setV3Busy(true)")
    expect(delete_project).to_be_disabled()
    page.evaluate("() => setV3Busy(false)")

    if width > 1100:
        page.evaluate("""() => {
          v3State.selectedScenario = "ecommerce";
          els.v3CommercePanel.hidden = false;
          openV3ProjectSubpage("compose");
          renderV3EcommercePlanList(null);
        }""")
        side = panel.locator(".v3-side-stack")
        expect(side).to_be_hidden()
        page.evaluate("""() => renderV3EcommercePlanList({
          remote_brain_output_intents: [{output_id: "ecommerce_output_1", intent: "Product hero"}],
        })""")
        expect(side).to_be_visible()
        composer_box = panel.locator(".v3-composer-panel").bounding_box()
        side_box = side.bounding_box()
        final_box = panel.locator(".v3-results-panel").bounding_box()
        assert final_box["width"] >= composer_box["width"] + side_box["width"]
