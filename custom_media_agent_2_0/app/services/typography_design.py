"""Art direction and pixel-review criteria for V2's designed copy."""
from __future__ import annotations

import re

from app.schemas import PromptCase
from app.services.poster_layout import is_poster_request


TYPOGRAPHY_INTENT_ID = "intent_typography_design"
CLAUDE_TYPOGRAPHY_GUIDANCE = (
    "Choose type for required copy even on plain briefs. Match the artwork; give two visible traits. "
    "Choose the fewest readable lines. Fit width, stacked height, weight and contrast to the hero or one panel. "
    "Honor fixed breaks, exact copy and template type."
)
CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE = (
    "For headlines choose one line count and type treatment. Give block bounds and visual weight in final_prompt. "
    "Set max width and total height for all lines; keep edit anchors. When image-led and scale is open, size to the hero "
    "or one panel and replace title-first or heavy draft directions with a smaller, lighter block."
)
_HEADLINE_FOOTPRINT_GUIDANCE = (
    "Judge the whole headline against the focal subject or grid by width, total height including line gaps, "
    "stroke weight, visible ink and contrast. Apply width and total-height limits independently. "
    "Keep explicit line breaks. Fit all lines within the same bounds after wrapping; use smaller letters and tighter leading as needed. "
    "Avoid compensating with wider tracking, heavier strokes or stronger contrast."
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
        "Keep the main image visually dominant. When scale is open, make the full headline block visually secondary "
        "in size and weight. Keep the image first and the title strongest only among the copy. Compare a grid heading "
        "with one representative content panel on its own. Override draft directions that make the title dominant "
        "when scale is open. Reduce an existing title if it competes with the subject and scale is open; visibly reduce "
        "both block size and ink weight relative to the supplied original. "
        "A title that outweighs the focal subject even without overlap disrupts the hierarchy. "
        "Choose the fewest readable lines allowed by the template. Keep it legible, leave room around it and "
        "align it to a nearby image, panel or color-block edge. Give supporting copy a quieter weight in its assigned region. "
        "Render a shared heading once on the canvas."
    ),
    "information_led": (
        "Give the title, section labels and details distinct reading levels. Size heading blocks against the "
        "information grid so dense details have room to read. Align related rows to the same edge, keep spacing "
        "tighter within groups and give each group a clear margin."
    ),
    "type_led": (
        "Honor the requested dominant lettering or large headline. Use deliberate line breaks and clear outer margins "
        "to control its rhythm. Give secondary text a quieter weight and enough space to read separately."
    ),
}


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
        "Style only the designed copy already called for. Preserve exact wording, language, punctuation, and any logos "
        "or surface lettering that must carry over. The selected layout and its explicit type treatment govern these defaults. "
        f"{_HEADLINE_FOOTPRINT_GUIDANCE} "
        f"{_DESIGN_GUIDANCE[profile]} "
        "On typography edits, keep each text block in its original region unless the brief moves it. Preserve its anchor and alignment where compatible. "
        "When resizing existing text, clear the full old lettering, restore the exposed background and set the copy once at "
        "the new scale. When shrinking a heading, leave visible restored background within the old lettering footprint. "
        "On typography edits, keep explicitly locked dimensions and unaffected content. "
        "Carry the chosen headline's stroke contrast, terminals and weight into the visible letterforms. "
        "Let supporting copy echo the headline's proportions or stroke rhythm at its own scale. Where multiple scripts "
        "are requested, pair them by visual weight and rhythm. Space and break lines naturally for each script. "
        "Pick an ink color from the artwork's palette with clear contrast. Use a subtle finish only where it belongs to "
        "the surface carrying the text. Keep fine strokes distinct at the final size, especially in complex glyphs."
    )


def typography_pixel_check(profile: object) -> str:
    if not isinstance(profile, str) or profile not in _DESIGN_GUIDANCE:
        return ""
    return (
        "Explicitly assess typography_design_matches on the pixels of designed copy, excluding protected logos and "
        "lettering on objects. If no designed copy was requested and none is present, mark it true. "
        "Follow the selected layout and its intended typography, including intentionally large display text. "
        f"{_HEADLINE_FOOTPRINT_GUIDANCE} "
        f"When layout and copy allow it, use this design guidance: {_DESIGN_GUIDANCE[profile]} "
        "Verify the visual rank from pixels before accepting a draft's claims. State which element dominates and why in notes, "
        "with approximate width, stacked height and ink weight relative to the hero or panel. Use compatible planned bounds "
        "to judge fit. Mark typography_design_matches false for a material breach of either bound, even with no overlap "
        "or with a favorable overall composition. On image-led work, mark false when the complete block competes with the hero. "
        "On typography edits, compare with any supplied original. If the dominant title was to become secondary, a font change alone "
        "is insufficient; check for a visible reduction in both block size and ink weight. Flag material drift from protected text anchors, "
        "residual glyphs, poor spacing, misalignment or distorted letters. A correctly spelled result can still fail. "
        "Allow small estimation differences. When false, set decision to needs_review and name the visible defect in issues. "
    )
