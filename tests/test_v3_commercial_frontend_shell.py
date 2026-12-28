import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

import pytest
from fastapi.testclient import TestClient

from alchemy_creative_agent_3_0.app.project_mode.store import InMemoryProjectStore, PersistentProjectStore
from alchemy_creative_agent_3_0.app.product_api import V3GeneratedOutputStore, V3UploadedAssetStore
from alchemy_creative_agent_3_0.app.product_api.contracts import (
    CreateCreativeJobRequest,
    GenerateContinuation,
    ProductJobStatusValue,
)
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.product_api.service import (
    InMemoryProductJobStore,
    PersistentProductJobStore,
    ProductJobRecord,
)
from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
from alchemy_creative_agent_3_0.app.project_mode.ecommerce_view_activation import (
    DisabledEcommerceViewActivationIssuer,
)
from alchemy_creative_agent_3_0.app.project_mode.service import Doc281GeneralSourceRegistry
from alchemy_creative_agent_3_0.app.project_mode import service as project_mode_service
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import (
    EcommerceRemoteBrainTestProvider,
    ecommerce_test_service,
)
from app import main as app_main
from app.main import app


def _shell_asset_version(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def test_codex_workbench_and_installer_point_at_current_assets():
    client = TestClient(app)
    workbench = client.get("/codex-workbench")
    assert workbench.status_code == 200
    policy = {
        name: sources
        for directive in workbench.headers["content-security-policy"].split(";")
        if directive.strip()
        for name, *sources in [directive.split()]
    }
    assert policy["img-src"] == ["'self'", "blob:"]
    assert policy.get("script-src", policy["default-src"]) == ["'self'"]
    css_version = _shell_asset_version(app_main.STATIC_DIR / "codex-workbench.css")
    assert f"/static/codex-workbench.css?v={css_version}" in workbench.text
    for asset in ("alchemy-locale.css", "alchemy-locale-en.js"):
        assert f"/static/{asset}?v={_shell_asset_version(app_main.STATIC_DIR / asset)}" in workbench.text
    assert "/static/codex-workbench.mjs" in workbench.text
    quantity_version = _shell_asset_version(app_main.STATIC_DIR / "lab-quantity.js")
    quantity_url = f"/static/lab-quantity.js?v={quantity_version}"
    for shell, consumer in ((workbench, "/static/codex-workbench.mjs"), (
        client.get("/?desktop=1"), "/static/app.js",
    ), (client.get("/h5"), "/mobile-static/mobile.js")):
        # Preload hints can mention app.js before its dependencies execute.
        scripts = re.findall(r'<script\b[^>]*\bsrc="([^"]+)"', shell.text)
        paths = [url.partition("?")[0] for url in scripts]
        assert scripts.index(quantity_url) < paths.index(consumer)
        assert paths.index("/static/alchemy-locale-en.js") < paths.index("/static/alchemy-locale.js")
    for filename in ("codex-workbench.mjs", "codex-workbench-state.mjs", "lab-quantity.js"):
        response = client.get(f"/static/{filename}")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
    installer = client.get("/mcp-download")
    assert installer.status_code == 200
    zip_version = _shell_asset_version(app_main.STATIC_DIR / "downloads" / "alchemy-api-mcp-v1.zip")
    guide_version = _shell_asset_version(app_main.STATIC_DIR / "downloads" / "ALCHEMY_MCP_INSTALL.md")
    assert f"/static/downloads/alchemy-api-mcp-v1.zip?v={zip_version}" in installer.text
    assert f"/mcp-download/guide.md?v={guide_version}" in installer.text
    assert 'href="/codex-workbench"' in installer.text


def test_public_alchemy_download_starts_local_mcp_without_repo_checkout(tmp_path):
    client = TestClient(app)
    guide = client.get("/mcp-download/guide.md")
    bundle = client.get("/static/downloads/alchemy-api-mcp-v1.zip")
    assert guide.status_code == bundle.status_code == 200
    assert guide.headers["content-type"].startswith("text/plain")
    assert bundle.headers["content-type"] in {"application/zip", "application/x-zip-compressed"}
    assert "[mcp_servers.alchemy_api]" in guide.text
    assert "alchemy_list_capabilities" in guide.text
    install_dir = tmp_path / "Alchemy MCP"
    with zipfile.ZipFile(BytesIO(bundle.content)) as archive:
        assert archive.read("README.md").decode("utf-8").splitlines() == guide.text.splitlines()
        english = client.get("/mcp-download/guide.md?lang=en")
        assert english.status_code == 200
        assert archive.read("README.en.md").decode("utf-8").splitlines() == english.text.splitlines()
        for text in (guide.text, english.text):
            for term in ("asset_intents", "style_only", "reference_assets", "selection_id", "alchemy_lab_get_session", "9:16"):
                assert term in text
        archive.extractall(install_dir)

    # Web cache revisions may change independently of the desktop adapter.
    assets = install_dir / "alchemy_api_mcp" / "workbench_assets"
    template = assets / "codex-workbench.html"
    template.write_text(re.sub(r'\?v=[^"]+', '?v=next-build', template.read_text(encoding="utf-8")), encoding="utf-8")
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "ui://alchemy/workbench.html"}},
    ]
    process = subprocess.run(
        [sys.executable, "-m", "alchemy_api_mcp.server"],
        cwd=install_dir,
        input="\n".join(map(json.dumps, messages)) + "\n",
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
        timeout=10,
    )
    responses = {message["id"]: message for message in map(json.loads, process.stdout.splitlines())}
    assert responses[1]["result"]["serverInfo"]["name"]
    panel = responses[3]["result"]["contents"][0]["text"]
    assert not re.findall(r'<(?:script|link)\b[^>]*\b(?:src|href)=', panel)
    for name in ("alchemy-locale.css", "alchemy-locale-en.js", "alchemy-locale.js"):
        assert panel.count((assets / name).read_text(encoding="utf-8")) == 1
    version = responses[1]["result"]["serverInfo"]["version"]
    assert version == "1.1.14"
    assert f"Alchemy API MCP {version}" in client.get("/mcp-download").text
    for text in (guide.text, english.text):
        assert re.findall(r"alchemy-api-mcp-v1\.zip[^)]*", text) == [f"alchemy-api-mcp-v1.zip?v={version}"] * 2
    tools = {tool["name"]: tool["inputSchema"]["properties"] for tool in responses[2]["result"]["tools"]}
    assert "alchemy_list_capabilities" in tools
    assert tools["alchemy_get_balance"] == {}
    assert "assets" in tools["alchemy_v2_create_creative_run"]
    assert tools["alchemy_v2_search_cases"]["library"]["enum"] == ["evolink", "structured", "all"]
    assert "asset_intents" in tools["alchemy_v1_create_image_job"]
    assert "selection_id" in tools["alchemy_lab_get_session"]
    assert "asset_id" in tools["alchemy_lab_create_session"]["reference_assets"]["items"]["properties"]
    assert "3:4" in tools["alchemy_generate_workbench"]["selection"]["properties"]["parameters"]["properties"]["aspect_ratio"]["enum"]


@pytest.mark.parametrize("shell", ["/?desktop=1", "/h5", "/api-access", "/admin/billing", "/mcp-download"])
def test_web_shells_use_shared_versioned_appearance(shell):
    client = TestClient(app)
    response = client.get(shell)
    assert response.status_code == 200
    assert 'class="alchemy-web"' in response.text
    assert "data-alchemy-appearance" in response.text
    for filename in ("alchemy-appearance.css", "alchemy-appearance.js"):
        version = _shell_asset_version(app_main.STATIC_DIR / filename)
        url = f"/static/{filename}?v={version}"
        assert url in response.text
        asset = client.get(url)
        assert asset.status_code == 200
        assert asset.content == (app_main.STATIC_DIR / filename).read_bytes()


def test_web_and_public_workbench_serve_the_orbit_styles():
    client = TestClient(app)
    for stylesheet in ("alchemy-appearance.css", "codex-workbench.css"):
        response = client.get(f"/static/{stylesheet}")
        assert response.status_code == 200
        assert "radial-gradient(ellipse var(--orbit-x) var(--orbit-y)" in response.text
        assert "radial-gradient(circle 3.5px" in response.text


def _png_base64(width: int = 320, height: int = 280) -> str:
    from PIL import Image

    image = Image.new("RGB", (width, height), color=(220, 224, 230))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _create_ready_v3_upload(client: TestClient, *, role: str = "product_reference", filename: str = "reference.png") -> str:
    created_upload = client.post(
        "/api/v3/creative-agent/uploads",
        json={"filename": filename, "mime_type": "image/png", "size_bytes": 1024, "role": role},
    )
    assert created_upload.status_code == 200
    upload_payload = created_upload.json()
    stored_upload = client.put(
        upload_payload["upload_url"],
        json={"content_base64": _png_base64(), "mime_type": "image/png"},
    )
    assert stored_upload.status_code == 200
    ready_upload = client.post(f"/api/v3/creative-agent/uploads/{upload_payload['asset_id']}/complete")
    assert ready_upload.status_code == 200
    assert ready_upload.json()["status"] == "ready"
    return upload_payload["asset_id"]


def _install_isolated_v3_handlers(
    tmp_path,
    monkeypatch,
    *,
    brain_provider: EcommerceRemoteBrainTestProvider | None = None,
) -> V3ProductRouteHandlers:
    monkeypatch.setattr(
        project_mode_service,
        "doc281_general_source_registry_from_environment",
        lambda: Doc281GeneralSourceRegistry(),
    )
    brain = brain_provider if brain_provider is not None else EcommerceRemoteBrainTestProvider()
    service = ecommerce_test_service(
        brain_provider=brain,
        asset_store=V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads"),
        job_store=InMemoryProductJobStore(),
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    handlers = V3ProductRouteHandlers(
        service=service,
        project_store=InMemoryProjectStore(),
        ecommerce_view_activation_issuer=DisabledEcommerceViewActivationIssuer(),
    )
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    return handlers


def test_v3_commercial_shell_is_in_desktop_product_navigation() -> None:
    client = TestClient(app)

    index = client.get("/")
    assert index.status_code == 200
    assert 'data-tab="v3"' in index.text
    assert "生图 V3.0 creative OS" in index.text
    assert index.text.find('data-tab="v3"') < index.text.find('data-tab="lab"')
    assert 'id="v3Tab"' in index.text
    assert 'id="v3HomeView"' in index.text
    assert 'id="v3WorkspaceView" class="v3-workspace-view" hidden' in index.text
    assert 'id="v3TemplateChooser"' in index.text
    assert 'id="v3SelectedBrandMemoryBar"' in index.text
    assert 'id="v3NewProjectGoalInput"' in index.text
    assert 'id="v3NewProjectGoalHint" class="v3-field-hint"' in index.text
    assert 'id="v3ProjectList"' not in index.text
    assert 'id="v3ProjectDetailPanel"' in index.text
    assert 'id="v3ProjectArchiveBtn"' not in index.text
    assert 'id="v3ProjectDeleteBtn"' in index.text
    assert "管理项目" not in index.text
    assert 'id="v3ProjectSnapshot"' in index.text
    assert 'id="v3PersistentDisplayRegion"' in index.text
    assert index.text.count('id="v3PersistentDisplayRegion"') == 1
    desktop_styles_version = _shell_asset_version(app_main.STATIC_DIR / "styles.css")
    desktop_app_version = _shell_asset_version(app_main.STATIC_DIR / "app.js")
    assert f"/static/styles.css?v={desktop_styles_version}" in index.text
    assert f"/static/app.js?v={desktop_app_version}" in index.text
    assert "__STATIC_STYLES_VERSION__" not in index.text
    assert "__STATIC_APP_VERSION__" not in index.text
    assert 'id="v3ProjectOutputBoard"' in index.text
    assert 'id="v3UsefulReferenceBoard"' in index.text
    assert 'id="v3ProjectWorkflow"' in index.text
    assert 'id="v3StepCards"' in index.text
    assert 'id="v3ProjectSubpage" class="panel flow-section v3-project-subpage" aria-label="项目功能子页面" hidden' in index.text
    assert 'id="v3SubpageTitle"' in index.text
    assert 'id="v3SubpageIntro"' in index.text
    assert 'id="v3SubpageBody"' in index.text
    assert 'id="v3CloseSubpageBtn"' in index.text
    assert 'id="v3ProjectNextActions"' in index.text
    assert 'id="v3WorkflowArtifacts"' in index.text
    assert 'id="v3BrandMemoryPanel"' in index.text
    assert 'id="v3BrandMemoryModal"' in index.text
    assert 'id="v3BrandMemoryForm"' in index.text
    assert 'id="v3TemplateGrid"' not in index.text
    assert "V3 项目工作台" in index.text
    assert "选择模板，写下项目目标" in index.text
    assert 'id="v3ProjectTitle"' in index.text
    assert "继续生成图片" in index.text
    assert "最近项目" in index.text
    assert "点击封面查看项目图片" in index.text
    assert "项目产物与记录" in index.text
    assert "返回项目主页" in index.text
    assert "上传商品图，一键生成套图" not in index.text
    assert "返回 V3 首页" in index.text
    assert 'id="v3BackHomeBtn" class="button compact ghost" href="/creative-agent-v3?home=1" data-v3-route-link' in index.text
    assert "生成一组图片" in index.text
    assert 'id="v3CountInput"' in index.text
    assert 'id="v3CountValue"' not in index.text
    assert 'data-v3-size="1024x1536"' in index.text
    assert 'data-v3-size="1536x1024"' in index.text
    assert "继续生成" in index.text
    assert "v3ClosureList" in index.text
    assert "v3WarningList" in index.text
    assert "v3VariationModeRow" in index.text
    assert 'data-v3-variation-mode="auto"' in index.text
    assert 'data-v3-variation-mode="selection_candidates"' in index.text
    assert 'data-v3-variation-mode="delivery_suite"' in index.text
    assert 'data-v3-variation-mode="creative_exploration"' in index.text
    assert 'data-v3-variation-mode="format_layout_adaptation"' in index.text
    assert "相似备选模式" in index.text
    assert "套图扩展模式" in index.text
    assert "创意探索模式" in index.text
    assert "尺寸/版式适配模式" in index.text
    assert "图片用途（可选）" not in index.text
    assert "v3EcommercePresetRow" not in index.text
    assert "v3PhotographyPresetRow" in index.text
    assert "v3EcommerceAdvanced" in index.text
    assert "v3EcommerceFields" in index.text
    # E17/Doc132 retire executable fixed E-Commerce preset defaults from new
    # browser flows. Historical IDs remain read compatibility only and must
    # not be projected as a current static suite choice.
    assert "one_click_product_set" not in index.text
    assert 'data-v3-preset="single_hero" data-v3-preset-scope="photography"' in index.text
    assert 'data-v3-preset="reference_reshoot" data-v3-preset-scope="photography"' in index.text
    assert 'data-v3-preset="professional_set" data-v3-preset-scope="photography"' in index.text
    assert 'id="v3ProgressPanel"' in index.text
    assert 'id="v3ProgressFill"' in index.text
    assert 'id="v3ProjectHistoryModal"' in index.text
    assert 'id="v3ProjectHistoryGrid"' in index.text
    assert 'id="v3ProjectHistoryOpenProjectBtn"' in index.text
    assert "V3 生图制作进度" in index.text
    assert "这次 V3 帮你完成了" not in index.text
    assert "生成后的图片会显示在这里" in index.text
    assert "V3 理解结果" not in index.text
    assert "Truth:" not in index.text
    assert "Selling point:" not in index.text

    v3_section = index.text[index.text.find('id="v3Tab"') : index.text.find('id="sampleGuideModal"')]
    assert "Provider" not in v3_section
    assert "Seed" not in v3_section
    assert "ControlNet" not in v3_section
    assert "ComfyUI" not in v3_section
    assert "IP-Adapter" not in v3_section

    v3_page = client.get("/creative-agent-v3/ecommerce")
    assert v3_page.status_code == 200
    assert v3_page.headers["cache-control"] == "no-store"
    assert 'id="v3Tab"' in v3_page.text

    h5 = client.get("/h5")
    assert h5.status_code == 200
    mobile_styles_version = _shell_asset_version(app_main.MOBILE_STATIC_DIR / "mobile.css")
    mobile_app_version = _shell_asset_version(app_main.MOBILE_STATIC_DIR / "mobile.js")
    assert f"/mobile-static/mobile.css?v={mobile_styles_version}" in h5.text
    assert f"/mobile-static/mobile.js?v={mobile_app_version}" in h5.text
    assert "__MOBILE_STYLES_VERSION__" not in h5.text
    assert "__MOBILE_APP_VERSION__" not in h5.text
    assert 'href="/creative-agent-v3"' not in h5.text
    assert 'data-tab="v3"' in h5.text
    assert 'id="mobileV3DeleteProjectBtn"' in h5.text
    assert 'id="v3Tab"' in h5.text
    assert 'id="mobileV3GoalInput"' in h5.text
    assert 'id="mobileV3ProjectGrid"' in h5.text
    assert 'id="mobileV3GenerateBtn"' in h5.text
    assert 'id="mobileV3ReferenceInput"' in h5.text
    assert 'class="v3-mobile-upload-list is-empty"' in h5.text
    assert 'id="mobileV3ShowFullPromptBtn"' in h5.text
    assert 'id="mobileV3FullPromptDialog"' in h5.text
    assert 'data-mobile-open="v3-compose"' in h5.text
    assert 'data-mobile-v3-mode="auto"' in h5.text
    assert 'data-mobile-v3-size="1024x1536"' in h5.text
    assert "v3-link-tab" in h5.text
    assert "V3 creative OS" in h5.text
    assert h5.text.find("v3-link-tab") < h5.text.find("lab-tab")

    billing = client.get("/admin/billing")
    billing_admin_version = _shell_asset_version(app_main.STATIC_DIR / "billing-admin.js")
    assert billing.status_code == 200
    assert f"/static/styles.css?v={desktop_styles_version}" in billing.text
    assert f"/static/billing-admin.js?v={billing_admin_version}" in billing.text
    assert "__STATIC_BILLING_ADMIN_VERSION__" not in billing.text


def test_h5_shell_versions_only_assets_referenced_by_the_page(monkeypatch) -> None:
    computed = []
    version_marker = "a" * 16

    def version(path):
        computed.append(path.name)
        return version_marker

    monkeypatch.setattr(app_main, "_shell_asset_version", version)
    response = TestClient(app).get("/h5?ticket=fixture")

    assert response.status_code == 200
    linked = re.findall(rf'/(?:static|mobile-static)/(?:downloads/)?([^"\s/?]+)\?v={version_marker}"', response.text)
    assert linked
    # The installer constructs the versioned ZIP URL in mcp-setup.js.
    assert f'src="/static/mcp-setup.js?v={version_marker}" data-bundle-version="{version_marker}"' in response.text
    linked.append("alchemy-api-mcp-v1.zip")
    assert sorted(computed) == sorted(set(linked))


def test_v3_frontend_assets_use_v3_namespace_and_card_module_styles() -> None:
    client = TestClient(app)

    styles = client.get("/static/styles.css")
    mobile_index = client.get("/h5")
    mobile_styles = client.get("/mobile-static/mobile.css")
    script = client.get("/static/app.js")

    assert styles.status_code == 200
    assert ".v3-scenario-grid" in styles.text
    assert ".v3-scenario-card" in styles.text
    assert ".v3-home-view" in styles.text
    assert ".v3-image-history-panel" in styles.text
    assert ".v3-history-image-card" in styles.text
    assert ".v3-history-preview" in styles.text
    assert ".v3-history-project-card" in styles.text
    assert ".v3-history-project-preview" in styles.text
    assert ".v3-history-load-more-card" in styles.text
    assert "grid-template-columns: repeat(6, minmax(0, 1fr))" in styles.text
    assert ".v3-project-history-modal" in styles.text
    assert ".v3-project-history-grid" in styles.text
    assert ".v3-project-history-image-card" in styles.text
    assert "z-index: 1200" in styles.text
    assert ".v3-project-list" in styles.text
    assert ".v3-project-card" in styles.text
    assert "height: 382px" in styles.text
    assert "aspect-ratio: 1 / 1" in styles.text
    assert ".v3-project-card-top" in styles.text
    assert ".v3-project-thumb-wrap" in styles.text
    assert ".v3-project-goal-slot" in styles.text
    assert "v3-project-goal-slot" in script.text
    assert "function v3OutputStrictThumbImageUrl" in script.text
    assert "imageCandidates: [thumbUrl].filter(Boolean)" in script.text
    assert "post_generation_review" in script.text
    assert "v3PostGenerationReviewLines" in script.text
    assert "自动修复未完成；用于正式交付前请人工确认细节" in script.text
    assert "metadata?.final_delivery" in script.text
    assert "图片已经生成，但自动质量审查未通过" in script.text
    assert "v3JobHasTerminalOutcome" in script.text
    assert "v3ReviewOnlyJobImageItems" in script.text
    assert "高级查看：质量复检" in script.text
    assert "const terminalFailure = v3ProviderFailureUserMessage(created);" in script.text
    assert "上游在返回图片前阻断了本次请求" in script.text
    assert ".v3-field-title-row" in styles.text
    assert ".v3-generation-settings" in styles.text
    assert ".v3-aspect-segments" in styles.text
    assert ".v3-project-snapshot" in styles.text
    assert ".v3-project-snapshot-card" in styles.text
    assert ".v3-template-chooser" in styles.text
    assert ".v3-template-choice" in styles.text
    assert ".v3-persistent-display-region" in styles.text
    assert ".v3-card-menu" in styles.text
    assert ".v3-project-subpage" in styles.text
    assert "position: fixed" in styles.text
    assert "#v3Tab [hidden]" in styles.text
    assert ".v3-subpage-body" in styles.text
    assert ".v3-scene-panel" in styles.text
    assert "grid-template-columns: 92px minmax(140px, 0.7fr) minmax(0, 1.3fr)" in styles.text
    assert ".v3-progress-panel" in styles.text
    assert ".v3-artifact-details" in styles.text
    assert ".v3-workflow-artifacts" in styles.text
    assert ".v3-artifact-card" in styles.text
    assert ".v3-prompt-artifact" in styles.text
    assert ".v3-review-artifact ul" in styles.text
    assert ".v3-step-cards" in styles.text
    assert ".v3-step-card" in styles.text
    assert ".v3-production-entry" in styles.text
    assert ".v3-production-context" in styles.text
    assert ".v3-project-card-actions" in styles.text
    assert ".v3-intent-details" in styles.text
    assert ".v3-project-timeline" in styles.text
    assert ".v3-project-output-board" in styles.text
    assert ".v3-useful-reference-board" in styles.text
    assert ".v3-output-actions" in styles.text
    assert ".v3-process-output-details" in styles.text
    assert ".v3-process-output-grid" in styles.text
    assert '.v3-workspace-view[data-v3-opening="true"]' in styles.text
    assert ".v3-project-output-tile.selected" in styles.text
    assert ".v3-result-card.selected" in styles.text
    assert ".v3-reference-actions" in styles.text
    assert ".v3-asset-row button" in styles.text
    assert ".v3-asset-file-copy" in styles.text
    assert ".v3-project-workflow" in styles.text
    assert ".v3-project-next-actions" in styles.text
    assert ".v3-delivery-callout" in styles.text
    assert ".v3-continuation-main" in styles.text
    assert ".v3-style-memory-status" in styles.text
    assert ".v3-selected-memory-bar" in styles.text
    assert ".v3-brand-memory-panel" in styles.text
    assert ".v3-brand-memory-modal" in styles.text
    assert "z-index: 180" in styles.text
    assert 'body[data-active-module="v3"] #providerState' in styles.text
    assert 'body[data-active-module="v3"] #sessionLabel' in styles.text
    assert '.v3-workbench[data-v3-active-scenario="ecommerce"] .v3-composer-panel' in styles.text
    assert ".v3-history-list" in styles.text
    assert ".v3-history-card" in styles.text
    assert ".v3-workspace-grid" in styles.text
    assert ".v3-result-board" in styles.text
    assert ".v3-result-preview" in styles.text
    assert ".v3-preset-row[hidden]" in styles.text
    assert ".v3-variation-mode-row" in styles.text
    assert ".v3-optional-details" in styles.text
    assert "grid-template-columns: repeat(auto-fit, minmax(160px, 1fr))" in styles.text
    assert mobile_styles.status_code == 200
    mobile_app_version = _shell_asset_version(app_main.MOBILE_STATIC_DIR / "mobile.js")
    assert f"/mobile-static/mobile.js?v={mobile_app_version}" in mobile_index.text
    assert "__MOBILE_APP_VERSION__" not in mobile_index.text
    assert ".tab.v3-link-tab" in mobile_styles.text
    assert ".module-tabs .tab.v3-link-tab" in mobile_styles.text
    assert ".v3-mobile-upload-button::before" in mobile_styles.text
    assert ".v3-mobile-upload-button input" in mobile_styles.text
    assert "inset: 0" in mobile_styles.text
    assert ".v3-mobile-upload-list.is-empty" in mobile_styles.text
    assert ".v3-mobile-upload-list.empty-v2-list::before" in mobile_styles.text
    assert ".v3-mobile-loading-layer" in mobile_styles.text
    assert "position: fixed" in mobile_styles.text
    assert "rgba(246, 243, 235, 0.34)" in mobile_styles.text
    assert ".v3-mobile-full-prompt-dialog" in mobile_styles.text
    mobile_script = client.get("/mobile-static/mobile.js")
    assert mobile_script.status_code == 200
    assert "waitForMobileV3HomePreviewImages" not in mobile_script.text
    assert "markMobileV3HomePreviewStale" in mobile_script.text
    assert "limit=1000" not in mobile_script.text
    assert "mobileV3ProjectFetchLimit = mobileV3ProjectPageSize" in mobile_script.text
    assert "mobileV3ProjectPageSize = 4" in mobile_script.text
    mobile_shell_body = mobile_script.text.split("async function loadMobileV3Projects", 1)[1].split("function setMobileV3LoadingLayer", 1)[0]
    assert "`/projects?limit=${mobileV3ProjectFetchLimit}&view=summary${cursor}`" in mobile_shell_body
    assert "`/projects?limit=${mobileV3ProjectPageSize}`" not in mobile_shell_body
    assert "await mobileV3Request(`/project-outputs?limit=${mobileV3ProjectPageSize}&compact=true`)" not in mobile_shell_body
    # The request is intentionally factored into loadMobileV3HomePreviews;
    # inspect the complete script rather than only the catalog loader body.
    assert "surface=home_preview" in mobile_script.text
    assert "await waitForMobileV3FirstHomePreviewImage()" not in mobile_shell_body
    # The catalog makes cards navigable before previews settle. Slow image
    # delivery/decoding must not keep the full-screen loading mask visible.
    catalog_loaded = mobile_shell_body.index("mobileV3State.loaded = true;")
    cards_ready = mobile_shell_body.index("renderMobileV3ProjectCards();", catalog_loaded)
    loading_released = mobile_shell_body.index("setMobileV3LoadingLayer(false);", cards_ready)
    preview_request = mobile_shell_body.index("void loadMobileV3HomePreviews(previewProjectIds);", cards_ready)
    assert cards_ready < loading_released < preview_request
    mobile_preview_body = mobile_script.text.split("async function loadMobileV3HomePreviews(", 1)[1].split(
        "function resumeMobileV3HomePreviews(", 1,
    )[0]
    assert "markMobileV3HomePreviewStale(batch);" in mobile_preview_body
    assert "project-outputs?limit=${projectIds.length}&compact=true&surface=home_preview" in mobile_preview_body
    assert "project?.visible_output_count ?? project?.memory_summary?.visible_output_count" in mobile_script.text
    assert "mobileV3SummaryThumbOutputs(project)[0]" in mobile_script.text
    assert "/project-outputs?limit=24&compact=true" not in mobile_script.text
    assert "project_id=${encodeURIComponent(projectId)}" in mobile_script.text
    assert "mobileV3SummaryThumbs" in mobile_script.text
    assert "mobileV3DisplayOutputsForProject" in mobile_script.text
    assert "mobileV3ProcessOutputsForProject" in mobile_script.text
    assert "function mobileV3CanonicalFinalDelivery" in mobile_script.text
    assert "function mobileV3DedupeOutputItems" in mobile_script.text
    final_outputs_body = mobile_script.text.split("function mobileV3FinalOutputsForProject", 1)[1].split("function mobileV3ExpectedImageCountForJob", 1)[0]
    assert "return mobileV3DedupeOutputItems(outputs).filter((item) => {" in final_outputs_body
    assert 'selectionState !== "unselected"' in final_outputs_body
    assert 'selectionState !== "rejected"' in final_outputs_body
    assert "mobileV3CanonicalFinalDelivery(item)" in final_outputs_body
    assert "function mobileV3JobDeliveryWithheld" in mobile_script.text
    assert "function mobileV3RecoveryAttemptLimitForServerWatchdog" in mobile_script.text
    assert "recoveryAttemptLimit = Math.max(" in mobile_script.text
    assert "mobileV3RecoveryAttemptLimitForServerWatchdog(lastJob, attempt)" in mobile_script.text
    assert "review_blocked" in mobile_script.text
    assert "图片已经生成，但自动质量审查未通过" in mobile_script.text
    assert 'sourceType === "selected_output"' in mobile_script.text
    mobile_output_body = mobile_script.text.split("function mobileV3DisplayOutputsForProject", 1)[1].split("function mobileV3SummaryThumbs", 1)[0]
    assert "return mobileV3FinalOutputsForProject(project.project_id);" in mobile_output_body
    assert "mobileV3SummaryThumbOutputs" not in mobile_output_body
    mobile_gallery_body = mobile_script.text.split("function handleMobileV3GalleryPreviewClick", 1)[1].split("function openMobileV3OutputLightbox", 1)[0]
    assert "mobileV3SummaryThumbOutputs" not in mobile_gallery_body
    assert "generateMobileV3Job" in mobile_script.text
    assert "data-mobile-v3-mode" in mobile_script.text
    assert "data-mobile-v3-size" in mobile_script.text
    assert 'list.classList.remove("empty-v2-list")' in mobile_script.text
    assert 'list.classList.toggle("is-empty"' in mobile_script.text
    assert "mobileV3VisibleProjects" in mobile_script.text
    assert "mobileV3RecentProjectGroups" in mobile_script.text
    assert "mobileV3ProjectFromOutputGroup" in mobile_script.text
    assert "syncMobileV3PromptFromProject" in mobile_script.text
    assert "openMobileV3FullPrompt" in mobile_script.text
    assert "data-mobile-v3-output-prompt" in mobile_script.text
    assert "data-mobile-v3-remove-upload" in mobile_script.text
    assert "function removeMobileV3ReferenceUpload" in mobile_script.text
    assert "async function deleteMobileV3Project" in mobile_script.text
    assert "mobileV3DeleteProjectBtn" in mobile_script.text
    assert "mobileV3State.uploadFingerprints = {}" in mobile_script.text
    assert "V3 项目暂时无法读取，请重试项目列表" in mobile_script.text

    assert script.status_code == 200
    assert "const v3ApiBase" in script.text
    assert "const v3ProjectStorageKey" in script.text
    assert "const v3HistoryStorageKey" in script.text
    assert "/api/v3/creative-agent" in script.text
    assert "v3ProjectFetchLimit = v3ProjectHomePageSize" in script.text
    assert "v3ProjectHomePageSize = 9" in script.text
    assert "/history?limit=24" not in script.text
    assert "function openV3Home" in script.text
    assert "function v3HomeTemplateCopy" in script.text
    assert "function v3ProjectTemplateId" in script.text
    # P14: a missing persisted template must remain unconfirmed, never be
    # relabelled as General during recent-project or refresh recovery.
    assert "primary_template_id: templateId || null" in script.text
    assert "v3-template-catalog-loading" in script.text
    assert "const catalogStatus = v3State.templateCatalogStatus" in script.text
    assert "catalogStatus === \"idle\" || catalogStatus === \"loading\"" in script.text
    assert 'if (templateId === "photographer_template")' in script.text
    assert 'photography: "single_hero"' in script.text
    assert "v3PhotographyPresetRow" in script.text
    assert "function openV3ScenarioWorkspace" in script.text
    assert "async function loadV3Projects" in script.text
    assert "async function loadV3ProjectOutputs" in script.text
    assert "project_id=${encodeURIComponent(scopedProjectId)}" in script.text
    assert "project-outputs?limit=${boundedLimit}&compact=true${scoped}${surfaceQuery}${projectIdsQuery}${coverQuery}${cacheBust}" in script.text
    project_detail_sync = script.text.split(
        "async function syncV3ProjectDetailInBackground", 1
    )[1].split("\nfunction renderV3ProjectOpeningState", 1)[0]
    output_call_start = project_detail_sync.index("loadV3ProjectOutputs({")
    output_call_end = project_detail_sync.index("visualAssetTask,", output_call_start)
    output_call = project_detail_sync[output_call_start:output_call_end]
    assert "loadV3ProjectOutputs({" in output_call
    assert "silent: true" in output_call
    assert "force: true" in output_call
    assert "limit: 80" in output_call
    assert "projectId" in output_call
    assert "detailEpoch" in output_call
    assert "sessionReceipt:" in output_call
    assert 'kind: "project_detail"' in output_call
    restore_call_start = project_detail_sync.index(
        "recoveryJob = await restoreV3LatestProjectJob("
    )
    restore_call_end = project_detail_sync.index("\n    });", restore_call_start)
    restore_call = project_detail_sync[restore_call_start:restore_call_end]
    assert "v3State.currentProject" in restore_call
    assert "silent: true" in restore_call
    assert "shouldContinue" in restore_call
    assert "projectOutputsRequest" in script.text
    assert "if (throwOnError) await v3State.projectOutputsRequest;" in script.text
    assert "else await v3State.projectOutputsRequest.catch(() => {});" in script.text
    assert "/api/lab/history?limit=1000" not in script.text
    assert "function v3RecoveredLatestVisibleProjectOutputs" in script.text
    assert "recovered_without_exact_job_match" in script.text
    assert "function v3JobHasExpectedVisibleImages" in script.text
    assert "function v3JobDeliverySettled" in script.text
    assert "if (!v3JobDeliverySettled(job) && !persisted.length) return [];" in script.text
    assert "if (baseJob && !v3JobDeliverySettled(baseJob)) return null;" in script.text
    shell_body = script.text.split("async function initV3Shell", 1)[1].split("function clearV3PendingUploads", 1)[0]
    desktop_cards_ready = shell_body.index("renderV3Projects();", shell_body.index("v3State.projectsLoaded = true;"))
    assert desktop_cards_ready < shell_body.index("void loadV3HomePreviews(firstPageProjectIds);")
    desktop_preview_body = script.text.split("async function loadV3HomePreviews(", 1)[1].split(
        "async function loadV3History(", 1,
    )[0]
    assert 'surface: "home_preview"' in desktop_preview_body
    assert "await loadV3ProjectOutputs({ silent: true, force: true, limit: 1 })" not in shell_body
    assert "`${v3ApiBase}/projects?limit=${v3ProjectFetchLimit}&view=summary`" in shell_body
    assert "`${v3ApiBase}/projects?limit=${v3ProjectHomePageSize}`" not in shell_body
    assert "els.v3ProjectDeleteBtn.hidden = !project?.project_id;" in script.text
    assert "setV3PageLoading(true" not in shell_body
    assert "function v3ReviewCertification" in script.text
    assert "function v3JobDeliveryWithheld" in script.text
    assert "manual_confirmation_required" in script.text
    assert "真实像素审查未自动认证" in script.text
    assert "需要人工确认" in script.text
    assert 'finalizing: "交付收尾中"' in script.text
    assert "function syncV3CurrentJobFromProjectOutputs" in script.text
    assert "function setV3PageLoading" in script.text
    assert "function waitForV3Paint" in script.text
    assert "await waitForV3Paint()" in script.text
    assert "v3-page-loading-overlay" in styles.text
    assert "v3-page-loading-active" in styles.text
    assert "rgba(247, 244, 236, 0.34)" in styles.text
    assert "if (v3State.projectOpening) return;" in script.text
    assert 'data-v3-output-action="prompt"' in script.text
    assert "promptOpen = false" in script.text
    assert "promptOpen: true" in script.text
    assert "els.v3PromptInput.value = v3State.currentProject?.user_goal || v3State.currentProject?.short_summary || \"\"" in script.text
    assert "v3JobVisibleImageCount(job) >= v3ExpectedImageCountForJob(job, expectedCount)" in script.text
    assert "expectedCount: generationSettings.count" in script.text
    recover_body = script.text.split("async function recoverV3GeneratedJob", 1)[1].split("function v3JobProviderRetrySummary", 1)[0]
    assert "v3RecoveredLatestVisibleProjectOutputs" not in recover_body
    assert "recovered_without_exact_job_match" not in recover_body
    assert "if (restored && v3JobHasExpectedVisibleImages(restored, expectedCount)) return restored;" not in recover_body
    assert "outputProjectionChanged" in recover_body
    assert "loadV3ProjectOutputs" in recover_body
    assert "refreshV3CurrentProject(" not in recover_body
    recovery_output_call = recover_body.split("await loadV3ProjectOutputs({", 1)[1].split("});", 1)[0]
    for option in ("projectId,", "shouldContinue,", "sessionReceipt,", "throwOnError: true", "preserveOnError: true"):
        assert option in recovery_output_call
    assert "syncV3CurrentJobFromProjectOutputs({ preferLatest: false })" in script.text
    assert "project-outputs?limit=${boundedLimit}&compact=true${scoped}${surfaceQuery}${projectIdsQuery}${coverQuery}${cacheBust}" in script.text
    assert "imageHistory" in script.text
    assert "function v3OutputVisibleInProject" in script.text
    assert "function v3CanonicalFinalDelivery" in script.text
    assert "function v3ProjectOutputReason" in script.text
    assert '"accept", "accepted", "approved"' in script.text
    assert 'item?._v3Source === "selected_ref"' in script.text
    assert 'sourceType === "selected_output"' in script.text
    assert "return v3OutputImageCandidates(item).length > 0;" in script.text
    assert "v3SelectedOutputRefs(project).forEach((ref) => push(ref, \"selected_ref\"));" not in script.text
    project_output_board = script.text.split("function renderV3ProjectOutputBoard", 1)[1].split("async function handleV3ProjectOutputBoardClick", 1)[0]
    assert "过程记录" not in project_output_board
    assert "图片准备中" not in project_output_board
    assert "v3ReviewRank" in script.text
    assert "hidden_output_ids" in script.text
    assert "这次生成的图片已从项目里移除。" in script.text
    assert "function renderV3Projects" in script.text
    assert "function handleV3AssetListClick" in script.text
    assert "function removeV3AssetFile" in script.text
    assert "data-v3-remove-upload" in script.text
    assert "function renderV3ProjectDetail" in script.text
    assert "function v3LatestProjectJobId" in script.text
    assert "function renderV3ProjectOpeningState" in script.text
    assert "v3State.projectOpening = true" in script.text
    assert 'els.v3WorkspaceView.dataset.v3Opening = "true"' in script.text
    assert "async function restoreV3LatestProjectJob" in script.text
    assert "await restoreV3LatestProjectJob(v3State.currentProject" in script.text
    restore_body = script.text.split("async function restoreV3LatestProjectJob", 1)[1].split("function v3ProjectJobNeedsRecovery", 1)[0]
    assert '["blocked", "failed", "not_found"].includes(String(job?.status || "").trim().toLowerCase())' in restore_body
    assert "v3RecoveredJobFromProjectOutputs(jobId, job, { allowPartial: true })" in restore_body
    sync_body = script.text.split("function syncV3CurrentJobFromProjectOutputs", 1)[1].split("function v3RecoveredLatestVisibleProjectOutputs", 1)[0]
    assert 'const allowPartial = ["blocked", "failed", "not_found"].includes(baseStatus);' in sync_body
    assert "v3RecoveredJobFromProjectOutputs(jobId, baseJob, { allowPartial })" in sync_body
    assert "/jobs/${encodeURIComponent(jobId)}" in script.text
    assert "function renderV3ProjectSnapshot" in script.text
    assert "function renderV3HomeTemplateChooser" in script.text
    assert "function handleV3HomeTemplateChoice" in script.text
    assert "function renderV3SelectedBrandMemoryBar" in script.text
    assert "function handleV3SelectedBrandMemoryBarClick" in script.text
    assert "function v3BrandMemoryStatus" in script.text
    assert "function v3SetBrandMemoryForNextProject" in script.text
    assert "selectedBrandMemory" in script.text
    assert "function renderV3StepCards" in script.text
    render_step_body = script.text.split("function renderV3StepCards", 1)[1].split("function handleV3StepCardClick", 1)[0]
    assert "\n  {\n" not in render_step_body
    assert "v3-production-entry" in script.text
    assert "function renderV3ProjectNextActions" in script.text
    assert 'data-v3-project-action="edit_ecommerce_details"' in script.text
    assert "function v3ProjectSubpageCopy" in script.text
    assert "function renderV3ProjectSubpageScene" in script.text
    assert "function renderV3BriefScene" in script.text
    assert "activeProjectStep =" not in render_step_body
    assert "function renderV3SelectScene" in script.text
    assert "function renderV3ContinueScene" in script.text
    assert "function openV3ProjectSubpage" in script.text
    assert "function closeV3ProjectSubpage" in script.text
    assert 'openV3ProjectSubpage(button.dataset.v3Step || "compose")' in script.text
    assert "function archiveV3Project" in script.text
    assert "async function deleteV3Project" in script.text
    assert 'data-v3-project-action="delete_project"' in script.text
    assert "const v3ProjectHomePageSize = 9;" in script.text
    assert "function renderV3ProjectOutputBoard" in script.text
    assert "project?.visible_output_count ?? project?.memory_summary?.visible_output_count" in script.text
    assert "v3ProjectThumbnailItem(group.project)" in script.text
    assert "function handleV3ProjectOutputBoardClick" in script.text
    assert "async function selectV3OutputItem" in script.text
    assert "async function rejectV3OutputItem" in script.text
    assert "async function removeV3OutputFromProject" in script.text
    assert "function v3LooksCorruptedText" in script.text
    assert "function v3ReadableText" in script.text
    assert "function v3ProjectDisplayTitle" in script.text
    assert "function v3ProjectDisplayGoal" in script.text
    assert "function openV3OutputLightbox" in script.text
    assert "data-v3-output-action" in script.text
    assert "data-v3-result-action" in script.text
    assert 'data-v3-result-action="remove_from_project"' in script.text
    assert 'data-v3-result-action="delete"' not in script.text
    assert "function renderV3UsefulReferences" in script.text
    assert "function v3UsefulReferenceItems" in script.text
    assert "function maybePersistV3UploadedReferences" in script.text
    assert "function handleV3ReferenceBoardClick" in script.text
    assert "function renderV3BrandMemoryPanel" in script.text
    assert "function openV3BrandMemoryProposal" in script.text
    assert "function confirmV3BrandMemoryProposal" in script.text
    assert "reuse_brand_style" in script.text
    assert "linked_brand_id: v3State.selectedBrandMemory?.brand_id" in script.text
    assert "function renderV3ProjectWorkflow" in script.text
    assert "function renderV3WorkflowArtifacts" in script.text
    assert "function v3WorkflowArtifact" in script.text
    assert "function v3PromptArtifact" in script.text
    assert "高级查看：最终提示词" in script.text
    assert "function handleV3ProjectActionClick" in script.text
    assert "open_ecommerce_template" not in script.text
    assert "function renderV3TemplateCards" not in script.text
    assert "function handleV3TemplateClick" not in script.text
    assert "template_first_create: true" in script.text
    assert "data-v3-project-action" in script.text
    assert "archive_project" in script.text
    assert "delete_project" in script.text
    assert "data-v3-reference-action" in script.text
    assert "async function createV3Project" in script.text
    assert "function loadV3History" in script.text
    assert "function renderV3History" in script.text
    assert "function renderV3HeroHistory" in script.text
    assert "function v3ProjectImageGroups" in script.text
    assert "function v3HistoryOutputVisible" in script.text
    assert "function v3OutputDeliveryState" in script.text
    assert "function v3DedupeOutputItems" in script.text
    assert "function v3DeliveryDisplayItems" in script.text
    assert 'v3OutputDeliveryState(item) !== "final_delivery"' in script.text
    assert "const list = v3DedupeOutputItems(items);" in script.text
    assert "const finals = list.filter((item) => v3CanonicalFinalDelivery(item));" in script.text
    assert "function openV3ProjectHistoryModal" in script.text
    assert "function renderV3ProjectHistoryGrid" in script.text
    assert "function handleV3ProjectHistoryGridClick" in script.text
    assert "function releaseV3ScrollLockIfNoModal" in script.text
    assert "closeV3ProjectHistoryModal({ keepBodyState: true })" not in script.text
    assert "releaseV3ScrollLockIfNoModal();" in script.text
    assert "data-v3-history-project-group" in script.text
    assert "function buildV3JobPayload" in script.text
    assert "selectedVariationMode" in script.text
    assert "function setV3VariationMode" in script.text
    assert "function inferV3VariationMode" in script.text
    assert "variation_mode: scenarioId" in script.text
    assert "effective_variation_mode" in script.text
    assert "continuation_mode: scenarioId" not in script.text
    assert "variation_mode_source" in script.text
    assert "function v3CurrentGenerationSettings" in script.text
    assert "requested_image_count: generationSettings.count" in script.text
    assert "requested_image_size: generationSettings.size" in script.text
    assert "function v3RecoveryAttemptLimitForServerWatchdog" in script.text
    assert "background_generation_watchdog" in script.text
    assert "function v3JobAwaitingFinalDelivery" in script.text
    assert "delivery_settling" in script.text
    assert "function v3ProjectJobNeedsRecovery" in script.text
    assert "function resumeV3ActiveProjectJobRecovery" in script.text
    assert "正在恢复仍在后台完成的图片任务，避免重复生成。" in script.text
    recovery_body = script.text.split(
        "function resumeV3ActiveProjectJobRecovery", 1
    )[1].split("\nfunction ", 1)[0]
    recovery_call_start = recovery_body.index("recoverV3GeneratedJob(")
    recovery_call_end = recovery_body.index("\n  })", recovery_call_start)
    recovery_call = recovery_body[recovery_call_start:recovery_call_end]
    assert "projectId, jobId" in recovery_call
    assert 'new Error("v3_background_generation_pending")' in recovery_call
    assert "expectedCount" in recovery_call
    assert "shouldContinue:" in recovery_call
    assert "recoveryJob = await restoreV3LatestProjectJob(" in restore_call
    assert "v3ProjectJobNeedsRecovery(recoveryJob || v3State.currentJob)" in project_detail_sync
    assert "resumeV3ActiveProjectJobRecovery(recoveryJob || v3State.currentJob);" in project_detail_sync
    assert 'throw new Error("v3_project_recovery_replaced")' in script.text
    assert "requested_image_count: expectedCount" in script.text
    assert "missing_output_count: missingCount" in script.text
    assert "function v3HasPersonIdentityReferenceForAdvancedControls" in script.text
    assert "function v3HasProductReferenceForAdvancedControls" in script.text
    assert "已保持参考物品的外观，场景和镜头按本次要求" in script.text
    assert "function v3OutputDisplayPurpose" in script.text
    assert "图片已生成，自动复核建议人工确认细节。" in script.text
    assert 'meta: isSelected ? "延续方向" : "本次交付"' in script.text
    assert 'openV3ProjectSubpage("compose");' in script.text
    assert "function v3TemplateIdForScenario" in script.text
    assert "function v3ProjectHasProductReference" in script.text
    assert "function v3SuiteSlotRequestForPreset" not in script.text
    assert "commerce_profile_patch" in script.text
    assert "suite_slot_request" not in script.text
    assert "async function uploadV3Files" in script.text
    assert "function v3UploadedAssetRoleForCurrentTask" in script.text
    assert "function v3LooksLikeHumanReferenceTask" in script.text
    assert "role: v3UploadedAssetRoleForCurrentTask(file)" in script.text
    assert "async function generateV3Job" in script.text
    assert "await createV3Job();" in script.text
    assert "uploadedAssets.map((asset) => asset.asset_id)" in script.text
    assert "/uploads" in script.text
    assert "/references" in script.text
    assert "/archive" in script.text
    assert "/remove" in script.text
    assert "/unselect" in script.text
    assert "/reject" in script.text
    assert "pendingNegativeFeedbackOutputId" in script.text
    assert "data-v3-negative-feedback-input" in script.text
    assert 'data-v3-reference-action="confirm_reject"' in script.text
    assert "window.prompt(\"哪里不喜欢？" not in script.text
    assert "/brand-memory/proposal" in script.text
    assert "/brand-memory/confirm" in script.text
    assert "function renderV3GeneralSummary" in script.text
    assert "function renderV3EcommerceSummary" in script.text
    assert "function v3ScenarioWorkspaceCopy" in script.text
    assert "function renderV3OutcomeItems" in script.text
    assert "v3ProgressFill" in script.text
    assert "run-progress-step" in script.text
    assert "function v3PlainWarningText" in script.text
    assert "生成电商套图" not in script.text
    assert "写一句需求即可生成电商图；上传商品图后会更稳地保持实物一致。" not in script.text
    assert "function renderV3ClosureChecks" in script.text
    assert "require_real_images: true" in script.text
    assert "function v3OutputImageCandidates" in script.text
    assert "function v3MediaUrl" in script.text
    assert "const assets = Array.isArray(job?.asset_series)" in script.text
    assert "const candidates = Array.isArray(job?.candidates)" in script.text
    assert "function v3JobFromHistorySnapshot" not in script.text
    assert "function v3MergeHistorySnapshotIntoJob" not in script.text
    assert "已从本地历史快照恢复生成图片" not in script.text
    assert "v3-result-preview" in script.text
    assert "scenario_id: v3State.selectedScenario" not in script.text
    assert "function v3TemplateCanCreate" in script.text
    assert "templateCatalogStatus" in script.text
    assert "template_id: templateId" in script.text
    assert "commercial_v3_project_mode" in script.text
    assert "apply_memory_update: false" in script.text
    assert "frontend_reference_" not in script.text
    assert "v3SafeAssetToken" not in script.text
    assert "v3Placeholder" in script.text
    assert "Product truth lock" not in script.text
    assert "Selling point:" not in script.text
    assert "Truth:" not in script.text
    switch_v3_block = script.text[script.text.find('} else if (tabName === "v3")') : script.text.find('} else if (tabName === "account")')]
    assert "state.historyItems" not in switch_v3_block
    assert "renderV3HeroHistory()" in switch_v3_block
    assert 'renderHeroHistory([], { source: "v3" })' not in switch_v3_block
    v3_block = script.text[script.text.find("async function initV3Shell") : script.text.find("function setLabStyleLibraryOpen")]
    assert "/api/v2" not in v3_block
    assert "/api/lab" not in v3_block
    assert "seed" not in v3_block.lower()
    assert "sampler" not in v3_block.lower()
    assert "controlnet" not in v3_block.lower()


def test_v3_project_api_preserves_utf8_and_stops_lost_text_before_persistence(tmp_path, monkeypatch) -> None:
    store = PersistentProjectStore(storage_root=tmp_path / "projects")
    monkeypatch.setattr(app_main, "v3_route_handlers", V3ProductRouteHandlers(project_store=store))
    client = TestClient(app)
    route = "/api/v3/creative-agent/projects"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    goal = "为春日活动设计海报，保留文案「准备好了吗？」"

    for title in ("春日海报", "Really????"):
        body = json.dumps({"title": title, "user_goal": goal}, ensure_ascii=False).encode("utf-8")
        response = client.post(route, content=body, headers=headers)
        assert response.status_code == 200
        project_id = response.json()["project"]["project_id"]
        raw = (store.storage_root / project_id / "project.json").read_bytes()
        assert title.encode("utf-8") in raw
        assert json.loads(raw)["user_goal"] == goal

    for body, field in (
        ({"title": "API ????", "user_goal": goal}, "title"),
        ({"title": "demo", "user_goal": "?????? TikTok ??????"}, "user_goal"),
        ({"title": "demo", "user_goal": "\uFFFD\uFFFD\uFFFD\uFFFD"}, "user_goal"),
    ):
        response = client.post(route, json=body)
        assert response.status_code == 422
        detail = response.json()["detail"]
        assert detail["code"] == "v3_project_text_encoding_invalid"
        assert field in detail["message"]
        assert "????" not in detail["message"]
    response = client.post(route, content=b'{"user_goal":"\xff"}', headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_v3_json"
    assert len(list(store.storage_root.glob("project_*/project.json"))) == 2


def test_v3_product_api_routes_are_mounted_for_frontend_shell(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        project_mode_service,
        "doc281_general_source_registry_from_environment",
        lambda: Doc281GeneralSourceRegistry(),
    )
    brain = EcommerceRemoteBrainTestProvider()
    service = ecommerce_test_service(
        brain_provider=brain,
        asset_store=V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads"),
        job_store=InMemoryProductJobStore(),
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    monkeypatch.setattr(
        app_main,
        "v3_route_handlers",
        V3ProductRouteHandlers(
            service=service,
            project_store=InMemoryProjectStore(),
            ecommerce_view_activation_issuer=DisabledEcommerceViewActivationIssuer(),
        ),
    )
    client = TestClient(app)

    scenarios = client.get("/api/v3/creative-agent/scenarios")
    assert scenarios.status_code == 200
    scenario_payload = scenarios.json()
    assert scenario_payload["default_scenario_id"] == "general_creative"
    assert "general_creative" in scenario_payload["active_scenario_ids"]
    assert "ecommerce" in scenario_payload["active_scenario_ids"]
    assert "ecommerce" not in scenario_payload["placeholder_scenario_ids"]

    projects = client.get("/api/v3/creative-agent/projects?limit=5")
    assert projects.status_code == 200
    projects_payload = projects.json()
    templates = {item["template_id"]: item for item in projects_payload["templates"]}
    assert templates["general_template"]["project_can_create_jobs"] is True
    assert templates["general_template"]["metadata"]["manifest_version"] == "project_template_manifest_v1"
    assert templates["ecommerce_template"]["project_can_create_jobs"] is True
    assert templates["ecommerce_template"]["status"] == "active"
    assert templates["ecommerce_template"]["metadata"]["requires_product_reference"] is False
    assert templates["ecommerce_template"]["metadata"]["supports_text_to_image_fallback"] is True
    assert templates["photographer_template"]["project_can_create_jobs"] is False
    assert templates["photographer_template"]["status"] == "placeholder"
    assert templates["new_media_template"]["project_can_create_jobs"] is False
    assert templates["new_media_template"]["status"] == "placeholder"

    created_project = client.post(
        "/api/v3/creative-agent/projects",
        json={
            "user_goal": "帮我做一组清爽高级的夏季饮料宣传图，适合社媒封面和店铺活动页",
            "title": "夏季饮料宣传",
        },
    )
    assert created_project.status_code == 200
    project_payload = created_project.json()
    project_id = project_payload["project"]["project_id"]
    assert project_id.startswith("project_")
    assert project_payload["project"]["primary_template_id"] == "general_template"

    text_only_ecommerce = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "ecommerce_template", "user_input": "做一组电商套图"},
    )
    assert text_only_ecommerce.status_code == 200
    text_only_payload = text_only_ecommerce.json()
    assert text_only_payload["status"] == "planned"
    assert text_only_payload["scenario"]["scenario_id"] == "ecommerce"
    assert text_only_payload["metadata"]["template_id"] == "ecommerce_template"
    assert text_only_payload["metadata"]["ecommerce_text_to_image_fallback"] is True
    assert text_only_payload["metadata"]["has_product_reference"] is False
    assert text_only_payload["metadata"]["scenario_parameters"]["text_to_image_fallback"] is True
    assert text_only_payload["metadata"]["scenario_parameters"]["has_product_reference"] is False
    assert text_only_payload["metadata"].get("current_operation") is None
    assert "professional_ecommerce_product_truth_admission" not in text_only_payload["metadata"]
    assert text_only_payload["ecommerce"]["product_truth"]["confidence"]["uploaded_image"] == 0.0
    assert text_only_payload["ecommerce"]["image_recipes"] == []
    assert len(text_only_payload["ecommerce"]["remote_brain_output_intents"]) >= 1
    assert not any("product_truth_admission_invalid" in warning for warning in text_only_payload["warnings"])
    assert brain.requests
    assert [request["stage"] for request in brain.requests] == ["plan", "provider_prompt_finalize"]
    assert all(request["template_id"] == "ecommerce_template" for request in brain.requests)
    assert brain.provider == "ecommerce_remote_brain_test_double"
    assert service.scenario_runtime.llm_brain_adapter.provider is brain

    product_asset_id = _create_ready_v3_upload(client, role="product_reference", filename="beverage.png")
    ecommerce_job = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={
            "template_id": "ecommerce_template",
            "user_input": "基于这张商品图生成一组电商套图",
            "uploaded_asset_ids": [product_asset_id],
            "commerce_profile_patch": {
                "product_category": "beverage",
                "target_platform": "amazon_us",
                "core_selling_points": ["summer refreshment"],
            },
        },
    )
    assert ecommerce_job.status_code == 200
    ecommerce_payload = ecommerce_job.json()
    assert ecommerce_payload["status"] == "planned"
    assert ecommerce_payload["scenario"]["scenario_id"] == "ecommerce"
    assert ecommerce_payload["metadata"]["template_id"] == "ecommerce_template"
    assert ecommerce_payload["metadata"]["project_context_snapshot"]["template_id"] == "ecommerce_template"
    assert ecommerce_payload["metadata"]["ecommerce_text_to_image_fallback"] is False
    assert ecommerce_payload["metadata"]["has_product_reference"] is True
    assert ecommerce_payload["metadata"].get("current_operation") is None
    assert "professional_ecommerce_product_truth_admission" not in ecommerce_payload["metadata"]
    assert ecommerce_payload["ecommerce"]["image_recipes"] == []
    assert len(ecommerce_payload["ecommerce"]["remote_brain_output_intents"]) >= 1
    assert not any("product_truth_admission_invalid" in warning for warning in ecommerce_payload["warnings"])

    created_job = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={
            "user_input": "先做一张清爽高级的小红书封面",
            "template_id": "general_template",
            "metadata": {"requested_image_count": 1, "requested_image_size": "1024x1024"},
        },
    )
    assert created_job.status_code == 200
    created_payload = created_job.json()
    assert created_payload["status"] == "planned"
    assert created_payload["api_namespace"] == "/api/v3/creative-agent"
    assert created_payload["scenario"]["scenario_id"] == "general_creative"
    assert created_payload["metadata"]["project_id"] == project_id
    assert created_payload["metadata"]["template_id"] == "general_template"
    assert created_payload["general_creative"]["scenario_id"] == "general_creative"
    assert created_payload["general_creative"]["closure_checks"]
    summary_text = json.dumps(created_payload["general_creative"], ensure_ascii=False).lower()
    assert "asset_role_analyzer" not in summary_text
    assert "visual_grammar_lock" not in summary_text
    assert "amazon" not in summary_text
    assert "marketplace" not in summary_text

    generated = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs/{created_payload['job_id']}/generate",
        json={"quality_mode": "standard", "sync_wait": True},
    )
    assert generated.status_code == 200
    generated_payload = generated.json()
    assert generated_payload["status"] == "generated"
    assert len(generated_payload["asset_series"]) == 1
    assert generated_payload["metadata"]["project_id"] == project_id

    selected = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs/{created_payload['job_id']}/select",
        json={"apply_memory_update": True, "selected_candidate_id": generated_payload["candidates"][0]["candidate_id"]},
    )
    assert selected.status_code == 200
    selected_payload = selected.json()
    assert selected_payload["status"] == "selected"
    assert selected_payload["selected_result"]["memory_update_applied"] is False
    assert selected_payload["metadata"]["brand_memory_auto_applied"] is False
    assert selected_payload["project"]["selected_output_refs"]
    assert selected_payload["project"]["reference_assets"]
    assert selected_payload["context"]["metadata"]["unselected_candidates_excluded"] is True
    assert selected_payload["context"]["selected_reference_assets"]

    context = client.get(f"/api/v3/creative-agent/projects/{project_id}/context")
    assert context.status_code == 200
    context_payload = context.json()
    assert context_payload["selected_output_assets"]
    assert context_payload["selected_reference_assets"]

    timeline = client.get(f"/api/v3/creative-agent/projects/{project_id}/timeline")
    assert timeline.status_code == 200
    timeline_items = timeline.json()["items"]
    assert [item["item_type"] for item in timeline_items] == [
        "project_created",
        "job_created",
        "job_created",
        "job_created",
        "job_generated",
        "visual_review",
        "candidate_selected",
    ]
    assert timeline_items[1]["metadata"]["template_id"] == "ecommerce_template"
    assert timeline_items[2]["metadata"]["template_id"] == "ecommerce_template"
    assert timeline_items[3]["metadata"]["template_id"] == "general_template"

    project_list = client.get("/api/v3/creative-agent/projects?limit=5")
    assert project_list.status_code == 200
    assert project_list.json()["projects"][0]["project_id"] == project_id

    selected_ref = selected_payload["project"]["selected_output_refs"][0]
    output_id = selected_ref["output_id"] or selected_ref["asset_id"] or selected_ref["candidate_id"] or selected_ref["output_ref_id"]
    unselected = client.post(f"/api/v3/creative-agent/projects/{project_id}/outputs/{output_id}/unselect", json={})
    assert unselected.status_code == 200
    assert unselected.json()["context"]["selected_output_assets"] == []

    rejected = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/outputs/{output_id}/reject",
        json={"plain_text": "不要这个偏暗方向", "reason_tags": ["dark"]},
    )
    assert rejected.status_code == 200
    assert "不要这个偏暗方向" in rejected.json()["context"]["negative_direction_notes"]

    style_asset_id = _create_ready_v3_upload(client, role="style_reference", filename="style-reference.png")
    reference = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/references",
        json={"asset_ref_id": style_asset_id, "source_type": "uploaded", "label": "Style reference"},
    )
    assert reference.status_code == 200
    assert reference.json()["reference"]["status"] == "active"

    feedback = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/feedback",
        json={"feedback_type": "avoid_direction", "plain_text": "避免画面过暗", "reason_tags": ["dark"]},
    )
    assert feedback.status_code == 200
    assert "避免画面过暗" in feedback.json()["context"]["negative_direction_notes"]

    proposal = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/brand-memory/proposal",
        json={"mode": "create"},
    )
    assert proposal.status_code == 200
    proposal_payload = proposal.json()
    assert proposal_payload["proposal"]["project_id"] == project_id
    assert proposal_payload["metadata"]["brand_memory_written"] is False
    assert style_asset_id in proposal_payload["proposal"]["reference_asset_ids"]

    confirmed_memory = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/brand-memory/confirm",
        json={
            "proposal_id": proposal_payload["proposal"]["proposal_id"],
            "edited_brand_name": "Clean Drink Style",
            "edited_style_summary": "Clean bright premium beverage visuals",
            "edited_keep_notes": ["bright background", "premium restraint"],
            "edited_avoid_notes": ["dark heavy mood"],
            "edited_usage_scenes": ["social cover"],
        },
    )
    assert confirmed_memory.status_code == 200
    confirmed_payload = confirmed_memory.json()
    brand_id = confirmed_payload["brand_id"]
    assert confirmed_payload["project"]["linked_brand_id"] == brand_id
    assert confirmed_payload["proposal"]["status"] == "confirmed"
    assert confirmed_payload["memory_update_applied"] is True

    reused_project = client.post(
        "/api/v3/creative-agent/projects",
        json={
            "user_goal": "Create a second image with the saved clean drink style",
            "linked_brand_id": brand_id,
        },
    )
    assert reused_project.status_code == 200
    assert reused_project.json()["project"]["linked_brand_id"] == brand_id

    removed_reference = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/references/{reference.json()['reference']['reference_id']}/remove",
        json={"plain_text": "这张参考不再用于后续生成"},
    )
    assert removed_reference.status_code == 200
    assert removed_reference.json()["reference"]["status"] == "inactive"
    assert style_asset_id not in [
        item["asset_ref_id"] for item in removed_reference.json()["context"]["selected_reference_assets"]
    ]

    archived = client.post(f"/api/v3/creative-agent/projects/{project_id}/archive", json={})
    assert archived.status_code == 200
    assert archived.json()["project"]["status"] == "archived"
    after_archive_list = client.get("/api/v3/creative-agent/projects?limit=5")
    assert after_archive_list.status_code == 200
    assert project_id not in [item["project_id"] for item in after_archive_list.json()["projects"]]


def test_v3_project_generate_endpoint_defaults_to_background(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    assert handlers.service.scenario_runtime.llm_brain_adapter.provider.provider == "ecommerce_remote_brain_test_double"
    client = TestClient(app)

    created_project = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "做一组清爽高级的夏季饮料宣传图"},
    )
    assert created_project.status_code == 200
    project_id = created_project.json()["project"]["project_id"]

    created_job = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "先做一张干净明亮的封面图"},
    )
    assert created_job.status_code == 200
    job_id = created_job.json()["job_id"]

    background_calls: list[tuple[str, str, dict]] = []

    def fake_start_background(project_id_arg: str, job_id_arg: str, payload: dict) -> bool:
        background_calls.append((project_id_arg, job_id_arg, payload))
        return True

    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", fake_start_background)
    generated = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs/{job_id}/generate",
        json={"quality_mode": "standard"},
    )

    assert generated.status_code == 200
    generated_payload = generated.json()
    assert generated_payload["status"] == "planned"
    assert generated_payload["metadata"]["background_generation_started"] is True
    assert generated_payload["metadata"]["background_generation_pending"] is True
    assert background_calls == [(project_id, job_id, {"quality_mode": "standard"})]


def test_v3_project_generate_rejects_invalid_payload_before_background_claim(tmp_path, monkeypatch) -> None:
    _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)

    project = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one neutral test image"},
    ).json()["project"]
    job = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs",
        json={"template_id": "general_template", "user_input": "Create one neutral test image"},
    ).json()

    def unexpected_background_start(*_args, **_kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("invalid public payload must not claim a background worker")

    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", unexpected_background_start)
    rejected = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs/{job['job_id']}/generate",
        json={"require_real_images": True},
    )

    assert rejected.status_code == 400
    assert rejected.json()["detail"]["code"] == "invalid_v3_request"
    current = client.get(f"/api/v3/creative-agent/jobs/{job['job_id']}").json()
    assert current["status"] == "planned"
    assert "generation_lifecycle_failure" not in current["metadata"]


def test_v3_project_generate_rejects_server_owned_metadata_before_background_claim(tmp_path, monkeypatch) -> None:
    _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)

    project = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one neutral test image"},
    ).json()["project"]
    job = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs",
        json={"template_id": "general_template", "user_input": "Create one neutral test image"},
    ).json()

    def unexpected_background_start(*_args, **_kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("server-owned metadata must not claim a background worker")

    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", unexpected_background_start)
    rejected = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs/{job['job_id']}/generate",
        json={"metadata": {"require_real_images": True}},
    )

    assert rejected.status_code == 400
    assert rejected.json()["detail"]["code"] == "invalid_v3_request"
    current = client.get(f"/api/v3/creative-agent/jobs/{job['job_id']}").json()
    assert current["status"] == "planned"
    assert "generation_lifecycle_failure" not in current["metadata"]


def test_v3_background_worker_uses_clean_payload_and_bound_typed_continuation(monkeypatch) -> None:
    calls: list[tuple[str, str, dict, GenerateContinuation | None]] = []

    class CaptureHandler:
        def mark_project_job_generating(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return {}

        def post_project_job_generate(
            self,
            project_id: str,
            job_id: str,
            payload: dict,
            *,
            trusted_continuation: GenerateContinuation | None = None,
        ) -> dict:
            calls.append((project_id, job_id, payload, trusted_continuation))
            return {}

    monkeypatch.setattr(app_main, "v3_route_handlers", CaptureHandler())
    app_main._run_v3_project_generation_background(
        "project_worker_boundary",
        "job_worker_boundary",
        {
            "quality_mode": "standard",
            "metadata": {
                "require_real_images": True,
                "requested_image_count": 1,
                "disable_visual_auto_retry": True,
                "_v3_background_worker_claim": "forged",
                "_v3_background_generation_attempt_id": "forged",
            },
        },
        "attempt_worker_boundary",
    )

    assert len(calls) == 1
    project_id, job_id, payload, continuation = calls[0]
    assert (project_id, job_id) == ("project_worker_boundary", "job_worker_boundary")
    assert payload == {
        "quality_mode": "standard",
        "metadata": {"requested_image_count": 1},
    }
    assert isinstance(continuation, GenerateContinuation)
    assert continuation.job_id == "job_worker_boundary"
    assert continuation.background_worker_claim is True
    assert continuation.background_generation_attempt_id == "attempt_worker_boundary"
    assert continuation.disable_visual_auto_retry is True


def test_v3_auto_generate_real_render_intent_reaches_project_planning(tmp_path, monkeypatch) -> None:
    brain = EcommerceRemoteBrainTestProvider()
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch, brain_provider=brain)
    client = TestClient(app)
    project = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean studio product image.", "primary_template_id": "ecommerce_template"},
    ).json()["project"]
    starts: list[tuple[str, str, dict]] = []

    def fake_start(project_id: str, job_id: str, payload: dict) -> bool:
        starts.append((project_id, job_id, payload))
        return False

    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", fake_start)
    monkeypatch.setattr(
        app_main._v3_planning_executor,
        "submit",
        lambda fn, *args: fn(*args),
    )
    created = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs",
        json={
            "template_id": "ecommerce_template",
            "user_input": "Create one clean studio product image.",
            "metadata": {"ecommerce_text_to_image_fallback": True},
            "auto_generate": {
                "quality_mode": "standard",
                "metadata": {
                    "require_real_images": True,
                    "requested_image_count": 1,
                    "disable_visual_auto_retry": True,
                },
            },
        },
    )

    assert created.status_code == 200
    assert created.json()["status"] == "planning"
    persisted_project = handlers.project_service.project_store.get_project(project["project_id"])
    assert persisted_project is not None
    job_id = persisted_project.job_ids[-1]
    record = handlers.service.job_store.get(job_id)
    assert record is not None
    assert record.request.metadata["require_real_images"] is True
    assert record.request.metadata["_v3_auto_generation_intent"] == {
        "quality_mode": "standard",
        "metadata": {
            "require_real_images": True,
            "requested_image_count": 1,
            "disable_visual_auto_retry": True,
        },
    }
    assert brain.requests
    assert brain.requests[0]["metadata"]["require_real_images"] is True
    assert starts == [
        (
            project["project_id"],
            job_id,
            {
                "quality_mode": "standard",
                "metadata": {
                    "require_real_images": True,
                    "requested_image_count": 1,
                    "disable_visual_auto_retry": True,
                },
            },
        )
    ]


def test_v3_planned_auto_generation_handoff_recovers_on_project_poll(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)
    project = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one neutral real-camera image."},
    ).json()["project"]
    job = client.post(
        f"/api/v3/creative-agent/projects/{project['project_id']}/jobs",
        json={"template_id": "general_template", "user_input": "Create one neutral real-camera image."},
    ).json()
    record = handlers.service.job_store.get(job["job_id"])
    assert record is not None
    record.request.metadata["_v3_auto_generation_intent"] = {
        "quality_mode": "standard",
        "metadata": {"require_real_images": True, "requested_image_count": 1},
    }
    handlers.service.job_store.save(record)
    recovered: list[tuple[str, str, dict]] = []

    def fake_start(project_id: str, job_id: str, payload: dict) -> bool:
        recovered.append((project_id, job_id, payload))
        return True

    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", fake_start)
    response = client.get(f"/api/v3/creative-agent/projects/{project['project_id']}")

    assert response.status_code == 200
    assert recovered == [
        (
            project["project_id"],
            job["job_id"],
            {"quality_mode": "standard", "metadata": {"require_real_images": True, "requested_image_count": 1}},
        )
    ]


def test_v3_gateway_background_watchdog_budgets_every_planned_provider_render(monkeypatch) -> None:
    monkeypatch.setattr(app_main, "bridge_wait_enabled", lambda: False)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover", True)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover_timeout_seconds", 660.0)
    monkeypatch.setattr(app_main.settings, "v3_llm_brain_execution_budget_seconds", 2200.0)

    assert app_main._v3_gateway_managed_background_timeout_seconds(
        {"quality_mode": "standard", "metadata": {"requested_image_count": 2, "require_real_images": True}}
    ) == 4855.0
    assert app_main._v3_gateway_managed_background_timeout_seconds(
        {
            "quality_mode": "standard",
            "metadata": {
                "requested_image_count": 2,
                "disable_visual_auto_retry": True,
                "require_real_images": True,
            },
        }
    ) == 3535.0
    assert app_main._v3_gateway_managed_background_timeout_seconds(
        {"quality_mode": "strict", "metadata": {"requested_image_count": 3, "require_real_images": True}}
    ) == 8155.0


def test_v3_direct_provider_background_watchdog_budgets_real_provider_renders(monkeypatch) -> None:
    monkeypatch.setattr(app_main, "bridge_wait_enabled", lambda: False)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover", False)
    monkeypatch.setattr(app_main.settings, "default_image_provider", "openai_gpt_image")
    monkeypatch.setattr(app_main.settings, "openai_image_request_timeout_seconds", 240.0)
    monkeypatch.setattr(app_main.settings, "openai_image_edit_request_timeout_seconds", 420.0)
    monkeypatch.setattr(app_main.settings, "openai_image_high_resolution_timeout_seconds", 900.0)
    monkeypatch.setattr(app_main.settings, "v3_llm_brain_execution_budget_seconds", 2200.0)

    assert app_main._v3_background_generation_timeout_plan(
        None,
        {"quality_mode": "standard", "metadata": {"require_real_images": True, "requested_image_count": 2}},
    ) == (3355.0, "direct_provider")
    assert app_main._v3_background_generation_timeout_plan(
        None,
        {
            "quality_mode": "standard",
            "metadata": {
                "require_real_images": True,
                "requested_image_count": 2,
                "has_product_reference": True,
                "disable_visual_auto_retry": True,
            },
        },
    ) == (3055.0, "direct_provider")
    assert app_main._v3_background_generation_timeout_plan(
        None,
        {
            "quality_mode": "strict",
            "metadata": {
                "require_real_images": True,
                "requested_image_count": 1,
                "requested_image_size": "2048x2048",
            },
        },
    ) == (4915.0, "direct_provider")
    assert app_main._v3_background_generation_timeout_plan(
        None,
        {"quality_mode": "standard", "metadata": {"requested_image_count": 1}},
    ) == (None, None)

    assert app_main._v3_background_generation_timeout_plan(
        None,
        {
            "quality_mode": "standard",
            "metadata": {
                "require_real_images": True,
                "requested_image_count": 1,
                "disable_visual_auto_retry": True,
            },
        },
    ) == (2500.0, "direct_provider")


@pytest.mark.parametrize("gateway_managed, outer_per_render", [(False, 930.0), (True, 920.0)])
def test_v3_bridge_watchdog_covers_final_status_check_for_each_render(monkeypatch, gateway_managed, outer_per_render):
    monkeypatch.setattr(app_main, "bridge_wait_enabled", lambda: True)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover", gateway_managed)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover_timeout_seconds", 660.0)
    monkeypatch.setattr(app_main.settings, "default_image_provider", "openai_gpt_image")
    monkeypatch.setattr(app_main.settings, "openai_image_request_timeout_seconds", 240.0)
    monkeypatch.setattr(app_main.settings, "openai_image_edit_request_timeout_seconds", 420.0)
    monkeypatch.setattr(app_main.settings, "openai_image_high_resolution_timeout_seconds", 900.0)
    monkeypatch.setattr(app_main.settings, "v3_llm_brain_execution_budget_seconds", 60.0)
    payload = {"metadata": {"require_real_images": True, "requested_image_count": 2, "disable_visual_auto_retry": True}}

    timeout, owner = app_main._v3_background_generation_timeout_plan(None, payload)

    assert timeout == 60.0 + 2 * outer_per_render + 15.0
    assert owner == ("gateway" if gateway_managed else "direct_provider")


def test_v3_direct_provider_background_queue_does_not_start_watchdog_before_worker(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    monkeypatch.setattr(app_main.settings, "openai_image_gateway_managed_failover", False)
    monkeypatch.setattr(app_main.settings, "default_image_provider", "openai_gpt_image")
    monkeypatch.setattr(app_main.settings, "openai_image_request_timeout_seconds", 240.0)
    monkeypatch.setattr(app_main._v3_generation_executor, "submit", lambda *_args, **_kwargs: None)
    client = TestClient(app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean still-life image."},
    ).json()["project"]["project_id"]
    job_id = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "Create one clean still-life image."},
    ).json()["job_id"]
    key = f"{project_id}:{job_id}"
    try:
        assert app_main._start_v3_project_generation_background(
            project_id,
            job_id,
            {
                "quality_mode": "standard",
                "metadata": {
                    "require_real_images": True,
                    "requested_image_count": 1,
                    "disable_visual_auto_retry": True,
                },
            },
        ) is True
        current = client.get(f"/api/v3/creative-agent/jobs/{job_id}").json()
        assert current["status"] == "planned"
        assert "background_generation_watchdog" not in current["metadata"]
    finally:
        with app_main._v3_background_generation_jobs_lock:
            app_main._v3_background_generation_jobs.pop(key, None)
            watchdog = app_main._v3_background_generation_watchdogs.pop(key, None)
            if watchdog is not None:
                watchdog.cancel()


def test_v3_background_watchdog_closes_only_the_matching_generation_attempt(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean still-life image."},
    ).json()["project"]["project_id"]
    job_id = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "Create one clean still-life image."},
    ).json()["job_id"]
    attempt_id = "watchdog_attempt"
    handlers.mark_project_job_generating(
        project_id,
        job_id,
        background_attempt_id=attempt_id,
    )
    key = f"{project_id}:{job_id}"
    with app_main._v3_background_generation_jobs_lock:
        app_main._v3_background_generation_jobs[key] = attempt_id
    try:
        app_main._timeout_v3_project_generation_background(project_id, job_id, attempt_id, 675.0)
    finally:
        with app_main._v3_background_generation_jobs_lock:
            app_main._v3_background_generation_jobs.pop(key, None)
            watchdog = app_main._v3_background_generation_watchdogs.pop(key, None)
            if watchdog is not None:
                watchdog.cancel()

    timed_out = client.get(f"/api/v3/creative-agent/jobs/{job_id}")

    assert timed_out.status_code == 200
    assert timed_out.json()["status"] == "blocked"
    assert timed_out.json()["metadata"]["generation_lifecycle_timeout"]["timeout_seconds"] == 675


def test_v3_restart_recovery_closes_only_abandoned_background_jobs_without_replay(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean still-life image."},
    ).json()["project"]["project_id"]
    abandoned_job_id = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "Create one clean still-life image."},
    ).json()["job_id"]
    active_job_id = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "Create a second clean still-life image."},
    ).json()["job_id"]
    handlers.mark_project_job_generating(
        project_id,
        abandoned_job_id,
        background_attempt_id="abandoned_attempt",
        background_timeout_seconds=675,
        background_runtime_id="previous_runtime",
    )
    handlers.mark_project_job_generating(
        project_id,
        active_job_id,
        background_attempt_id="current_attempt",
        background_timeout_seconds=675,
        background_runtime_id=app_main._v3_background_generation_runtime_id,
    )

    assert app_main._recover_v3_interrupted_background_generations() == 1

    abandoned = client.get(f"/api/v3/creative-agent/jobs/{abandoned_job_id}").json()
    active = client.get(f"/api/v3/creative-agent/jobs/{active_job_id}").json()
    timeline = handlers.get_project_timeline(project_id)["items"]

    assert abandoned["status"] == "blocked"
    assert abandoned["metadata"]["generation_lifecycle_failure"]["failure_code"] == "background_generation_process_restarted"
    assert abandoned["metadata"]["generation_lifecycle_failure"]["automatic_replay"] is False
    assert "provider_failure_retry" not in abandoned["metadata"]
    assert active["status"] == "generating"
    blocked_items = [
        item
        for item in timeline
        if item["related_job_id"] == abandoned_job_id and item["item_type"] == "job_blocked"
    ]
    assert len(blocked_items) == 1
    assert blocked_items[0]["metadata"]["failure_code"] == "background_generation_process_restarted"


def test_v3_restart_recovery_streams_old_jobs_beyond_the_history_window(tmp_path, monkeypatch) -> None:
    handlers = _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "recover abandoned generation"},
    ).json()["project"]["project_id"]
    abandoned_job_id = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={"template_id": "general_template", "user_input": "recover abandoned generation"},
    ).json()["job_id"]
    handlers.mark_project_job_generating(
        project_id,
        abandoned_job_id,
        background_attempt_id="streamed_abandoned_attempt",
        background_timeout_seconds=675,
        background_runtime_id="previous_runtime",
    )
    store = PersistentProductJobStore(tmp_path / "v3_jobs")
    active_job = handlers.service.job_store.get(abandoned_job_id)
    assert active_job is not None
    store.save(active_job)
    for index in range(105):
        store.save(
            ProductJobRecord(
                request=CreateCreativeJobRequest(user_input=f"historical job {index}"),
                status=ProductJobStatusValue.GENERATED,
                job_id_value=f"job_streamed_history_{index:03d}",
            )
        )
    store._records.clear()  # noqa: SLF001 - model a fresh process before startup recovery
    store._record_revisions.clear()  # noqa: SLF001
    handlers.service.job_store = store

    assert app_main._recover_v3_interrupted_background_generations() == 1

    recovered = store.get(abandoned_job_id)
    assert recovered is not None
    assert recovered.status == ProductJobStatusValue.BLOCKED
    assert recovered.request.metadata["generation_lifecycle_failure"]["failure_code"] == (
        "background_generation_process_restarted"
    )
    assert not any(job_id.startswith("job_streamed_history_") for job_id in store._records)


def test_v3_routes_reject_low_level_controls_and_run_ecommerce_pack(tmp_path, monkeypatch) -> None:
    _install_isolated_v3_handlers(
        tmp_path,
        monkeypatch,
        brain_provider=EcommerceRemoteBrainTestProvider(fault="unavailable"),
    )
    client = TestClient(app)
    product_asset_id = _create_ready_v3_upload(client)

    low_level = client.post(
        "/api/v3/creative-agent/jobs",
        json={"user_input": "做一张活动图", "metadata": {"seed": 123}},
    )
    assert low_level.status_code == 400
    assert low_level.json()["detail"]["code"] == "invalid_v3_request"

    ecommerce = client.post(
        "/api/v3/creative-agent/jobs",
        json={
            "user_input": "传一张产品图，生成可直接用于电商的成熟套图",
            "scenario_selection": {"scenario_id": "ecommerce", "platform_profile": "amazon_us"},
            "uploaded_asset_ids": [product_asset_id],
            "product_profile": {"product_category": "desk lamp", "selling_points": ["Adjustable angle"]},
        },
    )
    assert ecommerce.status_code == 200
    ecommerce_payload = ecommerce.json()
    assert ecommerce_payload["status"] == "blocked"
    assert ecommerce_payload["scenario"]["scenario_id"] == "ecommerce"
    assert ecommerce_payload["scenario"]["can_create_jobs"] is True
    assert ecommerce_payload["ecommerce"]["platform"] == "amazon"
    assert ecommerce_payload["ecommerce"]["image_recipes"] == []
    assert ecommerce_payload["ecommerce"]["remote_brain_output_intents"] == []
    assert ecommerce_payload["ecommerce"]["export_package"]["files"] == []
    assert "capability_activation_failed: remote_creative_brain_required_for_template" in ecommerce_payload["warnings"]


def test_v3_upload_routes_feed_ecommerce_export_manifest(tmp_path, monkeypatch) -> None:
    _install_isolated_v3_handlers(tmp_path, monkeypatch)
    client = TestClient(app)

    created_upload = client.post(
        "/api/v3/creative-agent/uploads",
        json={"filename": "desk-lamp.png", "mime_type": "image/png", "size_bytes": 1024, "role": "product_reference"},
    )
    assert created_upload.status_code == 200
    upload_payload = created_upload.json()
    assert upload_payload["asset_id"].startswith("v3_asset_")
    assert upload_payload["upload_url"].endswith("/content")

    stored_upload = client.put(
        upload_payload["upload_url"],
        json={"content_base64": _png_base64(), "mime_type": "image/png"},
    )
    assert stored_upload.status_code == 200
    assert stored_upload.json()["status"] == "stored"

    ready_upload = client.post(f"/api/v3/creative-agent/uploads/{upload_payload['asset_id']}/complete")
    assert ready_upload.status_code == 200
    assert ready_upload.json()["status"] == "ready"

    image_content = client.get(f"/api/v3/creative-agent/uploads/{upload_payload['asset_id']}/content")
    assert image_content.status_code == 200
    assert image_content.headers["content-type"] == "image/png"

    created_job = client.post(
        "/api/v3/creative-agent/jobs",
        json={
            "user_input": "Create a direct-to-use ecommerce image set for this desk lamp",
            "scenario_selection": {"scenario_id": "ecommerce", "platform_profile": "amazon_us"},
            "uploaded_asset_ids": [upload_payload["asset_id"]],
            "product_profile": {"product_category": "desk lamp", "selling_points": ["Adjustable angle"]},
        },
    )
    assert created_job.status_code == 200
    job_payload = created_job.json()
    assert job_payload["ecommerce"]["product_truth"]["evidence_sources"] == [f"uploaded_asset:{upload_payload['asset_id']}"]

    export = client.get(f"/api/v3/creative-agent/jobs/{job_payload['job_id']}/export")
    assert export.status_code == 200
    export_payload = export.json()
    assert export_payload["package_id"]
    assert export_payload["manifest"]["uploaded_assets"][0]["stored"] is True

    download = client.get(f"/api/v3/creative-agent/jobs/{job_payload['job_id']}/export/download")
    assert download.status_code == 200
    assert download.headers["content-disposition"].endswith('.json"')
    manifest = download.json()
    assert manifest["source_asset_ids"] == [upload_payload["asset_id"]]


def test_v3_output_routes_serve_v3_owned_generated_files(tmp_path, monkeypatch) -> None:
    from PIL import Image

    old_store = app_main.v3_output_store
    store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    app_main.v3_output_store = store
    client = TestClient(app)
    encoded_image = _png_base64(width=1800, height=1200)
    try:
        record = store.save_base64_output(
            job_id="job_route_output",
            candidate_id="candidate_route_output",
            asset_id="asset_route_output",
            provider="test_provider",
            model="test-model",
            encoded_image=encoded_image,
            mime_type="image/png",
            output_format="png",
        )

        thumbnail = client.get(record.thumbnail_url)
        preview = client.get(record.preview_url)
        cached_preview = Path(record.preview_path).with_name("preview-q94.webp")
        assert not cached_preview.exists()
        saved_webp = []
        save_image = Image.Image.save

        def track_webp_save(image, fp, format=None, **options):
            if format == "WEBP":
                saved_webp.append(options["quality"])
            return save_image(image, fp, format, **options)

        monkeypatch.setattr(Image.Image, "save", track_webp_save)
        webp_preview = client.get(record.preview_url, params={"format": "webp"})
        cached_render = client.get(record.preview_url, params={"format": "webp"})
        download = client.get(record.download_url)
    finally:
        app_main.v3_output_store = old_store

    for response, mime_type, image_format, max_side in (
        (thumbnail, "image/webp", "WEBP", 512),
        (preview, "image/png", "PNG", 1600),
        (webp_preview, "image/webp", "WEBP", 1600),
        (download, "image/png", "PNG", 1800),
    ):
        assert response.status_code == 200
        assert response.headers["content-type"] == mime_type
        with Image.open(BytesIO(response.content)) as image:
            image.load()
            assert image.format == image_format
            assert max(image.size) == max_side
    with Image.open(BytesIO(preview.content)) as png_image, Image.open(BytesIO(webp_preview.content)) as webp_image:
        assert webp_image.size == png_image.size
    assert cached_render.content == webp_preview.content == cached_preview.read_bytes()
    assert saved_webp == [94]
    assert download.content == base64.b64decode(encoded_image)


def test_v3_webp_preview_falls_back_to_png_when_encoding_fails(tmp_path, monkeypatch) -> None:
    from PIL import Image

    store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    monkeypatch.setattr(app_main, "v3_output_store", store)
    record = store.save_base64_output(
        job_id="job_preview_fallback",
        candidate_id="candidate_preview_fallback",
        asset_id="asset_preview_fallback",
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
    )
    preview_path = Path(record.preview_path)
    before = sorted(path.name for path in preview_path.parent.iterdir())

    def unavailable_encoder(*args, **kwargs):
        raise OSError("fixture WebP encoder unavailable")

    monkeypatch.setattr(Image.Image, "save", unavailable_encoder)
    response = TestClient(app).get(record.preview_url, params={"format": "webp"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.content == preview_path.read_bytes()
    assert sorted(path.name for path in preview_path.parent.iterdir()) == before


def test_v3_project_delete_route_removes_project_scoped_files(tmp_path) -> None:
    old_handlers = app_main.v3_route_handlers
    service = V3ProductApiService(
        job_store=InMemoryProductJobStore(),
        asset_store=V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads"),
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    project_store = PersistentProjectStore(storage_root=tmp_path / "v3_projects")
    app_main.v3_route_handlers = V3ProductRouteHandlers(service=service, project_store=project_store)
    client = TestClient(app)
    try:
        asset_id = _create_ready_v3_upload(client, role="face_reference")
        created_project = client.post(
            "/api/v3/creative-agent/projects",
            json={
                "user_goal": "Create a clean portrait project",
                "primary_template_id": "general_template",
                "uploaded_asset_ids": [asset_id],
            },
        )
        assert created_project.status_code == 200
        project_id = created_project.json()["project"]["project_id"]
        project_dir = project_store.storage_root / project_id
        assert project_dir.exists()
        project = project_store.get_project(project_id)
        assert project is not None
        project.job_ids.append("job_project_delete_route")
        project_store.save_project(project)
        record = service.output_store.save_base64_output(
            job_id="job_project_delete_route",
            candidate_id="candidate_project_delete_route",
            asset_id="asset_project_delete_route",
            provider="test_provider",
            model="test-model",
            encoded_image=_png_base64(),
            mime_type="image/png",
            output_format="png",
            metadata={"project_id": project_id},
        )
        assert service.output_store.get_output(record.output_id) is not None
        assert service.asset_store.get_upload(asset_id) is not None

        deleted = client.delete(f"/api/v3/creative-agent/projects/{project_id}")
    finally:
        app_main.v3_route_handlers = old_handlers

    assert deleted.status_code == 200
    payload = deleted.json()
    assert payload["deleted"] is True
    assert payload["deleted_outputs"] == 1
    assert payload["deleted_uploaded_assets"] == 1
    assert payload["deleted_jobs"] == 0
    assert project_store.get_project(project_id) is None
    assert not project_dir.exists()
    assert service.output_store.get_output(record.output_id) is None
    assert service.asset_store.get_upload(asset_id) is None


def test_v3_project_delete_route_removes_empty_project(tmp_path) -> None:
    old_handlers = app_main.v3_route_handlers
    service = V3ProductApiService(
        job_store=InMemoryProductJobStore(),
        asset_store=V3UploadedAssetStore(storage_root=tmp_path / "v3_uploads"),
        output_store=V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs"),
    )
    project_store = PersistentProjectStore(storage_root=tmp_path / "v3_projects")
    app_main.v3_route_handlers = V3ProductRouteHandlers(service=service, project_store=project_store)
    client = TestClient(app)
    try:
        created_project = client.post(
            "/api/v3/creative-agent/projects",
            json={
                "user_goal": "Create an empty project for deletion",
                "primary_template_id": "general_template",
            },
        )
        assert created_project.status_code == 200
        project_id = created_project.json()["project"]["project_id"]
        assert project_store.get_project(project_id) is not None

        deleted = client.delete(f"/api/v3/creative-agent/projects/{project_id}")
    finally:
        app_main.v3_route_handlers = old_handlers

    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["deleted_outputs"] == 0
    assert project_store.get_project(project_id) is None
