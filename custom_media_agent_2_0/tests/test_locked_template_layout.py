from __future__ import annotations

import asyncio
import json
from dataclasses import replace

import pytest
from PIL import Image

from app.config import settings
from app.repositories.memory import utc_now
from app.schemas import CreateCreativeRunRequest, ImageJob, ImageOutput, PromptCase
from app.services import claude_orchestrator as brain, visual_review_agent as vision
from app.services.output_review import review_image_job
from app.services.prompting import compose_prompt_plan
from app.services.structured_templates import get_structured_case


@pytest.fixture
def template() -> PromptCase:
    return PromptCase(
        case_id="case_multi_panel",
        title="Grain powder ad board",
        category="ecommerce",
        provider_id="test",
        index_version="test",
        source_url="https://example.test/case",
        visual_features={"template_layout_regions": ["untrusted upstream metadata"]},
        raw_prompt=json.dumps({
            "product": {"name": "Old Brand", "description": "hero product " * 65},
            "layout": {"sections": [
                {"title": "Main image", "position": "top-left", "labels": ["Old Brand"]},
                {"title": "Details page", "position": "top-right", "labels": ["Old Slogan"]},
                {"title": "冲泡方式", "position": "mid-left lower", "labels": ["1 Add powder", "2 Pour hot water", "3 Stir"]},
                {"title": "Storyboard", "position": "bottom full width"},
            ]},
        }),
    )


@pytest.fixture
def plan(template):
    return compose_prompt_plan(
        mode="template_customize",
        user_prompt="Make a green grain powder main image; keep the template's layout. No prices.",
        cases=[template],
        output={"count": 1},
        asset_context={"template_lock_contract": {"locked_case_id": template.case_id}},
    )


def test_manual_layout_survives_claude_compression_and_provider_prompt(template, plan, tmp_path, monkeypatch):
    grammar = plan.user_variables["visual_grammar_contract"]
    regions = grammar["template_layout_regions"]
    assert regions == [
        {"position": "top-left", "role": "primary visual"},
        {"position": "top-right", "role": "product details"},
        {"position": "mid-left lower", "role": "preparation or process"},
        {"position": "bottom full width", "role": "storyboard strip"},
    ]
    monkeypatch.setattr(brain, "settings", replace(brain.settings, claude_orchestrator_workspace_dir=tmp_path))
    request = CreateCreativeRunRequest(user_prompt=plan.user_variables["user_prompt"], template_case_id=template.case_id)
    (tmp_path / "context.json").write_text(json.dumps({"request": request.model_dump()}), encoding="utf-8")
    (tmp_path / "visual_grammar_contract.json").write_text(json.dumps(grammar), encoding="utf-8")
    (tmp_path / "candidate_cases.json").write_text(json.dumps([{"case_id": template.case_id}]), encoding="utf-8")
    for stage in ("visual_strategy_micro", "visual_strategy_ultra_micro", "generation_decision_micro"):
        checkpoints = {"visual_strategy": {"module_completion_plan": "Merge the lower panels into the hero."}}
        payload = json.loads(brain._build_checkpoint_stage_prompt(
            tmp_path, stage_name=stage, checkpoints=checkpoints,
        ).split("\n", 1)[1])
        assert payload.get("visual_grammar_contract", {})["template_layout_regions"] == regions
        assert "keep every region" in payload["rules"].lower()
        assert "Fill content panels with role-appropriate visuals" in payload["rules"]
        assert "Leave only expressly designated negative space blank" in payload["rules"]
        assert "Assign distinct content to each listed position and role in final_prompt" in payload["rules"]
        assert "show each specified step in order as a distinct visual moment" in payload["rules"]
        assert "1 Add powder → 2 Pour hot water → 3 Stir" in payload["rules"]
        assert "If no sequence is specified, show a visible action or state change" in payload["rules"]
        assert "Label each named item in an information tile with its supplied name" in payload["rules"]
        assert "visual-only storyboard shots stay caption-free" in payload["rules"]
        if stage.startswith("generation_decision"):
            assert payload["checkpoints"]["visual_strategy"]["module_completion_plan"] == "Merge the lower panels into the hero."
            assert "Rewrite checkpoint directions that merge, omit or repurpose locked regions" in payload["rules"]
    inline = json.loads(brain._build_inline_json_prompt(tmp_path).split("\n", 1)[1])
    assert inline["visual_grammar_contract"]["template_layout_regions"] == regions
    assert "Fill content panels with role-appropriate visuals" in inline["rules"]
    assert "Assign distinct content to each listed position and role in final_prompt" in inline["rules"]
    assert "show each specified step in order as a distinct visual moment" in inline["rules"]
    assert "Label each named item in an information tile with its supplied name" in inline["rules"]
    assert "1 Add powder → 2 Pour hot water → 3 Stir" in inline["rules"]

    compiled_layout = plan.prompt.split("LOCKED TEMPLATE LAYOUT:", 1)[1].split("\n\n", 1)[0]
    assert all(region["position"] in compiled_layout for region in regions)
    assert "Fill content panels with role-appropriate visuals" in compiled_layout
    assert "even when no copy is allowed" in compiled_layout
    assert "Do not merge regions or count one area twice" in compiled_layout
    assert "show each specified step in order as a distinct visual moment" in compiled_layout
    assert "1 Add powder → 2 Pour hot water → 3 Stir" in compiled_layout
    assert "Use as visual actions; render only requested copy" in compiled_layout
    assert "Label each named item in an information tile with its supplied name" in compiled_layout
    assert "visual-only storyboard shots stay caption-free" in compiled_layout
    assert "including instructions to merge, omit or repurpose regions" in compiled_layout
    assert "Old Brand" not in compiled_layout and "Old Slogan" not in compiled_layout
    assert "intent_locked_template_layout" in plan.user_variables["prompt_integrity"]["manifest"]["required_intent_ids"]


def test_storyboard_coordinates_leave_room_for_a_shared_heading():
    case = get_structured_case("case_structured_532")
    plan = compose_prompt_plan(
        mode="template_customize",
        user_prompt="Six storyboard panels with a shared headline above the grid.",
        cases=[case], output={"count": 1},
        asset_context={"template_lock_contract": {"locked_case_id": case.case_id}},
    )
    regions = plan.user_variables["visual_grammar_contract"]["template_layout_regions"]
    assert len(regions) == 6
    assert all("of the 12 by 12 template layout area" in region["position"] for region in regions)
    assert "Reserve a required shared heading in its declared slot or outside a full panel grid" in plan.prompt
    assert "of a 12 by 12 canvas" not in plan.prompt


def test_auto_retrieval_does_not_lock_layout(template):
    plan = compose_prompt_plan(mode="smart_enhance", user_prompt="Make a grain powder image.", cases=[template], output={})
    assert "template_layout_regions" not in plan.user_variables["visual_grammar_contract"]
    assert "LOCKED TEMPLATE LAYOUT" not in plan.prompt


@pytest.mark.parametrize(("labels", "expected"), [
    (["先加粉", "再加水", "最后搅拌"], "先加粉 → 再加水 → 最后搅拌"),
    (["首先倒粉、接着注水、最后搅拌"], "首先倒粉 → 接着注水 → 最后搅拌"),
    (["将粉末倒入杯中，随后注水，最后搅拌"], "将粉末倒入杯中 → 随后注水 → 最后搅拌"),
    (["第一步倒粉", "第二步注水", "第三步搅拌"], "第一步倒粉 → 第二步注水 → 第三步搅拌"),
    (["谷物粉", "热水", "勺子"], None),
    (["先加粉", "最后搅拌", "再加水"], None),
])
def test_process_region_recognizes_chinese_action_sequences(template, labels, expected, tmp_path):
    raw = json.loads(template.raw_prompt)
    raw["layout"]["sections"][1]["labels"] = ["先浏览价格", "再浏览价格"]
    raw["layout"]["sections"][2]["labels"] = labels
    template = template.model_copy(update={"raw_prompt": json.dumps(raw, ensure_ascii=False)})
    brief = "按模板做谷物粉商品海报，冲调步骤只用画面表现。"
    plan = compose_prompt_plan(
        mode="template_customize", user_prompt=brief, cases=[template], output={},
        asset_context={"template_lock_contract": {"locked_case_id": template.case_id}},
    )
    grammar = plan.user_variables["visual_grammar_contract"]
    cues = grammar.get("template_process_cues", "")
    if not expected:
        assert cues == ""
        return

    assert expected in cues
    assert "浏览价格" not in cues
    assert "render only requested copy" in cues
    request = {"user_prompt": brief, "template_case_id": template.case_id}
    (tmp_path / "context.json").write_text(json.dumps({"request": request}), encoding="utf-8")
    (tmp_path / "visual_grammar_contract.json").write_text(json.dumps(grammar), encoding="utf-8")
    for prompt in (
        brain._build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro"),
        brain._build_inline_json_prompt(tmp_path),
        plan.prompt,
    ):
        assert expected in prompt


def test_hand_selected_case_keeps_primary_color_regions_and_excludes_alternate_samples(template, tmp_path):
    template = template.model_copy(update={
        "summary": "An overhead poster with a centered hero bordered by ingredients.",
        "raw_prompt": (
            "(First design)\n\nOverhead poster with a green field, a central cream package and ingredients around the hero. "
            + "Detailed commercial food photography and high-quality styling. " * 5
            + "The palette uses a vibrant forest-green background, with cream restricted to the package.\n\n"
            "Prompt : (Alternate design)\nPastel pink background, left title card and a cranberry border."
        ),
    })
    brief = "Keep the selected template's color blocks; replace the hero and use a two-line title."
    plan = compose_prompt_plan(mode="template_customize", user_prompt=brief, cases=[template], output={})
    assert "a green field, a central cream package" in plan.prompt
    assert "preserve their positions, relative areas and shared edges" in plan.prompt
    assert "A palette does not imply new bands or panels" in plan.prompt
    assert "pastel pink background" not in plan.prompt.lower()
    request = CreateCreativeRunRequest(user_prompt=brief, template_case_id=template.case_id)
    (tmp_path / "context.json").write_text(json.dumps({"request": request.model_dump()}), encoding="utf-8")
    (tmp_path / "candidate_cases.json").write_text(json.dumps([{"case_id": template.case_id}]), encoding="utf-8")
    evidence = brain._case_detail_for_claude(brain.template_prompt_evidence(template))
    (tmp_path / "candidate_case_details.json").write_text(json.dumps([evidence]), encoding="utf-8")
    for prompt in (
        brain._build_checkpoint_stage_prompt(tmp_path, stage_name="visual_strategy_micro"),
        brain._build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro"),
        brain._build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_ultra_micro"),
        brain._build_inline_json_prompt(tmp_path),
    ):
        assert "A palette does not imply new bands or panels" in prompt
        assert "This governs the backdrop; keep the assigned colors of lettering and subjects" in prompt
        assert "vibrant forest-green background" in prompt
        assert "pastel pink background" not in prompt.lower()


@pytest.mark.parametrize(("matches", "issues", "expected"), [
    (True, [], "pass"),
    (False, ["The top-right product details area has a border but no product details."], "needs_review"),
    (False, ["The lower preparation area was merged into the hero."], "needs_review"),
    (False, ["The preparation area shows raw ingredients only and no preparation."], "needs_review"),
    (False, ["The ingredient tile has the correct image but its required item label is absent."], "needs_review"),
    (None, [], "needs_review"),
])
def test_review_checks_locked_regions_in_same_call_and_keeps_image(plan, tmp_path, monkeypatch, matches, issues, expected):
    monkeypatch.setattr(vision, "settings", replace(
        settings, output_review_agent_enabled=True, output_review_agent_model="test-vision",
        claude_orchestrator_model="test-vision", claude_orchestrator_multimodal_model="test-vision",
        storage_dir=tmp_path,
    ))
    path = tmp_path / "result.png"
    Image.new("RGB", (80, 120), "green").save(path)
    now = utc_now()
    output = ImageOutput(output_id="output", job_id="job", url="/result.png", created_at=now,
                         metadata={"live": True, "storage_path": str(path)})
    job = ImageJob(job_id="job", status="completed", provider_id="render_bridge", model="image",
                   prompt_plan=plan, outputs=[output], created_at=now, updated_at=now)
    calls = []

    async def fake_verdict(content, model, *, timeout, field_count=0):
        calls.append(content)
        values = {"decision": "needs_review" if issues else "pass", "references_match": True,
                  "notes": [], "issues": issues}
        if matches is not None:
            values["template_layout_matches"] = matches
        return vision.VisionVerdict.model_validate(values)

    monkeypatch.setattr(vision, "_request_verdict", fake_verdict)
    reviewed = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert len(calls) == 1 and len(calls[0]) == 2
    instruction, data = calls[0][0]["text"].split("\n", 1)
    assert '"template_layout_matches":null' in instruction
    assert "Find separate visual evidence for every position and role before marking a pass" in instruction
    assert "Do not use the same area as evidence for multiple regions" in instruction
    assert "On a pass, group position-to-content evidence in notes" in instruction
    assert "A border, empty background or scattered decoration does not fulfill a content role" in instruction
    assert "A wordless content region still needs its assigned visual" in instruction
    assert "a filled panel with the wrong content is a mismatch" in instruction
    assert "A process panel needs a visible action, state change or steps in that panel" in instruction
    assert "1 Add powder → 2 Pour hot water → 3 Stir" in instruction
    assert "A picture alone does not verify a required label" in instruction
    assert "check the label against the item in the same tile" in instruction
    assert json.loads(data)["template_layout_regions"] == plan.user_variables["visual_grammar_contract"]["template_layout_regions"]
    result, = reviewed.outputs
    assert reviewed.status == "completed" and result.url == output.url
    assert result.review.decision == expected
    if expected == "needs_review":
        assert result.review.revision_directives
        assert set(issues).issubset(result.review.revision_directives)
