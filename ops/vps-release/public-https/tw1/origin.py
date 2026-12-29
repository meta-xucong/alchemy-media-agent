"""Read-only origin admission check. Never print nginx -T (it can contain secrets)."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

MAIN = "alchemy-media-agent.nginx.conf"
MAPS = "ops/vps-release/public-https/tw1/origin-maps.conf"
# The already verified 1d16384b installation has the complete policy repeated
# in seven locations. Accept this exact predecessor for the first rollback only.
PREVIOUS = "ea1b444d855332c5cf844691682643bf98c7fed23da83d4d0a9cff1efcaf6453"
HEADERS = {
    "connection": '""', "host": "$host", "x-real-ip": "$remote_addr",
    "x-forwarded-for": "$alchemy_forward_chain", "x-forwarded-proto": "$scheme",
    "forwarded": "$alchemy_forwarded", "x-forwarded-host": "$alchemy_x_forwarded_host",
    "x-forwarded-port": "$alchemy_x_forwarded_port", "true-client-ip": "$alchemy_true_client_ip",
    "cf-connecting-ip": "$alchemy_cf_connecting_ip",
}


def check_site(source, host):
    # Check the known origin layout, not a general-purpose nginx parser.
    source = re.sub(r"(?m)#.*$", "", source)
    blocks = [block for block in re.split(r"(?m)^\s*server\s*\{", source)[1:]
              if re.search(r"\blisten\s+(?:\[::\]:)?443\s+ssl\b", block)]
    if len(blocks) != 1:
        raise ValueError(f"{host}: unexpected TLS server layout")
    tls, = blocks
    guard = re.search(r"if\s*\(\$tw1_alien\)\s*\{\s*return\s+421;\s*\}", tls)
    if (not guard or "{" in tls[:guard.start()] or re.search(r"\breturn\b", tls[:guard.start()])
            or not re.search(r"\bserver_name\s+" + re.escape(host) + r"[\s;]", tls)):
        raise ValueError(f"{host}: missing server-level TW1 Host isolation")
    if host == "bridge.aiself.vip":
        return
    before_locations = re.split(r"\blocation\s", tls, 1)[0]
    headers = re.findall(r"\bproxy_set_header\s+(\S+)\s+([^;]+);", before_locations)
    if (len(headers) != tls.count("proxy_set_header") or len(headers) != len(HEADERS)
            or {k.lower(): v.strip() for k, v in headers} != HEADERS):
        raise ValueError("Alchemy TLS: missing or overridden proxy headers")


def verify(dump, maps, candidate, installed=None):
    # Require the files actually included by the running service's configuration.
    parts = re.split(r"(?m)^# configuration file ([^\n]+):\n", dump)
    files = dict(zip(parts[1::2], parts[2::2]))
    if files.get("/etc/nginx/conf.d/alchemy-tw1-origin.conf", "").strip() != maps.strip() or not maps.strip():
        raise ValueError("TW1 origin maps missing or changed")
    check_site(files.get("/etc/nginx/sites-enabled/render-bridge-vps", ""), "bridge.aiself.vip")
    check_site(candidate, "alchemy.aiself.vip")
    active = files.get("/etc/nginx/sites-enabled/alchemy-media-agent", "").rstrip("\n") + "\n"
    if hashlib.sha256(active.encode()).hexdigest() != PREVIOUS:
        check_site(active, "alchemy.aiself.vip")
    if installed is not None and active != installed.rstrip("\n") + "\n":
        raise ValueError("enabled site does not match the expected installation")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--revision")  # preflight has no candidate checkout yet
    parser.add_argument("--installed", type=Path)
    args = parser.parse_args()

    def read(name):
        if args.revision:
            return subprocess.check_output(
                ["git", "-C", args.root, "show", f"{args.revision}:{name}"]).decode()
        return (args.root / name).read_text(encoding="utf-8")

    try:
        dump = subprocess.check_output(["nginx", "-T"], stderr=subprocess.DEVNULL, timeout=15)
        verify(dump.decode(), read(MAPS), read(MAIN),
               args.installed.read_text(encoding="utf-8") if args.installed else None)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise SystemExit("TW1 origin: cannot inspect release or effective nginx configuration")
    except ValueError as exc:
        raise SystemExit(f"TW1 origin: {exc}")
    print("TW1_ORIGIN_POLICY=verified")


if __name__ == "__main__":
    main()
