"""Art direction and pixel-review criteria for V2's designed copy."""
from __future__ import annotations

import re

from app.schemas import PromptCase
from app.services.poster_layout import is_poster_request


TYPOGRAPHY_INTENT_ID = "intent_typography_design"
_IMAGE_LED_REVIEW_LIMITS = (
    "When image-led scale is open, cap the whole block at roughly two-thirds of the visible hero's width and one-sixth of its height. "
    "For a grid, use one representative content panel on its own. Default to regular or medium weight."
)
_EXACT_GLYPH_RENDERING = (
    "For dense or easily confused glyphs, use a conventional print form and preserve the standard components, their positions and gaps between strokes. "
    "Leave enough room to read each component. Use a plainer typeface or more room before losing a stroke. The component names are drawing instructions only. "
    "Render the supplied characters and punctuation exactly."
)
_CLAUDE_EXACT_GLYPHS = (
    "For rare glyphs, name the standard component positions of the exact character in final_prompt when certain. "
    "Otherwise use its literal print form. Render only the supplied copy."
)
_READING_ORDER_GUIDANCE = (
    "Choose the first and second reads from the brief and frame before styling. Type can lead when intended."
)
_ADAPTIVE_SCALE_GUIDANCE = "Change scale when it improves fit, legibility or reading order."
_CLAUDE_TYPE_CONSISTENCY = (
    "Fit scale, weight, spacing and contrast together to the reading order and available space. The strongest text may be secondary overall. "
    "Use only the emphasis needed for its role. "
    "Honor supplied sizes and breaks. Keep natural widths unless equal widths are required. "
    "Replace conflicting draft styling in final_prompt and transfer notes."
)
CLAUDE_TYPOGRAPHY_GUIDANCE = (
    f"{_READING_ORDER_GUIDANCE} Give required copy visible letterform traits. Keep separate text anchors, literal copy, labels and fixed breaks. "
    "Judge wrapped text as one block."
)
CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE = (
    f"Keep separate text anchors. {_CLAUDE_TYPE_CONSISTENCY} {_CLAUDE_EXACT_GLYPHS}"
)
LOCAL_TYPOGRAPHY_EDIT_SCOPE = (
    "Only the edited source supplies the frame. Preserve the composition, subjects, background, branding and surface lettering "
    "outside the requested edit. Apply the user's exact copy and preserve each text block's own original region and alignment "
    "unless explicitly changed. Use each block's own position and alignment in the source as its anchor. Keep the headline and "
    "supporting copy separate. Keep existing decorative elements in place and keep unedited space clear of new decoration. "
    "Keep a readable scale that already suits the image. Judge the whole block and its contrast against the focal element. "
    f"{_ADAPTIVE_SCALE_GUIDANCE} Clear the old lettering and restore the exposed background where its footprint changes. "
    f"Follow explicit size, weight and placement requirements. Leave untargeted lettering as it appears in the source. {_EXACT_GLYPH_RENDERING}"
)
CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE = (
    f"{LOCAL_TYPOGRAPHY_EDIT_SCOPE} {_READING_ORDER_GUIDANCE} {_CLAUDE_TYPE_CONSISTENCY} "
    "Use the existing output fields. Leave selected_case_ids empty. Ground the letterform traits in the source's style. "
    "Identify each block by its literal copy and its own source region and alignment in final_prompt. If a location is not known, "
    "refer to where that specific copy appears in the source rather than placing it relative to other text. "
    f"{_CLAUDE_EXACT_GLYPHS} Limit negative_prompt to concrete lettering defects and the user's explicit exclusions."
)
_HEADLINE_FOOTPRINT_GUIDANCE = (
    "Judge the whole headline against the focal subject or grid by width, total height including line gaps, "
    "stroke weight, visible ink and contrast. Count any backing dedicated to the title in its visual weight. "
    "Apply width and total-height limits independently. A wrap shares the original block budget. "
    "Keep explicit line breaks. Fit all lines within the same bounds after wrapping; use smaller letters and tighter leading as needed. "
    "Avoid compensating with wider tracking, heavier strokes or stronger contrast."
)
_GENERATION_HEADLINE_GUIDANCE = (
    "Honor the chosen reading order. Judge the whole headline by width, total height including line gaps, stroke weight, visible ink and contrast. "
    "Count any backing dedicated to the title in its visual weight. Keep explicit line breaks and keep the natural line widths. "
    "Do not stretch shorter lines to equal widths unless requested by the user or the locked layout. "
    "Make the combined visual weight of wrapped lines fit their reading role."
)
_GENERATION_IMAGE_LED_GUIDANCE = (
    "When imagery is the first read, keep the main image visually dominant and make the title strongest only within the copy. "
    "Set a readable scale for the title's role, line length, viewing size and reserved space. "
    "Use the actual focal subject or, in a grid, one representative content panel on its own to judge visual balance. "
    "If the title and subject compete, adjust the property causing the imbalance in scale, weight, spacing or contrast. "
    f"{_ADAPTIVE_SCALE_GUIDANCE} "
    "Fit the lines to the space. Leave margin and align the block to a nearby image, panel or color-block edge as the layout allows. "
    "Give supporting copy a quieter weight in its assigned region. Render a shared heading once on the canvas."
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
_LOCAL_COPY = r"(?:主标题|副标题|标题|文字|文案|字样|字体|字重|字号|字距|排字|排版)"
_LOCAL_CHANGE = r"(?:修改|调整|改进|优化|重做|重排|重写|重新排|替换|改成|换成|改得|做得|更有质感|缩小|减重|小一点|细一点)"
_LOCAL_GAP = r"[^。！？；;，,\n]{0,18}"
_LOCAL_TYPE_EDIT = re.compile(
    rf"{_LOCAL_CHANGE}{_LOCAL_GAP}{_LOCAL_COPY}|{_LOCAL_COPY}{_LOCAL_GAP}{_LOCAL_CHANGE}"
    r"|\b(?:edit|adjust|refine|improve|replace|change|shrink|reduce|restyle|retype|redesign|make)\b"
    r"[^.!?;,\n]{0,56}\b(?:headlines?|titles?|subtitles?|captions?|lettering|typography|font|type|text|copy)\b",
    re.I,
)


def local_typography_edit_requested(
    user_prompt: str, *, edit_source_asset_id: str | None, template_case_id: str | None,
) -> bool:
    return bool(edit_source_asset_id and not template_case_id and _LOCAL_TYPE_EDIT.search(user_prompt))


def is_local_typography_edit(context: dict | None) -> bool:
    strategy = (context or {}).get("asset_frame_strategy")
    return bool(
        isinstance(strategy, dict)
        and strategy.get("mode") == "uploaded_frame_primary"
        and strategy.get("local_typography_edit") is True
    )

_DESIGN_GUIDANCE = {
    "image_led": (
        "Keep the main image visually dominant. When scale is open, make the full headline block visually secondary in size and weight. "
        f"{_IMAGE_LED_REVIEW_LIMITS} Unused space in a title band is margin. Scale to the visible hero or panel, even when the draft "
        "specifies a larger canvas-relative title. Keep the image first and the title strongest only among the copy. "
        "Override draft directions that make the title dominant when scale is open. Reduce an existing title if it competes "
        "with the subject and scale is open; visibly reduce "
        "both block size and ink weight relative to the supplied original. "
        "A title that outweighs the focal subject even without overlap disrupts the hierarchy. "
        "Compare what draws the first glance at thumbnail scale. A larger image alone does not establish visual priority. "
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
    design = _GENERATION_IMAGE_LED_GUIDANCE if profile == "image_led" else _DESIGN_GUIDANCE[profile]
    return (
        "Style only the designed copy called for. Use the supplied names as labels in named information tiles unless the brief excludes that text. "
        "Preserve exact wording, language, punctuation, and any logos "
        "or surface lettering that must carry over. The selected layout and its explicit type treatment govern these defaults. "
        f"{_GENERATION_HEADLINE_GUIDANCE} {design} "
        "On typography edits, keep each text block in its original region unless the brief moves it. "
        "Follow its position and alignment in the edit source; keep separate blocks separate and disregard conflicting draft placements. "
        "When resizing existing text, clear the full old lettering, restore the exposed background and set the copy once at "
        "the chosen scale. Keep the restored background clean where the old lettering was exposed. "
        "On typography edits, keep explicitly locked dimensions and unaffected content. "
        "Carry the chosen headline's stroke contrast, terminals and weight into the visible letterforms within the agreed fit. "
        "Let supporting copy echo the headline's proportions or stroke rhythm at its own scale. Where multiple scripts "
        "are requested, pair them by visual weight and rhythm. Space and break lines naturally for each script. "
        "Pick an ink color from the artwork's palette with clear contrast. Keep fine strokes distinct at the final size. "
        f"{_EXACT_GLYPH_RENDERING}"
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
        "using approximate width, stacked height and the combined effect of ink and backing relative to the hero or panel. Use compatible "
        "planned bounds to judge fit. A clear overrun is a defect even without overlap. Mark typography_design_matches false "
        "for a material breach of either bound. On image-led work a competing headline fails even if it fits within the draft's limits. "
        "On typography edits, compare with any supplied original; check each text block separately against its source position. "
        "A moved text block fails even when its copy is correct, unless the brief moves it. Where the title must recede, a font change alone "
        "is insufficient; check both block size and ink weight. Read the visible strokes before comparing with the supplied copy. "
        "Check characters and punctuation exactly, including the components of hard-to-distinguish glyphs. "
        "Check required small labels for presence, legibility and correspondence with their items. "
        "Unverifiable required glyphs must fail the check. Flag residual glyphs, poor spacing, misalignment or distorted letters. "
        "Allow small estimation differences for bounds. "
        "On a defect or unverifiable requirement, set typography_design_matches false and decision to needs_review; name the visible issue. "
    )
