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

from ..reference_input_plan import LEGACY_SUITE_CAMERA_POLICY, SUITE_CAMERA_POLICY, digest
from ..suite_evidence import local_regions

LEGACY_VIEWS = "suite_appearance_views_v1"
LOCAL_DETAILS = "suite_local_details_v2"


def _mapping(value):
    return value if isinstance(value, dict) else {}


def use_appearance_views(plan, md):
    if (plan.get("selection_policy") not in (SUITE_CAMERA_POLICY, LEGACY_SUITE_CAMERA_POLICY)
            or not isinstance(md, dict)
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


def representation(plan):
    return LOCAL_DETAILS if plan["selection_policy"] == SUITE_CAMERA_POLICY else LEGACY_VIEWS


def planned_regions(md):
    brain = _mapping(md.get("llm_brain"))
    return _mapping(brain.get("image_set_plan")).get("continuity_regions")


def _legacy_sheet(src):
    """Preserve v1 bytes for an already frozen request."""
    from PIL import Image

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
    return sheet


def _detail_sheet(src, regions):
    """Center each source detail independently, without its original stage.

    Without reliable hints keep every edge and bridge the shared seam.
    Separate the corner pieces so they don't recreate the original layout.
    """
    from PIL import Image

    w, h = src.size
    rects = []
    for box in regions:
        rect = tuple(round(v * (w if i % 2 == 0 else h) / 1000) for i, v in enumerate(box))
        if rect not in rects:
            rects.append(rect)
    if len(rects) < 2 or any(min(r - l, b - t) < 2 for l, t, r, b in rects):
        dx, dy = w * 9 // 16, h * 9 // 16
        cx, cy = (w - dx) // 2, (h - dy) // 2
        rects = [(x, y, x + dx, y + dy) for x, y in (
            (cx, cy), (0, 0), (w - dx, h - dy), (0, h - dy), (w - dx, 0)
        )]
    pieces = []
    for rect in rects:
        piece = src.crop(rect)
        piece.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        pieces.append(piece)
    cw = max(piece.width for piece in pieces)
    ch = max(piece.height for piece in pieces)
    gap = max(8, min(cw, ch) // 12)
    columns = 2
    if len(pieces) == 2 and cw > ch:
        columns = 1
    elif len(pieces) == 5 and ch > cw:
        columns = 3
    rows = (len(pieces) + columns - 1) // columns
    sheet = Image.new(src.mode, (columns * (cw + gap) + gap, rows * (ch + gap) + gap), (128, 128, 128))
    for index, piece in enumerate(pieces):
        x = gap + (index % columns) * (cw + gap) + (cw - piece.width) // 2
        y = gap + (index // columns) * (ch + gap) + (ch - piece.height) // 2
        sheet.paste(piece, (x, y))
    return sheet


def appearance_views(plan, *, regions=None, read_only=False) -> Path | bytes | None:
    """Build one physical input from a single validated continuity source."""
    from PIL import Image, ImageOps

    anchor = plan["continuity_anchor"]
    source = Path(anchor["reference"]["file_path"])
    kind = representation(plan)
    regions = local_regions(regions) if kind == LOCAL_DETAILS else []
    try:
        if not read_only:
            from app.config import settings
            stat = source.stat()
            binding = [kind, plan["project_id"], anchor["binding_id"], str(source),
                       anchor["reference"].get("content_sha256"), stat.st_size, stat.st_mtime_ns]
            key = digest(binding + [regions] if kind == LOCAL_DETAILS else binding)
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
        sheet = _detail_sheet(src, regions) if kind == LOCAL_DETAILS else _legacy_sheet(src)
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
