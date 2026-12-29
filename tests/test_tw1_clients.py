"""No DNS lookup or live credentials. Exercise the real clients with loopback TLS."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import threading
import zipfile

import pytest

from test_developer_https import write_loopback_cert
from services.alchemy_codex_local_adapter import ingress, mcp_http
from services.alchemy_codex_local_adapter.product_tools import ProductTools, ProductToolError
from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools, VersionedToolError

HOST = "alchemy.aiself.vip"
PAIR = "192.0.2.1,192.0.2.2"
KEY = "305d71ac-df61-495c-956c-c6867dc9a733"


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    write_loopback_cert(tmp_path, HOST)
    events, dials = [], []
    monkeypatch.setenv("ALCHEMY_INGRESS_IPS", PAIR)
    monkeypatch.setattr(ingress, "_preferred", ((), 0.))
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "cert.pem"))
    monkeypatch.setattr(mcp_http, "TASK_POOL", mcp_http._ReadPool(tasks=True))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tmp_path / "cert.pem", tmp_path / "key.pem")
    ctx.set_servername_callback(lambda s, name, context: None if name == HOST else ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            events.append(("POST", self.path, self.headers.get("Idempotency-Key") or body.get("idempotency_key")))
            if self.path == "/v1/sessions":
                return self.respond({"id": "s1"})
            # Commit the one synthetic job, then lose the ACK.
            self.close_connection = True

        def do_GET(self):
            events.append(("GET", self.path, self.headers["Host"]))
            if self.path == "/api/access/balance":
                return self.respond({}, 403)
            if self.path.endswith("/session-submissions/" + KEY):
                return self.respond({"session_id": "s1"})
            if self.path.endswith("/image-submissions/" + KEY):
                return self.respond({"session_id": "s1", "job_id": "j1"})
            if self.path == "/v1/image/jobs/j1?read_only=true":
                return self.respond({"session_id": "s1", "id": "j1", "status": "running"})
            if self.path.endswith("/creative/submissions/" + KEY):
                return self.respond({"run_id": "r1"})
            if self.path.startswith("/api/v2/creative/runs/r1"):
                return self.respond({"run_id": "r1", "status": "generating"})
            if self.path.endswith("/projects/p1/job-submissions/" + KEY):
                return self.respond({"project_id": "p1", "operation_id": "op1"})
            if self.path.endswith("/rare-style-explorer/submissions/" + KEY):
                return self.respond({"session": {"id": "lab_1", "status": "running"}})
            self.respond({}, 404)

    original = ssl.SSLSocket.connect_ex
    local = "127.0.0.1"
    with ThreadingHTTPServer((local, 0), Handler) as srv, socket.socket() as closed:
        closed.bind((local, 0))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def redirect(s, addr):
            assert addr[1] == 443 and addr[0] in PAIR.split(",")
            dials.append(addr[0])
            return original(s, closed.getsockname() if addr[0] == PAIR.split(",")[0] else srv.server_address)

        monkeypatch.setattr(ssl.SSLSocket, "connect_ex", redirect)
        monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("public DNS disabled"))
        monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("unrouted connect"))
        try:
            yield VersionedTools("https://" + HOST, "offline-only"), events, dials
        finally:
            srv.shutdown()


@pytest.mark.parametrize("params, expected", [
    ({"product": "v1", "count": 1}, "j1"),
    ({"product": "v2", "count": 1}, "r1"),
    ({"product": "v3", "count": 1, "project_id": "p1"}, "op1"),
    ({"product": "lab", "selected_style_ids": ["style1"], "images_per_style": 1}, "lab_1"),
])
def test_mcp_single_commit_with_lost_ack(gateway, params, expected):
    client, events, dials = gateway
    result = client._generate_workbench({"prompt": "test", "user_confirmed": True,
        "selection": {"selection_id": KEY, "parameters": params}})
    assert result["run_id"] == expected and result["selection_id"] == KEY
    jobs = [k for m, p, k in events if m == "POST" and p != "/v1/sessions"]
    assert jobs == [KEY] and "192.0.2.2" in dials
    assert all(host == HOST for m, _, host in events if m == "GET")
    assert any(p.endswith(KEY) for m, p, _ in events if m == "GET")


def test_mcp_direct_and_permission_error(gateway):
    client, events, _ = gateway
    result = client._direct_v2("/api/v2/creative/runs", {}, KEY)
    assert result["run_id"] == "r1"
    assert [p for m, p, k in events if m == "POST"] == ["/api/v2/creative/runs"]
    with pytest.raises(VersionedToolError) as e:
        client.call("alchemy_get_balance", {})
    assert e.value.http_status == 403
    assert sum(p == "/api/access/balance" for _, p, _ in events) == 1


@pytest.mark.parametrize("name,args,field,expected", [
    ("alchemy_v1_create_image_job", {"session_id": "s1", "prompt": "test"}, "id", "j1"),
    ("alchemy_v2_create_creative_run", {"user_prompt": "test"}, "run_id", "r1"),
    ("alchemy_create_generation", {"project_id": "p1", "user_input": "test"}, "operation_id", "op1"),
    ("alchemy_lab_create_session", {"idea": "test"}, "session", {"id": "lab_1", "status": "running"}),
])
def test_mcp_native_tools_recover_exact_receipt(gateway, name, args, field, expected):
    client, events, _ = gateway
    if name == "alchemy_create_generation":
        client = ProductTools("https://" + HOST, "offline-only")
    result = client.call(name, {**args, "selection_id": KEY})
    assert result[field] == expected and result["selection_id"] == KEY
    assert [k for m, p, k in events if m == "POST"] == [KEY]
    assert any(m == "GET" and p.endswith(KEY) for m, p, _ in events)


def test_unkeyed_write_never_invents_a_receipt_or_replays(gateway):
    client, events, _ = gateway
    with pytest.raises(ProductToolError) as caught:
        ProductTools(client.base_url, "offline-only").call(
            "alchemy_create_generation", {"project_id": "p1", "user_input": "test"})
    assert caught.value.outcome_unknown
    assert [m for m, _, _ in events] == ["POST"]


def test_mismatched_parent_cannot_complete_an_uncertain_write(monkeypatch):
    monkeypatch.setenv("ALCHEMY_INGRESS_IPS", PAIR)
    client = VersionedTools("https://" + HOST, "offline-only")
    methods = []

    def request(method, path, *args, **kwargs):
        methods.append(method)
        if method == "POST":
            raise VersionedToolError("product_api_unavailable", outcome_unknown=True)
        return {"project_id": "other", "operation_id": "wrong"}

    monkeypatch.setattr(client, "_request", request)
    with pytest.raises(VersionedToolError) as caught:
        client._generate_workbench({"user_confirmed": True, "prompt": "test",
            "selection": {"selection_id": KEY, "parameters": {"product": "v3", "count": 1, "project_id": "p1"}}})
    assert caught.value.outcome_unknown and caught.value.context["selection_id"] == KEY
    assert methods == ["POST", "GET"]


def test_opt_in_and_authority_boundaries(monkeypatch):
    monkeypatch.delenv("ALCHEMY_INGRESS_IPS", raising=False)
    assert not ingress.enabled("https://" + HOST)
    monkeypatch.setenv("ALCHEMY_INGRESS_IPS", PAIR)
    assert ingress.enabled("https://" + HOST)
    for origin in ("https://example.org", "http://" + HOST, "https://" + HOST + ":8443"):
        assert not ingress.enabled(origin)
    for option in ("https://example.org", "192.0.2.1,192.0.2.1", PAIR + ",192.0.2.3"):
        monkeypatch.setenv("ALCHEMY_INGRESS_IPS", option)
        with pytest.raises(ValueError):
            ingress.routes()


@pytest.mark.parametrize("source,override", [("web", PAIR), ("web", None), ("zip", None)])
def test_node_transport(tmp_path, source, override):
    write_loopback_cert(tmp_path, HOST)
    env = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME")}
    env.update(NODE_EXTRA_CA_CERTS=str(tmp_path / "cert.pem"))
    if override:
        env["ALCHEMY_INGRESS_IPS"] = override
    if source == "zip":
        archive = Path(__file__).resolve().parents[1] / "src_skeleton/app/static/downloads/alchemy-developer-kit.zip"
        with zipfile.ZipFile(archive) as kit:
            kit.extractall(tmp_path)
        env["TW1_TEST_KIT"] = "1"
    result = subprocess.run(["node", str(Path(__file__).with_name("tw1_clients.mjs").resolve())],
                            cwd=tmp_path, env=env, capture_output=True, encoding="utf-8", timeout=32)
    assert result.returncode == 0, result.stdout + result.stderr[-1200:]
    print(result.stdout)
