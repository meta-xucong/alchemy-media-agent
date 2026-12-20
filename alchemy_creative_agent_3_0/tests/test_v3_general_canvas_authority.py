"""General project intent through the real planner and both transport projections, offline."""
from __future__ import annotations

import base64

import pytest

from alchemy_creative_agent_3_0.app.generation_router import ProductionImageGenerationProvider, bridge_primary
from alchemy_creative_agent_3_0.app.generation_router.providers import build_provider_generation_request
from alchemy_creative_agent_3_0.app.project_mode.service import V3ProjectModeService
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import ModeAwareRoleDirector
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import (
    _ONE_PIXEL_PNG, EcommerceRemoteBrainTestProvider, ecommerce_test_service,
)

FORMAT = "format_layout_adaptation"

LAKE_PAIR = (
    "A coordinated pair of two distinct square landscape illustrations of the same quiet alpine lake, "
    "in an understated gouache travel-poster style. First image, a small red lakeside cabin seen across "
    "pale reeds at sunrise. Second image, the cabin seen from a pine forest trail at blue hour, warm light "
    "in the window. Keep the snowy mountain and lake consistent. Each picture is an independent full-bleed "
    "single scene. No typography, lettering, frames or collage."
)


@pytest.fixture(autouse=True)
def _offline_provider(monkeypatch, tmp_path):
    # Exercise real request materialization with no configured provider or key.
    monkeypatch.setenv("ALCHEMY_V3_OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setattr(ProductionImageGenerationProvider, "_select_provider",
                        lambda self, assets: "openai_gpt_image")


def _project(text, count, preset, *, brain=None, mode="auto", legacy=False, source=False):
    class Planner(EcommerceRemoteBrainTestProvider):
        def run(self, request):
            payload = super().run(request)
            if brain:
                payload["image_set_plan"].update(aspect_ratio=brain[0], size=brain[1])
            return payload

    api = ecommerce_test_service(brain_provider=Planner())
    service = V3ProjectModeService(product_service=api)
    project = service.create_project({"user_goal": text, "primary_template_id": "general_template"}).project
    meta = dict(variation_mode=mode, require_real_images=True, real_image_generation=True)
    if legacy:
        meta.update(inferred_variation_mode=FORMAT, effective_variation_mode=FORMAT,
                    continuation_mode=FORMAT, variation_mode_source="auto")
    if count is not None:
        meta["requested_image_count"] = count
    if preset:
        meta["requested_image_size"] = preset
    inputs = []
    if source:
        store = api.asset_store
        upload = store.create_upload({"filename": "original.png", "mime_type": "image/png",
                                      "size_bytes": len(_ONE_PIXEL_PNG), "role": "style_reference"})
        store.store_content(upload.asset_id, {"content_base64": base64.b64encode(_ONE_PIXEL_PNG).decode(),
                                               "mime_type": "image/png"})
        assert store.complete_upload(upload.asset_id) is not None
        inputs.append(upload.asset_id)
    created = service.create_project_job(project.project_id, {
        "user_input": text, "metadata": meta, "uploaded_asset_ids": inputs,
    })
    assert created.status.value == "planned"
    plan = api.job_store.get(created.job_id).planning_result
    provider = ProductionImageGenerationProvider()
    rows = []
    for asset in plan.series_plan.assets:
        layout, prompt, condition, generation = [
            next(x for x in group if x.asset_id == asset.asset_id)
            for group in (plan.layout_plans, plan.prompt_compilations, plan.condition_plans, plan.generation_plans)
        ]
        req = build_provider_generation_request(
            asset_spec=asset, layout_plan=layout, prompt_compilation=prompt, condition_plan=condition,
            generation_plan=generation, job_id=created.job_id,
        )
        app, *_ = provider._build_app_request(req)
        unit = bridge_primary.request_for(app)
        assert len(unit.references) == len(inputs)
        assert unit.canvas is not None
        rows.append((layout.aspect_ratio, app.prompt_plan.size, unit.canvas.ratio, unit.canvas.exact))
    return rows, plan.metadata.get("variation_execution_contract")


@pytest.mark.parametrize(("text", "count", "size", "ratio", "pixels"), [
    ("同一个灯塔给我三张不同角度的竖版海报，每张都用 9:16，天空留白。", 3, "1152x2048", "9:16", False),
    ("两张海报，每张都要 1024×1024 像素", 2, "1024x1024", "1:1", True),
    ("Give me three photos from different angles, each in 9:16.", 3, "1152x2048", "9:16", False),
    ("一张竖版海报，画幅 9:16，天空留白", None, "1152x2048", "9:16", False),
    ("参照横版参考图，生成一张竖版 9:16 海报", None, "1152x2048", "9:16", False),
    ("参考横版照片，竖版海报每张都要 9:16", 3, "1152x2048", "9:16", False),
])
def test_uniform_intent_survives_old_inference_and_missing_count(text, count, size, ratio, pixels):
    rows, contract = _project(text, count, size, brain=(ratio, size), legacy=True)
    assert rows == [(ratio, size, ratio, pixels)] * (count or 1)
    assert not contract or contract["mode"] != FORMAT


def test_manual_format_single_keeps_user_ratio_and_contract():
    rows, contract = _project("将这张图适配为 9:16 海报", 1, "1152x2048", mode=FORMAT,
                              brain=("9:16", "1152x2048"), source=True)
    assert contract["mode"] == FORMAT
    assert rows == [("9:16", "1152x2048", "9:16", False)]


@pytest.mark.parametrize(("text", "preset", "brain", "ratio", "pixels"), [
    (LAKE_PAIR, "1:1", ("1:1", "1024x1024"), "1:1", False),
    ("同一座湖的两张独立方形风景插画，一张是日出，另一张是蓝调时刻。", None,
     ("2:3", "1024x1536"), "1:1", False),
    ("Create two square illustrations: a portrait and a landscape.", "9:16",
     ("3:2", "1536x1024"), "1:1", False),
    ("Show a vertical poster on the wall. Keep both images square.", "16:9",
     ("2:3", "1024x1536"), "1:1", False),
    ("画面中挂一张竖版海报，两张图都要正方形。", "16:9",
     ("2:3", "1024x1536"), "1:1", False),
    ("Two square portraits of the same chef, with a landscape painting behind her.", None,
     ("2:3", "1024x1536"), "1:1", False),
    ("画两张方形风景插画，一幅日出、一幅暮色。背景有一块横版招牌。", "1:1",
     ("3:2", "1536x1024"), "1:1", False),
    ("参考横版照片，做两张竖版人像，全部保持同一画幅。", "9:16",
     ("2:3", "1024x1536"), "9:16", False),
    ("Two views of a town square. Both must use the same canvas.", "16:9",
     ("1:1", "1024x1024"), "16:9", False),
    ("做两张海报，标题写「横版、竖版」。每张输出 1080×1920 像素。", None,
     ("1:1", "1024x1024"), "9:16", True),
])
def test_shared_frame_reaches_each_output_even_with_stale_format_hints(text, preset, brain, ratio, pixels):
    from render_bridge_primary.canvas import Canvas
    rows, contract = _project(text, 2, preset, brain=brain, legacy=True)
    assert [(layout, Canvas.parse(size).ratio, wire, exact) for layout, size, wire, exact in rows] == [
        (ratio, ratio, ratio, pixels)
    ] * 2
    assert contract["mode"] != FORMAT


@pytest.mark.parametrize(("text", "size", "ratio", "exact"), [
    ("Adapt both images to the same square format.", "3:2", "1:1", False),
    ("两张分别优化布局，每张都用 1080×1920 像素。", "1:1", "9:16", True),
])
def test_uniform_canvas_binds_every_manual_format_slot(text, size, ratio, exact):
    rows, contract = _project(text, 2, size, mode=FORMAT)
    assert contract["mode"] == FORMAT
    assert [(layout, wire, pixels) for layout, _, wire, pixels in rows] == [(ratio, ratio, exact)] * 2


@pytest.mark.parametrize(("text", "ratios"), [
    ("Create one landscape and one portrait version.", ["3:2", "2:3"]),
    ("两张分别做横版和竖版。", ["3:2", "2:3"]),
    ("第一张做竖版，第二张做横版。", ["2:3", "3:2"]),
    ("First image landscape, second image square.", ["3:2", "1:1"]),
    ("Create both square and landscape formats.", ["1:1", "3:2"]),
    ("Using the 16:9 reference, create one square and one portrait version.", ["1:1", "2:3"]),
    ("参考原图 4:3，分别输出 16:9 和 9:16。", ["16:9", "9:16"]),
    ("Create square, landscape and portrait formats, in that order.", ["1:1", "3:2", "2:3"]),
    ("分别输出横版、竖版、方图。", ["3:2", "2:3", "1:1"]),
    ("每张单独出图，分别为 3:4、1:1、16:9。", ["3:4", "1:1", "16:9"]),
])
def test_named_format_order_wins_over_single_preset(text, ratios):
    from render_bridge_primary.canvas import Canvas
    rows, contract = _project(text, len(ratios), "1:1", brain=("1:1", "1024x1024"))
    assert contract["mode"] == FORMAT
    assert [(layout, Canvas.parse(size).ratio, wire) for layout, size, wire, _ in rows] == [
        (r, r, r) for r in ratios
    ]


@pytest.mark.parametrize("text", [
    "Draw horizontal and vertical lines on paper.",
    "A portrait and a landscape painting on a wall.",
    "展示横版和竖版的招牌，画面中间留白。",
    "Create a landscape painting in a town square.",
    "A square logo next to a portrait photo.",
    "请参考横版、竖版示例，描绘两张照片中的人物。",
    "Do not use portrait or landscape formats.",
    "Do not generate different formats.",
    "不要多画幅适配。",
])
def test_subject_or_exclusion_cannot_assign_roles_or_change_canvas(text):
    from alchemy_creative_agent_3_0.app.general_canvas import prompt_canvas, wants_format_set
    assert not wants_format_set(text, 2)
    assert prompt_canvas(text, count=2, preferred="16:9") is None


@pytest.mark.parametrize(("text", "source"), [
    ("做不同尺寸的套图", False), ("Adapt this design to different formats.", True),
    ("将方形海报做多尺寸适配。", True), ("Adapt this square poster to multiple formats.", True),
    ("从零设计一套海报，做多尺寸适配。", False),
])
def test_default_format_suite_without_a_list_still_varies_with_a_preset(text, source):
    rows, contract = _project(text, 3, "1:1", source=source)
    assert contract["mode"] == FORMAT
    assert [wire for _, _, wire, _ in rows] == ["2:3", "1:1", "3:2"]


def test_server_checks_both_directions_of_a_stale_browser_hint():
    from alchemy_creative_agent_3_0.app.variation_modes import resolve_general_variation_mode
    meta = {"variation_mode": "auto", "requested_image_count": 2, "requested_image_size": "1:1",
            "inferred_variation_mode": "selection_candidates"}
    assert resolve_general_variation_mode(meta, user_input=LAKE_PAIR)["effective_variation_mode"] != FORMAT
    result = resolve_general_variation_mode(meta, user_input="参考横版照片\n一张方图和一张竖版")
    assert result["effective_variation_mode"] == FORMAT
    meta["variation_mode_override"] = "creative_exploration"
    assert resolve_general_variation_mode(meta, user_input="竖版和横版")["effective_variation_mode"] == "creative_exploration"


@pytest.mark.parametrize(("text", "ratios"), [
    ("分别做竖版、方图和横版海报", ["2:3", "1:1", "3:2"]),
    ("海报请适配成 9:16、1:1、16:9 三种画幅。", ["9:16", "1:1", "16:9"]),
    ("Use three formats in order: 16:9, 1:1, 3:4.", ["16:9", "1:1", "3:4"]),
    ("Three sizes: 3:4, 9:16, 4:5", ["3:4", "9:16", "4:5"]),
])
def test_ordered_format_set(text, ratios):
    from render_bridge_primary.canvas import Canvas
    rows, contract = _project(text, 3, None)
    assert contract["mode"] == FORMAT
    assert [(layout, Canvas.parse(size).ratio, wire, exact) for layout, size, wire, exact in rows] == [
        (r, r, r, False) for r in ratios
    ]


def test_explicit_english_canvas_beats_conflicting_brain_and_browser_preset():
    rows, _ = _project("Create a single poster in 9:16.", 1, "1024x1536", brain=("2:3", "1024x1536"))
    assert rows == [("9:16", "1152x2048", "9:16", False)]


def test_custom_pixel_size_uses_supported_transport_and_preserves_delivery():
    from render_bridge_primary.canvas import Canvas
    rows, _ = _project("竖版海报，画幅 9:16，输出 1080×1920 像素。", 1, None, brain=("9:16", "1080x1920"))
    (layout, size, wire, exact), = rows
    assert (layout, wire, exact) == ("9:16", "9:16", True)
    canvas = Canvas.parse(size)
    assert canvas and canvas.ratio == "9:16" and not (canvas.width % 16 or canvas.height % 16)


def test_explicit_format_rows_bind_pixels_to_digest_and_keep_continuation():
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
        VariationExecutionContract, resolve_general_format_layout_render_spec,
    )
    director = ModeAwareRoleDirector()
    scope = dict(scenario_id="general_creative", template_id="general_template")
    args = dict(project_id="p", job_id="j", mode=FORMAT, **scope)
    prior = director.build(user_input="竖版封面", requested_image_count=1, **args)
    old = director.build_variation_execution_contract(role_plan=prior, **scope)
    assert "format_canvas" not in old.model_dump(mode="json")["outputs"][0]
    plan = director.build(
        user_input="两张，分别要 1080×1920 和 1024×1024 像素", requested_image_count=2,
        completed_role_keys=["vertical_cover"], **args,
    )
    contract = director.build_variation_execution_contract(role_plan=plan, **scope)
    assert [row.format_canvas for row in contract.outputs] == ["1080x1920", "1024x1024"]
    assert resolve_general_format_layout_render_spec(contract, 1)["size"] == "1152x2048"
    payload = contract.model_dump(mode="json")
    payload["outputs"][0]["format_canvas"] = "3:4"
    with pytest.raises(ValueError, match="digest"):
        VariationExecutionContract.model_validate(payload)
    assert "vertical_cover" not in [row.role_key for row in plan.role_recipes]
    for frozen in (old, contract):
        replay = director.build(
            user_input="16:9", requested_image_count=frozen.requested_image_count,
            completed_role_keys=["vertical_cover"] if frozen is contract else [],
            frozen_contract=frozen, **args,
        )
        assert director.build_variation_execution_contract(role_plan=replay, **scope) == frozen


@pytest.mark.parametrize(("prompt", "width", "height", "expected"), [
    ("竖版封面", 1280, 1920, "pass"),
    ("竖版封面", 1024, 1024, "retry_recommended"),
    ("9:16", 941, 1672, "pass"),
    ("1080x1920", 1080, 1920, "pass"),
    ("1080x1920", 941, 1672, "retry_recommended"),
])
def test_format_review_compares_pixels_only_when_explicit(prompt, width, height, expected):
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
        resolve_general_format_layout_render_spec,
    )
    director = ModeAwareRoleDirector()
    role = director.build(project_id="p", job_id="j", user_input=prompt, mode=FORMAT, requested_image_count=1,
                          scenario_id="general_creative", template_id="general_template")
    contract = director.build_variation_execution_contract(role_plan=role, scenario_id="general_creative", template_id="general_template")
    spec = resolve_general_format_layout_render_spec(contract, 1)
    candidate = {"output_index": 1, "mode_role_key": "vertical_cover", "width": width, "height": height,
                 "general_format_layout": {**spec, "requested_size": spec["size"], "size_source": "format_layout_contract"}}
    result = director.review(
        project_id="p", job_id="j", role_plan=role, generated_candidates=[candidate],
        variation_execution_contract=contract,
        variation_execution_contract_binding={"contract_version":contract.contract_version, "contract_digest":contract.contract_digest},
        validate_rendered_canvas=True,
    )
    assert result.status == expected
