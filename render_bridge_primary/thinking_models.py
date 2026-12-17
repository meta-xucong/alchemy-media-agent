"""Product-neutral inference policy. No rendering or product settings here."""
from __future__ import annotations

from urllib.parse import urlsplit

import httpx

CLAUDE = "claude-sonnet-5-5"
STRUCTURED_CLAUDE = "claude-sonnet-5-5-alchemy-structured"
KIMI = "kimi-k3"
GPT = "gpt-6.3-astra"
STRUCTURED_GPT = "gpt-6.3-astra-alchemy-structured"


def is_aiself_gateway(base_url: str | None) -> bool:
    gateway = urlsplit((base_url or "").strip())
    return gateway.scheme == "https" and gateway.hostname == "aiself.vip"


def thinking_request_model(model: str, base_url: str | None) -> str:
    """Translate at the wire boundary. The alias is never a second GPT candidate."""
    if model == GPT and is_aiself_gateway(base_url):
        return STRUCTURED_GPT
    return model


def claude_model(preferred: str | None, base_url: str | None) -> str:
    if is_aiself_gateway(base_url):
        return STRUCTURED_CLAUDE
    name = (preferred or "").strip()
    return name if name.lower().startswith("claude-") else CLAUDE


def thinking_candidates(preferred: str | None, base_url: str | None, backup: str | None = None) -> tuple[tuple[str, str], ...]:
    """Only the Claude variant is configurable. Protocol is independent of rank."""
    if not (preferred or "").strip().lower().startswith("claude-"):
        preferred = backup
    return (("openai", GPT), ("anthropic", claude_model(preferred, base_url)), ("openai", KIMI))


def model_denied(body: object) -> bool:
    if not isinstance(body, dict):
        return False
    error = body.get("error") if isinstance(body.get("error"), dict) else body
    code = str(error.get("code") or error.get("type") or "").strip().lower()
    scope = str(error.get("scope") or error.get("category") or "").strip().lower()
    return code in {"model_not_found", "model_not_available", "model_access_denied", "model_permission"} and scope in {"model", "candidate"}


def _generic_upstream_rejection(body: object) -> bool:
    """Recognize the gateway's opaque upstream 400, never a field or policy error."""
    if not isinstance(body, dict) or set(body) != {"error"}:
        return False
    error = body["error"]
    if not isinstance(error, dict) or error.keys() - {"type", "message", "code", "param"}:
        return False
    # Some gateways omit null code/param. Unknown messages must stay terminal:
    # even an upstream_error can contain a more specific rejection.
    return (
        error.get("type") == "upstream_error"
        and error.get("code") in (None, "")
        and error.get("param") in (None, "")
        and error.get("message") == "The request could not be processed. Please check the request parameters."
    )


def retryable(exc: BaseException, *, invalid_output: tuple[type[Exception], ...] = ()) -> bool:
    """Advance only on a classified candidate failure, never on local errors."""
    current = exc
    for _ in range(8):
        if isinstance(current, PermissionError) or not isinstance(current, Exception):
            return False
        response = getattr(current, "response", None)
        status = getattr(response, "status_code", None) or getattr(current, "status_code", None)
        if isinstance(status, int):
            if status in (400, 403):
                try:
                    body = response.json() if response is not None else getattr(current, "body", None)
                except (ValueError, AttributeError, RuntimeError):
                    return False
                return _generic_upstream_rejection(body) if status == 400 else model_denied(body)
            return status in (408, 425, 429) or 500 <= status < 600
        if isinstance(current, (TimeoutError, httpx.TransportError, *invalid_output)):
            return True
        if type(current).__module__.startswith("openai") and type(current).__name__ in {"APIConnectionError", "APITimeoutError"}:
            return True
        cause = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
        if cause is None:
            break
        current = cause
    return False
