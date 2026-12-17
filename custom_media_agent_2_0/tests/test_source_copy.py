"""Source-copy decisions are shared between web and API. No image provider is contacted."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app.agents.runtime import CreativeManagerRuntime
from app.repositories.memory import utc_now
from app.schemas import AssetBrief, CreateCreativeRunRequest, OrchestratorTaskIntent, UploadedAsset
from app.services import asset_binding as binding, claude_orchestrator as claude
from app.services.prompting import compose_prompt_plan
from app.services.prompt_transform.transformer import transform_prompt_plan
from app.services.reference_delivery import reference_delivery_audit
from app.services.source_copy import edits_entries, source_copy_problem, style_only


MENU = "生成带实物饮品图片的菜单，将菜单明细缩小展示。\n备注：雪天 小甜品配咖啡更搭哦\n3Km内满68元包运"
LINES = ("经典咖啡", "秋冬限定", "美式", "￥15", "桂花酒酿雪山", "￥30", "Americano", "拿铁", "￥20")


@pytest.fixture
def source(monkeypatch):
    assets = {}
    monkeypatch.setattr(binding, "get_uploaded_asset", assets.get)
    monkeypatch.setattr(binding, "get_prompt_case", lambda _: SimpleNamespace(title="Editorial"))
    def make(key="original", lines=LINES, role="style_reference", notes=None):
        asset_id = "asset_" + key
        brief = AssetBrief(asset_id=asset_id, role=role, visual_summary="Light, warm tones.",
            identity_requirements=["use as soft aesthetic evidence only"],
            image={"text_evidence": {"status": "extracted" if lines else "unavailable"}},
            detected_text=[{"text": line, "confidence": .95} for line in lines])
        assets[asset_id] = UploadedAsset(asset_id=asset_id, role=role, filename="ref.png",
            mime_type="image/png", size_bytes=1000, status="ready", brief=brief,
            source_url="/fixture", created_at=utc_now(), updated_at=utc_now())
        return dict(asset_id=asset_id, role=role, constraint_strength="strong", notes=notes)
    return make


def request_for(*items, prompt=MENU, template=None):
    return CreateCreativeRunRequest(user_prompt=prompt, assets=list(items), template_case_id=template,
                                    output={"count": 1, **({"aspect_ratio": "3:4"} if template else {})})


def test_two_originals_preserve_document_and_still_life_without_choosing_an_edit_base(source, monkeypatch):
    """Replay the rejected dual-reference request up to the planner, with no model or image call."""
    from app.agents import runtime

    prompt = (
        "只生成一张竖版 3:4 咖啡菜单海报，必须同时使用上传的两张原图。"
        "请重新排版菜单明细，保留原菜单的双栏分组、两行英文标题、所有中英文品名、括号内文字和每项对应的价格，逐字清晰准确，别增删商品或添加新文案。"
        "用另一张照片里的白色杯子和橘子做页脚静物，完整呈现它们，忠实保留原始外观、左右关系、杯把朝向和叶片数量。"
        "留足文字空间，静物不遮挡价格。奶油色纸张，深咖啡色印刷。"
    )
    menu = source("menu", role="subject_reference", notes="按这张菜单原图完整保留标题、品类、每条饮品的中英文名称和对应的价格。")
    still = source("still", lines=[], role="subject_reference", notes="使用照片中的白色马克杯和橘子作为静物主体，保留位置关系、杯把方向和果实上的两片绿叶。")
    req = CreateCreativeRunRequest(user_prompt=prompt, output={"count": 1, "aspect_ratio": "3:4"},
        assets=[dict(item, reference_mode="preserve", constraint_strength="required") for item in (menu, still)])
    original = req.model_dump()
    stages = []
    ctx = binding.build_asset_context(req)
    monkeypatch.setattr(runtime, "build_asset_context", lambda request: ctx)
    monkeypatch.setattr(runtime.task_queue, "persist_claimed_operation", lambda operation: operation())
    monkeypatch.setattr(runtime.repository, "save_creative_run", lambda run: stages.append(run.status) or run)

    class ReachedPlanner(Exception):
        pass

    def inspect_plan(**kwargs):
        assert kwargs["request"] == req
        assert ctx["task_relationship_model"]["source_copy_asset_ids"] == ["asset_menu"]
        assert not source_copy_problem(ctx)
        assert {i.asset_id for i in binding.provider_input_images_from_context(ctx) if i.provider_input_required} == {
            "asset_menu", "asset_still",
        }
        raise ReachedPlanner

    monkeypatch.setattr(runtime, "orchestrate_creative_request", inspect_plan)
    monkeypatch.setattr(CreativeManagerRuntime, "_retrieve_candidate_summaries", lambda *_a, **_kw: [])
    with pytest.raises(ReachedPlanner):
        CreativeManagerRuntime()._prepare_run(req, run_id="offline", trace_id="offline", created_at=utc_now())
    assert req.model_dump() == original and "failed" not in stages


@pytest.mark.parametrize("template,notes", [(None, ""), ("case_poster", None)])
def test_implicit_resize_owns_content_even_with_default_style_role(source, tmp_path, template, notes):
    req = request_for(source(notes=notes), template=template)
    ctx = binding.build_asset_context(req)
    assert ctx["task_relationship_model"]["primary_relationship"] == "extract_composite_content"
    assert ctx["asset_frame_strategy"]["content_extraction"]
    if template:
        assert ctx["asset_frame_strategy"]["frame_source"] == "selected_template"
    for name, value in [("context", {"request": req.model_dump(mode="json")}),
                        ("task_relationship_model", ctx["task_relationship_model"]),
                        ("uploaded_assets", ctx["uploaded_assets"])]:
        (tmp_path / (name + ".json")).write_text(json.dumps(value), encoding="utf-8")
    for prompt in [claude._build_inline_json_prompt(tmp_path), *(
        claude._build_checkpoint_stage_prompt(tmp_path, stage_name=stage)
        for stage in ("intent_micro", "visual_strategy_micro", "generation_decision_ultra_micro"))]:
        assert "every source entry" in prompt and "placeholder" in prompt
        assert "桂花酒酿雪山" not in prompt
    ctx = binding.apply_orchestrator_task_intent(ctx, OrchestratorTaskIntent(
        primary_relationship="fill_template_slots" if template else "free_reference",
        prompt_directive="Use style only."))
    img, = ctx["provider_input_images"]
    assert "soft aesthetic evidence only" not in repr(ctx["asset_binding_plan"])
    assert ctx["uploaded_assets"][0]["roles"] == ["subject_reference"]
    assert img["fusion_mode"] == "composite_content_source"
    contract = ctx["reference_delivery"]
    assert len(contract["acceptance"]["required_field_ids"]) == len(LINES)
    assert "桂花酒酿雪山" not in repr(reference_delivery_audit(contract))
    plan = compose_prompt_plan(mode="template_customize" if template else "smart_enhance",
        user_prompt=MENU, cases=[], output=req.output, asset_context=ctx)
    effective = transform_prompt_plan(plan).user_variables["generation_prompt"]
    assert "every source entry" in effective and "3Km内满68元包运" in effective
    assert "style_signal" not in effective and "桂花酒酿雪山" not in effective


@pytest.mark.parametrize("prompt", ["生成菜单，缩小产品照片", "生成菜单，不要沿用旧版式",
                                    "保留瓶身标志，不要价格", "Do not keep prices. Make a new menu."])
def test_reflow_must_apply_to_entries(prompt):
    assert not edits_entries(prompt)


def test_reopen_historical_partial_receipt_without_rewriting_the_upload(source, monkeypatch, tmp_path):
    req = request_for(source(lines=["old entry"] * 80))
    asset = binding.get_uploaded_asset("asset_original")
    asset.brief.image["text_evidence"].update(engine="rapidocr_onnxruntime", line_count=96)
    original = tmp_path / "original.png"
    original.touch()
    monkeypatch.setattr(binding, "uploaded_asset_path", lambda _: original)
    refreshed = asset.brief.model_copy(update={"detected_text": [{"text": "full", "confidence": .99}] * 96})
    monkeypatch.setattr(binding, "analyze_uploaded_asset", lambda *_: refreshed)
    ctx = binding.build_asset_context(req)
    assert len(ctx["reference_delivery"]["source_evidence"]) == 96
    assert len(asset.brief.detected_text) == 80


def test_long_documents_keep_all_evidence_and_verification_ids(source):
    from PIL import Image
    from app.services import source_text_evidence as ocr
    from app.services.visual_review_agent import VisionVerdict
    lines = [f"entry {i}" for i in range(145)]
    rows = [[None, s, .95] for s in lines]
    result, receipt = ocr._extract_with_rapidocr(lambda _: rows, Image.new("RGB", (4, 4)))
    fallback = ocr._line_evidence({"text": lines, "line_num": list(range(len(lines))),
                                   "conf": [95] * len(lines)})
    assert len(result) == receipt["line_count"] == len(fallback) == len(lines)
    ctx = binding.build_asset_context(request_for(source(lines=lines)))
    ids = ctx["reference_delivery"]["acceptance"]["required_field_ids"]
    assert len(set(ids)) == len(lines)
    verdict = VisionVerdict(decision="pass", references_match=True, notes=[], issues=[],
                            verified_source_fields=ids)
    assert verdict.verified_source_fields == ids


@pytest.mark.parametrize("template", [None, "case_poster"])
@pytest.mark.parametrize("mode", ["style_only", "avoid"])
def test_explicit_scope_excludes_secondary_text_even_without_notes(source, template, mode):
    menu = dict(source("menu"), reference_mode="extract_content")
    poster = dict(source("poster", lines=["Wrong heading", "Wrong price", "¥900"]), reference_mode=mode)
    ctx = binding.build_asset_context(request_for(menu, poster, template=template))
    relationship = ctx["task_relationship_model"]
    assert relationship["source_copy_asset_ids"] == ["asset_menu"]
    assert "asset_poster" in relationship["style_only_asset_ids"]
    assert "Wrong price" not in repr(ctx)
    assert "桂花酒酿雪山" in repr(ctx)
    if template:
        assert ctx["asset_frame_strategy"]["frame_source"] == "selected_template"


def test_copy_only_is_not_style_only():
    assert not style_only("旧菜单整图，只提取内容，不要沿用版式。")
    assert not style_only("不要沿用样式，保留品名和价格")
    assert style_only("这张仅参考配色和构图。")


@pytest.mark.parametrize("prompt,template", [
    (MENU, None),
    ("将课程表重新排版，备注写在标题下方", "case_poster"),
    ("Reflow the catalog entries and replace the title with Autumn", None),
])
def test_document_headings_are_not_free_copy_slots(source, prompt, template, tmp_path):
    req = request_for(source(lines=("SPRINGEDITION", *LINES)), prompt=prompt, template=template)
    ctx = binding.build_asset_context(req)
    for name, data in (("context", {"request": req.model_dump(mode="json")}),
                       ("task_relationship_model", ctx["task_relationship_model"]),
                       ("uploaded_assets", ctx["uploaded_assets"])):
        (tmp_path / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
    plan = compose_prompt_plan(mode="template_customize" if template else "smart_enhance",
                               user_prompt=prompt, cases=[], output=req.output, asset_context=ctx)
    for instruction in (claude._build_inline_json_prompt(tmp_path),
                        claude._build_checkpoint_stage_prompt(tmp_path, stage_name="generation_decision_micro"),
                        transform_prompt_plan(plan).user_variables["generation_prompt"]):
        assert "source title" in instruction and "decorative lettering" in instruction
        assert "unless the user explicitly" in instruction
        assert "SPRINGEDITION" not in instruction
    # The request retains line breaks. The provider's compact section folds whitespace.
    assert plan.user_variables["user_prompt"] == prompt
    assert " ".join(prompt.split()) in plan.prompt


def test_forbidding_placeholders_is_not_an_instruction_to_use_them(source):
    ctx = binding.build_asset_context(request_for(source()))
    for text in ("菜单区采用占位线条", "Use placeholder rows", "No readable text in the list"):
        assert source_copy_problem(ctx, SimpleNamespace(final_prompt=text))
    for text in ("不得使用占位文字", "不要用不可读的文字", "No placeholder rows. Preserve all prices."):
        assert not source_copy_problem(ctx, SimpleNamespace(final_prompt=text))


@pytest.mark.parametrize("prompt", ["把课程表的明细重新排版，缩小到右边", "保留原图的品名和价格，换背景",
    "把价目表排得紧凑些", "Make the schedule entries smaller and add a photo",
    "Redesign this price list with a new hero image", "整理清单明细，加一个主视觉"])
def test_reflow_is_not_removal(source, prompt):
    ctx = binding.build_asset_context(request_for(source(), prompt=prompt))
    assert ctx["reference_delivery"]["acceptance"]["required_field_ids"]


@pytest.mark.parametrize("prompt", ["只参考风格，生成新的饮品菜单，不保留原图文案", "仅参考配色，菜单明细全部换掉",
    "Style only. Do not copy the price list. Make a new menu.", "做一张极简海报", "生成一杯面霜的广告图"])
def test_new_design_does_not_inherit_incidental_words(source, prompt):
    ctx = binding.build_asset_context(request_for(source(), prompt=prompt))
    assert ctx["provider_input_images"][0]["fusion_mode"] == "style_signal"
    assert not ctx["reference_delivery"]["source_evidence"]
    assert not ctx["reference_delivery"]["acceptance"]["requires_source_text_evidence"]


def test_independent_assets_keep_distinct_roles_through_claude(source):
    req = request_for(source(), source("brand", ["XYZ"], "logo_reference"), source("light", ["ambient"], notes="只参考配色"))
    ctx = binding.apply_orchestrator_task_intent(binding.build_asset_context(req),
        OrchestratorTaskIntent(primary_relationship="extract_composite_content"))
    imgs = ctx["provider_input_images"]
    assert len(imgs) == 3
    assert [img["role"] for img in imgs] == ["subject_reference", "logo_reference", "style_reference"]
    assert {f["asset_id"] for f in ctx["reference_delivery"]["source_evidence"]} == {"asset_original"}


def test_unreadable_detail_never_calls_image_generation(source, monkeypatch):
    from app.agents import runtime
    monkeypatch.setattr(runtime, "orchestrate_creative_request", lambda **kw: pytest.fail("unreadable source reached Claude"))
    monkeypatch.setattr(runtime, "create_running_image_job", lambda *_: pytest.fail("unreadable source reached provider"))
    monkeypatch.setattr(runtime.task_queue, "persist_claimed_operation", lambda operation: operation())
    monkeypatch.setattr(runtime.repository, "save_creative_run", lambda run: run)
    run = asyncio.run(CreativeManagerRuntime().run(request_for(source(lines=[]))))
    assert run.status == "waiting_for_user" and not run.generation_jobs
    assert "明细" in run.next_actions[0]
