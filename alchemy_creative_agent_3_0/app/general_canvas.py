"""Resolve General canvases before choosing a renderer.

A ratio owns the frame. Pixels additionally own the delivered dimensions.
The API transport may need a different resolution with the same ratio.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import re

try:
    from app.services.canvas_intent import resolve_canvas_intent
except ModuleNotFoundError as exc:
    if exc.name != "app":
        raise
    from src_skeleton.app.services.canvas_intent import resolve_canvas_intent


_BRAIN_ASPECT_RATIO_ALIASES = {
    "1:1": "1024x1024",
    "2:3": "1024x1536",
    "3:2": "1536x1024",
    "4:5": "1024x1280",
    "3:4": "1152x1536",
    "9:16": "1152x2048",
    "4:3": "1536x1152",
    "5:4": "1280x1024",
    "16:9": "2048x1152",
    "2.35:1": "3008x1280",
    "2.39:1": "3824x1600",
    "2.40:1": "1536x640",
}


def canonical_api_size(value: object) -> str | None:
    normalized = " ".join(str(value or "").strip().lower().split()).replace("×", "x")
    aliased = _BRAIN_ASPECT_RATIO_ALIASES.get(normalized)
    if aliased:
        return aliased
    compact = normalized.replace(" by ", "x").replace(" ", "")
    if compact.count("x") != 1:
        return None
    width_text, height_text = compact.split("x", 1)
    try:
        width = int(width_text)
        height = int(height_text)
    except (TypeError, ValueError):
        return None
    if (
        width < 16
        or height < 16
        or width > 3840
        or height > 3840
        or width % 16
        or height % 16
        or width * height < 655360
        or width * height > 8294400
        or max(width / height, height / width) > 3
    ):
        return None
    return f"{width}x{height}"


def canonical_ratio(value: object) -> tuple[str, str] | None:
    normalized = " ".join(str(value or "").strip().lower().split()).replace("：", ":")
    size = _BRAIN_ASPECT_RATIO_ALIASES.get(normalized)
    if size:
        return normalized, size
    # Find an exact integer canvas for a structured ratio within API bounds.
    try:
        numerator, denominator = normalized.split(":")
        ratio = Fraction(numerator) / Fraction(denominator)
        if ratio <= 0 or ratio > 3 or ratio < Fraction(1, 3):
            return None
        width, height = ratio.numerator * 16, ratio.denominator * 16
        if max(width, height) > 3840:
            return None
        scale = math.isqrt(655360 // (width * height))
        scale = max(1, scale)
        while width * height * scale * scale < 655360:
            scale += 1
        size = canonical_api_size(f"{width * scale}x{height * scale}")
        return (normalized, size) if size else None
    except (ValueError, ZeroDivisionError):
        return None


@dataclass(frozen=True)
class GeneralCanvas:
    ratio: str
    api_size: str
    pixels: str | None = None

    @property
    def target(self) -> str:
        return self.pixels or self.ratio

    @property
    def orientation(self) -> str:
        w, h = map(int, self.ratio.split(":"))
        return "vertical" if w < h else "horizontal" if w > h else "square"


def canvas_for(value: object, *, pixels: bool = False, preferred: object = None) -> GeneralCanvas | None:
    """Preserve a compatible supported size, otherwise negotiate an exact-ratio wire."""
    raw = str(value or "").strip().lower().replace("×", "x").replace("：", ":").replace(" ", "")
    if not re.fullmatch(r"[1-9]\d{0,4}(?:\.\d{1,3})?:[1-9]\d{0,4}(?:\.\d{1,3})?|[1-9]\d{0,4}x[1-9]\d{0,4}", raw):
        return None
    w, h = re.split("[x:]", raw)
    ratio = Fraction(w) / Fraction(h)
    key = f"{ratio.numerator}:{ratio.denominator}"
    exact = raw if "x" in raw and pixels else None
    wire = canonical_api_size(raw if "x" in raw else preferred)
    if wire and Fraction(*map(int, wire.split("x"))) != ratio:
        wire = None
    if not wire:
        resolved = canonical_ratio(key)
        if not resolved:
            return None
        wire = resolved[1]
    return GeneralCanvas(key, wire, exact)


def prompt_canvas(text: str | None, *, preferred: object = None) -> GeneralCanvas | None:
    # A sentence-ending full stop is not the start of a decimal ratio.
    target, pixels = resolve_canvas_intent(re.sub(r"(?<=\d)\.(?=\s|$)", "。", text or ""))
    return canvas_for(target, pixels=pixels, preferred=preferred)


_QUOTED = re.compile(r'“[^”]*”|"[^"]*"|「[^」]*」|\x60[^\x60]*\x60')


def single_output_prompt(text: str | None) -> bool:
    """Only fill an omitted count for a clear single-output instruction."""
    text = _QUOTED.sub("", text or "")
    if re.search(r"[二两三四五六七八九十2-9]张|每张|一组|一套|\b(?:each|series|set of)\b", text, re.I):
        return False
    for clause in re.split(r"[,，;；。!?\n]", text):
        output = re.split(r"生成|输出|制作|绘制|\b(?:generate|create|make|output|render)\b", clause, flags=re.I)[-1]
        if re.search(r"参考|原图|不要|不是|\b(?:not|reference|source|original)\b", output, re.I):
            continue
        if re.search(
            r"(?<![十百\d])(?:一|1)张|单张|\b(?:one|single|1)\s+(?:(?:vertical|horizontal|square|portrait|landscape|\d+[:x×]\d+)\s+)*(?:image|photo|illustration|poster|picture|cover)\b",
            output, re.I,
        ):
            return True
    return False


# Match complete, ordered lists only. Each term must still pass the usual
# ownership and unit checks before acquiring canvas authority.
_NUMBER = r"[1-9]\d{0,2}(?:\.\d{1,3})?"
_TERM = re.compile(rf"(?<![\d.])(?:{_NUMBER}\s*[:：]\s*{_NUMBER}|[1-9]\d{{2,4}}\s*[xX×]\s*[1-9]\d{{2,4}})(?!\d)")
_ORIENTATIONS = (
    re.compile(r"竖版|竖图|竖屏|竖向|\b(?:vertical|portrait)\b", re.I),
    re.compile(r"方图|方形|方版|\bsquare\b", re.I),
    re.compile(r"横版|横图|横屏|横向|\b(?:landscape|horizontal)\b", re.I),
)


def ordered_canvases(text: str | None, count: int) -> tuple[GeneralCanvas, ...]:
    if count < 2:
        return ()
    clean = _QUOTED.sub("", text or "")
    tokens = list(_TERM.finditer(clean))
    if len(tokens) != count:
        return ()
    # A ratio plus its equivalent pixel dimensions describe one frame.
    if prompt_canvas(clean):
        return ()
    items = []
    for match in tokens:
        # Preserve both sides of this mention so source, units, and negation
        # cannot be lost at a substring boundary.
        clause = _TERM.sub(lambda m: m.group() if m.start() == match.start() else "", clean)
        item = prompt_canvas(clause)
        if not item:
            return ()
        items.append(item)
    return tuple(items) if len({x.target for x in items}) > 1 else ()


def wants_format_set(text: str, count: int) -> bool:
    if ordered_canvases(text, count):
        return True
    if prompt_canvas(text):
        return False
    text = _QUOTED.sub("", text)
    if sum(bool(pattern.search(text)) for pattern in _ORIENTATIONS) > 1:
        return True
    if re.search(r"每张|全部同|统一画幅|\b(?:each|all in|same format)\b", text, re.I):
        return False
    return bool(re.search(
        r"适配|多(?:个|种)?(?:版式|画幅|尺寸|比例)|不同(?:的)?(?:版式|画幅|尺寸|比例)|"
        r"\b(?:adapt(?:ation|ations|ed|ing)?|(?:different|multiple|various)\s+(?:formats|sizes|ratios|layouts))\b",
        text, re.I,
    ))
