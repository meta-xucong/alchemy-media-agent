from __future__ import annotations

import asyncio
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from datetime import datetime, timezone
import hashlib
import httpx
import base64
import json
import logging
import mimetypes
import re
import os
import sqlite3
import sys
import tempfile
import time
from html import escape
from pathlib import Path
import threading
import textwrap
from typing import Annotated, Literal
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi import Path as PathParameter
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from alchemy_creative_agent_3_0.app.app_shell.routes import API_NAMESPACE
from alchemy_creative_agent_3_0.app.generation_router.bridge_primary import (
    bridge_provider_timeout_seconds,
    bridge_wait_enabled,
)
from alchemy_creative_agent_3_0.app.llm_brain.providers import claude_planning_operation_id
from alchemy_creative_agent_3_0.app.project_mode import PersistentProjectStore, TemplateActivationError
from alchemy_creative_agent_3_0.app.product_api import GenerateJobRequest, ProductJobStatusValue
from alchemy_creative_agent_3_0.app.product_api.contracts import GenerateContinuation
from alchemy_creative_agent_3_0.app.product_api.outputs import V3GeneratedOutputStore
from alchemy_creative_agent_3_0.app.product_api.route_handlers import (
    V3ProductRouteHandlers,
    public_uploaded_asset_record,
)
from alchemy_creative_agent_3_0.app.product_api.service import PersistentProductJobStore, V3ProductApiService
from alchemy_creative_agent_3_0.app.project_mode.source_evidence import SOURCE_ANALYSIS_FAILURES
from alchemy_creative_agent_3_0.app.product_api.anchor_pack_host import ProductApiAnchorPackPreparationHost
from alchemy_creative_agent_3_0.app.visual_assets import (
    CharacterCardRuntimeUnavailable,
    PersistentProjectVisualAssetBindingService,
    PersistentVisualAssetCatalog,
    PersistentVisualAssetLibraryCatalog,
)
from app.browse_compute import (
    BoundedBrowseCompute,
    BrowseCapacityExceeded,
    BrowseComputeUnavailable,
    effective_cpu_count,
    resolve_browse_compute_workers,
)
from app.browse_reads import run_output_browse
from alchemy_v3_wire import compact_job_snapshot
from app.config import persist_runtime_settings_to_env, settings, update_runtime_settings
from app.providers.registry import registry
from app.repositories import repository
from app.repositories.sqlite_calls import SQLiteStorageBusy, sqlite_calls
from app.repositories.sqlite_json import connect
from app.generation_inputs import check_v3_request
from app.static_versions import asset_version as _shell_asset_version, download_url, version_cache as _shell_asset_version_cache
from app.schemas import (
    AssetContentUploadRequest,
    AssetIntent,
    CreateAssetMaskRequest,
    CreateAssetUploadRequest,
    CreateImageJobRequest,
    CreateSessionRequest,
    FavoriteImageRequest,
    ImageHistoryItem,
    ImageHistoryResponse,
    MessageRequest,
    ReviseImageRequest,
    RuntimeProviderSettingsRequest,
    RuntimeProviderSettingsResponse,
    RetentionSettingsRequest,
    RetentionSettingsResponse,
    Session,
)
from app.services.original_delivery import invalid_original, verification_requested, verified_original
from app.services.history_projection import (
    HISTORY_PAGE_MAX,
    _job_prompt, _job_asset_intents, _job_asset_vision_profiles,
    _job_provider_input_plan, _job_work_intensity, _job_work_intensity_label,
    _job_requested_provider, _job_requested_model,
)
from app.services.asset_service import complete_asset_upload, create_asset_mask, create_asset_upload, get_asset, store_asset_content, store_asset_content_bytes
from app.services.alchemy_lab_reference_policy import LabReferencePolicyError
from app import order_ownership as ownership
from app.image_identity import belongs_to_session, image_product, is_bridge_record, session_product
from app.services.alchemy_lab import (
    LAB_STYLE_SAMPLE_DIRECTORY,
    lab_store,
    ExplorationRequest,
    FavoriteSelection,
    LabSubmissionConflict,
    get_lab_submission,
    comparison_board,
    create_exploration_session,
    get_exploration_session,
    is_lab_history_record,
    list_lab_history,
    list_lab_modules,
    list_style_presets,
    public_exploration_session_with_bridge_status,
    update_favorites,
)
from app.services.alchemy_lab_style_search import SearchLabStylesRequest, search_lab_styles
from app.services.alchemy_lab_uploads import (
    complete_lab_upload,
    create_lab_upload,
    get_lab_upload,
    read_lab_upload_content,
    store_lab_upload_content,
)
from app.services.alchemy_lab_uploads_models import CreateLabUploadRequest, LabAssetContentUploadRequest
from app.services.events import format_sse_events
from app.services.access_bridge import build_access_headers
from app.services.favorites import delete_favorite, list_favorite_ids, set_favorite
from app.repositories.memory import ImageSubmissionConflict
from app.services.image_service import (
    resolve_revision_source,
    run_submitted_image_job,
    submit_image_job,
    submit_revise_image_job,
)
from app.services.retention_settings import get_retention_settings, save_retention_settings
from app.services.session_service import create_session, message_image_request, message_response
from app.developer_messages import wants_english
from app.services.v3_veyra_billing import V3VeyraImageBilling
from app.services.veyra_auth import (
    VeyraAuthDisabled,
    VeyraAuthError,
    VeyraAuthMisconfigured,
    VeyraAuthUnauthorized,
    close_account_client,
    load_account,
    start_account_client,
    verify_session_token,
)
from app.services.veyra_usage import list_veyra_usage
from app.storage import media_store
from app.storage.local import LegacyHistoryImportError
from app.services.favorites import LegacyFavoritesImportError
from app.runtime_paths import (
    LOCAL_RUNTIME_DESCRIPTOR_SCHEMA_VERSION,
    local_runtime_descriptor_enabled,
    local_runtime_descriptor_path,
    resolve_runtime_storage_path,
)

app = FastAPI(title="Custom Media Agent API", version="0.1.0")
logger = logging.getLogger(__name__)


@app.exception_handler(ImageSubmissionConflict)
async def _image_submission_conflict(_request: Request, _exc: ImageSubmissionConflict) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": {
        "code": "image_submission_conflict",
        "message": "This task ID is already in use. Use a new ID for a different request.",
    }})


@app.exception_handler(LegacyHistoryImportError)
@app.exception_handler(LegacyFavoritesImportError)
async def _legacy_import_error_response(_request: Request, exc: Exception) -> JSONResponse:
    # Corrupt stored data requires operator repair, not an automatic client
    # retry. Never expose the legacy payload or parser exception to the caller.
    code = "history_import_blocked" if isinstance(exc, LegacyHistoryImportError) else "favorites_import_blocked"
    logger.warning("Legacy data import blocked: %s", code)
    return JSONResponse(status_code=503, content={"detail": {
        "error_code": code,
        "message": "Stored legacy data requires repair before this operation can continue.",
        "retryable": False,
    }})


async def _run_sqlite_api_call(function, *args, **kwargs):
    """Run one bounded SQLite operation away from the API event loop."""
    from app.repositories.history_index import HistoryIndexUnavailable

    try:
        return await sqlite_calls.run(function, *args, **kwargs)
    except SQLiteStorageBusy as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "storage_busy", "message": "Storage is busy; retry shortly."},
            headers={"Retry-After": "1"},
        ) from exc
    except HistoryIndexUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "history_index_unavailable", "message": str(exc)},
        ) from exc


async def _run_sqlite_read_api_call(function, *args, **kwargs):
    """Admit history reads independently of required checkpoint writes."""
    from app.repositories.history_index import HistoryIndexUnavailable
    try:
        return await sqlite_calls.run_read(function, *args, **kwargs)
    except SQLiteStorageBusy as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "storage_busy", "message": "Storage is busy; retry shortly."},
            headers={"Retry-After": "1"},
        ) from exc
    except HistoryIndexUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "history_index_unavailable", "message": str(exc)},
        ) from exc


def _positive_worker_count(name: str, *, default: int, maximum: int | None = None) -> int:
    """Read a bounded worker count without making startup fail closed on bad env."""
    raw_value = os.getenv(name, "")
    try:
        value = int(raw_value) if raw_value.strip() else default
    except (TypeError, ValueError):
        logger.warning("Invalid %s=%r; using default=%s", name, raw_value, default)
        value = default
    value = max(1, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


_V3_BACKGROUND_GENERATION_WORKERS = _positive_worker_count(
    "V3_BACKGROUND_GENERATION_WORKERS",
    default=1,
)
_v3_generation_executor = ThreadPoolExecutor(
    max_workers=_V3_BACKGROUND_GENERATION_WORKERS,
    thread_name_prefix="v3-generation",
)
_v3_planning_executor = ThreadPoolExecutor(
    max_workers=_positive_worker_count("V3_BACKGROUND_PLANNING_WORKERS", default=1),
    thread_name_prefix="v3-planning",
)
_v3_browse_header_executor = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="v3-project-header",
)
_v3_project_detail_executor = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="v3-project-detail",
)
# Defaults to two workers; explicit counts can scale with the container's CPUs.
_V3_BROWSE_COMPUTE_CPU_LIMIT = effective_cpu_count()
_V3_BROWSE_COMPUTE_WORKERS = resolve_browse_compute_workers(
    os.getenv("V3_BROWSE_COMPUTE_WORKERS"),
    available_cpus=_V3_BROWSE_COMPUTE_CPU_LIMIT,
)
logger.info(
    "V3 browse compute configured: workers=%s effective_cpus=%s",
    _V3_BROWSE_COMPUTE_WORKERS,
    _V3_BROWSE_COMPUTE_CPU_LIMIT,
)
_v3_browse_compute = (
    BoundedBrowseCompute(_V3_BROWSE_COMPUTE_WORKERS)
    if _V3_BROWSE_COMPUTE_WORKERS else None
)


@app.on_event("shutdown")
async def _shutdown_v3_browse_compute():
    if _v3_browse_compute is not None:
        await asyncio.to_thread(_v3_browse_compute.shutdown)


_v3_browse_header_gate_lock = threading.Lock()
_v3_browse_header_admitted = 0
_v3_browse_header_active = 0
_v3_background_planning_operations: dict[str, str] = {}
_v3_background_planning_operations_lock = threading.Lock()
_v3_background_generation_jobs: dict[str, str] = {}
_v3_background_generation_watchdogs: dict[str, threading.Timer] = {}
_v3_background_generation_jobs_lock = threading.Lock()
_v3_background_generation_live_attempts: dict[str, str] = {}
_v3_background_generation_owner_by_job: dict[str, str] = {}
_v3_background_generation_owner_active: dict[str, str] = {}
_v3_background_generation_pending_by_owner: dict[str, deque[tuple]] = {}
_v3_background_generation_runtime_id = uuid4().hex
_V3_BACKGROUND_CONTINUATION_METADATA_FIELDS = frozenset(
    {
        # This is the only browser-facing auto-generation switch that is
        # allowed to cross the worker seam.  It only lowers the bounded visual
        # retry budget; all other retry/review controls remain server-owned.
        "disable_visual_auto_retry",
    }
)
_V3_BACKGROUND_SERVER_MARKERS = frozenset(
    {
        "require_real_images",
        "real_image_generation",
        "_v3_background_worker_claim",
        "_v3_background_generation_attempt_id",
        "_v3_resume_interrupted_mcp_materialization",
        "_v3_resume_finalizing_review",
    }
)
STATIC_DIR = Path(__file__).resolve().parent / "static"
MOBILE_STATIC_DIR = Path(__file__).resolve().parent / "mobile_static"
IMMUTABLE_IMAGE_HEADERS = {"Cache-Control": "private, no-store"}
APP_SHELL_HEADERS = {"Cache-Control": "no-store"}
_shell_asset_workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="asset-version")
V3_VISUAL_ASSET_CATALOG_ROOT = resolve_runtime_storage_path(
    "V3_VISUAL_ASSET_CATALOG_ROOT",
    ".media_storage/v3_visual_assets",
    legacy_relative_path="src_skeleton/.media_storage/v3_visual_assets",
)
V3_VISUAL_ASSET_LIBRARY_ROOT = resolve_runtime_storage_path(
    "V3_VISUAL_ASSET_LIBRARY_ROOT",
    ".media_storage/v3_visual_asset_library",
    legacy_relative_path="src_skeleton/.media_storage/v3_visual_asset_library",
)
_v3_product_service = V3ProductApiService(
    job_store=PersistentProductJobStore(),
    visual_asset_catalog=PersistentVisualAssetCatalog(V3_VISUAL_ASSET_CATALOG_ROOT),
    account_image_billing=V3VeyraImageBilling() if settings.veyra_auth_enabled else None,
)
_v3_visual_asset_library_catalog = PersistentVisualAssetLibraryCatalog(V3_VISUAL_ASSET_LIBRARY_ROOT)
_v3_project_visual_asset_binding_service = PersistentProjectVisualAssetBindingService(
    _v3_visual_asset_library_catalog,
    V3_VISUAL_ASSET_LIBRARY_ROOT,
)
_v3_shared_professional_host = ProductApiAnchorPackPreparationHost(_v3_product_service)
v3_route_handlers = V3ProductRouteHandlers(
    service=_v3_product_service,
    project_store=PersistentProjectStore(),
    anchor_pack_preparation_host=_v3_shared_professional_host,
    character_card_stage_host=_v3_shared_professional_host,
    visual_asset_library_catalog=_v3_visual_asset_library_catalog,
    project_visual_asset_binding_service=_v3_project_visual_asset_binding_service,
)


def _uvicorn_arg_value(name: str) -> str | None:
    for index, value in enumerate(sys.argv):
        if value == name and index + 1 < len(sys.argv):
            return str(sys.argv[index + 1])
        prefix = f"{name}="
        if value.startswith(prefix):
            return value[len(prefix) :]
    return None


def _local_http_base_url(value: str) -> str | None:
    parsed = urlsplit(value.rstrip("/"))
    if parsed.scheme not in {"http", "https"}:
        return None
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return None
    return value.rstrip("/")


def _current_v3_bind_host() -> str:
    return (_uvicorn_arg_value("--host") or "127.0.0.1").strip()


def _v3_bind_host_is_loopback() -> bool:
    host = _current_v3_bind_host().strip("[]")
    return host in {"127.0.0.1", "localhost", "::1"}


def _current_local_v3_base_url() -> str | None:
    if not _v3_bind_host_is_loopback():
        return None
    configured = (os.getenv("ALCHEMY_V3_BASE_URL") or "").strip()
    if configured:
        return _local_http_base_url(configured)
    port = _uvicorn_arg_value("--port")
    if not port:
        return None
    host = _current_v3_bind_host()
    if host == "":
        host = "127.0.0.1"
    if host == "::1":
        host = "[::1]"
    return _local_http_base_url(f"http://{host}:{port}")


def _current_app_module() -> str | None:
    for value in sys.argv:
        if ":app" in value and not value.startswith("-"):
            return value
    return None


def _v3_local_runtime_payload(base_url: str) -> dict:
    return {
        "ok": True,
        "schema_version": LOCAL_RUNTIME_DESCRIPTOR_SCHEMA_VERSION,
        "base_url": base_url.rstrip("/"),
        "pid": os.getpid(),
        "runtime_id": _v3_background_generation_runtime_id,
        "app_module": _current_app_module(),
        "visual_asset_catalog_root": str(V3_VISUAL_ASSET_CATALOG_ROOT),
        "visual_asset_library_root": str(V3_VISUAL_ASSET_LIBRARY_ROOT),
    }


def _write_v3_local_runtime_descriptor() -> None:
    if not local_runtime_descriptor_enabled():
        return
    if not _v3_bind_host_is_loopback():
        logger.warning("V3 local runtime descriptor not written because the server is not bound to loopback.")
        return
    base_url = _current_local_v3_base_url()
    if not base_url:
        logger.warning("V3 local runtime descriptor not written because local base URL could not be resolved.")
        return
    descriptor_path = local_runtime_descriptor_path()
    payload = _v3_local_runtime_payload(base_url)
    payload["created_at"] = datetime.now(timezone.utc).isoformat()
    temporary_path = descriptor_path.with_name(
        f"{descriptor_path.name}.tmp.{os.getpid()}.{_v3_background_generation_runtime_id}"
    )
    try:
        descriptor_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary_path.replace(descriptor_path)
    except OSError as exc:
        logger.warning("V3 local runtime descriptor could not be written: %s", exc)
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def _shell_versioned_assets() -> dict[str, Path]:
    return {
        "__ALCHEMY_APPEARANCE_CSS_VERSION__": STATIC_DIR / "alchemy-appearance.css",
        "__ALCHEMY_APPEARANCE_JS_VERSION__": STATIC_DIR / "alchemy-appearance.js",
        "__ALCHEMY_LOGO_JS_VERSION__": STATIC_DIR / "alchemy-logo.js",
        "__STATIC_STYLES_VERSION__": STATIC_DIR / "styles.css",
        "__CONTINUITY_ANCHOR_VERSION__": STATIC_DIR / "continuity-anchor.js",
        "__ASSET_CONSENT_JS_VERSION__": STATIC_DIR / "asset-consent.js",
        "__TASK_SUBMISSION_JS_VERSION__": STATIC_DIR / "task-submission.js",
        "__SETTLEMENT_JS_VERSION__": STATIC_DIR / "settlement.js",
        "__LAB_QUANTITY_JS_VERSION__": STATIC_DIR / "lab-quantity.js",
        "__V2_STRUCTURED_JS_VERSION__": STATIC_DIR / "v2-structured-library.js",
        "__V2_STRUCTURED_CSS_VERSION__": STATIC_DIR / "v2-structured-library.css",
        "__STATIC_APP_VERSION__": STATIC_DIR / "app.js",
        "__STATIC_BILLING_ADMIN_VERSION__": STATIC_DIR / "billing-admin.js",
        "__DEVELOPER_API_VERSION__": STATIC_DIR / "developer-api.js",
        "__API_ACCESS_JS_VERSION__": STATIC_DIR / "api-access.js",
        "__API_ACCESS_CSS_VERSION__": STATIC_DIR / "api-access.css",
        "__V2_RESPONSE_MODE_VERSION__": STATIC_DIR / "v2-response-mode.js",
        "__ACCOUNT_ACCESS_VERSION__": STATIC_DIR / "account-access.js",
        "__MCP_SETUP_JS_VERSION__": STATIC_DIR / "mcp-setup.js",
        "__MCP_BUNDLE_VERSION__": STATIC_DIR / "downloads" / "alchemy-api-mcp-v1.zip",
        "__PLATFORM_JS_VERSION__": STATIC_DIR / "open-platform.js",
        "__PLATFORM_CSS_VERSION__": STATIC_DIR / "open-platform.css",
        "__LOCALE_CATALOG_VERSION__": STATIC_DIR / "alchemy-locale-en.js",
        "__DEVELOPER_KIT_VERSION__": STATIC_DIR / "downloads" / "alchemy-developer-kit.zip",
        "__DEVELOPER_GUIDE_VERSION__": STATIC_DIR / "downloads" / "ALCHEMY_DEVELOPER_API.md",
        "__DEVELOPER_GUIDE_EN_VERSION__": STATIC_DIR / "downloads" / "ALCHEMY_DEVELOPER_API.en.md",
        "__PUBLIC_SPEC_VERSION__": STATIC_DIR / "downloads" / "ALCHEMY_OPENAPI.json",
        "__NODE_REWARDS_VERSION__": STATIC_DIR / "node-rewards.js",
        "__MOBILE_STYLES_VERSION__": MOBILE_STATIC_DIR / "mobile.css",
        "__MOBILE_APP_VERSION__": MOBILE_STATIC_DIR / "mobile.js",
    }


def _asset_versioned_shell_response(path: Path, *, extra_assets: dict[str, Path] | None = None) -> HTMLResponse:
    html = path.read_text(encoding="utf-8")
    assets = {**(extra_assets or {}), **_shell_versioned_assets()}
    selected = {token: asset for token, asset in assets.items() if token in html}
    # Avoid serial cold filesystem waits while a CPU-heavy project read is active.
    cold = any(asset not in _shell_asset_version_cache for asset in selected.values())
    versions = (_shell_asset_workers.map if cold else map)(_shell_asset_version, selected.values())
    for token, version in zip(selected, versions):
        html = html.replace(token, version)
    return HTMLResponse(html, headers=APP_SHELL_HEADERS)


v3_output_store = V3GeneratedOutputStore()
mimetypes.add_type("image/webp", ".webp")
class LabStyleSampleFiles(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = "public, max-age=2592000, immutable"
        return response


app.mount("/static/lab-style-samples", LabStyleSampleFiles(directory=LAB_STYLE_SAMPLE_DIRECTORY, check_dir=False), name="lab_style_samples")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/mobile-static", StaticFiles(directory=MOBILE_STATIC_DIR), name="mobile_static")


@app.get("/")
def frontend_app(request: Request):
    gate = _veyra_page_gate(request, target="alchemy")
    if gate:
        return gate
    return _asset_versioned_shell_response(STATIC_DIR / "index.html")


@app.get("/go/v2", include_in_schema=False)
def v2_generation_entry():
    asset_version = _shell_asset_version(STATIC_DIR / "v2-entry.js")
    html = f"""<!doctype html>
<html lang=\"zh-CN\">
  <head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
    <meta name=\"robots\" content=\"noindex, nofollow\" />
    <title>正在打开 Alchemy V2 生图</title>
  </head>
  <body>
    <p>正在进入 Alchemy V2 生图页面……</p>
    <script src=\"/static/v2-entry.js?v={asset_version}\" defer></script>
    <noscript><a href=\"/?tab=v2\">进入 Alchemy V2 生图</a></noscript>
  </body>
</html>"""
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/h5")
@app.get("/mobile")
def mobile_frontend_app(request: Request):
    gate = _veyra_page_gate(request, target="alchemy-mobile")
    if gate:
        return gate
    return _asset_versioned_shell_response(MOBILE_STATIC_DIR / "index.html")


@app.get("/creative-agent-v3")
@app.get("/creative-agent-v3/{path:path}")
def v3_frontend_app(request: Request):
    gate = _veyra_page_gate(request, target="alchemy-v3")
    if gate:
        return gate
    return _asset_versioned_shell_response(STATIC_DIR / "index.html")


@app.get("/admin/billing")
def billing_admin_app(request: Request):
    return _asset_versioned_shell_response(STATIC_DIR / "billing-admin.html")


@app.get("/v1/admin/retention/settings", response_model=RetentionSettingsResponse)
async def get_retention_settings_endpoint(request: Request, authorization: str = Header(default="")):
    await _require_veyra_admin(request, authorization)
    return get_retention_settings()


@app.post("/v1/admin/retention/settings", response_model=RetentionSettingsResponse)
async def update_retention_settings_endpoint(
    body: RetentionSettingsRequest,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_veyra_admin(request, authorization)
    return save_retention_settings(
        delete_protected_data=body.delete_protected_data,
        retention_days=body.retention_days,
    )


@app.get("/share/image", response_class=HTMLResponse)
def image_share_landing(
    request: Request,
    image: str = Query(default=""),
    thumb: str | None = Query(default=None),
    title: str = Query(default=""),
    desc: str = Query(default=""),
    lang: str = Query(default="zh-CN"),
):
    image_url = _safe_public_share_url(request, image, fallback="/static/showcase/city-poster.jpg")
    thumb_url = _safe_public_share_url(request, thumb or image, fallback="/static/showcase/city-poster.jpg")
    page_url = str(request.url)
    safe_title = _share_text(title, "Image created in Alchemy" if lang == "en" else "Alchemy 生成图片", 48)
    safe_desc = _share_text(desc, "AI imagery created with Alchemy Media Agent." if lang == "en" else "来自 Alchemy Media Agent 的 AI 影像作品。", 88)
    save_image_url = _share_save_image_url(request, image_url=thumb_url)
    return HTMLResponse(
        _share_image_html(
            title=safe_title,
            desc=safe_desc,
            page_url=page_url,
            image_url=image_url,
            thumb_url=save_image_url,
            language=lang,
        )
    )


@app.get("/share/save-image")
def image_share_save_image(
    request: Request,
    image: str = Query(default=""),
):
    image_url = _safe_public_share_url(request, image, fallback="/static/showcase/city-poster.jpg")
    # Check before a cache hit as well as before opening source bytes. There is
    # no persisted public share grant for private V1/Lab outputs.
    _require_public_v1_share_image(image_url)
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'inline; filename="alchemy-share-image.jpg"',
    }
    if _share_source_requires_revalidation(image_url):
        # V2 visibility is decided remotely for this request. A shared mutable
        # cache file must not replace those checked bytes before FileResponse
        # eventually opens it, so return this rendition directly.
        return Response(_share_save_image_bytes(request, image_url), media_type="image/jpeg", headers=headers)
    cache_path = _share_save_image_cache_path(image_url)
    if not cache_path.exists():
        _write_share_save_image(request, image_url, cache_path)
    return FileResponse(cache_path, media_type="image/jpeg", headers=headers)


@app.get("/share/poster")
def image_share_poster(
    request: Request,
    image: str = Query(default=""),
    thumb: str | None = Query(default=None),
    title: str = Query(default="Alchemy Media Agent"),
    desc: str = Query(default="来自 Alchemy Media Agent 的 AI 影像作品。"),
    url: str | None = Query(default=None),
):
    safe_title = _share_text(title, "Alchemy Media Agent", 42)
    safe_desc = _share_text(desc, "扫码查看原图", 18)
    direct_image_url = _safe_public_share_url(request, image, fallback="/static/showcase/city-poster.jpg")
    direct_thumb_url = _safe_public_share_url(request, thumb or image, fallback="/static/showcase/city-poster.jpg")
    default_share_url = _share_image_url(
        request,
        image_url=direct_image_url,
        thumb_url=direct_thumb_url,
        title=safe_title,
        desc="来自 Alchemy Media Agent 的 AI 影像作品。",
    )
    share_url = _safe_public_share_url(request, url, fallback="/share/image") if url else default_share_url
    if "/share/save-image?" in share_url:
        _ensure_share_save_image_cached(request, share_url)
    poster = _render_share_poster(
        request=request,
        image_value=thumb or image,
        title=safe_title,
        desc=safe_desc,
        share_url=share_url,
    )
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'inline; filename="alchemy-share-poster.png"',
    }
    return StreamingResponse(BytesIO(poster), media_type="image/png", headers=headers)


@app.get("/healthz")
def healthz(request: Request):
    # The activation probe runs via docker exec on this container's loopback.
    # An ordinary health response must never count as a release attestation.
    if (request.client and request.client.host == "127.0.0.1"
            and request.headers.get("x-alchemy-readiness") == "face-integrity"
            and not any(k == "forwarded" or k.startswith("x-forwarded-") for k in request.headers)):
        return Response(status_code=204 if V3ProductApiService._doc276_face_integrity_delivery_enabled() else 503)
    return {"ok": True, "service": "custom-media-agent", "version": app.version}


@app.get("/api/v3/creative-agent/local-runtime")
def v3_local_runtime():
    if not local_runtime_descriptor_enabled():
        raise HTTPException(
            status_code=404,
            detail={"code": "v3_local_runtime_discovery_disabled", "message": "Local V3 runtime discovery is disabled."},
        )
    if not _v3_bind_host_is_loopback():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "v3_local_runtime_discovery_non_loopback",
                "message": "Local V3 runtime discovery is available only for loopback-bound development servers.",
            },
        )
    base_url = _current_local_v3_base_url()
    if not base_url:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "v3_local_runtime_base_url_unavailable",
                "message": "Local V3 runtime base URL could not be resolved.",
            },
        )
    payload = _v3_local_runtime_payload(base_url)
    return payload


async def _v3_json_payload(request: Request) -> dict:
    raw_body = await request.body()
    if not raw_body:
        return {}
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_v3_json", "message": "V3 request body must be valid UTF-8 JSON."},
        )
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_v3_payload", "message": "V3 request body must be a JSON object."},
        )
    return payload


def _v3_payload_with_veyra_owner(payload: dict, user_id: int | None) -> dict:
    if user_id is None:
        return payload
    updated = dict(payload or {})
    metadata = dict(updated.get("metadata") or {})
    metadata["veyra_user_id"] = int(user_id)
    updated["metadata"] = metadata
    return updated


_SUBMISSION_KEY_DESCRIPTION = (
    "Optional hyphenated UUID v4. Generate it once per new submission with crypto.randomUUID() "
    "or randomUUID() from node:crypto. Save and reuse the same key and request body on retries."
)
_SUBMISSION_KEY_EXAMPLE = "12345678-1234-4123-a123-1234567890ab"
_SUBMISSION_KEY_SCHEMA = {"format": "uuid", "pattern": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"}
# Document the original header at lookup time. Keep validation in
# _workbench_submission_id so legacy callers retain their diagnostic response.
SubmissionKeyPath = Annotated[str, PathParameter(
    description="Original Idempotency-Key (UUID v4). Never generate a new key for lookup.",
    json_schema_extra=_SUBMISSION_KEY_SCHEMA,
)]
SubmissionKeyHeader = Annotated[str | None, Header(
    alias="Idempotency-Key", description=_SUBMISSION_KEY_DESCRIPTION, examples=[_SUBMISSION_KEY_EXAMPLE],
    json_schema_extra=_SUBMISSION_KEY_SCHEMA,
)]


def _workbench_submission_id(key: str | None) -> str | None:
    if key is None:
        return None
    try:
        value = UUID(key)
        if value.version != 4 or str(value) != key.lower():
            raise ValueError
    except ValueError:
        raise HTTPException(422, detail={
            "code": "invalid_submission_id",
            "message": (
                "Idempotency-Key must be a UUID v4. Generate it once for a new task with crypto.randomUUID() "
                "or randomUUID() from node:crypto. "
                "Reuse the same Idempotency-Key and request body when retrying that task."
            ),
        }) from None
    return str(value)


def _v3_project_job_payload_with_auto_generate_intent(
    payload: dict,
    auto_generate_payload: dict | None,
) -> dict:
    """Carry an explicit real-render request into the preceding plan phase."""

    planning_payload = dict(payload or {})
    auto_metadata = dict((auto_generate_payload or {}).get("metadata") or {})
    if not bool(auto_metadata.get("require_real_images") or auto_metadata.get("real_image_generation")):
        return planning_payload
    metadata = dict(planning_payload.get("metadata") or {})
    metadata["require_real_images"] = True
    auto_metadata = {
        key: value
        for key, value in auto_metadata.items()
        if key in {
            "frontend_surface",
            "require_real_images",
            "requested_image_count",
            "requested_image_size",
            "advanced_reference_controls",
            "variation_mode",
            "inferred_variation_mode",
            "effective_variation_mode",
            "continuation_mode",
            "variation_mode_source",
            "has_product_reference",
            "ecommerce_text_to_image_fallback",
            "disable_visual_auto_retry",
        }
    }
    auto_metadata["require_real_images"] = True
    metadata["_v3_auto_generation_intent"] = {
        "quality_mode": str((auto_generate_payload or {}).get("quality_mode") or "standard"),
        "metadata": auto_metadata,
    }
    planning_payload["metadata"] = metadata
    return planning_payload


def _v3_auto_generation_payload_from_status(status: object) -> dict | None:
    """Recover only an explicit browser real-render request from a Job."""

    if not isinstance(status, dict) or str(status.get("status") or "").strip().lower() != "planned":
        return None
    metadata = status.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    intent = metadata.get("_v3_auto_generation_intent")
    if not isinstance(intent, dict):
        return None
    intent_metadata = intent.get("metadata")
    if not isinstance(intent_metadata, dict) or intent_metadata.get("require_real_images") is not True:
        return None
    return {
        "quality_mode": str(intent.get("quality_mode") or "standard"),
        "metadata": dict(intent_metadata),
    }


def _recover_v3_planned_auto_generation(project_id: str, status: dict) -> dict:
    """Make a lost planning-to-generation handoff observable and recoverable."""

    if str(status.get("status") or "").strip().lower() != "planned":
        return status
    job_id = str(status.get("job_id") or "").strip()
    if not job_id:
        return status
    try:
        # Public reads can lag a worker. Pick intent, state and owner from
        # the same persisted snapshot before entering normal admission.
        store = getattr(getattr(v3_route_handlers, "service", None), "job_store", None)
        saved = store.get(job_id) if store is not None else None
        if saved is None or getattr(saved.status, "value", saved.status) != "planned":
            return status
        private = saved.request.metadata or {}
        owner = private.get("veyra_user_id")
        if (not V3ProductApiService.matches_project_job(saved, project_id, job_id, owner)
                or not v3_route_handlers.project_service.project_lists_job(project_id, job_id, owner)):
            return status
        intent = _v3_auto_generation_payload_from_status({"status": "planned", "metadata": private})
        if intent is None:
            return status
        payload = getattr(saved, "background_generation_request", None) or _v3_payload_with_veyra_owner(
            intent, private.get("veyra_user_id"),
        )
        started = _start_v3_project_generation_background(project_id, job_id, payload)
        refreshed = _run_v3_handler(v3_route_handlers.get_job, job_id)
        if isinstance(refreshed, dict):
            metadata = dict(refreshed.get("metadata") or {})
            metadata["background_generation_recovered"] = bool(started)
            refreshed["metadata"] = metadata
            return refreshed
    except Exception:
        logger.exception(
            "V3 planned job generation handoff could not be recovered for project=%s job=%s",
            project_id,
            job_id,
        )
    return status


def _run_v3_handler(handler, *args, **kwargs):
    try:
        return handler(*args, **kwargs)
    except ValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_v3_request", "message": str(exc),
                    "fields": exc.errors(include_url=False, include_input=False, include_context=False)},
        )
    except TemplateActivationError as exc:
        raise HTTPException(status_code=400, detail=exc.to_detail())
    except ValueError as exc:
        if str(exc) == "image_size_conflict":
            raise HTTPException(status_code=422, detail=[
                {"loc": ["body", "image_options", "size"], "type": "v3_option_conflict"},
            ]) from exc
        if str(exc) in {"workbench_project_planning_in_progress", "workbench_submission_conflict"}:
            raise HTTPException(status_code=409, detail={"code": str(exc)}) from exc
        code = getattr(exc, "code", None)
        if code:
            raise HTTPException(
                status_code=int(getattr(exc, "v3_status_code", 400)),
                detail={"code": str(code), "message": str(exc)},
            )
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_v3_request", "message": str(exc)},
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "v3_resource_not_found", "message": str(exc).strip("'")},
        )
    except CharacterCardRuntimeUnavailable as exc:
        # A Character Card route is intentionally unavailable until the
        # existing shared Brain/Provider/Vision host is injected.  Keep this
        # a stable, non-sensitive 503 instead of leaking implementation
        # details or turning the request into a local fallback.
        raise HTTPException(
            status_code=503,
            detail={"code": getattr(exc, "code", "character_card_shared_runtime_unavailable"), "message": "Professional character assets are temporarily unavailable."},
        )


def _require_local_mcp_materialization(request: Request) -> None:
    host = str(request.client.host if request.client else "").strip().lower()
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(
            status_code=403,
            detail={"code": "mcp_materialization_local_only", "message": "MCP materialization is local-only."},
        )


async def _run_v3_handler_threaded(handler, *args):
    return await run_in_threadpool(_run_v3_handler, handler, *args)


async def _run_v3_project_header_scan(scan):
    """Run only detached project-header enumeration through a bounded worker."""

    global _v3_browse_header_admitted, _v3_browse_header_active
    enqueued_at = time.perf_counter()
    with _v3_browse_header_gate_lock:
        if _v3_browse_header_admitted >= 3:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "v3_browse_read_capacity_exceeded",
                    "message": "项目列表繁忙，请稍后重试。",
                },
                headers={"Retry-After": "1"},
            )
        _v3_browse_header_admitted += 1

    scan_ticket = {"cancel_requested": False, "started": False}

    def run_scan():
        global _v3_browse_header_active
        started_at = time.perf_counter()
        with _v3_browse_header_gate_lock:
            if scan_ticket["cancel_requested"]:
                # Keep admission occupied until ThreadPoolExecutor has
                # physically dequeued this cancelled request.
                return None
            scan_ticket["started"] = True
            _v3_browse_header_active += 1
            active = _v3_browse_header_active
            admitted = _v3_browse_header_admitted
        try:
            return scan()
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            queue_wait_ms = (started_at - enqueued_at) * 1000
            logger.debug(
                "V3 project header scan finished active=%s admitted=%s queue_wait_ms=%.1f duration_ms=%.1f",
                active,
                admitted,
                queue_wait_ms,
                duration_ms,
            )
            with _v3_browse_header_gate_lock:
                _v3_browse_header_active = max(0, _v3_browse_header_active - 1)

    try:
        future = _v3_browse_header_executor.submit(run_scan)
    except Exception:
        with _v3_browse_header_gate_lock:
            _v3_browse_header_admitted = max(0, _v3_browse_header_admitted - 1)
        raise

    def release_admission(_future):
        global _v3_browse_header_admitted
        with _v3_browse_header_gate_lock:
            _v3_browse_header_admitted = max(0, _v3_browse_header_admitted - 1)

    future.add_done_callback(release_admission)
    try:
        return await asyncio.shield(asyncio.wrap_future(future))
    except asyncio.CancelledError:
        # Future.cancel() marks a queued work item done immediately, but the
        # executor retains that item until a worker dequeues it. Releasing
        # admission here would therefore allow an unbounded physical queue.
        # Leave the item in the bounded queue and let run_scan skip it when
        # it reaches a worker; its done callback then releases admission.
        with _v3_browse_header_gate_lock:
            if not scan_ticket["started"]:
                scan_ticket["cancel_requested"] = True
        raise


def _v3_planning_failure_code(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    detail_code = str(detail.get("code") or "").strip() if isinstance(detail, dict) else ""
    return "planning_request_invalid" if detail_code == "invalid_v3_request" else "planning_unavailable"


def _v3_is_ecommerce_opaque_hold_response(response: object, *, job_id: str) -> bool:
    """Recognize only the server E32 no-Job terminal response."""

    if str(job_id or "").strip() or not isinstance(response, dict):
        return False
    metadata = response.get("metadata")
    operation = metadata.get("current_operation") if isinstance(metadata, dict) else None
    if not isinstance(operation, dict):
        return False
    actions = operation.get("next_actions")
    return (
        operation.get("state") == "ambiguous_provider_request_hold"
        and operation.get("terminal") is True
        and operation.get("pending") is False
        and actions == [{"id": "review_generation_conditions"}]
    )


_V3_JOB_BOUND_PLANNING_FAILURE_CODES = frozenset(
    {
        "source_image_required",
        "planning_job_blocked",
        "remote_brain_unavailable",
        "remote_brain_unauthorized",
        "remote_contract_invalid",
        "remote_prompt_signoff_unavailable",
        "remote_provider_error",
        "remote_provider_unavailable",
        "remote_output_count_mismatch",
        "remote_brain_skipped",
        "remote_creative_brain_required",
        "remote_creative_brain_prompt_signoff_invalid",
        "remote_creative_brain_prompt_signoff_unavailable",
        "remote_creative_brain_prompt_signoff_missing",
        "remote_creative_brain_image_set_plan_invalid",
        "remote_creative_brain_task_profile_invalid",
        "remote_creative_brain_image_set_missing",
        "remote_creative_brain_required_for_template",
    }
)


def _v3_blocked_planning_failure_code(response: object, *, job_id: str) -> str:
    """Preserve trusted preflight and job-bound failures, never raw upstream text."""

    if not isinstance(response, dict):
        return "planning_preflight_blocked"
    metadata = response.get("metadata")
    if not str(job_id or "").strip():
        operation = metadata.get("current_operation") if isinstance(metadata, dict) else None
        if isinstance(operation, dict) and operation.get("terminal") is True and operation.get("pending") is False:
            if operation.get("state") == "source_analysis_unavailable":
                code = str(operation.get("failure_code") or "")
                return code if code in SOURCE_ANALYSIS_FAILURES else "source_analysis_unavailable"
            if operation.get("state") == "needs_input":
                return "source_input_required"
        return "planning_preflight_blocked"
    if not isinstance(metadata, dict):
        return "planning_job_blocked"
    lifecycle = metadata.get("generation_lifecycle_failure")
    outcome = metadata.get("remote_creative_brain_outcome")
    candidates = []
    if isinstance(lifecycle, dict):
        candidates.extend((lifecycle.get("failure_code"), lifecycle.get("reason_code")))
    if isinstance(outcome, dict):
        candidates.append(outcome.get("reason_code"))
    for candidate in candidates:
        clean_candidate = str(candidate or "").strip()
        if clean_candidate in _V3_JOB_BOUND_PLANNING_FAILURE_CODES:
            return clean_candidate
    return "planning_job_blocked"


def _v3_blocked_planning_failure_diagnostics(response: object) -> dict | None:
    """Forward the Runtime's already-redacted Brain outcome to private storage."""

    if not isinstance(response, dict):
        return None
    metadata = response.get("metadata")
    if not isinstance(metadata, dict):
        return None
    outcome = metadata.get("remote_creative_brain_outcome")
    if not isinstance(outcome, dict):
        lifecycle = metadata.get("generation_lifecycle_failure")
        if (
            isinstance(lifecycle, dict)
            and lifecycle.get("schema_version") == "v3_generation_lifecycle_failure_v1"
            and lifecycle.get("status") == "blocked"
            and lifecycle.get("failure_family") == "remote_creative_brain"
        ):
            outcome = lifecycle.get("remote_creative_brain_outcome")
    return dict(outcome) if isinstance(outcome, dict) else None


def _run_v3_project_planning_background(
    project_id: str,
    operation_id: str,
    planning_payload: dict,
    auto_generate_payload: dict | None,
) -> None:
    key = f"{project_id}:{operation_id}"
    job_id = ""
    diagnostic_token = claude_planning_operation_id.set(operation_id)
    try:
        response = _run_v3_handler(v3_route_handlers.post_project_job, project_id, planning_payload)
        job_id = str(response.get("job_id") or "").strip() if isinstance(response, dict) else ""
        if not job_id or str(response.get("status") or "").strip().lower() == "blocked":
            _run_v3_handler(
                v3_route_handlers.fail_project_planning_operation,
                project_id,
                operation_id,
                failure_code=_v3_blocked_planning_failure_code(response, job_id=job_id),
                job_id=job_id or None,
                failure_diagnostics=_v3_blocked_planning_failure_diagnostics(response),
                ecommerce_opaque_hold_response=_v3_is_ecommerce_opaque_hold_response(
                    response,
                    job_id=job_id,
                ),
            )
            return
        _run_v3_handler(
            v3_route_handlers.complete_project_planning_operation,
            project_id,
            operation_id,
            job_id=job_id,
        )
        if isinstance(auto_generate_payload, dict):
            _start_v3_project_generation_background(project_id, job_id, auto_generate_payload)
    except Exception as exc:
        try:
            _run_v3_handler(
                v3_route_handlers.fail_project_planning_operation,
                project_id,
                operation_id,
                failure_code=_v3_planning_failure_code(exc),
                job_id=job_id or None,
            )
        except Exception:
            logger.exception(
                "V3 background planning failure could not be persisted for project=%s operation=%s",
                project_id,
                operation_id,
            )
        logger.exception(
            "V3 background project planning failed for project=%s operation=%s",
            project_id,
            operation_id,
        )
    finally:
        claude_planning_operation_id.reset(diagnostic_token)
        with _v3_background_planning_operations_lock:
            _v3_background_planning_operations.pop(key, None)


def _start_v3_project_planning_background(
    project_id: str,
    operation_id: str,
    planning_payload: dict,
    auto_generate_payload: dict | None,
) -> bool:
    key = f"{project_id}:{operation_id}"
    with _v3_background_planning_operations_lock:
        if key in _v3_background_planning_operations:
            return False
        _v3_background_planning_operations[key] = _v3_background_generation_runtime_id
    try:
        _v3_planning_executor.submit(
            _run_v3_project_planning_background,
            project_id,
            operation_id,
            dict(planning_payload or {}),
            dict(auto_generate_payload or {}) if isinstance(auto_generate_payload, dict) else None,
        )
    except Exception:
        with _v3_background_planning_operations_lock:
            _v3_background_planning_operations.pop(key, None)
        raise
    return True


def _recover_v3_interrupted_project_planning_operations() -> int:
    """Close pre-Job operations from a prior process without replaying Brain."""

    try:
        return int(_run_v3_handler(v3_route_handlers.close_interrupted_project_planning_operations) or 0)
    except Exception:
        logger.exception("V3 planning restart recovery could not close persisted operations")
        return 0


def _v3_background_generation_payload_and_continuation(
    payload: dict | None,
    *,
    job_id: str,
    background_attempt_id: str,
) -> tuple[dict, GenerateContinuation]:
    """Split a browser-shaped auto request from its trusted worker claim.

    The create/project flow persists real-render intent on the Job.  The
    follow-up Generate call therefore carries only product options; lifecycle
    claims and review/retry runtime controls enter through the explicit typed
    continuation seam.  Keeping this split here makes the in-process worker
    safe without weakening the public Generate boundary.
    """

    raw_payload = dict(payload or {})
    raw_metadata = raw_payload.get("metadata")
    if raw_metadata is None:
        metadata: dict = {}
    elif isinstance(raw_metadata, dict):
        metadata = dict(raw_metadata)
    else:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "invalid_v3_request",
                "message": "Background generation metadata must be an object.",
            },
        )

    continuation_values: dict = {
        "job_id": str(job_id),
        "background_worker_claim": True,
        "background_generation_attempt_id": str(background_attempt_id),
    }
    for key in _V3_BACKGROUND_CONTINUATION_METADATA_FIELDS:
        if key in metadata:
            continuation_values[key] = metadata.pop(key)
    for key in _V3_BACKGROUND_SERVER_MARKERS:
        metadata.pop(key, None)

    product_payload = dict(raw_payload)
    if metadata:
        product_payload["metadata"] = metadata
    else:
        product_payload.pop("metadata", None)

    try:
        generate_request = GenerateJobRequest.model_validate(product_payload)
        V3ProductApiService._assert_external_generate_metadata_clean(generate_request)
        continuation = GenerateContinuation.model_validate(continuation_values)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "invalid_v3_request",
                "message": "Background generation continuation is invalid.",
            },
        ) from exc
    return (
        generate_request.model_dump(mode="json", exclude_unset=True),
        continuation,
    )


def _run_v3_project_generation_background(
    project_id: str,
    job_id: str,
    payload: dict,
    background_attempt_id: str,
    continuation: GenerateContinuation | None = None,
    timeout_seconds: float | None = None,
    timeout_owner: str | None = None,
):
    key = f"{project_id}:{job_id}"
    result = None
    try:
        if continuation is None:
            generation_payload, continuation = _v3_background_generation_payload_and_continuation(
                payload,
                job_id=job_id,
                background_attempt_id=background_attempt_id,
            )
        elif not (
            isinstance(continuation, GenerateContinuation)
            and continuation.job_id == str(job_id)
            and continuation.background_worker_claim is True
            and continuation.background_generation_attempt_id == str(background_attempt_id)
        ):
            raise ValueError("background_generation_continuation_binding_invalid")
        else:
            generation_payload = dict(payload or {})
        # The executor queue is intentionally not part of the Provider
        # deadline.  A queued job remains PLANNED until this worker actually
        # claims it; only then does the lifecycle become GENERATING and its
        # watchdog begin counting down.
        claim = _run_v3_handler(
            v3_route_handlers.mark_project_job_generating,
            project_id,
            job_id,
            background_attempt_id=background_attempt_id,
            background_timeout_seconds=timeout_seconds,
            background_timeout_owner=timeout_owner,
            background_runtime_id=_v3_background_generation_runtime_id,
        )
        if isinstance(claim, dict) and claim.get("status") == "blocked":
            return
        _start_v3_project_generation_watchdog(
            project_id,
            job_id,
            background_attempt_id,
            timeout_seconds,
        )
        result = _run_v3_handler(
            v3_route_handlers.post_project_job_generate,
            project_id,
            job_id,
            generation_payload,
            trusted_continuation=continuation,
        )
    except Exception as exc:
        detail = getattr(exc, "detail", None)
        detail_code = str(detail.get("code") or "") if isinstance(detail, dict) else ""
        failure_code = (
            "post_generation_review_finalization_failed"
            if detail_code == "post_generation_review_finalization_failed"
            else "background_generation_request_invalid"
            if detail_code == "invalid_v3_request"
            else "background_generation_worker_error"
        )
        try:
            _run_v3_handler(
                v3_route_handlers.mark_project_job_generation_worker_failed,
                project_id,
                job_id,
                background_attempt_id=background_attempt_id,
                failure_code=failure_code,
            )
        except Exception:
            logger.exception(
                "V3 background project failure could not be persisted for project=%s job=%s",
                project_id,
                job_id,
            )
        logger.exception("V3 background project generation failed for project=%s job=%s", project_id, job_id)
    finally:
        next_task = None
        owner_id = None
        with _v3_background_generation_jobs_lock:
            if _v3_background_generation_jobs.get(key) == background_attempt_id:
                _v3_background_generation_jobs.pop(key, None)
                watchdog = _v3_background_generation_watchdogs.pop(key, None)
                if watchdog is not None:
                    watchdog.cancel()
            if _v3_background_generation_live_attempts.get(key) == background_attempt_id:
                _v3_background_generation_live_attempts.pop(key, None)
            if _v3_background_generation_owner_by_job.get(key):
                owner_id = _v3_background_generation_owner_by_job.pop(key, None)
                if _v3_background_generation_owner_active.get(owner_id) == key:
                    _v3_background_generation_owner_active.pop(owner_id, None)
                    next_task = _reserve_next_v3_background_owner_job_locked(owner_id)
        if owner_id and next_task is not None:
            _submit_v3_background_generation_task(next_task, owner_id)
    metadata = result.get("metadata") if isinstance(result, dict) else None
    billing = (metadata or {}).get("image_billing") or {}
    # The wallet has already marked exhausted retries or insufficient funds
    # for manual resumption. Only a recoverable pending debit needs a wakeup.
    if billing.get("status") == "pending" and not billing.get("resume_required"):
        from app.services.image_recovery import tasks

        async def continue_payment(identifier: str) -> bool:
            return await _recover_v3_pending_settlement(identifier, from_attempt=background_attempt_id)

        tasks.notify_from_worker("v3", job_id, continue_payment)


def _v3_bounded_background_output_count(payload: dict | None) -> int:
    """Return the number of provider renders planned for one generation pass.

    GPT Image 2 requests are materialized one role at a time so each image can
    retain its own prompt and reference contract.  The background watchdog
    therefore cannot treat a multi-image job as though it contained just one
    upstream request.
    """

    metadata = dict((payload or {}).get("metadata") or {})
    raw_count = metadata.get("requested_image_count")
    if raw_count is None or raw_count == "":
        raw_count = (payload or {}).get("requested_image_count")
    try:
        return max(1, min(4, int(raw_count or 1)))
    except (TypeError, ValueError):
        return 1


def _v3_bounded_background_visual_retry_count(payload: dict | None) -> int:
    """Mirror the public bounded quality-retry contract for watchdog sizing."""

    request = dict(payload or {})
    metadata = dict(request.get("metadata") or {})
    if bool(metadata.get("disable_visual_auto_retry")):
        return 0
    quality_mode = str(request.get("quality_mode") or "standard").strip().lower()
    mode_limit = {"standard": 1, "strict": 2, "explore": 0}.get(quality_mode, 1)
    if quality_mode == "explore" and bool(metadata.get("enable_visual_auto_retry_in_explore")):
        mode_limit = 1
    requested = metadata.get("max_visual_retry_attempts")
    if requested is None or requested == "":
        return mode_limit
    try:
        return max(0, min(int(requested), mode_limit))
    except (TypeError, ValueError):
        return mode_limit


def _v3_gateway_managed_background_timeout_seconds(payload: dict | None = None) -> float | None:
    if not bool(getattr(settings, "openai_image_gateway_managed_failover", False)):
        return None
    # The provider boundary applies to one upstream render.  V3 deliberately
    # serializes role-specific images so their prompts and reference bindings
    # remain independent, and a bounded visual retry can add one or two full
    # passes.  Budget the whole known plan; otherwise a later valid render can
    # land on disk after the lifecycle has already been terminally blocked.
    render_count = _v3_bounded_background_output_count(payload)
    retry_count = _v3_bounded_background_visual_retry_count(payload)
    provider_request_budget = render_count * (1 + retry_count)
    provider_timeout = float(settings.openai_image_gateway_managed_failover_timeout_seconds)
    if bridge_wait_enabled():
        provider_timeout = _v3_bridge_background_render_timeout(gateway_managed=True)
    brain_budget = _v3_background_brain_budget_seconds(payload)
    # This watchdog is only a recovery boundary when the lower transport never
    # returns.  Keep a small one-time conversion margin rather than shortening
    # every individual gateway request.
    return max(1.0, brain_budget + (provider_timeout * provider_request_budget) + 15.0)


def _v3_background_brain_budget_seconds(payload: dict | None = None) -> float:
    """Reserve the configured Brain deadline before the image-provider budget."""

    metadata = dict((payload or {}).get("metadata") or {})
    requires_real_images = bool(metadata.get("require_real_images") or metadata.get("real_image_generation"))
    if not requires_real_images:
        return 0.0
    try:
        configured = float(settings.v3_llm_brain_execution_budget_seconds)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, configured)


def _v3_background_request_is_high_resolution(payload: dict | None = None) -> bool:
    metadata = dict((payload or {}).get("metadata") or {})
    values = [
        metadata.get("requested_image_size"),
        (payload or {}).get("requested_image_size"),
    ]
    for value in values:
        normalized = str(value or "").strip().lower().replace(" ", "")
        if normalized in {"2k", "4k"}:
            return True
        if "x" not in normalized:
            continue
        try:
            width_text, height_text = normalized.split("x", 1)
            if max(int(width_text), int(height_text)) >= 2048:
                return True
        except ValueError:
            continue
    return False


def _v3_background_request_has_reference_conditioning(job_id: str | None, payload: dict | None = None) -> bool:
    metadata = dict((payload or {}).get("metadata") or {})
    if bool(metadata.get("has_product_reference")) or bool(metadata.get("reference_files")):
        return True
    if not job_id:
        return False
    try:
        record = v3_route_handlers.service.job_store.get(job_id)
    except Exception:
        logger.exception("V3 background timeout could not inspect provider reference conditioning for job=%s", job_id)
        return True
    if record is None:
        return True
    if record.request.uploaded_asset_ids:
        return True
    record_metadata = dict(record.request.metadata or {})
    project_context = record_metadata.get("project_context_snapshot")
    if isinstance(project_context, dict) and any(
        project_context.get(key)
        for key in (
            "selected_output_assets",
            "selected_reference_assets",
            "uploaded_reference_assets",
            "selected_visual_references",
            "strong_reference_bindings",
            "strong_reference_continuation_plan",
        )
    ):
        return True
    frozen_binding_set = record_metadata.get("frozen_visual_asset_binding_set")
    if isinstance(frozen_binding_set, dict) and bool(frozen_binding_set.get("bindings")):
        return True
    return any(
        record_metadata.get(key)
        for key in (
            "visual_asset_library_reference_assets",
            "visual_asset_library_formal_face_chain_bindings",
        )
    )


def _v3_bridge_background_render_timeout(*, gateway_managed: bool) -> float:
    # The frozen plan may choose high resolution or reference conditioning after
    # the worker is claimed. Size the outer watchdog for either case.
    ordinary_timeout = (
        max(660.0, settings.openai_image_gateway_managed_failover_timeout_seconds)
        if gateway_managed
        else max(settings.openai_image_request_timeout_seconds, settings.openai_image_edit_request_timeout_seconds)
    )
    return bridge_provider_timeout_seconds(
        max(ordinary_timeout, settings.openai_image_high_resolution_timeout_seconds),
        gateway_managed=gateway_managed,
    )


def _v3_background_generation_timeout_plan(
    job_id: str | None,
    payload: dict | None = None,
) -> tuple[float | None, str | None]:
    """Return the server-owned deadline for one real background generation."""

    if bool(getattr(settings, "openai_image_gateway_managed_failover", False)):
        return _v3_gateway_managed_background_timeout_seconds(payload), "gateway"

    metadata = dict((payload or {}).get("metadata") or {})
    if not bool(metadata.get("require_real_images") or metadata.get("real_image_generation")):
        return None, None
    if str(getattr(settings, "default_image_provider", "") or "").strip().lower() != "openai_gpt_image":
        return None, None

    render_count = _v3_bounded_background_output_count(payload)
    retry_count = _v3_bounded_background_visual_retry_count(payload)
    if bridge_wait_enabled():
        provider_timeout = _v3_bridge_background_render_timeout(gateway_managed=False)
    elif _v3_background_request_is_high_resolution(payload):
        provider_timeout = float(settings.openai_image_high_resolution_timeout_seconds)
    elif _v3_background_request_has_reference_conditioning(job_id, payload):
        provider_timeout = float(settings.openai_image_edit_request_timeout_seconds)
    else:
        provider_timeout = float(settings.openai_image_request_timeout_seconds)
    provider_timeout = max(provider_timeout, 285.0)
    provider_request_budget = render_count * (1 + retry_count)
    brain_budget = _v3_background_brain_budget_seconds(payload)
    return max(1.0, brain_budget + (provider_timeout * provider_request_budget) + 15.0), "direct_provider"


def _timeout_v3_project_generation_background(
    project_id: str,
    job_id: str,
    background_attempt_id: str,
    timeout_seconds: float,
) -> None:
    key = f"{project_id}:{job_id}"
    with _v3_background_generation_jobs_lock:
        if _v3_background_generation_jobs.get(key) != background_attempt_id:
            return
    try:
        _run_v3_handler(
            v3_route_handlers.mark_project_job_generation_timed_out,
            project_id,
            job_id,
            background_attempt_id=background_attempt_id,
            timeout_seconds=timeout_seconds,
        )
    except Exception:
        logger.exception("V3 background watchdog failed for project=%s job=%s", project_id, job_id)
    finally:
        with _v3_background_generation_jobs_lock:
            if _v3_background_generation_jobs.get(key) == background_attempt_id:
                _v3_background_generation_jobs.pop(key, None)
                _v3_background_generation_watchdogs.pop(key, None)


def _start_v3_project_generation_watchdog(
    project_id: str,
    job_id: str,
    background_attempt_id: str,
    timeout_seconds: float | None,
) -> None:
    if timeout_seconds is None:
        return
    watchdog = threading.Timer(
        timeout_seconds,
        _timeout_v3_project_generation_background,
        args=(project_id, job_id, background_attempt_id, timeout_seconds),
    )
    watchdog.daemon = True
    key = f"{project_id}:{job_id}"
    with _v3_background_generation_jobs_lock:
        if _v3_background_generation_jobs.get(key) != background_attempt_id:
            return
        _v3_background_generation_watchdogs[key] = watchdog
        watchdog.start()


def _reserve_next_v3_background_owner_job_locked(owner_id: str) -> tuple | None:
    pending = _v3_background_generation_pending_by_owner.get(owner_id)
    while pending:
        task = pending.popleft()
        project_id, job_id, _, attempt_id, *_ = task
        key = f"{project_id}:{job_id}"
        if (
            _v3_background_generation_jobs.get(key) != attempt_id
            or _v3_background_generation_live_attempts.get(key) != attempt_id
        ):
            continue
        _v3_background_generation_owner_active[owner_id] = key
        return task
    _v3_background_generation_pending_by_owner.pop(owner_id, None)
    return None


def _fail_v3_background_submission(task: tuple, owner_id: str) -> tuple | None:
    project_id, job_id, _, attempt_id, _, timeout_seconds, timeout_owner = task
    key = f"{project_id}:{job_id}"
    try:
        # Submission failed before a worker could claim the job. Use the
        # existing terminal worker-failure contract, but first persist the
        # claim so the attempt remains auditable.
        _run_v3_handler(
            v3_route_handlers.mark_project_job_generating,
            project_id,
            job_id,
            background_attempt_id=attempt_id,
            background_timeout_seconds=timeout_seconds,
            background_timeout_owner=timeout_owner,
            background_runtime_id=_v3_background_generation_runtime_id,
        )
        _run_v3_handler(
            v3_route_handlers.mark_project_job_generation_worker_failed,
            project_id,
            job_id,
            background_attempt_id=attempt_id,
            failure_code="background_generation_worker_error",
        )
    except Exception:
        logger.exception(
            "V3 background generation submission failure could not be persisted for project=%s job=%s",
            project_id,
            job_id,
        )

    with _v3_background_generation_jobs_lock:
        if _v3_background_generation_jobs.get(key) == attempt_id:
            _v3_background_generation_jobs.pop(key, None)
        if _v3_background_generation_live_attempts.get(key) == attempt_id:
            _v3_background_generation_live_attempts.pop(key, None)
        _v3_background_generation_owner_by_job.pop(key, None)
        if _v3_background_generation_owner_active.get(owner_id) == key:
            _v3_background_generation_owner_active.pop(owner_id, None)
            return _reserve_next_v3_background_owner_job_locked(owner_id)
    return None


def _submit_v3_background_generation_task(
    task: tuple,
    owner_id: str,
    *,
    raise_on_initial_failure: bool = False,
) -> None:
    current = task
    initial_failure: Exception | None = None
    while current is not None:
        project_id, job_id, worker_payload, attempt_id, continuation, timeout_seconds, timeout_owner = current
        try:
            _v3_generation_executor.submit(
                _run_v3_project_generation_background,
                project_id,
                job_id,
                worker_payload,
                attempt_id,
                continuation,
                timeout_seconds,
                timeout_owner,
            )
        except Exception as exc:
            logger.exception(
                "V3 background generation could not be submitted for project=%s job=%s",
                project_id,
                job_id,
            )
            if initial_failure is None:
                initial_failure = exc
            current = _fail_v3_background_submission(current, owner_id)
            continue
        if initial_failure is not None and raise_on_initial_failure:
            raise initial_failure
        return
    if initial_failure is not None and raise_on_initial_failure:
        raise initial_failure


def _start_v3_project_generation_background(
    project_id: str, job_id: str, payload: dict, *, resume_review: bool = False,
) -> bool:
    key = f"{project_id}:{job_id}"
    metadata = dict((payload or {}).get("metadata") or {})
    if not v3_route_handlers.project_service.project_lists_job(project_id, job_id, metadata.get("veyra_user_id")):
        return False
    owner_id = str(metadata.get("veyra_user_id") or "").strip() or "__anonymous__"
    background_attempt_id = uuid4().hex
    worker_payload, continuation = _v3_background_generation_payload_and_continuation(
        payload,
        job_id=job_id,
        background_attempt_id=background_attempt_id,
    )
    if resume_review:
        continuation = continuation.model_copy(update={"resume_finalizing_review": True})
    timeout_seconds, timeout_owner = _v3_background_generation_timeout_plan(job_id, payload)
    task = (
        project_id,
        job_id,
        worker_payload,
        background_attempt_id,
        continuation,
        timeout_seconds,
        timeout_owner,
    )
    with _v3_background_generation_jobs_lock:
        if key in _v3_background_generation_jobs or key in _v3_background_generation_live_attempts:
            return False
        admit = getattr(getattr(v3_route_handlers, "service", None), "admit_background_batch", None)
        if admit is not None:
            options = dict(worker_payload.get("metadata") or {}, require_real_images=True)
            if "disable_visual_auto_retry" in metadata:
                options["disable_visual_auto_retry"] = continuation.disable_visual_auto_retry
            if _run_v3_handler(admit, project_id, job_id, {**worker_payload, "metadata": options}) is False:
                return False
        _v3_background_generation_jobs[key] = background_attempt_id
        _v3_background_generation_live_attempts[key] = background_attempt_id
        _v3_background_generation_owner_by_job[key] = owner_id
        if owner_id in _v3_background_generation_owner_active:
            _v3_background_generation_pending_by_owner.setdefault(owner_id, deque()).append(task)
            return True
        _v3_background_generation_owner_active[owner_id] = key
    _submit_v3_background_generation_task(task, owner_id, raise_on_initial_failure=True)
    return True


def _v3_interrupted_paid_single(record) -> bool:
    """A paid result can finish delivery without permission to generate a batch."""
    if not V3ProductApiService._billing_owns_finalization(record):
        return False
    md = record.request.metadata
    watchdog = md.get("background_generation_watchdog")
    bill = record.account_image_billing
    return bool(
        record.background_generation_request is None and record.generation_result is not None
        and bill.charged and bill.code is None and not bill.auto_retry_exhausted
        and bill.unit_price is not None and len(bill.output_ids) == 1
        and record.planning_result and len(record.planning_result.generation_plans) == 1
        and md.get("project_mode") and md.get("project_id") and md.get("veyra_user_id") == bill.user_id
        and not md.get("render_bridge_primary_cancel_requested")
        and isinstance(watchdog, dict) and watchdog.get("runtime_id")
        and watchdog["runtime_id"] != _v3_background_generation_runtime_id
        and watchdog.get("background_attempt_id")
        and watchdog["background_attempt_id"] == md.get("background_generation_attempt_id")
    )


async def _recover_v3_pending_settlement(job_id: str, *, from_attempt: str | None = None) -> bool:
    """Use the wallet's existing cooldown and job key, without a browser GET."""
    service = v3_route_handlers.service
    record = await asyncio.to_thread(service.job_store.get, job_id)
    if (not record or not service._billing_owns_finalization(record)
            or record.account_image_billing.auto_retry_exhausted
            or record.generation_result is None or record.account_image_billing.code not in {None, "wallet_unavailable"}):
        return False
    md = record.request.metadata
    # A settlement-only worker never takes ownership of the generating attempt.
    # Its failed debit cannot create another background retry loop.
    if from_attempt and (md.get("background_generation_attempt_id") != from_attempt
                         or record.account_image_billing.code != "wallet_unavailable"):
        return False
    owner = record.account_image_billing.user_id
    if (not md.get("project_id") or md.get("veyra_user_id") != owner
            or md.get("render_bridge_primary_cancel_requested")):
        return False
    if record.background_generation_request:
        if record.background_generation_request["metadata"].get("veyra_user_id") != owner:
            return False
    elif not _v3_interrupted_paid_single(record):
        return False
    if await asyncio.to_thread(service.account_image_billing_retry_owner, job_id) != owner:
        return True
    _start_v3_project_generation_background(md["project_id"], job_id, {"metadata": {"veyra_user_id": owner}})
    return False


def _recover_v3_interrupted_background_generations() -> int:
    """Restore paid delivery or verified local batches, never replay unproven attempts."""

    job_store = v3_route_handlers.service.job_store
    scan = getattr(job_store, "iter_recovery_records", None) or getattr(job_store, "iter_all_records", None)
    try:
        records = scan() if callable(scan) else job_store.list_recent(limit=100)
    except Exception:
        logger.exception("V3 background restart recovery could not list persisted jobs")
        return 0

    recovered = 0
    try:
        for record in records:
            if record.status == ProductJobStatusValue.PLANNED and getattr(record, "background_generation_request", None):
                try:
                    project_id = str(record.request.metadata.get("project_id") or "")
                    payload = v3_route_handlers.service.interrupted_batch_payload(record, project_id)
                    if payload is not None:
                        recovered += int(_start_v3_project_generation_background(project_id, record.job_id, payload))
                except Exception:
                    logger.exception("V3 could not restore queued batch job=%s", record.job_id)
                continue
            if record.status not in {ProductJobStatusValue.GENERATING, ProductJobStatusValue.FINALIZING}:
                continue
            metadata = dict(record.request.metadata)
            watchdog = metadata.get("background_generation_watchdog")
            admitted = getattr(record, "background_generation_request", None)
            # The provider timeout may have been disabled. A committed charge
            # still needs its original output sealed after a process restart.
            paid_single = not admitted and _v3_interrupted_paid_single(record)
            if not isinstance(watchdog, dict) or not (watchdog.get("enabled") or admitted or paid_single):
                continue
            attempt_id = str(watchdog.get("background_attempt_id") or "")
            project_id = str(metadata.get("project_id") or "")
            prior_runtime_id = str(watchdog.get("runtime_id") or "")
            if not attempt_id or not project_id or prior_runtime_id == _v3_background_generation_runtime_id:
                continue
            if (admitted or paid_single) and prior_runtime_id:
                try:
                    # interrupted_batch_payload can persist a state transition. Validate
                    # membership before that write, independently for each restart candidate.
                    owner = metadata.get("veyra_user_id")
                    if (not V3ProductApiService.matches_project_job(record, project_id, record.job_id, owner)
                            or not v3_route_handlers.project_service.project_lists_job(project_id, record.job_id, owner)):
                        continue
                    if v3_route_handlers.service._billing_owns_finalization(record):
                        from app.services.image_recovery import tasks

                        tasks.watch("v3", record.job_id, _recover_v3_pending_settlement, immediate=True)
                        continue
                    payload = v3_route_handlers.service.interrupted_batch_payload(record, project_id)
                    if payload is not None:
                        recovered += int(_start_v3_project_generation_background(
                            project_id, record.job_id, payload,
                            resume_review=record.status == ProductJobStatusValue.FINALIZING,
                        ))
                        continue
                except Exception:
                    logger.exception("V3 could not verify interrupted batch job=%s", record.job_id)
            try:
                status = _run_v3_handler(
                    v3_route_handlers.mark_project_job_generation_worker_failed,
                    project_id,
                    record.job_id,
                    background_attempt_id=attempt_id,
                    failure_code="background_generation_process_restarted",
                )
            except Exception:
                logger.exception(
                    "V3 background restart recovery could not close project=%s job=%s",
                    project_id,
                    record.job_id,
                )
                continue
            failure = status.get("metadata", {}).get("generation_lifecycle_failure", {}) if isinstance(status, dict) else {}
            if isinstance(failure, dict) and failure.get("failure_code") == "background_generation_process_restarted":
                recovered += 1
    except Exception:
        logger.exception("V3 background restart recovery stopped while streaming persisted jobs")
    return recovered


app.on_event("startup")(start_account_client)
app.on_event("shutdown")(close_account_client)


def _log_startup_time(phase: str, started: float) -> None:
    logging.getLogger("uvicorn.error").info(
        "alchemy_startup phase=%s elapsed_ms=%.0f", phase, (time.monotonic() - started) * 1000,
    )


@app.on_event("startup")
def _recover_interrupted_v1_and_lab_work_on_startup() -> None:
    started = time.monotonic()
    try:
        jobs = repository.recover_interrupted_jobs()
        lab_sessions = lab_store.recover_interrupted_sessions()
    except Exception:
        logger.exception("V1/Lab restart recovery failed before serving requests")
        raise
    _log_startup_time("v1_lab_interrupted", started)
    if jobs or lab_sessions:
        logger.warning(
            "Closed interrupted V1 work: jobs=%s lab_sessions=%s; providers were not replayed.",
            jobs,
            lab_sessions,
        )


@app.on_event("startup")
async def _start_image_recovery() -> None:
    started = time.monotonic()
    from app.services.image_recovery import start
    await start()
    _log_startup_time("image_recovery", started)


@app.on_event("shutdown")
async def _stop_image_recovery() -> None:
    from app.services.image_recovery import tasks
    await tasks.close()


@app.on_event("startup")
def _recover_v3_interrupted_background_generations_on_startup() -> None:
    started = time.monotonic()
    _write_v3_local_runtime_descriptor()
    recovered_planning = _recover_v3_interrupted_project_planning_operations()
    _log_startup_time("v3_planning", started)
    if recovered_planning:
        logger.warning(
            "V3 restart recovery closed %s interrupted planning operation(s) without replay.",
            recovered_planning,
        )
    started = time.monotonic()
    recovered = _recover_v3_interrupted_background_generations()
    _log_startup_time("v3_jobs", started)
    if recovered:
        logger.warning(
            "V3 restart recovery handled %s interrupted background generation attempt(s).",
            recovered,
        )


def _mark_v3_background_generation_response(response: dict, *, started: bool) -> dict:
    if not isinstance(response, dict):
        return response
    metadata = dict(response.get("metadata") or {})
    metadata["background_generation_started"] = bool(started)
    metadata["background_generation_pending"] = bool(started or response.get("status") != "blocked")
    response["metadata"] = metadata
    return response


def _should_run_v3_project_generation_background(payload: dict) -> bool:
    return payload.get("sync_wait") is not True and payload.get("force_sync") is not True


def _v3_generation_payload_without_transport_controls(payload: dict) -> dict:
    controls = {"async_background", "sync_wait", "force_sync"}
    product_payload = {key: value for key, value in dict(payload or {}).items() if key not in controls}
    try:
        # Validate before a background worker claims the job.  Otherwise an
        # invalid public payload can be discovered only after the lifecycle is
        # marked ``generating`` and wrongly terminalize a job that never made
        # a provider request.
        # Preserve the public request's sparse shape: the service supplies
        # defaults, while the background worker should not receive a synthetic
        # empty metadata object merely because the route validated it.
        generate_request = GenerateJobRequest.model_validate(product_payload)
        V3ProductApiService._assert_external_generate_metadata_clean(generate_request)
        return generate_request.model_dump(mode="json", exclude_unset=True)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_v3_request", "message": str(exc)},
        ) from exc


@app.get("/api/v3/creative-agent/scenarios")
def v3_scenarios_endpoint(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return _run_v3_handler(v3_route_handlers.get_scenarios)


@app.get("/api/v3/creative-agent/scenarios/photography/photographer-profiles")
def v3_photographer_profiles_endpoint(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return _run_v3_handler(v3_route_handlers.get_photographer_profiles)


@app.get("/api/v3/creative-agent/history")
async def v3_history_endpoint(request: Request, limit: int = 20, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if await _v3_is_admin_request(request, user_id):
        user_id = None
    return await _run_v3_handler_threaded(v3_route_handlers.get_history, limit, user_id)


@app.get("/api/v3/creative-agent/projects")
async def v3_projects_endpoint(
    request: Request,
    limit: int = 20,
    cursor: str | None = None,
    view: str = "full",
    authorization: str = Header(default=""),
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if await _v3_is_admin_request(request, user_id):
        user_id = None
    project_headers = None
    if str(view or "").strip().lower() == "summary":
        project_store = getattr(v3_route_handlers.project_service, "project_store", None)
        header_reader = getattr(project_store, "list_project_headers", None)
        if callable(header_reader):
            project_headers = await _run_v3_project_header_scan(header_reader)
            return _run_v3_handler(
                v3_route_handlers.get_projects,
                limit,
                user_id,
                cursor,
                view,
                project_headers=project_headers,
            )
    return _run_v3_handler(v3_route_handlers.get_projects, limit, user_id, cursor, view)


@app.get("/api/v3/creative-agent/project-outputs")
async def v3_project_outputs_endpoint(
    request: Request,
    limit: int = 60,
    compact: bool = True,
    project_id: str | None = None,
    surface: str | None = None,
    project_ids: str | None = None,
    cover_only: bool = False,
    authorization: str = Header(default=""),
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if await _v3_is_admin_request(request, user_id):
        user_id = None
    requested_project_ids = None
    if project_ids is not None:
        requested_project_ids = list(dict.fromkeys(
            value.strip()
            for value in str(project_ids).split(",")
            if value.strip()
        ))[:100]
    surface_name = str(surface or "").strip().lower()
    if project_id and surface_name != "delivery_preview":
        # The scoped gallery also reconciles project state. Keep it on
        # the detail lane, including histories too large for browse workers.
        return await asyncio.get_running_loop().run_in_executor(
            _v3_project_detail_executor, _run_v3_handler,
            v3_route_handlers.get_project_outputs, limit, user_id, compact,
            project_id, surface, requested_project_ids,
        )
    if _v3_browse_compute is not None and surface_name not in {"home_preview", "delivery_preview"}:
        try:
            return await run_output_browse(
                v3_route_handlers.project_service, _v3_browse_compute,
                limit=limit, owner_user_id=user_id, compact=compact,
                project_id=project_id, surface=surface, project_ids=requested_project_ids,
            )
        except (BrowseCapacityExceeded, BrowseComputeUnavailable) as exc:
            raise HTTPException(
                status_code=503,
                detail={"code": "v3_browse_read_capacity_exceeded", "message": "Project images are busy; please retry."},
                headers={"Retry-After": "1"},
            ) from exc
        except Exception as exc:
            # Preserve the existing V3 public error mapper without rerunning
            # a handler that may already have performed owner-side writes.
            def raise_original():
                raise exc
            return _run_v3_handler(raise_original)
    return await _run_v3_handler_threaded(
        v3_route_handlers.get_project_outputs,
        limit,
        user_id,
        compact,
        project_id,
        surface,
        requested_project_ids,
        cover_only,
    )


@app.get("/api/v3/creative-agent/workbench-projects")
async def v3_workbench_projects_endpoint(request: Request, authorization: str = Header(default="")):
    owner = _require_veyra_user_if_enabled(request, authorization)
    if owner is None:
        return {"projects": []}
    data = await _run_v3_handler_threaded(v3_route_handlers.get_projects, 24, owner, None, "summary")
    projects = []
    for project in data.get("projects", []):
        if project.get("primary_template_id") != "general_template":
            continue
        row = {"id": project["project_id"], "title": project["title"]}
        general = (project.get("generation_preferences") or {}).get("general") or {}
        preferences = {key: general[key] for key in ("variation_mode", "requested_image_count", "requested_image_size") if key in general}
        if preferences:
            row["generation_preferences"] = preferences
        projects.append(row)
        if len(projects) == 12:
            break
    return {"projects": projects}


def _submission_resource_id(prefix: str, owner: int | None, key: str) -> str:
    return prefix + hashlib.sha256(f"{owner}:{key}".encode()).hexdigest()[:32]


def _submission_receipt(**ids: str) -> JSONResponse:
    return JSONResponse(ids, headers={"Cache-Control": "private, no-store"})


def _require_submission_project(project_id: str, owner: int | None) -> None:
    project = v3_route_handlers.project_service.project_store.get_project(project_id)
    if project is None or _positive_int_or_none(project.metadata.get("veyra_user_id")) != owner:
        raise HTTPException(404, detail={"code": "v3_resource_not_found"})


@app.get("/api/v3/creative-agent/order-ownership")
async def v3_order_ownership(request: Request, parent_id: ownership.OrderID,
                             task_id: ownership.OrderID | None = None,
                             operation_id: ownership.OrderID | None = None,
                             proof: ownership.OrderProof = "key", key: ownership.OrderKey = None):
    owner, key = ownership.principal(request, "v3", proof, key)
    try:
        operation = await run_in_threadpool(
            v3_route_handlers.project_service.verify_project_job_receipt,
            parent_id, task_id, owner, key, operation_id,
        )
    except (KeyError, ValueError):
        raise ownership.unavailable() from None
    if not operation:
        raise ownership.unavailable()
    operation_id, job_id = operation
    return ownership.verified("v3", proof, job_id, parent_id=parent_id, operation_id=operation_id)


@app.get("/api/v3/creative-agent/project-submissions/{key}")
def v3_project_submission(key: SubmissionKeyPath, request: Request, authorization: str = Header(default="")):
    owner = _veyra_user_id_from_request(request, authorization)
    project_id = _submission_resource_id("project_wb_", owner, _workbench_submission_id(key))
    _require_submission_project(project_id, owner)
    return _submission_receipt(project_id=project_id)


@app.get("/api/v3/creative-agent/projects/{project_id}/job-submissions/{key}")
def v3_job_submission(project_id: str, key: SubmissionKeyPath, request: Request, authorization: str = Header(default="")):
    owner = _veyra_user_id_from_request(request, authorization)
    _require_submission_project(project_id, owner)
    receipt = _run_v3_handler(
        v3_route_handlers.project_service.lookup_project_job_submission, project_id, _workbench_submission_id(key),
    )
    if receipt.get("job_id"):
        _check_v3_project_job(project_id, receipt["job_id"], owner)
    return _submission_receipt(**receipt)


@app.post("/api/v3/creative-agent/projects")
async def v3_create_project_endpoint(
    request: Request, authorization: str = Header(default=""), idempotency_key: SubmissionKeyHeader = None,
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    payload = _v3_payload_with_veyra_owner(payload, user_id)
    submission = _workbench_submission_id(idempotency_key)
    return _run_v3_handler(
        v3_route_handlers.post_projects, payload,
        project_id=_submission_resource_id("project_wb_", user_id, submission) if submission else None,
        validate_new=lambda: _require_v3_uploaded_assets_visible(request, payload.get("uploaded_asset_ids"), authorization),
    )


@app.get("/api/v3/creative-agent/projects/{project_id}")
async def v3_get_project_endpoint(
    project_id: str,
    request: Request,
    view: str = "full",
    authorization: str = Header(default=""),
    read_only: bool = False,
):
    user_id = await _require_v3_project_read_visible(request, project_id, authorization)
    if read_only or str(view or "").strip().lower() == "summary":
        response = await _run_v3_handler_threaded(
            v3_route_handlers.get_project,
            project_id,
            user_id,
            view,
        )
        return response
    return await asyncio.get_running_loop().run_in_executor(
        _v3_project_detail_executor, _read_full_v3_project, project_id, user_id, view,
    )


def _read_full_v3_project(project_id: str, user_id: int | None, view: str):
    response = _run_v3_handler(v3_route_handlers.get_project, project_id, user_id, view)
    project = response.get("project") if isinstance(response, dict) else None
    job_ids = project.get("job_ids") if isinstance(project, dict) else None
    job_id = str(job_ids[-1] or "").strip() if isinstance(job_ids, list) and job_ids else ""
    if job_id and v3_route_handlers.project_service.has_project_job(project_id, job_id, user_id):
        status = _run_v3_handler(v3_route_handlers.get_job, job_id)
        # A cross-account admin inspection remains read-only: do not let
        # opening another account's project trigger background generation.
        if user_id is not None or not settings.veyra_auth_enabled:
            _recover_v3_planned_auto_generation(project_id, status)
    return response


@app.get("/api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}")
async def v3_get_project_planning_operation_endpoint(
    project_id: str,
    operation_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    owner = await _require_v3_project_read_visible(request, project_id, authorization)
    operation = await _run_v3_handler_threaded(
        v3_route_handlers.get_project_planning_operation,
        project_id,
        operation_id,
    )
    if operation.get("job_id"):
        if owner is None and settings.veyra_auth_enabled:  # read-only admin on another account's project
            owner = await run_in_threadpool(_v3_project_owner_id, project_id)
        await run_in_threadpool(_check_v3_project_job, project_id, operation["job_id"], owner)
    return operation


@app.post("/api/v3/creative-agent/projects/{project_id}/archive")
def v3_archive_project_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.post_project_archive, project_id)


@app.delete("/api/v3/creative-agent/projects/{project_id}")
async def v3_delete_project_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_project_delete_visible(request, project_id, authorization)
    # Full reads can persist reconciled metadata. A delete must not race that
    # write and let a stale read recreate the project.
    return await asyncio.get_running_loop().run_in_executor(
        _v3_project_detail_executor, _run_v3_handler, v3_route_handlers.delete_project, project_id,
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/timeline")
async def v3_project_timeline_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    user_id = await _require_v3_project_read_visible(request, project_id, authorization)
    return await asyncio.get_running_loop().run_in_executor(
        _v3_project_detail_executor, _run_v3_handler,
        v3_route_handlers.get_project_timeline, project_id, user_id,
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/context")
async def v3_project_context_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    user_id = await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_project_context, project_id, user_id)


@app.get("/api/v3/creative-agent/visual-assets")
async def v3_visual_assets_endpoint(request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if await _v3_is_admin_request(request, user_id):
        return _run_v3_handler(v3_route_handlers.get_visual_assets_for_admin)
    return _run_v3_handler(v3_route_handlers.get_visual_assets, _v3_visual_asset_owner_scope(user_id))


@app.post("/api/v3/creative-agent/visual-assets")
async def v3_create_visual_asset_endpoint(request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_assets,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.get("/api/v3/creative-agent/visual-assets/{visual_asset_id}")
async def v3_get_visual_asset_endpoint(visual_asset_id: str, request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if await _v3_is_admin_request(request, user_id):
        return _run_v3_handler(v3_route_handlers.get_visual_asset_for_admin, visual_asset_id)
    return _run_v3_handler(
        v3_route_handlers.get_visual_asset,
        visual_asset_id,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.post("/api/v3/creative-agent/visual-assets/{visual_asset_id}/prepare")
async def v3_prepare_visual_asset_endpoint(
    visual_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_asset_prepare,
        visual_asset_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.post("/api/v3/creative-agent/visual-assets/{visual_asset_id}/activate")
async def v3_activate_visual_asset_endpoint(
    visual_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_asset_activate,
        visual_asset_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.post("/api/v3/creative-agent/visual-assets/{visual_asset_id}/character-card/prepare")
async def v3_prepare_visual_asset_character_card_endpoint(
    visual_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    """Prepare one explicit Character Card stage through the shared host."""

    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_asset_character_card_prepare,
        visual_asset_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.post("/api/v3/creative-agent/visual-assets/{visual_asset_id}/character-card/activate")
async def v3_activate_visual_asset_character_card_endpoint(
    visual_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    """Activate a reviewed Character Card module after explicit confirmation."""

    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_asset_character_card_activate,
        visual_asset_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.post("/api/v3/creative-agent/visual-assets/{visual_asset_id}/archive")
async def v3_archive_visual_asset_endpoint(
    visual_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_visual_asset_archive,
        visual_asset_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/visual-asset-bindings")
async def v3_project_visual_asset_bindings_endpoint(
    project_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_project_visual_asset_bindings, project_id)


@app.post("/api/v3/creative-agent/projects/{project_id}/visual-asset-bindings")
async def v3_create_project_visual_asset_binding_endpoint(
    project_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_project_visual_asset_binding,
        project_id,
        payload,
        _v3_visual_asset_owner_scope(user_id),
    )


@app.delete("/api/v3/creative-agent/projects/{project_id}/visual-asset-bindings/{binding_id}")
async def v3_delete_project_visual_asset_binding_endpoint(
    project_id: str,
    binding_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.delete_project_visual_asset_binding,
        project_id,
        binding_id,
        payload,
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/people-assets")
async def v3_project_people_assets_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_project_people_assets, project_id)


@app.post("/api/v3/creative-agent/projects/{project_id}/people-assets")
async def v3_create_project_people_asset_endpoint(
    project_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_people_asset, project_id, payload)


@app.get("/api/v3/creative-agent/projects/{project_id}/people-assets/{people_asset_id}")
async def v3_get_project_people_asset_endpoint(
    project_id: str,
    people_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_project_people_asset, project_id, people_asset_id)


@app.post("/api/v3/creative-agent/projects/{project_id}/people-assets/{people_asset_id}/prepare")
async def v3_prepare_project_people_asset_endpoint(
    project_id: str,
    people_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_project_people_asset_prepare,
        project_id,
        people_asset_id,
        payload,
    )


@app.post("/api/v3/creative-agent/projects/{project_id}/people-assets/{people_asset_id}/activate")
async def v3_activate_project_people_asset_endpoint(
    project_id: str,
    people_asset_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(
        v3_route_handlers.post_project_people_asset_activate,
        project_id,
        people_asset_id,
        payload,
    )


@app.post("/api/v3/creative-agent/projects/{project_id}/references")
async def v3_project_reference_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    if str(payload.get("source_type") or "").strip().lower() == "uploaded":
        _require_v3_uploaded_assets_visible(request, [payload.get("asset_ref_id")], authorization)
    return _run_v3_handler(v3_route_handlers.post_project_reference, project_id, payload)


@app.patch("/api/v3/creative-agent/projects/{project_id}/references/{reference_id}")
async def v3_project_reference_update_endpoint(
    project_id: str,
    reference_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.patch_project_reference, project_id, reference_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/references/{reference_id}/remove")
async def v3_project_reference_remove_endpoint(
    project_id: str,
    reference_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_reference_remove, project_id, reference_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/feedback")
async def v3_project_feedback_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_feedback, project_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/brand-memory/proposal")
async def v3_project_brand_memory_proposal_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_brand_memory_proposal, project_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/brand-memory/confirm")
async def v3_project_brand_memory_confirm_endpoint(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_brand_memory_confirm, project_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/outputs/{output_id}/unselect")
async def v3_project_output_unselect_endpoint(
    project_id: str,
    output_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_output_unselect, project_id, output_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/outputs/{output_id}/reject")
async def v3_project_output_reject_endpoint(
    project_id: str,
    output_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_output_reject, project_id, output_id, payload)


@app.get("/api/v3/creative-agent/projects/{project_id}/continuity-anchor")
async def v3_get_continuity_anchor(project_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_project_continuity_anchor, project_id)


@app.post("/api/v3/creative-agent/projects/{project_id}/continuity-anchor/bind")
async def v3_bind_continuity_anchor(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_continuity_anchor, project_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/continuity-anchor/unbind")
async def v3_unbind_continuity_anchor(project_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_continuity_anchor_unbind, project_id, payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/jobs")
async def v3_create_project_job_endpoint(
    project_id: str,
    request: Request,
    authorization: str = Header(default=""),
    idempotency_key: Annotated[str | None, Header(
        alias="Idempotency-Key",
        description=f"{_SUBMISSION_KEY_DESCRIPTION} Applies to active project templates with auto_generate.",
        examples=[_SUBMISSION_KEY_EXAMPLE],
        json_schema_extra=_SUBMISSION_KEY_SCHEMA,
    )] = None,
):
    user_id = _require_v3_project_visible(request, project_id, authorization)
    payload = await _v3_json_payload(request)
    check_v3_request(payload)
    auto_generate_payload = payload.get("auto_generate") if isinstance(payload.get("auto_generate"), dict) else {}
    asset_ids = [
        *(payload.get("uploaded_asset_ids") if isinstance(payload.get("uploaded_asset_ids"), list) else []),
        *(auto_generate_payload.get("uploaded_asset_ids") if isinstance(auto_generate_payload.get("uploaded_asset_ids"), list) else []),
    ]
    payload = _v3_payload_with_veyra_owner(payload, user_id)
    auto_generate_payload = payload.pop("auto_generate", None)
    planning_payload = _v3_project_job_payload_with_auto_generate_intent(
        payload,
        auto_generate_payload if isinstance(auto_generate_payload, dict) else None,
    )
    # Preserve the established synchronous Product Job API for explicit
    # programmatic planning calls. Browser creation always carries
    # ``auto_generate`` and therefore receives the durable pre-Job lifecycle
    # below before it can wait on a slow remote Brain response.
    if not isinstance(auto_generate_payload, dict):
        _require_v3_uploaded_assets_visible(request, asset_ids, authorization)
        return await _run_v3_handler_threaded(
            v3_route_handlers.post_project_job,
            project_id,
            planning_payload,
        )
    submission = _workbench_submission_id(idempotency_key)
    generate_payload = _v3_payload_with_veyra_owner(dict(auto_generate_payload), user_id)
    operation = _run_v3_handler(
        v3_route_handlers.begin_project_planning_operation,
        project_id,
        planning_payload,
        submission_id=submission,
        auto_generate=generate_payload,
        validate_new=lambda: _require_v3_uploaded_assets_visible(request, asset_ids, authorization),
    )
    replayed = operation.pop("workbench_replayed", False)
    if operation.get("job_id"):
        await run_in_threadpool(_check_v3_project_job, project_id, operation["job_id"], user_id)
    started = not replayed and not operation.get("terminal") and _start_v3_project_planning_background(
        project_id,
        str(operation.get("operation_id") or ""),
        planning_payload,
        generate_payload,
    )
    # Keyed submissions use the same optional job ID as lookup_project_job_submission.
    # The original unkeyed MCP response has always included the empty string.
    receipt = {
        "status": "planning" if not operation.get("terminal") else operation["state"],
        "api_namespace": API_NAMESPACE,
        "ui_entry_route": f"{API_NAMESPACE}/projects/{project_id}",
        "metadata": {
            "current_operation": operation,
            "background_planning_started": bool(started),
            "background_planning_pending": not operation.get("terminal"),
        },
    }
    if not submission or operation.get("job_id"):
        receipt["job_id"] = operation.get("job_id", "")
    return receipt


@app.post("/api/v3/creative-agent/projects/{project_id}/jobs/{parent_job_id}/ecommerce-slots/{slot_id}/continuations")
async def v3_create_ecommerce_slot_continuation_endpoint(
    project_id: str,
    parent_job_id: str,
    slot_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_v3_project_visible(request, project_id, authorization)
    payload = _v3_payload_with_veyra_owner(await _v3_json_payload(request), user_id)
    return await _run_v3_handler_threaded(
        v3_route_handlers.post_project_ecommerce_slot_continuation,
        project_id,
        parent_job_id,
        slot_id,
        payload,
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/jobs/{root_job_id}/ecommerce-slots/{slot_id}/delivery")
async def v3_get_ecommerce_slot_delivery_endpoint(
    project_id: str,
    root_job_id: str,
    slot_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(
        v3_route_handlers.get_project_ecommerce_slot_delivery,
        project_id,
        root_job_id,
        slot_id,
    )


@app.post("/api/v3/creative-agent/projects/{project_id}/jobs/{parent_job_id}/photography-roles/{role_id}/continuations")
async def v3_create_photography_role_continuation_endpoint(
    project_id: str,
    parent_job_id: str,
    role_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    user_id = _require_v3_project_visible(request, project_id, authorization)
    payload = _v3_payload_with_veyra_owner(await _v3_json_payload(request), user_id)
    return await _run_v3_handler_threaded(
        v3_route_handlers.post_project_photography_role_continuation,
        project_id,
        parent_job_id,
        role_id,
        payload,
    )


@app.get("/api/v3/creative-agent/projects/{project_id}/jobs/{root_job_id}/photography-roles/{role_id}/delivery")
async def v3_get_photography_role_delivery_endpoint(
    project_id: str,
    root_job_id: str,
    role_id: str,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_v3_project_read_visible(request, project_id, authorization)
    return _run_v3_handler(
        v3_route_handlers.get_project_photography_role_delivery,
        project_id,
        root_job_id,
        role_id,
    )


@app.post("/api/v3/creative-agent/projects/{project_id}/jobs/{job_id}/generate")
async def v3_generate_project_job_endpoint(
    project_id: str,
    job_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    authorization: str = Header(default=""),
):
    user_id = await _require_v3_project_job(request, project_id, job_id, authorization)
    payload = await _v3_json_payload(request)
    check_v3_request(payload)
    _require_v3_uploaded_assets_visible(request, payload.get("uploaded_asset_ids"), authorization)
    payload = _v3_payload_with_veyra_owner(payload, user_id)
    generation_payload = _v3_generation_payload_without_transport_controls(payload)
    if _should_run_v3_project_generation_background(payload):
        started = _start_v3_project_generation_background(project_id, job_id, generation_payload)
        response = _run_v3_handler(v3_route_handlers.get_job, job_id)
        return _mark_v3_background_generation_response(response, started=started)
    return await _run_v3_handler_threaded(v3_route_handlers.post_project_job_generate, project_id, job_id, generation_payload)


@app.post("/api/v3/creative-agent/projects/{project_id}/jobs/{job_id}/select")
async def v3_select_project_job_endpoint(project_id: str, job_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_project_job(request, project_id, job_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_project_job_select, project_id, job_id, payload)


@app.post("/api/v3/creative-agent/uploads")
async def v3_create_upload_endpoint(request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_uploads, payload, owner_user_id=user_id)


@app.get("/api/v3/creative-agent/mcp-materializations/{handoff_id}")
def v3_get_mcp_materialization_endpoint(handoff_id: str, request: Request):
    _require_local_mcp_materialization(request)
    return _run_v3_handler(v3_route_handlers.get_mcp_materialization, handoff_id)


@app.post("/api/v3/creative-agent/mcp-materializations/{handoff_id}/submit")
async def v3_submit_mcp_materialization_endpoint(handoff_id: str, request: Request):
    _require_local_mcp_materialization(request)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_mcp_materialization_submit, handoff_id, payload)


@app.put("/api/v3/creative-agent/uploads/{asset_id}/content")
async def v3_put_upload_content_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_uploaded_asset_visible(request, asset_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.put_upload_content, asset_id, payload)


@app.post("/api/v3/creative-agent/uploads/{asset_id}/complete")
def v3_complete_upload_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_v3_uploaded_asset_visible(request, asset_id, authorization)
    return _run_v3_handler(v3_route_handlers.post_upload_complete, asset_id)


@app.get("/api/v3/creative-agent/uploads/{asset_id}")
async def v3_get_upload_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_uploaded_asset_read_visible(request, asset_id, authorization)
    return _run_v3_handler(v3_route_handlers.get_upload, asset_id)


@app.get("/api/v3/creative-agent/uploads/{asset_id}/content")
async def v3_get_upload_content_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_uploaded_asset_read_visible(request, asset_id, authorization)
    content = v3_route_handlers.service.read_uploaded_asset_content(asset_id)
    if content is None:
        raise HTTPException(status_code=404, detail={"code": "v3_asset_content_not_found", "message": "Uploaded asset content not found."})
    data, media_type = content
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/v3/creative-agent/outputs/{output_id}/download")
async def v3_output_download_endpoint(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_output_read_visible(request, output_id, authorization)
    resolved = v3_output_store.file_for_variant(output_id, "download")
    if resolved is None:
        raise HTTPException(status_code=404, detail={"code": "v3_output_not_found", "message": "Generated V3 output not found."})
    path, media_type, filename = resolved
    if verification_requested(request):
        return await verified_original(path, filename=filename)
    return FileResponse(
        path,
        media_type=media_type,
        filename=filename,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.get("/api/v3/creative-agent/outputs/{output_id}/preview")
async def v3_output_preview_endpoint(
    output_id: str,
    request: Request,
    authorization: str = Header(default=""),
    format: str = "",
):
    await _require_v3_output_read_visible(request, output_id, authorization)
    wants_webp = format == "webp"
    if wants_webp:
        resolved = await run_in_threadpool(v3_output_store.file_for_browser_preview, output_id)
    else:
        resolved = v3_output_store.file_for_variant(output_id, "preview")
    if resolved is None:
        raise HTTPException(status_code=404, detail={"code": "v3_output_not_found", "message": "Generated V3 output preview not found."})
    path, media_type, _filename = resolved
    cache_control = "private, no-store" if wants_webp and media_type != "image/webp" else "private, max-age=3600"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": cache_control})


@app.get("/api/v3/creative-agent/outputs/{output_id}/thumbnail")
async def v3_output_thumbnail_endpoint(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_output_read_visible(request, output_id, authorization)
    resolved = await run_in_threadpool(v3_output_store.file_for_browser_thumbnail, output_id)
    if resolved is None:
        raise HTTPException(status_code=404, detail={"code": "v3_output_not_found", "message": "Generated V3 output thumbnail not found."})
    path, media_type, _filename = resolved
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/v3/creative-agent/jobs")
async def v3_create_job_endpoint(request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    payload = await _v3_json_payload(request)
    _require_v3_uploaded_assets_visible(request, payload.get("uploaded_asset_ids"), authorization)
    payload = _v3_payload_with_veyra_owner(payload, user_id)
    return await _run_v3_handler_threaded(v3_route_handlers.post_jobs, payload)


@app.get("/api/v3/creative-agent/jobs/{job_id}")
async def v3_get_job_endpoint(
    job_id: str, request: Request, authorization: str = Header(default=""), read_only: bool = False,
    view: str = "full",
):
    owner_user_id = await _require_v3_job_read_visible(request, job_id, authorization)
    if read_only or view == "compact":
        # Receipt recovery cannot run the watchdog or activate a planned handoff.
        snapshot = await _run_v3_handler_threaded(v3_route_handlers.read_job_status, job_id)
        return compact_job_snapshot(snapshot) if view == "compact" else snapshot
    status = await _run_v3_handler_threaded(v3_route_handlers.get_job, job_id)
    metadata = status.get("metadata") if isinstance(status, dict) else None
    project_id = str(metadata.get("project_id") or "").strip() if isinstance(metadata, dict) else ""
    if (project_id and status.get("status") == "planned"
            and (owner_user_id is not None or not settings.veyra_auth_enabled)):
        return await run_in_threadpool(_recover_v3_planned_auto_generation, project_id, status)
    return status


@app.post("/api/v3/creative-agent/jobs/{job_id}/resume")
async def v3_resume_settlement(job_id: str, request: Request, authorization: str = Header(default="")):
    owner = await run_in_threadpool(_require_v3_job_visible, request, job_id, authorization)
    if not owner or not await run_in_threadpool(v3_route_handlers.service.resume_account_settlement, job_id, owner):
        raise HTTPException(409, detail={"code": "settlement_not_paused"})
    return await _run_v3_handler_threaded(v3_route_handlers.get_job, job_id)


def _v3_public_export(job_id: str, payload: dict, owner: int | None, include_review: bool) -> dict:
    # The product export alone decides formal delivery. Review-only siblings
    # use the existing project visibility rules and never enter generated_assets.
    def mismatch():
        raise HTTPException(409, detail={"code": "delivery_identity_mismatch"})

    def public_asset(item):
        output_id = item.get("output_id") if isinstance(item, dict) else None
        if (not isinstance(output_id, str) or not re.fullmatch(r"(?!alk_|awb_)[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", output_id)
                or item.get("job_id") not in (None, job_id) or output_id in seen):
            mismatch()
        seen.add(output_id)
        return {"output_id": output_id, "download_url": f"/api/v3/creative-agent/outputs/{output_id}/download"}

    source = payload.get("manifest") or {}
    if not isinstance(source, dict) or any(row.get("job_id") not in (None, job_id) for row in (payload, source)):
        mismatch()
    seen = set()
    assets = []
    manifest = {"job_id": job_id, "generated_assets": assets}
    for item in source.get("generated_assets") or []:
        public = public_asset(item)
        if item.get("review_status") in ("pass", "warning", "manual_review", "not_evaluated"):
            public["review_status"] = item["review_status"]
        assets.append(public)
    if not include_review or not source:
        return {"manifest": manifest}

    service = v3_route_handlers.service
    record = service.get_job_record(job_id)
    if not record:
        return {"manifest": manifest}
    if record.job_id != job_id:
        mismatch()
    if service._billing_owns_finalization(record):
        raise HTTPException(409, detail={"code": "delivery_pending"})
    project_id = record.request.metadata.get("project_id")
    if not project_id:
        return {"manifest": manifest}
    if any(row.get("project_id") not in (None, project_id) for row in (source, payload, *source.get("generated_assets", []))):
        mismatch()
    manifest["project_id"] = project_id
    projects = v3_route_handlers.project_service
    project = projects.project_store.get_project(project_id)
    if not project or job_id not in project.job_ids:
        return {"manifest": manifest}
    if project.project_id != project_id:
        mismatch()
    outputs = list(service.output_store.list_by_job(job_id))
    if any(row.job_id != job_id for row in outputs):
        mismatch()
    if not outputs:
        return {"manifest": manifest}
    # Only read this job. The project gallery can reconcile unrelated operations.
    status = service.get_job(job_id, read_only=True)
    if status.job_id != job_id:
        mismatch()
    if (status.metadata.get("image_billing") or {}).get("status") == "pending" or status.metadata.get("delivery_settling"):
        raise HTTPException(409, detail={"code": "delivery_pending"})
    reviews = projects._project_review_output_items(
        project.model_copy(update={"job_ids": [job_id]}), owner_user_id=owner, compact=True,
        limit=len(outputs), output_records_by_job={job_id: outputs},
        job_status_by_id={job_id: status}, job_record_by_id={job_id: record}, final_items=assets,
    )
    indexed = {row.output_id for row in outputs}
    manifest["review_items"] = []
    for item in reviews:
        if item.get("job_id") != job_id or item.get("output_id") not in indexed:
            mismatch()
        public = public_asset(item)
        reason = item.get("review_reason")
        if isinstance(reason, str) and reason:
            public["review_reason"] = reason[:500]
        manifest["review_items"].append(public)
    return {"manifest": manifest}


@app.get("/api/v3/creative-agent/jobs/{job_id}/export")
async def v3_export_job_endpoint(job_id: str, request: Request, authorization: str = Header(default=""),
                                 include_review: bool = False):
    owner = await _require_v3_job_read_visible(request, job_id, authorization)
    payload = await _run_v3_handler_threaded(v3_route_handlers.get_job_export, job_id)
    if not include_review and not getattr(request.state, "alchemy_api_key_id", None):
        return payload
    return await run_in_threadpool(_v3_public_export, job_id, payload, owner, include_review)



@app.get("/api/v3/creative-agent/jobs/{job_id}/export/download")
async def v3_export_job_download_endpoint(job_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v3_job_read_visible(request, job_id, authorization)
    payload = _run_v3_handler(v3_route_handlers.get_job_export_download, job_id)
    filename = quote(payload.get("filename") or f"v3_export_{job_id}.json")
    return Response(
        content=payload.get("content") or "{}",
        media_type=payload.get("content_type") or "application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/v3/creative-agent/jobs/{job_id}/generate")
async def v3_generate_job_endpoint(job_id: str, request: Request, authorization: str = Header(default="")):
    user_id = await run_in_threadpool(_require_v3_job_visible, request, job_id, authorization)
    payload = await _v3_json_payload(request)
    check_v3_request(payload)
    _require_v3_uploaded_assets_visible(request, payload.get("uploaded_asset_ids"), authorization)
    payload = _v3_payload_with_veyra_owner(payload, user_id)
    return await _run_v3_handler_threaded(v3_route_handlers.post_generate, job_id, payload)


@app.post("/api/v3/creative-agent/jobs/{job_id}/render-bridge/cancel")
async def v3_cancel_primary_bridge_endpoint(job_id: str, request: Request, authorization: str = Header(default="")):
    user_id = await run_in_threadpool(_require_v3_job_visible, request, job_id, authorization)
    try:
        return await v3_route_handlers.service.cancel_primary_bridge_generation(job_id, owner_user_id=user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."}) from None


@app.post("/api/v3/creative-agent/jobs/{job_id}/select")
async def v3_select_job_endpoint(job_id: str, request: Request, authorization: str = Header(default="")):
    await run_in_threadpool(_require_v3_job_visible, request, job_id, authorization)
    payload = await _v3_json_payload(request)
    return _run_v3_handler(v3_route_handlers.post_select, job_id, payload)


@app.get("/api/lab/modules")
def list_lab_modules_endpoint(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return list_lab_modules()


@app.get("/api/lab/rare-style-explorer/styles")
def list_rare_style_explorer_styles(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return list_style_presets()


@app.post("/api/lab/rare-style-explorer/styles/search")
async def search_rare_style_explorer_styles(body: SearchLabStylesRequest, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    presets = list_style_presets()["styles"]
    return await search_lab_styles(body, presets)


def _lab_media_links(item: dict, output_id: str | None) -> None:
    # Return only paths a Lab-only credential can actually follow. The old
    # thumbnail alias maps to Lab's public preview, never to the original.
    if not output_id:
        match = re.fullmatch(r"/(?:v1|api/lab)/outputs/([a-zA-Z0-9_-]+)/download", item.get("url") or "")
        output_id = match[1] if match else None
    if output_id and re.fullmatch(r"[a-zA-Z0-9_-]+", output_id):
        base = f"/api/lab/outputs/{output_id}"
        item.update(url=base+"/download", thumbnail_url=base+"/preview", preview_url=base+"/preview")


async def _lab_result(request: Request, session) -> dict:
    if getattr(getattr(request, "state", None), "alchemy_api_key_id", None) and getattr(session, "variants", None):
        session = session.model_copy(deep=True)
        for variant in session.variants:
            if variant.asset:
                _lab_media_links(variant.asset, variant.asset.get("output_id"))
    return {"session": await public_exploration_session_with_bridge_status(session), "board": comparison_board(session)}


@app.get("/api/lab/history")
async def list_alchemy_lab_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=HISTORY_PAGE_MAX),
    offset: Annotated[int, Query(ge=0)] = 0,
    include_mock: bool = Query(default=False),
    authorization: str = Header(default=""),
):
    context = await _veyra_history_context(request, authorization)
    history = await _run_sqlite_read_api_call(
        list_lab_history,
        limit=limit,
        offset=offset,
        include_mock=include_mock,
        veyra_user_id=context.get("user_id"),
        is_admin=context.get("is_admin", False),
    )
    if context.get("delegated"):
        for item in history["items"]:
            _lab_media_links(item, item.get("id"))
    return history


@app.post("/api/lab/uploads")
def create_lab_upload_endpoint(body: CreateLabUploadRequest, request: Request, authorization: str = Header(default="")):
    user_id = _veyra_user_id_from_request(request, authorization)
    return create_lab_upload(body, veyra_user_id=user_id)


@app.put("/api/lab/uploads/{asset_id}/content")
def put_lab_upload_content_endpoint(asset_id: str, body: LabAssetContentUploadRequest, request: Request, authorization: str = Header(default="")):
    _require_lab_upload_visible(request, asset_id, authorization)
    asset = store_lab_upload_content(asset_id, body)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "lab_asset_not_found", "message": "Reference image not found."})
    if asset.status == "failed":
        error = asset.error or {}
        raise HTTPException(
            status_code=400,
            detail={"code": error.get("code") or "invalid_lab_asset", "message": error.get("message") or "Reference image is invalid."},
        )
    return asset


@app.post("/api/lab/uploads/{asset_id}/complete")
def complete_lab_upload_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_lab_upload_visible(request, asset_id, authorization)
    asset = complete_lab_upload(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "lab_asset_not_found", "message": "Reference image not found."})
    return asset


@app.get("/api/lab/uploads/{asset_id}")
def get_lab_upload_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_lab_upload_visible(request, asset_id, authorization)
    asset = get_lab_upload(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "lab_asset_not_found", "message": "Reference image not found."})
    return asset


@app.get("/api/lab/uploads/{asset_id}/content")
def get_lab_upload_content_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_lab_upload_visible(request, asset_id, authorization)
    content = read_lab_upload_content(asset_id)
    if not content:
        raise HTTPException(status_code=404, detail={"code": "lab_asset_content_not_found", "message": "Reference image content not found."})
    data, media_type = content
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/lab/rare-style-explorer/history")
async def list_rare_style_explorer_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=HISTORY_PAGE_MAX),
    offset: Annotated[int, Query(ge=0)] = 0,
    include_mock: bool = Query(default=False),
    authorization: str = Header(default=""),
):
    return await list_alchemy_lab_history(request=request, limit=limit, offset=offset, include_mock=include_mock, authorization=authorization)


@app.post("/api/lab/rare-style-explorer/sessions")
async def create_rare_style_explorer_session(
    body: ExplorationRequest,
    request: Request,
    authorization: str = Header(default=""),
    idempotency_key: SubmissionKeyHeader = None,
):
    user_id = _veyra_user_id_from_request(request, authorization)
    submission_id = _workbench_submission_id(idempotency_key)
    try:
        options = {}
        if submission_id is not None:
            options["submission_id"] = submission_id
        if body.reference_assets and getattr(request.state, "alchemy_api_key_id", None):
            options["require_owned_references"] = True
        session = await create_exploration_session(body, veyra_user_id=user_id, **options)
    except LabReferencePolicyError as exc:
        status = {"lab_reference_not_found": 404, "lab_reference_forbidden": 403}.get(exc.code, 422)
        index = exc.detail.get("index")
        loc = ["body", "reference_assets"] + ([index, "asset_id"] if type(index) is int else [])
        raise HTTPException(status, detail={"code": exc.code, "fields": [{"type": exc.code, "loc": loc}]}) from exc
    except LabSubmissionConflict as exc:
        raise HTTPException(409, detail={"code": "lab_submission_conflict"}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_exploration_request", "message": str(exc)}) from exc
    except SQLiteStorageBusy as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "storage_busy", "message": "Storage is busy; retry shortly."},
            headers={"Retry-After": "1"},
        ) from exc
    return {**await _lab_result(request, session), "async": session.status not in {"completed", "partial_success", "failed"}}


@app.get("/api/lab/order-ownership")
async def lab_order_ownership(request: Request, task_id: ownership.OrderID,
                              proof: ownership.OrderProof = "key", key: ownership.OrderKey = None):
    owner, key = ownership.principal(request, "lab", proof, key)
    sid = await _run_sqlite_api_call(ownership.verify_lab, repository, lab_store, owner, task_id, key)
    if not sid:
        raise ownership.unavailable()
    return ownership.verified("lab", proof, sid)


@app.get("/api/lab/rare-style-explorer/submissions/{submission_id}")
async def get_rare_style_submission(submission_id: SubmissionKeyPath, request: Request, authorization: str = Header(default="")):
    """Read a lost acknowledgement without creating a session or scheduling work."""
    owner = _veyra_user_id_from_request(request, authorization)
    key = _workbench_submission_id(submission_id)
    session = await _run_sqlite_api_call(get_lab_submission, key, owner)
    if not session:
        raise HTTPException(status_code=404, detail={"code": "exploration_submission_not_found"})
    return await _lab_result(request, session)


@app.get("/api/lab/rare-style-explorer/sessions/{session_id}")
async def get_rare_style_explorer_session(session_id: str, request: Request, authorization: str = Header(default="")):
    context = await _veyra_history_context(request, authorization)
    session = await _run_sqlite_api_call(
        get_exploration_session,
        session_id,
        veyra_user_id=context.get("user_id"),
        is_admin=context.get("is_admin", False),
    )
    if not session:
        raise HTTPException(status_code=404, detail={"code": "exploration_session_not_found", "message": "Exploration session not found."})
    return await _lab_result(request, session)


@app.post("/api/lab/rare-style-explorer/sessions/{session_id}/resume")
async def resume_lab_settlement(session_id: str, request: Request, authorization: str = Header(default=""),
                                job_id: Annotated[str | None, Query(description=(
                                    "Pass the confirmed paused child job_id exactly once. Required for every "
                                    "multi-image session, even if only one image remains. Optional for legacy single images."
                                ))] = None):
    from app.services.alchemy_lab import publish_lab_settlement
    from app.services.image_recovery import settlement_paused

    context = await _veyra_history_context(request, authorization)
    owner = context.get("user_id")
    session = await _run_sqlite_api_call(get_exploration_session, session_id, veyra_user_id=owner, is_admin=False)
    if not session or not owner or session.veyra_user_id != owner:
        raise HTTPException(404, detail={"code": "exploration_session_not_found"})
    # A delayed confirmation must never drift to the next paused child.
    # Only a session that has always contained one variant has an implicit target.
    if (job_id is None and len(session.variants) > 1
            or request is not None and len(request.query_params.getlist("job_id")) > 1):
        raise HTTPException(409, detail={"code": "lab_settlement_target_required"})
    current = next((v for v in session.variants if v.status not in {"succeeded", "failed"}), None)
    metadata = (current.provider_metadata or {}) if current else {}
    child_id = metadata.get("job_id")
    if (not session.primary_transport or session.status != "running" or not current
            or current.status != "running" or not child_id
            or (job_id is not None and job_id != child_id)):
        raise HTTPException(409, detail={"code": "settlement_not_paused"})
    job = await _run_sqlite_api_call(repository.get_job, child_id)
    prefix = f"lab:{session.id}:{current.id}:attempt:"
    if (not settlement_paused(job) or job.id != child_id
            or job.session_id != f"ses_{session.id}"
            or not str(job.idempotency_key).startswith(prefix)
            or ("attempt" in metadata and job.idempotency_key != prefix + str(metadata["attempt"]))):
        raise HTTPException(409, detail={"code": "settlement_not_paused"})
    debit = job.raw_response_summary["primary_image_transport"]["debit"]
    if debit.get("user_id") != owner or debit.get("reference_id") != child_id:
        raise HTTPException(409, detail={"code": "settlement_not_paused"})
    from app.services.primary_image_transport import resume_primary_job
    settled = await resume_primary_job(job.id, settlement_owner=owner)
    session = await publish_lab_settlement(session.id, current.id, settled, owner)
    return await _lab_result(request, session)


@app.post("/api/lab/rare-style-explorer/sessions/{session_id}/cancel")
async def cancel_primary_lab_session(session_id: str, request: Request, authorization: str = Header(default="")):
    context = await _veyra_history_context(request, authorization)
    session = await _run_sqlite_api_call(get_exploration_session, session_id, veyra_user_id=context.get("user_id"), is_admin=False)
    if not session or (settings.veyra_auth_enabled and session.veyra_user_id != context.get("user_id")):
        raise HTTPException(status_code=404, detail={"code": "exploration_session_not_found"})
    if not session.primary_transport:
        raise HTTPException(status_code=409, detail={"code": "primary_transport_not_owned"})
    from app.services.alchemy_lab import cancel_primary_exploration_session
    from app.services.primary_image_transport import PrimaryFinalizationInProgress
    try:
        canceled = await cancel_primary_exploration_session(session.id)
        return await _lab_result(request, canceled)
    except PrimaryFinalizationInProgress:
        raise HTTPException(status_code=409, detail={"code": "primary_finalization_in_progress"}) from None


@app.post("/api/lab/rare-style-explorer/sessions/{session_id}/favorites")
async def update_rare_style_explorer_favorites(
    session_id: str,
    body: FavoriteSelection,
    request: Request,
    authorization: str = Header(default=""),
):
    context = await _veyra_history_context(request, authorization)
    session = await _run_sqlite_api_call(
        update_favorites,
        session_id,
        body,
        veyra_user_id=context.get("user_id"),
        is_admin=context.get("is_admin", False),
    )
    if not session:
        raise HTTPException(status_code=404, detail={"code": "exploration_session_not_found", "message": "Exploration session not found."})
    return await _lab_result(request, session)


@app.api_route("/api/v2/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy_v2_api(path: str, request: Request):
    return await _proxy_v2_request(path, request)


def _veyra_login_url(target: str) -> str:
    base_url = (settings.veyra_login_base_url or "https://aiself.vip").rstrip("/")
    callback = "/_veyra/return?" + urlencode({"target": target})
    return base_url + "/login?" + urlencode({"redirect": callback})


def _veyra_page_gate(request: Request, *, target: str) -> RedirectResponse | None:
    if not settings.veyra_auth_enabled or not settings.veyra_require_ui_auth:
        return None
    if request.query_params.get("ticket"):
        return None
    token = _veyra_session_token_from_request(request)
    if token:
        try:
            verify_session_token(token)
            return None
        except VeyraAuthUnauthorized:
            pass
        except (VeyraAuthDisabled, VeyraAuthMisconfigured) as exc:
            raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
        except VeyraAuthError as exc:
            raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra auth failed."}) from exc
    return RedirectResponse(_veyra_login_url(target), status_code=307)


def _veyra_session_token_from_request(request: Request, authorization: str = "") -> str:
    scheme, _, token = str(authorization or "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return str(request.cookies.get(settings.veyra_session_cookie_name) or "").strip()


def _veyra_user_id_from_request(request: Request, authorization: str = "") -> int | None:
    # Set only by the access-key middleware after existing-account validation.
    api_owner = getattr(getattr(request, "state", None), "alchemy_api_user_id", None)
    if type(api_owner) is int and api_owner > 0:
        return api_owner
    if not settings.veyra_auth_enabled:
        return None
    token = _veyra_session_token_from_request(request, authorization)
    if not token:
        raise HTTPException(status_code=401, detail={"error_code": "veyra_session_required", "message": "Veyra session is required."})
    try:
        return verify_session_token(token)
    except VeyraAuthUnauthorized as exc:
        raise HTTPException(status_code=401, detail={"error_code": exc.code, "message": "Veyra session is invalid."}) from exc
    except (VeyraAuthDisabled, VeyraAuthMisconfigured) as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
    except VeyraAuthError as exc:
        raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra auth failed."}) from exc


def _require_veyra_user_if_enabled(request: Request, authorization: str = "") -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    return _veyra_user_id_from_request(request, authorization)


async def _require_v1_session_access(
    request: Request,
    session_id: str,
    authorization: str = "",
    *,
    write: bool = False,
    job=None,
) -> int | None:
    """Enforce session ownership independently from image-history visibility."""
    if not settings.veyra_auth_enabled and not getattr(request.state, "alchemy_api_key_id", None):
        return None
    context = await _veyra_history_context(request, authorization)
    session = repository.get_session(session_id)
    if (session is None or session.id != session_id
            or context.get("delegated") and (
                session_product(session_id, session.project_id) != "v1"
                or job is not None and not belongs_to_session(job, session, context["user_id"], "v1")
            )):
        raise HTTPException(status_code=404, detail={"error_code": "session_not_found", "message": "Session not found."})
    session_owner_id = _positive_int_or_none(getattr(session, "veyra_user_id", None))
    user_id = _positive_int_or_none(context.get("user_id"))
    if context.get("is_admin") and not write:
        return user_id
    if session_owner_id is not None and session_owner_id == user_id:
        return user_id
    raise HTTPException(status_code=404, detail={"error_code": "session_not_found", "message": "Session not found."})


async def _veyra_history_context(request: Request, authorization: str = "") -> dict:
    if getattr(request.state, "alchemy_api_key_id", None):
        return {"authenticated": True, "user_id": _veyra_user_id_from_request(request, authorization),
                "is_admin": False, "delegated": True}
    if not settings.veyra_auth_enabled:
        return {"authenticated": False, "user_id": None, "is_admin": False}
    user_id = _veyra_user_id_from_request(request, authorization)
    # Key middleware already checked this owner for this request. A key never grants admin.
    admin = (getattr(request.state, "alchemy_api_user_id", None) is None
             and _is_veyra_admin_account(await _veyra_account(user_id)))
    return {"authenticated": True, "user_id": user_id, "is_admin": admin}


async def _veyra_account(user_id: int):
    try:
        return await load_account(user_id)
    except VeyraAuthMisconfigured as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
    except VeyraAuthError as exc:
        raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra bridge request failed."}) from exc


def _is_veyra_admin_account(account) -> bool:
    return str(getattr(account, "role", "") or "").lower() == "admin"


async def _require_veyra_admin(request: Request, authorization: str = ""):
    if not settings.veyra_auth_enabled:
        raise HTTPException(
            status_code=401,
            detail={"error_code": "veyra_session_required", "message": "Veyra admin session is required."},
        )
    context = await _veyra_history_context(request, authorization)
    if not context.get("is_admin"):
        raise HTTPException(
            status_code=403,
            detail={"error_code": "veyra_admin_required", "message": "Veyra admin role is required."},
        )
    return context


_search_context_lock = threading.Lock()


def _search_verification_context():
    # HTTPX builds TLS contexts even for a plain HTTP hop. Load its standard
    # trust settings once off the event loop. Never share clients or cookies.
    with _search_context_lock:
        if not hasattr(app.state, "v2_search_verification"):
            app.state.v2_search_verification = httpx.create_ssl_context()
        return app.state.v2_search_verification


async def _proxy_v2_request(path: str, request: Request) -> Response:
    query = str(request.url.query)
    headers = _v2_proxy_request_headers(request)
    search_id = getattr(getattr(request, "state", None), "case_search_id", None)
    if search_id:
        headers["x-request-id"] = getattr(request.state, "developer_request_id", None) or search_id
    api_user_id = getattr(getattr(request, "state", None), "alchemy_api_user_id", None)
    api_surfaces = getattr(getattr(request, "state", None), "alchemy_api_key_surfaces", None)
    v2_key = type(api_user_id) is int and "v2" in set(api_surfaces or ())
    # Pin all original downloads to the origin, including during a mixed-version rollout.
    original_download = request.method == "GET" and re.fullmatch(r"outputs/[^/]+/download", path) is not None
    verify_download = original_download and (v2_key or verification_requested(request))
    if original_download:
        query = request.url.include_query_params(direct="true").query
    if v2_key:
        if (
            request.method == "GET"
            and request.url.path.rpartition("/")[0] == "/api/v2/creative/runs"
            and getattr(request.state, "alchemy_v2_response_mode", None) == "compact"
            and "view" not in request.query_params
        ):
            query = (query + "&" if query else "") + "view=compact"
        if (request.method == "POST" and getattr(request.state, "alchemy_v2_response_mode", None) == "compact"
                and re.fullmatch(r"(?:creative/runs|outputs/[^/]+/revisions)(?:/async)?", path)):
            # Presentation is independent of the submission's immutable body.
            headers["x-alchemy-access-run-view"] = "compact"
        bridge_secret = str(os.getenv("ALCHEMY_ACCESS_BRIDGE_SECRET") or "")
        if not bridge_secret:
            raise HTTPException(status_code=503, detail={"code": "access_bridge_not_configured", "message": "V2 access bridge is not configured."})
        headers.pop("authorization", None)
        headers.pop("cookie", None)
        headers.update(
            build_access_headers(
                user_id=api_user_id,
                surfaces=list(api_surfaces or ()),
                method=request.method,
                path=request.url.path,
                secret=bridge_secret,
            )
        )
    target_url = _v2_proxy_target_url(path, query)
    body = await request.body()
    timeout = httpx.Timeout(settings.v2_api_proxy_timeout_seconds, connect=8.0)
    options = {}
    if search_id or (request.method == "GET" and path.startswith(("case-thumbnails/", "structured-templates/media/"))):
        setup_start = time.perf_counter()
        if target_url.startswith("http://"):
            context = getattr(app.state, "v2_search_verification", None)
            options["verify"] = context or await asyncio.to_thread(_search_verification_context)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, **options) as client:
            if search_id:
                request.state.case_search_setup_ms = (time.perf_counter() - setup_start) * 1000
            upstream = await client.request(
                request.method,
                target_url,
                content=body,
                headers=headers,
            )
    except httpx.HTTPError as exc:
        logger.warning("V2 API proxy failed request_id=%s type=%s",
                       getattr(request.state, "developer_request_id", "-"), type(exc).__name__)
        if isinstance(exc, httpx.TimeoutException) and getattr(request.state, "alchemy_api_key_id", None):
            raise HTTPException(status_code=504, detail={"code": "v2_proxy_timeout"}) from exc
        raise HTTPException(
            status_code=502,
            detail={"code": "v2_proxy_unavailable", "message": "V2 local API is not reachable."},
        ) from exc
    if original_download and upstream.status_code in (301, 302, 303, 307, 308):
        raise HTTPException(status_code=502, detail={"code": "v2_download_redirect"})
    if verify_download and upstream.is_success:
        size = upstream.headers.get("content-length")
        encoded = upstream.headers.get("content-encoding", "identity").lower() != "identity"
        if (upstream.status_code != 200 or "content-range" in upstream.headers
                or (not encoded and size is not None and size != str(len(upstream.content)))):
            raise invalid_original()
        return await verified_original(upstream.content, disposition=upstream.headers.get("content-disposition", ""))
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=_v2_proxy_response_headers(upstream.headers),
        media_type=upstream.headers.get("content-type"),
    )


def _v2_proxy_target_url(path: str, query: str = "") -> str:
    clean_path = str(path or "").lstrip("/")
    if clean_path == "api/v2":
        clean_path = ""
    elif clean_path.startswith("api/v2/"):
        clean_path = clean_path.removeprefix("api/v2/")
    base_url = str(settings.v2_api_proxy_base_url or "").rstrip("/")
    if not base_url.endswith("/api/v2"):
        base_url = f"{base_url}/api/v2"
    target = f"{base_url}/{clean_path}" if clean_path else base_url
    return f"{target}?{query}" if query else target


def _v2_proxy_request_headers(request: Request) -> dict[str, str]:
    excluded = {
        "host",
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-length",
    }
    return {key.lower(): value for key, value in request.headers.items()
            if key.lower() not in excluded and not key.lower().startswith("x-alchemy-access-")}


def _v2_proxy_response_headers(headers: httpx.Headers) -> dict[str, str]:
    excluded = {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-encoding",
        "content-length",
    }
    return {key: value for key, value in headers.items() if key.lower() not in excluded}


def _asset_owner_id(asset_id: str) -> int | None:
    asset = get_asset(asset_id)
    if not asset:
        return None
    return _positive_int_or_none(getattr(asset, "veyra_user_id", None))


def _require_asset_visible(request: Request, asset_id: str, authorization: str = "") -> dict:
    asset = get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    if not settings.veyra_auth_enabled:
        return {"authenticated": False, "user_id": None, "is_admin": False, "owner_id": _asset_owner_id(asset_id)}
    context = _veyra_asset_context(request, authorization)
    owner_id = _asset_owner_id(asset_id)
    legacy = owner_id is None and getattr(request.state, "alchemy_api_user_id", None) is None
    if context.get("is_admin") or owner_id == context.get("user_id") or legacy:
        return {**context, "owner_id": owner_id}
    raise HTTPException(status_code=403, detail={"error_code": "veyra_asset_forbidden", "message": "Asset is not visible to this account."})


def _require_lab_upload_visible(request: Request, asset_id: str, authorization: str = "") -> dict:
    asset = get_lab_upload(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "lab_asset_not_found", "message": "Reference image not found."})
    owner_id = _positive_int_or_none(getattr(asset, "veyra_user_id", None))
    if not settings.veyra_auth_enabled:
        return {"authenticated": False, "user_id": None, "is_admin": False, "owner_id": owner_id}
    context = _veyra_asset_context(request, authorization)
    legacy = owner_id is None and getattr(request.state, "alchemy_api_user_id", None) is None
    if context.get("is_admin") or owner_id == context.get("user_id") or legacy:
        return {**context, "owner_id": owner_id}
    raise HTTPException(status_code=403, detail={"error_code": "lab_asset_forbidden", "message": "Reference image is not visible to this account."})


def _require_job_assets_visible(
    request: Request,
    asset_ids: list[str] | None,
    asset_intents: list[AssetIntent] | None,
    authorization: str = "",
) -> None:
    seen: set[str] = set()
    for asset_id in [*(asset_ids or []), *(intent.asset_id for intent in (asset_intents or []))]:
        clean = str(asset_id or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
    if len(seen) > settings.max_asset_upload_count:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "asset_count_exceeded",
                "message": f"最多可绑定 {settings.max_asset_upload_count} 张上传素材。",
            },
        )
    if not settings.veyra_auth_enabled:
        return
    for clean in seen:
        _require_asset_visible(request, clean, authorization)


def _veyra_asset_context(request: Request, authorization: str = "") -> dict:
    user_id = _veyra_user_id_from_request(request, authorization)
    return {"authenticated": True, "user_id": user_id, "is_admin": False}


def _v1_output_owner_state(output_id: str) -> tuple[int | None, bool]:
    _require_literal_output_id(output_id)
    output = repository.get_output(output_id)
    output_owner = _history_output_veyra_user_id(output.metadata) if output else None
    if output_owner is not None:
        return output_owner, False

    history_record = media_store.get_history_record(output_id, include_missing=True)
    if history_record and history_record.get("_veyra_owner_conflict"):
        return None, True
    history_owner = (
        _positive_int_or_none(history_record.get("veyra_user_id"))
        if history_record
        else None
    )
    if history_owner is not None:
        return history_owner, False

    # Owner evidence is global across sessions and includes Job-only legacy
    # copies. The clean-snapshot index preserves that authority without decoding
    # every Job again for each thumbnail request.
    from app.repositories.history_index import lookup_output_owner

    return lookup_output_owner(media_store, output_id)


def _v1_output_owner_id(output_id: str) -> int | None:
    return _v1_output_owner_state(output_id)[0]


def _v1_history_output_exists(output_id: str) -> bool:
    output = repository.get_output(output_id)
    if output:
        job = repository.get_job(output.job_id)
        if job and not _is_non_v1_history_job(job):
            return True
        return False
    from app.repositories.history_index import read_history_page

    records, _ = read_history_page(media_store, surface="v1", all_owners=True, output_id=output_id, limit=1)
    return bool(records)


def _key_can_access_output(output_id: str, owner: int, products: set[str]) -> bool:
    from app.repositories.history_index import delegated_output_product

    product = delegated_output_product(media_store, output_id, owner)
    if product not in products:
        return False
    history = media_store.get_history_record(output_id, include_missing=True)
    output = repository.get_output(output_id)
    if history and (is_bridge_record(history) or history.get("_veyra_owner_conflict")
                    or is_lab_history_record(history) != (product == "lab")):
        return False
    if output and (output.id != output_id or is_bridge_record(output.metadata)
                   or product == "v1" and is_lab_history_record(output.metadata)):
        return False
    jid = output.job_id if output else (history or {}).get("job_id")
    if history and history.get("job_id") and history["job_id"] != jid:
        return False
    job = repository.get_job(jid) if jid else None
    if job is None:
        return True  # history-only copies still require exact owner and product in the index
    session = repository.get_session(job.session_id)
    return (job.id == jid and any(out.id == output_id for out in job.outputs)
            and image_product(job, session.project_id if session else None) == product
            and (not session or belongs_to_session(job, session, owner, product)))


def _is_lab_output_id(output_id: str) -> bool:
    record = media_store.get_history_record(output_id)
    return bool(record and is_lab_history_record(record))


def _delete_v1_history_output_bundle(output_id: str, *, owner_id: int | None = None) -> dict[str, object]:
    """Perform one retryable history-output cleanup under a single admitted worker slot."""
    had_claim = repository.get_output_delete_claim(output_id) is not None
    output = repository.get_output(output_id)
    output_owner_id = _history_output_veyra_user_id(output.metadata) if output else None
    history_record = (
        media_store.get_history_record(output_id, include_missing=True)
        if output_owner_id is None
        else None
    )
    history_owner_authority = bool(
        history_record
        and (
            history_record.get("_veyra_owner_conflict")
            or _positive_int_or_none(history_record.get("veyra_user_id")) is not None
        )
    )
    legacy_event_job_id = None
    if output is not None and output_owner_id is not None:
        legacy_event_job_id = output.job_id
    elif owner_id is not None:
        # For private outputs, only a Job copy with an explicit matching owner
        # can establish a safe event session. Do not infer session ownership
        # from an ownerless duplicate or a history row's job_id alone.
        job_iterator = getattr(repository, "iter_jobs", None)
        jobs = (
            job_iterator(job_type="image")
            if callable(job_iterator)
            else iter(repository.list_jobs(job_type="image"))
        )
        for job in jobs:
            if any(
                nested.id == output_id
                and _history_output_veyra_user_id(nested.metadata) == owner_id
                for nested in job.outputs
            ) and legacy_event_job_id is None:
                legacy_event_job_id = job.id
    elif not history_owner_authority:
        # Public/ownerless history may use its own session or the canonical Job.
        legacy_event_job_id = (
            output.job_id
            if output is not None
            else str(history_record.get("job_id") or "").strip() if history_record else None
        )
    claim = repository.begin_output_delete_claim(
        output_id,
        owner_id=owner_id,
        canonical_job_id=output.job_id if output else None,
        event_job_id=legacy_event_job_id,
    )
    if claim is None:
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "output_delete_state_changed",
                "message": "Output ownership or association changed. Reload the history item and retry.",
            },
        )
    legacy_event_job_id = str(claim.get("event_job_id") or "").strip() or None
    attempt_id = str(claim.get("attempt_id") or "")
    try:
        thumbnail_existed = media_store.thumbnail_path(output_id).exists()
        preview_existed = media_store.preview_path(output_id).exists()
        deleted_file = media_store.delete_output_file(
            output_id=output_id,
            job_id=output.job_id if output else None,
            output_format=output.format if output else None,
        )
        deleted_thumbnail = media_store.delete_thumbnail(output_id) or thumbnail_existed
        deleted_preview = media_store.delete_preview(output_id) or preview_existed

        # Keep the repository output (or, for legacy-only records, the history
        # record) as an authorization anchor until all preceding idempotent cleanup
        # has succeeded. A failed call can then be retried by the same owner.
        removed_favorites = delete_favorite(output_id)
        if output_owner_id is not None or not history_owner_authority:
            # Either the normalized output is the highest explicit owner anchor, or
            # the Job copies are the only explicit owner source. In both cases the
            # repository/Job evidence stays in place while lower-priority (or
            # ownerless) history cleanup may fail.
            removed_records = media_store.delete_history_record(output_id)
            removed_output = repository.delete_output_with_event(
                output_id,
                event_job_id=legacy_event_job_id,
                event_owner_id=owner_id,
                attempt_id=attempt_id,
            )
        else:
            # An explicit history owner or same-tier conflict is the strongest
            # remaining authority. Remove repository/Job copies first so this
            # evidence remains available if either cleanup step fails.
            removed_output = repository.delete_output_with_event(
                output_id,
                event_job_id=legacy_event_job_id,
                event_owner_id=owner_id,
                attempt_id=attempt_id,
            )
            removed_records = media_store.delete_history_record(output_id)
        if (
            not output
            and not deleted_file
            and not deleted_thumbnail
            and not deleted_preview
            and removed_records == 0
            and not removed_output
            and not had_claim
        ):
            repository.finish_output_delete_claim(
                output_id,
                owner_id=owner_id,
                attempt_id=attempt_id,
            )
            raise HTTPException(
                status_code=404,
                detail={"code": "output_not_found", "message": "Output not found."},
            )
        if not repository.finish_output_delete_claim(
            output_id,
            owner_id=owner_id,
            attempt_id=attempt_id,
        ):
            raise RuntimeError("Output deletion claim changed before cleanup completed.")
        return {
            "ok": True,
            "output_id": output_id,
            "deleted_file": deleted_file,
            "deleted_thumbnail": deleted_thumbnail,
            "deleted_preview": deleted_preview,
            "removed_history_records": removed_records,
            "removed_favorites": removed_favorites,
            "removed_repository_output": bool(removed_output),
        }
    except Exception:
        try:
            repository.release_output_delete_claim_attempt(
                output_id,
                owner_id=owner_id,
                attempt_id=attempt_id,
            )
        except Exception:
            # The durable owner anchor remains; lease expiry permits recovery if
            # SQLite is unavailable during this best-effort attempt release.
            pass
        raise


async def _require_output_visible(
    request: Request, output_id: str, authorization: str = "", *,
    allow_legacy_public: bool = True, allow_delete_retry: bool = False,
    product: str = "v1", legacy_lab_link: bool = False,
) -> dict:
    _require_literal_output_id(output_id)
    blocked = await _run_sqlite_api_call(media_store.output_publication_blocked, output_id)
    if blocked:
        # A interrupted deletion may have removed canonical output authority
        # already. Its durable claim permits only cleanup retry, never reads.
        claim = await _run_sqlite_api_call(repository.get_output_delete_claim, output_id) if allow_delete_retry else None
        if claim:
            context = await _veyra_history_context(request, authorization)
            owner_id = _positive_int_or_none(claim.get("owner_id"))
            if (not settings.veyra_auth_enabled or context.get("is_admin")
                    or (owner_id is not None and owner_id == context.get("user_id"))):
                return {**context, "owner_id": owner_id}
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    if getattr(request.state, "alchemy_api_key_id", None):
        context = await _veyra_history_context(request, authorization)
        allowed = {product}
        # Older Lab clients received V1 media links. Only a key with both
        # grants may use those aliases, and only for passive media reads.
        if legacy_lab_link:
            allowed.add("lab")
        allowed.intersection_update(request.state.alchemy_api_key_surfaces)
        if not await _run_sqlite_api_call(_key_can_access_output, output_id, context["user_id"], allowed):
            raise HTTPException(404, detail={"code": "output_not_found", "message": "Output not found."})
        return {**context, "owner_id": context["user_id"]}
    if not settings.veyra_auth_enabled:
        owner_id, owner_conflict = await _run_sqlite_api_call(_v1_output_owner_state, output_id)
        return {
            "authenticated": False,
            "user_id": None,
            "is_admin": False,
            "owner_id": owner_id,
            "owner_conflict": owner_conflict,
        }
    context = await _veyra_history_context(request, authorization)
    owner_id, owner_conflict = await _run_sqlite_api_call(_v1_output_owner_state, output_id)
    if owner_conflict:
        raise HTTPException(
            status_code=403,
            detail={"error_code": "veyra_output_forbidden", "message": "Output ownership is conflicting."},
        )
    if context.get("is_admin"):
        return {**context, "owner_id": owner_id}
    if not owner_conflict and (
        owner_id == context.get("user_id") or (allow_legacy_public and owner_id is None)
    ):
        return {**context, "owner_id": owner_id}
    raise HTTPException(status_code=403, detail={"error_code": "veyra_output_forbidden", "message": "Output is not visible to this account."})


def _v3_output_owner_id(output_id: str) -> int | None:
    record = v3_output_store.get_output(output_id)
    if record is None:
        return None
    metadata = dict(record.metadata or {})
    return _positive_int_or_none(metadata.get("veyra_user_id"))


def _v3_output_project_owner_id(output_id: str) -> int | None:
    """Resolve ownership for an ownerless legacy output through its project.

    Older V3 output records can predate output-level ownership metadata while
    their project record still has an authenticated owner.  This compatibility
    path is deliberately narrow: an explicit output owner always wins, and a
    project fallback requires an exact, non-empty project link.
    """

    record = v3_output_store.get_output(output_id)
    if record is None:
        return None
    metadata = dict(record.metadata or {})
    raw_output_owner = metadata.get("veyra_user_id")
    if raw_output_owner is not None and str(raw_output_owner).strip():
        return None
    project_id = str(metadata.get("project_id") or "").strip()
    if not project_id:
        return None
    return _v3_project_owner_id(project_id)


async def _v3_is_admin_request(request: Request, user_id: int | None) -> bool:
    """Resolve the authenticated account's admin role for read-only V3 access.

    API-key authentication already loads the account in middleware, so reuse
    that trusted request-local role. Session authentication resolves the role
    from the existing account service; no client-supplied role is accepted.
    """

    if not settings.veyra_auth_enabled or user_id is None:
        return False
    cached_role = getattr(request.state, "alchemy_api_user_is_admin", None)
    if cached_role is not None:
        return bool(cached_role)
    account = await _veyra_account(user_id)
    return _is_veyra_admin_account(account)


async def _require_v3_project_read_visible(
    request: Request,
    project_id: str,
    authorization: str = "",
) -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    user_id = _veyra_user_id_from_request(request, authorization)
    owner_id = _v3_project_owner_id(project_id)
    if owner_id == user_id:
        return user_id
    if await _v3_is_admin_request(request, user_id):
        return None
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


async def _require_v3_project_delete_visible(
    request: Request,
    project_id: str,
    authorization: str = "",
) -> int | None:
    """Allow project owners and authenticated admins to delete V3 projects."""

    if not settings.veyra_auth_enabled:
        return None
    user_id = _veyra_user_id_from_request(request, authorization)
    owner_id = _v3_project_owner_id(project_id)
    if owner_id == user_id:
        return user_id
    if await _v3_is_admin_request(request, user_id):
        return None
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


async def _require_v3_output_read_visible(request: Request, output_id: str, authorization: str = "") -> None:
    if not settings.veyra_auth_enabled:
        return
    user_id = _veyra_user_id_from_request(request, authorization)
    output_owner_id = _v3_output_owner_id(output_id)
    project_owner_id = _v3_output_project_owner_id(output_id) if output_owner_id is None else None
    if user_id not in {output_owner_id, project_owner_id} and not await _v3_is_admin_request(request, user_id):
        raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})
    output = v3_output_store.get_output(output_id)
    if output and v3_route_handlers.service.account_image_delivery_is_held(output.job_id):
        raise HTTPException(status_code=409, detail={
            "code": "v3_image_delivery_pending", "message": "V3 image delivery is awaiting confirmation.",
        })


async def _require_v3_job_read_visible(
    request: Request,
    job_id: str,
    authorization: str = "",
) -> int | None:
    if not settings.veyra_auth_enabled:
        return
    user_id = _veyra_user_id_from_request(request, authorization)
    if await run_in_threadpool(_v3_job_owner_id, job_id) == user_id:
        return user_id
    if await _v3_is_admin_request(request, user_id):
        return None
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


async def _require_v3_uploaded_asset_read_visible(
    request: Request,
    asset_id: str,
    authorization: str = "",
) -> None:
    if not settings.veyra_auth_enabled:
        return
    user_id = _veyra_user_id_from_request(request, authorization)
    if _v3_uploaded_asset_owner_id(asset_id) == user_id:
        return
    if await _v3_is_admin_request(request, user_id):
        return
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


def _v3_job_owner_id(job_id: str) -> int | None:
    record = v3_route_handlers.service.get_job_record(job_id)
    if record is None:
        return None
    metadata = dict(getattr(record.request, "metadata", None) or {})
    owner = metadata.get("veyra_user_id")
    if owner is None or not V3ProductApiService.matches_job_owner(record, job_id, owner):
        return None
    # Standalone legacy tasks have no project. A project task must also be
    # listed by its parent, even on direct status, export and settlement URLs.
    project_id = metadata.get("project_id")
    if project_id not in (None, "") and (not isinstance(project_id, str)
            or not v3_route_handlers.project_service.project_lists_job(project_id, job_id, owner)):
        return None
    return owner


def _require_v3_job_visible(request: Request, job_id: str, authorization: str = "") -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    user_id = _veyra_user_id_from_request(request, authorization)
    if _v3_job_owner_id(job_id) == user_id:
        return user_id
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


def _v3_uploaded_asset_owner_id(asset_id: str) -> int | None:
    record = v3_route_handlers.service.get_uploaded_asset(asset_id)
    if record is None:
        return None
    return _positive_int_or_none(getattr(record, "veyra_user_id", None))


def _require_v3_uploaded_asset_visible(request: Request, asset_id: str, authorization: str = "") -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    user_id = _veyra_user_id_from_request(request, authorization)
    if _v3_uploaded_asset_owner_id(asset_id) == user_id:
        return user_id
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


def _require_v3_uploaded_assets_visible(
    request: Request,
    asset_ids: object,
    authorization: str = "",
) -> None:
    if not isinstance(asset_ids, list):
        return
    seen: set[str] = set()
    for value in asset_ids:
        asset_id = str(value or "").strip()
        if not asset_id or asset_id in seen:
            continue
        seen.add(asset_id)
        _require_v3_uploaded_asset_visible(request, asset_id, authorization)


def _public_uploaded_asset_record(record) -> dict:
    return public_uploaded_asset_record(record)


def _check_v3_project_job(project_id: str, job_id: str, owner: int | None) -> None:
    if not v3_route_handlers.project_service.has_project_job(project_id, job_id, owner):
        raise HTTPException(404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


async def _require_v3_project_job(request: Request, project_id: str, job_id: str, authorization: str) -> int | None:
    owner = _veyra_user_id_from_request(request, authorization)
    await run_in_threadpool(_check_v3_project_job, project_id, job_id, owner)
    return owner


def _v3_project_owner_id(project_id: str) -> int | None:
    project = v3_route_handlers.project_service.project_store.get_project(project_id)
    if project is None:
        return None
    return _positive_int_or_none(dict(project.metadata or {}).get("veyra_user_id"))


def _require_v3_project_visible(request: Request, project_id: str, authorization: str = "") -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    user_id = _veyra_user_id_from_request(request, authorization)
    owner_id = _v3_project_owner_id(project_id)
    if owner_id == user_id:
        return user_id
    raise HTTPException(status_code=404, detail={"code": "v3_resource_not_found", "message": "V3 resource not found."})


def _v3_visual_asset_owner_scope(user_id: int | None) -> str:
    """Resolve library ownership server-side; never accept it from a browser."""

    return f"v3_user_{user_id}" if user_id is not None else "local_default"


def _require_submission_session(session_id: str, owner: int | None) -> Session:
    session = repository.get_session(session_id)
    if (session is None or session.id != session_id or session.veyra_user_id != owner
            or session_product(session_id, session.project_id) != "v1"):
        raise HTTPException(404, detail={"code": "session_not_found"})
    return session


@app.get("/v1/order-ownership")
async def v1_order_ownership(request: Request, task_id: ownership.OrderID, parent_id: ownership.OrderID,
                             proof: ownership.OrderProof = "key", key: ownership.OrderKey = None):
    owner, key = ownership.principal(request, "v1", proof, key)
    if not await _run_sqlite_api_call(ownership.verify_v1, repository, owner, parent_id, task_id, key):
        raise ownership.unavailable()
    return ownership.verified("v1", proof, task_id, parent_id=parent_id)


@app.get("/v1/session-submissions/{key}")
def v1_session_submission(key: SubmissionKeyPath, request: Request, authorization: str = Header(default="")):
    owner = _veyra_user_id_from_request(request, authorization)
    session_id = _submission_resource_id("ses_wb_", owner, _workbench_submission_id(key))
    _require_submission_session(session_id, owner)
    return _submission_receipt(session_id=session_id)


@app.get("/v1/sessions/{session_id}/image-submissions")
def v1_legacy_image_submission(
    session_id: str, request: Request,
    encoded: str = Header(alias="X-Alchemy-Image-Key", description="Exact UTF-8 V1 body key as unpadded base64url."),
    authorization: str = Header(default=""),
):
    # Keep arbitrary historical bytes out of paths, URLs and public diagnostics.
    try:
        if len(request.headers.getlist("X-Alchemy-Image-Key")) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]+", encoded):
            raise ValueError
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        if base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != encoded:
            raise ValueError
        key = raw.decode("utf-8")
    except ValueError:
        raise HTTPException(422, detail={"code": "invalid_image_submission_key"}) from None
    return v1_image_submission(session_id, key, request, authorization)


@app.get("/v1/sessions/{session_id}/image-submissions/{key}")
def v1_image_submission(session_id: str, key: str, request: Request, authorization: str = Header(default="")):
    owner = _veyra_user_id_from_request(request, authorization)
    session = _require_submission_session(session_id, owner)
    # V1 image jobs keep the exact body key, including legacy non-UUID keys.
    job = ownership.v1_receipt(repository, owner, session, key)
    if job is None:
        raise HTTPException(404, detail={"code": "image_submission_not_found"})
    return _submission_receipt(session_id=session_id, job_id=job.id)


@app.post("/v1/sessions")
def create_session_endpoint(
    body: CreateSessionRequest,
    request: Request,
    authorization: str = Header(default=""),
    idempotency_key: SubmissionKeyHeader = None,
):
    if getattr(request.state, "alchemy_api_key_id", None) and session_product("", body.project_id) != "v1":
        raise HTTPException(422, detail={"code": "reserved_project_id"})
    user_id = _veyra_user_id_from_request(request, authorization)
    submission = _workbench_submission_id(idempotency_key)
    session_id = _submission_resource_id("ses_wb_", user_id, submission) if submission else None
    session = create_session(body, veyra_user_id=user_id, **({"session_id": session_id} if session_id else {}))
    return session.model_dump(exclude={"veyra_user_id"})


@app.post("/v1/sessions/{session_id}/messages")
async def send_message(session_id: str, body: MessageRequest, request: Request, background_tasks: BackgroundTasks,
                       authorization: str = Header(default="")):
    user_id = await _require_v1_session_access(request, session_id, authorization, write=True)
    try:
        image = message_image_request(session_id, body)
    except ValidationError as exc:
        errors = exc.errors(include_input=False, include_url=False)
        for error in errors:
            loc = error["loc"]
            error["loc"] = ("body", "text") if loc == ("prompt",) else ("body", "preferences", *loc)
        raise RequestValidationError(errors) from None
    job_id = None
    if image is not None:
        job = await _admit_v1_image(image, request, background_tasks, authorization, user_id)
        job_id = job.id
    else:
        _require_job_assets_visible(request, body.asset_ids, None, authorization)
    return message_response(body, job_id, english=wants_english(request.headers.get("accept-language", "")))


@app.get("/v1/sessions/{session_id}/events")
async def stream_session_events(session_id: str, request: Request, authorization: str = Header(default="")):
    await _require_v1_session_access(request, session_id, authorization)
    return StreamingResponse(format_sse_events(session_id), media_type="text/event-stream")


@app.post("/v1/assets/upload-url")
def create_asset_upload_endpoint(body: CreateAssetUploadRequest, request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    return create_asset_upload(body, veyra_user_id=user_id)


# Older downloadable MCP clients used the ticket action as the resource prefix.
@app.put("/v1/assets/upload-url/{asset_id}/content", include_in_schema=False)
@app.put("/v1/assets/{asset_id}/content")
async def put_asset_content_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        body = AssetContentUploadRequest.model_validate(await request.json())
        asset = store_asset_content(asset_id, body)
    else:
        mime_type = request.headers.get("x-asset-mime-type") or content_type or None
        asset = store_asset_content_bytes(asset_id, await request.body(), mime_type=mime_type)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    if asset.status == "failed":
        error = asset.error or {}
        raise HTTPException(
            status_code=400,
            detail={
                "code": error.get("code") or "invalid_asset_content",
                "message": error.get("message") or "Asset content is invalid.",
            },
        )
    return asset


@app.get("/v1/assets/{asset_id}/content")
def get_asset_content_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    asset = get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    path = media_store.find_asset_file(asset_id)
    if not path:
        raise HTTPException(status_code=404, detail={"code": "asset_content_not_found", "message": "Asset content not found."})
    return FileResponse(path, media_type=asset.mime_type)


@app.post("/v1/assets/upload-url/{asset_id}/complete", include_in_schema=False)
@app.post("/v1/assets/{asset_id}/complete")
def complete_asset_upload_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    asset = complete_asset_upload(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    return asset


@app.get("/v1/assets/{asset_id}")
def get_asset_endpoint(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    asset = get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    return asset


@app.put("/v1/assets/{asset_id}/intent")
def set_asset_intent_endpoint(asset_id: str, body: AssetIntent, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    asset = get_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    return body.model_copy(update={"asset_id": asset_id})


@app.post("/v1/assets/{asset_id}/masks")
def create_asset_mask_endpoint(asset_id: str, body: CreateAssetMaskRequest, request: Request, authorization: str = Header(default="")):
    _require_asset_visible(request, asset_id, authorization)
    result = create_asset_mask(asset_id, body)
    if not result:
        raise HTTPException(status_code=404, detail={"code": "asset_not_found", "message": "Asset not found."})
    return result


@app.post("/v1/image/jobs")
async def create_image_job_endpoint(
    body: CreateImageJobRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    authorization: str = Header(default=""),
):
    user_id = _veyra_user_id_from_request(request, authorization)
    await _require_v1_session_access(request, body.session_id, authorization, write=True)
    job = await _admit_v1_image(body, request, background_tasks, authorization, user_id)
    from app.services.primary_image_transport import public_image_job
    return public_image_job(job)


def _check_v1_submission_namespace(request: Request, key: str | None) -> None:
    if getattr(request.state, "alchemy_api_key_id", None) and (key or "").startswith(("lab:", "v2:")):
        raise HTTPException(422, detail={"code": "reserved_idempotency_prefix"})


async def _admit_v1_image(body: CreateImageJobRequest, request: Request, background_tasks: BackgroundTasks,
                          authorization: str, user_id: int | None):
    """Both V1 entry points share admission, replay and the single background dispatch."""
    _check_v1_submission_namespace(request, body.idempotency_key)
    prepared = await submit_image_job(
        validate_new=lambda: _require_job_assets_visible(request, body.asset_ids, body.asset_intents, authorization),
        session_id=body.session_id,
        prompt=body.prompt,
        asset_mode=body.asset_mode,
        asset_ids=body.asset_ids,
        asset_intents=body.asset_intents,
        count=body.count,
        size=body.size,
        size_mode=body.size_mode,
        quality=body.quality,
        output_format=body.output_format,
        background=body.background,
        moderation=body.moderation,
        output_compression=body.output_compression,
        work_intensity=body.work_intensity,
        provider_preference=body.provider_preference,
        idempotency_key=body.idempotency_key,
        veyra_user_id=user_id,
    )
    if prepared.request and prepared.job.status not in {"ready", "failed", "provider_not_configured", "rejected", "canceled"}:
        background_tasks.add_task(run_submitted_image_job, prepared.job.id, prepared.request, edit=prepared.edit)
    return prepared.job


def _list_image_history_sync(
    veyra_context: dict,
    session_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    *,
    metrics=None,
    favorite: bool = False,
) -> ImageHistoryResponse:
    from app.repositories.history_index import read_history_page

    if not veyra_context.get("authenticated") and settings.veyra_auth_enabled:
        return ImageHistoryResponse(items=[], total=0)
    include_public = not veyra_context.get("delegated")
    records, total = read_history_page(
        media_store, surface="v1", session_id=session_id,
        owner_id=_positive_int_or_none(veyra_context.get("user_id")),
        all_owners=bool(veyra_context.get("is_admin") or not veyra_context.get("authenticated")),
        include_legacy_public=include_public,
        limit=limit, offset=offset, metrics=metrics, favorite=favorite,
    )
    page = [_with_veyra_history_access(ImageHistoryItem(**record), veyra_context) for record in records]
    if page and favorite:
        # Membership and total were selected in one history/favorites snapshot.
        page = [item.model_copy(update={"favorite": True}) for item in page]
    elif page:
        favorite_ids = list_favorite_ids(
            veyra_user_id=_positive_int_or_none(veyra_context.get("user_id")),
            include_legacy_public=include_public,
            output_ids=(item.id for item in page),
            prepared_only=True,
        )
        page = [item.model_copy(update={"favorite": item.id in favorite_ids}) for item in page]
    return ImageHistoryResponse(items=page, total=total)


@app.get("/v1/image/history")
async def list_image_history(
    request: Request,
    session_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=HISTORY_PAGE_MAX),
    offset: int = Query(default=0, ge=0),
    favorite: bool = Query(default=False),
    authorization: str = Header(default=""),
):
    veyra_context = await _veyra_history_context(request, authorization)
    return await _run_sqlite_read_api_call(
        _list_image_history_sync,
        veyra_context,
        session_id,
        limit,
        offset,
        favorite=favorite is True,
    )


@app.get("/v1/veyra/usage")
def list_v1_veyra_usage(request: Request, limit: int = Query(default=50, ge=1, le=1000), authorization: str = Header(default="")):
    user_id = _veyra_user_id_from_request(request, authorization)
    if not user_id:
        return {"items": [], "total": 0}
    return list_veyra_usage(user_id, limit=limit)


@app.delete("/v1/image/history/{output_id}")
async def delete_image_history_item(output_id: str, request: Request, authorization: str = Header(default="")):
    visibility = await _require_output_visible(
        request, output_id, authorization, allow_legacy_public=False, allow_delete_retry=True,
    )
    owner_id = _positive_int_or_none(visibility.get("owner_id")) if isinstance(visibility, dict) else None
    return await _run_sqlite_api_call(_delete_v1_history_output_bundle, output_id, owner_id=owner_id)


@app.put("/v1/image/history/{output_id}/favorite")
async def favorite_image_history_item(output_id: str, body: FavoriteImageRequest, request: Request, authorization: str = Header(default="")):
    if not await _run_sqlite_api_call(_v1_history_output_exists, output_id):
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    await _require_output_visible(request, output_id, authorization, allow_legacy_public=True)
    context = await _veyra_history_context(request, authorization)
    return await _run_sqlite_api_call(
        set_favorite,
        output_id,
        body.favorite,
        veyra_user_id=_positive_int_or_none(context.get("user_id")),
    )


@app.get("/v1/image/jobs/{job_id}")
async def get_image_job(
    job_id: str, request: Request, authorization: str = Header(default=""), read_only: bool = False,
):
    job = repository.get_job(job_id)
    if not job or job.id != job_id or job.job_type != "image":
        raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": "Image job not found."})
    await _require_v1_session_access(request, job.session_id, authorization, job=job)
    from app.services.primary_image_transport import KEY, overdue_bridge_task_ids, public_image_job, resume_primary_job
    # Preserve the legacy status reconciliation for a *known* remote task only.
    # A status read must never retry a frozen debit.
    if not read_only and overdue_bridge_task_ids(job) and not job.raw_response_summary[KEY].get("debit"):
        job = await resume_primary_job(job.id) or job
    return public_image_job(job)


@app.post("/v1/image/jobs/{job_id}/resume")
async def resume_image_settlement(job_id: str, request: Request, authorization: str = Header(default="")):
    from app.services.image_recovery import settlement_paused
    from app.services.primary_image_transport import KEY, product_for, public_image_job, resume_primary_job

    job = await _run_sqlite_api_call(repository.get_job, job_id)
    if not job or job.id != job_id or job.job_type != "image":
        raise HTTPException(404, detail={"code": "job_not_found"})
    owner = await _require_v1_session_access(request, job.session_id, authorization, write=True, job=job)
    if (not owner or not settlement_paused(job) or product_for(job) != "v1"
            or job.raw_response_summary[KEY]["debit"]["user_id"] != owner):
        raise HTTPException(409, detail={"code": "settlement_not_paused"})
    return public_image_job(await resume_primary_job(job_id, settlement_owner=owner))


@app.post("/v1/image/jobs/{job_id}/cancel")
async def cancel_primary_image_job(job_id: str, request: Request, authorization: str = Header(default="")):
    job = repository.get_job(job_id)
    if not job or job.id != job_id or job.job_type != "image":
        raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": "Image job not found."})
    await _require_v1_session_access(request, job.session_id, authorization, write=True, job=job)
    from app.services.primary_image_transport import cancel_primary_job
    if not job.raw_response_summary.get("primary_image_transport"):
        raise HTTPException(status_code=409, detail={"code": "primary_transport_not_owned"})
    from app.services.primary_image_transport import PrimaryFinalizationInProgress, public_image_job
    try:
        return public_image_job(await cancel_primary_job(job.id))
    except PrimaryFinalizationInProgress:
        raise HTTPException(status_code=409, detail={"code": "primary_finalization_in_progress"}) from None


@app.post("/v1/image/jobs/{job_id}/revise")
async def revise_image_job_endpoint(
    job_id: str,
    body: ReviseImageRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    authorization: str = Header(default=""),
):
    await _require_output_visible(request, body.output_id, authorization, allow_legacy_public=True)
    source_job, source_output = resolve_revision_source(job_id, body.output_id)
    if not source_job or not source_output or not source_job.prompt_plan or source_output.job_id != source_job.id:
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Source image output not found."})
    await _require_v1_session_access(request, source_job.session_id, authorization, write=True, job=source_job)
    _check_v1_submission_namespace(request, body.idempotency_key)
    prepared = await submit_revise_image_job(
        job_id,
        body,
        veyra_user_id=_veyra_user_id_from_request(request, authorization),
        resolved_source=(source_job, source_output),
    )
    if not prepared:
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Source image output not found."})
    if prepared.request and prepared.job.status not in {"ready", "failed", "provider_not_configured", "rejected", "canceled"}:
        background_tasks.add_task(run_submitted_image_job, prepared.job.id, prepared.request, edit=prepared.edit)
    from app.services.primary_image_transport import public_image_job
    return public_image_job(prepared.job)


@app.get("/v1/providers")
async def list_providers(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    capabilities = await registry.list_capabilities()
    return {
        "providers": [item.model_dump() for group in capabilities.values() for item in group],
        "image": [item.model_dump() for item in capabilities["image"]],
    }


@app.get("/v1/runtime/provider-settings")
def get_runtime_provider_settings(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return _runtime_provider_settings_response()


@app.post("/v1/runtime/provider-settings")
def update_provider_settings(body: RuntimeProviderSettingsRequest, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    update_runtime_settings(
        default_image_provider=body.default_image_provider,
        default_image_model=body.default_image_model,
        openai_image_model=body.openai_image_model,
        llm_gateway_api_key=body.llm_gateway_api_key,
        llm_gateway_base_url=body.llm_gateway_base_url,
        doubao_image_model=body.doubao_image_model,
        gemini_image_model=body.gemini_image_model,
        default_llm_provider=body.default_llm_provider,
        default_llm_model=body.default_llm_model,
        backup_llm_model=body.backup_llm_model,
        openai_llm_model=body.openai_llm_model,
        kimi_llm_model=body.kimi_llm_model,
        deepseek_llm_model=body.deepseek_llm_model,
        image_work_intensity=body.image_work_intensity,
        openai_api_key=body.openai_api_key,
        openai_base_url=body.openai_base_url,
        doubao_image_api_key=body.doubao_image_api_key,
        doubao_image_base_url=body.doubao_image_base_url,
        gemini_image_api_key=body.gemini_image_api_key,
        gemini_image_base_url=body.gemini_image_base_url,
        gemini_image_generation_enabled=body.gemini_image_generation_enabled,
        lab_llm_provider=body.lab_llm_provider,
        lab_llm_model=body.lab_llm_model,
        lab_doubao_vision_api_key=body.lab_doubao_vision_api_key,
        lab_doubao_vision_model=body.lab_doubao_vision_model,
        lab_doubao_vision_base_url=body.lab_doubao_vision_base_url,
    )
    persistence_warning = None
    try:
        persist_runtime_settings_to_env()
    except OSError as exc:
        persistence_warning = "运行时配置已生效，但写入 .env 失败；重启后可能恢复旧配置。"
        logger.warning("Runtime provider settings applied but failed to persist to env file: %s", exc)
    return _runtime_provider_settings_response(runtime_persistence_warning=persistence_warning)


@app.get("/v1/outputs/{output_id}/download")
async def download_output(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization, legacy_lab_link=True)
    path, output_format = await _run_sqlite_api_call(_resolve_output_file, output_id)
    if output_format in {"png", "jpg", "jpeg", "webp"} and verification_requested(request):
        return await verified_original(path)
    return FileResponse(path, headers=IMMUTABLE_IMAGE_HEADERS)


@app.get("/api/lab/outputs/{output_id}/{variant}", include_in_schema=False)
async def lab_output_media(output_id: str, variant: Literal["download", "preview"], request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization, allow_legacy_public=False, product="lab")
    if not await _run_sqlite_api_call(_is_lab_output_id, output_id):
        raise HTTPException(status_code=404, detail={"code": "lab_output_not_found"})
    headers = {"Cache-Control": "private, no-store"}
    if variant == "preview":
        path = await _run_sqlite_api_call(_ensure_output_preview, output_id)
        if path == media_store.preview_path(output_id):
            return FileResponse(path, media_type="image/webp", headers=headers)
    else:
        path, _ = await _run_sqlite_api_call(_resolve_output_file, output_id)
        if verification_requested(request):
            return await verified_original(path)
    return FileResponse(path, headers=headers)


@app.get("/v1/outputs/{output_id}/thumbnail")
async def thumbnail_output(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization, legacy_lab_link=True)
    thumbnail_path = await _run_sqlite_api_call(_ensure_output_thumbnail, output_id)
    if thumbnail_path == media_store.thumbnail_path(output_id):
        return FileResponse(thumbnail_path, media_type="image/jpeg", headers=IMMUTABLE_IMAGE_HEADERS)
    return FileResponse(thumbnail_path, headers=IMMUTABLE_IMAGE_HEADERS)


@app.get("/v1/outputs/{output_id}/preview")
async def preview_output(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization, legacy_lab_link=True)
    preview_path = await _run_sqlite_api_call(_ensure_output_preview, output_id)
    if preview_path == media_store.preview_path(output_id):
        return FileResponse(preview_path, media_type="image/webp", headers=IMMUTABLE_IMAGE_HEADERS)
    return FileResponse(preview_path, headers=IMMUTABLE_IMAGE_HEADERS)


def _resolve_output_file(output_id: str) -> tuple[Path, str]:
    from app.repositories.history_index import lookup_output_file

    _require_literal_output_id(output_id)
    if media_store.output_publication_blocked(output_id):
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    output = repository.get_output(output_id)
    if output:
        path = _safe_file_under(
            media_store.output_path(job_id=output.job_id, output_id=output.id, output_format=output.format),
            media_store.generated_root,
        )
        if path and output.id == output_id:
            return path, output.format
    fallback, known = lookup_output_file(media_store, output_id)
    if not fallback and not known and (output is None or output.format not in {"png", "jpeg", "webp"}):
        # Preserve direct-ID compatibility outside indexed image history (for
        # example legacy video). Known missing images do not rescan the tree.
        fallback = media_store.find_output_file(output_id)
    if fallback:
        path, output_format, _ = fallback
        safe_path = _safe_file_under(path, media_store.generated_root)
        if safe_path and path.stem == output_id:
            if output_format in {"png", "jpeg", "webp"} and media_store.output_publication_blocked(
                output_id, candidate_job_id=path.parent.name,
            ):
                raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
            return safe_path, output_format
    code = "output_file_not_found" if output else "output_not_found"
    raise HTTPException(status_code=404, detail={"code": code, "message": "Output file not found." if output else "Output not found."})


def _ensure_output_thumbnail(output_id: str) -> Path:
    path, _ = _resolve_output_file(output_id)
    return media_store.ensure_thumbnail(output_id=output_id, source_path=path)


def _ensure_output_preview(output_id: str) -> Path:
    path, _ = _resolve_output_file(output_id)
    return media_store.ensure_preview(output_id=output_id, source_path=path)


def _safe_public_share_url(request: Request, value: str | None, *, fallback: str) -> str:
    fallback_url = str(request.url_for("static", path="showcase/city-poster.jpg"))
    if not value:
        if fallback.startswith("/"):
            return str(request.base_url).rstrip("/") + quote(fallback, safe="/:?&=%#.-_~")
        return fallback_url
    decoded = unquote(str(value).strip())
    if not decoded:
        return fallback_url
    split = urlsplit(decoded)
    if split.scheme in {"http", "https"}:
        return decoded
    if decoded.startswith("/"):
        return str(request.base_url).rstrip("/") + quote(decoded, safe="/:?&=%#.-_~")
    return str(request.base_url).rstrip("/") + quote(fallback, safe="/:?&=%#.-_~")


def _require_literal_output_id(output_id: str) -> None:
    # Direct legacy lookup accepts irregular historical IDs, but never path or
    # glob syntax. Otherwise an unknown '*' can select somebody else's file.
    if (not output_id or output_id in {".", ".."}
            or any(char in output_id for char in "/\\\x00*?[]")):
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})


def _share_text(value: str | None, fallback: str, limit: int) -> str:
    compact = " ".join(str(value or "").split())
    if not compact:
        compact = fallback
    return compact[:limit]


def _share_poster_url(request: Request, *, image: str, thumb: str | None, title: str, desc: str, target_url: str) -> str:
    params = {
        "image": image,
        "thumb": thumb or image,
        "title": title,
        "desc": desc,
        "url": target_url,
    }
    return str(request.base_url).rstrip("/") + "/share/poster?" + urlencode(params)


def _share_image_url(request: Request, *, image_url: str, thumb_url: str, title: str, desc: str) -> str:
    params = {
        "image": image_url,
        "thumb": thumb_url,
        "title": title,
        "desc": desc,
    }
    return str(request.base_url).rstrip("/") + "/share/image?" + urlencode(params)


def _share_save_image_url(request: Request, *, image_url: str) -> str:
    return str(request.base_url).rstrip("/") + "/share/save-image?" + urlencode({"image": image_url})


def _share_save_image_cache_path(image_url: str) -> Path:
    cache_key = hashlib.sha256(image_url.encode("utf-8")).hexdigest()[:32]
    # Old cache entries may predate publication/ownership validation. Keep those
    # bytes, but never reuse them as evidence that the current source is public.
    return media_store.root / "share_cache" / "publication_v2" / f"{cache_key}.jpg"


def _share_source_requires_revalidation(value: str) -> bool:
    # V1 has no authority over V2 storage. Its anonymous media endpoint decides
    # visibility each time, including when a share rendition already exists.
    return urlsplit(unquote(value)).path.startswith("/api/v2/")


def _safe_file_under(path: Path, root: Path) -> Path | None:
    try:
        resolved = path.resolve()
        resolved_root = root.resolve()
    except OSError:
        return None
    if resolved_root not in resolved.parents:
        return None
    return resolved if resolved.is_file() else None


def _require_public_v1_share_image(value: str | None) -> None:
    """Anonymous share renderers can use only published legacy-public media."""
    path = urlsplit(unquote(str(value or "").strip())).path
    # Share documents are not image-source grants. The shipped frontend passes
    # direct media URLs; rejecting wrappers avoids nested cache authorization
    # bypasses and unbounded recursive self-fetches.
    if path.startswith("/share/"):
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    for prefix, root in (("/static/", STATIC_DIR), ("/mobile-static/", MOBILE_STATIC_DIR)):
        if path.startswith(prefix) and _safe_file_under(root / path.removeprefix(prefix), root) is None:
            raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    if not path.startswith("/v1/outputs/"):
        return
    parts = path.strip("/").split("/")
    if len(parts) < 3:
        return
    output_id = parts[2]
    _require_literal_output_id(output_id)
    if media_store.output_publication_blocked(output_id):
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    owner_id, conflict = _v1_output_owner_state(output_id)
    if owner_id is not None or conflict:
        raise HTTPException(status_code=404, detail={"code": "output_not_found", "message": "Output not found."})
    # A newly observed unmanaged file may not be in the prepared inventory.
    # Revalidate its actual parent Job before trusting an existing rendition.
    _resolve_output_file(output_id)


def _share_save_image_bytes(request: Request, image_url: str) -> bytes:
    from PIL import ImageOps

    _require_public_v1_share_image(image_url)
    image = _load_share_preview_image(request, image_url)
    image = ImageOps.exif_transpose(image)
    image = _flatten_share_image_for_jpeg(image)
    content = BytesIO()
    image.save(content, "JPEG", quality=90, optimize=True, progressive=True)
    return content.getvalue()


def _write_share_save_image(request: Request, image_url: str, cache_path: Path) -> None:
    content = _share_save_image_bytes(request, image_url)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = cache_path.with_suffix(".tmp.jpg")
    temporary_path.write_bytes(content)
    temporary_path.replace(cache_path)


def _ensure_share_save_image_cached(request: Request, share_url: str) -> None:
    try:
        split = urlsplit(share_url)
        params = parse_qs(split.query)
        image_value = params.get("image", [""])[0]
        if not image_value:
            return
        image_url = _safe_public_share_url(request, image_value, fallback="/static/showcase/city-poster.jpg")
        _require_public_v1_share_image(image_url)
        if _share_source_requires_revalidation(image_url):
            return
        cache_path = _share_save_image_cache_path(image_url)
        if not cache_path.exists():
            _write_share_save_image(request, image_url, cache_path)
    except Exception:
        return


def _share_image_html(*, title: str, desc: str, page_url: str, image_url: str, thumb_url: str, language: str = "zh-CN") -> str:
    title_html = escape(title)
    desc_html = escape(desc)
    page_url_html = escape(page_url, quote=True)
    image_url_html = escape(image_url, quote=True)
    thumb_url_html = escape(thumb_url, quote=True)
    if language == "en":
        page_language = "en"
        save_hint = "Press and hold to save · Use the top-right menu to share"
        open_alchemy = "Open Alchemy"
        view_original = "View original image"
    else:
        page_language = "zh-CN"
        save_hint = "长按保存 · 右上角分享"
        open_alchemy = "打开 Alchemy"
        view_original = "查看原图"
    return f"""<!doctype html>
<html lang="{page_language}">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="description" content="{desc_html}" />
    <meta property="og:type" content="website" />
    <meta property="og:title" content="{title_html}" />
    <meta property="og:description" content="{desc_html}" />
    <meta property="og:url" content="{page_url_html}" />
    <meta property="og:image" content="{thumb_url_html}" />
    <meta itemprop="name" content="{title_html}" />
    <meta itemprop="description" content="{desc_html}" />
    <meta itemprop="image" content="{thumb_url_html}" />
    <title>{title_html}</title>
    <style>
      :root {{
        color-scheme: light;
        --ink: #24231f;
        --muted: #706b60;
        --sage: #748269;
        --brass: #9a7535;
        --paper: #f7f3e8;
        --panel: rgba(255, 253, 247, 0.86);
        --line: rgba(55, 50, 41, 0.12);
      }}
      * {{ box-sizing: border-box; }}
      body {{
        min-height: 100vh;
        margin: 0;
        display: grid;
        place-items: center;
        padding: 20px;
        color: var(--ink);
        background: radial-gradient(circle at 50% 0%, #fffdf7 0, var(--paper) 58%, #ede6d5 100%);
        font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      }}
      main {{
        width: min(100%, 560px);
        display: grid;
        gap: 16px;
      }}
      .preview {{
        overflow: hidden;
        border: 1px solid var(--line);
        border-radius: 22px;
        background: var(--panel);
        box-shadow: 0 24px 80px rgba(36, 35, 31, 0.14);
      }}
      .preview img {{
        width: 100%;
        max-height: 70vh;
        display: block;
        object-fit: contain;
        background: #f1ecde;
      }}
      .copy {{
        display: grid;
        gap: 9px;
        padding: 2px 2px 0;
      }}
      h1 {{
        margin: 0;
        font-size: clamp(24px, 7vw, 40px);
        line-height: 1.05;
        letter-spacing: 0;
        font-weight: 650;
      }}
      p {{
        margin: 0;
        color: var(--muted);
        font-size: 14px;
        line-height: 1.7;
      }}
      a {{
        width: fit-content;
        min-height: 40px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        padding: 0 18px;
        border-radius: 999px;
        color: #fffdf8;
        background: var(--sage);
        font-size: 14px;
        text-decoration: none;
      }}
      .actions {{
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
      }}
      .actions a:nth-child(2) {{
        color: var(--brass);
        background: rgba(154, 117, 53, 0.12);
      }}
      .save-hint {{
        color: var(--brass);
        font-size: 13px;
      }}
    </style>
  </head>
  <body>
    <main>
      <article class="preview">
        <img src="{image_url_html}" alt="{title_html}" />
      </article>
      <section class="copy">
        <h1>{title_html}</h1>
        <p>{desc_html}</p>
        <p class="save-hint">{save_hint}</p>
        <div class="actions">
          <a href="/h5">{open_alchemy}</a>
          <a href="{image_url_html}" target="_blank" rel="noopener">{view_original}</a>
        </div>
      </section>
    </main>
  </body>
</html>"""


def _render_share_poster(*, request: Request, image_value: str | None, title: str, desc: str, share_url: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
    import qrcode

    width, height = 1080, 1500
    image = Image.new("RGB", (width, height), "#efe8d8")
    draw = ImageDraw.Draw(image)
    _draw_soft_poster_background(draw, width, height)

    card = Image.new("RGBA", (900, 1240), (255, 253, 247, 255))
    card_shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(card_shadow)
    shadow_draw.rounded_rectangle((0, 0, card.width, card.height), radius=34, fill=(40, 34, 24, 72))
    shadow = card_shadow.filter(ImageFilter.GaussianBlur(30))
    image.paste(shadow, (92, 142), shadow)

    card_draw = ImageDraw.Draw(card)
    card_draw.rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=34, fill=(255, 253, 247, 255), outline=(223, 209, 179, 255), width=2)
    card_draw.rounded_rectangle((38, 38, card.width - 39, card.height - 39), radius=24, outline=(237, 226, 202, 255), width=2)

    preview = _load_share_preview_image(request, image_value)
    preview = ImageOps.exif_transpose(preview).convert("RGB")
    preview = _cover_image(preview, (804, 820))
    preview = _round_image(preview, radius=24)
    card.paste(preview, (48, 58), preview)

    card_draw = ImageDraw.Draw(card)
    title_font = _share_font(56, bold=True)
    subtitle_font = _share_font(28)
    small_font = _share_font(24)
    mono_font = _share_font(23)
    card_draw.text((58, 930), "ALCHEMY MEDIA AGENT", fill=(154, 117, 53), font=small_font)
    for line_index, line in enumerate(_wrap_text_for_poster(title, 16, 2)):
        card_draw.text((58, 970 + line_index * 64), line, fill=(36, 35, 31), font=title_font)
    desc_y = 1100 if len(_wrap_text_for_poster(title, 16, 2)) <= 1 else 1158
    card_draw.text((58, desc_y), "长按保存 · 扫码看原图", fill=(112, 107, 96), font=subtitle_font)

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
    qr.add_data(share_url)
    qr.make(fit=True)
    qr_image = qr.make_image(fill_color="#24231f", back_color="#fffdf7").convert("RGB").resize((220, 220), Image.Resampling.NEAREST)
    qr_box = Image.new("RGBA", (260, 260), (255, 253, 247, 255))
    qr_draw = ImageDraw.Draw(qr_box)
    qr_draw.rounded_rectangle((0, 0, 259, 259), radius=24, fill=(255, 253, 247, 255), outline=(223, 209, 179, 255), width=2)
    qr_box.paste(qr_image, (20, 20))
    card.paste(qr_box, (590, 930), qr_box)
    card_draw.text((612, 1208), "SCAN ORIGINAL", fill=(112, 107, 96), font=mono_font)

    tape = Image.new("RGBA", (320, 76), (0, 0, 0, 0))
    tape_draw = ImageDraw.Draw(tape)
    tape_draw.rounded_rectangle((0, 0, 319, 75), radius=16, fill=(245, 235, 208, 184), outline=(228, 210, 170, 150), width=1)
    tape = tape.rotate(-5, expand=True, resample=Image.Resampling.BICUBIC)
    card.paste(tape, (294, -28), tape)

    image.paste(card, (90, 130), card)

    output = BytesIO()
    image.save(output, "PNG", optimize=True)
    return output.getvalue()


def _draw_soft_poster_background(draw, width: int, height: int) -> None:
    draw.rectangle((0, 0, width, height), fill="#efe8d8")
    for index in range(0, width, 54):
        color = "#eadfca" if (index // 54) % 2 == 0 else "#f5efdf"
        draw.line((index, 0, index - 280, height), fill=color, width=2)
    draw.ellipse((-220, -180, 460, 500), fill="#fff8e9")
    draw.ellipse((720, 960, 1320, 1600), fill="#e3dcc8")
    draw.rounded_rectangle((60, 80, width - 60, height - 80), radius=54, outline="#d8c69d", width=3)


def _load_share_preview_image(request: Request, value: str | None):
    from PIL import Image
    import httpx

    fallback = STATIC_DIR / "showcase" / "city-poster.jpg"
    try:
        decoded = unquote(str(value or "").strip())
        split = urlsplit(decoded)
        _require_public_v1_share_image(decoded)
        if split.path.startswith("/api/v2/"):
            # Never infer V2 visibility from a local filename. Let V2's own
            # anonymous endpoint authorize bytes; do not forward credentials.
            target = _v2_proxy_target_url(split.path, split.query)
            # Bound both transport and bytes, and never follow a redirect out
            # of the configured V2 authority to an unvalidated image origin.
            deadline = time.monotonic() + 8
            content = bytearray()
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                with client.stream("GET", target) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes(chunk_size=65536):
                        if time.monotonic() > deadline or len(content) + len(chunk) > 32 * 1024 * 1024:
                            raise ValueError("Share source exceeds its bounded retrieval budget.")
                        content.extend(chunk)
            return Image.open(BytesIO(content))
        if split.path.startswith("/v1/outputs/"):
            parts = split.path.strip("/").split("/")
            if len(parts) >= 3:
                output_id = parts[2]
                path, _ = _resolve_output_file(output_id)
                return Image.open(path)
        if split.path.startswith("/static/"):
            candidate = _safe_file_under(STATIC_DIR / split.path.removeprefix("/static/"), STATIC_DIR)
            if candidate:
                return Image.open(candidate)
        if split.path.startswith("/mobile-static/"):
            candidate = _safe_file_under(MOBILE_STATIC_DIR / split.path.removeprefix("/mobile-static/"), MOBILE_STATIC_DIR)
            if candidate:
                return Image.open(candidate)
        if split.scheme in {"http", "https"}:
            host = request.url.hostname
            if split.hostname in {host, "127.0.0.1", "localhost", "testserver"}:
                with httpx.Client(timeout=8, follow_redirects=True) as client:
                    response = client.get(decoded)
                    response.raise_for_status()
                    return Image.open(BytesIO(response.content))
    except Exception:
        pass
    return Image.open(fallback)


def _cover_image(image, size: tuple[int, int]):
    from PIL import Image, ImageOps

    return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))


def _round_image(image, radius: int):
    from PIL import Image, ImageDraw

    rounded = image.convert("RGBA")
    mask = Image.new("L", rounded.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, rounded.width, rounded.height), radius=radius, fill=255)
    rounded.putalpha(mask)
    return rounded


def _flatten_share_image_for_jpeg(image):
    from PIL import Image

    if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        flattened = Image.new("RGB", rgba.size, (255, 255, 255))
        flattened.paste(rgba, mask=alpha)
        return flattened
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def _share_font(size: int, *, bold: bool = False):
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/NotoSansSC-VF.ttf",
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap_text_for_poster(value: str, width: int, max_lines: int) -> list[str]:
    compact = " ".join(str(value or "").split())
    if not compact:
        return []
    if all(ord(char) < 128 for char in compact):
        lines = textwrap.wrap(compact, width=width) or [compact[:width]]
    else:
        lines = [compact[index : index + width] for index in range(0, len(compact), width)]
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .，。") + "..."
    return lines


def _history_sort_key(item: ImageHistoryItem) -> tuple[float, str, str]:
    timestamp = _parse_history_timestamp(item.created_at or item.updated_at)
    return (timestamp, item.job_id, item.id)


def _history_visible_to_veyra(item: ImageHistoryItem, context: dict) -> bool:
    if not context.get("authenticated"):
        return not settings.veyra_auth_enabled
    if context.get("is_admin"):
        return True
    owner_id = _history_item_veyra_user_id(item)
    return owner_id is None or owner_id == context.get("user_id")


def _history_item_veyra_user_id(item: ImageHistoryItem) -> int | None:
    return _positive_int_or_none(getattr(item, "veyra_user_id", None))


def _with_veyra_history_access(item: ImageHistoryItem, context: dict) -> ImageHistoryItem:
    owner_id = _history_item_veyra_user_id(item)
    can_delete = _history_deletable_to_veyra(owner_id, context)
    if owner_id is not None:
        return item.model_copy(update={"can_delete": can_delete})
    return item.model_copy(update={"veyra_legacy_public": True, "record_label": "旧版生图记录", "can_delete": can_delete})


def _history_deletable_to_veyra(owner_id: int | None, context: dict) -> bool:
    if not settings.veyra_auth_enabled:
        return True
    if context.get("is_admin"):
        return True
    return owner_id is not None and owner_id == context.get("user_id")


def _history_output_veyra_user_id(metadata: dict | None) -> int | None:
    if not isinstance(metadata, dict):
        return None
    return _positive_int_or_none(metadata.get("veyra_user_id"))


def _positive_int_or_none(value) -> int | None:
    try:
        parsed = int(value or 0)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _parse_history_timestamp(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except ValueError:
        return 0.0


def _is_non_v1_history_job(job) -> bool:
    session = repository.get_session(job.session_id) if job.session_id else None
    return image_product(job, session.project_id if session else None) != "v1"


def _runtime_provider_settings_response(runtime_persistence_warning: str | None = None) -> RuntimeProviderSettingsResponse:
    from render_bridge_primary.thinking_models import thinking_candidates

    primary, backup, _ = thinking_candidates(settings.default_llm_model, settings.llm_gateway_base_url, settings.backup_llm_model)
    return RuntimeProviderSettingsResponse(
        default_image_provider=settings.default_image_provider,
        default_image_model=settings.default_image_model,
        openai_image_model=settings.openai_image_model,
        doubao_image_model=settings.doubao_image_model,
        gemini_image_model=settings.gemini_image_model,
        llm_gateway_api_key_configured=bool(settings.llm_gateway_api_key and settings.llm_gateway_base_url),
        llm_gateway_base_url=settings.llm_gateway_base_url,
        default_llm_provider=primary[0],
        default_llm_model=primary[1],
        backup_llm_provider=backup[0],
        backup_llm_model=backup[1],
        openai_llm_model=primary[1],
        kimi_llm_model=settings.kimi_llm_model,
        deepseek_llm_model=settings.deepseek_llm_model,
        image_work_intensity=settings.image_work_intensity,
        openai_base_url=settings.openai_base_url,
        openai_api_key_configured=bool(settings.openai_api_key),
        doubao_image_base_url=settings.doubao_image_base_url,
        doubao_image_api_key_configured=bool(settings.doubao_image_api_key),
        gemini_image_base_url=settings.gemini_image_base_url,
        gemini_image_api_key_configured=bool(settings.gemini_image_api_key),
        gemini_image_generation_enabled=bool(settings.gemini_image_generation_enabled),
        lab_llm_provider=primary[0],
        lab_llm_model=primary[1],
        lab_vision_provider=primary[0],
        lab_doubao_vision_model=settings.lab_doubao_vision_model,
        lab_doubao_vision_base_url=settings.lab_doubao_vision_base_url,
        lab_doubao_vision_api_key_configured=bool(settings.lab_doubao_vision_api_key),
        runtime_persistence_warning=runtime_persistence_warning,
        provider_notes={
            "openai_gpt_image": "OpenAI-compatible GPT Image provider is wired for live image generation.",
            "doubao_image": "Doubao Seedream image provider uses OpenAI-compatible /images/generations and does not support image edits.",
            "gemini_image": "Gemini image provider is wired for live generateContent image generation.",
            "thinking_models": "Prompt planning uses the selected thinking model first and automatically tries the configured fallback when the selected one fails.",
            "alchemy_lab_brain": "Alchemy Lab uses its own LLM/Vision gateway for intent planning and does not call the V2 Claude orchestrator.",
        },
    )


# UI/credential adapter only. Existing session checks, account service and role
# decisions are reused; API-key requests still execute the original V3 routes.
from app.api_access import install_api_access
from app.case_search_timing import CaseSearchTiming

install_api_access(
    app,
    session_user=lambda request, authorization: _veyra_user_id_from_request(request, authorization),
    account_loader=lambda user_id: _veyra_account(user_id),
    admin_resolver=lambda request, authorization: _require_veyra_admin(request, authorization),
)
app.add_middleware(CaseSearchTiming)


@app.get("/api-access", include_in_schema=False)
@app.get("/admin/api-access", include_in_schema=False)
def api_access_page():
    response = _asset_versioned_shell_response(STATIC_DIR / "api-access.html")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response


@app.api_route("/downloads/alchemy-developer-kit.zip", methods=["GET", "HEAD"], include_in_schema=False)
def latest_developer_kit():
    # Both guides are inside the archive, so they cannot embed its final digest.
    return RedirectResponse(download_url("alchemy-developer-kit.zip"), status_code=307,
                            headers={"Cache-Control": "no-store"})


@app.get("/open-platform", include_in_schema=False)
@app.get("/mcp-download", include_in_schema=False)
def mcp_download_page():
    response = _asset_versioned_shell_response(STATIC_DIR / "mcp-download.html", extra_assets={
        "__MCP_GUIDE_VERSION__": STATIC_DIR / "downloads" / "ALCHEMY_MCP_INSTALL.md",
        "__MCP_GUIDE_EN_VERSION__": STATIC_DIR / "downloads" / "ALCHEMY_MCP_INSTALL.en.md",
        "__TASK_LOOKUP_VERSION__": STATIC_DIR / "task-lookup.js",
    })
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response


@app.get("/mcp-download/guide.md", include_in_schema=False)
def mcp_install_guide(lang: str = Query(default="zh-CN")):
    filename = "ALCHEMY_MCP_INSTALL.en.md" if lang == "en" else "ALCHEMY_MCP_INSTALL.md"
    return FileResponse(
        STATIC_DIR / "downloads" / filename,
        media_type="text/plain",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/codex-workbench", include_in_schema=False)
def codex_workbench_page():
    response = _asset_versioned_shell_response(STATIC_DIR / "codex-workbench.html", extra_assets={
        "__CODEX_WORKBENCH_CSS_VERSION__": STATIC_DIR / "codex-workbench.css",
        "__LOCALE_CSS_VERSION__": STATIC_DIR / "alchemy-locale.css",
        "__CODEX_WORKBENCH_JS_VERSION__": STATIC_DIR / "codex-workbench.mjs",
    })
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    )
    return response


# Optional, isolated Bridge preview. No default provider/Brain/job mutation.
def _render_bridge_preview_project_snapshot(owner: str, project_id: str) -> dict | None:
    project = v3_route_handlers.project_service.project_store.get_project(project_id)
    if project is None or str(project.status) != "active":
        return None
    project_owner = _positive_int_or_none(dict(project.metadata or {}).get("veyra_user_id"))
    if owner == "local_preview":
        if settings.veyra_auth_enabled or project_owner is not None:
            return None
    elif project_owner is None or str(project_owner) != owner:
        return None
    snapshot = project.model_dump(mode="json")
    revision = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
    return {"revision": revision}


def _create_render_bridge_native_gateway(config):
    # Imported only for explicit native-development enablement. This does not
    # alter the existing provider registry or normal Generate route.
    from alchemy_creative_agent_3_0.app.product_api.render_bridge_facade import RenderBridgeNativeFacade
    from alchemy_creative_agent_3_0.app.product_api.render_bridge_native import NativeRenderBridgeGateway
    return NativeRenderBridgeGateway(
        allowed_profiles=config.native_profiles,
        facade=RenderBridgeNativeFacade(
            get_job_record=_v3_product_service.get_job_record,
            get_project_record=v3_route_handlers.project_service.project_store.get_project,
            enabled=True,
        ),
        service=_v3_product_service,
        project_service=v3_route_handlers.project_service,
        journal_root=config.storage / "native-registration",
        enabled=True,
    )


from app.integrations.render_bridge.admin import install_render_bridge_admin
from app.services.veyra_auth import node_reward_receipts, node_reward_wallet
install_render_bridge_admin(
    app,
    admin_resolver=lambda request, authorization: _require_veyra_admin(request, authorization),
    session_user=lambda request, authorization: _veyra_user_id_from_request(request, authorization),
    auth_enabled=lambda: settings.veyra_auth_enabled,
    project_snapshot=_render_bridge_preview_project_snapshot,
    native_gateway_factory=_create_render_bridge_native_gateway,
    account_loader=lambda user_id: _veyra_account(user_id),
    wallet_rewards=node_reward_wallet if settings.veyra_node_reward_credit_token else None,
    wallet_reward_receipts=node_reward_receipts if settings.veyra_node_reward_credit_token else None,
    node_rewards_database_path=media_store.root / "render_bridge" / "node-rewards.sqlite3",
)
