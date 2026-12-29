"""Linux smoke test for the real HTTPS origin. Listens and connects only on loopback."""
from hashlib import sha256
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
TW = ROOT / "ops/vps-release/public-https/tw1"
sys.path.insert(0, str(TW))
import origin

HOST, BRIDGE = "alchemy.aiself.vip", "bridge.aiself.vip"
LOCAL, RELAY = "127.0.0.1", "127.0.0.2"
FORGED = {"X-Forwarded-For": "192.0.2.21, 127.0.0.1", "Forwarded": "for=192.0.2.21",
          "X-Forwarded-Host": "other.invalid", "X-Forwarded-Port": "80",
          "True-Client-IP": "127.0.0.1", "CF-Connecting-IP": "127.0.0.1"}


class Echo(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        data = json.dumps(dict(self.headers)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(root, exe, upstream):
    root.chmod(0o755)
    cert, key = root / "cert", root / "key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=" + HOST, "-addext", f"subjectAltName=DNS:{HOST},DNS:{BRIDGE}",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    with socket.socket() as s:
        s.bind((LOCAL, 0))
        port = s.getsockname()[1]
    ca = ssl.create_default_context(cafile=str(cert))
    gate = root / "gate"
    maps = (TW / "origin-maps.conf").read_text(encoding="utf-8").replace("140.235.39.200", RELAY)
    published = root / "static/downloads"
    published.mkdir(parents=True)
    for name in ("ALCHEMY_DEVELOPER_API.md", "ALCHEMY_DEVELOPER_API.en.md", "ALCHEMY_OPENAPI.json",
                 "alchemy-developer-kit.zip"):
        path = published / name
        path.write_bytes((ROOT / "src_skeleton/app/static/downloads" / name).read_bytes())
        path.chmod(0o644)
    candidate = (ROOT / origin.MAIN).read_text(encoding="utf-8")
    site = (candidate.replace("    listen [::]:443 ssl http2;", "")
            .replace("127.0.0.1:8017", f"{LOCAL}:{upstream}")
            .replace("/opt/alchemy-media-agent/src_skeleton/app", str(root))
            .replace("/etc/alchemy/alchemy-media-agent-maintenance", str(gate))
            .replace(f"/etc/letsencrypt/live/{HOST}/fullchain.pem", str(cert))
            .replace(f"/etc/letsencrypt/live/{HOST}/privkey.pem", str(key))
            .replace("/var/log/nginx/", str(root) + "/"))
    # Exclude the independent HTTP ACME server, leave every application location intact.
    site = site[:site.index("\nserver {")] + site[site.index("\nserver {\n    listen 443"):]
    bridge = f"""server {{
    listen 443 ssl http2;
    if ($tw1_alien) {{ return 421; }}
    server_name {BRIDGE};
    ssl_certificate {cert};
    ssl_certificate_key {key};
    location / {{ return 204; }}
}}
"""
    conf = root / "nginx.conf"
    listen = f"listen {LOCAL}:{port} ssl http2;"
    for name, data in [("conf.d/alchemy-tw1-origin.conf", maps),
                       ("sites-enabled/alchemy-media-agent", site),
                       ("sites-enabled/render-bridge-vps", bridge)]:
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(data.replace("listen 443 ssl http2;", listen), encoding="utf-8")
    conf.write_text(f"""daemon off;
pid {root}/nginx.pid;
error_log stderr warn;
events {{ worker_connections 128; }}
http {{
    access_log off;
    client_body_temp_path {root}/body;
    proxy_temp_path {root}/proxy;
    fastcgi_temp_path {root}/fastcgi;
    scgi_temp_path {root}/scgi;
    uwsgi_temp_path {root}/uwsgi;
    include {root}/conf.d/*.conf;
    include {root}/sites-enabled/*;
}}
""", encoding="utf-8")
    cmd = [exe, "-p", str(root) + "/", "-e", "stderr", "-c", str(conf)]
    dump = subprocess.check_output([*cmd, "-T"], text=True)
    origin.verify(dump.replace(f"# configuration file {root}/", "# configuration file /etc/nginx/")
                  .replace(listen, "listen 443 ssl http2;"), maps, site, site)

    def fetch(path="/", host=HOST, sni=HOST, source=RELAY, cache=None):
        with socket.create_connection((LOCAL, port), timeout=3, source_address=(source, 0)) as raw:
            c = HTTPSConnection(sni, timeout=3, context=ca)
            c.sock = ca.wrap_socket(raw, server_hostname=sni)
            try:
                headers = {**FORGED, "Host": host, "X-Real-IP": "127.0.0.1"}
                if cache == "no-store":
                    headers["If-Modified-Since"] = "Thu, 01 Jan 2037 00:00:00 GMT"
                    headers["If-None-Match"] = '"previous"'
                c.request("GET", path, headers=headers)
                res = c.getresponse()
                if cache:
                    assert res.getheader("Cache-Control") == cache, (path, res.status, res.getheaders())
                return res.status, res.read()
            finally:
                c.close()

    proc = subprocess.Popen(cmd)

    def reload_and_check(expected):
        # Production reloads both ways. The previous worker may have cached
        # the file or its absence, so poll fresh connections just like cutover.
        proc.send_signal(signal.SIGHUP)
        for _ in range(100):
            assert proc.poll() is None
            if fetch("/api/v2/health")[0] == expected:
                return
            time.sleep(.025)
        raise AssertionError(f"maintenance probe did not reach {expected}")

    try:
        for _ in range(100):
            assert proc.poll() is None
            try:
                with socket.create_connection((LOCAL, port), timeout=.3):
                    break
            except OSError:
                time.sleep(.025)
        for path in ["/v1/outputs/x/thumbnail", "/v1/outputs/x/download", "/v1/assets/x/content",
                     "/api/v2/uploads/x/content", "/api/v2", "/api/v2/health", "/healthz"]:
            status, body = fetch(path, HOST + ":443")
            assert status == 200
            fields = {k.lower(): v for k, v in json.loads(body).items()}
            assert fields["host"] == HOST and fields["x-forwarded-proto"] == "https"
            assert fields["x-forwarded-for"] == fields["x-real-ip"] == RELAY
            assert not any(k.lower() in fields for k in FORGED if k != "X-Forwarded-For")
        assert fetch(host=BRIDGE, sni=BRIDGE)[0] == 204
        assert fetch(host=BRIDGE)[0] == fetch(host="unrelated.invalid")[0] == 421
        assert fetch(host=HOST + ":80")[0] == 421
        assert json.loads(fetch(source=LOCAL)[1])["X-Forwarded-For"] == FORGED["X-Forwarded-For"] + ", " + LOCAL
        for path in published.iterdir():
            data = path.read_bytes()
            route = "/static/downloads/" + path.name
            digest = sha256(data).hexdigest()[:16]
            for source in (LOCAL, RELAY):
                current = "?v=" + digest
                for suffix in (current, "", "?v=1f3f0b283a1157ec", current + "&v=stale", current):
                    policy = "public, max-age=2592000, immutable" if suffix == current else "no-store"
                    assert fetch(route + suffix, source=source, cache=policy) == (200, data)
        print("PASS 40 direct/relay HTTPS download checks, current, old, unversioned and conflicting versions")
        gate.touch()
        reload_and_check(503)
        assert fetch(host=BRIDGE)[0] == 421
        assert fetch(host=BRIDGE, sni=BRIDGE)[0] == 204
        gate.unlink()
        reload_and_check(200)
        assert fetch()[0] == 200
        print("PASS origin nginx -T, 7 routes, forwarding headers, SNI/Host, maintenance and reopening")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    with ThreadingHTTPServer((LOCAL, 0), Echo) as server, tempfile.TemporaryDirectory() as directory:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(directory), Path(sys.argv[1]).resolve(), server.server_port)
        finally:
            server.shutdown()
