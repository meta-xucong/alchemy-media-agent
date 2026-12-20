"""Image geometry with synthetic text, no external network or generation."""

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


def frame_page(browser, width, height, lang, mobile):
    folder = MOBILE if mobile else APP / "static"
    html = re.sub(r"<script\b[^>]*>.*?</script>", "", (folder / "index.html").read_text(encoding="utf-8"), flags=re.S)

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

    with browser.new_context(viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=True) as ctx:
        page = ctx.new_page()
        page.set_default_timeout(3500)
        page.route("**/*", serve)
        page.goto("https://frames.test/")
        page.evaluate("lang => localStorage.setItem('alchemy.ui.locale', lang)", lang)
        for script in ("alchemy-locale-en.js", "alchemy-locale.js", "v2-structured-library.js"):
            page.add_script_tag(path=APP / "static" / script)
        page.add_script_tag(path=folder / ("mobile.js" if mobile else "app.js"))
        if mobile:
            page.evaluate("document.body.classList.add('h5-simplified')")
        page.evaluate("bindControls()")
        expect(page.locator("html")).to_have_attribute("lang", lang)
        yield page


@pytest.fixture(params=[(320, 568, "zh-CN"), (390, 844, "en"), (740, 360, "en")])
def phone(browser, request):
    yield from frame_page(browser, *request.param, mobile=True)


@pytest.fixture(params=[(1366, 820, "zh-CN"), (1024, 650, "en"), (620, 520, "en")])
def desktop(browser, request):
    yield from frame_page(browser, *request.param, mobile=False)


def test_desktop_review_and_preview_geometry(desktop):
    check_preview_geometry(desktop)
    assert desktop.evaluate("""() => {
      const {x,y,width,height}=document.querySelector('.lightbox-panel').getBoundingClientRect();
      const center=id=>{
        const r=document.createRange();
        r.selectNodeContents(document.getElementById(id));
        const box=r.getBoundingClientRect();
        return box.top + box.height/2;
      };
      return Math.abs(2*x+width-innerWidth)<=1 && Math.abs(2*y+height-innerHeight)<=1
        && Math.abs(center('lightboxDownload')-center('lightboxPromptBtn'))<=2;
    }""")
    desktop.evaluate("closeImageLightbox()")
    desktop.evaluate("""long=>{
      const root=document.createElement('div');
      document.body.prepend(root);
      for (const id of ['v2HistoryGrid','historyGallery','v2Outputs','labHistoryGrid','labComparisonGrid',
                        'v3HistoryList','veyraAccountHistoryGrid','v2TemplateGrid']) root.append(document.getElementById(id));
      historyDemandVisible=accountSectionVisible=hasVeyraClientSession=()=>true;
      const items=['short',long,'brief',long].map((prompt,i)=>({id:'i'+i,output_id:'o'+i,format:'png',prompt,
        thumbnail_url:'/wide',url:'/wide',preview_url:'/wide',
        review:{analysis_mode:'vision_model',decision:'needs_review',revision_directives:i===1?[prompt]:[]}}));
      renderV2History(items);
      renderHistory(items);
      renderV2Outputs(items,{});
      labState.history=items;
      renderLabHistory(items.map(it=>({...it,title:it.prompt,idea:it.prompt})));
      renderLabBoard({groups:items.map(it=>({style_name:it.prompt,cards:[{...it,image_url:it.url,status:'completed'}]}))});
      renderVeyraAccountHistory(items);
      v3ProjectImageGroups=()=>items.map(it=>({projectId:it.id,project:{},title:it.prompt,count:0}));
      renderV3History();
      const grid=document.querySelector('#v2TemplateGrid');
      grid.className='v2-template-grid v2-gallery-grid';
      for(const {prompt} of items){
        const choice=document.createElement('button');
        syncV2GalleryChoice(choice,prompt,false);
        grid.append(makeV2GalleryCard(document.createElement('button'),prompt,choice));
      }
    }""", LONG)

    def geometry():
        return desktop.evaluate("""()=>Object.fromEntries(['#v2HistoryGrid .v2-history-card','.history-card',
          '.v2-output-card','.lab-history-card','.lab-result-card','.account-history-card','.v3-history-project-card',
          '#v2TemplateGrid .v2-gallery-card']
          .map(sel=>[sel,[...document.querySelectorAll(sel)].map(c=>{
            const r=c.getBoundingClientRect();
            const a=c.querySelector('.history-card-actions,.lab-card-actions,.v3-history-actions,.v2-gallery-select');
            return [r.width,r.height,a?a.getBoundingClientRect().top-r.top:0,c.scrollWidth-c.clientWidth];
          })]))""")
    initial = geometry()
    check_id_disclosure(desktop)
    assert geometry() == initial
    for name, rows in initial.items():
        assert len(rows) == 4 and rows[0][1] and rows[0][3] <= 1, (name, rows)
        assert all(r == pytest.approx(rows[0], abs=1) for r in rows), (name, rows)
    for sel in ("#v2HistoryGrid .v2-history-meta", ".v2-output-meta", ".lab-result-info"):
        caption = desktop.locator(sel).nth(1)
        caption.locator("summary").click()
        scroll_to_end(caption)
        assert geometry() == initial
    for sel in (".history-prompt", "#v2HistoryGrid .v2-history-meta > strong", ".lab-history-meta",
                ".account-history-meta", ".v3-history-body strong", ".v2-gallery-title"):
        scroll_to_end(desktop.locator(sel).filter(has_text="UnbrokenWord").first)
    desktop.locator("#v2HistoryGrid .v2-live-preview").nth(1).click()
    expect(desktop.locator("#lightboxTitle")).to_have_text(LONG)
    assert len(desktop.locator("#lightboxImage").get_attribute("data-share-title")) <= 34


def test_prompt_touch_without_browser_click(phone):
    phone.evaluate("""()=>openImageLightbox({url:'/wide',title:'T',promptText:'P'})""")
    btn = phone.locator("#lightboxPromptBtn")
    panel = phone.locator("#lightboxPromptPanel")
    # Chromium can deliver touchstart/end without a compatibility click while a fling stops.
    def gesture(kind):
        btn.evaluate("""(el,kind)=>{
          const b=el.getBoundingClientRect();
          const touch=(id,dx=0)=>new Touch({identifier:id,target:el,clientX:b.x+b.width/2+dx,clientY:b.y+b.height/2});
          const send=(type,touches)=>el.dispatchEvent(new TouchEvent(type,{touches,changedTouches:[touch(1)],bubbles:true,cancelable:true}));
          send('touchstart',[touch(1)]);
          if(kind==='drag')send('touchmove',[touch(1,30)]);
          if(kind==='multi')send('touchstart',[touch(1),touch(2)]);
          send(kind==='cancel'?'touchcancel':'touchend',[]);
        }""", kind)
    for kind in ("drag", "multi", "cancel"):
        gesture(kind)
        expect(panel).to_be_hidden()
    gesture("tap")
    expect(panel).to_be_visible()
    phone.locator("#closePromptPanelBtn").tap()
    btn.tap()
    expect(panel).to_be_visible()
    phone.locator("#closePromptPanelBtn").tap()
    btn.press("Enter")
    expect(panel).to_be_visible()


def test_desktop_loading_thumbnail_does_not_move_actions(desktop):
    desktop.evaluate("""()=>{
      document.body.prepend(historyGallery);
      historyDemandVisible=()=>true;
      renderHistory(['first','second'].map(id=>({id,format:'png',prompt:'test'})));
    }""")
    cards = desktop.locator("#historyGallery .history-card")

    def positions():
        return cards.evaluate_all("""cards=>cards.map(card=>{
          const rect=card.getBoundingClientRect();
          return [rect.height,card.querySelector('.history-card-actions').getBoundingClientRect().y-rect.y];
        })""")
    before = positions()
    cards.first.locator("img").evaluate("""async image=>{
      image.loading='eager';
      image.hidden=false;
      image.src='/tall';
      await image.decode();
    }""")
    assert positions() == before


def scroll_to_end(node):
    assert node.evaluate("""el => {
      el.scrollTop = el.scrollHeight;
      return /auto|scroll/.test(getComputedStyle(el).overflowY) && el.scrollTop > 0
        && el.scrollWidth <= el.clientWidth + 1 && el.scrollTop + el.clientHeight >= el.scrollHeight - 1;
    }""")


def check_id_disclosure(page):
    details = page.locator(".history-meta .output-diagnostics").first
    expect(details.locator(".output-id")).to_be_hidden()
    details.locator("summary").click()
    expect(details.locator(".output-id")).to_be_visible()
    details.locator(".output-id").scroll_into_view_if_needed()
    expect(details.locator(".output-id")).to_be_in_viewport()


def test_preview_keeps_image_and_controls_in_place(phone):
    check_preview_geometry(phone)


def check_preview_geometry(phone):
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
    check_id_disclosure(phone)
    assert sizes() == before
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
