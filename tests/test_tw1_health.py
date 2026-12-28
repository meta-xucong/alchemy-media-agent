"""Routing decisions run offline, including the write guard for legacy DNS."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

HERE = Path(__file__).resolve().parents[1] / "ops/vps-release/public-https/tw1"
spec = importlib.util.spec_from_file_location("tw1_health", HERE / "health.py")
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)
PAIR = ["192.0.2.1", "192.0.2.2"]


def feed(a, b, n=3, end=1000, step=15):
    return {"ips": PAIR, "samples": [[end - step * i, a, b] for i in reversed(range(n))]}


def decide(*sources):
    return health.choose(sources, PAIR, now=1000)


def test_independent_observers_and_sustained_recovery():
    down, up, both = feed(False, True), feed(True, True), feed(False, False)
    assert decide(down, down, both) == PAIR[1]
    assert decide(up, up, down) is None
    assert decide(down, up, both) is None
    assert decide(both, both, both) is None
    assert decide(down, feed(False, True, 2), {}) is None
    green = feed(True, True, 21)
    assert decide(green, green, {}) == PAIR[0]
    assert decide(green, feed(True, True, 20), {}) is None
    assert decide(feed(True, False), feed(True, False), both) == PAIR[0]
    flapping = feed(True, True, 21)
    flapping["samples"][-3][1] = False
    assert decide(flapping, green, {}) is None


@pytest.mark.parametrize("invalid", [
    feed(False, True, end=950), feed(False, True, step=0), feed(False, True, step=80),
    feed(False, True, end=1100), feed("false", "true"), dict(feed(False, True), ips=PAIR[::-1]),
    None, {}, {"ips": PAIR, "samples": [1, 2, 3]},
])
def test_stale_malformed_or_reused_observation_does_not_vote(invalid):
    assert decide(feed(False, True), invalid, {}) is None


def test_dns_guard_is_single_origin_and_no_write_by_default(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append((a, k)))
    for name in ["a", "b", "c"]:
        (tmp_path / name).write_text(json.dumps(feed(False, True)), encoding="utf-8")
    monkeypatch.setattr(health.time, "time", lambda: 1000)
    args = ["select", *PAIR, *[str(tmp_path / n) for n in "abc"]]
    health.main(args)
    assert calls == []
    with pytest.raises(SystemExit):
        health.main(["select", *PAIR, *[str(tmp_path / "a")] * 3])
    change = health.update_script("192.0.2.9", PAIR[0], PAIR[1])
    assert "prereq yxrrset alchemy.aiself.vip. IN A 192.0.2.1" in change
    assert "update delete alchemy.aiself.vip. IN A 192.0.2.1" in change
    assert "update add alchemy.aiself.vip. 60 IN A 192.0.2.2" in change
    assert "AAAA" not in change and change.count("send") == 1
    with pytest.raises(ValueError):
        health.update_script("192.0.2.9\nsend", PAIR[0], PAIR[1])


def test_no_public_listener_or_shared_protocol_changes():
    entry = (HERE / "sni.map").read_text(encoding="utf-8").strip()
    assert entry == "alchemy.aiself.vip 127.0.0.1:19443;"
    config = (HERE / "stream.conf.in").read_text(encoding="utf-8")
    assert config.count("listen ") == 1 and "listen 127.0.0.1:19443;" in config
    assert "proxy_protocol" not in config and "ssl_certificate" not in config
    assert "proxy_next_upstream_tries 2;" in config
    assert "proxy_next_upstream_timeout 5s;" in config
    assert config.count("ORIGIN_IPV4:443") == 2


def test_dns_writer_only_after_quorum_on_expected_single_record(tmp_path, monkeypatch):
    calls = []
    current = PAIR[0]

    def run(cmd, **opts):
        calls.append((cmd[0], opts.get("input")))
        return subprocess.CompletedProcess(cmd, 0, stdout=current)

    monkeypatch.setattr(health.time, "time", lambda: 1000)
    monkeypatch.setattr(subprocess, "run", run)
    paths = [tmp_path / name for name in "abc"]
    args = ["select", *PAIR, *map(str, paths), "--server", "192.0.2.9", "--apply-key", "mock.key"]
    for p in paths[:2]:
        p.write_text(json.dumps(feed(False, True)), encoding="utf-8")
        health.main(args)
    assert [x[0] for x in calls] == ["dig", "nsupdate"]
    assert calls[-1][1] == health.update_script("192.0.2.9", *PAIR)
    current = PAIR[1]
    health.main(args)
    current = "\n".join(PAIR)
    with pytest.raises(SystemExit):
        health.main(args)
    assert [x[0] for x in calls].count("nsupdate") == 1
