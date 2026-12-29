"""Account-bound access-key UI endpoints; all product work stays in V3."""
from __future__ import annotations
import asyncio
from contextlib import contextmanager
from functools import partial
from math import isfinite
import re
import sqlite3
from time import perf_counter
from urllib.parse import urlsplit
from anyio import CapacityLimiter, fail_after, to_thread
from anyio.lowlevel import RunVar
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.config import settings
from app.developer_api import DeveloperDiagnostics
from app.developer_contract import ID as _ID, capabilities_for, surface_for_path as _surface_for_path
from app.storage import media_store
from app.services.veyra_auth import catalog_lookup
from app.services.api_keys import (
    ALL_SURFACES,
    AVAILABLE_LIFETIME_DAYS,
    DEFAULT_LIFETIME_DAYS,
    KEY_DB_WAIT_SECONDS,
    ApiKeyStore,
    KeyAccessError,
    LIVE_PREFIX,
    PREFIX,
    V2ResponseMode,
)


class CreateAccessKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="", max_length=50)
    surfaces: list[str] = Field(default_factory=lambda: list(ALL_SURFACES), min_length=1, max_length=4)
    expires_in_days: int | None = Field(default=DEFAULT_LIFETIME_DAYS)
    v2_response_mode: V2ResponseMode = "compact"

    @field_validator("surfaces")
    @classmethod
    def validate_surfaces(cls, value):
        normalized = sorted({str(item).strip().lower() for item in value if str(item).strip()})
        if not normalized or any(item not in ALL_SURFACES for item in normalized):
            raise ValueError("invalid key surfaces")
        return normalized

    @field_validator("expires_in_days")
    @classmethod
    def validate_expiry(cls, value):
        if value is not None and value not in AVAILABLE_LIFETIME_DAYS:
            raise ValueError("invalid key lifetime")
        return value


class UpdateV2ResponseMode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: V2ResponseMode


class ExchangeWorkbenchTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=47, max_length=47)


def key_store():
    return ApiKeyStore(media_store.root / "api_access" / "keys.sqlite3")


_key_limits = RunVar("alchemy_key_limits")


async def _key_db(operation, /, *args, pool="management", **kwargs):
    # SQLite has one writer. Queue poll counters asynchronously, reserving
    # separate capacity for lookups and revocation and leaving product workers free.
    limits = _key_limits.get(None)
    if limits is None:
        limits = {"read": CapacityLimiter(4), "usage": CapacityLimiter(1), "management": CapacityLimiter(1)}
        _key_limits.set(limits)
    # Bound the wait for a slot. Once started, run_sync shields the transaction
    # so the caller gets its real result. Admission timeouts use the existing 503.
    with fail_after(KEY_DB_WAIT_SECONDS):
        return await to_thread.run_sync(partial(operation, *args, **kwargs), limiter=limits[pool])


_WORKBENCH_SURFACES = set(ALL_SURFACES)


def _workbench_catalog_surface(method, path):
    v2_thumb = r"/api/v2/case-thumbnails/(?:grid|preview)/(?:images/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+|id/[A-Za-z0-9_-]{10,682})"
    v2_gallery = r"/api/v2/structured-templates/media/[0-9a-f]{16}/[1-9][0-9]*/(?:grid|preview|sample-grid|original)"
    if (method == "GET" and (
        path in {
            "/api/v2/templates/page", "/api/v2/structured-templates", "/api/v2/structured-templates/references",
        }
        or re.fullmatch(rf"/api/v2/prompt-cases/{_ID}", path)
        or re.fullmatch(v2_thumb, path)
        or re.fullmatch(v2_gallery, path)
    )) or (method == "POST" and path == "/api/v2/prompt-cases/search"):
        return "v2"
    if (method, path) in {
        ("GET", "/api/lab/rare-style-explorer/styles"),
        ("POST", "/api/lab/rare-style-explorer/styles/search"),
    }:
        return "lab"
    if method == "GET" and path == "/api/v3/creative-agent/workbench-projects":
        return "v3"
    return None


def key_allows(method, path, surfaces=None):
    surface = _surface_for_path(method, path)
    if surface == "capabilities":
        return True
    allowed = set(("v3",) if surfaces is None else surfaces)
    return surface in allowed


def _error(code, status):
    return JSONResponse({"detail": {"code": code}}, status_code=status,
        headers={"Cache-Control": "no-store"})


def _ui_write(request):
    # A cross-site form must not create/revoke a cookie owner's credential.
    if request.headers.get("X-Alchemy-UI") != "api-access":
        raise HTTPException(403, detail={"code": "same_origin_required"})
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, detail={"code": "same_origin_required"})
    if origin:
        try:
            supplied, actual = urlsplit(origin), urlsplit(str(request.base_url))
            matches = ((supplied.scheme, supplied.hostname, supplied.port or (443 if supplied.scheme=="https" else 80))
                == (actual.scheme, actual.hostname, actual.port or (443 if actual.scheme=="https" else 80)))
        except ValueError:
            matches = False
        if not matches:
            raise HTTPException(403, detail={"code": "same_origin_required"})


def install_api_access(app, *, session_user, account_loader, admin_resolver):
    pending = RunVar("pending_key_account_reads", default=None)

    async def check_catalog(owner, profile):
        marker = catalog_lookup.set(profile)
        try:
            return await account_loader(owner)
        finally:
            catalog_lookup.reset(marker)

    @contextmanager
    def timed(metrics, phase):
        if metrics is None:
            yield
            return
        began = perf_counter()
        try:
            yield
        finally:
            metrics[phase] = (perf_counter() - began) * 1000

    async def verify_read(owner, catalog, metrics=None):
        # Share only overlapping reads. Each key still resolves its own scope
        # and passes the post-verification revocation check in record_use.
        checks = pending.get()
        if checks is None:
            checks = {}
            pending.set(checks)
        key = (owner, catalog)
        task = checks.get(key)
        if task is not None and not task.done():
            # A joining reader only waited for the tail of the shared request.
            # Don't attribute the initiating reader's DNS/TLS time to it.
            with timed(metrics, "gw_join"):
                return await asyncio.shield(task)
        profile = metrics if metrics is not None else {}
        task = checks[key] = asyncio.create_task(check_catalog(owner, profile) if catalog else account_loader(owner))

        def finished(done):
            if checks.get(key) is done:
                del checks[key]
            if not done.cancelled():
                done.exception()  # All waiters may have disconnected.

        task.add_done_callback(finished)
        return await asyncio.shield(task)

    async def account_for(request):
        if not settings.veyra_auth_enabled:
            raise HTTPException(503, detail={"code": "account_login_not_configured"})
        authorization = request.headers.get("authorization", "")
        if authorization.partition(" ")[2].strip().startswith((PREFIX, LIVE_PREFIX)):
            raise HTTPException(403, detail={"code": "session_login_required"})
        owner = session_user(request, authorization)
        if type(owner) is not int or owner <= 0:
            raise HTTPException(401, detail={"code": "session_login_required"})
        account = await account_loader(owner)
        if account.user_id != owner or account.status != "active":
            raise HTTPException(403, detail={"code": "account_inactive"})
        return account

    @app.middleware("http")
    async def resolve_api_key(request, call_next):
        if request.url.path.endswith("/order-ownership"):
            # Reject ambiguous evidence before the V2 proxy flattens headers.
            if len(request.headers.getlist("X-Alchemy-Order-Key")) > 1:
                return _error("order_not_verified", 404)
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        token = token.strip()
        workbench_access = token.startswith("awb_")
        if scheme.lower() == "bearer" and token.startswith((PREFIX, LIVE_PREFIX, "awb_")):
            if not settings.veyra_auth_enabled:
                return _error("account_login_not_configured", 503)
            metrics = request.scope.get("state", {}).get("case_search_phases")
            try:
                with timed(metrics, "gw_key"):
                    store = key_store()
                    resolve = store.resolve_workbench_access if workbench_access else store.resolve
                    identity = await _key_db(resolve, token, pool="read")
            except KeyAccessError as exc:
                return _error(exc.code, exc.status)
            except (sqlite3.Error, OSError):
                return _error("key_service_unavailable", 503)
            surfaces = identity["surfaces"]
            if workbench_access:
                surface = _workbench_catalog_surface(request.method, request.url.path)
                if surface not in surfaces:
                    return _error("workbench_catalog_route_not_allowed", 403)
                surfaces = [surface]
            elif not key_allows(request.method, request.url.path, surfaces):
                return _error("api_key_route_not_allowed", 403)
            try:
                # Catalog search is a read even with an image in its POST body.
                # Use the same exact route policy as the workbench grant.
                catalog = _workbench_catalog_surface(request.method, request.url.path) == "v2"
                with timed(metrics, "gw_account"):
                    if catalog or request.method == "GET":
                        account = await verify_read(identity["owner_id"], catalog, metrics)
                    else:
                        account = await account_loader(identity["owner_id"])
                if account.user_id != identity["owner_id"] or account.status != "active":
                    return _error("account_inactive", 403)
                with timed(metrics, "gw_usage"):
                    await _key_db(store.record_use, identity["id"], pool="usage",
                                  workbench_token=token if workbench_access else None)
                request.state.alchemy_api_user_id = identity["owner_id"]
                request.state.alchemy_api_user_is_admin = False
                request.state.alchemy_api_key_surfaces = surfaces
                if not workbench_access:
                    request.state.alchemy_api_key_id = identity["id"]
                    # Use the same verified owner snapshot, never a caller-supplied account ID.
                    if request.url.path == "/api/access/balance":
                        request.state.alchemy_api_balance = getattr(account, "balance", None)
                    request.state.alchemy_v2_response_mode = identity["v2_response_mode"]
                    request.state.alchemy_api_key_token = token
            except KeyAccessError as exc:
                return _error(exc.code, exc.status)
            except HTTPException as exc:
                return _error("account_verification_unavailable", exc.status_code)
            except (sqlite3.Error, OSError):
                return _error("key_service_unavailable", 503)
        if request.url.path.startswith("/api/access/"):
            try:
                response = await call_next(request)
            except (sqlite3.Error, OSError):
                return _error("key_service_unavailable", 503)
            response.headers["Cache-Control"] = "no-store"
            response.headers["Vary"] = "Authorization, Cookie"
            return response
        response = await call_next(request)
        if workbench_access or request.url.path.endswith("/order-ownership"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    router = APIRouter(prefix="/api/access", include_in_schema=False)

    @router.get("/me")
    async def me(request: Request):
        account = await account_for(request)
        return {"user_id": account.user_id, "email": account.email,
            "is_admin": str(account.role).lower() == "admin"}

    @router.get("/balance")
    async def balance(request: Request):
        if getattr(request.state, "alchemy_api_key_id", None) is None:
            return _error("api_key_required", 401)
        amount = getattr(request.state, "alchemy_api_balance", None)
        if type(amount) not in (float, int) or not isfinite(amount):
            return _error("balance_unavailable", 502)
        return {"balance": amount}

    @router.get("/capabilities")
    async def capabilities(request: Request):
        if getattr(request.state, "alchemy_api_user_id", None) is not None:
            surfaces = list(getattr(request.state, "alchemy_api_key_surfaces", ()) or ())
            user_id = request.state.alchemy_api_user_id
        else:
            account = await account_for(request)
            surfaces = list(ALL_SURFACES)
            user_id = account.user_id
        return {
            "user_id": user_id,
            "surfaces": surfaces,
            "available_lifetime_days": list(AVAILABLE_LIFETIME_DAYS),
            "default_lifetime_days": DEFAULT_LIFETIME_DAYS,
            **await to_thread.run_sync(capabilities_for, surfaces),
        }

    @router.post("/workbench/open")
    async def open_workbench(request: Request):
        key_id = getattr(request.state, "alchemy_api_key_id", None)
        if key_id is None:
            return _error("workbench_api_key_required", 401)
        scopes = _WORKBENCH_SURFACES.intersection(request.state.alchemy_api_key_surfaces)
        if not scopes:
            return _error("workbench_scope_required", 403)
        try:
            ticket = await _key_db(key_store().issue_workbench_ticket, key_id)
        except KeyAccessError as exc:
            return _error(exc.code, exc.status)
        return {"open_path": f"/codex-workbench#ticket={ticket}"}

    @router.post("/workbench/exchange")
    async def exchange_workbench(body: ExchangeWorkbenchTicket):
        try:
            token, identity = await _key_db(key_store().exchange_workbench_ticket, body.ticket)
        except KeyAccessError as exc:
            return _error(exc.code, exc.status)
        scopes = _WORKBENCH_SURFACES.intersection(identity["surfaces"])
        if not scopes:
            return _error("workbench_scope_required", 403)
        return {"access": token, "surfaces": sorted(scopes)}

    @router.get("/keys")
    async def keys(request: Request, offset: int = Query(0, ge=0, le=100000)):
        account = await account_for(request)
        return await _key_db(key_store().list, owner_id=account.user_id, offset=offset, pool="read")

    @router.post("/keys")
    async def create(body: CreateAccessKey, request: Request):
        _ui_write(request)
        account = await account_for(request)
        try:
            return await _key_db(
                key_store().create,
                account.user_id,
                body.name,
                body.surfaces,
                expires_in_days=body.expires_in_days,
                v2_response_mode=body.v2_response_mode,
            )
        except KeyAccessError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}) from exc

    @router.put("/keys/{key_id}/v2-response-mode")
    async def update_v2_response_mode(key_id: str, body: UpdateV2ResponseMode, request: Request):
        _ui_write(request)
        account = await account_for(request)
        try:
            key = await _key_db(key_store().set_v2_response_mode, key_id, body.mode, owner_id=account.user_id)
            return {"key": key}
        except KeyAccessError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}) from exc

    @router.post("/keys/{key_id}/revoke")
    async def revoke(key_id: str, request: Request):
        _ui_write(request)
        account = await account_for(request)
        try:
            key = await _key_db(key_store().revoke, key_id, owner_id=account.user_id, actor_id=account.user_id)
            return {"key": key}
        except KeyAccessError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}) from exc

    @router.get("/admin/keys")
    async def admin_keys(request: Request, q: str = Query("", max_length=50), offset: int = Query(0, ge=0, le=100000)):
        # Existing Veyra admin role remains the authority.
        await account_for(request)
        await admin_resolver(request, request.headers.get("authorization", ""))
        return await _key_db(key_store().list, owner_id=None, query=q.strip(), offset=offset, pool="read")

    @router.post("/admin/keys/{key_id}/revoke")
    async def admin_revoke(key_id: str, request: Request):
        _ui_write(request)
        account = await account_for(request)
        await admin_resolver(request, request.headers.get("authorization", ""))
        try:
            key = await _key_db(key_store().revoke, key_id, owner_id=None, actor_id=account.user_id)
            return {"key": key}
        except KeyAccessError as exc:
            raise HTTPException(exc.status, detail={"code": exc.code}) from exc

    app.include_router(router)
    app.add_middleware(DeveloperDiagnostics)
