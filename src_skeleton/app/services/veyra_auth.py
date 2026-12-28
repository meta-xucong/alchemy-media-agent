from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import math
import time
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

import httpx
from anyio.lowlevel import RunVar

from app.config import settings

log = logging.getLogger(__name__)
_account_client = RunVar("veyra_account_client", default=None)
# Only set inside a shared, in-flight V2 catalog identity lookup. Never inherit
# the shorter first leg in the subsequent product operation or a debit.
catalog_lookup = ContextVar("catalog_lookup", default=None)


class VeyraAuthError(RuntimeError):
    code = "veyra_auth_error"


class VeyraAuthDisabled(VeyraAuthError):
    code = "veyra_auth_disabled"


class VeyraAuthMisconfigured(VeyraAuthError):
    code = "veyra_auth_misconfigured"


class VeyraAuthUnauthorized(VeyraAuthError):
    code = "veyra_auth_unauthorized"


class VeyraInsufficientBalance(VeyraAuthError):
    code = "veyra_insufficient_balance"


@dataclass(frozen=True)
class VeyraDebitResult:
    user_id: int
    amount: float
    balance_after: float
    idempotency_key: str
    source: str
    replayed: bool = False


@dataclass(frozen=True)
class VeyraAccount:
    user_id: int
    email: str = ""
    role: str = ""
    balance: float | None = None
    status: str = ""
    concurrency: int = 0


@dataclass(frozen=True)
class VeyraBillingRule:
    key: str
    enabled: bool
    charge_amount: float
    source: str


def verify_session_token(token: str) -> int:
    secret = _session_secret()
    raw, dot, sig = str(token or "").partition(".")
    if not dot or not raw or not sig:
        raise VeyraAuthUnauthorized("Invalid session token.")
    if not hmac.compare_digest(_sign(raw, secret), sig):
        raise VeyraAuthUnauthorized("Invalid session signature.")
    try:
        payload = json.loads(base64.urlsafe_b64decode(_pad_b64(raw)).decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise VeyraAuthUnauthorized("Invalid session payload.") from exc
    if int(payload.get("exp") or 0) < int(time.time()):
        raise VeyraAuthUnauthorized("Session expired.")
    user_id = int(payload.get("user_id") or 0)
    if user_id <= 0:
        raise VeyraAuthUnauthorized("Invalid session user.")
    return user_id


async def load_billing_rule(rule_key: str | None = None, *, require_versioned: bool = False) -> VeyraBillingRule:
    rule_key = str(rule_key or settings.veyra_billing_rule_key_v1 or "alchemy:v1")
    url = str(settings.veyra_billing_settings_url or "").strip()
    if not url:
        if require_versioned:
            raise VeyraAuthMisconfigured("Veyra billing settings URL is required.")
        return VeyraBillingRule(key=rule_key, enabled=False, charge_amount=0.0, source=rule_key)
    try:
        async with httpx.AsyncClient(
            timeout=settings.veyra_request_timeout_seconds,
            transport=_bridge_transport(),
        ) as client:
            response = await client.get(url, params={"rule_key": rule_key})
    except httpx.HTTPError as exc:
        raise VeyraAuthError(str(exc)) from exc
    if response.status_code >= 400:
        raise VeyraAuthError(f"Veyra billing settings returned HTTP {response.status_code}.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise VeyraAuthError("Veyra billing settings returned non-JSON response.") from exc
    rules = payload.get("rules") if isinstance(payload, dict) else None
    if isinstance(rules, list):
        for item in rules:
            if isinstance(item, dict) and str(item.get("key") or "").lower() == rule_key.lower():
                return _billing_rule_from_payload(item, fallback_key=rule_key)
    if require_versioned:
        raise VeyraAuthError("The requested Veyra billing rule is missing.")
    if isinstance(payload, dict):
        return _billing_rule_from_payload(payload, fallback_key=rule_key)
    return VeyraBillingRule(key=rule_key, enabled=False, charge_amount=0.0, source=rule_key)


def _new_account_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=_bridge_transport(), trust_env=False,
                             timeout=settings.veyra_request_timeout_seconds)


async def start_account_client() -> None:
    if settings.veyra_auth_enabled and _account_client.get() is None:
        _account_client.set(_new_account_client())


async def close_account_client() -> None:
    client = _account_client.get()
    if client is not None:
        _account_client.set(None)
        await client.aclose()


async def _account_get(client: httpx.AsyncClient, user_id: int) -> httpx.Response:
    """One deadline for the original GET and, only on transient failure, one more GET."""
    url = settings.veyra_sub2api_base_url.rstrip("/") + f"/api/veyra/internal/users/{int(user_id)}/account"
    headers = {"X-Veyra-Internal-Token": str(settings.veyra_internal_token)}
    loop = asyncio.get_running_loop()
    start = loop.time()
    budget = settings.veyra_request_timeout_seconds
    profile = catalog_lookup.get()
    first = budget * 2 / 3
    if profile is not None:
        # Two attempts still share the original deadline. A stalled connection
        # must not consume 6.7 seconds before a second idempotent GET can start.
        first = min(first, 1.25)
    marks = {"connect_tcp": "connect", "start_tls": "tls", "send_request_headers": "send",
             "receive_response_headers": "headers", "receive_response_body": "response"}

    def finish_phase():
        if profile is not None:
            name = "gw_" + marks.get(phase, "pool")
            profile[name] = profile.get(name, 0.) + (loop.time() - phase_start) * 1000

    # Keep only the phase name. Trace details can contain the internal token.
    async def phase_changed(event, _details):
        nonlocal phase, phase_start
        if event.endswith(".started") and (name := event.split(".")[-2]) in marks:
            finish_phase()
            phase, phase_start = name, loop.time()

    for attempt, deadline in enumerate((start + first, start + budget), 1):
        phase, phase_start = "pool", loop.time()
        try:
            async with asyncio.timeout_at(deadline):
                # Explicit requests share sockets but never send another account's cookies.
                request = httpx.Request("GET", url, headers=headers, extensions={"trace": phase_changed})
                response = await client.send(request)
            if response.status_code not in (502, 503, 504) or "retry-after" in response.headers:
                return response
            reason = f"http_{response.status_code}"
        except (TimeoutError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.WriteTimeout,
                httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            reason = type(exc).__name__
        except httpx.HTTPError as exc:
            raise VeyraAuthError("Account lookup failed.") from exc
        finally:
            finish_phase()
        remaining = start + budget - loop.time()
        log.warning("account_lookup attempt=%d phase=%s reason=%s elapsed_ms=%d",
                    attempt, phase, reason, int((loop.time() - start) * 1000))
        if attempt == 2 or remaining <= 0:
            break
        await asyncio.sleep(min(0.1, remaining / 10))
    raise VeyraAuthError("Account lookup failed.")


async def load_account(user_id: int) -> VeyraAccount:
    _ensure_bridge_enabled()
    client = _account_client.get()
    if client is None:  # Standalone callers have no ASGI lifespan.
        async with _new_account_client() as temporary:
            response = await _account_get(temporary, user_id)
    else:
        response = await _account_get(client, user_id)
    if response.is_redirect:
        raise VeyraAuthError("Unexpected account redirect.")
    data = _checked_data(response)
    try:
        # Some account responses omit the wallet. Never claim a missing amount is zero.
        raw = data.get("balance")
        amount = float(raw) if type(raw) in (float, int, str) and raw != "" else None
        return VeyraAccount(
            user_id=int(data.get("user_id") or 0),
            email=str(data.get("email") or ""),
            role=str(data.get("role") or ""),
            balance=amount if amount is not None and math.isfinite(amount) else None,
            status=str(data.get("status") or ""),
            concurrency=int(data.get("concurrency") or 0),
        )
    except (ValueError, TypeError, OverflowError) as exc:
        raise VeyraAuthError("Invalid account data.") from exc


async def ensure_sufficient_balance(*, user_id: int, amount: float) -> VeyraAccount:
    account = await load_account(user_id)
    if account.balance is None:
        raise VeyraAuthError("Account balance is unavailable.")
    if float(account.balance) + 1e-9 < float(amount):
        raise VeyraInsufficientBalance("Insufficient sub2api balance.")
    return account


async def node_reward_wallet(user_id: int, *, eligible_images: int | None = None) -> dict[str, int]:
    data = await _node_reward_request(user_id, eligible_images=eligible_images)
    redeemed, credited = data.get("redeemed_images"), data.get("credited_images")
    if (
        type(data.get("user_id")) is not int or data["user_id"] != user_id
        or type(redeemed) is not int or type(credited) is not int
        or not 0 <= credited <= redeemed <= 1_000_000_000
        or (eligible_images is None and credited != 0)
        or (eligible_images is not None and (redeemed < eligible_images or credited > eligible_images))
    ):
        raise VeyraAuthError("Invalid node reward settlement receipt.")
    return {"redeemed_images": redeemed, "credited_images": credited}


async def node_reward_receipts(user_id: int, *, before_redeemed_images: int | None = None) -> dict[str, Any]:
    params = {} if before_redeemed_images is None else {"before_redeemed_images": before_redeemed_images}
    data = await _node_reward_request(user_id, suffix="/receipts", params=params)
    items, cursor = data.get("items"), data.get("next_before_redeemed_images")
    if (not isinstance(items, list) or len(items) > 20
            or (cursor is not None and (type(cursor) is not int or not 0 < cursor <= 1_000_000_000))):
        raise VeyraAuthError("Invalid node reward receipt list.")
    receipts = []
    for item in items:
        if (not isinstance(item, dict)
                or type(item.get("redeemed_images")) is not int
                or type(item.get("credited_images")) is not int
                or not 0 < item["credited_images"] <= item["redeemed_images"] <= 1_000_000_000
                or any(not isinstance(item.get(field), str) for field in ("amount", "balance_after", "created_at"))):
            raise VeyraAuthError("Invalid node reward receipt.")
        receipts.append({field: item[field] for field in
                         ("redeemed_images", "credited_images", "amount", "balance_after", "created_at")})
    return {"items": receipts, "next_before_redeemed_images": cursor}


async def _node_reward_request(user_id: int, *, eligible_images: int | None = None, suffix: str = "",
                               params: dict[str, int] | None = None) -> dict[str, Any]:
    _ensure_bridge_enabled()
    token = settings.veyra_node_reward_credit_token
    if len(token) < 32 or token == settings.veyra_internal_token:
        raise VeyraAuthMisconfigured("Node reward service credential is not configured.")
    url = settings.veyra_sub2api_base_url.rstrip("/") + f"/api/veyra/internal/users/{user_id}/node-rewards" + suffix
    headers = {
        "X-Veyra-Internal-Token": str(settings.veyra_internal_token or ""),
        "X-Veyra-Node-Reward-Token": token,
    }
    try:
        async with httpx.AsyncClient(
            timeout=settings.veyra_request_timeout_seconds, transport=_bridge_transport(), trust_env=False,
        ) as client:
            if eligible_images is None:
                response = await client.get(url, headers=headers, params=params)
            else:
                response = await client.post(url, headers=headers, json={"eligible_images": eligible_images})
        return _checked_data(response)
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise VeyraAuthError("Node reward settlement unavailable.") from exc


async def debit_balance(*, user_id: int, amount: float, idempotency_key: str, source: str, reference_id: str) -> VeyraDebitResult:
    _ensure_bridge_enabled()
    payload = {
        "user_id": int(user_id),
        "amount": float(amount),
        "idempotency_key": str(idempotency_key),
        "source": str(source or "alchemy:v1"),
        "reference_id": str(reference_id or ""),
    }
    base_url = settings.veyra_sub2api_base_url.rstrip("/")
    try:
        async with httpx.AsyncClient(
            timeout=settings.veyra_request_timeout_seconds,
            transport=_bridge_transport(),
        ) as client:
            response = await client.post(
                base_url + "/api/veyra/internal/billing/debit",
                headers={"X-Veyra-Internal-Token": str(settings.veyra_internal_token or "")},
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise VeyraAuthError(str(exc)) from exc
    data = _checked_data(response)
    return VeyraDebitResult(
        user_id=int(data.get("user_id") or 0),
        amount=float(data.get("amount") or 0),
        balance_after=float(data.get("balance_after") or 0),
        idempotency_key=str(data.get("idempotency_key") or ""),
        source=str(data.get("source") or source or "alchemy:v1"),
        replayed=bool(data.get("replayed")),
    )


def _bridge_transport() -> httpx.AsyncHTTPTransport:
    """Prefer IPv4 for Alchemy's bridge egress while preserving TLS host verification."""
    return httpx.AsyncHTTPTransport(local_address="0.0.0.0")


def _billing_rule_from_payload(payload: dict[str, Any], *, fallback_key: str) -> VeyraBillingRule:
    key = str(payload.get("key") or fallback_key)
    return VeyraBillingRule(
        key=key,
        enabled=bool(payload.get("enabled")),
        charge_amount=max(0.0, float(payload.get("charge_amount") or 0.0)),
        source=str(payload.get("source") or key),
    )


def _checked_data(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise VeyraAuthUnauthorized("Veyra bridge rejected the request.")
    if response.status_code == 402:
        raise VeyraInsufficientBalance("Insufficient sub2api balance.")
    if response.status_code >= 400:
        raise VeyraAuthError(f"Veyra bridge returned HTTP {response.status_code}.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise VeyraAuthError("Veyra bridge returned non-JSON response.") from exc
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise VeyraAuthError("Veyra bridge response is missing data.")
    return data


def _ensure_bridge_enabled() -> None:
    if not settings.veyra_auth_enabled:
        raise VeyraAuthDisabled("Veyra auth is disabled.")
    if not settings.veyra_internal_token or not settings.veyra_sub2api_base_url:
        raise VeyraAuthMisconfigured("Veyra bridge is not configured.")


def _session_secret() -> bytes:
    secret = settings.veyra_session_secret or settings.veyra_internal_token
    if not settings.veyra_auth_enabled:
        raise VeyraAuthDisabled("Veyra auth is disabled.")
    if not secret:
        raise VeyraAuthMisconfigured("Veyra session secret is not configured.")
    return str(secret).encode("utf-8")


def _sign(raw: str, secret: bytes) -> str:
    digest = hmac.new(secret, raw.encode("utf-8"), hashlib.sha256).digest()
    return _b64(digest)


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _pad_b64(value: str) -> bytes:
    return (value + "=" * (-len(value) % 4)).encode("ascii")
