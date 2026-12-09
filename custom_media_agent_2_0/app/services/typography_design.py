"""Art direction and pixel-review criteria for V2's designed copy."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from app.schemas import PromptCase
from app.services.poster_layout import is_poster_request


TYPOGRAPHY_INTENT_ID = "intent_typography_design"
TYPOGRAPHY_LAYOUT_INTENT_ID = "intent_typography_layout"
CLAUDE_TYPOGRAPHY_GUIDANCE = (
    "For designed copy, choose a font character, relative size and weight by role, and alignment, line spacing and margins "
    "that fit the text area and support the visual hierarchy. Preserve the selected layout and exact required copy."
)

_NO_DESIGNED_TEXT = re.compile(
    r"\b(?:text[- ]free|(?:no|without)\s+(?:(?:any|visible|readable|added)\s+)*(?:text|lettering|captions?|typography)(?!\w)"
    r"(?!\s+(?:on|in|over|across|except|outside|inside|besides|around)\b))"
    r"|(?:不要|不加|不放|不需要|无需|無需|禁止|移除)(?:添加|出现|顯示|显示|任何|额外|額外|新的|新)*"
    r"(?:文[字案]|字[样樣])(?![的区區在出])|无字版|無字版|纯画面|純畫面",
    re.I,
)
_COPY_ROLES = re.compile(
    r"\b(?:headlines?|titles?|subtitles?|captions?|taglines?|slogans?|typography|typesetting|"
    r"(?:copy|text)\s+(?:area|block|panel|slot)|credits?)\b"
    r"|[标標][题題]|文案|题签|題簽|署名|[标標]语|字[体體号號重距]|排版文[字案]|(?:写上|寫上|印上)\s*[“「\"]",
    re.I,
)
_TYPE_LED = re.compile(
    r"\b(?:typographic\s+(?:poster|design)|(?:type|typography)[- ]led|oversized\s+(?:type|headline|lettering))\b"
    r"|大字[报報]|文字海[报報]|[以让讓]文字[为為做當成]主|文字[为為]主[体體视觉視覺]|超大[标標][题題]",
    re.I,
)
_INFORMATION_LED = re.compile(
    r"\b(?:infographics?|price\s+lists?|menus?|course\s+schedules?|program[ -]schedules?)\b"
    r"|菜[单單]|價格表|价格表|[课課]程表|[议議]程表|信息[图圖]|資訊圖",
    re.I,
)

_DESIGN_GUIDANCE = {
    "image_led": (
        "Keep the main image visually dominant. By default, aim for roughly 3–5% of canvas height per headline line, "
        "use medium weight when it suits the artwork, and leave clear side margins in the text area. Make a subtitle "
        "clearly smaller and lighter (roughly half to two-thirds the title size); supporting labels recede."
    ),
    "information_led": (
        "Give the title, section labels and details distinct reading levels. Use an aligned grid and consistent spacing "
        "between groups. Keep dense details readable and give them room before increasing heading size."
    ),
    "type_led": (
        "Honor the requested dominant lettering or large headline. Keep secondary text subordinate and give large "
        "letterforms deliberate line breaks, spacing and margins."
    ),
}

_ROLE_COPY = {
    "title": r"(?:主标题|短标题|标题区|(?<!副)标题|headline|(?<!sub)title)",
    "subtitle": r"(?:副标题|题签第二行|subtitle)",
    "footer": r"(?:底部卖点条|底栏文案|底部文案|footer copy|footer)",
}
_COPY_LINK = r"\s*(?:(?:用|写|为|是|改成|改为|写成|reads?|is)\s*)?[:：]?\s*"
_QUOTED = r"(?:「([^」\n]+)」|『([^』\n]+)』|“([^”\n]+)”|\"([^\"\n]+)\")"
_PLAIN_LATIN = r"([A-Za-z0-9][A-Za-z0-9 &+'’\-]{0,70})(?=[。.!！,，\n]|$)"
_OMIT_COPY = re.compile(r"(?:\b(?:no|omit|without|do not use)\s*|(?:不要|不加|去掉|移除|删除)(?:使用|添加)?\s*)$", re.I)


@lru_cache(maxsize=1)
def _approved_layouts() -> dict:
    path = Path(__file__).resolve().parents[2] / "provider_data" / "typography_layouts.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _explicit_copy(brief: str, role: str) -> str | None:
    prefix = _ROLE_COPY[role] + _COPY_LINK
    matches = set()
    for pattern, quoted in ((prefix + _QUOTED, True), (prefix + _PLAIN_LATIN, False)):
        for match in re.finditer(pattern, brief, re.I):
            if _OMIT_COPY.search(brief[max(0, match.start() - 30):match.start()]):
                continue
            words = next(value for value in match.groups() if value is not None).strip()
            if words and (quoted or words.isupper()):
                matches.add(words)
    return next(iter(matches)) if len(matches) == 1 else None


def build_typography_layout(
    brief: str, *, profile: str, template: PromptCase | None, output_count: int, can_compose: bool,
) -> dict:
    approved = _approved_layouts().get(template.case_id, {}) if template else {}
    declared_copy = {role: text for role in _ROLE_COPY if (text := _explicit_copy(brief, role))}
    layout = {"profile": profile, "output_count": output_count, "panel_grid": approved.get("panel_grid"),
              "declared_copy": declared_copy, "slots": []}
    if can_compose and profile != "type_led":
        specs = approved.get("slots", [])
        slots = [{**spec, "text": declared_copy.get(spec["role"])} for spec in specs]
        if all(slot["text"] for slot in slots):
            layout["slots"] = slots
    return layout


def typography_layout_guidance(layout: dict) -> str:
    lines = [
        f"The job requests {layout['output_count']} image file(s). Draw exactly one complete design on each canvas. "
        "Treat requests for multiple versions as alternatives across files. Do not put parallel versions, duplicated titles, "
        "or multiple copies of the design into one image. Preserve the selected layout's internal panels and any requested "
        "comparison or sequence that belongs inside a single design."
    ]
    if grid := layout.get("panel_grid"):
        lines.append(f"This canvas has exactly {grid[0]} columns by {grid[1]} rows of image panels and one shared title. Do not repeat the grid.")
    if slots := layout.get("slots"):
        lines.append(
            "Draw the artwork and leave the following template-owned caption rectangles clean, quiet and free of any letters, "
            "marks or objects. Keep a near-uniform solid color within each rectangle. The wording for those areas is added after "
            "generation. Instructions elsewhere to draw those titles or captions describe the finished design. Do not draw this "
            "reserved wording anywhere on the artwork. Keep other required copy and surface lettering."
        )
        for slot in slots:
            x, y, width, height = slot["box"]
            lines.append(f"Reserve {slot['role']} at left {x:.0%}, top {y:.0%}, width {width:.0%}, height {height:.0%}.")
    return " ".join(lines)


def project_typography_base_scene(text: str, layout: dict) -> str:
    """Keep approved copy as final layout data instead of renderer lettering."""
    for slot in layout.get("slots", []):
        role, copy = slot["role"], slot["text"]
        marker = f"[reserved {role} area]"
        explicit = _ROLE_COPY[role] + _COPY_LINK + re.escape(copy)
        text = re.sub(explicit, marker, text, flags=re.I)
        for left, right in (("「", "」"), ("『", "』"), ("“", "”"), ('"', '"'), ("'", "'")):
            text = text.replace(f"{left}{copy}{right}", marker)
        # Preserve semantic subject mentions such as the food name in prose.
        # Capitalized display copy and multi-part straplines belong to the slot.
        if (copy.isascii() and copy.isupper() and " " in copy) or (role == "footer" and len(copy) >= 8):
            text = text.replace(copy, marker)
    return text


def build_typography_profile(
    user_prompt: str, *, template: PromptCase | None, layout_regions: list[dict] | None = None,
) -> str | None:
    if _NO_DESIGNED_TEXT.search(user_prompt):
        return None
    template_brief = ""
    if template:
        regions = layout_regions or template.visual_features.get("template_layout_regions") or []
        roles = [str(region.get("role") or "") for region in regions if isinstance(region, dict)]
        template_brief = "\n".join((template.title, template.summary, *roles))

    # Only a hand-selected template can establish a layout or copy requirement.
    for brief in (template_brief, user_prompt):
        if _TYPE_LED.search(brief):
            return "type_led"
        if _INFORMATION_LED.search(brief):
            return "information_led"
        if _COPY_ROLES.search(brief) or is_poster_request(brief):
            return "image_led"
    return None


def typography_generation_guidance(profile: str) -> str:
    return (
        "Style only the designed copy already called for. Preserve exact wording, language and any logos or surface "
        "lettering that must carry over. The selected layout and its explicit type treatment govern these defaults. "
        f"{_DESIGN_GUIDANCE[profile]} "
        "Choose one compatible font character with restrained weight changes and natural spacing for the script. "
        "Use intentional alignment and line breaks; avoid squeezed glyphs, competing bold lines and heavy outlines unless requested."
    )


def typography_pixel_check(profile: object) -> str:
    if not isinstance(profile, str) or profile not in _DESIGN_GUIDANCE:
        return ""
    return (
        "Explicitly assess typography_design_matches on the pixels of designed copy, excluding protected logos and "
        "lettering on objects. If no designed copy was requested and none is present, mark it true. "
        "Follow the selected layout and its intended typography, including intentionally large display text. "
        f"When layout and copy allow it, use this design guidance: {_DESIGN_GUIDANCE[profile]} "
        "Mark false for a concrete material defect such as type crowding the focal image, competing heading weights, "
        "poor spacing, misalignment, or distorted letterforms. A correctly spelled result can still fail this check. "
        "Do not enforce exact measurements or penalize harmless stylistic variation. Describe the affected text role "
        "and visible problem in issues when false. "
    )
