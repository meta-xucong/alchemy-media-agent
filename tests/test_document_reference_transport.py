"""Offline request assembly. No provider SDK call or queue write."""
import asyncio
from types import SimpleNamespace

import pytest

from app.providers import gemini_image, openai_image
from app.providers.base import ProviderCapabilityMismatchError
from app.schemas import ImageGenerationRequest
from app.services import primary_image_transport as primary
from app.services.prompting import build_prompt_plan
from app.storage import media_store
from render_bridge_primary.codex_adapter import CODEX_ADAPTER_VERSION


def request(ids):
    return ImageGenerationRequest(
        asset_ids=ids, prompt_plan=build_prompt_plan(prompt="Reflow the uploaded price list", asset_ids=ids)
    )


@pytest.mark.parametrize("backend", ["openai", "gemini"])
def test_basic_api_keeps_primary_uploads(tmp_path, monkeypatch, backend):
    files = {}
    for key in ("a", "b"):
        files[key] = tmp_path / (key + ".png")
        files[key].write_bytes(key.encode())
    monkeypatch.setattr(media_store, "find_asset_file", files.get)
    job = SimpleNamespace(id="offline", session_id="fixture", idempotency_key="fixture",
                          raw_response_summary={primary.KEY: {"adapter_version": CODEX_ADAPTER_VERSION}})
    req = request(["b", "a"])
    assert [r.content for r in primary.primary_request(job, req, 0).references] == [b"b", b"a"]

    class StopBeforeTransport(Exception):
        pass

    if backend == "openai":
        provider = openai_image.OpenAIGPTImageProvider()
        monkeypatch.setattr(openai_image.settings, "openai_api_key", "offline")
        def probe(count):
            assert count == 2
            raise StopBeforeTransport
        monkeypatch.setattr(provider, "_assert_reference_transport_supported", probe)
    else:
        provider = gemini_image.GeminiImageProvider()
        monkeypatch.setattr(gemini_image.settings, "gemini_image_generation_enabled", True)
        monkeypatch.setattr(gemini_image.settings, "gemini_image_api_key", "offline")
        async def probe(prompt, plan, paths, **kwargs):
            assert paths == [files["b"], files["a"]]
            raise StopBeforeTransport
        monkeypatch.setattr(provider, "_generate_one", probe)
    with pytest.raises(StopBeforeTransport):
        asyncio.run(provider.generate(req))
    with pytest.raises(ProviderCapabilityMismatchError):
        asyncio.run(provider.generate(request(["b", "missing"])))


def test_basic_never_silently_truncates_or_reinterprets_a_plan(tmp_path, monkeypatch):
    from app.services.asset_planning import request_reference_paths
    path = tmp_path / "input.png"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(media_store, "find_asset_file", lambda _: path)
    assert request_reference_paths(request([]), max_images=1) == []
    with pytest.raises(ProviderCapabilityMismatchError):
        request_reference_paths(request(["a", "b"]), max_images=1)
    planned = request(["a"])
    planned.asset_plan = {"assets": [{"asset_id": "a", "provider_input_mode": "postprocess_only"}]}
    assert request_reference_paths(planned, max_images=1) == []
