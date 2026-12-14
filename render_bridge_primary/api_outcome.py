"""Evidence for the single API execution owned by a primary image unit."""
from __future__ import annotations

import re


# These are explicit application rejections. A gateway timeout or 5xx
# does not tell the caller whether the image operation already ran.
API_REJECTION_STATUSES = frozenset({400, 401, 402, 403, 404, 405, 413, 415, 422, 429})


def _disposition(detail, source, provider_code):
    state = source.get("request_state")
    status = source.get("status_code")
    if status is None:
        status = detail.get("status_code", detail.get("http_status"))
    evidence = [source.get("status_code"), detail.get("status_code"), detail.get("http_status")]
    if any(v is not None and (type(v) is not int or v != status or v not in API_REJECTION_STATUSES)
           for v in evidence):
        return "accepted_unknown"
    if (state not in (None, "not_started", "terminal_failed") or source.get("acceptance_unknown")
            or detail.get("acceptance_unknown")):
        return "accepted_unknown"
    attempts = detail.get("transport_attempts", [])
    if not isinstance(attempts, list):
        return "accepted_unknown"
    # An ambiguous earlier attempt cannot be cleared by a subsequent rejection.
    for attempt in attempts:
        if not isinstance(attempt, dict) or attempt.get("acceptance_unknown"):
            return "accepted_unknown"
        if attempt.get("request_state") == "not_started" and not attempt.get("fresh_upstream_request"):
            continue
        http = attempt.get("status_code")
        if (attempt.get("request_state") != "terminal_failed"
                or type(http) is not int or http not in API_REJECTION_STATUSES):
            return "accepted_unknown"
    if state == "not_started" or (state is None and provider_code == "provider_not_configured"):
        if (source.get("fresh_upstream_request") or detail.get("fresh_upstream_requests")
                or any(a.get("fresh_upstream_request") for a in attempts)):
            return "accepted_unknown"
        return "not_submitted"
    return "terminal_failed" if status is not None else "accepted_unknown"


def api_failure_outcome(exc):
    """Classify API failures from structured transport evidence without changing retries."""
    detail = getattr(exc, "detail", None)
    detail = detail if isinstance(detail, dict) else {}
    source = detail.get("transport_outcome")
    source = source if isinstance(source, dict) else {}
    provider_code = str(getattr(exc, "code", "") or "").strip().lower()
    source_state = _disposition(detail, source, provider_code)
    upstream = detail.get("upstream_error")
    upstream = upstream if isinstance(upstream, dict) else {}
    upstream_code = detail.get("upstream_code") or upstream.get("upstream_code") or upstream.get("code")
    if source_state == "not_submitted":
        request_state, retryability = "not_submitted", "never"
        failure_code = provider_code if provider_code != "provider_error" else ""
        failure_code = (failure_code or source.get("failure_code") or detail.get("failure_code")
                        or upstream_code or "api_request_not_sent")
    elif source_state == "terminal_failed":
        request_state, retryability = "terminal_failed", "never"
        failure_code = (
            source.get("failure_code") or upstream_code
            or (provider_code if provider_code != "provider_error" else "")
            or "api_provider_failed"
        )
    else:
        request_state, retryability = "accepted_unknown", "status_required"
        failure_code = "api_execution_unknown"
    if not isinstance(failure_code, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", failure_code):
        failure_code = "api_provider_failed" if request_state == "terminal_failed" else "api_request_not_sent"
    result = {"request_state": request_state, "retryability": retryability}
    phase = source.get("phase")
    if isinstance(phase, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", phase):
        result["phase"] = phase
    status_code = source.get("status_code")
    if status_code is None:
        status_code = detail.get("status_code", detail.get("http_status"))
    if type(status_code) is int and 100 <= status_code <= 599:
        result["status_code"] = status_code
    if isinstance(upstream_code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", upstream_code):
        result["upstream_code"] = upstream_code
    return failure_code, result


def close_proven_failure(transport, unit, outcome):
    """Keep the claim non-replayable, including when local persistence later fails."""
    if outcome["request_state"] == "terminal_failed":
        transport.reject_api(unit, outcome["status_code"])
    elif outcome["request_state"] == "not_submitted":
        transport.reject_api(unit, None, not_submitted=True)


def stored_failure(result):
    """Only the original safe error class and HTTP status survive a restart."""
    if result.route != "api" or result.state != "failed":
        return None
    status = result.provenance.get("api_http_status")
    if type(status) is int and status in API_REJECTION_STATUSES:
        return "api_rejected", {"request_state": "terminal_failed", "retryability": "never", "status_code": status}
    if result.provenance.get("api_not_submitted") is True:
        return "api_not_submitted", {"request_state": "not_submitted", "retryability": "never"}
    return None
