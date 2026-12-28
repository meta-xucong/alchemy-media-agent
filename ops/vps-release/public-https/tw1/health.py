"""Separate offline-by-default DNS adapter for clients that cannot choose a TLS socket."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection, HTTPException
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import time

HOST = "alchemy.aiself.vip"


def healthy(ip):
    """Verify both application paths over the actual pinned route. Never follow a redirect."""
    context = ssl.create_default_context()
    conn = HTTPSConnection(HOST, timeout=5, context=context)
    try:
        with socket.create_connection((str(IPv4Address(ip)), 443), timeout=5) as raw:
            conn.sock = context.wrap_socket(raw, server_hostname=HOST)
            for path in ("/healthz", "/api/v2/health"):
                if conn.sock is None:  # never let HTTPConnection reconnect via public DNS
                    return False
                conn.request("GET", path, headers={"Cache-Control": "no-cache"})
                with conn.getresponse() as r:
                    if r.status != 200:
                        return False
                    data = json.loads(r.read(16385))
                    if not isinstance(data, dict):
                        return False
                    if path == "/healthz":
                        if data.get("ok") is not True or data.get("service") != "custom-media-agent":
                            return False
                    elif data.get("status") != "ok" or not data.get("service"):
                        return False
        return True
    except (ValueError, OSError, HTTPException):
        return False
    finally:
        conn.close()


def read_feed(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def observe(ips, path):
    now = int(time.time())
    old = read_feed(path)
    rows = old.get("samples") if isinstance(old, dict) and old.get("ips") == ips else None
    rows = rows[-30:] if isinstance(rows, list) else []
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows.append([now, *pool.map(healthy, ips)])
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump({"ips": ips, "samples": rows}, f)
    os.replace(f.name, path)


def _vote(feed, ips, now):
    if not isinstance(feed, dict) or feed.get("ips") != ips:
        return None
    samples = feed.get("samples")
    if not isinstance(samples, list):
        return None
    recent = []
    for row in reversed(samples[-31:]):
        if (not isinstance(row, list) or len(row) != 3 or type(row[0]) is not int
                or type(row[1]) is not bool or type(row[2]) is not bool):
            break
        if not recent:
            if not 0 <= now - row[0] <= 35:
                return None
        elif not 10 <= recent[-1][0] - row[0] <= 30:
            break
        recent.append(row)
    if len(recent) < 3:
        return None
    # Both failing, a single ISP outage or a stale file cannot move DNS.
    for target in (1, 0):
        if all(r[1 + target] and not r[2 - target] for r in recent[:3]):
            return ips[target]
    for stamp, primary, _ in recent:
        if not primary:
            break
        if recent[0][0] - stamp >= 300:
            return ips[0]
    return None


def choose(sources, ips, now):
    votes = [_vote(source, ips, now) for source in sources]
    return next((ip for ip in ips if votes.count(ip) >= 2), None)


def update_script(server, old, new):
    # RFC 2136 value-dependent prerequisite. Never replace a multi-address or changed RRset.
    return (f"server {IPv4Address(server)}\n"
            f"prereq yxrrset {HOST}. IN A {IPv4Address(old)}\n"
            f"update delete {HOST}. IN A {IPv4Address(old)}\n"
            f"update add {HOST}. 60 IN A {IPv4Address(new)}\n"
            "send\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    probe = sub.add_parser("probe")
    select = sub.add_parser("select")
    for p in (probe, select):
        p.add_argument("ips", type=lambda x: str(IPv4Address(x)), nargs=2, metavar="IP")
    probe.add_argument("output", type=Path)
    select.add_argument("feeds", nargs=3, type=Path)
    select.add_argument("--server", type=IPv4Address)
    select.add_argument("--apply-key", type=Path)
    args = parser.parse_args(argv)
    if len(set(args.ips)) != 2:
        parser.error("expected two distinct addresses")
    if args.mode == "probe":
        observe(args.ips, args.output)
        return
    if len({p.resolve() for p in args.feeds}) != 3:
        parser.error("expected three independent observations")
    if args.apply_key and not args.server:
        parser.error("a dedicated DNS server is required to apply")
    desired = choose([read_feed(p) for p in args.feeds], args.ips, int(time.time()))
    print(desired or "hold")
    if desired is None or not args.apply_key:
        return
    old = next(ip for ip in args.ips if ip != desired)
    current = subprocess.run(["dig", "-r", "+short", "+norecurse", "+tries=1", "+time=3",
                              "@" + str(args.server), HOST + ".", "A"],
                             check=True, text=True, capture_output=True, timeout=5).stdout.split()
    if current == [desired]:
        return
    if current != [old]:
        raise SystemExit("unexpected A record, holding")
    subprocess.run(["nsupdate", "-v", "-k", str(args.apply_key.resolve())],
                   input=update_script(args.server, old, desired), text=True, check=True, timeout=10)


if __name__ == "__main__":
    main()
