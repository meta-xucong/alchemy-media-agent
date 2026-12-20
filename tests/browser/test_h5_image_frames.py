"""Mobile image geometry with synthetic text, no external network or generation."""

from pathlib import Path
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright


APP = Path(__file__).resolve().parents[2] / "src_skeleton/app"
MOBILE = APP / "mobile_static"
LONG = ("中文长标题和拍摄说明 " + "UnbrokenWord" * 30 + "\n") * 12


@pytest.fixture(scope="module")
def browser():
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    with sync_playwright() as pw:
        instance = pw.chromium.launch(executable_path=str(chrome) if chrome.exists() else None)
        yield instance
        instance.close()


@pytest.fixture(params=[(320, 568, "zh-CN"), (390, 844, "en"), (740, 360, "en")])
def phone(browser, request):
    width, height, lang = request.param
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", (MOBILE / "index.html").read_text(encoding="utf-8"), flags=re.S)

    def serve(route):
        url = urlsplit(route.request.url)
        if url.netloc == "frames.test" and route.request.method == "GET":
            if url.path == "/":
                return route.fulfill(body=html, content_type="text/html; charset=utf-8")
            if url.path.endswith(".css"):
                folder = MOBILE if url.path.startswith("/mobile-static/") else APP / "static"
                return route.fulfill(path=folder / Path(url.path).name, content_type="text/css")
            if url.path in ("/wide", "/tall"):
                size = "900 200" if url.path == "/wide" else "200 900"
                return route.fulfill(body=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size}"/>',
                                     content_type="image/svg+xml")
        route.abort()

    with browser.new_context(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True) as ctx:
        page = ctx.new_page()
        page.set_default_timeout(3500)
        page.route("**/*", serve)
        page.goto("https://frames.test/")
        page.evaluate("lang => localStorage.setItem('alchemy.ui.locale', lang)", lang)
        for script in ("alchemy-locale-en.js", "alchemy-locale.js", "v2-structured-library.js"):
            page.add_script_tag(path=APP / "static" / script)
        page.add_script_tag(path=MOBILE / "mobile.js")
        page.evaluate("""() => {
          document.body.classList.add("h5-simplified");
          bindControls();
        }""")
        expect(page.locator("html")).to_have_attribute("lang", lang)
        yield page


def scroll_to_end(node):
    assert node.evaluate("""el => {
      el.scrollTop = el.scrollHeight;
      return /auto|scroll/.test(getComputedStyle(el).overflowY) && el.scrollTop > 0
        && el.scrollWidth <= el.clientWidth + 1 && el.scrollTop + el.clientHeight >= el.scrollHeight - 1;
    }""")


def test_preview_keeps_image_and_controls_in_place(phone):
    def open_image(text, url):
        phone.evaluate("""([text,url]) => openImageLightbox({
          title:text, meta:text, promptText:text, id:"test", url, previewUrl:url,
          v2Preview:true, v2Review:{analysis_mode:"vision_model",decision:"needs_review",revision_directives:[text]},
          actions:[{label:"用于继续修改",run(){}},{label:"删除",run(){}}]
        })""", [text, url])
        expect(phone.locator("#lightboxImage")).not_to_have_js_property("naturalWidth", 0)

    def bounds():
        return phone.locator(".lightbox-panel,.lightbox-stage,#lightboxDownload,#lightboxPromptBtn,#lightboxActionBar").evaluate_all(
            "nodes => nodes.map(n => {const {x,y,width,height}=n.getBoundingClientRect();return [x,y,width,height]})"
        )

    open_image("short", "/wide")
    initial = bounds()
    phone.locator("#closeImageLightboxBtn").tap()
    open_image(LONG, "/tall")
    assert bounds() == initial
    expect(phone.locator("#lightboxImage")).to_have_css("object-fit", "contain")
    for action in phone.locator("#lightboxActionBar button").all():
        assert action.evaluate("el => el.scrollHeight <= el.clientHeight + 1")
    for selector in ("#closeImageLightboxBtn", "#lightboxDownload", "#lightboxActionBar"):
        expect(phone.locator(selector)).to_be_in_viewport(ratio=0.99)
    scroll_to_end(phone.locator("#lightboxTitle"))
    info = phone.locator(".lightbox-info")
    scroll_to_end(info)
    phone.locator("#lightboxV2ReviewDetails summary").tap()
    scroll_to_end(info)
    phone.locator("#lightboxPromptBtn").tap()
    assert phone.locator("#closePromptPanelBtn").evaluate(
        "el => el.scrollWidth <= el.clientWidth && getComputedStyle(el).whiteSpace === 'nowrap'"
    )
    scroll_to_end(phone.locator("#lightboxPromptText"))
    assert bounds() == initial
    phone.locator("#closePromptPanelBtn").tap()
    phone.locator("#closeImageLightboxBtn").tap()
    open_image(LONG, "/wide")
    assert info.evaluate("el => el.scrollTop") == 0
    assert phone.locator("#lightboxTitle").evaluate("el => el.scrollTop") == 0


def test_results_and_pickers_across_rows(phone):
    phone.evaluate("""long => {
      const texts = ["short", "short", long, "medium length"];
      const items = texts.map((prompt,i)=>({id:"i"+i,output_id:"o"+i,format:"png",prompt,
        thumbnail_url:"/wide",url:"/wide",preview_url:"/wide",
        review:{analysis_mode:"vision_model",decision:"needs_review",revision_directives:[prompt]}}));
      const root = document.createElement("div");
      root.className = "mobile-view-body";
      document.body.prepend(root);
      for(const id of ["historyGallery","v2HistoryGrid","v2Outputs","labComparisonGrid","labHistoryGrid",
                       "v2TemplateGrid","veyraAccountHistoryGrid"]) root.append(document.getElementById(id));
      // Exercise the shipped renderers together without login or data requests.
      historyDemandVisible = accountSectionVisible = hasVeyraClientSession = () => true;
      labState.history = items;
      renderHistory(items);
      renderV2History(items);
      renderV2Outputs(items,{});
      renderLabHistory(items.map(it=>({...it, title:it.prompt,idea:it.prompt})));
      renderLabBoard({groups:items.map(it=>({style_name:it.prompt,cards:[{...it,image_url:it.url,status:"completed"}]}))});
      const grid = document.querySelector("#v2TemplateGrid");
      grid.className="v2-template-grid v2-gallery-grid";
      for(const title of texts) {
        const choice = document.createElement("button");
        syncV2GalleryChoice(choice,title,false);
        grid.append(makeV2GalleryCard(document.createElement("button"),title,choice));
      }
      renderVeyraAccountHistory(items);
    }""", LONG)

    def sizes():
        return phone.evaluate("""() => Object.fromEntries([
          ".history-card",".v2-output-card","#v2HistoryGrid .v2-history-card",".lab-history-card",
          ".lab-result-card",".v2-gallery-card",".account-history-card"
        ].map(sel => [sel,[...document.querySelectorAll(sel)].map(n=>[n.offsetWidth,n.offsetHeight,
          n.querySelector("button").offsetHeight,n.scrollWidth-n.clientWidth])]))""")

    before = sizes()
    for name, values in before.items():
        assert len(values) == 4 and values[0][1] and values[0][3] <= 1, (name, values)
        # An odd number of CSS pixels is shared between adjacent columns.
        assert all(v == pytest.approx(values[0], abs=1) for v in values), (name, values)
    for selector in ("#v2HistoryGrid .v2-history-meta", ".v2-output-meta", ".lab-result-info"):
        area = phone.locator(selector).nth(2)
        area.locator("summary").tap()
        scroll_to_end(area)
        assert sizes() == before
    for selector in (".history-prompt", "#v2HistoryGrid .v2-history-meta > strong", ".lab-history-meta",
                     ".v2-gallery-title", ".account-history-meta"):
        scroll_to_end(phone.locator(selector).filter(has_text="UnbrokenWord"))
    phone.locator("#v2HistoryGrid .v2-live-preview").nth(2).tap()
    expect(phone.locator("#lightboxTitle")).to_have_text(LONG)
    scroll_to_end(phone.locator("#lightboxTitle"))
    assert len(phone.locator("#lightboxImage").get_attribute("data-share-title")) <= 34


def test_projects_favorites_and_styles(phone):
    phone.evaluate("""long => {
      const items = ["short",long].map((prompt,i)=>({
        id:"test"+i,output_id:"test"+i,format:"png",prompt,favorite:true,
        project_id:"project",summary:prompt,thumbnail_url:"/wide",url:"/wide",preview_url:"/wide"
      }));
      const root=document.createElement("div");
      root.className="mobile-view-body";
      document.body.prepend(root);
      for(const id of ["mobileV3ProjectGrid","mobileV3OutputGrid","favoritePickerGrid",
                       "v2FavoriteReferenceGrid","labStyleGrid"]) root.append(document.getElementById(id));
      historyDemandVisible = historyPickerVisible = () => true;
      state.historyItems = v2State.history = items;
      for(const name of ["v1","v2"]) historyDemandState(name).mode="favorites";
      renderFavoritePicker();
      renderV2FavoriteReferencePicker();
      labState.styles=items.map(it=>({id:it.id,display_name:it.prompt,short_description:it.prompt}));
      renderLabStyles();
      mobileV3State.projects=items.map((it,i)=>({project_id:i?"other":"project",title:it.prompt,
        user_goal:it.prompt,status:"active",primary_template_id:"general_template",visible_output_count:2}));
      mobileV3State.currentProject=mobileV3State.projects[0];
      mobileV3State.outputs=items;
      renderMobileV3ProjectCards();
      renderMobileV3ProjectOutputs();
    }""", LONG)
    for card, caption in [
        (".v3-mobile-project-stack-card", ".v3-mobile-project-open > span"),
        (".v3-mobile-output-card", ".v3-mobile-output-copy > span"),
        ("#favoritePickerGrid .favorite-picker-card", ".favorite-picker-meta strong"),
        ("#v2FavoriteReferenceGrid .favorite-picker-card", ".favorite-picker-meta strong"),
        (".lab-style-tile", ".lab-style-card"),
    ]:
        cards = phone.locator(card)
        expect(cards).to_have_count(2)
        dims = cards.evaluate_all("els => els.map(e=>[e.offsetWidth,e.offsetHeight,e.scrollWidth-e.clientWidth])")
        assert dims[0] == dims[1] and dims[0][2] <= 1, (card, dims)
        scroll_to_end(cards.locator(caption).filter(has_text="UnbrokenWord"))
