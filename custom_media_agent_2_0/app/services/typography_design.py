"""Art direction and pixel-review criteria for V2's designed copy."""
from __future__ import annotations

import re

from app.schemas import PromptCase
from app.services.poster_layout import is_poster_request


TYPOGRAPHY_INTENT_ID = "intent_typography_design"
_EXACT_GLYPH_RENDERING = (
    "Render the supplied characters and punctuation exactly. Use conventional print forms or supplied lettering references. "
    "Keep strokes distinct and give dense glyphs room to read. Ignore inferred descriptions of character parts."
)
_CLAUDE_COPY_FIDELITY = (
    "Keep literal copy. Use conventional glyphs or supplied lettering references. Omit inferred glyph decompositions."
)
_READING_ORDER_GUIDANCE = (
    "Choose the first and second reads from the brief and frame before styling."
)
_ADAPTIVE_SCALE_GUIDANCE = "Change scale when it improves fit, legibility or reading order."
_FOCAL_GUIDANCE = {
    "image_led": "The hero image or photo grid is the first read; the headline leads only among the text.",
    "type_led": "The lettering is the first read. Size and style it for that role.",
    "information_led": "The information groups lead. The heading introduces them and labels guide scanning.",
}
CLAUDE_VISUAL_AUTHORITY = (
    "The required reading order must be implemented by the visual properties in the final directive. "
    "A hierarchy label cannot compensate for styling that competes with the focal subject. "
    "For text that follows the imagery, choose a leading emphasis cue and temper the others: if the ink or strokes are emphatic, "
    "keep tracking and the total block in proportion to the image, including line count. If the text itself is meant to lead, style it accordingly. "
    "Find conflicts before emitting final_prompt and replace the conflicting styling itself. "
    "Copy exclusions apply to newly rendered text; preserve protected existing lettering on the source."
)
_TYPE_EMPHASIS_GUIDANCE = (
    "Style to the reading role, including the main headline when imagery leads. "
    "Keep each line's natural width unless the brief or frame requires equal widths."
)
_CLAUDE_TYPE_CONSISTENCY = (
    "State what gives the intended lead priority at viewing size. Judge scale, weight, tracking, leading and contrast as one block. "
    f"{_TYPE_EMPHASIS_GUIDANCE} Honor locked sizes and breaks. "
    "Replace conflicting draft styling in final_prompt and transfer notes."
)
CLAUDE_TYPOGRAPHY_GUIDANCE = (
    f"{_READING_ORDER_GUIDANCE} Give required copy visible letterform traits. Judge wrapped text as one block. "
    "Keep separate text anchors."
)
CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE = (
    f"Keep separate text anchors. {_CLAUDE_TYPE_CONSISTENCY} {_CLAUDE_COPY_FIDELITY}"
)
LOCAL_TYPOGRAPHY_EDIT_SCOPE = (
    "Only the edited source supplies the frame. Preserve the composition, subjects, background, branding and surface lettering "
    "outside the requested edit. Apply the user's exact copy and preserve each text block's own original region and alignment "
    "unless explicitly changed. Use each block's own position and alignment in the source as its anchor. Keep the headline and "
    "supporting copy separate. Keep existing decorative elements in place and keep unedited space clear of new decoration. "
    "Retain the source's picture-to-copy hierarchy unless the brief changes it. On an image-led source, the title leads only among the text. "
    "Erase glyphs while protecting nearby lines and ornaments. "
    "Fit each text block to its own area and weigh it against the focal element. "
    f"{_ADAPTIVE_SCALE_GUIDANCE} Clear the old lettering and restore the exposed background where its footprint changes. "
    f"Follow explicit size, weight and placement requirements. Leave untargeted lettering as it appears in the source. {_EXACT_GLYPH_RENDERING}"
)
CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE = (
    f"{LOCAL_TYPOGRAPHY_EDIT_SCOPE} {_READING_ORDER_GUIDANCE} {_CLAUDE_TYPE_CONSISTENCY} "
    "Use the existing output fields. Leave selected_case_ids empty. Ground the letterform traits in the source's style. "
    "Identify each block by its literal copy and its own source region and alignment in final_prompt. If a location is not known, "
    "refer to where that specific copy appears in the source rather than placing it relative to other text. "
    f"{_CLAUDE_COPY_FIDELITY} Limit negative_prompt to concrete lettering defects and the user's explicit exclusions."
)
_GENERATION_HEADLINE_GUIDANCE = (
    "Honor the chosen reading order and type treatment. Judge the whole headline by width, total height including line gaps, stroke weight, visible ink and contrast. "
    "Count any backing dedicated to the title in its visual weight. Keep explicit line breaks and keep the natural line widths. "
    "Do not stretch shorter lines to equal widths unless requested by the user or the locked layout. "
    "Make the combined visual weight of wrapped lines fit their reading role."
)
_GENERATION_IMAGE_LED_GUIDANCE = (
    "When imagery is the first read, keep the main image visually dominant and make the title strongest only within the copy. "
    "Set a readable scale for the title's role, line length, viewing size and reserved space. "
    "Use the actual focal subject or, in a grid, one representative content panel on its own to judge visual balance. "
    "If the title and subject compete, adjust the property causing the imbalance in scale, weight, spacing or contrast. "
    "A title that outweighs the focal subject even without overlap disrupts the hierarchy. Judge the first glance at thumbnail scale. "
    "A larger image alone does not establish visual priority. "
    f"{_ADAPTIVE_SCALE_GUIDANCE} "
    "Fit the lines to the space. Leave margin and align the block to a nearby image, panel or color-block edge as the layout allows. "
    "Keep supporting copy legible at a quieter weight within its assigned region. Render a shared heading once on the canvas."
)

_CHINESE_COPY_NEGATION = (
    r"(?:不要|不加|不放|不需要|无需|無需|禁止|移除|(?:^|[，,。；;\n]|[画畫]面|[全整][图圖])\s*[无無])"
    r"\s*(?:(?:添加|加入|加|出现|出現|顯示|显示|任何)\s*)*"
)
_NO_DESIGNED_TEXT = re.compile(
    r"\b(?:text[- ]free|(?:no|without)\s+(?:(?:any|visible|readable|added)\s+)*(?:text|lettering|captions?|typography)(?!\w)"
    r"(?!\s+(?:on|in|over|across|except|outside|inside|besides|around)\b))"
    rf"|{_CHINESE_COPY_NEGATION}(?:文[字案]|字[样樣])(?![的区區在出])|无字版|無字版|纯画面|純畫面",
    re.I,
)
_EXTRA_COPY_EXCLUSION = re.compile(
    r"\b(?:no|without)\s+(?:any\s+)?(?:extra|additional|other|new)\s+(?:text|copy|lettering|captions?)\b"
    rf"|{_CHINESE_COPY_NEGATION}(?:额外|額外|其他|其它|其[余餘]|新的|新)\s*(?:文[字案]|字[样樣])",
    re.I,
)
_QUOTED_COPY = re.compile(r'「[^」\n]*」|『[^』\n]*』|“[^”\n]*”|‘[^’\n]*’|"[^"\n]*"')
_COPY_EXCEPTION_PREFIX = re.compile(r"除(?:了)?[^，,。！？；;\n]{1,80}(?:以外|之外|外)\s*[，,]?\s*(?:其[余餘他它])?\s*$")
_COPY_ROLES = re.compile(
    r"\b(?:headlines?|titles?|subtitles?|captions?|taglines?|slogans?|typography|typesetting|"
    r"(?:copy|text)\s+(?:area|block|panel|slot)|credits?)\b"
    r"|[标標][题題]|文案|题签|題簽|署名|[标標]语|字[体體号號重距]|排版文[字案]|(?:写上|寫上|印上|只[写寫]|仅[写寫]|僅[写寫])\s*[“「『\"]",
    re.I,
)
_TYPE_LED = re.compile(
    r"\b(?:typographic\s+(?:poster|design)|(?:type|typography)[- ]led|oversized\s+(?:type|headline|lettering))\b"
    r"|大字[报報]|文字海[报報]|[以让讓](?:文字|大字)[为為做當成]主|文字[为為]主[体體视觉視覺]|超大[标標][题題]",
    re.I,
)
_INFORMATION_LED = re.compile(
    r"\b(?:infographics?|price\s+lists?|menus?|course\s+schedules?|program[ -]schedules?)\b"
    r"|菜[单單]|價格表|价格表|[课課]程表|[议議]程表|信息[图圖]|資訊圖",
    re.I,
)
_IMAGE_LED = re.compile(
    r"\b(?:image|photo|imagery|product)[ -]led\b"
    r"|\b(?:product|subject|imagery|photos?|hero(?: image)?|photo grid)\s+"
    r"(?:(?:is|are|remains?|should be)\s+(?:the\s+)?first (?:read|visual focus)|(?:takes?|should take)\s+visual priority)\b"
    r"|(?:图像|圖像|图片|圖片|照片|产品|產品|商品|主图|主圖|摄影|攝影)(?:[为為]第一[视視][觉覺]|主[导導])"
    r"|以(?:图像|圖像|图片|圖片|照片|产品|產品|商品|主图|主圖|摄影|攝影)[为為](?:主[视視][觉覺]|主[体體])",
    re.I,
)
_READING_ORDER_PATTERNS = (("type_led", _TYPE_LED), ("information_led", _INFORMATION_LED), ("image_led", _IMAGE_LED))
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
    "image_led": _GENERATION_IMAGE_LED_GUIDANCE,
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
    user_prompt: str, *, template: PromptCase | None = None, template_brief: str = "", layout_regions: list[dict] | None = None,
) -> str | None:
    instruction_text = _QUOTED_COPY.sub(lambda literal: literal[0][0] + "…" + literal[0][-1], user_prompt)
    instruction_text = _EXTRA_COPY_EXCLUSION.sub("", instruction_text)
    if any(
        not _COPY_EXCEPTION_PREFIX.search(instruction_text[:match.start()])
        for match in _NO_DESIGNED_TEXT.finditer(instruction_text)
    ):
        return None
    if template:
        template_brief = "\n".join((template.title, template.summary, template_brief))
        layout_regions = layout_regions or template.visual_features.get("template_layout_regions")
    roles = [str(region.get("role") or "") for region in layout_regions or [] if isinstance(region, dict)]
    template_brief = "\n".join((template_brief, *roles))

    # An explicit template hierarchy wins. Generic poster and copy cues only provide a default.
    for brief in (template_brief, instruction_text):
        for profile, pattern in _READING_ORDER_PATTERNS:
            if pattern.search(brief):
                return profile
    return "image_led" if any(
        _COPY_ROLES.search(brief) or is_poster_request(brief) for brief in (instruction_text, template_brief)
    ) else None


def typography_focal_guidance(profile: str | None) -> str:
    return _FOCAL_GUIDANCE.get(profile, "") if profile else ""


def typography_generation_guidance(profile: str) -> str:
    return (
        "Style only the designed copy called for. Use the supplied names as labels in named information tiles unless the brief excludes that text. "
        "Preserve exact wording, language, punctuation, and any logos "
        "or surface lettering that must carry over. The selected layout and its explicit type treatment govern these defaults. "
        f"{typography_focal_guidance(profile)} {_GENERATION_HEADLINE_GUIDANCE} {_DESIGN_GUIDANCE[profile]} "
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
        "Use the brief and locked frame to determine the intended visual hierarchy, including intentionally large display text. "
        f"{typography_focal_guidance(profile)} {_GENERATION_HEADLINE_GUIDANCE} {_DESIGN_GUIDANCE[profile]} "
        "Verify the visual rank from pixels before accepting a draft's claims. State which element dominates and why in notes, "
        "using approximate width, stacked height and combined ink and backing relative to the hero or panel. "
        "Check bounds only when explicitly required by the brief or locked frame. "
        "On typography edits, compare with any supplied original and check each text block separately against its source position. "
        "A moved text block fails even when its copy is correct, unless the brief moves it. On local type-only edits preserve the source's "
        "picture-to-copy hierarchy, adjacent rules and ornaments. Read the visible strokes before comparing with the supplied copy. "
        "Check characters and punctuation exactly, including the components of hard-to-distinguish glyphs. "
        "Check required small labels for presence, legibility and correspondence with their items. "
        "Unverifiable required glyphs must fail the check. Flag residual glyphs, poor spacing, misalignment or distorted letters. "
        "On a defect or unverifiable requirement, set typography_design_matches false and decision to needs_review; name the visible issue. "
    )
