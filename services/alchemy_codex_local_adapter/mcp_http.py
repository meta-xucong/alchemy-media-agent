"""Bounded JSON transport for the two public MCP clients."""
from http.client import HTTPException, IncompleteRead
import json
import re
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit


# A normal GET /jobs/{job_id} can activate a planned handoff. Only these
# explicitly passive lookups may repeat, never another step of the workflow.
_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"
_PASSIVE = re.compile(
    rf"/api/v3/creative-agent/(?:jobs/{_ID}\?read_only=true(?:&view=compact)?"
    rf"|projects/{_ID}\?read_only=true|project-submissions/{_ID}"
    rf"|projects/{_ID}/(?:job-submissions|planning-operations)/{_ID}"
    rf"|jobs/{_ID}/export\?include_review=true)"
)


def _http_error(exc, error_type, write, token):
    code = "product_api_http_error"
    try:
        body = json.loads(exc.read(65536).decode("utf-8"))
        detail = body.get("detail", body) if isinstance(body, dict) else {}
        original = detail.get("code", detail.get("error_code")) if isinstance(detail, dict) else None
        if isinstance(original, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,95}", original) and token not in original:
            code = original
    except (ValueError, OSError, HTTPException, RecursionError):
        pass
    finally:
        exc.close()
    return error_type(code, http_status=exc.code, outcome_unknown=write and (exc.code >= 500 or exc.code == 408))


def _network_reason(exc):
    cause = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(cause, TimeoutError):
        return "timeout"
    if isinstance(cause, IncompleteRead):
        return "incomplete_response"
    if isinstance(cause, (ConnectionError, ssl.SSLEOFError)):
        return "connection_interrupted"
    if isinstance(cause, ssl.SSLError):
        return "tls_error"
    return "connection_failed"


def _read_context(headers, token):
    # Do not forward arbitrary header values, bodies, URLs or exception text.
    facts = {}
    request_id = headers.get("X-Request-ID")
    if isinstance(request_id, str) and re.fullmatch("[a-fA-F0-9]{32}", request_id) and token not in request_id:
        facts["request_id"] = request_id
    delay = headers.get("Retry-After")
    if isinstance(delay, str) and re.fullmatch("[0-9]{1,7}", delay):
        facts["retry_after_seconds"] = int(delay)
    return facts


def request_json(opener, request, *, timeout, limit, error_type, token, invalid_code):
    url = urlsplit(request.full_url)
    write = request.get_method() != "GET"
    resource = url.path + ("?" + url.query if url.query else "")
    passive = not write and request.data is None and _PASSIVE.fullmatch(resource) is not None
    deadline = time.monotonic() + timeout
    for attempt in (1, 2):
        # Reserve time for a single re-read within the original timeout budget.
        seconds = timeout
        if passive:
            seconds = timeout * .65 if attempt == 1 else max(.1, deadline - time.monotonic())
        retry = False
        stage, facts = "connect_or_headers", {}
        try:
            with opener.open(request, timeout=seconds) as response:
                headers = getattr(response, "headers", None) or {}
                if passive:
                    facts = _read_context(headers, token)
                declared = headers.get("Content-Length")
                if declared is not None:
                    facts["expected_bytes"] = int(declared)
                stage = "body"
                raw = response.read(limit + 1)
                facts["received_bytes"] = len(raw)
            if len(raw) > limit:
                raise ValueError("response limit")
            if declared is not None and facts["expected_bytes"] != len(raw):
                raise IncompleteRead(b"")
            stage = "decode"
            result = json.loads(raw.decode("utf-8"))
            if not isinstance(result, dict):
                raise ValueError("response shape")
            return result
        except HTTPError as exc:
            stage = "http"
            if passive:
                facts = _read_context(exc.headers or {}, token)
            error = _http_error(exc, error_type, write, token)
            # Respect server pacing and application errors. Never follow redirects.
            retry = (exc.code in (408, 502, 503, 504) and error.code == "product_api_http_error"
                     and not (exc.headers or {}).get("Retry-After"))
            reason = "gateway_unavailable" if retry else "http_error"
        except (OSError, HTTPException) as exc:
            if isinstance(exc, IncompleteRead):
                facts.setdefault("received_bytes", len(exc.partial))
            reason = _network_reason(exc)
            retry = reason in {"timeout", "connection_interrupted", "incomplete_response"}
            error = error_type("product_api_unavailable", outcome_unknown=write)
        except (ValueError, RecursionError):
            reason = "invalid_response"
            error = error_type(invalid_code, outcome_unknown=write)
        if passive and retry and attempt == 1 and deadline - time.monotonic() > .5:
            time.sleep(.2)
            continue
        if passive:
            error.context.update(read_attempts=attempt, read_failure=reason, read_stage=stage, **facts)
        raise error from None
