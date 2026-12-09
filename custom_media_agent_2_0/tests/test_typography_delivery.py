import base64
import io
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.schemas import CreateImageJobRequest, ImageOutput
from app.services import copy_safe_compositor as compositor, output_storage, prompting
from app.services.structured_templates import get_structured_case


MATCHA = "case_github_evolinkai_ad_creative_0177_007c39"
GRAIN = "case_github_evolinkai_ecommerce_0154_ddd143"


def plan(case_id, brief):
    case = get_structured_case(case_id)
    if case is None:
        case = get_structured_case("case_structured_545").model_copy(update={
            "case_id": case_id, "provider_id": "github_evolinkai", "title": "商品海报", "summary": "商品海报",
            "raw_prompt": "Editorial product poster", "visual_features": {},
        })
    return prompting.compose_prompt_plan(
        mode="template_customize", user_prompt=brief, cases=[case], output={"count": 1},
        asset_context={"template_lock_contract": {"locked_case_id": case_id}},
    )


def plate(contaminated=False):
    image = Image.new("RGB", (1024, 1536), "#eee2c5")
    if contaminated:
        ImageDraw.Draw(image).rectangle((240, 125, 540, 175), fill="#19220e")
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def test_matcha_plan_owns_title_and_keeps_required_reserve():
    result = plan(MATCHA, "保留俯拍构图。仅使用简短标题 MATCHA GRANOLA。")
    layout = result.user_variables["typography_layout"]
    assert layout["declared_copy"] == {"title": "MATCHA GRANOLA"}
    assert [s["text"] for s in layout["slots"]] == ["MATCHA GRANOLA"]
    assert "do not draw this reserved wording" in result.prompt.lower()
    assert "MATCHA GRANOLA" in result.user_variables["user_prompt"]
    assert "MATCHA GRANOLA" not in result.prompt
    assert "intent_typography_layout" in result.user_variables["prompt_integrity"]["manifest"]["required_intent_ids"]


def test_grain_separates_exact_footer_copy_from_title():
    result = plan(GRAIN, "为炒香的五谷杂粮粉做一张商品海报。标题区「五谷杂粮粉」，底部卖点条「焢香浓郁 · 冲调方便」。")
    title, footer = result.user_variables["typography_layout"]["slots"]
    assert (title["role"], title["text"]) == ("title", "五谷杂粮粉")
    assert (footer["role"], footer["text"]) == ("footer", "焢香浓郁 · 冲调方便")
    assert title["box"][1] < footer["box"][1]
    assert "炒香的五谷杂粮粉" in result.prompt
    assert "「五谷杂粮粉」" not in result.prompt
    assert "焢香浓郁 · 冲调方便" not in result.prompt


def test_number_of_images_does_not_duplicate_latte_panels():
    result = plan("case_structured_532", "六宫格海报，短标题用「星巴克拿铁」。两版可变化机位和光线。")
    layout = result.user_variables["typography_layout"]
    assert layout["panel_grid"] == [2, 3]
    assert layout["declared_copy"] == {"title": "星巴克拿铁"}
    assert layout["output_count"] == 1
    assert "Draw exactly one complete design on each canvas" in result.prompt
    assert "exactly 2 columns by 3 rows" in result.prompt


def test_protected_layout_without_exact_complete_copy_is_not_composited():
    result = plan("case_structured_545", "生成一张南京紫峰大厦的海报")
    assert not result.user_variables["typography_layout"]["slots"]
    portrait = plan("case_structured_529", "按原模板把人物换成参考人物，不加文字。")
    assert "typography_layout" not in portrait.user_variables


@pytest.mark.parametrize("brief", ['海报，去掉标题「旧字」。', 'Poster with title smaller.'])
def test_typography_treats_negations_and_style_instructions_as_design_not_copy(brief):
    result = plan(MATCHA, brief)
    assert result.user_variables["typography_layout"]["declared_copy"] == {}
    assert not result.user_variables["typography_layout"]["slots"]


def test_public_direct_job_cannot_approve_its_own_composition_area(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "settings", type("Settings", (), {"veyra_auth_enabled": False})())
    original = plan(MATCHA, "标题 MATCHA GRANOLA。")
    direct = main._image_job_with_veyra_user(CreateImageJobRequest(prompt_plan=original), None, "")
    assert "typography_layout" in original.user_variables
    assert "typography_layout" not in direct.prompt_plan.user_variables


@pytest.mark.parametrize("bridge", [False, True])
def test_all_routes_publish_the_composite_and_bridge_preserves_source(tmp_path, monkeypatch, bridge):
    monkeypatch.setattr(compositor, "_font", lambda _: ImageFont.load_default(size=32))
    monkeypatch.setattr(output_storage, "settings", type("Settings", (), {"storage_dir": tmp_path})())
    layout = plan(MATCHA, "标题 MATCHA GRANOLA。").user_variables["typography_layout"]
    source = plate()
    metadata = {"render_bridge_primary": {"route": "bridge"}, "preserve_original_bytes": True} if bridge else {}
    output = output_storage.save_provider_output(
        job_id="job_a", output=ImageOutput(output_id="out_a", job_id="job_a", url="", metadata=metadata,
                                             created_at=datetime.now(timezone.utc)),
        encoded=base64.b64encode(source).decode(), output_format="png", mime_type="image/png", typography_layout=layout,
    )
    receipt = output.metadata["typography_composition"]
    assert receipt["state"] == "composed"
    assert len(receipt["blocks"]) == 1
    bounds = receipt["blocks"][0]["bounds"]
    assert 35 <= bounds[3] - bounds[1] <= 65
    final = Path(output.metadata["storage_path"])
    assert final.read_bytes() != source
    assert Path(output.metadata["preview_path"]).is_file()
    assert Path(output.metadata["thumbnail_path"]).is_file()
    raw = final.with_name("out_a.provider.png")
    if bridge:
        assert raw.read_bytes() == source
        assert receipt["provider_source_sha256"] == sha256(source).hexdigest()
        assert output.metadata["preserve_original_bytes"] is False
    else:
        assert not raw.exists()
    output_storage.delete_output_storage("out_a", output.metadata)
    assert not final.exists() and not raw.exists()


def test_existing_ink_in_reserved_area_prevents_overwriting():
    layout = plan(MATCHA, "标题 MATCHA GRANOLA。").user_variables["typography_layout"]
    source = plate(contaminated=True)
    result, receipt = compositor.compose_planned_typography(source, layout=layout, output_format="png")
    assert result == source
    assert receipt == {"state": "pending_confirmation", "reason": "text_area_not_clear", "role": "title"}


def test_contrast_uses_measured_background_and_approved_ink_colors():
    panel = Image.new("RGB", (300, 100), "#75914b")
    assert compositor._panel_ink(panel, ["#294523", "#faf3de", "#172416"]) == ("#172416", None)
    assert compositor._panel_ink(panel, ["#294523", "#faf3de"]) == (None, "insufficient_text_contrast")


def test_role_weight_sets_variable_font_axis_without_changing_other_axes():
    class Font:
        def get_variation_axes(self):
            return [{"name": b"Weight", "minimum": 100, "default": 100, "maximum": 900},
                    {"name": b"Width", "minimum": 75, "default": 100, "maximum": 125}]

        def set_variation_by_axes(self, values):
            self.values = values

    font = Font()
    compositor._set_role_weight(font, "title")
    assert font.values == [500, 100]
    compositor._set_role_weight(font, "footer")
    assert font.values == [400, 100]


def test_no_partial_render_if_footer_cannot_fit(monkeypatch):
    monkeypatch.setattr(compositor, "_font", lambda _: ImageFont.load_default(size=32))
    layout = plan(GRAIN, 'Headline "GRAIN". Footer "Smooth grain drink".').user_variables["typography_layout"]
    layout["slots"][1]["box"] = [0.10, 0.902, 0.035, 0.065]
    source = plate()
    result, receipt = compositor.compose_planned_typography(source, layout=layout, output_format="png")
    assert result == source
    assert receipt["reason"] == "copy_does_not_fit_or_missing_glyph"
    assert receipt["role"] == "footer"
