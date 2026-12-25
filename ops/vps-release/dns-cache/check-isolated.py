"""Offline Linux test. Run only under unshare -mn with private mounts (see README)."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
from threading import Thread
import time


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


def resolve(label):
    start = time.monotonic()
    result = socket.getaddrinfo(label + ".example.org.", 443, socket.AF_INET, socket.SOCK_STREAM)
    assert {item[4][0] for item in result} == {"192.0.2.17"}
    return round((time.monotonic() - start) * 1000, 2)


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
        time.sleep(1.2)
        resolve("expire")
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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root, ExitStack() as stack:
        main(Path(root), stack)
