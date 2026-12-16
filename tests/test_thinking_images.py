"""Offline transport regression. Never invoke an image provider."""
import asyncio
import base64
import hashlib
from io import BytesIO
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from app.config import settings
from app.services import alchemy_lab_llm as lab


def png(image, **options):
    buffer = BytesIO()
    image.save(buffer, format="PNG", **options)
    return buffer.getvalue()


def test_large_photo_and_multi_image_budget():
    from render_bridge_primary.thinking_images import prepare_image

    original = png(Image.effect_noise((2508, 1254), 90).convert("RGB"))
    digest = hashlib.sha256(original).digest()
    for count in (1, 8):
        image = prepare_image(original, count=count)
        assert len(image.encoded) <= 512 * 1024
        assert count * len(image.encoded) <= 2 * 1024 * 1024
        assert image.encoded not in repr(image)
        with Image.open(BytesIO(base64.b64decode(image.encoded))) as photo:
            assert Image.MIME[photo.format] == image.mime
            assert photo.width <= 2048
            assert photo.width / photo.height == pytest.approx(2, abs=.01)
    assert hashlib.sha256(original).digest() == digest


def test_orientation_transparency_and_small_input():
    from render_bridge_primary.thinking_images import prepare_image

    small = png(Image.new("RGB", (30, 18), "navy"))
    assert prepare_image(small).data_url == "data:image/png;base64," + base64.b64encode(small).decode()
    exif = Image.Exif()
    exif[274] = 6
    image = Image.new("RGBA", (2400, 1200), (255, 255, 255, 0))
    image.paste((10, 30, 180, 255), (0, 0, 1200, 1200))
    prepared = prepare_image(png(image, exif=exif))
    with Image.open(BytesIO(base64.b64decode(prepared.encoded))) as result:
        assert result.height == result.width * 2 <= 2048
        assert result.convert("RGBA").getpixel((10, 10))[3] == 255
        assert result.convert("RGBA").getpixel((10, result.height - 10))[3] == 0
        assert result.getexif().get(274, 1) == 1
    with pytest.raises(ValueError):
        prepare_image(b"invalid" * 100000)


def test_lab_prepares_once_for_all_models_and_render_keeps_original(monkeypatch, tmp_path):
    for key, value in dict(llm_gateway_base_url="https://gateway.invalid/v1", llm_gateway_api_key="offline",
                           lab_vision_enabled=True, lab_llm_enabled=True).items():
        monkeypatch.setattr(settings, key, value)
    paths = [tmp_path / f"{n}.png" for n in range(2)]
    originals = [png(Image.new("RGB", (1300, 800), color), compress_level=0) for color in ("red", "blue")]
    for path, data in zip(paths, originals):
        path.write_bytes(data)
    calls = []

    async def ask(**kwargs):
        calls.append(kwargs)
        if len(calls) < 3:
            raise TimeoutError()
        return {"ok": True}

    monkeypatch.setattr(lab, "_ask_provider_for_json", ask)
    result, receipt = asyncio.run(lab.plan_lab_json(system_prompt="read", user_payload={}, image_paths=paths))
    assert result["ok"] and len(receipt["model_attempts"]) == 3
    images = calls[0]["images"]
    assert len(images) == 2 and all(call["images"] is images for call in calls)
    assert all(len(item.encoded) < 512 * 1024 for item in images)
    assert images[0].encoded != images[1].encoded
    assert [path.read_bytes() for path in paths] == originals
    assert 30 < calls[0]["timeout_seconds"] <= 40
    assert 50 < calls[1]["timeout_seconds"] <= 60
    paths[1].write_bytes(b"not an image")
    with pytest.raises(lab.LabLLMError, match="input preparation"):
        asyncio.run(lab.plan_lab_json(system_prompt="read", user_payload={}, image_paths=paths))
    assert len(calls) == 3


def test_lab_reference_limit_precedes_io_and_thinking(monkeypatch, tmp_path):
    from app.services.alchemy_lab_uploads import MAX_LAB_REFERENCE_ASSET_COUNT

    for key, value in dict(llm_gateway_base_url="https://gateway.invalid/v1", llm_gateway_api_key="offline",
                           lab_vision_enabled=True, lab_llm_enabled=True).items():
        monkeypatch.setattr(settings, key, value)
    paths = [tmp_path / f"{i}.png" for i in range(MAX_LAB_REFERENCE_ASSET_COUNT + 1)]
    monkeypatch.setattr(lab, "_prepare_images", lambda *args: pytest.fail("oversized request read images"))
    with pytest.raises(lab.LabLLMError, match="reference limit"):
        asyncio.run(lab.plan_lab_json(system_prompt="read", user_payload={}, image_paths=paths))


def test_no_webp_encoder_keeps_alpha_and_bounds_opaque_photos(monkeypatch):
    from render_bridge_primary import thinking_images

    monkeypatch.setattr(thinking_images.features, "check", lambda _: False)
    for mode, mime in (("RGBA", "image/png"), ("RGB", "image/jpeg")):
        source = png(Image.new(mode, (2304, 1152)), compress_level=0)
        preview = thinking_images.prepare_image(source)
        assert preview.mime == mime
        assert len(preview.encoded) <= thinking_images.MAX_IMAGE_BASE64
        with Image.open(BytesIO(base64.b64decode(preview.encoded))) as image:
            assert image.mode == mode and image.size == (2048, 1024)


@pytest.mark.parametrize("product", ["v1", "lab"])
def test_reference_at_generation_boundary_remains_full_original(product, tmp_path):
    from app.schemas import ImageGenerationRequest, ImagePromptPlan
    from app.services import asset_planning, primary_image_transport, work_intensity
    from render_bridge_primary.codex_adapter import CODEX_ADAPTER_VERSION

    path = tmp_path / "source.png"
    original = png(Image.new("RGB", (2400, 1200), "teal"), compress_level=0)
    path.write_bytes(original)
    plan = ImagePromptPlan(main_subject="test")
    assets = {
        "assets": [{"asset_id": "test", "storage_path": str(path), "provider_input_mode": "reference_image",
                    "provider_input_required": True, "vision_profile": {"summary": "teal"}}],
        "provider_input_plan": {"requires_image_reference": True, "reference_image_count": 1},
    }
    if product == "lab":
        preview, = lab._prepare_images([path])
        assert len(preview.encoded) < len(original)
    else:
        context = asset_planning.asset_context_for_prompt_planner(assets)
        payload = work_intensity._planner_user_payload(plan, "test", "standard", {"direction": "test"}, context)
        assert payload["asset_context"]["assets"][0]["vision_profile"]["summary"] == "teal"
        assert "storage_path" not in json.dumps(payload) and "base64" not in json.dumps(payload)
    job = SimpleNamespace(id="offline", idempotency_key=product + ":test",
                          raw_response_summary={primary_image_transport.KEY: {"adapter_version": CODEX_ADAPTER_VERSION}})
    request = ImageGenerationRequest(prompt_plan=plan, asset_plan=assets, veyra_user_id=1)
    unit = primary_image_transport.primary_request(job, request, 0)
    assert unit.product == product and [ref.content for ref in unit.references] == [original]
