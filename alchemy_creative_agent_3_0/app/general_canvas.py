"""Resolve General canvases before choosing a renderer.

A ratio owns the frame. Pixels additionally own the delivered dimensions.
The API transport may need a different resolution with the same ratio.
"""
from __future__ import annotations

from collections.abc import Iterator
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


def image_sizes_agree(first: object, second: object) -> bool:
    """Compare explicit public choices without reinterpreting a prompt or changing the wire request."""
    def normalize(value):
        text = " ".join(str(value or "").lower().split())
        return text.replace("×", "x").replace(" by ", "x").replace("：", ":").replace(" ", "")

    a, b = normalize(first), normalize(second)
    if not a or not b or a == b:
        return True
    if ":" not in a and ":" not in b:
        return False
    left, right = canvas_for(a), canvas_for(b)
    return left is not None and right is not None and left.ratio == right.ratio


def prompt_canvas(text: str | None, *, preferred: object = None, count: int = 1) -> GeneralCanvas | None:
    """Find the common frame. Numeric user intent takes priority over direction names."""
    if count > 1:
        return batch_canvases(text, count, preferred=preferred).shared
    return _numeric_canvas(text, preferred=preferred)


def _numeric_canvas(text: str | None, *, preferred: object = None) -> GeneralCanvas | None:
    # A sentence-ending full stop is not the start of a decimal ratio.
    target, pixels = resolve_canvas_intent(re.sub(r"(?<=\d)\.(?=\s|$)", "。", text or ""))
    return canvas_for(target, pixels=pixels, preferred=preferred)


_QUOTED = re.compile(r'“[^”]*”|"[^"]*"|「[^」]*」|\x60[^\x60]*\x60|‘[^’]*’|(?<!\w)\'[^\'\n]+\'')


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
ORIENTATION_RATIOS = {"vertical": "2:3", "square": "1:1", "horizontal": "3:2"}
_DIRECTION_EVENT = re.compile(
    r"(?P<reset>[,，。.;；!?\n]|\b(?:but|instead)\b|而是|改为)|"
    r"(?P<output>\b(?:create|generate|output|render)\b|生成|输出|做成)|"
    r"(?P<reference>\b(?:reference|source|original|example)\b|参考|原图|示例)|"
    r"(?P<negative>\b(?:not|no|never|avoid|without)\b|不要|不是|避免|不得)|"
    r"(?P<multiple>(?:多(?:个|种)?|不同的?)(?:版式|画幅|尺寸|比例)|(?:尺寸|版式|画幅)适配|"
    r"\b(?:format adaptations|(?:different|multiple|various)\s+(?:formats|sizes|ratios|layouts))\b)|"
    r"(?P<uniform>(?:统一|同一)(?:种|的)?(?:画幅|尺寸|比例)|"
    r"\b(?:same|uniform|single|consistent)\s+(?:aspect ratio|canvas|format|orientation|size)\b)|"
    r"(?P<vertical>竖版|竖图|竖屏|竖向|\b(?:vertical|portrait)\b)|"
    r"(?P<square>方图|正?方形|方版|\bsquare\b)|"
    r"(?P<horizontal>横版|横图|横屏|横向|\b(?:landscape|horizontal)\b)", re.I,
)
# Two direction words are not two outputs. Only count coordinated alternatives
# ("one ... and one ...", "横版、方图和竖版") within the same output instruction.
_FORMAT_JOIN = re.compile(
    r"\s*(?:formats?|versions?|layouts?|images?|posters?|covers?|banners?|版式|海报|封面|图片)?\s*"
    r"(?:[,，、/;+；&\n]\s*(?:and\s+)?|\band\s+|和|与|及|以及|再来|再做)\s*"
    r"(?:(?:one|a|another|the other|then|one in)\s+|"
    r"(?:the )?(?:second|third|fourth|\d+)(?: image| version)?\s*[:：]?\s*|"
    r"(?:另?一|第[一二三四五六七八九十\d]+)(?:张|幅|版)(?:做|用|为|是|[:：])?\s*)?", re.I,
)
_UNIFORM_PREFIX = re.compile(
    r"(?:(?:(?:统一|每张|全部|所有)(?:图片?|海报|照片)?(?:都|均)?|张(?:图片?|海报|照片)?(?:都|均))"
    r"(?:要|用|为|使用|保持|是|输出)?|"
    r"\b(?:both|all|each|every)\s+(?:(?:images?|outputs?|pictures?|posters?)\s+)?"
    r"(?:(?:must|should|be|in|use|are|a|the)\s+)*|\b(?:same|uniform|consistent))\s*$", re.I,
)
_FRAME_LABEL = re.compile(
    r"\s*(?:(?:formats?|versions?|canvases|canvas|orientations?|layouts?|modes?|frames?)\b|版式|画幅|画布|比例)", re.I,
)
_OUTPUT_NOUN = re.compile(
    r"\s*(?:(?:images?|pictures?|photos?|posters?|prints?|illustrations?|covers?|banners?|landscapes?|portraits?)\b|"
    r"图|画|照片|海报|封面|风景|人像|插画|构图|壁纸)", re.I,
)
_DIRECTION_END = re.compile(r"\s*(?:$|[,，。.!?;；]|各|两种|三种)")
_FRAME_PREFIX = re.compile(
    r"(?:^|\b(?:in|keep|make|both|all|be|are|is|use|format|orientation|canvas|output|ratio))\s*[:=]?\s*$", re.I,
)
_LIST_PREFIX = re.compile(
    r"(?:^|\b(?:one|first(?: image| version)?|formats?|versions?|orientations?|outputs?|create|make|generate))\s*[:=]?\s*$", re.I,
)
_SOURCE_SUFFIX = re.compile(r"\s*(?:references?\b|sources?\b|examples?\b|参考|原图|示例)", re.I)


def _output_terms(text: str) -> Iterator[re.Match[str]]:
    """Limit every format signal, including adaptation itself, to affirmative output clauses."""
    reference = negative = False
    for match in _DIRECTION_EVENT.finditer(text):
        if match.lastgroup == "reset":
            reference = negative = False
        elif match.lastgroup == "reference":
            reference = True
        elif match.lastgroup == "negative":
            negative = True
        elif match.lastgroup == "output":
            reference = False
        elif not (reference or negative or _SOURCE_SUFFIX.match(text, match.end())):
            yield match


def _named_sequence(text: str, directions: list[re.Match[str]]) -> tuple[str, ...]:
    groups: list[list[re.Match[str]]] = []
    for item in directions:
        if not groups or not _FORMAT_JOIN.fullmatch(text[groups[-1][-1].end():item.start()]):
            groups.append([])
        groups[-1].append(item)
    lists = []
    for group in groups:
        names = [item.lastgroup for item in group]
        if len(set(names)) < 2:
            continue
        # A coordinated pair can still describe content, e.g. horizontal and
        # vertical lines. Only grant the list authority over actual outputs.
        end = group[-1].end()
        if _FRAME_LABEL.match(text, end):
            lists.append(names)
            continue
        # An unlabelled list of subjects ("a portrait and a landscape")
        # needs a distributive or output instruction to mean separate formats.
        if (all(item.group().lower() in {"portrait", "landscape"} for item in group)
                and not _LIST_PREFIX.search(text, 0, group[0].start())):
            continue
        if _OUTPUT_NOUN.match(text, end) or _DIRECTION_END.match(text, end):
            lists.append(names)
    return tuple(lists[0]) if len(lists) == 1 else ()


@dataclass(frozen=True)
class BatchCanvases:
    """One decision shared by automatic mode selection and manual role binding."""
    shared: GeneralCanvas | None = None
    ordered: tuple[GeneralCanvas, ...] = ()
    adapt: bool = False


def batch_canvases(text: str | None, count: int, *, preferred: object = None) -> BatchCanvases:
    # A ratio and its equivalent pixel dimensions describe one shared frame.
    explicit = _numeric_canvas(text, preferred=preferred)
    if explicit:
        return BatchCanvases(shared=explicit)
    clean = _QUOTED.sub("", text or "")
    items = []
    for match in _TERM.finditer(clean):
        # Preserve both sides of this mention so source, units, and negation
        # cannot be lost at a substring boundary.
        clause = _TERM.sub(lambda m: m.group() if m.start() == match.start() else "", clean)
        item = _numeric_canvas(clause)
        if item:
            items.append(item)
        if len(items) > count:
            break
    if len(items) == count and len({x.target for x in items}) > 1:
        return BatchCanvases(ordered=tuple(items))

    uniform = multiple = False
    mentions = []
    scoped, descriptive = set(), set()
    for match in _output_terms(clean):
        if match.lastgroup == "multiple":
            multiple = True
            continue
        if match.lastgroup == "uniform":
            uniform = True
            continue
        mentions.append(match)
        word, end = match.group().lower(), match.end()
        label = _FRAME_LABEL.match(clean, end)
        bare = _DIRECTION_END.match(clean, end)
        # In "square portrait" only square describes the frame. In "both
        # images square" the instruction applies even with other objects in view.
        modifies_output = word not in {"portrait", "landscape"} and _OUTPUT_NOUN.match(clean, end)
        if not (label or bare or modifies_output):
            continue
        if _UNIFORM_PREFIX.search(clean, 0, match.start()):
            scoped.add(match.lastgroup)
        elif label or modifies_output or not word.isascii() or _FRAME_PREFIX.search(clean, 0, match.start()):
            descriptive.add(match.lastgroup)

    if not (uniform or scoped):
        names = _named_sequence(clean, mentions)
        if names and len(names) == count:
            return BatchCanvases(ordered=tuple(canvas_for(ORIENTATION_RATIOS[name]) for name in names))
        if multiple or names:
            return BatchCanvases(adapt=multiple)
    selected = canvas_for(preferred)
    directions = scoped or descriptive
    if len(directions) == 1:
        direction = next(iter(directions))
        if not selected or selected.orientation != direction:
            selected = canvas_for(ORIENTATION_RATIOS[direction])
        return BatchCanvases(shared=selected)
    return BatchCanvases(shared=selected if uniform else None)


def ordered_canvases(text: str | None, count: int) -> tuple[GeneralCanvas, ...]:
    return batch_canvases(text, count).ordered if count >= 2 else ()


def wants_format_set(text: str, count: int) -> bool:
    frames = batch_canvases(text, count)
    return bool(frames.ordered or frames.adapt)
