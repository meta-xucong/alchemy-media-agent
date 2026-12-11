from functools import partial

import pytest

from app.services import prompting
from app.services.intent_integrity import compile_prompt_artifact
from app.services.prompt_transform.transformer import transform_prompt_plan
from app.services.structured_templates import get_structured_case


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
    assert "alignment to a nearby image, panel or color-block edge" in effective
    assert "keep the subject first in the reading order" in effective
    assert "stroke contrast, terminals and weight" in effective
    assert "supporting copy echo the headline's proportions or stroke rhythm" in effective
    assert "Where multiple scripts are requested" in effective
    assert "supporting copy a quieter weight" in effective
    assert "Preserve exact wording, language, punctuation" in effective
    assert "3–5% of canvas height" not in effective
    assert "explicit type treatment govern" in effective


@pytest.mark.parametrize(("brief", "profile", "guidance"), [
    ('做一张文字海报，标题“开场”用超大字。', "type_led", "Honor the requested dominant lettering"),
    ('周菜单，列出每道菜和价格，标题“本周菜单”。', "information_led", "distinct reading levels"),
    ('No text on the bottle. Add the headline MATCHA GRANOLA above it.', "image_led", "main image visually dominant"),
])
def test_art_direction_follows_the_copy_roles(brief, profile, guidance):
    plan = compose(brief)

    assert plan.user_variables["typography_design_profile"] == profile
    assert brief in plan.prompt
    assert guidance in plan.prompt
    if profile == "type_led":
        assert "Keep the main image visually dominant" not in plan.prompt
        assert "keep the subject first in the reading order" not in plan.prompt


@pytest.mark.parametrize(("brief", "case_id"), [
    ('把人物换成上传图片中的人。', "case_structured_529"),
    ('保留建筑和纸边，做无字版。', "case_structured_545"),
    ('Poster with no readable text, just an illustration.', None),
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
