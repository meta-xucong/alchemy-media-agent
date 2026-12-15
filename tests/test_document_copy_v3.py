"""Offline V3 document copy at the real Brain and inspection transport boundaries."""
import json
from types import SimpleNamespace

import pytest

import document_copy as dc
from alchemy_creative_agent_3_0.app.llm_brain import BrainRunRequest, V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.llm_brain.prompts import build_remote_payload
from alchemy_creative_agent_3_0.app.scenario_packs.contracts import ScenarioSelection
from alchemy_creative_agent_3_0.app.scenario_runtime.contracts import ScenarioRuntimeRequest
from alchemy_creative_agent_3_0.app.scenario_runtime.runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.shared_capabilities.contracts import UploadedAssetInfo
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_provider import _inspection_prompt


def prepare(prompt, *, asset=None, metadata=None, parameters=None, real=True):
    runtime = object.__new__(ScenarioRuntime)
    scenario = "general_creative"
    req = ScenarioRuntimeRequest(
        user_input=prompt, uploaded_assets=[asset] if asset else [],
        uploaded_asset_ids=[asset.asset_id] if asset else [],
        scenario_selection=ScenarioSelection(parameters=parameters or {}),
        metadata={"requested_image_count": 1, "require_real_images": real, **(metadata or {})},
    )
    normalized = runtime._normalize_v3_job_intent(req, SimpleNamespace(manifest=SimpleNamespace(scenario_id=scenario)))
    brain = object.__new__(V3LLMBrainAdapter).build_request(
        user_input=prompt, job_id="offline", stage="generate", scenario_id=scenario, template_id=normalized.template_id,
        metadata=req.metadata, uploaded_assets=[asset.model_dump(mode="json")] if asset else [],
    )
    payload = build_remote_payload(brain)
    assert json.loads(payload)["user_input"] == prompt
    return normalized, payload, req


@pytest.mark.parametrize("key", ["provider_native_text_requirements", "approved_literal_copy", "provider_native_text", "approved_copy"])
@pytest.mark.parametrize("real", [False, True])
def test_v3_all_literal_copy_aliases_reach_both_brain_payloads(key, real):
    values = [f"source field {i:02d}" for i in range(12)]
    for scope in ("metadata", "parameters"):
        intent, payload, _ = prepare("Set the supplied copy", **{scope: {key: values}}, real=real)
        assert intent.visible_text_policy == "required"
        assert all(value in payload for value in values)


@pytest.mark.parametrize("prompt", [
    "生成带实物饮品图片的菜单，将菜单明细缩小展示。\n备注：雪天 小甜品配咖啡更搭哦\n3Km内满68元包运",
    "保留课表内容，重新排版", "Redesign the catalog entries",
])
def test_v3_approved_upload_facts_reach_planning_and_inspection(prompt, tmp_path, monkeypatch):
    path = tmp_path / "private.png"
    path.touch()
    asset = UploadedAssetInfo(asset_id="approved", role="unknown_reference", file_path=str(path))
    rows = [[5, n * 4, f"unique-{n:02d}"] for n in range(13)]
    monkeypatch.setattr(dc, "read_rows", lambda _: rows)
    intent, payload, req = prepare(prompt, asset=asset)
    assert intent.visible_text_policy == "required"
    assert all(row[2] in payload for row in rows)
    assert str(tmp_path) not in payload
    projection = {"source_documents": req.metadata["source_documents"]}
    envelope = {"activation_plan": {}, "resolved_constraint_ledger": {"provider_projection": projection}}
    review = _inspection_prompt({"capability_execution_envelope": envelope})
    assert all(row[2] in review for row in rows)
    assert "unique-12" in build_remote_payload(BrainRunRequest(
        user_input=prompt, job_id="offline", stage="provider_prompt_finalize", scenario_id="general_creative",
        template_id=intent.template_id, metadata={"canonical_prompt_context": projection},
    ))


def test_v3_no_document_for_style_only_no_upload_or_forbidden_text(monkeypatch):
    monkeypatch.setattr(dc, "read_rows", lambda *_: pytest.fail("unexpected OCR"))
    asset = UploadedAssetInfo(asset_id="approved", role="unknown_reference", file_path="unused")
    for prompt, ref, policy in [("只参考风格，重新设计菜单", asset, ""), ("重新设计菜单", None, ""),
                                ("重新设计菜单", asset, "forbidden"), ("Portrait by the sea", asset, "")]:
        _, payload, _ = prepare(prompt, asset=ref, metadata={"visible_text_policy":policy, "source_documents":[{"rows":[[0,0,"injected"]]}]})
        assert "injected" not in payload


def test_no_text_is_resolved_before_copy_enters_brain():
    _, payload, _ = prepare("Blank board", metadata={"visible_text_policy":"forbidden", "approved_literal_copy":["DO NOT SHOW"]})
    assert "DO NOT SHOW" not in payload


def test_v3_runtime_freezes_authorized_document_in_resolved_projection(tmp_path, monkeypatch):
    monkeypatch.setenv("V3_CAPABILITY_ACTIVATION_MODE", "enforced")
    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "false")
    monkeypatch.setattr(dc, "read_rows", lambda _: [[0, 5, "Original heading"], [4, 15, "Original row"]])
    path = tmp_path / "user-file.png"
    path.touch()
    result = ScenarioRuntime().plan_job({
        "user_input": "Reflow the price list",
        "scenario_selection": {"scenario_id":"general_creative", "parameters":{"requested_image_count":1}},
        "uploaded_asset_ids": ["approved"],
        "uploaded_assets": [{"asset_id":"approved", "file_path":str(path), "role":"unknown_reference"}],
        "metadata": {"requested_image_count":1},
    })
    projection = result.metadata["capability_execution_envelope"]["resolved_constraint_ledger"]["provider_projection"]
    assert projection["visible_text_policy"] == "required"
    assert "Original row" in dc.instruction(projection["source_documents"])
