"""Bounded JSON transport for the two public MCP clients."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection, HTTPException, IncompleteRead
from io import BytesIO
import json
import re
import socket
import ssl
import threading
import time
import zlib
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener
from .ingress import HTTPSConnection, IngressHandler, enabled


def client_transport(base_url, opener, redirect_guard):
    """Keep custom transports intact. Only direct official clients opt into route recovery."""
    if opener is not None:
        return opener, False
    if enabled(base_url):
        return build_opener(ProxyHandler({}), redirect_guard, IngressHandler()), True
    return build_opener(ProxyHandler({}), redirect_guard), False


# A normal GET /jobs/{job_id} can activate a planned handoff. Only these
# explicitly passive lookups may repeat, never another step of the workflow.
_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"
_PASSIVE = re.compile(
    rf"/v1/(?:image/jobs/{_ID}\?read_only=true|session-submissions/{_ID}|sessions/{_ID}/image-submissions/{_ID})"
    r"|/api/access/balance"
    rf"|/api/v2/(?:creative/runs/{_ID}(?:\?view=(?:compact|full))?|creative/submissions/{_ID}|image/jobs/{_ID})"
    rf"|/api/lab/rare-style-explorer/(?:sessions|submissions)/{_ID}"
    r"|/(?:v1/image|api/v2/image|api/lab(?:/rare-style-explorer)?)/history"
    r"(?:\?(?:limit=[0-9]+(?:&offset=[0-9]+)?|offset=[0-9]+))?"
    rf"|/api/v3/creative-agent/(?:jobs/{_ID}\?read_only=true(?:&view=compact)?"
    rf"|projects/{_ID}\?read_only=true|project-submissions/{_ID}"
    rf"|projects/{_ID}/(?:job-submissions|planning-operations)/{_ID}"
    rf"|jobs/{_ID}/export\?include_review=true)"
)


CASE_SEARCH = "/api/v2/prompt-cases/search"
# A lost grid response can go into multi-second TCP backoff after HTTP 200.
# Limit consecutive silence, not the duration of a progressing download.
_FIRST_GRID_IDLE_SECONDS = 3.0
_FIRST_TASK_IDLE_SECONDS = 5.0


class _ReadPool:
    """Lease connections by origin and credential. Only the caller can retry."""
    def __init__(self, *, tasks=False):
        self.tasks = tasks
        self.lock = threading.Lock()
        self.idle = []

    def _take(self, key, timeout, fresh):
        now = time.monotonic()
        with self.lock:
            while self.idle and now - self.idle[0][0] >= 15:
                self.idle.pop(0)[2].close()
            if not fresh:
                for i in reversed(range(len(self.idle))):
                    if self.idle[i][1] == key:
                        conn = self.idle.pop(i)[2]
                        conn.timeout = timeout
                        return conn
        cls = HTTPSConnection if key[0] == "https" else HTTPConnection
        return cls(key[1], timeout=timeout)

    @contextmanager
    def open(self, request, *, timeout, fresh=False, grid=False):
        url = urlsplit(request.full_url)
        key = (url.scheme, url.netloc, sha256(request.get_header("Authorization").encode()).digest())
        deadline = time.monotonic() + timeout
        # A lost response can stall before the first header, too. Apply the same
        # inactivity guard to connect, headers and body, even on a reused socket.
        idle = min(timeout, _FIRST_TASK_IDLE_SECONDS) if self.tasks and not fresh else timeout
        conn = self._take(key, idle, fresh)
        timer = None
        reuse = False
        try:
            if conn.sock is None:
                conn.connect()
            sock = conn.sock
            remaining = max(.001, deadline - time.monotonic())
            sock.settimeout(min(idle, remaining))

            # Socket timeouts alone reset for every chunk. Bound slow streams too.
            def expire():
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(remaining, expire)
            timer.daemon = True
            timer.start()
            conn.request(request.get_method(), request.selector, request.data, dict(request.header_items()))
            with conn.getresponse() as response:
                if response.status != 200 and not (self.tasks and 200 <= response.status < 300):
                    try:
                        detail = response.read(65536)
                    except (OSError, HTTPException):
                        # A broken error body must not turn a known 401/429 into a transport retry.
                        detail = b""
                    raise HTTPError(request.full_url, response.status, response.reason,
                                    response.headers, BytesIO(detail))
                if grid and not fresh:
                    sock.settimeout(min(_FIRST_GRID_IDLE_SECONDS, max(.1, deadline - time.monotonic())))
                yield response
                reuse = not response.will_close and response.isclosed() and conn.sock is not None
        finally:
            if timer:
                timer.cancel()
                timer.join()
            if reuse and time.monotonic() < deadline:
                with self.lock:
                    if len(self.idle) >= 3:
                        self.idle.pop(0)[2].close()
                    self.idle.append((time.monotonic(), key, conn))
            else:
                conn.close()


CATALOG_POOL = _ReadPool()
TASK_POOL = _ReadPool(tasks=True)


def _http_error(exc, error_type, write, token):
    code = "product_api_http_error"
    try:
        encoding = (exc.headers or {}).get("Content-Encoding", "identity").strip().lower()
        raw = _decode_json_body(exc.read(65536), encoding, 65536)
        body = json.loads(raw.decode("utf-8"))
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


def request_json(opener, request, *, timeout, limit, error_type, token, invalid_code, catalog_opener=None,
                 task_opener=None):
    url = urlsplit(request.full_url)
    resource = url.path + ("?" + url.query if url.query else "")
    search = (catalog_opener is not None and request.get_method() == "POST" and resource == CASE_SEARCH
              and not request.has_header("Idempotency-key"))
    write = request.get_method() != "GET" and not search
    passive = (request.get_method() == "GET" and request.data is None
               and not request.has_header("Idempotency-key") and _PASSIVE.fullmatch(resource) is not None)
    if passive:
        request.add_header("Accept-Encoding", "gzip")
        opener = task_opener or opener
    return _request(catalog_opener if search else opener, request, timeout=timeout, limit=limit,
                    error_type=error_type, token=token, invalid_code=invalid_code, write=write,
                    passive=passive or search, catalog=search, grid=False)


def read_grid(opener, request, *, limit, error_type, token):
    # Called only after the panel's grid URL allowlist. Never accept a write.
    if request.get_method() != "GET" or request.data is not None:
        raise error_type("workbench_catalog_route_not_allowed")
    request.add_header("X-Alchemy-Grid", "card-v1")
    return _request(opener, request, timeout=18, limit=limit, error_type=error_type, token=token,
                    invalid_code="workbench_thumbnail_invalid", write=False, passive=True, catalog=True, grid=True)


def _decode_json_body(raw, encoding, limit):
    if encoding in ("", "identity"):
        return raw
    if encoding != "gzip":
        raise ValueError("unsupported response encoding")
    # Bound the decoded size too. A complete JSON prefix without its gzip trailer is not a receipt.
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        data = decoder.decompress(raw, limit + 1)
    except zlib.error:
        raise ValueError("invalid gzip data") from None
    if len(data) > limit or decoder.unused_data:
        raise ValueError("invalid response size or trailing data")
    if not decoder.eof:
        raise IncompleteRead(b"")
    return data


def _request(opener, request, *, timeout, limit, error_type, token, invalid_code, write, passive, catalog, grid):
    if catalog:
        timeout = min(timeout, 18)  # keep both attempts inside the host's 25 s RPC
    deadline = time.monotonic() + timeout
    for attempt in (1, 2):
        # Reserve time for a single re-read within the original timeout budget.
        seconds = timeout
        if passive:
            seconds = timeout * (.45 if catalog else .65) if attempt == 1 else max(.1, deadline - time.monotonic())
        retry = False
        stage, facts = "connect_or_headers", {}
        try:
            options = {"fresh": attempt > 1, "grid": grid} if isinstance(opener, _ReadPool) else {}
            with opener.open(request, timeout=seconds, **options) as response:
                headers = getattr(response, "headers", None) or {}
                if passive:
                    facts = _read_context(headers, token)
                declared = headers.get("Content-Length")
                if declared is not None:
                    facts["expected_bytes"] = int(declared)
                    if not 0 <= facts["expected_bytes"] <= limit:
                        raise ValueError("response limit")
                stage = "body"
                raw = response.read(limit + 1)
                facts["received_bytes"] = len(raw)
                if len(raw) > limit:
                    raise ValueError("response limit")
                if declared is not None and facts["expected_bytes"] != len(raw):
                    raise IncompleteRead(b"")
                if grid:
                    return headers.get_content_type(), raw
                if passive and not catalog:
                    encoding = headers.get("Content-Encoding", "identity").strip().lower()
                    raw = _decode_json_body(raw, encoding, limit)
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
            error = error_type("workbench_thumbnail_unavailable" if grid else "product_api_unavailable",
                               outcome_unknown=write and not isinstance(exc, ssl.SSLCertVerificationError))
        except (ValueError, RecursionError):
            reason = "invalid_response"
            error = error_type(invalid_code, outcome_unknown=write)
        if passive and retry and attempt == 1 and deadline - time.monotonic() > .5:
            time.sleep(.2)
            continue
        if passive:
            error.context.update(read_attempts=attempt, read_failure=reason, read_stage=stage, **facts)
        if grid and stage == "http":
            error.code = "workbench_thumbnail_unavailable"
        raise error from None
