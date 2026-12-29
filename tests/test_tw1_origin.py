"""Read-only checks for the Debian origin and both release paths."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TW = ROOT / "ops/vps-release/public-https/tw1"
CONF = ROOT / "alchemy-media-agent.nginx.conf"
ACTIVATE = (ROOT / ".github/workflows/guarded-vps-activate.yml").read_text(encoding="utf-8")
ALIEN = "if ($tw1_alien) { return 421; }"
BRIDGE = """server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    if ($tw1_alien) { return 421; }
    server_name bridge.aiself.vip;
    location / { return 200; }
}
"""


def test_release_protects_all_reloads_before_admitting_traffic():
    candidate = CONF.read_text(encoding="utf-8")
    assert ALIEN in candidate
    assert candidate.count("proxy_set_header X-Forwarded-For $alchemy_forward_chain;") == 1
    assert "$proxy_add_x_forwarded_for" not in candidate
    preflight = (ROOT / ".github/workflows/guarded-vps-preflight.yml").read_text(encoding="utf-8")
    assert preflight.index("tw1/origin.py") < preflight.index("GUARDED_PREFLIGHT_RESULT=pass")
    assert ACTIVATE.index("stop_pre tw1_origin_policy_invalid") < ACTIVATE.index("maintenance_active=1")
    assert ACTIVATE.index("stop_pre tw1_origin_install_invalid") < ACTIVATE.index("stop_pre maintenance_nginx_reload_failed")
    for line_no, line in enumerate(ACTIVATE.splitlines()):
        if 'rm -f "$maintenance_flag"' in line:
            assert "verify_origin" in "\n".join(ACTIVATE.splitlines()[line_no-3:line_no+1])
    emergency = ACTIVATE.split("keep_closed() {")[1].split("rollback() {")[0]
    assert "verify_origin" in emergency


@pytest.fixture
def policy():
    spec = importlib.util.spec_from_file_location("origin", TW / "origin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fail_closed_on_incomplete_or_shadowed_policy(policy):
    candidate = CONF.read_text(encoding="utf-8")
    maps = (TW / "origin-maps.conf").read_text(encoding="utf-8")
    dump = (f"# configuration file /etc/nginx/conf.d/alchemy-tw1-origin.conf:\n{maps}\n"
            f"# configuration file /etc/nginx/sites-enabled/alchemy-media-agent:\n{candidate}\n"
            f"# configuration file /etc/nginx/sites-enabled/render-bridge-vps:\n{BRIDGE}\n")
    policy.verify(dump, maps, candidate)
    # The first location / belongs to plain HTTP, not the application proxy.
    policy.verify(dump.replace("location / {", "location / { proxy_set_header Connection ''; ", 1), maps, candidate)
    for changed in [
        dump.replace("140.235.39.200", "192.0.2.1"),
        dump.replace("1 $remote_addr;", "1 $proxy_add_x_forwarded_for;"),
        dump.replace(BRIDGE, BRIDGE.replace(ALIEN, "# " + ALIEN)),
        dump.replace(BRIDGE, BRIDGE.replace(ALIEN, "").replace("location / {", "location / { " + ALIEN)),
        dump.replace(BRIDGE, ""),
        dump.replace(ALIEN, "", 1),
        dump.replace("$alchemy_forward_chain;", "$proxy_add_x_forwarded_for;"),
        dump.replace("location ^~ /api/v2/ {", "location ^~ /api/v2/ { proxy_set_header Connection ''; "),
        dump.replace("/sites-enabled/", "/unused/"),
    ]:
        assert changed != dump
        with pytest.raises(ValueError):
            policy.verify(changed, maps, candidate)
    for broken in [candidate.replace(ALIEN, ""), candidate.replace("X-Real-IP", "X-Unused")]:
        with pytest.raises(ValueError):
            policy.verify(dump, maps, broken)
