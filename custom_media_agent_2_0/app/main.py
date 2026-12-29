from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sqlite3
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4
from weakref import WeakValueDictionary

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi import Path as PathParameter
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.agents import AGENTS_SDK_AVAILABLE, CreativeManagerRuntime
from app.agents.runtime import resolve_generation_result
from app.config import ensure_runtime_dirs, settings
from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.repositories import repository
from app.schemas import (
    AssetContentUploadRequest,
    CreateCreativeRunRequest,
    CreateFeedbackRequest,
    FavoriteImageRequest,
    FavoriteReferenceAssetRequest,
    CreateImageJobRequest,
    CreateRevisionRunRequest,
    CreateUploadedAssetRequest,
    CreateUploadedAssetResponse,
    CreativeRun,
    FeedbackEvent,
    HealthIsolation,
    HealthResponse,
    ImageHistoryResponse,
    EvolinkCaseSearchRequest,
    EvolinkCaseSearchResponse,
    V2RuntimeModelSettingsRequest,
    V2RuntimeModelSettingsResponse,
    VeyraBillingSettingsRequest,
    VeyraBillingSettingsResponse,
)
from app.services.bootstrap import bootstrap_v2_repository
from app.services.access_bridge import verify_access_headers
from app.services.run_view import compact_run_view
from app.services.case_assets import card_thumbnail, read_case_asset, read_case_thumbnail
from app.services.case_preview_urls import thumbnail_asset_path
from app.services import case_intelligence
from app.services.case_display import chinese_cards, localized_case, localized_catalog
from app.services.evolink_search import CaseSearchCursorError, prewarm_evolink_search_index, search_evolink_cases
from app.services.case_search_timing import mark, trace_search
from app.services.case_vectors import InvalidSearchImage
from app.services.case_intelligence import (
    build_case_profile,
    get_prompt_case,
    list_templates,
    prewarm_case_search_index,
)
from app.services.claude_orchestrator import get_orchestrator_status
from app.services.generation import create_image_job
from app.services.favorites import FavoritesIndexNotReadyError, LegacyFavoritesImportError, list_favorite_ids, set_favorite
from app.services.history_reference_assets import create_reference_asset_from_history_output
from app.services.image_history import HistoryIndexNotReadyError, LegacyHistoryImportError, delete_image_history_item, list_image_history
from app.services.history_counts import HistoryCountIndexError
from app.services.history_thumbnails import read_history_preview, read_history_thumbnail
from app.services.ids import new_id
from app.services.revision import RevisionSourceError, build_revision_request
from app.services.resource_sync import get_sync_run, list_resource_providers, sync_resource_provider
from app.services.resource_sync_scheduler import ResourceSyncScheduler
from app.services.structured_case_gallery import media_file, reference_payload
from app.services.structured_previews import catalog_previews, gallery_revision, grid_urls, search_lead_card, search_previews
from app.services.structured_templates import structured_case_references, structured_template_catalog
from app.services.runtime_model_settings import (
    apply_persisted_runtime_model_settings,
    get_runtime_model_settings,
    update_runtime_model_settings,
)
from app.services.veyra_billing_settings import (
    apply_persisted_billing_settings,
    get_billing_settings,
    update_billing_settings,
)
from app.services.queue_worker import QueueWorker
from app.services import task_queue
from app.services.task_queue import (
    CreativeSubmissionConflict,
    QueueCapacityExceeded,
    QueueStorageBusy,
    enqueue_creative_task,
    Receipt,
    Submission,
    admit_direct,
    lookup_submission,
    order_finalizations_consistent,
    order_receipt,
    run_with_generation_capacity,
    get_run_snapshot,
    initialize_task_queue_async,
    task_queue_stats,
)
from app.services.generation_capacity import GenerationCapacityExceeded, GenerationCapacityStorageBusy
from app.services.uploaded_assets import (
    complete_uploaded_asset,
    create_uploaded_asset,
    get_uploaded_asset,
    read_uploaded_asset_content,
    store_uploaded_asset_content,
    store_uploaded_asset_bytes,
)
from app.services.veyra_auth import (
    VeyraAuthDisabled,
    VeyraAuthError,
    VeyraAuthMisconfigured,
    VeyraAuthUnauthorized,
    VeyraSub2APIClient,
    login_with_ticket,
    verify_session_token,
)
from app.services.veyra_usage import list_veyra_usage
from app.services.visual_review_agent import get_visual_review_agent_status, refresh_visual_review_agent
from app.repositories.memory import utc_now
from app.repositories.sqlite_calls import SQLiteStorageBusy, sqlite_calls
from render_bridge_primary.recovery import RecoveryTasks
from app.providers.images import list_v2_image_provider_capabilities
from app.services.output_storage import read_output_content
from app.services.output_storage import resolve_output_file
from render_bridge_primary.health import PrimaryHealthMonitor
from render_bridge_primary.canvas import terminal_canvas_error


logger = logging.getLogger(__name__)
creative_manager = CreativeManagerRuntime()
_TEMPLATE_RESPONSE_CACHE_MAX = 128
_template_response_cache: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
async def _run_sqlite_api_call(function, *args, **kwargs):
    try:
        return await sqlite_calls.run(function, *args, **kwargs)
    except CreativeSubmissionConflict:
        raise HTTPException(status_code=409, detail="This Idempotency-Key already belongs to a different request.") from None
    except SQLiteStorageBusy as exc:
        raise HTTPException(
            status_code=503,
            detail={"error_code": "storage_busy", "message": "Storage is busy; retry the request."},
            headers={"Retry-After": "1"},
        ) from exc


async def _run_sqlite_read_api_call(function, *args, **kwargs):
    """Queue only opted-in history reads within the shared bounded worker pool."""
    try:
        return await sqlite_calls.run_read(function, *args, **kwargs)
    except SQLiteStorageBusy as exc:
        raise HTTPException(
            status_code=503,
            detail={"error_code": "storage_busy", "message": "Storage is busy; retry the request."},
            headers={"Retry-After": "1"},
        ) from exc


_direct_recovery = RecoveryTasks()
_direct_executions: set[asyncio.Task] = set()
_publication_recovery = RecoveryTasks()
_direct_resume_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


async def _recover_direct_publications(_key: str) -> bool:
    from app.services.render_bridge_primary import maintain_completed_caches, publication_pending
    try:
        await asyncio.wait_for(maintain_completed_caches(), timeout=5)
        return publication_pending()
    except (TimeoutError, OSError, sqlite3.Error):
        return True


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_runtime_dirs()
    apply_persisted_runtime_model_settings()
    apply_persisted_billing_settings()
    creative_manager.refresh_runtime_config()
    refresh_visual_review_agent()
    bootstrap_v2_repository(seed_cases=True)
    await initialize_task_queue_async()
    startup_sync_task: asyncio.Task | None = None
    search_prewarm_task: asyncio.Task | None = None
    resource_sync_task: asyncio.Task | None = None
    resource_sync_stop: asyncio.Event | None = None
    queue_worker_task: asyncio.Task | None = None
    queue_worker_stop: asyncio.Event | None = None
    primary_health_task: asyncio.Task | None = None
    primary_health_task = asyncio.create_task(PrimaryHealthMonitor("v2").run_forever())
    if settings.sync_github_on_startup:
        startup_sync_task = asyncio.create_task(
            asyncio.to_thread(sync_resource_provider, EVOLINKAI_PROVIDER_ID, "remote")
        )
    search_prewarm_task = asyncio.create_task(_prewarm_case_search_index())
    if settings.enable_remote_github_sync and settings.resource_sync_interval_minutes > 0:
        resource_sync_stop = asyncio.Event()
        resource_sync_task = asyncio.create_task(
            ResourceSyncScheduler(provider_id=EVOLINKAI_PROVIDER_ID, mode="auto").run_forever(resource_sync_stop)
        )
    if settings.task_queue_inline_worker_enabled:
        queue_worker_stop = asyncio.Event()
        queue_worker_task = asyncio.create_task(
            QueueWorker(creative_manager).run_forever(queue_worker_stop)
        )
    direct_ids = await asyncio.to_thread(repository.pending_primary_job_ids)
    _direct_recovery.start(1)
    if not settings.task_queue_inline_worker_enabled:
        _publication_recovery.start(1)
        _publication_recovery.watch("v2-delivery", "startup", _recover_direct_publications, immediate=True)
    for job_id in direct_ids:
        _direct_recovery.watch("v2", job_id, _recover_direct_job, immediate=True)
    for task_id in await asyncio.to_thread(task_queue.pending_direct_ids):
        _direct_recovery.watch("v2-start", task_id, _recover_direct_submission, immediate=True)
    try:
        yield
    finally:
        # A short HTTP response does not end the direct operation. Drain its
        # lease before stopping the watchers it can hand off to.
        await asyncio.gather(*tuple(_direct_executions), return_exceptions=True)
        await _direct_recovery.close()
        await _publication_recovery.close()
    if startup_sync_task and not startup_sync_task.done():
        startup_sync_task.cancel()
    if search_prewarm_task and not search_prewarm_task.done():
        search_prewarm_task.cancel()
    await ResourceSyncScheduler.stop(resource_sync_task, resource_sync_stop)
    if queue_worker_stop:
        queue_worker_stop.set()
    if queue_worker_task and not queue_worker_task.done():
        queue_worker_task.cancel()
    if primary_health_task and not primary_health_task.done():
        primary_health_task.cancel()
        try:
            await primary_health_task
        except asyncio.CancelledError:
            pass


async def _prewarm_case_search_index() -> None:
    try:
        await asyncio.to_thread(lambda: grid_urls(settings.storage_dir, gallery_revision(settings.storage_dir)))
    except Exception:
        logger.exception("V2 structured thumbnail index prewarm failed")
    try:
        count = await asyncio.to_thread(prewarm_evolink_search_index)
        logger.info("V2 EvolinkAI browse index prewarmed: %d cases", count)
    except Exception:
        logger.exception("V2 EvolinkAI browse index prewarm failed")
    try:
        stats = await asyncio.to_thread(prewarm_case_search_index)
        logger.info("V2 case search index prewarmed: %s", stats)
    except Exception:
        logger.exception("V2 case search index prewarm failed")


app = FastAPI(title="Custom Media Agent 2.0 API", version=settings.version, lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def _redact_search_image_errors(request: Request, exc: RequestValidationError):
    # FastAPI otherwise includes the entire private bitmap in validation errors.
    if request.url.path == "/api/v2/prompt-cases/search":
        errors = [{k: field[k] for k in ("loc", "type", "msg")} for field in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(HistoryCountIndexError)
@app.exception_handler(HistoryIndexNotReadyError)
async def _history_count_index_error_response(_request: Request, _exc: HistoryCountIndexError) -> JSONResponse:
    logger.warning("V2 history derived counts require operator verification.")
    return JSONResponse(status_code=503, content={"detail": {
        "error_code": "history_index_unavailable",
        "message": "History is temporarily unavailable. An operator must verify and rebuild the history index.",
        "retryable": False,
    }})


@app.exception_handler(FavoritesIndexNotReadyError)
async def _favorites_index_not_ready_response(_request: Request, _exc: FavoritesIndexNotReadyError) -> JSONResponse:
    logger.warning("V2 favorites require explicit preparation.")
    return JSONResponse(status_code=503, content={"detail": {
        "error_code": "favorites_index_unavailable",
        "message": "Favorites are temporarily unavailable. An operator must prepare the favorites index.",
        "retryable": False,
    }})


@app.exception_handler(LegacyHistoryImportError)
@app.exception_handler(LegacyFavoritesImportError)
async def _legacy_import_error_response(_request: Request, exc: Exception) -> JSONResponse:
    code = "history_import_blocked" if isinstance(exc, LegacyHistoryImportError) else "favorites_import_blocked"
    logger.warning("Legacy data import blocked: %s", code)
    return JSONResponse(status_code=503, content={"detail": {
        "error_code": code,
        "message": "Stored legacy data requires repair before this operation can continue.",
        "retryable": False,
    }})


def _generation_capacity_http_error() -> HTTPException:
    return HTTPException(
        status_code=429,
        headers={"Retry-After": "5"},
        detail={
            "error_code": "generation_capacity",
            "message": "Image generation is busy. Please retry shortly.",
            "retryable": True,
            "retry_after_seconds": 5,
        },
    )


def _task_queue_capacity_http_error() -> HTTPException:
    return HTTPException(
        status_code=429,
        headers={"Retry-After": "30"},
        detail={
            "error_code": "task_queue_full",
            "message": "The image task queue is full. Please retry shortly.",
            "retryable": True,
            "retry_after_seconds": 30,
        },
    )


def _local_database_busy_http_error() -> HTTPException:
    return HTTPException(
        status_code=503,
        headers={"Retry-After": "5"},
        detail={
            "error_code": "local_database_busy",
            "message": "Local image work storage is busy. Please retry shortly.",
            "retryable": True,
            "retry_after_seconds": 5,
        },
    )
if settings.cors_allow_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
@app.get("/api/v2/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.service_name,
        version=settings.version,
        agent_runtime=settings.agent_runtime,
        agents_sdk_available=AGENTS_SDK_AVAILABLE,
        isolation=HealthIsolation(
            api_prefix=settings.api_prefix,
            db_namespace=settings.db_namespace,
            redis_prefix=settings.redis_prefix,
            storage_prefix=settings.object_storage_prefix,
            trace_project=settings.trace_project,
        ),
    )


@app.get("/api/v2/veyra/auth-policy")
def veyra_auth_policy():
    return {
        "enabled": settings.veyra_auth_enabled,
        "require_ui_auth": settings.veyra_require_ui_auth,
        "login_base_url": settings.veyra_login_base_url,
        "desktop_target": "alchemy",
        "mobile_target": "alchemy-mobile",
        "session_cookie_name": settings.veyra_session_cookie_name,
    }


@app.post("/api/v2/veyra/login")
async def veyra_login(body: dict, response: Response):
    try:
        ticket = str(body.get("ticket") or "").strip()
    except AttributeError:
        ticket = ""
    if not ticket:
        raise HTTPException(status_code=400, detail={"error_code": "veyra_ticket_required", "message": "Ticket is required."})
    try:
        session = await login_with_ticket(ticket)
        _set_veyra_session_cookie(response, str(session.get("access_token") or ""))
        return session
    except VeyraAuthDisabled as exc:
        raise HTTPException(status_code=404, detail={"error_code": exc.code, "message": "Veyra auth is disabled."}) from exc
    except VeyraAuthMisconfigured as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
    except VeyraAuthUnauthorized as exc:
        raise HTTPException(status_code=401, detail={"error_code": exc.code, "message": "Ticket is invalid or expired."}) from exc
    except VeyraAuthError as exc:
        _log_veyra_bridge_failure("login_ticket_exchange", exc)
        raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra bridge request failed."}) from exc


@app.post("/api/v2/veyra/logout")
def veyra_logout(response: Response):
    _clear_veyra_session_cookie(response)
    return {"ok": True}


@app.post("/api/v2/veyra/session-cookie")
def veyra_session_cookie(request: Request, response: Response, authorization: str = Header(default="")):
    if not settings.veyra_auth_enabled:
        _clear_veyra_session_cookie(response)
        return {"ok": True, "user_id": None, "auth_enabled": False}
    token = _veyra_session_token_from_request(request, authorization)
    user_id = _veyra_user_id_from_request(request, authorization)
    _set_veyra_session_cookie(response, token)
    return {"ok": True, "user_id": user_id}


@app.get("/api/v2/veyra/me")
async def veyra_me(request: Request, authorization: str = Header(default="")):
    if not settings.veyra_auth_enabled:
        raise HTTPException(
            status_code=401,
            detail={"error_code": "veyra_auth_disabled", "message": "Veyra auth is disabled."},
        )
    user_id = _veyra_user_id_from_request(request, authorization)
    try:
        account = await VeyraSub2APIClient().account(user_id)
    except VeyraAuthMisconfigured as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
    except VeyraAuthError as exc:
        _log_veyra_bridge_failure("account_read", exc)
        raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra bridge request failed."}) from exc
    return {"user": account.__dict__}


@app.get("/api/v2/veyra/history", response_model=ImageHistoryResponse)
async def veyra_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    favorite: bool = False,
    authorization: str = Header(default=""),
):
    if not settings.veyra_auth_enabled:
        return await _run_sqlite_read_api_call(
            list_image_history, limit=limit, offset=offset, favorite=favorite,
            veyra_user_id=None, include_legacy_public=True, include_all=True,
        )
    context = await _veyra_request_context(request, authorization)
    return await _run_sqlite_read_api_call(
        list_image_history,
        limit=limit,
        offset=offset,
        favorite=favorite,
        veyra_user_id=context["user_id"],
        include_legacy_public=True,
        include_all=context["is_admin"],
    )


@app.get("/api/v2/veyra/usage")
def veyra_usage(request: Request, limit: int = Query(default=50, ge=1, le=1000), authorization: str = Header(default="")):
    if not settings.veyra_auth_enabled:
        return {"items": [], "total": 0}
    user_id = _veyra_user_id_from_request(request, authorization)
    return list_veyra_usage(user_id, limit=limit)


@app.get("/api/v2/veyra/billing/settings", response_model=VeyraBillingSettingsResponse)
async def veyra_billing_settings(request: Request, rule_key: str | None = Query(default=None), authorization: str = Header(default="")):
    await _require_veyra_admin(request, authorization)
    return get_billing_settings(rule_key)


@app.get("/api/v2/veyra/billing/settings/public", response_model=VeyraBillingSettingsResponse)
def public_veyra_billing_settings(rule_key: str | None = Query(default=None)):
    return get_billing_settings(rule_key)


@app.post("/api/v2/veyra/billing/settings", response_model=VeyraBillingSettingsResponse)
async def update_veyra_billing_settings(
    body: VeyraBillingSettingsRequest,
    request: Request,
    authorization: str = Header(default=""),
):
    await _require_veyra_admin(request, authorization)
    return update_billing_settings(body)


def _set_veyra_session_cookie(response: Response, token: str) -> None:
    if not token:
        return
    response.set_cookie(
        settings.veyra_session_cookie_name,
        token,
        max_age=settings.veyra_session_ttl_seconds,
        path="/",
        httponly=True,
        secure=settings.veyra_session_cookie_secure,
        samesite="lax",
    )


def _clear_veyra_session_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.veyra_session_cookie_name,
        path="/",
        secure=settings.veyra_session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _veyra_session_token_from_request(request: Request, authorization: str = "") -> str:
    scheme, _, token = str(authorization or "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return str(request.cookies.get(settings.veyra_session_cookie_name) or "").strip()


def _veyra_user_id_from_request(request: Request, authorization: str = "") -> int:
    bridge_header_present = any(
        name in request.headers
        for name in (
            "x-alchemy-access-user",
            "x-alchemy-access-surfaces",
            "x-alchemy-access-request",
            "x-alchemy-access-issued",
            "x-alchemy-access-nonce",
            "x-alchemy-access-signature",
        )
    )
    if bridge_header_present:
        bridged = verify_access_headers(
            request.headers,
            method=request.method,
            path=request.url.path,
            secret=settings.alchemy_access_bridge_secret or "",
        )
        if bridged and "v2" in set(bridged.get("surfaces") or ()):
            request.state.delegated_access = True
            return int(bridged["user_id"])
        if bridge_header_present:
            raise HTTPException(
                status_code=401,
                detail={"error_code": "access_bridge_invalid", "message": "Alchemy access bridge identity is invalid."},
            )
    token = _veyra_session_token_from_request(request, authorization)
    if not token:
        raise HTTPException(status_code=401, detail={"error_code": "veyra_session_required", "message": "Veyra session is required."})
    try:
        return verify_session_token(token)
    except VeyraAuthUnauthorized as exc:
        raise HTTPException(status_code=401, detail={"error_code": exc.code, "message": "Veyra session is invalid."}) from exc
    except (VeyraAuthDisabled, VeyraAuthMisconfigured) as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc


def _require_veyra_user_if_enabled(request: Request, authorization: str = "") -> int | None:
    if not settings.veyra_auth_enabled:
        return None
    return _veyra_user_id_from_request(request, authorization)


async def _veyra_request_context(request: Request, authorization: str = "") -> dict:
    user_id = _veyra_user_id_from_request(request, authorization)
    try:
        account = await VeyraSub2APIClient().account(user_id)
    except VeyraAuthMisconfigured as exc:
        raise HTTPException(status_code=503, detail={"error_code": exc.code, "message": "Veyra auth is not configured."}) from exc
    except VeyraAuthError as exc:
        _log_veyra_bridge_failure("account_read", exc)
        raise HTTPException(status_code=502, detail={"error_code": exc.code, "message": "Veyra bridge request failed."}) from exc
    admin = not getattr(request.state, "delegated_access", False) and str(account.role).lower() == "admin"
    return {"user_id": user_id, "account": account, "is_admin": admin}


def _log_veyra_bridge_failure(operation: str, exc: VeyraAuthError) -> None:
    logger.warning(
        "Veyra bridge failed: operation=%s reason=%s error_type=%s",
        operation,
        getattr(exc, "reason", "unknown"),
        type(exc).__name__,
    )


async def _require_veyra_admin(request: Request, authorization: str = ""):
    context = await _veyra_request_context(request, authorization)
    account = context["account"]
    if not context["is_admin"]:
        raise HTTPException(status_code=403, detail={"error_code": "veyra_admin_required", "message": "Veyra admin role is required."})
    return account


def _with_veyra_user(body: CreateCreativeRunRequest, request: Request, authorization: str) -> CreateCreativeRunRequest:
    if not settings.veyra_auth_enabled:
        return body.model_copy(update={"veyra_user_id": None})
    return body.model_copy(update={"veyra_user_id": _veyra_user_id_from_request(request, authorization)})


async def _require_active_creative_template(case_id: str | None) -> None:
    if case_id is None:
        return
    case = await _run_sqlite_api_call(get_prompt_case, case_id)
    if case is None or not case.is_active:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "template_case_unavailable", "message": "The selected V2 template does not exist or is no longer active."},
        )


def _uploaded_asset_owner_id(asset_id: str) -> int | None:
    asset = get_uploaded_asset(asset_id)
    if not asset:
        return None
    try:
        owner_id = int(getattr(asset, "veyra_user_id", None) or 0)
    except (TypeError, ValueError):
        return None
    return owner_id if owner_id > 0 else None


def _require_uploaded_asset_visible(request: Request, asset_id: str, authorization: str = "") -> dict:
    asset = get_uploaded_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "asset_not_found", "message": "Uploaded asset not found."})
    if not settings.veyra_auth_enabled:
        return {"user_id": None, "is_admin": False, "owner_id": _uploaded_asset_owner_id(asset_id)}
    user_id = _veyra_user_id_from_request(request, authorization)
    owner_id = _uploaded_asset_owner_id(asset_id)
    if owner_id == user_id or (owner_id is None and not getattr(request.state, "delegated_access", False)):
        return {"user_id": user_id, "is_admin": False, "owner_id": owner_id}
    raise HTTPException(status_code=403, detail={"error_code": "veyra_asset_forbidden", "message": "Uploaded asset is not visible to this account."})


def _check_delegated_uploads(items, field: str, owner: int) -> None:
    # Check account and completion before admission. Legacy public gallery assets
    # do not authorize an API key to read an unowned original upload.
    for index, item in enumerate(items):
        asset_id = item if isinstance(item, str) else item.asset_id
        asset = get_uploaded_asset(asset_id.strip())
        if not asset:
            status, code = 404, "asset_not_found"
        elif not _consistent_owner([asset.veyra_user_id], owner):
            status, code = 403, "veyra_asset_forbidden"
        elif asset.status != "ready":
            status, code = 422, "asset_not_ready"
        else:
            continue
        loc = ["body", field, index]
        if not isinstance(item, str):
            loc.append("asset_id")
        raise HTTPException(status, detail={"error_code": code, "fields": [{"loc": loc, "type": code}]})


async def _validate_new_creative_request(request: Request, body: CreateCreativeRunRequest) -> None:
    await _require_active_creative_template(body.template_case_id)
    if body.assets and getattr(request.state, "delegated_access", False):
        await _run_sqlite_read_api_call(_check_delegated_uploads, body.assets, "assets", body.veyra_user_id)


def _require_creative_asset_count(raw_assets) -> None:
    seen: set[str] = set()
    for item in raw_assets or []:
        asset_id = item if isinstance(item, str) else getattr(item, "asset_id", "")
        clean = str(asset_id or "").strip()
        if clean:
            seen.add(clean)
    if len(seen) > settings.max_uploaded_asset_count:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "asset_count_exceeded",
                "message": f"最多可绑定 {settings.max_uploaded_asset_count} 张上传素材。",
            },
        )


def _image_job_with_veyra_user(body: CreateImageJobRequest, request: Request, authorization: str) -> CreateImageJobRequest:
    if not settings.veyra_auth_enabled:
        return body.model_copy(update={"veyra_user_id": None})
    return body.model_copy(update={"veyra_user_id": _veyra_user_id_from_request(request, authorization)})


def _v2_output_owner_id(output_id: str) -> int | None:
    output = repository.get_output(output_id)
    metadata = output.metadata if output else {}
    if not metadata:
        from app.services.image_history import get_prepared_image_history_item

        item = get_prepared_image_history_item(output_id)
        metadata = item.metadata if item else {}
    try:
        owner_id = int((metadata or {}).get("veyra_user_id") or 0)
    except (TypeError, ValueError):
        return None
    return owner_id if owner_id > 0 else None


async def _require_output_visible(request: Request, output_id: str, authorization: str = "", *, allow_legacy_public: bool = True) -> dict:
    if not settings.veyra_auth_enabled:
        owner_id = await _run_sqlite_api_call(_v2_output_owner_id, output_id)
        return {"user_id": None, "is_admin": False, "owner_id": owner_id}
    context = await _veyra_request_context(request, authorization)
    owner_id = await _run_sqlite_api_call(_v2_output_owner_id, output_id)
    if context["is_admin"] or owner_id == context["user_id"] or (allow_legacy_public and owner_id is None):
        return {**context, "owner_id": owner_id}
    raise HTTPException(status_code=403, detail={"error_code": "veyra_output_forbidden", "message": "Output is not visible to this account."})


_SUBMISSION_KEY_SCHEMA = {
    "format": "uuid",
    "pattern": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$",
}
SubmissionKeyPath = Annotated[str, PathParameter(
    description="Original Idempotency-Key (UUID v4). Never generate a new key for lookup.",
    json_schema_extra=_SUBMISSION_KEY_SCHEMA,
)]
SubmissionHeader = Annotated[str | None, Header(
    alias="Idempotency-Key",
    description=(
        "Optional hyphenated UUID v4. Generate once per task with crypto.randomUUID() or Node.js randomUUID(). "
        "Save and reuse the same key and body to recover the original run_id or job_id."
    ),
    examples=["12345678-1234-4123-a123-1234567890ab"],
    json_schema_extra=_SUBMISSION_KEY_SCHEMA,
)]


def _submission(request, key, owner, kind, payload) -> Submission | None:
    if key is None:
        return None
    if isinstance(request, Request) and len(request.headers.getlist("idempotency-key")) > 1:
        raise HTTPException(422, detail={"code": "invalid_submission_id"})
    return Submission.from_request(_submission_task_id(key, owner), owner, kind, payload)


def _run_view(request: Request) -> str:
    if not isinstance(request, Request):
        return "full"
    explicit = request.query_params.getlist("view") if request.scope.get("query_string") else []
    if len(explicit) > 1 or (explicit and explicit[0] not in ("full", "compact")):
        raise HTTPException(422, detail={"error_code": "ambiguous_run_view"})
    if explicit:
        return explicit[0]
    # The gateway strips any caller-supplied access headers and sets this
    # display preference. It never grants access or changes task identity.
    return "compact" if request.headers.get("x-alchemy-access-run-view") == "compact" else "full"


def _public_run(run, view: str):
    if not isinstance(run, CreativeRun):
        return run  # Admission without a snapshot has an identifier only.
    # Older direct runs could claim success while their image was still queued.
    # Correct the response only. A read must never save or resubmit a job.
    if run.status == "completed":
        projected = resolve_generation_result(run, run.generation_jobs)
        if projected.status != run.status:
            run = projected.model_copy(update={"updated_at": run.updated_at})
    # Terminal canvas errors on existing runs only have a generic Bridge
    # code on the child. Expose the specific, known reason on both views
    # without changing the stored result or its non-retryable child.
    if run.status == "failed" and not run.failure_code:
        failed = next((job for job in run.generation_jobs if job.status == "failed"), None)
        if failed and failed.run_id == run.run_id and (state := terminal_canvas_error(failed.error)):
            run = run.model_copy(update={"failure_code": state})
    # A stage's last progress update may predate the durable terminal state.
    summary = run.progress_summary
    status = "success" if run.status == "completed" else run.status
    if summary and summary.get("status") != status and (
        status in {"failed", "cancelled", "success", "blocked_by_policy"} or summary.get("status") == "success"
    ):
        run = run.model_copy(update={"progress_summary": {
            **summary, "status": status, "updated_at": run.updated_at.isoformat(),
        }})
    return compact_run_view(run) if view == "compact" else run


def _submission_result(receipt: Receipt, owner: int | None):
    # The receipt identifies the operation. Always obtain state from the owning
    # execution path, including later bridge finalization or settlement.
    identifier = receipt.resource_id
    if receipt.kind == "image_job":
        job = repository.get_image_job(identifier)
        if job is not None:
            _require_image_job_owner(job, owner)
            return _direct_projection(job, owner, True)
    else:
        run = get_run_snapshot(identifier) if receipt.queued else repository.get_creative_run(identifier)
        if run is not None:
            if owner is not None and not _run_owned_by(run, owner):
                raise HTTPException(404, detail={"error_code": "run_not_found"})
            return run if receipt.queued else _direct_projection(run, owner, False)
    # The admission may have committed immediately before the first snapshot.
    # An absent projection never grants permission to start another operation.
    return _pending_direct(identifier, owner, receipt.kind == "image_job") or JSONResponse(
        {**receipt.identifiers(), "status": "queued"}, status_code=202, headers={"Cache-Control": "no-store"})


def _committed_direct_result(run: CreativeRun, owner: int | None) -> CreativeRun | None:
    """The native job write can survive a crash immediately before the parent write."""
    if not run.generation_jobs:
        return None
    jobs = []
    for expected in run.generation_jobs:
        job = repository.get_image_job(expected.job_id)
        if (not job or job.job_id != expected.job_id or job.run_id != run.run_id
                or job.veyra_user_id != owner or job.status not in {"completed", "failed", "cancelled"}
                or (job.status == "completed" and not job.outputs)
                or any(output.job_id != job.job_id for output in job.outputs)):
            return None
        jobs.append(job)
    resolved = resolve_generation_result(run, jobs)
    if owner is not None and not _run_owned_by(resolved, owner):
        return None
    return resolved.model_copy(update={"updated_at": max(job.updated_at for job in jobs)})


def _needs_direct_check(run: CreativeRun) -> bool:
    # Include old "completed" parents that still held an in-flight child when
    # the owner exited. An already consistent result needs no further reads.
    return run.status in {"generating", "reviewing", "safety_checking"} or (
        run.status == "completed" and any(job.status in {"running", "queued"} for job in run.generation_jobs)
    )


def _direct_projection(snapshot, owner, image):
    if not (snapshot.status == "running" if image else _needs_direct_check(snapshot)):
        return snapshot
    identifier = snapshot.job_id if image else snapshot.run_id
    pending = _pending_direct(identifier, owner, image, running=True)
    if pending:
        from app.services import render_bridge_primary
        if not image and (result := _committed_direct_result(snapshot, owner)) is not None:
            return result
        # A frozen request belongs to the existing bridge reconciliation path.
        jobs = [snapshot] if image else snapshot.generation_jobs
        if not any(render_bridge_primary.load_frozen(job.job_id) for job in jobs):
            return pending
    return snapshot


def _pending_direct(identifier, owner, image, *, running=False):
    status = task_queue.direct_state(identifier, owner, image, running=running)
    if not status:
        return None
    return _direct_receipt(identifier, image, status)


def _direct_receipt(identifier, image, status="queued"):
    data = {"job_id" if image else "run_id": identifier, "status": status}
    resource = "image/jobs" if image else "creative/runs"
    headers = {"Cache-Control": "private, no-store", "Location": f"/api/v2/{resource}/{identifier}"}
    if status == "pending_confirmation":
        data["error"] = {"error_code": "direct_outcome_unknown", "retryable": False,
                         "message": "Original submission found. Execution is unconfirmed. Keep the original ID and do not resubmit."}
    else:
        headers["Retry-After"] = "2"
    return JSONResponse(data, status_code=202, headers=headers)


async def _replay(submission: Submission | None):
    if submission is None:
        return None
    receipt = await _run_sqlite_api_call(lookup_submission, submission.task_id, submission.owner, submission)
    if receipt is not None:
        return await _run_sqlite_api_call(_submission_result, receipt, submission.owner)
    return None


async def _execute_direct(body, **kwargs):
    if isinstance(body, CreateImageJobRequest):
        job = await create_image_job(body, **kwargs)
        if job.status == "queued":
            _direct_recovery.watch("v2", job.job_id, _recover_direct_job)
        return job
    run = await creative_manager.run(body, **kwargs)
    for job in run.generation_jobs:
        if (job.error or {}).get("error_code") == "bridge_finalization_wait":
            _direct_recovery.watch("v2", job.job_id, _recover_direct_job)
    return await _resume_direct_bridge_run(run)


async def _start_direct(start, body, identifier):
    with task_queue.direct_start(start):
        result = await _execute_direct(body, **{"job_id" if isinstance(body, CreateImageJobRequest) else "run_id": identifier})
        await asyncio.to_thread(start.finish)
        return result


async def _recover_direct_submission(task_id: str) -> bool:
    async def recover():
        token = task_queue.current_lease_token.get()
        saved = await asyncio.to_thread(task_queue.claim_direct_start, task_id, token)
        if not saved:
            return False
        start = task_queue.DirectStart(task_id, token)
        identifier = saved["resource_id"]
        image = saved["kind"] == "image_job"
        body = (CreateImageJobRequest if image else CreateCreativeRunRequest).model_validate(saved["request"])
        if body.veyra_user_id != saved["owner"] or saved["kind"] not in ("creative_run", "revision_run", "image_job"):
            raise task_queue.StaleTaskClaim("Direct request does not match its admission.")
        # Repository writes can survive a crash before the queue transaction
        # commits. Never treat an execution or a final state as a fresh start.
        previous = await asyncio.to_thread(repository.get_image_job if image else repository.get_creative_run, identifier)
        if previous is not None and (image or previous.run_id != identifier or previous.veyra_user_id != saved["owner"]
                                     or previous.generation_jobs or previous.status not in
                                     {"planning", "retrieving_cases", "composing_prompt", "safety_checking"}):
            await asyncio.to_thread(start.finish)
            return False
        await _start_direct(start, body, identifier)
        return False

    try:
        return await run_with_generation_capacity(recover)
    except (GenerationCapacityExceeded, GenerationCapacityStorageBusy, SQLiteStorageBusy):
        return True


async def _run_direct(submission, *, body, admitted=None):
    async def start_once():
        if submission is None:
            return await _execute_direct(body)
        image = submission.kind == "image_job"
        identifier = new_id("job" if image else "run")
        token = task_queue.current_lease_token.get() or task_queue.local_owner.new_token()
        previous = await _run_sqlite_api_call(admit_direct, submission, identifier,
                                              body.model_dump(mode="json"), token)
        if previous is not None:
            return await _run_sqlite_api_call(_submission_result, previous, submission.owner)
        if admitted is not None:
            # Only the SQLite winner can publish an ID. The existing lease
            # remains held through planning, provider dispatch and settlement.
            admitted.set_result(identifier)
        return await _start_direct(task_queue.DirectStart(submission.task_id, token), body, identifier)

    try:
        # Reserve only inside the shielded capacity lease. A rejected request
        # has not been admitted, and caller cancellation cannot release the key.
        return await run_with_generation_capacity(start_once)
    except GenerationCapacityExceeded as exc:
        if (previous := await _replay(submission)) is not None:
            return previous
        raise _generation_capacity_http_error() from exc
    except GenerationCapacityStorageBusy as exc:
        raise _local_database_busy_http_error() from exc


# Pre-receipt clients often read the complete plan or output inline. Give
# those unkeyed calls a bounded legacy window, never the proxy's full budget.
_LEGACY_DIRECT_INLINE_SECONDS = 5.0


async def _submit_direct(submission, body, kind):
    """Return a durable receipt without making HTTP own the execution lifetime."""
    inline_seconds = _LEGACY_DIRECT_INLINE_SECONDS if submission is None else 0.25
    if submission is None:
        # Legacy requests without a key stay independent, including identical
        # prompts. Only a caller-saved key can recover a lost initial response.
        owner = body.veyra_user_id
        submission = Submission.from_request(_submission_task_id(str(uuid4()), owner), owner, kind,
                                             body.model_dump(mode="json"))
    admitted = asyncio.get_running_loop().create_future()
    work = asyncio.create_task(_run_direct(submission, body=body, admitted=admitted))
    _direct_executions.add(work)

    def detached_result(task):
        if not task.cancelled() and (exc := task.exception()) is not None:
            logger.error("Detached V2 direct execution stopped (%s)", type(exc).__name__)
            # Only a still-unconsumed, validated start is recoverable. The
            # original receipt is fenced before the first provider handoff.
            if admitted.done():
                _direct_recovery.watch("v2-start", submission.task_id, _recover_direct_submission)

    work.add_done_callback(_direct_executions.discard)
    try:
        # wait() neither cancels the owner on a disconnect nor releases its
        # capacity when we stop waiting. Reject invalid/busy calls as before.
        await asyncio.wait((work, admitted), return_when=asyncio.FIRST_COMPLETED)
        if not work.done():
            # Preserve inline results for quick legacy operations, never wait
            # for a slow planner, image provider, or review to finish.
            await asyncio.wait((work,), timeout=inline_seconds)
        if work.done():
            return work.result()
    except asyncio.CancelledError:
        work.add_done_callback(detached_result)
        raise
    work.add_done_callback(detached_result)
    return _direct_receipt(admitted.result(), kind == "image_job")


async def _creative_request(body, request, authorization, key):
    run_request = _with_veyra_user(body, request, authorization)
    submission = None
    if key is not None:
        submission = _submission(request, key, run_request.veyra_user_id, "creative_run",
                                 _creative_run_payload(run_request))
    previous = await _replay(submission)
    if previous is None:
        _require_creative_asset_count(body.assets)
        await _validate_new_creative_request(request, run_request)
    return run_request, submission, previous


_SUBMISSION_RESPONSES = {409: {"description": "The same Idempotency-Key was used with a different request."}}


@app.post("/api/v2/creative/runs", status_code=202, responses=_SUBMISSION_RESPONSES)
async def create_creative_run(body: CreateCreativeRunRequest, request: Request, authorization: str = Header(default=""),
                              idempotency_key: SubmissionHeader = None):
    view = _run_view(request)
    run_request, submission, previous = await _creative_request(body, request, authorization, idempotency_key)
    if previous is not None:
        return _public_run(previous, view)

    return _public_run(await _submit_direct(submission, run_request, "creative_run"), view)


_DIRECT_BRIDGE_RESUME_BUDGET_SECONDS = 600.0
_DIRECT_BRIDGE_RESUME_POLL_SECONDS = 1.0


async def _save_direct_bridge_run_projection(run: CreativeRun, job):
    matches = [index for index, item in enumerate(run.generation_jobs) if item.job_id == job.job_id]
    if len(matches) != 1:
        return run
    jobs = list(run.generation_jobs)
    jobs[matches[0]] = job
    updated = resolve_generation_result(run, jobs)
    return await _run_sqlite_api_call(repository.save_creative_run, updated)


async def _resume_direct_bridge_run(run: CreativeRun) -> CreativeRun:
    from app.services import render_bridge_primary

    pending = next((job for job in run.generation_jobs
                    if job.provider_id == "render_bridge"
                    and (job.error or {}).get("error_code") == "bridge_wait"
                    and (job.error or {}).get("retryable") is True), None)
    if pending is None:
        return run
    frozen = render_bridge_primary.load_frozen(pending.job_id)
    if frozen is None or frozen.get("queue_task_id") is not None:
        return run

    loop = asyncio.get_running_loop()
    deadline = loop.time() + _DIRECT_BRIDGE_RESUME_BUDGET_SECONDS
    job = pending
    while loop.time() < deadline:
        await asyncio.sleep(min(_DIRECT_BRIDGE_RESUME_POLL_SECONDS, max(0.0, deadline - loop.time())))
        job = await create_image_job(
            render_bridge_primary.frozen_request(frozen),
            job_id=frozen["job_id"],
            created_at=datetime.fromisoformat(frozen["created_at"]),
            _qr_preservation_enabled=frozen["qr"] is True,
        )
        if (job.error or {}).get("error_code") == "bridge_finalization_wait":
            _direct_recovery.watch("v2", job.job_id, _recover_direct_job)
            return await _save_direct_bridge_run_projection(run, job)
        if job.status in {"completed", "cancelled"}:
            return await _save_direct_bridge_run_projection(run, job)
        error = job.error or {}
        if job.status == "failed" and not (
            error.get("provider") == "render_bridge"
            and error.get("error_code") == "bridge_wait"
            and error.get("retryable") is True
        ):
            return await _save_direct_bridge_run_projection(run, job)

    error = dict(job.error or {})
    detail = dict(error.get("detail") or {})
    detail.update({"state": "bridge_wait_budget_exhausted", "queue_reconciliation_required": True})
    error.update({
        "provider": "render_bridge",
        "message": "Render Bridge did not return a final image within 600 seconds. The original task is retained for manual recovery; API fallback was not started.",
        "error_code": "bridge_wait",
        "retryable": False,
        "detail": detail,
    })
    timed_out = job.model_copy(update={
        "status": "failed",
        "error": error,
        "updated_at": datetime.now(timezone.utc),
    })
    await _run_sqlite_api_call(repository.save_image_job, timed_out)
    return await _save_direct_bridge_run_projection(run, timed_out)


@app.post(
    "/api/v2/creative/runs/async",
    status_code=202,
    responses=_SUBMISSION_RESPONSES,
)
async def create_creative_run_async(
    body: CreateCreativeRunRequest,
    request: Request,
    authorization: str = Header(default=""),
    idempotency_key: SubmissionHeader = None,
):
    view = _run_view(request)
    run_request, submission, previous = await _creative_request(body, request, authorization, idempotency_key)
    if previous is not None:
        return _public_run(previous, view)
    return _public_run(await _enqueue_creative_run(run_request, kind="creative_run", submission=submission), view)


def _submission_task_id(key: str, owner: int | None) -> str:
    try:
        submission_id = UUID(key)
        if submission_id.version != 4 or str(submission_id) != key.lower():
            raise ValueError
    except ValueError:
        raise HTTPException(422, detail=(
            "Idempotency-Key must be a UUIDv4. Generate it once for a new task with crypto.randomUUID() "
            "or randomUUID() from node:crypto. "
            "Reuse the same Idempotency-Key and request body when retrying that task."
        )) from None
    return "submission_" + hashlib.sha256(f"{owner}:{submission_id}".encode()).hexdigest()


def _order_matches(identifier, owner, kind, admission):
    receipt = order_receipt(identifier, owner, kind, admission)
    if receipt is None:
        return False
    if kind == "image_job":
        job = repository.get_image_job(identifier)
        if not job or job.job_id != identifier or job.veyra_user_id != owner:
            return False
        jobs = [job]
    else:
        run = (get_run_snapshot(identifier, receipt_owner=owner) if receipt.queued
               else repository.get_creative_run(identifier))
        if (not run or run.run_id != identifier or run.veyra_user_id != owner or not _run_owned_by(run, owner)
                or any(job.run_id != identifier for job in run.generation_jobs)):
            return False
        jobs = run.generation_jobs
    # The delivery store can outlive a queue snapshot. Missing copies are not
    # new evidence, but an explicit contradiction must veto attribution.
    for job in jobs:
        stored = job if kind == "image_job" else repository.get_image_job(job.job_id)
        if stored and (stored.job_id != job.job_id or stored.run_id != job.run_id or
                       not _consistent_owner([owner, stored.veyra_user_id,
                                              *(o.metadata.get("veyra_user_id") for o in stored.outputs)], owner)):
            return False
        for out in job.outputs:
            delivery = repository.get_output(out.output_id)
            if delivery and (delivery.output_id != out.output_id or delivery.job_id != job.job_id):
                return False
            if (out.job_id != job.job_id or not _consistent_owner(
                    [owner, out.metadata.get("veyra_user_id"),
                     delivery.metadata.get("veyra_user_id") if delivery else None], owner)):
                return False
    return order_finalizations_consistent(owner, receipt, [job.job_id for job in jobs])


@app.get("/api/v2/order-ownership")
async def verify_order_ownership(
    request: Request, task_id: Annotated[str, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")],
    kind: Literal["creative_run", "revision_run", "image_job"] = "creative_run",
    proof: Literal["key", "history"] = "key",
    key: str | None = Header(default=None, alias="X-Alchemy-Order-Key", description="Original UUID v4."),
):
    owner = _require_veyra_user_if_enabled(request)
    if type(owner) is not int or owner <= 0 or not getattr(request.state, "delegated_access", False):
        raise HTTPException(401, detail={"error_code": "order_api_key_required"})
    denied = HTTPException(404, detail={"error_code": "order_not_verified"})
    if (len(request.headers.getlist("X-Alchemy-Order-Key")) != int(proof == "key")
            or any(k not in {"task_id", "kind", "proof"} or len(request.query_params.getlist(k)) != 1
                   for k in request.query_params)):
        raise denied
    try:
        admission = _submission_task_id(key, owner) if key is not None else None
    except HTTPException:
        raise denied from None
    if not await _run_sqlite_read_api_call(_order_matches, task_id, owner, kind, admission):
        raise denied
    return JSONResponse({"verified": True, "product": "v2", "proof": proof, "task_id": task_id, "kind": kind},
                        headers={"Cache-Control": "private, no-store", "Vary": "Authorization"})


@app.get("/api/v2/creative/submissions/{submission_id}")
async def read_submission(submission_id: SubmissionKeyPath, request: Request, authorization: str = Header(default="")):
    owner = _require_veyra_user_if_enabled(request, authorization)
    if not owner:
        raise HTTPException(401, detail={"error_code": "veyra_session_required"})
    task_id = _submission_task_id(submission_id, owner)
    receipt = await _run_sqlite_read_api_call(lookup_submission, task_id, owner)
    if not receipt:
        raise HTTPException(status_code=404, detail={"error_code": "submission_not_found"})
    return JSONResponse(receipt.identifiers(), headers={"Cache-Control": "private, no-store"})


def _creative_run_payload(request: CreateCreativeRunRequest) -> dict:
    payload = request.model_dump(mode="json")
    # Keep previously admitted idempotent submissions comparable across versions.
    if request.edit_source_asset_id is None:
        payload.pop("edit_source_asset_id")
    return payload


def _persist_queued_run(
    request: CreateCreativeRunRequest, *, kind: str, submission: Submission | None = None
):
    queued = creative_manager.build_queued_run(request)
    payload = _creative_run_payload(request)
    if submission:
        enqueue_creative_task(kind=kind, request_payload=payload, queued_run=queued, submission=submission)
        receipt = lookup_submission(submission.task_id, submission.owner, submission)
        if receipt is None:
            raise QueueStorageBusy("Committed V2 submission receipt is unavailable.")
        if receipt.resource_id != queued.run_id:
            return _submission_result(receipt, submission.owner)
    else:
        enqueue_creative_task(kind=kind, request_payload=payload, queued_run=queued)
    return queued


async def _enqueue_creative_run(
    request: CreateCreativeRunRequest, *, kind: str, submission: Submission | None = None
):
    try:
        return await _run_sqlite_api_call(_persist_queued_run, request, kind=kind, submission=submission)
    except QueueCapacityExceeded as exc:
        raise _task_queue_capacity_http_error() from exc
    except QueueStorageBusy as exc:
        raise _local_database_busy_http_error() from exc


@app.post("/api/v2/uploads", response_model=CreateUploadedAssetResponse)
def create_upload(body: CreateUploadedAssetRequest, request: Request, authorization: str = Header(default="")) -> CreateUploadedAssetResponse:
    user_id = _require_veyra_user_if_enabled(request, authorization)
    return create_uploaded_asset(body, veyra_user_id=user_id)


@app.put("/api/v2/uploads/{asset_id}/content")
async def put_upload_content(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_uploaded_asset_visible(request, asset_id, authorization)
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        body = AssetContentUploadRequest.model_validate(await request.json())
        asset = store_uploaded_asset_content(asset_id, body)
    else:
        mime_type = request.headers.get("x-asset-mime-type") or content_type or None
        asset = store_uploaded_asset_bytes(asset_id, await request.body(), mime_type=mime_type)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "asset_not_found", "message": "Uploaded asset not found."})
    if asset.status == "failed":
        error = asset.error or {}
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": error.get("code") or "invalid_asset_content",
                "message": error.get("message") or "Asset content is invalid.",
            },
        )
    return asset


@app.post("/api/v2/uploads/{asset_id}/complete")
def complete_upload(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_uploaded_asset_visible(request, asset_id, authorization)
    asset = complete_uploaded_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "asset_not_found", "message": "Uploaded asset not found."})
    return asset


@app.get("/api/v2/uploads/{asset_id}")
def upload_detail(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_uploaded_asset_visible(request, asset_id, authorization)
    asset = get_uploaded_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "asset_not_found", "message": "Uploaded asset not found."})
    return asset


@app.get("/api/v2/uploads/{asset_id}/content")
def upload_content(asset_id: str, request: Request, authorization: str = Header(default="")):
    _require_uploaded_asset_visible(request, asset_id, authorization)
    asset = read_uploaded_asset_content(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "asset_content_not_found", "message": "Uploaded asset content not found."})
    content, media_type = asset
    return Response(content=content, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/v2/orchestrator/status")
def orchestrator_status(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return get_orchestrator_status()


@app.get("/api/v2/task-queue/status")
def task_queue_status(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return task_queue_stats()


@app.get("/api/v2/review-agent/status")
def review_agent_status(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return get_visual_review_agent_status()


@app.get("/api/v2/provider-capabilities")
async def provider_capabilities(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return {"providers": [item.model_dump(mode="json") for item in await list_v2_image_provider_capabilities()]}


@app.get("/api/v2/runtime/model-settings", response_model=V2RuntimeModelSettingsResponse)
def runtime_model_settings(request: Request, authorization: str = Header(default="")) -> V2RuntimeModelSettingsResponse:
    _require_veyra_user_if_enabled(request, authorization)
    return get_runtime_model_settings()


@app.post("/api/v2/runtime/model-settings", response_model=V2RuntimeModelSettingsResponse)
def update_model_settings(body: V2RuntimeModelSettingsRequest, request: Request, authorization: str = Header(default="")) -> V2RuntimeModelSettingsResponse:
    _require_veyra_user_if_enabled(request, authorization)
    updated = update_runtime_model_settings(body)
    creative_manager.refresh_runtime_config()
    refresh_visual_review_agent()
    return updated


@app.get("/api/v2/creative/runs/{run_id}")
async def get_creative_run(
    run_id: str,
    request: Request,
    response: Response,
    authorization: str = Header(default=""),
    view: Annotated[Literal["full", "compact"], Query(
        description="Override the API key default for this read. Compact keeps status, outputs and review verdicts.",
    )] = "full",
):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    if len(request.query_params.getlist("view")) > 1:
        raise HTTPException(status_code=422, detail={"error_code": "ambiguous_run_view"})
    run = await _run_sqlite_read_api_call(lambda: get_run_snapshot(run_id) or repository.get_creative_run(run_id))
    if not run and (pending := await _run_sqlite_read_api_call(_pending_direct, run_id, user_id, False)):
        return pending
    if not run or run.run_id != run_id or (settings.veyra_auth_enabled and not _run_owned_by(run, user_id)):
        raise HTTPException(status_code=404, detail={"error_code": "run_not_found", "message": "Creative run not found."})
    response.headers["Cache-Control"] = "private, no-store"
    if _needs_direct_check(run):
        run = await _run_sqlite_read_api_call(_direct_projection, run, user_id, False)
    return _public_run(run, view)


@app.post("/api/v2/prompt-cases/search", response_model=EvolinkCaseSearchResponse)
def search_cases(body: EvolinkCaseSearchRequest, request: Request, response: Response,
                 authorization: str = Header(default=""), lang: str = ""):
    try:
        with trace_search(response):
            _require_veyra_user_if_enabled(request, authorization)
            mark("auth")
            result = search_evolink_cases(body)
            mark("rank")
            page = search_previews(result, settings.storage_dir)
            hint = request.headers.get("X-Alchemy-Search-Card")
            card = None
            if hint and not body.cursor:
                card = search_lead_card(page, settings.storage_dir, hint)
                mark("card")
        zh = chinese_cards(lang)
        if not card and not zh:
            return page
        payload = page.model_dump(mode="json")
        if zh:
            payload = localized_catalog(payload)
        headers = {"Server-Timing": response.headers["Server-Timing"]}
        if card:
            payload["lead_card"] = card
            headers.update({"Cache-Control": "private, no-store", "Vary": "X-Alchemy-Search-Card"})
        return JSONResponse(payload, headers=headers)
    except InvalidSearchImage as exc:
        raise HTTPException(status_code=422, detail={
            "error_code": "invalid_case_search_image",
            "message": "Use one still JPEG, PNG or WebP up to 512 KiB and 4 MP. Send plain base64 without a URL prefix.",
        }) from exc
    except CaseSearchCursorError as exc:
        if exc.stale:
            raise HTTPException(status_code=409, detail={
                "error_code": "case_search_index_changed",
                "message": "The catalog was updated. Start the same search at the first page.",
            }) from exc
        raise HTTPException(status_code=422, detail={
            "error_code": "invalid_case_search_cursor",
            "message": "Use the cursor returned for the same query and filters.",
        }) from exc


@app.get("/api/v2/case-profiles/{case_id}")
def case_profile(case_id: str, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    case = get_prompt_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail={"error_code": "case_not_found", "message": "Prompt case not found."})
    return build_case_profile(case)


@app.get("/api/v2/prompt-cases/{case_id}")
def get_case(case_id: str, request: Request, authorization: str = Header(default=""), lang: str = ""):
    _require_veyra_user_if_enabled(request, authorization)
    case = get_prompt_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail={"error_code": "case_not_found", "message": "Prompt case not found."})
    return localized_case(case) if chinese_cards(lang) else case


@app.get("/api/v2/templates")
def templates(
    request: Request,
    category: str | None = None,
    use_case: str | None = None,
    limit: int = Query(default=24, ge=1, le=1000),
    authorization: str = Header(default=""),
    lang: str = "",
):
    _require_veyra_user_if_enabled(request, authorization)
    payload = {"templates": list_templates(category=category, use_case=use_case, limit=limit)}
    return localized_catalog(payload) if chinese_cards(lang) else payload


@app.get("/api/v2/structured-templates")
def structured_templates(request: Request, authorization: str = Header(default=""),
                         if_none_match: str = Header(default=""), lang: str = ""):
    _require_veyra_user_if_enabled(request, authorization)
    catalog = structured_template_catalog()
    revision = gallery_revision(settings.storage_dir)
    return _cacheable_template_response(
        f"template:structured:{catalog['index_version']}:{structured_case_references()['index_version']}:{revision}",
        lambda: catalog_previews(catalog, grid_urls(settings.storage_dir, revision)), if_none_match=if_none_match, lang=lang,
    )


@app.get("/api/v2/structured-templates/references")
def structured_references(request: Request, authorization: str = Header(default=""), if_none_match: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    catalog = reference_payload(settings.storage_dir)
    return _cacheable_template_response(
        f"template:structured:references:{catalog['index_version']}:{gallery_revision(settings.storage_dir)}",
        lambda: catalog, if_none_match=if_none_match,
    )


@app.get("/api/v2/structured-templates/media/{version}/{source_id}/{variant}")
def structured_case_media(version: str, source_id: int, variant: str, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    path = media_file(settings.storage_dir, version, source_id, variant)
    if path is None:
        raise HTTPException(status_code=404, detail={"error_code": "structured_case_media_not_found"})
    media_type = {".webp": "image/webp", ".jpg": "image/jpeg", ".png": "image/png"}[path.suffix]
    headers = {"Cache-Control": "private, max-age=86400, immutable", "Vary": "Authorization, Cookie"}
    if variant in ("grid", "sample-grid") and media_type == "image/webp":
        headers["Vary"] += ", X-Alchemy-Grid"
        if request.headers.get("X-Alchemy-Grid") == "card-v1":
            return Response(card_thumbnail(path.read_bytes()), media_type=media_type, headers=headers)
    return FileResponse(path, media_type=media_type, headers=headers)


@app.get("/api/v2/templates/index")
def templates_index(request: Request, authorization: str = Header(default=""),
                    if_none_match: str = Header(default=""), lang: str = ""):
    _require_veyra_user_if_enabled(request, authorization)
    index_version = repository.get_active_index_version() or "none"
    return _cacheable_template_response(
        f"template:index:{index_version}",
        lambda: case_intelligence.list_template_index(),
        if_none_match=if_none_match, lang=lang,
    )


@app.get("/api/v2/templates/page")
def templates_page(
    request: Request,
    category: str | None = None,
    use_case: str | None = None,
    facet: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=24, ge=1, le=96),
    authorization: str = Header(default=""),
    if_none_match: str = Header(default=""),
    lang: str = "",
):
    _require_veyra_user_if_enabled(request, authorization)
    index_version = repository.get_active_index_version() or "none"
    return _cacheable_template_response(
        _template_page_cache_key(
            index_version=index_version,
            category=category,
            use_case=use_case,
            facet=facet,
            cursor=cursor,
            limit=limit,
        ),
        lambda: case_intelligence.list_templates_page(category=category, use_case=use_case, facet=facet, cursor=cursor, limit=limit),
        if_none_match=if_none_match, lang=lang,
    )


def _cacheable_template_response(cache_key: str, payload_factory, *, if_none_match: str = "", lang: str = "") -> Response:
    if chinese_cards(lang):
        body, etag = _cached_template_body("zh-CN:" + cache_key, lambda: localized_catalog(payload_factory()))
    else:
        body, etag = _cached_template_body(cache_key, payload_factory)
    headers = {
        "ETag": etag,
        "Cache-Control": "private, max-age=300, stale-while-revalidate=86400",
        "Vary": "Authorization, Cookie",
    }
    if _etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)
    return Response(content=body, media_type="application/json", headers=headers)


def _cached_template_body(cache_key: str, payload_factory) -> tuple[bytes, str]:
    cached = _template_response_cache.get(cache_key)
    if cached:
        _template_response_cache.move_to_end(cache_key)
        return cached
    payload = payload_factory()
    body = json.dumps(jsonable_encoder(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    etag = f'"v2-templates-{hashlib.sha1(body).hexdigest()}"'
    _template_response_cache[cache_key] = (body, etag)
    _template_response_cache.move_to_end(cache_key)
    while len(_template_response_cache) > _TEMPLATE_RESPONSE_CACHE_MAX:
        _template_response_cache.popitem(last=False)
    return body, etag


def _template_page_cache_key(
    *,
    index_version: str,
    category: str | None,
    use_case: str | None,
    facet: str | None,
    cursor: str | None,
    limit: int,
) -> str:
    parts = ["template:page", index_version, category or "", use_case or "", facet or "", cursor or "", str(limit)]
    return ":".join(part.replace(":", "%3A") for part in parts)


def _etag_matches(if_none_match: str, etag: str) -> bool:
    if not if_none_match:
        return False
    return any(candidate.strip() in {etag, "*"} for candidate in if_none_match.split(","))


@app.get("/api/v2/case-assets/{asset_path:path}")
def case_asset(asset_path: str, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    asset = read_case_asset(asset_path)
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "case_asset_not_found", "message": "Case asset not found."})
    content, media_type = asset
    return Response(content=content, media_type=media_type)


@app.get("/api/v2/case-thumbnails/{asset_path:path}")
def case_thumbnail(asset_path: str, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    variant, normalized_asset_path = _case_thumbnail_request(asset_path)
    asset = read_case_thumbnail(normalized_asset_path, variant=variant) if normalized_asset_path else None
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "case_thumbnail_not_found", "message": "Case thumbnail not found."})
    content, media_type = asset
    headers = {"Cache-Control": "public, max-age=31536000, immutable"}
    if variant == "grid" and media_type == "image/webp":
        headers["Vary"] = "X-Alchemy-Grid"
        if request.headers.get("X-Alchemy-Grid") == "card-v1":
            content = card_thumbnail(content)
            headers.update({"Cache-Control": "private, max-age=86400, immutable",
                            "Vary": "Authorization, Cookie, X-Alchemy-Grid"})
    return Response(content=content, media_type=media_type, headers=headers)


def _case_thumbnail_request(asset_path: str) -> tuple[str, str]:
    normalized = (asset_path or "").replace("\\", "/").lstrip("/")
    for variant in ("grid", "preview"):
        prefix = f"{variant}/"
        if normalized.startswith(prefix):
            return variant, thumbnail_asset_path(normalized[len(prefix) :])
    return "grid", normalized


@app.get("/api/v2/resource-providers")
def resource_providers(request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    return {"providers": list_resource_providers()}


@app.post("/api/v2/resource-providers/{provider_id}/sync", status_code=202)
def request_provider_sync(provider_id: str, request: Request, mode: str = Query(default="auto", pattern="^(auto|seed|remote)$"), authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    try:
        return sync_resource_provider(provider_id, mode=mode)  # type: ignore[arg-type]
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "provider_not_found", "message": str(exc)},
        ) from exc


@app.get("/api/v2/resource-providers/{provider_id}/sync-runs/{sync_run_id}")
def provider_sync_run(provider_id: str, sync_run_id: str, request: Request, authorization: str = Header(default="")):
    _require_veyra_user_if_enabled(request, authorization)
    run = get_sync_run(sync_run_id)
    if not run or run.provider_id != provider_id:
        raise HTTPException(status_code=404, detail={"error_code": "sync_run_not_found", "message": "Sync run not found."})
    return run


@app.post("/api/v2/image/jobs", status_code=202, responses=_SUBMISSION_RESPONSES)
async def image_job(body: CreateImageJobRequest, request: Request, authorization: str = Header(default=""),
                    idempotency_key: SubmissionHeader = None):
    job_body = _image_job_with_veyra_user(body, request, authorization)
    submission = None
    if idempotency_key is not None:
        submission = _submission(request, idempotency_key, job_body.veyra_user_id, "image_job",
                                 job_body.model_dump(mode="json"))
    if (previous := await _replay(submission)) is not None:
        return previous
    if job_body.input_images and getattr(request.state, "delegated_access", False):
        _require_creative_asset_count(job_body.input_images)
        await _run_sqlite_read_api_call(
            _check_delegated_uploads, job_body.input_images, "input_images", job_body.veyra_user_id
        )
        job_body = job_body.model_copy(update={"input_images": [
            item.model_copy(update={"source_url": None}) for item in job_body.input_images
        ]})

    return await _submit_direct(submission, job_body, "image_job")


@app.get("/api/v2/image/history", response_model=ImageHistoryResponse)
async def image_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    favorite: bool = False,
    authorization: str = Header(default=""),
):
    if not settings.veyra_auth_enabled:
        return await _run_sqlite_read_api_call(list_image_history, limit=limit, offset=offset, favorite=favorite)
    context = await _veyra_request_context(request, authorization)
    return await _run_sqlite_read_api_call(
        list_image_history,
        limit=limit,
        offset=offset,
        favorite=favorite,
        veyra_user_id=context["user_id"],
        include_legacy_public=True,
        include_all=context["is_admin"],
    )


@app.get("/api/v2/image/history/{output_id}/thumbnail")
async def image_history_thumbnail(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization)
    thumbnail = await _run_sqlite_api_call(read_history_thumbnail, output_id)
    if not thumbnail:
        raise HTTPException(status_code=404, detail={"error_code": "history_thumbnail_not_found", "message": "History thumbnail not found."})
    content, media_type = thumbnail
    return Response(content=content, media_type=media_type, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/v2/image/history/{output_id}/preview")
async def image_history_preview(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization)
    preview = await _run_sqlite_api_call(read_history_preview, output_id)
    if not preview:
        raise HTTPException(status_code=404, detail={"error_code": "history_preview_not_found", "message": "History preview not found."})
    content, media_type = preview
    return Response(content=content, media_type=media_type, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.delete("/api/v2/image/history/{output_id}")
async def delete_history_item(output_id: str, request: Request, authorization: str = Header(default="")):
    await _require_output_visible(request, output_id, authorization, allow_legacy_public=False)
    result = await _run_sqlite_api_call(delete_image_history_item, output_id)
    if not result.get("ok"):
        raise HTTPException(
            status_code=404,
            detail={"error_code": "history_output_not_found", "message": "V2 history output not found."},
        )
    return result


@app.put("/api/v2/image/history/{output_id}/favorite")
async def favorite_history_item(output_id: str, body: FavoriteImageRequest, request: Request, authorization: str = Header(default="")):
    context = await _require_output_visible(request, output_id, authorization)
    if not await _run_sqlite_api_call(repository.get_output, output_id):
        from app.services.image_history import get_prepared_image_history_item

        if not await _run_sqlite_api_call(get_prepared_image_history_item, output_id):
            raise HTTPException(status_code=404, detail={"error_code": "history_output_not_found", "message": "V2 history output not found."})
    return await _run_sqlite_api_call(
        set_favorite, output_id, body.favorite, veyra_user_id=context.get("user_id"), require_ready=True
    )


@app.post("/api/v2/image/history/{output_id}/reference-asset")
async def history_reference_asset(
    output_id: str,
    body: FavoriteReferenceAssetRequest,
    request: Request,
    authorization: str = Header(default=""),
):
    context = await _require_output_visible(request, output_id, authorization)
    favorite_ids = await _run_sqlite_api_call(
        list_favorite_ids,
        veyra_user_id=context.get("user_id"),
        include_legacy_public=True,
        include_all=context.get("is_admin", False),
        output_ids=[output_id],
        require_ready=True,
    )
    if output_id not in favorite_ids:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "history_output_not_favorite", "message": "Please star this V2 history output before using it as a continuation reference."},
        )
    asset = await _run_sqlite_api_call(
        create_reference_asset_from_history_output,
        output_id,
        body,
        veyra_user_id=context.get("user_id"),
    )
    if not asset:
        raise HTTPException(status_code=404, detail={"error_code": "history_output_file_not_found", "message": "V2 history output file not found."})
    return asset


def _require_image_job_owner(job, user_id: int | None, *, frozen_record=None) -> None:
    """Use server-persisted provenance, never request fields, for all job routes."""
    if not settings.veyra_auth_enabled:
        return
    owners = []
    if job is not None:
        owners.append(job.veyra_user_id)
        owners.extend(output.metadata.get("veyra_user_id") for output in job.outputs)
    if frozen_record is not None:
        frozen_request = frozen_record.get("request") if isinstance(frozen_record, dict) else None
        frozen_owner = frozen_request.get("veyra_user_id") if isinstance(frozen_request, dict) else None
        # A frozen request is also the future billing identity; a job owner
        # must not make an ownerless frozen request safe to execute.
        owners.append(frozen_owner if frozen_owner is not None else False)
    if not _consistent_owner(owners, user_id):
        raise HTTPException(status_code=404, detail={"error_code": "job_not_found", "message": "Image job not found."})


def _run_owned_by(run: CreativeRun, user_id: int | None) -> bool:
    owners = [run.veyra_user_id]
    for job in run.generation_jobs:
        if job.run_id and job.run_id != run.run_id:
            return False
        owners.append(job.veyra_user_id)
        owners.extend(output.metadata.get("veyra_user_id") for output in job.outputs)
    return _consistent_owner(owners, user_id)


def _consistent_owner(owners, user_id: int | None) -> bool:
    resolved = set()
    for owner in owners:
        if owner is None:
            continue
        # Legacy JSON metadata may contain a decimal string, but booleans and
        # fractional values must never be coerced into another account's ID.
        if type(owner) is int and owner > 0:
            resolved.add(owner)
        elif isinstance(owner, str) and len(owner) <= 20 and owner.isascii() and owner.isdecimal() and int(owner) > 0:
            resolved.add(int(owner))
        else:
            resolved.add(None)
    return type(user_id) is int and user_id > 0 and resolved == {user_id}


def _bridge_job_request(job_id: str, request: Request, authorization: str, *, allow_completed: bool = False, allow_queue_cancel: bool = False, allow_queue_resume: bool = False):
    from app.services import render_bridge_primary
    user_id = _require_veyra_user_if_enabled(request, authorization)
    record = render_bridge_primary.load_frozen(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail={"error_code": "bridge_job_not_found"})
    existing = repository.get_image_job(job_id)
    _require_image_job_owner(existing, user_id, frozen_record=record)
    if record.get("queue_task_id") and not allow_queue_cancel and not allow_queue_resume and not (allow_completed and existing is not None and existing.status == "completed"):
        raise HTTPException(status_code=409, detail={"error_code": "bridge_job_queue_owned"})
    return record


async def _continue_direct_job(job_id, request, *, unattended=False, settlement_only=False):
    # The direct resume endpoint and the lifespan worker share one executor.
    async with _direct_resume_locks.setdefault(job_id, asyncio.Lock()):
        if settlement_only:
            from app.services import task_queue
            current = repository.get_image_job(job_id)
            if (not current or current.status != "failed" or current.outputs
                    or current.veyra_user_id != request.veyra_user_id or current.run_id != request.run_id
                    or ((current.error or {}).get("detail") or {}).get("state") != "billing_finalization_paused"
                    or not task_queue.bridge_finalization_started(job_id)):
                raise HTTPException(409, detail={"error_code": "settlement_not_paused"})
        if unattended:
            current = repository.get_image_job(job_id)
            if not current or current.status not in {"queued", "running"}:
                return current
        job = await create_image_job(request, job_id=job_id, _resume_only=True)
        run = repository.get_creative_run(job.run_id) if job.run_id else None
        if run is not None:
            await _save_direct_bridge_run_projection(run, job)
        return job


async def _recover_direct_job(job_id: str) -> bool:
    from app.services import render_bridge_primary, task_queue

    async def resume():
        job = repository.get_image_job(job_id)
        if not job or job.status not in {"queued", "running"} or task_queue.current_claim():
            return False
        record = render_bridge_primary.load_frozen(job_id)
        if not record or record.get("queue_task_id") is not None or record.get("job_id") != job_id:
            return False
        request = render_bridge_primary.frozen_request(record)
        if request.veyra_user_id != job.veyra_user_id or request.run_id != job.run_id:
            return False
        result = await _continue_direct_job(job_id, request, unattended=True)
        return bool(result and result.status == "queued" and (result.error or {}).get("retryable") is True)

    try:
        return await run_with_generation_capacity(resume)
    except (GenerationCapacityExceeded, GenerationCapacityStorageBusy, SQLiteStorageBusy):
        return True


@app.post("/api/v2/image/jobs/{job_id}/resume")
async def resume_bridge_image_job(job_id: str, request: Request, authorization: str = Header(default=""),
                                  settlement_only: bool = False):
    from app.services import render_bridge_primary, task_queue
    record = _bridge_job_request(job_id, request, authorization, allow_completed=True, allow_queue_resume=True)
    if record.get("queue_task_id"):
        try:
            return await _run_sqlite_api_call(task_queue.resume_bridge_owned_task,
                task_id=record["queue_task_id"], run_id=record["request"]["run_id"], job_id=job_id,
                settlement_only=settlement_only)
        except QueueCapacityExceeded as exc:
            raise _task_queue_capacity_http_error() from exc
        except QueueStorageBusy as exc:
            raise _local_database_busy_http_error() from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail={"error_code": str(exc)}) from None
    try:
        return await run_with_generation_capacity(
            lambda: _continue_direct_job(job_id, render_bridge_primary.frozen_request(record), settlement_only=settlement_only)
        )
    except GenerationCapacityExceeded as exc:
        raise _generation_capacity_http_error() from exc
    except GenerationCapacityStorageBusy as exc:
        raise _local_database_busy_http_error() from exc


@app.post("/api/v2/image/jobs/{job_id}/cancel")
async def cancel_bridge_image_job(job_id: str, request: Request, authorization: str = Header(default="")):
    from app.services import render_bridge_primary, task_queue
    record = _bridge_job_request(job_id, request, authorization, allow_queue_cancel=True)
    job = repository.get_image_job(job_id)
    if job is not None and job.status == "completed":
        return job
    if record.get("queue_task_id"):
        try:
            job = task_queue.cancel_bridge_owned_job(task_id=record["queue_task_id"],
                run_id=record["request"]["run_id"], job_id=job_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail={"error_code": str(exc)}) from None
        if job.status != "cancelled":
            return job
    elif job is not None:
        try:
            job = task_queue.cancel_direct_bridge_job(job_id)
        except task_queue.BridgeFinalizationStarted as exc:
            raise HTTPException(status_code=409, detail={"error_code": str(exc)}) from None
        if job is not None and job.status == "completed":
            return job
    await render_bridge_primary.cancel(record)
    return job


@app.get("/api/v2/image/jobs/{job_id}")
def get_image_job(job_id: str, request: Request, authorization: str = Header(default="")):
    user_id = _require_veyra_user_if_enabled(request, authorization)
    job = repository.get_image_job(job_id)
    if not job:
        if (pending := _pending_direct(job_id, user_id, True)):
            return pending
        raise HTTPException(status_code=404, detail={"error_code": "job_not_found", "message": "Image job not found."})
    if settings.veyra_auth_enabled:
        from app.services import render_bridge_primary
        _require_image_job_owner(job, user_id, frozen_record=render_bridge_primary.load_frozen(job_id))
    if (job.status == "failed" and job.run_id
            and (job.error or {}).get("error_code") == "bridge_wait"
            and (job.error or {}).get("retryable") is True):
        snapshot = get_run_snapshot(job.run_id)
        if snapshot and snapshot.status in {"queued", "generating"}:
            active_job = next((item for item in snapshot.generation_jobs if item.job_id == job_id
                               and item.status in {"queued", "running"}), None)
            if active_job:
                job = job.model_copy(update={"status": active_job.status, "error": active_job.error,
                                             "updated_at": active_job.updated_at})
    return _direct_projection(job, user_id, True)


@app.get("/api/v2/outputs/{output_id}/download")
async def output_download(output_id: str, request: Request, authorization: str = Header(default=""), direct: bool = False):
    # Keep the legacy direct parameter valid. Originals always come from V2 storage.
    await _require_output_visible(request, output_id, authorization)
    output_file = await _run_sqlite_api_call(resolve_output_file, output_id)
    if output_file:
        path, media_type = output_file
        content = await _run_sqlite_api_call(path.read_bytes)
        return Response(content=content, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})
    output = await _run_sqlite_api_call(read_output_content, output_id)
    if not output:
        raise HTTPException(status_code=404, detail={"error_code": "output_not_found", "message": "V2 output file not found."})
    content, media_type = output
    return Response(content=content, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/v2/outputs/{output_id}/feedback", status_code=201, response_model=FeedbackEvent)
async def output_feedback(output_id: str, body: CreateFeedbackRequest, request: Request, authorization: str = Header(default="")) -> FeedbackEvent:
    await _require_output_visible(request, output_id, authorization)
    if not await _run_sqlite_api_call(repository.get_output, output_id):
        raise HTTPException(status_code=404, detail={"error_code": "output_not_found", "message": "Output not found."})
    event = FeedbackEvent(
        feedback_id=new_id("feedback"),
        output_id=output_id,
        feedback_type=body.feedback_type,
        payload=body.payload,
        created_at=utc_now(),
    )
    return await _run_sqlite_api_call(repository.save_feedback, event)


@app.post("/api/v2/outputs/{output_id}/revisions", status_code=202, responses=_SUBMISSION_RESPONSES)
async def output_revision(output_id: str, body: CreateRevisionRunRequest, request: Request,
                          authorization: str = Header(default=""), idempotency_key: SubmissionHeader = None):
    view = _run_view(request)
    return _public_run(await _revision(output_id, body, request, authorization, idempotency_key, queued=False), view)


@app.post("/api/v2/outputs/{output_id}/revisions/async", status_code=202, responses=_SUBMISSION_RESPONSES)
async def output_revision_async(output_id: str, body: CreateRevisionRunRequest, request: Request,
                                authorization: str = Header(default=""), idempotency_key: SubmissionHeader = None):
    view = _run_view(request)
    return _public_run(await _revision(output_id, body, request, authorization, idempotency_key, queued=True), view)


async def _revision(output_id, body, request, authorization, key, *, queued):
    owner = _require_veyra_user_if_enabled(request, authorization)
    # The generated source asset ID is different on every materialization.
    # Bind the original user operation, before reading or copying the source.
    submission = _submission(request, key, owner, "revision_run", {
        "output_id": output_id, "body": body.model_dump(mode="json"),
    })
    if (previous := await _replay(submission)) is not None:
        return previous
    context = await _require_output_visible(request, output_id, authorization)
    try:
        plan = await _run_sqlite_api_call(build_revision_request, output_id, body, source_owner_id=context.get("user_id"))
    except RevisionSourceError as exc:
        raise HTTPException(status_code=404, detail={
            "error_code": exc.args[0], "message": "Revision source image or record not found.",
        }) from exc
    plan = plan.model_copy(update={"veyra_user_id": owner})
    if queued:
        return await _enqueue_creative_run(plan, kind="revision_run", submission=submission)
    return await _submit_direct(submission, plan, "revision_run")
