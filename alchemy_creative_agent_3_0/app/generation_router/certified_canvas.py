"""V3's opt-in native canvas route. Never infer certification from API conformance."""
from __future__ import annotations

import base64
import binascii
import io
import json
import os

from PIL import Image

from app.providers.base import ProviderCapabilityMismatchError
from app.services.asset_planning import request_reference_paths

from render_bridge_primary.canvas import Canvas


def canvas_policy():
    try:
        value = json.loads(os.environ.get("ALCHEMY_V3_CERTIFIED_CANVAS") or "null")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def requires_native_canvas(unit, cert):
    ratios = cert.get("strict_ratios")
    return bool(unit.canvas and cert.get("mode") == "primary"
                and isinstance(ratios, list) and unit.canvas.ratio in ratios)


def certified_request(app_request, unit, provider, cert):
    """Return the frozen execution contract and actual provider request, or no route."""
    if not cert or unit.canvas is None or not provider:
        return None
    from app.config import settings

    try:
        mode = cert["mode"]
        if mode not in {"primary", "recovery"} or not settings.openai_api_key:
            return None
        if mode == "recovery" and not unit.unit_id.endswith(":0:0"):
            return None
        base = str(settings.openai_base_url or "https://api.openai.com/v1").strip().rstrip("/")
        model = provider._model()
        # Follow the real provider's generate/edit decision, not merely the
        # prompt's claimed operation or a declared count.
        reference_paths = request_reference_paths(
            app_request, max_images=max(1, provider.reference_image_capacity()) + 1,
        )
        plan = app_request.prompt_plan
        if (provider._identity_repair_canvas_path(plan) is not None
                or provider._identity_repair_mask_path(plan) is not None
                or len(reference_paths) != len(unit.references)):
            return None
        editing = bool(reference_paths)
        profile = provider._transport_profile(image_edit=editing)
        if (not base.startswith("https://") or cert["endpoint"] != base or cert["model"] != model
                or cert["profile"] != profile or profile != provider._STANDARD_TRANSPORT_PROFILE):
            return None
        sizes = cert["edit_sizes" if editing else "generation_sizes"]
        if not isinstance(sizes, list):
            return None
        if editing and (type(cert.get("max_references")) is not int
                        or len(unit.references) > min(cert["max_references"], provider.reference_image_capacity())):
            return None
        target = unit.canvas
        want = f"{target.width}x{target.height}"
        # Prefer exact native pixels. Otherwise convert only a certified,
        # exactly proportional raster, under the existing delivery contract.
        choices = [want, *sorted({v for v in sizes if isinstance(v, str)} - {want})]
        for size in choices:
            parsed = Canvas.parse(size)
            if (size not in sizes or not parsed or size != f"{parsed.width}x{parsed.height}"
                    or not target.matches(parsed.width, parsed.height)
                    or (target.exact and size != want and (
                        unit.hard_requirements.get("exact_dimensions")
                        or parsed.ratio != target.ratio
                        or target.width * target.height > 40_000_000
                    ))):
                continue
            native_plan = plan.model_copy(update={"size": size})
            try:
                kwargs = provider._image_kwargs(native_plan, image_edit=editing)
                if kwargs.get("size") != size:
                    continue
            except ProviderCapabilityMismatchError:
                continue
            return {
                "mode": mode, "endpoint": base, "model": model, "profile": profile,
                "operation": "edit" if editing else "generate", "size": size,
                "mime_type": "image/" + kwargs["output_format"],
            }, app_request.model_copy(update={"prompt_plan": native_plan})
    except (KeyError, TypeError, ValueError, AttributeError):
        # An invalid certificate is not a route.
        return None
    return None


def checked_output(output, canvas, wire_size, expected_mime):
    """Decode the bytes; upstream's declared dimensions are not evidence."""
    try:
        encoded = output["b64_json"]
        if not isinstance(encoded, str) or len(encoded) > 24 * 1024 * 1024:
            raise ValueError("image length")
        content = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(content)) as image:
            width, height = image.size
            mime = Image.MIME.get(image.format)
            if not mime or width * height > 40_000_000 or getattr(image, "n_frames", 1) != 1:
                raise ValueError("image shape")
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            image.load()
    except (KeyError, TypeError, ValueError, OSError, SyntaxError, binascii.Error, Image.DecompressionBombError):
        return None, None
    wire = Canvas.parse(wire_size)
    facts = {
        "aspect_ratio": canvas.ratio, "exact": canvas.exact,
        "native_width": width, "native_height": height,
        "target_width": wire.width, "target_height": wire.height,
    }
    if not canvas.matches(width, height) or wire_size != f"{width}x{height}":
        # This opt-in route promises that the upstream enforces the sent raster.
        return None, facts
    if mime != expected_mime:
        return None, None
    if canvas.exact and (width, height) != (canvas.width, canvas.height):
        try:
            content = canvas.deliver(content, width, height)
            with Image.open(io.BytesIO(content)) as image:
                if image.size != (canvas.width, canvas.height) or Image.MIME.get(image.format) != mime:
                    return None, None
                image.load()
            width, height = canvas.width, canvas.height
            facts.update(delivery_width=width, delivery_height=height, resized=True)
        except (ValueError, OSError, OverflowError, Image.DecompressionBombError):
            return None, None
    return {**output, "b64_json": base64.b64encode(content).decode("ascii"),
            "width": width, "height": height, "mime_type": mime, "format": mime.split("/", 1)[1]}, facts
