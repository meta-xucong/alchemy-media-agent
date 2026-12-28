"""Compile scoped VPS resolver files offline. No service changes or application calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import signal
import socket
import ssl
import subprocess
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
SITE = Path("/etc/alchemy/resolver")
HOSTS = Path("/run/alchemy-dns-routes")
UNITS = Path("/etc/systemd/system")
V2_UNITS = ("alchemy-v2-api", "alchemy-v2-worker", "alchemy-v2-sync-worker")
BRIDGE_UNITS = ("alchemy-render-bridge-api", "alchemy-render-bridge-exact-node")
ROLES = ("account", "render_bridge")
DROP_IN = "95-alchemy-resolver.conf"
DNS_SERVICE = "alchemy-dns-cache.service"


def address(value):
    if not isinstance(value, str):
        raise ValueError("Use a literal IPv4 address")
    ip = ipaddress.IPv4Address(value)
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved or ip.is_link_local:
        raise ValueError("Invalid service address")
    return str(ip)


def checked_routes(routes):
    if set(routes) != set(ROLES):
        raise ValueError("Both account and render_bridge destinations are required")
    names = set()
    for role in ROLES:
        route = routes[role]
        if set(route) != {"host", "addresses"}:
            raise ValueError("Specify only a hostname and approved addresses")
        name = route["host"]
        if (not isinstance(name, str) or len(name) > 253 or "." not in name
                or not name[-1].isalpha() or name in names or
                not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                        for part in name.split("."))):
            raise ValueError("Expected distinct, exact service DNS names")
        names.add(name)
        pins = route["addresses"]
        if not isinstance(pins, list) or not 1 <= len(pins) <= 3 or len(set(map(address, pins))) != len(pins):
            raise ValueError("Supply one to three distinct service addresses in preference order")
    return routes


def compile_policy(site):
    routes = checked_routes({k: v for k, v in site.items() if k != "primary"})
    root = SITE.as_posix()
    allowed = " ".join(dict.fromkeys(ip for r in routes.values() for ip in r["addresses"]))
    primary = address(site.get("primary"))
    if ipaddress.ip_address(primary).is_loopback or primary in {"8.8.8.8", "1.1.1.1"}:
        raise ValueError("A resolver independent of the two public upstreams is required")
    # The legacy base still races both approved upstreams on cold cache misses.
    # Add the provider path to the race. libc can use it even if dnsmasq exits.
    return {
        "resolv.conf": f"nameserver 127.0.0.55\nnameserver {primary}\nnameserver 8.8.8.8\noptions timeout:1 attempts:1\n",
        "site.conf": (f"conf-file=/etc/alchemy/dns-cache.conf\nserver={primary}\n"
                      f"use-stale-cache=600\nservers-file={HOSTS.as_posix()}/names\n"
                      f"addn-hosts={HOSTS.as_posix()}/verified\n"),
        "routes.json": json.dumps(routes, indent=2, sort_keys=True) + "\n",
        "resolver.service.conf": (
            "[Unit]\nWants=alchemy-dns-routes.timer\n[Service]\n"
            "RuntimeDirectory=alchemy-dns-routes\n"
            f"IPAddressAllow={primary} {allowed}\nExecStartPre=\n"
            f"ExecStartPre=/usr/bin/python3 -IB {root}/policy.py refresh\n"
            f"ExecStartPre=/usr/sbin/dnsmasq --test --conf-file={root}/site.conf\n"
            f"ExecReload=/usr/bin/python3 -IB {root}/policy.py refresh $MAINPID\n"
            f"ExecStart=\nExecStart=/usr/sbin/dnsmasq --keep-in-foreground --conf-file={root}/site.conf\n"),
    }


def verify_tls(host, ip):
    # Connect to the approved address only. Preserve DNS identity and normal
    # trust roots. No tokens, HTTP calls, provider probes or wallet operations.
    try:
        context = ssl.create_default_context()
        with socket.create_connection((ip, 443), timeout=1.5) as sock:
            with context.wrap_socket(sock, server_hostname=host):
                return True
    except OSError:
        return False


def refresh(routes, folder, verify=verify_tls, pid=None):
    """Replace the complete set on change. Inotify alone merges stale public
    records with restored local routes, so reload the dedicated cache on changes."""
    def choose(role):
        route = routes[role]
        name = route["host"]
        chosen = next((ip for ip in route["addresses"] if verify(name, ip)), None)
        if not chosen:
            return ""
        return f"{chosen} {name}\n"

    checked_routes(routes)
    with ThreadPoolExecutor(max_workers=len(ROLES)) as pool:
        result = list(pool.map(choose, ROLES))
    # An A-only hosts file still forwards AAAA, stalling AF_UNSPEC for seconds.
    # Scope local authority to each verified name. Its subdomains still use DNS.
    names = "".join(f"server=/{name}/\nserver=/*.{name}/#\n"
                    for name in (routes[k]["host"] for k, v in zip(ROLES, result) if v))
    changed = False
    for filename, value in (("names", names), ("verified", "".join(result))):
        dest = folder / filename
        if dest.exists() and dest.read_text(encoding="ascii") == value:
            continue
        pending = folder / ("." + filename)
        pending.write_bytes(value.encode("ascii"))
        pending.replace(dest)
        changed = True
    if changed:
        if pid is not None:
            if pid <= 1:
                raise ValueError("Invalid resolver PID")
            os.kill(pid, signal.SIGHUP)
        print("Updated verified destinations:", ", ".join(role for role, line in zip(ROLES, result) if line) or "none")
    return all(result)


def bridge_override(unit):
    """Keep the pinned image, existing mounts, options and environment references verbatim."""
    starts = []
    for line in unit.replace("\\\n", " ").splitlines():
        if line.strip().startswith("ExecStart="):
            if line.strip() == "ExecStart=":
                starts.clear()
            else:
                starts.append(line.strip())
    if len(starts) != 1 or not starts[0].startswith("ExecStart=/usr/bin/docker run "):
        raise ValueError("Expected a single Docker run unit")
    start = starts[0]
    args = shlex.split(start)
    if (not any(v in ("--network=host", "--net=host") or
                (v in ("--network", "--net") and args[i+1:i+2] == ["host"])
                for i, v in enumerate(args))
            or "/etc/resolv.conf" in start or any(v.startswith("--dns") for v in args)):
        raise ValueError("Expected host networking without custom DNS")
    mount = f"--mount type=bind,src={SITE.as_posix()}/resolv.conf,dst=/etc/resolv.conf,readonly "
    return ("[Unit]\nWants=alchemy-dns-cache.service\nAfter=alchemy-dns-cache.service\n"
            "[Service]\nExecStart=\n" + start.replace("docker run ", "docker run " + mount, 1) + "\n")


def stage(site, units, output):
    """Produce a reviewable offline tree. Refuse to write over an existing or live installation."""
    files = compile_policy(site)
    overrides = {name: bridge_override((units / (name + ".service")).read_text(encoding="utf-8"))
                 for name in BRIDGE_UNITS}
    output.mkdir(mode=0o700, exist_ok=False)
    staged = output / SITE.relative_to("/")
    systemd = output / UNITS.relative_to("/")
    staged.mkdir(parents=True)
    systemd.mkdir(parents=True)

    def drop_in(unit, text):
        parent = systemd / (unit + ".d")
        parent.mkdir()
        (parent / DROP_IN).write_bytes(text.encode())

    drop_in(DNS_SERVICE, files.pop("resolver.service.conf"))
    for name, override in overrides.items():
        drop_in(name + ".service", override)
    for name in ("alchemy-dns-routes.service", "alchemy-dns-routes.timer", DNS_SERVICE):
        (systemd / name).write_bytes((HERE / name).read_bytes())
    (staged.parent / "dns-cache.conf").write_bytes((HERE / "dnsmasq.conf").read_bytes())
    (staged / "policy.py").write_bytes(Path(__file__).read_bytes())
    for name, text in files.items():
        (staged / name).write_bytes(text.encode())


def check(root=Path("/")):
    base = root / SITE.relative_to("/")
    units = root / UNITS.relative_to("/")
    routes = json.loads((base / "routes.json").read_text(encoding="utf-8"))
    resolver = (base / "resolv.conf").read_text(encoding="ascii").splitlines()
    if len(resolver) != 4 or not resolver[1].startswith("nameserver "):
        raise ValueError("Incomplete Alchemy resolver configuration")
    primary = resolver[1].removeprefix("nameserver ")
    files = compile_policy({**routes, "primary": primary})

    def require(path, content):
        if path.read_bytes() != content:
            raise ValueError(f"Resolver configuration drift at {path.name}")

    require(base.parent / "dns-cache.conf", (HERE / "dnsmasq.conf").read_bytes())
    for name in ("alchemy-dns-routes.service", "alchemy-dns-routes.timer", DNS_SERVICE):
        require(units / name, (HERE / name).read_bytes())
    require(base / "policy.py", Path(__file__).read_bytes())
    require(units / (DNS_SERVICE + ".d") / DROP_IN, files.pop("resolver.service.conf").encode())
    for name in BRIDGE_UNITS:
        text = (units / (name + ".service")).read_text(encoding="utf-8")
        require(units / (name + ".service.d") / DROP_IN, bridge_override(text).encode())
    for name, content in files.items():
        require(base / name, content.encode())


def runtime(procfs=Path("/proc")):
    """Read effective process mounts. No requests, restarts, or credential output."""
    check()
    expected = (SITE / "resolv.conf").read_bytes()
    routes = json.loads((SITE / "routes.json").read_text(encoding="utf-8"))
    for name in ("alchemy-media-agent", *V2_UNITS, *BRIDGE_UNITS):
        if name in V2_UNITS:
            command = ["systemctl", "show", "-p", "MainPID", "--value", name + ".service"]
        else:
            command = ["docker", "inspect", "--format", "{{.State.Pid}}", name]
        pid = int(subprocess.check_output(command, text=True).strip())
        proc = procfs / str(pid)
        if pid <= 1 or (proc / "root/etc/resolv.conf").read_bytes() != expected:
            raise ValueError(f"{name}: unexpected resolver")
        if not (proc / "ns/net").samefile(procfs / "self/ns/net"):
            raise ValueError(f"{name}: cannot reach the host loopback resolver")
        if name not in BRIDGE_UNITS:
            for entry in (proc / "environ").read_bytes().split(b"\0"):
                key, _, value = entry.partition(b"=")
                role = {b"VEYRA_SUB2API_BASE_URL": "account",
                        b"ALCHEMY_RENDER_BRIDGE_URL": "render_bridge"}.get(key)
                if role and value:
                    url = urlsplit(value.decode())
                    if (url.scheme != "https" or url.hostname != routes[role]["host"]
                            or url.port not in (None, 443)):
                        raise ValueError(f"{name}: {role} does not match the approved HTTPS destination")
        print(name, "resolver verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("stage")
    build.add_argument("site", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--units", type=Path, default=UNITS)
    commands.add_parser("check")
    commands.add_parser("runtime")
    commands.add_parser("refresh").add_argument("pid", nargs="?", type=int)
    args = parser.parse_args()
    if args.action == "stage":
        stage(json.loads(args.site.read_text(encoding="utf-8")), args.units, args.output)
    elif args.action == "check":
        check()
    elif args.action == "runtime":
        runtime()
    else:
        refresh(json.loads((SITE / "routes.json").read_text(encoding="utf-8")), HOSTS, pid=args.pid)


if __name__ == "__main__":
    main()
