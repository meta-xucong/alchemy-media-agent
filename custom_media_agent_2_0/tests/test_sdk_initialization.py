from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.agents import runtime


def test_cold_import_and_worker_construction_do_not_load_optional_tools():
    # Probe a fresh interpreter, including the path used by systemd.
    result = subprocess.run([sys.executable, "-B", "-c", """
import sys
assert 'agents' not in sys.modules
class ObserveSDK:
    attempts = 0
    def find_spec(self, fullname, path, target=None):
        if fullname == "agents":
            self.attempts += 1
probe = ObserveSDK()
sys.meta_path.insert(0, probe)
import app.main
from app.agents.runtime import CreativeManagerRuntime
worker = CreativeManagerRuntime()
assert 'agents' not in sys.modules
assert not any(k.startswith("agents.") for k in sys.modules)
assert probe.attempts == 0
app.main.creative_manager.refresh_runtime_config()
assert probe.attempts == 1
from app.agents import AGENTS_SDK_AVAILABLE
from app.agents.runtime import AGENTS_SDK_AVAILABLE as legacy
assert app.main.health().agents_sdk_available is AGENTS_SDK_AVAILABLE is legacy
assert bool(worker._sdk_agent) == legacy
"""], capture_output=True, text=True, timeout=100)
    assert result.returncode == 0, result.stderr[-600:]


@pytest.mark.parametrize("available", [False, True])
def test_sdk_is_initialized_once_and_refresh_is_explicit(monkeypatch, available):
    calls = []

    def agent(**settings):
        calls.append(settings["model"])
        return SimpleNamespace(**settings)

    def tool(fn):
        return SimpleNamespace(name=fn.__name__)

    monkeypatch.setattr(runtime, "_load_sdk", lambda: (agent, tool) if available else (None, None))
    manager = runtime.CreativeManagerRuntime()
    assert calls == []
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: manager._sdk_agent, range(10)))
    assert all(item is results[0] for item in results)
    assert manager.sdk_available is available
    assert len(calls) == int(available)
    if available:
        assert {tool.name for tool in results[0].tools} >= {"case_detail", "case_strategist_search", "prompt_safety_check"}
    manager.refresh_runtime_config()
    assert len(calls) == 2 * int(available)
    assert bool(manager._sdk_tools) == available
