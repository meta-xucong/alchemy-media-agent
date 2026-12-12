import json
from datetime import datetime, timezone
from functools import partial

import pytest

from app.schemas import AssetBrief, CreativeOrchestratorDecision, CreateCreativeRunRequest, OrchestratorTaskIntent, PromptCase, UploadedAsset
from app.services import asset_binding, prompting
from app.services.claude_orchestrator import (
    _build_checkpoint_stage_prompt, _build_file_tool_prompt, _build_inline_json_prompt, _checkpoint_stage_instruction,
)
from app.services.intent_integrity import compile_prompt_artifact
from app.services.prompt_transform.transformer import transform_prompt_plan
from app.services.structured_templates import get_structured_case
from app.services.typography_design import typography_pixel_check


@pytest.fixture
def source_type_request(monkeypatch):
    now = datetime.now(timezone.utc)
    source = UploadedAsset(
        asset_id="asset_original", filename="original.png", mime_type="image/png", size_bytes=1000,
        status="ready", created_at=now, updated_at=now,
        brief=AssetBrief(asset_id="asset_original", role="composition_reference", visual_summary="Bright commercial poster."),
    )
    monkeypatch.setattr(asset_binding, "get_uploaded_asset", lambda asset_id, **_: source if asset_id == source.asset_id else None)
    return CreateCreativeRunRequest(
        user_prompt="把这张面霜海报的文字排版做得更有质感。主标题「新品首发」，副标题「科研护肤」。保留原构图、面霜罐和外盒、CELISIA 字标和原包装印字。",
        assets=[source.asset_id], edit_source_asset_id=source.asset_id, mode_hint="revision", output={"count": 1, "aspect_ratio": "3:4"},
    )


def test_source_typography_revision_uses_only_the_original_frame(source_type_request):
    request = source_type_request
    context = asset_binding.build_asset_context(request)
    context = asset_binding.apply_orchestrator_task_intent(
        context, OrchestratorTaskIntent(primary_relationship="extract_composite_content"),
    )
    assert context["asset_frame_strategy"]["frame_source"] == "uploaded_asset"
    assert context["task_relationship_model"]["frame_owner"] == "uploaded_asset"
    image, = context["provider_input_images"]
    assert image["asset_id"] == request.edit_source_asset_id
    assert image["target_surface"] != "device_surface"

    plan = prompting.compose_prompt_plan(
        mode="revision", user_prompt=request.user_prompt, cases=[get_structured_case("case_structured_545")],
        output=request.output, asset_context=context,
    )
    transformed = transform_prompt_plan(plan)
    effective = transformed.user_variables["generation_prompt"]
    assert request.user_prompt in effective
    assert "preserve each text block's own original region" in effective
    assert "Use each block's own position and alignment in the source as its anchor" in effective
    assert "Keep existing decorative elements in place" in effective
    assert "Retain the source's picture-to-copy hierarchy" in effective
    assert "Erase glyphs while protecting nearby lines and ornaments" in effective
    assert "Fit each text block to its own area and weigh it against the focal element" in effective
    assert "Change scale when it improves fit, legibility or reading order" in effective
    assert "make it smaller" not in effective
    assert "restore the exposed background" in effective
    assert all(fragment not in effective for fragment in (
        "VISUAL GRAMMAR", "TEMPLATE FRAME", "REFERENCE DELIVERY CONTRACT", "two-thirds of the visible hero",
        "do not copy its overall grid", "设备外壳", "dates, prices, offer rules",
    ))
    assert "intent_typography_design" in plan.user_variables["prompt_integrity"]["manifest"]["required_intent_ids"]


def test_source_typography_rule_replaces_template_rules_in_claude_only_for_local_edit(source_type_request, tmp_path):
    case = get_structured_case("case_structured_545")
    for template_case_id in (None, case.case_id):
        request = source_type_request.model_copy(update={"template_case_id": template_case_id})
        (tmp_path / "context.json").write_text(json.dumps({"request": request.model_dump(mode="json")}), encoding="utf-8")
        staged = _build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro")
        inline = _build_inline_json_prompt(tmp_path)
        for compiled in (staged, inline):
            assert ("Only the edited source supplies the frame" in compiled) is (template_case_id is None)
            assert "State what gives the intended lead priority at viewing size" in compiled
            assert "make it smaller" not in compiled
            assert "two-thirds of the visible hero" not in compiled
            assert "one-sixth of its height" not in compiled
        if template_case_id:
            context = asset_binding.build_asset_context(request)
            plan = prompting.compose_prompt_plan(
                mode="template_customize", user_prompt=request.user_prompt, cases=[case], output=request.output, asset_context=context,
            )
            effective = transform_prompt_plan(plan).user_variables["generation_prompt"]
            assert context["asset_frame_strategy"]["frame_source"] == "selected_template"
            assert "TEMPLATE LOCK" in effective and "LOCKED TEMPLATE LAYOUT" in effective
            assert "Fit each text block to its own area and weigh it against the focal element" not in effective


def compose(brief, case_id=None):
    case = get_structured_case(case_id) if case_id else None
    return prompting.compose_prompt_plan(
        mode="template_customize" if case else "smart_enhance",
        user_prompt=brief,
        cases=[case] if case else [],
        output={},
        asset_context={"template_lock_contract": {"locked_case_id": case_id}} if case else None,
    )


def test_image_led_design_reaches_generation_with_exact_copy_and_locked_template():
    brief = '把主角换成南京紫峰大厦。题签用“南京紫峰大厦”和“南京·鼓楼”。'
    plan = compose(brief, "case_structured_545")
    effective = transform_prompt_plan(plan).user_variables["generation_prompt"]

    assert plan.user_variables["typography_design_profile"] == "image_led"
    assert brief in effective
    assert "LOCKED TEMPLATE LAYOUT" in effective
    assert "rows 10-12" in effective
    assert "TYPOGRAPHY DESIGN" in effective
    assert "align the block to a nearby image, panel or color-block edge" in effective
    assert "Set a readable scale for the title's role" in effective
    assert "one representative content panel on its own" in effective
    assert "If the title and subject compete, adjust the property causing the imbalance" in effective
    assert "total height including line gaps" in effective
    assert "keep the natural line widths" in effective
    assert "Fit the lines to the space" in effective
    assert "stroke contrast, terminals and weight" in effective
    assert "supporting copy echo the headline's proportions or stroke rhythm" in effective
    assert "Where multiple scripts are requested" in effective
    assert "Keep supporting copy legible at a quieter weight within its assigned region" in effective
    assert "Preserve exact wording, language, punctuation" in effective
    assert "Keep fine strokes distinct at the final size" in effective
    assert "3–5% of canvas height" not in effective
    assert "explicit type treatment govern" in effective


def test_plain_brief_gets_app_selected_typography_in_both_planning_paths(tmp_path):
    brief = '做一张面霜海报，写「新品首发」。'
    (tmp_path / "context.json").write_text(json.dumps({"request": {"user_prompt": brief}}), encoding="utf-8")
    inline = _build_inline_json_prompt(tmp_path)
    inline_payload = json.loads(inline.split("\n", 1)[1])

    assert inline_payload["user_request"] == brief
    for guidance in (inline_payload["rules"], _checkpoint_stage_instruction("visual_strategy_ultra_micro")):
        assert "Give required copy visible letterform traits" in guidance
        assert "Judge wrapped text as one block" in guidance
        assert guidance.index("Choose the first and second reads") < guidance.index("Give required copy visible letterform traits")
    for guidance in (inline_payload["rules"], _checkpoint_stage_instruction("final")):
        assert "State what gives the intended lead priority at viewing size" in guidance
        assert "Judge scale, weight, tracking, leading and contrast as one block" in guidance
        assert "including the main headline when imagery leads" in guidance
        assert "Keep each line's natural width unless the brief or frame requires equal widths" in guidance
        assert "Replace conflicting draft styling in final_prompt and transfer notes" in guidance
        assert "two-thirds of the visible hero's width" not in guidance
        assert "one-sixth of its height" not in guidance


@pytest.mark.parametrize(("brief", "expected", "excluded"), [
    ('做一张商品海报，主体是一组产品照片，标题「新品首发」。', 'The hero image or photo grid is the first read', 'The lettering is the first read'),
    ('商品海报，标题「新品首发」，不加额外文字。', 'The hero image or photo grid is the first read', 'The lettering is the first read'),
    ('商品海报，除标题「新品首发」外，不加文字。', 'The hero image or photo grid is the first read', 'The lettering is the first read'),
    ('做一张文字海报，以大字「开放」为主体。', 'The lettering is the first read', 'The hero image or photo grid is the first read'),
])
def test_reading_order_is_shared_before_and_after_claude(brief, expected, excluded, tmp_path):
    from app.services.claude_orchestrator import _build_checkpoint_stage_prompt

    (tmp_path / "context.json").write_text(json.dumps({"request": {"user_prompt": brief}}), encoding="utf-8")
    plan = prompting.compose_prompt_plan(mode="smart_enhance", user_prompt=brief, cases=[], output={})
    for prompt in (
        _build_checkpoint_stage_prompt(tmp_path, stage_name="visual_strategy_micro"),
        _build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro"),
        _build_inline_json_prompt(tmp_path),
        plan.prompt,
    ):
        assert expected in prompt
        assert excluded not in prompt
        assert brief in prompt


@pytest.mark.parametrize(("layout_evidence", "expected", "excluded"), [
    ("A commercial poster with a neutral background.", "The lettering is the first read", "The hero image or photo grid is the first read"),
    ("The product is the first read, and the title supports it.", "The hero image or photo grid is the first read", "The lettering is the first read"),
])
def test_only_explicit_selected_layout_overrides_the_requested_reading_order(layout_evidence, expected, excluded, tmp_path):
    brief = "做一张文字海报，以大字「开放」为主。"
    case = PromptCase(
        case_id="case_selected_poster", title="商业海报", summary="Commercial poster", category="ad-creative",
        provider_id="test", index_version="test", source_url="https://example.test/case", raw_prompt=layout_evidence,
    )
    plan = prompting.compose_prompt_plan(
        mode="template_customize", user_prompt=brief, cases=[case], output={},
        asset_context={"template_lock_contract": {"locked_case_id": case.case_id}},
    )
    request = {"user_prompt": brief, "template_case_id": case.case_id}
    (tmp_path / "context.json").write_text(json.dumps({"request": request}), encoding="utf-8")
    (tmp_path / "candidate_cases.json").write_text(json.dumps([case.model_dump()]), encoding="utf-8")
    (tmp_path / "visual_grammar_contract.json").write_text(json.dumps(plan.user_variables["visual_grammar_contract"]), encoding="utf-8")
    for prompt in (
        _build_checkpoint_stage_prompt(tmp_path, stage_name="visual_strategy_micro"),
        _build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro"),
        _build_inline_json_prompt(tmp_path),
        plan.prompt,
        typography_pixel_check(plan.user_variables["typography_design_profile"]),
    ):
        assert expected in prompt
        assert excluded not in prompt


def test_claude_entrypoints_make_concrete_design_and_protected_copy_authoritative():
    from app.services import claude_orchestrator as brain

    for guidance in (brain._checkpoint_system_prompt(), brain._system_prompt()):
        assert "A hierarchy label cannot compensate for styling that competes with the focal subject" in guidance
        assert "choose a leading emphasis cue and temper the others" in guidance
        assert "Copy exclusions apply to newly rendered text" in guidance
        assert "preserve protected existing lettering on the source" in guidance


def test_final_claude_art_direction_replaces_the_draft_in_the_provider_prompt():
    case = get_structured_case("case_structured_545")
    draft_hierarchy = "Start with oversized lettering instead of the building."
    draft_type = "Stretch both lines to equal widths with widely spaced heavy lettering."
    draft_completion = "Leave supporting content panels blank."
    final = "Show the building first. Set the two title lines at their natural widths in a warm-gray serif."
    decision = CreativeOrchestratorDecision(
        decision_id="decision_type",
        provider="claude-code",
        mode="template_customize",
        selected_case_ids=[case.case_id],
        case_retrieval_plan={"query_text": "two-line architecture poster"},
        created_at=datetime.now(timezone.utc),
        final_prompt=final,
        task_intent=OrchestratorTaskIntent(
            primary_relationship="replace_template_subject",
            visual_hierarchy_directive=draft_hierarchy,
            typography_directive=draft_type,
            layout_completion_directive=draft_completion,
            template_frame_directive="Preserve the primary panel and its supporting panels.",
        ),
    )
    plan = prompting.compose_prompt_plan(
        mode="template_customize", user_prompt="Keep the template and show a building with a two-line title.",
        cases=[case], output={"count": 1}, orchestrator_decision=decision,
        asset_context={
            "template_lock_contract": {"locked_case_id": case.case_id},
            "template_visual_grammar_plan": decision.task_intent.model_dump(),
        },
    )
    assert final in plan.prompt
    assert draft_hierarchy not in plan.prompt
    assert draft_type not in plan.prompt
    assert draft_completion not in plan.prompt
    assert "Preserve the primary panel and its supporting panels." in plan.prompt
    assert "LOCKED TEMPLATE LAYOUT" in plan.prompt
    assert plan.user_variables["template_visual_grammar_plan"]["typography_directive"] == draft_type


@pytest.mark.parametrize("with_retrieved_case", [False, True])
def test_typography_revision_replaces_the_old_lettering_inside_the_text_region(with_retrieved_case):
    brief = '保留原构图和包装印字，重新排版标题「新品发布」。'
    cases = [get_structured_case("case_structured_545")] if with_retrieved_case else []
    plan = prompting.compose_prompt_plan(mode="revision", user_prompt=brief, cases=cases, output={})
    effective = transform_prompt_plan(plan).user_variables["generation_prompt"]

    assert brief in effective
    assert "restore the exposed background" in effective
    assert "set the copy once at the chosen scale" in effective
    assert "keep each text block in its original region unless the brief moves it" in effective
    assert "Keep the restored background clean" in effective
    assert "Change scale when it improves fit, legibility or reading order" in effective
    assert "keep explicitly locked dimensions and unaffected content" in effective
    assert "surface lettering that must carry over" in effective
    if with_retrieved_case:
        assert "AUTO VISUAL GRAMMAR LOCK" in effective
        assert "preserve text anchors unless the user requests moving them" in effective


def test_image_led_review_checks_dominance_even_when_text_does_not_overlap():
    assert "outweighs the focal subject even without overlap" in typography_pixel_check("image_led")
    assert "outweighs the focal subject even without overlap" not in typography_pixel_check("type_led")


def test_image_led_headline_fit_compares_both_dimensions_and_ink_weight():
    effective = transform_prompt_plan(compose("Use a two-line title MATCHA GRANOLA on an image-led poster."))
    generation = effective.user_variables["generation_prompt"]
    review = typography_pixel_check("image_led")
    for prompt in (generation, review):
        assert "Keep explicit line breaks" in prompt
        assert "one representative content panel on its own" in prompt
    assert "width, total height including line gaps" in generation
    assert "width and total-height limits independently" not in generation
    assert "When imagery is the first read, keep the main image visually dominant" in generation
    assert "Check bounds only when explicitly required" in review
    assert "If the title and subject compete, adjust the property causing the imbalance" in review
    assert "Keep the image first and the title strongest only among the copy" not in typography_pixel_check("type_led")


def test_typography_review_checks_the_replacement_visually():
    review = typography_pixel_check("image_led")

    assert "compare with any supplied original" in review
    assert "total height including line gaps" in review
    assert "Make the combined visual weight of wrapped lines fit their reading role" in review
    assert "residual glyphs, poor spacing, misalignment or distorted letters" in review
    assert "Verify the visual rank from pixels before accepting a draft's claims" in review
    assert "one representative content panel on its own" in review
    assert "State which element dominates and why in notes" in review
    assert "Check bounds only when explicitly required" in review
    assert "check each text block separately against its source position" in review


def test_source_preserving_edits_protect_separate_anchors_even_with_auto_retrieval():
    grammar = prompting._visual_grammar_section_for_compiler({
        "mode": "auto_visual_grammar_lock",
        "source_layout_risk": {"detected": True},
        "asset_frame_strategy": {"content_extraction": True},
    })
    assert "source pixels govern each text position" in grammar
    assert "For a new frame" in grammar
    assert "style only for local edits that retain the supplied frame" in grammar
    for guidance in (_checkpoint_stage_instruction("visual_strategy_micro"), _checkpoint_stage_instruction("final")):
        assert "Keep separate text anchors" in guidance
    review = typography_pixel_check("image_led")
    assert "check each text block separately against its source position" in review
    assert "A moved text block fails even when its copy is correct" in review


def test_wrap_assessment_counts_the_backing_and_judges_first_glance():
    title = "Image-led poster. Put ‘SUMMER HARVEST’ on two lines."
    effective = transform_prompt_plan(compose(title)).user_variables["generation_prompt"]
    review = typography_pixel_check("image_led")
    assert "Do not stretch shorter lines to equal widths" in effective
    assert "Count any backing dedicated to the title in its visual weight" in effective
    assert "first glance at thumbnail scale" in review
    assert "A larger image alone does not establish visual priority" in review
    assert "first glance at thumbnail scale" not in typography_pixel_check("type_led")


def test_open_image_led_title_uses_design_judgment_without_fixed_ratios():
    plan = transform_prompt_plan(compose("Product poster with a two-line title, FRESH FARM."))
    provider = plan.user_variables["generation_prompt"]
    review = typography_pixel_check("image_led")
    for instructions in (_checkpoint_stage_instruction("final"), provider, review):
        assert "two-thirds of the visible hero's width" not in instructions
        assert "one-sixth of its height" not in instructions
    assert "Change scale when it improves fit, legibility or reading order" in provider
    for phrase in ("make it smaller", "When shrinking a heading", "too faint or small to read", "minimum headline size"):
        assert phrase not in provider
    assert "A title that outweighs the focal subject even without overlap disrupts the hierarchy" in review
    assert "two-thirds of the visible hero's width" not in typography_pixel_check("type_led")


def test_complex_copy_uses_literal_glyphs_without_inferred_decompositions():
    brief = '海报原文案「鬱金香慕斯 · 12 元」，沿用原排版。'
    effective = transform_prompt_plan(compose(brief)).user_variables["generation_prompt"]
    assert brief in effective
    assert "Render the supplied characters and punctuation exactly" in effective
    assert "Use conventional print forms or supplied lettering references" in effective
    assert "Ignore inferred descriptions of character parts" in effective
    for rules in (_checkpoint_stage_instruction("final"), _build_file_tool_prompt()):
        assert "Omit inferred glyph decompositions" in rules
        assert "name the standard component positions" not in rules
    review = typography_pixel_check("image_led")
    assert "Read the visible strokes before comparing with the supplied copy" in review
    assert "Unverifiable required glyphs must fail the check" in review


@pytest.mark.parametrize(("brief", "profile", "guidance"), [
    ('做一张文字海报，标题“开场”用超大字。', "type_led", "Honor the requested dominant lettering"),
    ('周菜单，列出每道菜和价格，标题“本周菜单”。', "information_led", "information grid so dense details have room to read"),
    ('No text on the bottle. Add the headline MATCHA GRANOLA above it.', "image_led", "main image visually dominant"),
])
def test_art_direction_follows_the_copy_roles(brief, profile, guidance):
    plan = compose(brief)

    assert plan.user_variables["typography_design_profile"] == profile
    assert brief in plan.prompt
    assert guidance in plan.prompt
    if profile == "type_led":
        assert "keep the main image visually dominant" not in plan.prompt
        assert "full headline block visually secondary" not in plan.prompt


@pytest.mark.parametrize(("brief", "case_id"), [
    ('把人物换成上传图片中的人。', "case_structured_529"),
    ('保留建筑和纸边，做无字版。', "case_structured_545"),
    ('Poster with no readable text, just an illustration.', None),
    ('商品海报，不加文字。', None),
    ('商品海报，无任何文字。', None),
    ('画一张雨夜街景，不加额外文案。', None),
    ('换瓶子的颜色，保留参考图的原 Logo。', None),
])
def test_design_does_not_introduce_copy(brief, case_id):
    plan = compose(brief, case_id)

    assert "TYPOGRAPHY DESIGN" not in plan.prompt
    assert "typography_design_profile" not in plan.user_variables


def test_type_defaults_yield_to_the_prompt_budget(monkeypatch):
    brief = '保留建筑构图，题签用“南京紫峰大厦”和“南京·鼓楼”。'
    ordinary = compose(brief, "case_structured_545")
    required_prompt = ordinary.prompt.split("\n\nTYPOGRAPHY DESIGN:", 1)[0]
    monkeypatch.setattr(prompting, "compile_prompt_artifact", partial(compile_prompt_artifact, budget_chars=len(required_prompt)))

    plan = compose(brief, "case_structured_545")

    assert plan.prompt == required_prompt
    assert "typography_design_profile" not in plan.user_variables
    assert plan.user_variables["prompt_integrity"]["manifest"]["budget_satisfied"]
