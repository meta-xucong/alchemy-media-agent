"""Real sockets on loopback only. Production requests are never made."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time

import pytest

from services.alchemy_codex_local_adapter.versioned_tools import VersionedToolError, VersionedTools
from services.alchemy_codex_local_adapter.workbench_panel import read_panel_catalog


SEARCH = "/api/v2/prompt-cases/search"
GRID = "/api/v2/structured-templates/media/abcdef0123456789/101/sample-grid"


@contextmanager
def origin(*steps):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            step = steps[len(calls)] if len(calls) < len(steps) else "unexpected"
            calls.append((self.client_address, self.path, raw, self.headers.get("X-Alchemy-Grid")))
            if step == "drop":
                self.close_connection = True
                return
            if step == "stall":
                time.sleep(2)
                self.close_connection = True
                return
            image = self.path == GRID
            data = b"grid" if image else b'{"items":[]}'
            self.send_response(step if isinstance(step, int) else 200)
            self.send_header("Content-Type", "image/webp" if image else "application/json")
            self.send_header("Content-Length", str(len(data)))
            if step == 302:
                self.send_header("Location", "/other")
            if step == 503:
                self.send_header("Retry-After", "30")
            self.end_headers()
            if step == "stuck-body":
                self.wfile.write(data[:1])
                time.sleep(4.5)
                self.close_connection = True
                return
            if step == "slow-body":
                for byte in data:
                    time.sleep(1)
                    self.wfile.write(bytes([byte]))
                return
            self.wfile.write(data[:-1] if step == "cut" else data)
            if step in ("cut", "stale"):
                self.close_connection = True

        do_POST = do_GET

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls
        finally:
            server.shutdown()
            thread.join()


def test_reuse_across_tools_but_never_across_keys():
    with origin("ok", "ok", "ok") as (url, calls):
        VersionedTools(url, "first")._request("POST", SEARCH, {})
        assert read_panel_catalog(VersionedTools(url, "first"), {"path": GRID})["mime_type"] == "image/webp"
        VersionedTools(url, "second")._request("POST", SEARCH, {})
        assert calls[0][0] == calls[1][0] != calls[2][0]
        assert [row[3] for row in calls] == [None, "card-v1", None]


@pytest.mark.parametrize("step", ["drop", "cut", "stall", 502])
def test_search_reconnects_once_with_same_bytes(step):
    with origin(step, "ok") as (url, calls):
        start = time.monotonic()
        result = VersionedTools(url, "key")._request("POST", SEARCH, {"limit": 18}, timeout=1.6)
        assert result == {"items": []} and time.monotonic() - start < 1.9
        assert len(calls) == 2 and calls[0][0] != calls[1][0]
        assert calls[0][1:] == calls[1][1:]


def test_truncated_grid_and_stale_keepalive_recover():
    with origin("cut", "stale", "ok") as (url, calls):
        client = VersionedTools(url, "key")
        assert read_panel_catalog(client, {"path": GRID})["image_base64"] == "Z3JpZA=="
        assert client._request("POST", SEARCH, {}) == {"items": []}
        assert len(calls) == 3


def test_stalled_grid_body_recovers_on_one_fresh_connection():
    with origin("ok", "stuck-body", "ok") as (url, calls):
        client = VersionedTools(url, "key")
        client._request("POST", SEARCH, {})
        started = time.monotonic()
        assert read_panel_catalog(client, {"path": GRID})["image_base64"] == "Z3JpZA=="
        assert time.monotonic() - started < 4.5
        assert [call[1] for call in calls] == [SEARCH, GRID, GRID]
        assert calls[0][0] == calls[1][0] != calls[2][0]


def test_slow_grid_with_body_progress_never_restarts():
    with origin("slow-body") as (url, calls):
        assert read_panel_catalog(VersionedTools(url, "key"), {"path": GRID})["image_base64"] == "Z3JpZA=="
        assert len(calls) == 1


def test_second_failure_has_safe_diagnostics():
    with origin("drop", "cut") as (url, calls):
        with pytest.raises(VersionedToolError) as error:
            VersionedTools(url, "secret")._request("POST", SEARCH, {})
        data = error.value.as_dict()
        assert data["read_attempts"] == len(calls) == 2
        assert data["read_stage"] == "body" and data["read_failure"] == "incomplete_response"
        assert "secret" not in str(data) and not error.value.outcome_unknown


@pytest.mark.parametrize("status", [302, 401, 403, 429, 503])
def test_no_redirect_auth_or_pacing_retry(status):
    with origin(status) as (url, calls):
        with pytest.raises(VersionedToolError) as error:
            VersionedTools(url, "key")._request("POST", SEARCH, {})
        assert error.value.http_status == status and len(calls) == 1


@pytest.mark.parametrize("path", ["/api/v2/creative", SEARCH + "/next", SEARCH + "?submit=1"])
def test_no_other_post_can_repeat(path):
    with origin("drop") as (url, calls):
        with pytest.raises(VersionedToolError) as error:
            VersionedTools(url, "key")._request("POST", path, {})
        assert error.value.outcome_unknown and len(calls) == 1
