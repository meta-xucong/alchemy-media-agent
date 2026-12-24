"""Physical appearance evidence for a single, automatic General suite anchor.

The frozen source is always checked first. Only a resolved, current-request
camera permits an alternate presentation. This never selects a new source,
chooses a shot, or changes an already signed renderer prompt.
"""
from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..reference_input_plan import SUITE_CAMERA_POLICY, digest

VIEWS = "suite_appearance_views_v1"


def _mapping(value):
    return value if isinstance(value, dict) else {}


def use_appearance_views(plan, md):
    if (plan.get("selection_policy") != SUITE_CAMERA_POLICY or not isinstance(md, dict)
            or md.get("template_id") != "general_template" or md.get("scenario_id") != "general_creative"
            or _mapping(md.get("variation_mode_binding")).get("effective_mode") != "delivery_suite"):
        return False
    profile = _mapping(_mapping(md.get("llm_brain")).get("visual_task_profile"))
    intent = _mapping(profile.get("reference_channel_ownership_intent"))
    package = _mapping(_mapping(md.get("visual_cluster")).get("resolved_reference_policy_package"))
    current = intent.get("current_request_owned_channels")
    inherited = intent.get("reference_owned_channels", [])
    policies = package.get("policies", [])
    channel = "camera_composition"
    return (intent.get("applicability") == "applicable" and intent.get("decision_owner") == "remote_brain"
            and isinstance(current, list) and channel in current
            and isinstance(inherited, list) and channel not in inherited
            and package.get("applies") is True
            and _mapping(package.get("effective_channel_owners")).get(channel) == "current_prompt"
            and isinstance(policies, list) and all(
                isinstance(p, dict) and isinstance(p.get("explicit_user_locks", []), list)
                and channel not in p.get("explicit_user_locks", []) for p in policies))


def appearance_views(plan, *, read_only=False) -> Path | bytes | None:
    """Two overlapping views preserve edges and share the central half.

    No subject detection, mirroring, text, or scene-specific crops. The
    provider receives one continuous source's evidence in one input slot.
    """
    from PIL import Image, ImageOps

    anchor = plan["continuity_anchor"]
    source = Path(anchor["reference"]["file_path"])
    try:
        if not read_only:
            from app.config import settings
            stat = source.stat()
            key = digest([VIEWS, plan["project_id"], anchor["binding_id"], str(source),
                          anchor["reference"].get("content_sha256"), stat.st_size, stat.st_mtime_ns])
            cache = settings.media_storage_root / "provider_reference_cache"
            target = cache / f"suite-{key}.png"
            if target.is_file() and not target.is_symlink():
                try:
                    with Image.open(target) as existing:
                        existing.verify()
                    return target
                except (OSError, ValueError, SyntaxError):
                    pass  # Rebuild a truncated cache entry from the admitted source.
        with Image.open(source) as image:
            w, h = image.size
            if min(w, h) < 64 or w * h > 12_000_000:
                return None
            src = ImageOps.exif_transpose(image).convert("RGBA" if "A" in image.getbands() else "RGB")
        w, h = src.size
        vertical = h >= w
        span = max(w, h) * 3 // 4
        gap = max(8, min(w, h) // 32)
        size = (2*w + gap, span) if vertical else (span, 2*h + gap)
        sheet = Image.new(src.mode, size, (128, 128, 128))
        for index in (0, 1):
            if vertical:
                offset = index * (h - span)
                sheet.paste(src.crop((0, offset, w, offset + span)), (index * (w + gap), 0))
            else:
                offset = index * (w - span)
                sheet.paste(src.crop((offset, 0, offset + span, h)), (0, index * (h + gap)))
        if read_only:
            with BytesIO() as stream:
                sheet.save(stream, format="PNG", compress_level=2)
                return stream.getvalue()
        cache.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=cache, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            sheet.save(path, format="PNG", compress_level=2)
            os.replace(path, target)
        finally:
            path.unlink(missing_ok=True)
        return target
    except (ImportError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        # Optional evidence must never cost the user the required original.
        return None
