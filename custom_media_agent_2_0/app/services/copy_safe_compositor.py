"""Optional deterministic V2 text overlay for information-dense artifacts."""

from __future__ import annotations

import io
from itertools import accumulate
from pathlib import Path
from typing import Any


# The first pair comes from the Noto CJK packages used on the release host.
# Index 2 is Simplified Chinese in the Noto CJK collections.
_FONT_DIRS = (Path("/usr/local/share/fonts/alchemy-v2"), Path("/usr/share/fonts/opentype/noto"), Path("C:/Windows/Fonts"))
_FONTS = {
    "sans": (("NotoSansCJK-Regular.ttc", 2), ("NotoSansSC-VF.ttf", 0), ("msyh.ttc", 0)),
    "serif": (("NotoSerifCJK-Regular.ttc", 2), ("NotoSerifSC-VF.ttf", 0), ("simsun.ttc", 0)),
}
_INK_HEIGHT = {"title": (0.024, 0.042), "subtitle": (0.017, 0.026), "footer": (0.017, 0.024)}
_FONT_WEIGHT = {"title": 500, "subtitle": 400, "footer": 400}


def typography_fonts_ready() -> bool:
    return all(_font(family) is not None for family in _FONTS)


def _font(family: str):
    from PIL import ImageFont

    for filename, index in _FONTS.get(family, ()):
        for directory in _FONT_DIRS:
            path = directory / filename
            if path.is_file():
                try:
                    return ImageFont.truetype(str(path), size=32, index=index)
                except OSError:
                    continue
    return None


def _luminance(rgb: tuple[int, int, int]) -> float:
    linear = [c / 3294.6 if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _set_role_weight(font, role: str) -> None:
    try:
        axes = font.get_variation_axes()
    except OSError:
        return  # A static Regular face already has its role's base weight.
    values = [min(axis["maximum"], max(axis["minimum"], _FONT_WEIGHT[role]))
              if axis["name"] == b"Weight" else axis["default"] for axis in axes]
    if values:
        font.set_variation_by_axes(values)


def _panel_ink(panel, palette: list[str]) -> tuple[str | None, str | None]:
    from PIL import ImageColor, ImageStat

    stats = ImageStat.Stat(panel.convert("RGB"))
    medians = tuple(stats.median)
    area = panel.width * panel.height
    dark, light = [], []
    for channel, center in enumerate(medians):
        histogram = stats.h[channel * 256:(channel + 1) * 256]
        outside = sum(count for tone, count in enumerate(histogram) if abs(tone - center) > 28)
        if outside > area * 0.008:
            return None, "text_area_not_clear"
        bins = list(accumulate(histogram))
        dark.append(next(tone for tone, count in enumerate(bins) if count > area * 0.004))
        light.append(next(tone for tone, count in enumerate(bins) if count >= area * 0.996))
    low = _luminance(tuple(dark))
    high = _luminance(tuple(light))
    for ink in palette:
        tone = _luminance(ImageColor.getrgb(ink))
        if (low + 0.05) / (tone + 0.05) >= 4.5 or (tone + 0.05) / (high + 0.05) >= 4.5:
            return ink, None
    return None, "insufficient_text_contrast"


def _fit_slot(draw, text: str, font, role: str, panel: tuple[int, int, int, int], canvas_height: int):
    left, top, right, bottom = panel
    min_height, max_height = (round(fraction * canvas_height) for fraction in _INK_HEIGHT[role])
    max_width = (right - left) * 0.91
    max_height = min(max_height, round((bottom - top) * 0.82))
    if min_height > max_height:
        return None
    missing = bytes(font.getmask("\u0378"))
    if any(not char.isspace() and bytes(font.getmask(char)) == missing for char in set(text)):
        return None
    low, high = 8, max_height * 3
    best = None
    while low <= high:
        trial = (low + high) // 2
        trial_font = font.font_variant(size=trial)
        _set_role_weight(trial_font, role)
        box = draw.textbbox((0, 0), text, font=trial_font)
        width, height = box[2] - box[0], box[3] - box[1]
        if width <= max_width and height <= max_height:
            best = (trial_font, box) if height >= min_height else best
            low = trial + 1
        else:
            high = trial - 1
    return best


def compose_planned_typography(content: bytes, *, layout: dict, output_format: str) -> tuple[bytes, dict]:
    """Render all approved slots or return the unmodified provider canvas."""
    from PIL import Image, ImageDraw

    def pending(reason: str, role: str | None = None) -> tuple[bytes, dict]:
        return content, {"state": "pending_confirmation", "reason": reason, "role": role}

    try:
        with Image.open(io.BytesIO(content)) as source:
            image = source.convert("RGBA")
        draw = ImageDraw.Draw(image)
        width, height = image.size
        placements = []
        for slot in layout["slots"]:
            role, text = slot["role"], slot["text"]
            x, y, w, h = slot["box"]
            panel = (round(x * width), round(y * height), round((x + w) * width), round((y + h) * height))
            left, top, right, bottom = panel
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                return pending("invalid_text_area", role)
            ink, reason = _panel_ink(image.crop(panel), slot["ink"])
            if ink is None:
                return pending(reason or "text_area_not_clear", role)
            font = _font(slot["family"])
            if font is None:
                return pending("font_unavailable", role)
            fit = _fit_slot(draw, text, font, role, panel, height)
            if fit is None:
                return pending("copy_does_not_fit_or_missing_glyph", role)
            fitted_font, box = fit
            text_width, text_height = box[2] - box[0], box[3] - box[1]
            inset = (right - left - text_width) / 2 if slot["align"] == "center" else (right - left) * 0.045
            position = (round(left + inset - box[0]), round((top + bottom - text_height) / 2 - box[1]))
            bounds = draw.textbbox(position, text, font=fitted_font)
            if not (left <= bounds[0] < bounds[2] <= right and top <= bounds[1] < bounds[3] <= bottom):
                return pending("copy_does_not_fit_or_missing_glyph", role)
            placements.append((role, text, position, fitted_font, ink, bounds))

        for _, text, position, font, ink, _ in placements:
            draw.text(position, text, font=font, fill=ink)
        out = io.BytesIO()
        fmt = {"jpg": "JPEG", "jpeg": "JPEG"}.get(output_format.lower(), output_format.upper())
        if fmt == "JPEG":
            image.convert("RGB").save(out, format=fmt, quality=95)
        else:
            image.save(out, format=fmt)
        receipt = {"state": "composed", "blocks": [
            {"role": role, "bounds": list(bounds)} for role, _, _, _, _, bounds in placements
        ]}
        return out.getvalue(), receipt
    except (OSError, ValueError, TypeError, KeyError):
        return pending("typography_render_failed")


def apply_deterministic_text_overlay(
    content: bytes,
    *,
    delivery_contract: dict[str, Any] | None,
    output_format: str,
) -> tuple[bytes, dict[str, Any]]:
    """Overlay only explicit, pre-approved V2 text slots.

    The creative pipeline must supply concrete slot geometry and an explicit
    font path.  This function intentionally refuses to guess a location or
    font, because guessing would reintroduce the same text-fidelity problem it
    exists to prevent.
    """

    contract = delivery_contract if isinstance(delivery_contract, dict) else {}
    overlay = contract.get("deterministic_text_overlay") if isinstance(contract.get("deterministic_text_overlay"), dict) else {}
    items = [item for item in overlay.get("items", []) if isinstance(item, dict)]
    if not items:
        return content, {"applied": False, "reason": "no_explicit_overlay_slots", "verified_field_ids": []}
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ModuleNotFoundError:
        return content, {"applied": False, "reason": "pillow_unavailable", "verified_field_ids": []}

    try:
        with Image.open(io.BytesIO(content)) as source:
            image = source.convert("RGBA")
        draw = ImageDraw.Draw(image)
        verified: list[str] = []
        for item in items:
            text = str(item.get("text") or "").strip()
            field_id = str(item.get("field_id") or "").strip()
            box = item.get("box")
            font_path = Path(str(item.get("font_path") or ""))
            if not text or not field_id or not isinstance(box, list) or len(box) != 4 or not font_path.is_file():
                return content, {"applied": False, "reason": "overlay_slot_invalid", "verified_field_ids": verified}
            x, y, width, height = [int(value) for value in box]
            if width <= 0 or height <= 0:
                return content, {"applied": False, "reason": "overlay_box_invalid", "verified_field_ids": verified}
            size = max(8, min(int(item.get("font_size") or height), height))
            font = ImageFont.truetype(str(font_path), size=size)
            color = item.get("color") or "#111111"
            draw.multiline_text((x, y), text, fill=color, font=font, spacing=max(1, size // 6))
            verified.append(field_id)
        target = io.BytesIO()
        fmt = "JPEG" if output_format.lower() in {"jpg", "jpeg"} else output_format.upper()
        if fmt == "JPEG":
            image.convert("RGB").save(target, format=fmt, quality=95)
        else:
            image.save(target, format=fmt)
        return target.getvalue(), {"applied": True, "reason": None, "verified_field_ids": verified}
    except (OSError, ValueError, TypeError):
        return content, {"applied": False, "reason": "overlay_render_failed", "verified_field_ids": []}
