"""Linux smoke test. Pass an nginx executable and optional dynamic stream module."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

TW1 = Path(__file__).resolve().parents[1] / "ops/vps-release/public-https/tw1"
spec = importlib.util.spec_from_file_location("health", TW1 / "health.py")
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)
HOST = health.HOST
IP = "127.0.0.1"


class Echo(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers["Host"]))
        data = json.dumps({"ok": True, "status": "ok", "service": self.server.label}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((self.command, self.path, self.headers["Host"]))
        # A lost receipt from an established connection must never trigger upstream replay.
        self.close_connection = True


def endpoint(label, ctx):
    srv = ThreadingHTTPServer((IP, 0), Echo)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.label, srv.requests = label, []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def run(root, exe, module, fail_first):
    cert, key = root / "cert", root / "key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=" + HOST, "-addext", f"subjectAltName=DNS:{HOST},DNS:existing.test,DNS:unknown.test",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key)
    app = endpoint("custom-media-agent", server)
    other = endpoint("existing", server)
    ports = [socket.socket() for _ in range(3)]
    for s in ports:
        s.bind((IP, 0))
    public, private, closed = (s.getsockname()[1] for s in ports)
    target = f"{IP}:{app.server_port}"
    entry = (TW1 / "sni.map").read_text(encoding="utf-8").replace(":19443", f":{private}")
    stream = (TW1 / "stream.conf.in").read_text(encoding="utf-8").replace(":19443", f":{private}")
    if fail_first:
        stream = stream.replace("ORIGIN_IPV4:443", f"{IP}:{closed}", 1)
    stream = stream.replace("ORIGIN_IPV4:443", target)
    config = (f"load_module {module};\n" if module else "") + f"""
daemon off;
pid {root}/nginx.pid;
error_log stderr warn;
events {{ worker_connections 128; }}
stream {{
    map $ssl_preread_server_name $dest {{
        default {IP}:{other.server_port};
        existing.test {IP}:{other.server_port};
        {entry}
    }}
    server {{ listen {IP}:{public}; ssl_preread on; proxy_pass $dest; }}
    {stream}
}}
"""
    conf = root / "nginx.conf"
    conf.write_text(config, encoding="utf-8")
    ports[0].close()
    ports[1].close()
    cmd = [exe, "-e", "stderr", "-p", str(root) + "/", "-c", str(conf)]
    subprocess.run([*cmd, "-t"], check=True)
    proc = subprocess.Popen(cmd)
    try:
        for _ in range(100):
            assert proc.poll() is None
            try:
                with socket.create_connection((IP, public), timeout=.5):
                    break
            except OSError:
                time.sleep(.02)
        dial = socket.create_connection

        def local(addr, **kw):
            assert addr == (IP, 443)
            return dial((IP, public), **kw)

        with patch.dict(os.environ, SSL_CERT_FILE=str(cert)), patch.object(socket, "create_connection", local):
            assert health.healthy(IP)
            with patch.object(health, "HOST", "unknown.test"):
                assert not health.healthy(IP)
        context = ssl.create_default_context(cafile=str(cert))
        for host, method in [("existing.test", "GET"), (HOST, "POST")]:
            with context.wrap_socket(dial((IP, public), timeout=3), server_hostname=host) as sock:
                sock.sendall(f"{method} /local HTTP/1.1\r\nHost: {host}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
                data = sock.recv(4096)
                assert (b"200 OK" in data) if method == "GET" else not data
        assert other.requests == [("GET", "/healthz", "unknown.test"), ("GET", "/local", "existing.test")]
        assert app.requests == [("GET", "/healthz", HOST), ("GET", "/api/v2/health", HOST), ("POST", "/local", HOST)]
        print("PASS exact SNI, existing + default routes, verified health, single POST, failed first connect:", fail_first)
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        ports[2].close()
        for s in (app, other):
            s.shutdown()
            s.server_close()


if __name__ == "__main__":
    for fail in (False, True):
        with tempfile.TemporaryDirectory() as scratch:
            run(Path(scratch), Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None, fail)
