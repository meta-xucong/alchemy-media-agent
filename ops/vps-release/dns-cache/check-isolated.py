"""Offline Linux test. Run only under unshare -mn with private mounts (see README)."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import tempfile
from threading import Thread
import time
import policy


HERE = Path(__file__).resolve().parent


def answer(address, unavailable, seen):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((address, 53))

    def respond():
        while True:
            message, peer = sock.recvfrom(4096)
            end = message.index(b"\0", 12) + 5
            label = message[13:13 + message[12]].decode("ascii")
            seen[address, label] += 1
            if address in unavailable:
                continue
            ok = label != "absent"
            header = message[:2] + struct.pack("!HHHHH", 0x8180 if ok else 0x8183, 1, int(ok), 0, 0)
            result = header + message[12:end]
            if ok:
                ttl = 1 if label == "expire" else 60
                result += struct.pack("!HHHIH4s", 0xC00C, 1, 1, ttl, 4, socket.inet_aton("192.0.2.17"))
            sock.sendto(result, peer)

    Thread(target=respond, daemon=True).start()


def resolve(label, expected="192.0.2.17", family=socket.AF_INET):
    start = time.monotonic()
    result = socket.getaddrinfo(label + ".example.org.", 443, family, socket.SOCK_STREAM)
    assert {item[4][0] for item in result} == {expected}
    return round((time.monotonic() - start) * 1000, 2)


def tls_service(tmp, stack):
    """Real TLS and hostname verification on the private loopback network."""
    cert, key = str(tmp / "cert.pem"), str(tmp / "key.pem")
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                    "-keyout", key, "-out", cert, "-days", "1", "-subj", "/CN=account.example.org",
                    "-addext", "subjectAltName=DNS:account.example.org,DNS:bridge.account.example.org"],
                   check=True, stderr=subprocess.DEVNULL)
    os.environ["SSL_CERT_FILE"] = cert
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    names = []
    context.set_servername_callback(lambda _, host, __: names.append(host))
    server = stack.enter_context(socket.create_server(("127.0.0.2", 443)))

    def serve():
        while True:
            try:
                sock, _ = server.accept()
            except OSError:
                return
            try:
                with context.wrap_socket(sock, server_side=True):
                    pass
            except ssl.SSLError:
                pass
    Thread(target=serve, daemon=True).start()
    return names


def managed(tmp, stack, binary, seen, unavailable, upstreams):
    primary = "192.0.2.53"
    subprocess.run(["ip", "addr", "add", primary + "/32", "dev", "lo"], check=True)
    answer(primary, unavailable, seen)
    names = tls_service(tmp, stack)
    tmp.chmod(0o711)  # dnsmasq drops privileges when launched as root.
    hosts = tmp / "hosts"
    hosts.mkdir()
    assert not policy.verify_tls("wrong.example.org", "127.0.0.2")
    files = policy.compile_policy({
        "primary": primary,
        "account": {"host": "account.example.org", "addresses": ["127.0.0.3", "127.0.0.2"]},
        "render_bridge": {"host": "bridge.account.example.org", "addresses": ["127.0.0.2"]},
    })
    routes = json.loads(files["routes.json"])
    unavailable.update([primary, *upstreams])
    assert policy.refresh(routes, hosts)
    assert {"bridge.account.example.org", "account.example.org"}.issubset(names)
    config = tmp / "site.conf"
    config.write_text(files["site.conf"].replace("/etc/alchemy/dns-cache.conf", str(HERE / "dnsmasq.conf"))
                      .replace(str(policy.HOSTS), str(hosts)).replace("use-stale-cache=600", "use-stale-cache=3"),
                      encoding="ascii")
    check = "--conf-file=" + str(config)
    subprocess.run([binary, "--test", check], check=True)
    resolver = tmp / "managed-resolv.conf"
    resolver.write_text(files["resolv.conf"], encoding="ascii")
    subprocess.run(["mount", "--bind", str(resolver), "/etc/resolv.conf"], check=True)
    stack.callback(subprocess.run, ["umount", "/etc/resolv.conf"], check=True)
    daemon = subprocess.Popen([binary, "--keep-in-foreground", check])
    try:
        for _ in range(100):
            if daemon.poll() is not None:
                raise AssertionError("Site resolver exited")
            try:
                socket.create_connection(("127.0.0.55", 53), timeout=.15).close()
                break
            except OSError:
                time.sleep(.02)
        else:
            raise AssertionError("No site listener")
        for label in ("account", "bridge.account"):
            assert resolve(label, "127.0.0.2") < 500
            elapsed = resolve(label, "127.0.0.2", socket.AF_UNSPEC)
            assert elapsed < 500
            print(label, "A+AAAA (ms)", elapsed)
            assert not any(key[1] == label.partition(".")[0] for key in seen)
        print("Cold start, all upstreams down: both HTTPS names local, SNI and trust verified")
        unavailable.remove(primary)
        assert resolve("sibling.account") < 900
        assert seen[primary, "sibling"]
        assert resolve("provider") < 900
        assert seen[primary, "provider"]
        unavailable.clear()
        unavailable.add(primary)
        assert resolve("alternate") < 900
        unavailable.clear()
        # A normal timer tick cannot evict another product's warm result.
        time.sleep(.1)
        count = seen.copy()
        assert policy.refresh(routes, hosts, pid=daemon.pid)
        for _ in range(40):
            resolve("alternate")
        assert count == seen
        # The public result must be evicted when a verified route returns.
        assert not policy.refresh(routes, hosts, lambda *_: False, pid=daemon.pid)
        time.sleep(.25)
        resolve("account")
        assert policy.refresh(routes, hosts, pid=daemon.pid)
        time.sleep(.25)
        resolve("account", "127.0.0.2", socket.AF_UNSPEC)
        print("Provider-only, public-only, withdrawal and verified route restoration passed")
        resolve("expire")
        unavailable.update([primary, *upstreams])
        time.sleep(1.4)
        assert resolve("expire") < 900
        time.sleep(4.1)  # Account for whole-second TTL resolution.
        try:
            resolve("expire")
        except socket.gaierror as exc:
            assert exc.errno == socket.EAI_AGAIN
        else:
            raise AssertionError("Expired record served beyond bounded stale window")
        unavailable.clear()
        resolve("recover")
        print("Bounded stale cache, expiry and resolver recovery passed")
    finally:
        daemon.terminate()
        daemon.wait(timeout=5)
    unavailable.update(upstreams)
    assert resolve("daemondown") < 1500
    print("Resolver stopped: provider fallback passed")


def main(tmp, stack):
    if (socket.if_nameindex() != [(1, "lo")] or
            any(os.stat(f"/proc/self/ns/{ns}") == os.stat(f"/proc/1/ns/{ns}") for ns in ("net", "mnt"))):
        raise SystemExit("Requires a fresh private mount + network namespace with loopback only")
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    compose = (HERE / "compose.yml").read_text(encoding="utf-8")
    local, primary, backup = json.loads(compose.split("dns: ")[1].splitlines()[0])
    options = json.loads(compose.split("dns_opt: ")[1].splitlines()[0])
    seen, unavailable = Counter(), {primary}
    for address in (primary, backup):
        subprocess.run(["ip", "address", "add", address + "/32", "dev", "lo"], check=True)
        answer(address, unavailable, seen)

    def bind(nameservers, opts):
        # Never open the host's resolv.conf for writing.
        path = tmp / nameservers[0]
        path.write_text("".join(f"nameserver {ip}\n" for ip in nameservers)
                        + "options " + " ".join(opts) + "\n", encoding="utf-8")
        subprocess.run(["mount", "--bind", str(path), "/etc/resolv.conf"], check=True)
        stack.callback(subprocess.run, ["umount", "/etc/resolv.conf"], check=True)

    bind([primary, backup], ["attempts:1"])
    print("primary silent before (ms)", resolve("baseline"), flush=True)
    binary = os.getenv("DNSMASQ", "/usr/sbin/dnsmasq")
    cfg = "--conf-file=" + str(HERE / "dnsmasq.conf")
    subprocess.run([binary, "--test", cfg], check=True)
    daemon = subprocess.Popen([binary, "--keep-in-foreground", cfg])
    try:
        for _ in range(100):
            if daemon.poll() is not None:
                raise AssertionError("Resolver exited")
            try:
                socket.create_connection((local, 53), timeout=.15).close()
                break
            except OSError:
                time.sleep(.02)
        else:
            raise AssertionError("No local listener")
        bind([local, primary, backup], options)
        for label, broken in (("first", primary), ("second", backup)):
            unavailable.clear()
            unavailable.add(broken)
            ms = resolve(label)
            print(broken, "silent after (ms)", ms)
            assert ms < 900 and seen[primary, label] and seen[backup, label]
        unavailable.clear()
        resolve("cache")
        time.sleep(.1)
        count = seen.copy()
        print("40 warm lookups combined (ms)", round(sum(resolve("cache") for _ in range(40)), 2))
        assert count == seen
        resolve("expire")
        # Cache time uses integer seconds. Observe actual upstream refresh.
        for _ in range(12):
            time.sleep(.2)
            resolve("expire")
            if seen[primary, "expire"] >= 2 or seen[backup, "expire"] >= 2:
                break
        assert seen[primary, "expire"] >= 2 or seen[backup, "expire"] >= 2
        try:
            resolve("absent")
        except socket.gaierror as error:
            assert error.errno == socket.EAI_NONAME
        else:
            raise AssertionError("Missing name incorrectly resolved")
        unavailable.update([primary, backup])
        start = time.monotonic()
        try:
            resolve("both")
        except socket.gaierror as error:
            assert error.errno == socket.EAI_AGAIN
            elapsed = time.monotonic() - start
            print("both upstreams silent, failed closed (s)", round(elapsed, 2))
            assert elapsed < 4.5
        else:
            raise AssertionError("Unexpected result during outage")
    finally:
        daemon.terminate()
        daemon.wait(timeout=5)
    unavailable.clear()
    delay = resolve("direct")
    print("local daemon down, direct fallback (ms)", delay)
    assert delay < 1500
    managed(tmp, stack, binary, seen, unavailable, (primary, backup))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root, ExitStack() as stack:
        main(Path(root), stack)
