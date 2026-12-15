"""Read-only exercises for uploaded document facts. No jobs or remote calls."""
from types import SimpleNamespace

import pytest

from app.schemas import AssetIntent, ImageGenerationRequest
from app.services import alchemy_lab as lab, alchemy_lab_quality as quality
from app.services import asset_planning, prompting, visual_review
from app.services.alchemy_lab_uploads_models import LabReferenceAssetInput


@pytest.fixture
def dc():
    import document_copy
    return document_copy


PROMPT = "生成带实物饮品图片的菜单，将菜单明细缩小展示。\n备注：雪天 小甜品配咖啡更搭哦\n3Km内满68元包运"
ROWS = [[10, 10, "Title"], [10, 20, "A"], [40, 20, "¥15"], [55, 20, "B"], [90, 20, "¥30"],
        [10, 40, "C"], [40, 40, "¥30"]]


@pytest.mark.parametrize("prompt", [PROMPT, "保留课表内容，重新排版", "放大这份价目表的品名", "Reflow the schedule entries",
                                    "Make the catalog details smaller", "将原图文字按原文保留，背景换蓝色"])
def test_implicit_and_explicit_reflow(prompt, dc):
    assert dc.reflow(prompt)


@pytest.mark.parametrize("prompt", ["只参考配色，重新设计菜单", "删除所有文字，保留菜单背景", "生成一张菜单，缩小咖啡照片",
                                    "不要缩小菜单明细", "Create a product shot", "Only use the style. Reflow the price list"])
def test_no_implicit_copy(prompt, dc):
    assert not dc.reflow(prompt)


def test_duplicate_prices_and_swapped_correspondence_are_not_passes(dc):
    assert not dc.missing_fields(ROWS, ROWS)
    assert dc.missing_fields(ROWS, ROWS[:-1])
    swapped = [[x, y, {"¥15": "¥30", "¥30": "¥15"}.get(s, s) if y == 20 else s] for x, y, s in ROWS]
    assert dc.missing_fields(ROWS, swapped)
    assert not dc.missing_fields([[10, 20, "A￥15"]], ROWS)


@pytest.mark.parametrize("spelling", ["OPEN DAY", "NORTH POINT", "STAFF ROTA", "CELISIA", "AIR BUS LINE"])
@pytest.mark.parametrize("invert", [False, True])
def test_only_recover_visible_latin_word_spaces(spelling, invert, dc):
    import numpy as np
    bands = []
    for c in spelling:
        if c != " ":
            bands.append(np.zeros((20, 10, 3), dtype=np.uint8))
        bands.append(np.full((20, 9 if c == " " else 2, 3), 255, dtype=np.uint8))
    line = np.hstack(bands)
    if invert:
        line = 255 - line
    assert dc._restore_word_spaces(spelling.replace(" ", ""), line) == spelling
    assert dc._restore_word_spaces("A123", line) == "A123"
    assert dc._restore_word_spaces("SKU", line) == "SKU"


def test_review_keeps_lexical_spaces_in_latin_titles(dc):
    source = [[8, 10, "OPEN DAY"]]
    assert dc.missing_fields(source, [[8, 10, "OPENDAY"]])
    assert not dc.missing_fields(source, [[8, 10, "OPEN  DAY"]])


def test_same_line_owner_wins_over_indented_translation_and_other_column(dc):
    rows = [[5, 30, "主项"], [10, 31.3, "Main"], [41, 30.1, "￥29"],
            [56, 30.4, "另一项"], [91, 30, "￥35"]]
    assert dc._amounts(rows) == {("主项", "¥29"): 1, ("另一项", "¥35"): 1}


def test_v1_style_default_and_bad_drafts():
    item = AssetIntent(asset_id="ref", role="style_reference", notes="极简模式自动判断素材用途")
    assert "不复刻原图主体" not in " ".join(asset_planning._prompt_constraints(item, None, user_prompt=PROMPT))
    assert "不复刻原图主体" in " ".join(asset_planning._prompt_constraints(item, None, user_prompt="仅参考配色"))
    import document_copy as dc
    for draft in ["只用简洁的占位条目", "use neutral placeholder lines with no readable words or prices",
                  "用不可读的细小占位文字线条表示"]:
        assert dc.contradicts(draft)
    assert not dc.contradicts("Never use placeholder lines. 禁止用占位条目。")


def test_v1_basic_and_advanced_planning_keeps_uploaded_facts(monkeypatch, tmp_path, dc):
    from app.services import image_service
    path = tmp_path / "menu.png"
    path.touch()
    monkeypatch.setattr(asset_planning.media_store, "find_asset_file", lambda _: path)
    monkeypatch.setattr(dc, "read_rows", lambda _: ROWS)
    req = ImageGenerationRequest(asset_ids=["ref"], prompt_plan=prompting.build_prompt_plan(prompt=PROMPT))
    ctx = image_service._document_context(req, PROMPT)
    assert ctx["documents"][0]["rows"] == ROWS
    assert "¥15" in dc.instruction(ctx["documents"])
    for mode in ["basic", "advanced", "lab_reference"]:
        job = SimpleNamespace(id="readonly", asset_mode=mode, asset_plan=None,
                              prompt_plan=SimpleNamespace(variables={"documents": ctx["documents"]}))
        monkeypatch.setattr(dc, "read_rows", lambda _: ROWS[:-1])
        output = SimpleNamespace(id="result", format="png", score=None, metadata={})
        result = visual_review.review_image_output(job, output)
        assert result.issues and result.review_status != "ready"


def test_lab_uses_all_rows_and_preserves_long_required_copy():
    from app.services import alchemy_lab_intent_director as director, alchemy_lab_reference_policy as policy
    items = [f"required row {i:03d}" for i in range(12)]
    req = lab.ExplorationRequest(idea=PROMPT, mode="poster", target_count=1,
                                 reference_assets=[LabReferenceAssetInput(asset_id="ref", role="subject_reference")])
    plan = director._normalize_plan({"reference_directives": [{"asset_id": "ref", "lock_constraints": items}],
                                    "prompt_constraints": {"must_keep": items}}, request=req, assets=[{"asset_id": "ref"}])
    directive = policy._public_directive(plan["reference_directives"][0])
    locks = policy._prompt_constraints([{"role":"subject_reference","director_directive":directive}],user_prompt=req.idea)
    assert all(item in director.intent_prompt_block(plan) and item in str(locks) for item in items)
    item_roles = quality._text_hierarchy_metadata({"text_hierarchy":{"text_roles":[
        {"content": name,"rendering_policy":"exact"} for name in [*items, "X"*230]]}})["text_roles"]
    assert [r["content"] for r in item_roles] == [*items, "X"*230]
    for style in lab._style_presets():
        if not style.is_enabled:
            continue
        result = lab._compose_prompt("offline", req, style, intent_plan=plan)
        assert "少量伪文字" not in result.final_prompt
        assert "use placeholder typography" not in result.final_prompt
        assert "no long readable text" not in result.final_prompt
        assert "use pseudo-typography" not in result.final_prompt
    long_copy = "A"*4500 + " buyer-approved ending"
    assert quality.prompt_hygiene(long_copy, preserve_copy=True)[0] == long_copy


def test_document_uses_admitted_order_and_never_replans_incorrect_copy(monkeypatch, tmp_path, dc):
    import asyncio
    from app.services import image_service
    source, logo = tmp_path / "source.png", tmp_path / "logo.png"
    source.touch()
    logo.touch()
    assets = [{"role": role, "storage_path": str(path), "provider_input_mode": "reference_image"}
              for role, path in [("logo_reference", logo), ("subject_reference", source)]]
    assert asset_planning.document_sources({"assets": assets}, PROMPT) == [(2, source)]
    assert not asset_planning.document_sources({"assets": assets}, "只参考色彩，缩小菜单明细")
    monkeypatch.setattr(asset_planning.media_store, "find_asset_file", lambda _: source)
    req = ImageGenerationRequest(asset_ids=["ref"], prompt_plan=prompting.build_prompt_plan(prompt=PROMPT))
    async def planner(plan, **kwargs):
        assert kwargs["asset_context"]["documents"][0]["rows"] == ROWS
        return plan.model_copy(update={"variables":{"generation_prompt":"use placeholder lines"}}), {}
    monkeypatch.setattr(image_service, "apply_work_intensity", planner)
    monkeypatch.setattr(dc, "read_rows", lambda _: [])
    with pytest.raises(dc.DocumentUnavailable):
        asyncio.run(image_service._plan_image(req, PROMPT, "balanced"))
    monkeypatch.setattr(dc, "read_rows", lambda _: ROWS)
    plan, _ = asyncio.run(image_service._plan_image(req, PROMPT, "balanced"))
    final = plan.variables["generation_prompt"]
    assert PROMPT in final and "¥15" in final and "use placeholder lines" not in final
