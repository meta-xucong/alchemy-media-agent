"""The release compiler is offline. Never query production or edit the host resolver."""
import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
DNS = ROOT / "ops/vps-release/dns-cache"


@pytest.fixture
def policy():
    spec = importlib.util.spec_from_file_location("site_policy", DNS / "policy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def site():
    return {
        "primary": "192.0.2.53",
        "account": {"host": "wallet.example.org", "addresses": ["192.0.2.21", "192.0.2.22"]},
        "render_bridge": {"host": "bridge.example.org", "addresses": ["127.0.0.1"]},
    }


def test_all_consumers_share_one_policy(policy, site):
    files = policy.compile_policy(site)
    resolver = files["resolv.conf"]
    assert resolver.splitlines() == [
        "nameserver 127.0.0.55", "nameserver 192.0.2.53",
        "nameserver 8.8.8.8", "options timeout:1 attempts:1",
    ]
    assert "server=192.0.2.53" in files["site.conf"]
    assert "IPAddressAllow=192.0.2.53" in files["resolver.service.conf"]
    assert "use-stale-cache=600" in files["site.conf"]
    expected = "/etc/alchemy/resolver/resolv.conf:/etc/resolv.conf"
    assert expected + ":ro" in (DNS / "site-compose.yml").read_text(encoding="utf-8")
    assert set(policy.V2_UNITS) == {
        "alchemy-v2-api", "alchemy-v2-worker", "alchemy-v2-sync-worker"}
    for name in policy.V2_UNITS:
        unit = ROOT / "custom_media_agent_2_0/deploy/systemd" / (name + ".service")
        assert "BindReadOnlyPaths=-" + expected in unit.read_text(encoding="utf-8").splitlines()
    assert set(policy.BRIDGE_UNITS) == {
        "alchemy-render-bridge-api", "alchemy-render-bridge-exact-node"}
    original = ("[Service]\nExecStart=/usr/bin/docker run --rm --network host "
                "--env-file /etc/alchemy/existing.env bridge:pinned\n")
    dropin = policy.bridge_override(original)
    mount = "--mount type=bind,src=/etc/alchemy/resolver/resolv.conf,dst=/etc/resolv.conf,readonly "
    assert mount in dropin
    assert original.splitlines()[-1] == dropin.replace(mount, "").splitlines()[-1]
    workflow = (ROOT / ".github/workflows/guarded-vps-activate.yml").read_text(encoding="utf-8")
    assert "site-compose.yml" in workflow and "policy.py" in workflow
    assert workflow.index('policy.py" check') < workflow.index('maintenance_backup/runtime-contract')
    assert workflow.index("v2_sync_worker_not_active") < workflow.index('policy.py" runtime')


def test_staged_profile_roundtrip_rejects_partial_install_and_drift(policy, site, tmp_path):
    units = tmp_path / "upstream"
    units.mkdir()
    for name in policy.BRIDGE_UNITS:
        (units / (name + ".service")).write_text(
            "[Service]\nExecStart=/usr/bin/docker run --network=host --read-only "
            f"--name {name} --env-file /etc/bridge.env bridge:r1\n", encoding="utf-8")
    root = tmp_path / "snapshot"
    policy.stage(site, units, root)
    assert not list((root / "etc/systemd/system").glob("alchemy-v2-*.service.d"))
    # The compiler generates DNS drop-ins. It never ships a server's base units.
    for unit in units.iterdir():
        base = root / "etc/systemd/system" / unit.name
        assert not base.exists()
        base.write_bytes(unit.read_bytes())
    policy.check(root)
    with pytest.raises(FileExistsError):
        policy.stage(site, units, root)
    base.write_bytes(base.read_bytes().replace(b"bridge:r1", b"bridge:r2"))
    with pytest.raises(ValueError, match="drift"):
        policy.check(root)
    base.write_bytes(unit.read_bytes())
    (root / "etc/alchemy/resolver/resolv.conf").write_bytes(b"nameserver 1.1.1.1\n")
    with pytest.raises(ValueError):
        policy.check(root)


@pytest.mark.parametrize("bad", [
    "8.8.8.8", "1.1.1.1", "127.0.0.55", "127.0.0.1", "0.0.0.0", "224.0.0.1",
    "foo", "192.0.2.53\nserver=10.0.0.1",
])
def test_primary_must_be_an_independent_literal(policy, site, bad):
    with pytest.raises(ValueError):
        policy.compile_policy(dict(site, primary=bad))


@pytest.mark.parametrize("bad", ["*.example.org", "https://user@evil.example", "x\nserver=1.2.3.4",
                                 "127.0.0.1", "a..b", "localhost", "foo.com:443"])
def test_routes_are_exact_hostnames_only(policy, site, bad):
    site["account"]["host"] = bad
    with pytest.raises(ValueError):
        policy.compile_policy(site)


@pytest.mark.parametrize("args", ["--network bridge", "--network host --dns 8.8.8.8",
                                  "--network host -v /a:/etc/resolv.conf", "--network none"])
def test_never_guess_docker_network_or_replace_resolver(policy, args):
    with pytest.raises(ValueError):
        policy.bridge_override(f"[Service]\nExecStart=/usr/bin/docker run {args} image")


def test_route_selection_failure_and_failback(policy, site, tmp_path):
    routes = json.loads(policy.compile_policy(site)["routes.json"])
    healthy = {"192.0.2.22", "127.0.0.1"}
    def verify(host, ip):
        return ip in healthy
    policy.refresh(routes, tmp_path, verify)
    dest = tmp_path / "verified"
    assert dest.read_text() == "192.0.2.22 wallet.example.org\n127.0.0.1 bridge.example.org\n"
    assert (tmp_path / "names").read_text().startswith(
        "server=/wallet.example.org/\nserver=/*.wallet.example.org/#\n")
    policy.refresh(routes, tmp_path, verify, pid=0)  # Unchanged probes must never signal.
    healthy.add("192.0.2.21")
    policy.refresh(routes, tmp_path, verify)
    assert dest.read_text().startswith("192.0.2.21 wallet.example.org\n")
    healthy.clear()
    policy.refresh(routes, tmp_path, verify)
    assert dest.read_text() == ""
    assert (tmp_path / "names").read_text() == ""


def test_runtime_requires_six_effective_bindings(policy, site, tmp_path, monkeypatch):
    files = policy.compile_policy(site)
    for name in ("resolv.conf", "routes.json"):
        (tmp_path / name).write_bytes(files[name].encode())
    monkeypatch.setattr(policy, "SITE", tmp_path)
    monkeypatch.setattr(policy, "check", lambda: None)
    commands = {}
    ns = tmp_path / "self/ns/net"
    ns.parent.mkdir(parents=True)
    ns.touch()
    names = ("alchemy-media-agent", *policy.V2_UNITS, *policy.BRIDGE_UNITS)
    for pid, name in enumerate(names, 101):
        proc = tmp_path / str(pid)
        (proc / "ns").mkdir(parents=True)
        (proc / "ns/net").hardlink_to(ns)
        (proc / "root/etc").mkdir(parents=True)
        (proc / "root/etc/resolv.conf").write_bytes(files["resolv.conf"].encode())
        (proc / "environ").write_bytes(b"VEYRA_SUB2API_BASE_URL=https://wallet.example.org\0"
                                       b"ALCHEMY_RENDER_BRIDGE_URL=https://bridge.example.org")
        commands[name + (".service" if name in policy.V2_UNITS else "")] = str(pid)
    monkeypatch.setattr(policy.subprocess, "check_output", lambda cmd, **kw: commands[cmd[-1]])
    policy.runtime(tmp_path)
    (tmp_path / "103/environ").write_bytes(b"ALCHEMY_RENDER_BRIDGE_URL=https://wrong.example.org")
    with pytest.raises(ValueError, match="render_bridge"):
        policy.runtime(tmp_path)
    (tmp_path / "103/environ").write_bytes((tmp_path / "101/environ").read_bytes())
    (tmp_path / "106/root/etc/resolv.conf").write_bytes(b"nameserver 8.8.8.8\n")
    with pytest.raises(ValueError, match="exact-node"):
        policy.runtime(tmp_path)
