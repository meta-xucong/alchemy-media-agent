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
