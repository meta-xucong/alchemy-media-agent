"""Run the real desktop/H5 controls offline. No app server or provider is involved."""
from pathlib import Path
import re

import pytest
from playwright.sync_api import sync_playwright


APP = Path(__file__).resolve().parents[1] / "src_skeleton" / "app"


@pytest.fixture(params=[("static", "app.js", 1440), ("mobile_static", "mobile.js", 390)])
def client_page(request):
    folder, script, width = request.param
    shell = (APP / folder / "index.html").read_text(encoding="utf-8")
    with sync_playwright() as playwright:
        # Windows development machines may have Chrome but no Playwright download.
        chromium = playwright.chromium
        installed = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        options = {"executable_path": installed} if installed.is_file() and not Path(chromium.executable_path).is_file() else {}
        browser = chromium.launch(**options, args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            page = browser.new_page(viewport={"width": width, "height": 860},
                                    has_touch=width < 500, is_mobile=width < 500)
            page.route("**/*", lambda route: route.abort())
            page.set_content(re.sub(r"<script\b[^>]*>.*?</script>", "", shell, flags=re.S | re.I))
            for file in ("asset-consent.js", "task-submission.js", "lab-quantity.js"):
                script_path = f"/{folder.replace('_', '-')}/{script}"
                assert shell.index('/static/' + file) < shell.index(f'<script src="{script_path}')
                page.add_script_tag(content=(APP / "static" / file).read_text(encoding="utf-8"))
            page.add_script_tag(content=(APP / folder / script).read_text(encoding="utf-8"))
            page.evaluate("""() => {
                window.calls = [];
                window.fetch = async (url, init) => {
                    calls.push({url, body: init.body, headers: init.headers});
                    if (url.endsWith('/jobs')) {
                        return new Response(JSON.stringify({detail: {code: 'workbench_project_planning_in_progress'}}),
                                            {status: 409});
                    }
                    const body = url.endsWith('/complete') ? {status: 'ready', id: 'a1'} :
                        {upload_url: '/fake', asset_id: 'a1'};
                    return Response.json(body);
                };
                getVeyraToken = () => '';
            }""")
            yield page, width
        finally:
            browser.close()


def test_english_controls_fit_and_language_switch_preserves_prompt(client_page):
    page, width = client_page
    mobile = width < 500
    shell = (APP / ("mobile_static" if mobile else "static") / "index.html").read_text(encoding="utf-8")
    for folder, name in re.findall(r'href="/(static|mobile-static)/([^"?]+\.css)', shell):
        page.add_style_tag(content=(APP / folder.replace("-", "_") / name).read_text(encoding="utf-8"))
    for name in ("alchemy-locale-en.js", "alchemy-locale.js"):
        page.add_script_tag(content=(APP / "static" / name).read_text(encoding="utf-8"))
    page.evaluate("""mobile => {
        const prompt = mobile ? document.querySelector("#mobileV3PromptInput") : els.v3PromptInput;
        prompt.value = "保留原文，做一张竖版 9:16 海报";
        if (mobile) {
            document.body.classList.add("h5-simplified");
            document.querySelector("#v3Tab").hidden = false;
            document.body.dataset.activeModule = "v3";
            const grid = document.querySelector(".v3-mobile-template-grid");
            grid.innerHTML = ["General", "E-commerce", "Photography", "Social media",
                "Customer engagement", "Brand IP"].map(name =>
                '<button class="lab-module-card v3-mobile-template-card"><span>' +
                name + ' template</span><strong>Coming soon</strong></button>').join("");
        }
    }""", mobile)
    selector = page.locator("header [data-alchemy-language]")
    selector.select_option("en")
    assert page.locator("html").get_attribute("lang") == "en"
    assert "AI image creation" in page.locator(".brand-wordmark").inner_text()
    if not mobile:
        # The offline shell skips authenticated routing. Use the Lab panel
        # state required by the real dropdown positioning handler.
        page.evaluate("""() => {
            for (const panel of document.querySelectorAll("[data-panel]")) {
                panel.classList.toggle("active", panel.dataset.panel === "lab");
                panel.hidden = panel.dataset.panel !== "lab";
            }
            document.body.dataset.activeModule = "lab";
            document.querySelector("#rareStyleExplorerPanel").hidden = false;
        }""")
    for size in ((320, 375, 390, 440, 535, 536, 768) if mobile else (900, 1024, 1180, 1181, 1280, 1440)):
        page.set_viewport_size({"width": size, "height": 860})
        issues = page.evaluate("""mobile => {
            const errors = [];
            const header = document.querySelector("header");
            const targets = [...header.querySelectorAll(".brand-wordmark, .surface-switch-link, .alchemy-language, .tab")]
                .filter(el => el.offsetWidth && el.offsetHeight);
            const rects = targets.map(el => el.getBoundingClientRect());
            for (const [i, a] of rects.entries()) {
                if (a.left < -1 || a.right > innerWidth + 1) errors.push(targets[i].innerText);
                for (const b of rects.slice(i+1)) {
                    if (Math.min(a.right,b.right) - Math.max(a.left,b.left) > 1 &&
                        Math.min(a.bottom,b.bottom) - Math.max(a.top,b.top) > 1)
                        errors.push("overlap " + targets[i].innerText);
                }
            }
            const labels = [...header.querySelectorAll(".brand-wordmark p"), ...targets];
            if (mobile) {
                const grid = document.querySelector(".v3-mobile-template-grid");
                if (!grid.offsetWidth || grid.scrollWidth > grid.clientWidth + 1) errors.push("template grid");
                labels.push(...grid.querySelectorAll("span, strong"));
            } else {
                setLabNavOpen(true);
                const menu = document.querySelector(".lab-nav-dropdown").getBoundingClientRect();
                const btn = document.querySelector("#headerAccountBtn").getBoundingClientRect();
                if (!menu.width) errors.push("Lab menu did not open");
                if (menu.left < btn.right && menu.right > btn.left &&
                    menu.top < btn.bottom && menu.bottom > btn.top) errors.push("Lab covers Account");
                setLabNavOpen(false);
                const aspect = document.querySelector(".lab-aspect-segmented");
                if (!aspect.offsetWidth) errors.push("Lab controls not visible");
                labels.push(...document.querySelectorAll(".lab-control-row, .lab-control-row .field > span, .lab-aspect-segmented .segment"));
            }
            return errors.concat(labels.filter(el => el.clientWidth && el.scrollWidth > el.clientWidth + 2)
                                  .map(el => "overflow " + el.innerText));
        }""", mobile)
        assert not issues, (size, issues)
    selector.select_option("zh-CN")
    assert page.locator("html").get_attribute("lang") == "zh-CN"
    assert page.evaluate("mobile => (mobile ? document.querySelector('#mobileV3PromptInput') : els.v3PromptInput).value",
                         mobile) == "保留原文，做一张竖版 9:16 海报"


def test_english_v2_gallery_captions_scroll_inside_fixed_cards_and_keep_choice_reachable(client_page):
    page, width = client_page
    mobile = width < 500
    shell = (APP / ("mobile_static" if mobile else "static") / "index.html").read_text(encoding="utf-8")
    for folder, name in re.findall(r'href="/(static|mobile-static)/([^"?]+\.css)', shell):
        page.add_style_tag(content=(APP / folder.replace("-", "_") / name).read_text(encoding="utf-8"))
    page.add_script_tag(content=(APP / "static/v2-structured-library.js").read_text(encoding="utf-8"))
    page.evaluate("""() => {
        const gallery = document.createElement("div");
        gallery.className = "v2-gallery-grid";
        document.body.replaceChildren(gallery);
        for (const [title, selected] of [
            ["Editorial Osaka Silver Street Photography", false],
            ["Fluorescent Foam Packaging with Soft Shadows", true],
            ["ExtraLongUnbrokenProductNameForAGalleryPreview", false],
            ["Night sky", false],
            ["Long gallery title 超长案例名称 ".repeat(12).trim(), true],
        ]) {
            const choice = document.createElement("button");
            syncV2GalleryChoice(choice, title, selected);
            choice.firstElementChild.textContent = selected ? "Selected" : "Use";
            gallery.append(makeV2GalleryCard(document.createElement("button"), title, choice));
        }
    }""")
    # A desktop sidebar can be as narrow as a phone gallery.
    for viewport, panel in ([(320, 288), (390, 358)] if mobile else [(1024, 460), (1440, 620)]):
        page.set_viewport_size({"width": viewport, "height": 860})
        issues = page.evaluate("""panel => {
            const grid = document.querySelector(".v2-gallery-grid");
            grid.style.width = panel + "px";
            document.documentElement.lang = "zh-CN";
            const cards = [...grid.children];
            const issues = [];
            const initial = cards.map(card => card.getBoundingClientRect());
            // Both languages now use fixed rows. A long caption must scroll
            // to its final character without moving the card or the button.
            for (const lang of ["en", "zh-CN"]) {
                document.documentElement.lang = lang;
                for (const [i, card] of cards.entries()) {
                    const title = card.querySelector(".v2-gallery-title");
                    const choice = card.querySelector(".v2-gallery-select");
                    const t = title.getBoundingClientRect(), b = choice.getBoundingClientRect();
                    const c = card.getBoundingClientRect();
                    if (c.width !== initial[i].width || c.height !== initial[i].height ||
                        card.scrollWidth > card.clientWidth + 1) issues.push("size " + lang + i);
                    if (b.height < 44 || b.bottom > c.bottom + 1 || b.right > c.right + 1 ||
                        b.top < t.bottom - 1) issues.push("choice " + lang + i);
                    if (c.width < 190 && t.width < c.width - 22) issues.push("narrow title " + lang + i);
                    if (title.scrollWidth > title.clientWidth + 1) issues.push("horizontal " + lang + i);
                    if (title.scrollHeight > title.clientHeight + 1) {
                        if (!["auto", "scroll"].includes(getComputedStyle(title).overflowY))
                            issues.push("cannot scroll " + lang + i);
                        title.scrollTop = title.scrollHeight;
                        const last = document.createRange();
                        last.selectNodeContents(title);
                        last.setStart(title.firstChild, title.firstChild.length - 1);
                        const end = last.getBoundingClientRect();
                        if (!title.scrollTop || !end.width || end.bottom > t.bottom + 1 || end.top < t.top - 1)
                            issues.push("clipped " + lang + i);
                        if (choice.getBoundingClientRect().top !== b.top || card.getBoundingClientRect().height !== c.height)
                            issues.push("moved " + lang + i);
                        title.scrollTop = 0;
                    } else if (i === cards.length - 1) issues.push("long caption truncated " + lang);
                }
            }
            return issues;
        }""", panel)
        assert not issues, (viewport, issues)


def test_v3_auto_does_not_turn_single_canvas_into_format_set(client_page):
    page, width = client_page
    modes = page.evaluate("""mobile => {
        const state = mobile ? mobileV3State : v3State;
        const input = mobile ? document.querySelector("#mobileV3PromptInput") : els.v3PromptInput;
        const payload = mobile ? buildMobileV3JobPayload : buildV3JobPayload;
        Object.assign(state, {currentProject: {project_id: "p", primary_template_id: "general_template"},
            templateCatalogStatus: "ready", templates: [{template_id:"general_template", project_can_create_jobs:true}],
            selectedTemplate: "general_template", selectedScenario: "general_creative",
            generationCount: 1, selectedMode: "auto", selectedVariationMode: "auto"});
        const run = (text, size = "") => {
            input.value = text;
            state.selectedSize = size;
            const {metadata: m} = payload([]);
            return [m.effective_variation_mode, m.requested_image_size || "", m.requested_image_count];
        };
        const results = [run("竖版 9:16 旅行摄影，天空留白", "1152x2048"),
            run("3:4 海报"), run("An illustration of a tree"), run("City skyline", "2048x1152"),
            run("Adapt this image to a vertical format and crop")];
        state.generationCount = 3;
        results.push(run("适配横版、竖版、方图"));
        results.push(run("同一灯塔三张不同角度的竖版海报，每张都用 9:16，天空留白", "1152x2048"));
        results.push(run("Create three posters in these formats: 9:16, 1:1, 16:9"));
        state.generationCount = 2;
        results.push(run("两张海报，每张都要 1024×1024 像素"));
        results.push(run("Two vertical posters, each in 9:16 format"));
        results.push(run("Two distinct square landscape illustrations of the same alpine lake.", "1024x1024"));
        results.push(run("Two square portraits with a horizontal line behind them."));
        results.push(run("参考横版照片，两张都做竖版人像。", "1152x2048"));
        results.push(run("画两张方形风景插画，画面中有一块横版招牌。"));
        results.push(run("A portrait and a landscape painting on a wall, both images in square format."));
        results.push(run("Create one landscape and one portrait version.", "1024x1024"));
        results.push(run("两张分别做横版和竖版。"));
        results.push(run("Create two square illustrations: a portrait and a landscape."));
        results.push(run("Draw vertical and horizontal lines on the wall."));
        results.push(run("画面背景展示横版和竖版的招牌。"));
        results.push(run("Create both square and landscape formats."));
        results.push(run("参考原图 4:3，分别输出 16:9 和 9:16。"));
        results.push(run("Using the 16:9 reference, create one square and one portrait version."));
        results.push(run("参考 16:9 原图，全部输出 1:1。"));
        results.push(run("Do not generate portrait and landscape versions. Keep both images square."));
        results.push(run("不要多画幅适配。两张图都要正方形。"));
        results.push(run("Show a vertical poster on the wall. Keep both images square."));
        results.push(run("Adapt this square poster to multiple formats."));
        results.push(run("将方形海报做多尺寸适配。"));
        results.push(run("第一张做竖版，第二张做横版。"));
        results.push(run("First image landscape, second image square."));
        return results;
    }""", width < 500)
    assert modes == [
        ["delivery_suite", "1152x2048", 1], ["delivery_suite", "", 1], ["delivery_suite", "", 1],
        ["delivery_suite", "2048x1152", 1], ["format_layout_adaptation", "", 1],
        ["format_layout_adaptation", "", 3],
        ["selection_candidates", "1152x2048", 3], ["format_layout_adaptation", "", 3],
        ["selection_candidates", "", 2], ["selection_candidates", "", 2],
        ["selection_candidates", "1024x1024", 2], ["selection_candidates", "", 2],
        ["selection_candidates", "1152x2048", 2], ["selection_candidates", "", 2],
        ["selection_candidates", "", 2], ["format_layout_adaptation", "1024x1024", 2],
        ["format_layout_adaptation", "", 2],
        ["selection_candidates", "", 2], ["selection_candidates", "", 2],
        ["selection_candidates", "", 2], ["format_layout_adaptation", "", 2],
        ["format_layout_adaptation", "", 2], ["format_layout_adaptation", "", 2],
        ["selection_candidates", "", 2], ["selection_candidates", "", 2],
        ["selection_candidates", "", 2], ["selection_candidates", "", 2],
        ["format_layout_adaptation", "", 2], ["format_layout_adaptation", "", 2],
        ["format_layout_adaptation", "", 2], ["format_layout_adaptation", "", 2],
    ]


def test_orientation_preset_is_not_a_pixel_request(client_page):
    page, _ = client_page
    body = page.evaluate("""async () => {
        state.sessionId = 'fixture';
        state.imageProviderReady = true;
        state.selectedSize = '1024x1024';
        els.promptInput.value = 'Blue lamp';
        els.generateBtn.disabled = false;
        ensureSession = flushProviderSettingsSync = syncProviderSettings = async () => {};
        await generateImage({progressTarget: 'simple-v1'});
        return JSON.parse(calls.find(c => c.url.endsWith('/v1/image/jobs')).body);
    }""")
    assert body["size"] == "1024x1024" and body["size_mode"] == "aspect"


def test_reference_permissions_and_revision_controls(client_page):
    page, _ = client_page
    decisions = iter([False, True, False, True, False])
    notices = []

    def respond(dialog):
        notices.append(dialog.message)
        if next(decisions):
            dialog.accept()
        else:
            dialog.dismiss()

    page.on("dialog", respond)
    file = dict(name="fixture.png", mimeType="image/png", buffer=b"no real image")
    page.set_input_files("#assetInput", file)
    page.evaluate("handleAsset()")
    assert page.evaluate("calls.length") == 0
    page.set_input_files("#assetInput", file)
    page.evaluate("handleAsset()")
    assert page.evaluate("JSON.parse(calls[0].body).consent") == {
        "user_confirmed_rights": True, "portrait_identity_allowed": False, "logo_or_trademark_allowed": False,
    }
    page.evaluate("setAdvancedAssetRoles(['portrait_identity'])")
    assert page.evaluate("() => {try { imageAssetPayload(); return false; } catch(e) {return /授权/.test(e.message);} }")
    consent = page.evaluate("imageAssetPayload().asset_intents[0].consent")
    assert consent["portrait_identity_allowed"] and not consent["logo_or_trademark_allowed"]
    page.set_input_files("#labReferenceInput", file)
    page.evaluate("""() => {
        document.documentElement.lang = 'en';
        labState.referenceRole = 'logo_reference';
        return handleLabReferenceFiles({target: els.labReferenceInput});
    }""")
    assert len(notices) == 5 and "trademark" in notices[-1]
    assert not page.evaluate("calls.some(call => call.url.includes('/api/lab/'))")
    assert page.evaluate("""() => {
        state.currentJob = {id:'j'}; state.selectedOutputId = 'out';
        els.revisionInput.value = ' '; toggleBusy(false);
        const disabled = els.reviseBtn.disabled;
        els.revisionInput.value = 'change color'; updateRevisionState();
        return disabled && !els.reviseBtn.disabled;
    }""")


def test_lab_button_and_v3_busy_project(client_page):
    page, width = client_page
    assert page.evaluate("""() => {
        els.labIdeaInput.value = 'offline test';
        Object.assign(labState, {targetCount: 2, imagesPerStyle: 1, selectedStyleIds: ['A','B','C']});
        updateLabCountLabel('styles');
        const blocked = els.labGenerateBtn.disabled;
        setLabBusy(true); setLabBusy(false);
        const stillBlocked = els.labGenerateBtn.disabled;
        labState.targetCount = 4;
        updateLabCountLabel();
        return blocked && stillBlocked && !els.labGenerateBtn.disabled && els.labImageCountLabel.textContent.includes('C ×1');
    }""")
    result = page.evaluate("""async mobile => {
        const model = mobile ? mobileV3State : v3State;
        model.currentProject = {project_id:'p1', primary_template_id:'general_template'};
        model.files = [new File(['fixture'], 'draft.png')];
        const upload = async () => [{asset_id:'a1'}];
        const draft = () => ({metadata:{}, auto_generate:{}, user_input:'draft'});
        if (mobile) {
            uploadMobileV3Files = upload;
            buildMobileV3JobPayload = draft;
            await generateMobileV3Job();
        } else {
            uploadV3Files = upload;
            buildV3JobPayload = draft;
            await createV3Job();
        }
        return {files: model.files.length, loading: !!(model.loading || model.busy), count: calls.length,
                key: calls[0]?.headers?.['Idempotency-Key'],
                notice: (mobile ? document.querySelector('#mobileV3Notice') : els.v3NoticeBar).textContent};
    }""", width < 500)
    assert result["files"] == 1 and not result["loading"], result
    assert result["count"] == 1 and result["key"] and "草稿" in result["notice"], result


@pytest.mark.parametrize("product", ["v1", "v3"])
def test_lost_receipt_reopens_only_the_original_job(client_page, product):
    page, width = client_page
    probe = page.evaluate("""async ([mobile, product]) => {
        const v3 = product === "v3";
        const model = mobile ? mobileV3State : v3State;
        model.currentProject = {project_id:"p1", primary_template_id:"general_template"};
        const button = v3 ? (mobile ? "mobileV3GenerateBtn" : "v3CreateJobBtn") : "generateBtn";
        const storage = new Map();
        Object.defineProperty(window, "localStorage", {value:{
            setItem:(k,v)=>storage.set(k,v), getItem:k=>storage.get(k), removeItem:k=>storage.delete(k)
        }, configurable:true});
        getVeyraToken = () => "fixture";
        AlchemyReceipts.bind(17, getVeyraToken);
        let posts = 0;
        const keys = [];
        const reads = [];
        window.fetch = async (url, init) => {
            if (init.method === "POST") {
                posts++;
                keys.push(v3 ? init.headers["Idempotency-Key"] : JSON.parse(init.body).idempotency_key);
                throw new TypeError("lost receipt");
            }
            reads.push(url);
            if (url.includes("submissions/")) return Response.json(v3 ?
                {project_id:"p1",operation_id:"op",job_id:"exact"} : {session_id:"old",job_id:"exact"});
            if (url.includes("read_only=true")) return Response.json(v3 ?
                {metadata:{project_id:"p1"},job_id:"exact",status:"failed"} :
                {session_id:"old",id:"exact",status:"failed",outputs:[]});
            return Response.json({outputs:[]});
        };
        const send = () => request(v3 ? "/api/v3/creative-agent/projects/p1/jobs" : "/v1/image/jobs",
            {taskSubmission:product, method:"POST", body:{session_id:"old",prompt:"private"}}).catch(e => e.pendingReceipt);
        const guarded = await send();
        AlchemyReceipts.bind("", getVeyraToken);
        state.sessionId = "new";
        AlchemyReceipts.bind(17, getVeyraToken);
        await send();
        const panel = document.getElementById(button + "Original");
        if (!panel) return {missing:true, posts, guarded};
        const promptExcluded = !panel.textContent.includes("private") && !JSON.stringify([...storage]).includes("private");
        await panel.querySelector("button").onclick();
        return {guarded, posts, keys, reads, promptExcluded, cleared:!document.getElementById(button + "Original"),
                job:v3 ? model.currentJob?.job_id : state.currentJob?.id};
    }""", [width < 500, product])
    assert probe.get("guarded") and probe["posts"] == 2 and probe.get("cleared"), probe
    assert probe["keys"][0] == probe["keys"][1] and probe["job"] == "exact" and probe["promptExcluded"]
    assert probe["reads"][0].endswith("/" + probe["keys"][0]) and probe["reads"][1].endswith("/exact?read_only=true")
