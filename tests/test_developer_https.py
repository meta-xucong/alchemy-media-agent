"""A real TLS connection to a loopback-only server, no Alchemy services."""
import datetime
import ipaddress
import os
from pathlib import Path
import re
import subprocess

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def test_legacy_keepalive_hint_is_local_to_https_server():
    root = Path(__file__).resolve().parents[1]
    source = (root / "alchemy-media-agent.nginx.conf").read_text(encoding="utf-8")
    tls = source.split("listen 443 ssl http2;", 1)[1]
    edge = (root / "ops/vps-release/public-https/keepalive.conf").read_text(encoding="utf-8")
    for config in (tls, edge):
        assert re.findall(r"(?m)^\s*keepalive_timeout\s+(\d+)s\s+(\d+)s;",config) == [("75","60")]
        assert not re.search(r"add_header\s+['\"]?keep-alive",config,re.I)
    assert "keepalive_timeout" not in source.split("listen 443 ssl http2;",1)[0]
    assert [line.strip() for line in edge.splitlines() if line.strip() and not line.startswith("#")] == [
        "keepalive_timeout 75s 60s;",
    ]


def write_loopback_cert(tmp_path, *domains):
    # Trust only this ephemeral test CA in the child in addition to normal CAs.
    now = datetime.datetime.now(datetime.timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "loopback")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                                                       *map(x509.DNSName, domains)]), False)
            .sign(key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    (tmp_path / "cert.pem").write_bytes(cert.public_bytes(pem))
    (tmp_path / "key.pem").write_bytes(key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def test_copied_clients_share_tls_across_poll_and_recover_disconnect(tmp_path):
    write_loopback_cert(tmp_path)
    env = {**os.environ, "NODE_EXTRA_CA_CERTS": str(tmp_path / "cert.pem"),
           "ALCHEMY_NETWORK_TRACE": "1", "ALCHEMY_API_KEY": ""}
    for k in ("ALCHEMY_TRANSPORT", "NODE_USE_ENV_PROXY", "NODE_TLS_REJECT_UNAUTHORIZED", "NODE_OPTIONS"):
        env.pop(k, None)
    p = subprocess.run(["node", str(Path(__file__).with_name("developer_https.mjs").resolve())],
                       cwd=tmp_path, env=env, capture_output=True, encoding="utf-8", timeout=40)
    assert p.returncode == 0, p.stdout + p.stderr[-1000:]
    assert '"reused":true' in p.stderr and '"tls_ms"' in p.stderr
    assert all(secret not in p.stderr for secret in ("private-test-key", "run_secret", "private-path"))
    print(p.stdout.strip())
