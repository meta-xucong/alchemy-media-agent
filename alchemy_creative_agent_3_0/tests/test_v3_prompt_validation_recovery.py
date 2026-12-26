"""Exercise the frozen finalizer, runtime, production prompt reader and durable diagnostics offline."""
from __future__ import annotations

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from alchemy_creative_agent_3_0.app.generation_router.providers import (
    ProductionImageGenerationProvider, build_provider_generation_request,
)
from alchemy_creative_agent_3_0.app.llm_brain import V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
from alchemy_creative_agent_3_0.app.project_mode.service import _doc277_safe_planning_failure_diagnostics
from alchemy_creative_agent_3_0.app.scenario_runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import EcommerceRemoteBrainTestProvider

BRIEF = (
    "在原图的基础上，把猫做的更白，更毛茸茸，更像个球，更拟人，整体的感觉更干净清爽，幼态。"
    "可以拟人为一个5岁的小女孩的感觉。猫的年纪太大了，要再小一点，是刚出生的小奶猫。"
    "依然做成左右正面的三视图形式"
)


class OfflineBrain(EcommerceRemoteBrainTestProvider):
    def __init__(self, changes):
        super().__init__()
        self.changes = changes
        self.responses = []

    def run(self, request):
        data = super().run(request)
        if request.stage == "provider_prompt_finalize":
            rows = data["canonical_provider_prompts"]
            for row in rows:
                row["prompt"] = "  " + row["prompt"] + "\n"
            if self.changes:
                self.changes[min(len(self.responses), len(self.changes) - 1)](rows)
            self.responses.append(deepcopy(rows))
        return data


def plan(monkeypatch, *changes, mode="selection_candidates", count=2, brief=BRIEF, history=None):
    monkeypatch.setenv("V3_CAPABILITY_ACTIVATION_MODE", "enforced")
    model = OfflineBrain(changes)
    result = ScenarioRuntime(llm_brain_adapter=V3LLMBrainAdapter(provider=model)).plan_job({
        "user_input": brief, "scenario_selection": {"scenario_id": "general_creative"},
        "metadata": {
            "requested_image_count": count, "require_real_images": True,
            "effective_variation_mode": mode, "continuation_mode": mode,
            **({"project_context_snapshot": {"general_suite_role_plan": {
                "metadata": {"retained_variation_history": history},
            }}} if history is not None else {}),
            "reference_assets": [{"source_id": "offline_reference", "source_type": "project_output",
                                  "asset_id": "asset_offline", "role": "subject_reference"}],
        },
    })
    assert result.generation_result is None
    assert [r["stage"] for r in model.requests] == ["plan"] + ["provider_prompt_finalize"] * len(model.responses)
    return model, result


def check_outlet(model, result, monkeypatch):
    assert result.status.value == "planned"
    frozen = result.planning_result
    provider = ProductionImageGenerationProvider(output_store=SimpleNamespace())
    monkeypatch.setattr(provider, "_select_provider", lambda assets: "openai_gpt_image")
    assert len(frozen.generation_plans) == len(model.responses[-1])
    for n, lane in enumerate(frozen.generation_plans):
        def one(items):
            selected, = [i for i in items if i.asset_id == lane.asset_id]
            return selected

        request = build_provider_generation_request(
            asset_spec=one(frozen.series_plan.assets), layout_plan=one(frozen.layout_plans),
            prompt_compilation=one(frozen.prompt_compilations), condition_plan=one(frozen.condition_plans),
            generation_plan=lane.model_copy(deep=True), job_id="job_offline",
        )
        for bridge in (True, False):
            packet = provider.materialize_final_prompt(request, bridge_transport=bridge)
            assert packet.prompt_source == "remote_brain_canonical"
            assert packet.generation_prompt == model.responses[-1][n]["prompt"]
    return provider, request


@pytest.mark.parametrize("mode", ["selection_candidates", "delivery_suite"])
def test_invalid_history_annotation_preserves_kitten_prompts_on_first_signoff(monkeypatch, mode):
    def corrupt_history(rows):
        rows[0]["retained_variation_elements"] = [{"axis": "viewpoint", "value": "eye_level_character_sheet"}]
        rows[1]["retained_variation_elements"] = [{"axis": "irrelevant", "value": "raw untrusted label"}]

    model, result = plan(monkeypatch, corrupt_history, mode=mode, history={
        "mode": mode, "used": {"viewpoint": ["eye_level_character_sheet"]},
    })
    assert len(model.responses) == 1
    check_outlet(model, result, monkeypatch)
    brain = result.planning_result.metadata["llm_brain"]
    assert all(not item.get("retained_variation_elements") for item in brain["canonical_provider_prompts"])
    if mode == "selection_candidates":
        notes = brain["audit"]["prompt_validation"]
        assert [(n["output_index"], n["action"], n["field"]) for n in notes] == [
            (i, "accepted", "retained_variation_elements") for i in [1, 2]
        ]
        assert "raw untrusted" not in str(notes)
    assert brain["audit"]["brain_source_projection_receipts"] == ["valid", "valid"]


@pytest.mark.parametrize("mode,count,brief", [
    ("selection_candidates", 2, BRIEF),
    ("delivery_suite", 2, "Extend the existing series of two photographs with new camera positions."),
    ("selection_candidates", 1, "Preserve the original package and photograph the bottle on a table."),
])
def test_bound_prompts_do_not_need_duplicate_confirmations(monkeypatch, mode, count, brief):
    def incomplete_labels(rows):
        row = rows[-1]
        row["review_status"] = "pending"
        for key in ("prompt_status", "semantic_coverage", "compression_decision",
                    "user_direction_integrity", "variation_execution_receipt"):
            row.pop(key, None)

    model, result = plan(monkeypatch, incomplete_labels, mode=mode, count=count, brief=brief)
    assert len(model.responses) == 1
    provider, request = check_outlet(model, result, monkeypatch)
    brain = request.metadata["llm_brain"]
    assert brain["canonical_provider_prompts"][-1]["review_status"] != "approved"
    assert brain["audit"]["prompt_validation"][0]["field"] == "review_status"
    assert provider._brain_user_direction_integrity(request) == {"status": "source_bound"}
    for change in (
        lambda b: b["canonical_provider_prompts"][-1].update(review_status="rejected"),
        lambda b: b["canonical_provider_prompts"][0]["source_projection_receipt"].update(source_digest="0"*64),
        lambda b: b["canonical_provider_prompts"][-1].update(output_index=True),
        lambda b: b.update(fallback_used=True),
    ):
        broken = request.model_copy(deep=True)
        change(broken.metadata["llm_brain"])
        assert provider._brain_signed_provider_prompt(broken) == ""


@pytest.mark.parametrize("field,mutate", [
    ("output_index", lambda row: row.update(output_index=1)),
    ("output_index", lambda row: row.pop("output_index")),
    ("review_status", lambda row: row.update(review_status="pending")),
    ("review_status", lambda row: row.pop("review_status")),
    ("variation_execution_receipt", lambda row: row["variation_execution_receipt"].update(
        semantic_variation_axes=["irrelevant"], explanation="not for storage")),
    ("user_direction_integrity", lambda row: row.pop("user_direction_integrity")),
    ("user_direction_integrity", lambda row: row.update(user_direction_integrity={"status": "preserved"})),
    ("variation_execution_receipt", lambda row: row["variation_execution_receipt"].pop("owner")),
    ("retained_variation_elements", lambda row: row.update(retained_variation_elements=[{}])),
])
def test_second_candidate_stays_bound_to_its_own_prompt(monkeypatch, field, mutate):
    model, result = plan(monkeypatch, lambda rows: mutate(rows[1]))
    assert len(model.responses) == 1
    check_outlet(model, result, monkeypatch)
    brain = result.metadata["llm_brain"]
    assert [r["output_index"] for r in brain["canonical_provider_prompts"]] == [1, 2]
    assert all(BRIEF in r["prompt"] for r in brain["canonical_provider_prompts"])
    notes = brain["audit"]["prompt_validation"]
    assert any(n["field"] == field and n["output_index"] == 2 and n["action"] == "accepted" for n in notes)


@pytest.mark.parametrize("field,mutate,index", [
    ("output_count", lambda rows: rows.pop(), None),
    ("prompt", lambda rows: rows[1].update(prompt=" \t"), 2),
    ("review_status", lambda rows: rows[1].update(review_status="rejected"), 2),
    ("source_projection_receipt", lambda rows: rows[1]["source_projection_receipt"].update(output_index=1), 2),
    ("variation_execution_receipt", lambda rows: rows[1]["variation_execution_receipt"].update(contract_digest="0"*64), 2),
    ("user_direction_integrity", lambda rows: rows[1].update(user_direction_integrity={"status": "rejected"}), 2),
    ("variation_execution_receipt", lambda rows: rows[1].update(variation_execution_receipt={"output_index": True}), 2),
    ("variation_execution_receipt", lambda rows: rows[1].update(variation_execution_receipt={"owner": "other"}), 2),
    ("semantic_coverage", lambda rows: rows[1].update(semantic_coverage="incomplete"), 2),
])
def test_invalid_output_cannot_dispatch_and_keeps_both_attempts(monkeypatch, field, mutate, index):
    model, result = plan(monkeypatch, lambda rows: rows[0].update(prompt=""), mutate)
    assert result.status.value == "blocked" and len(model.responses) == 2
    assert result.planning_result is None
    failure = V3ProductApiService._generation_lifecycle_failure_from_runtime_result(result)
    assert failure["provider_request_started"] is False
    outcome = failure["remote_creative_brain_outcome"]
    assert outcome["reason_code"] == "remote_creative_brain_prompt_signoff_invalid"
    notes = outcome["prompt_validation"]
    assert [(n["attempt"], n["action"], n["field"], n.get("output_index")) for n in notes] == [
        (1, "retry", "prompt", 1), (2, "blocked", field, index),
    ]
    if field == "output_count":
        assert (notes[-1]["expected_count"], notes[-1]["actual_count"]) == (2, 1)
    tainted = deepcopy(outcome)
    tainted["prompt_validation"][0]["text"] = BRIEF
    tainted["prompt_validation"].append({"attempt": 2, "field": BRIEF, "action": "blocked"})
    public = V3ProductApiService._public_remote_brain_lifecycle_outcome(tainted)
    for record in [public, _doc277_safe_planning_failure_diagnostics(tainted)]:
        assert record["prompt_validation"] == notes
        assert BRIEF not in json.dumps(record, ensure_ascii=False)


def test_successful_repair_retains_the_original_failure(monkeypatch):
    model, result = plan(monkeypatch, lambda rows: rows[1].update(prompt=""), lambda rows: None)
    assert len(model.responses) == 2
    check_outlet(model, result, monkeypatch)
    audit = result.metadata["llm_brain"]["audit"]
    assert audit["canonical_prompt_signoff_recovery_succeeded"] is True
    assert audit["remote_brain_call_count"] == len(model.requests) == 3
    assert audit["prompt_validation"][0]["field"] == "prompt"
    assert audit["prompt_validation"][0]["output_index"] == 2


def test_surplus_explanations_and_unused_decisions_are_not_gates(monkeypatch):
    def extras(rows):
        row = rows[1]
        row["source_projection_receipt"]["comment"] = "untrusted"
        row["human_naturalness_decision"]["comment"] = "untrusted"
        row["professional_anchor_view_decision"] = {"annotation": "untrusted"}
        row["provider_admission_decision"] = "untrusted"
        row["retained_variation_elements"] = [{"notes": "untrusted"}]

    model, result = plan(monkeypatch, extras)
    assert len(model.responses) == 1
    check_outlet(model, result, monkeypatch)
    brain = result.metadata["llm_brain"]
    assert "untrusted" not in json.dumps(brain["canonical_provider_prompts"])
    assert {item["field"] for item in brain["audit"]["prompt_validation"]} >= {
        "human_naturalness_decision", "professional_anchor_view_decision", "provider_admission_decision",
        "source_projection_receipt", "retained_variation_elements",
    }


def test_ambiguous_index_order_does_not_reassign_prompts(monkeypatch):
    def reverse_indices(rows):
        rows[0]["output_index"], rows[1]["output_index"] = 2, 1

    model, result = plan(monkeypatch, reverse_indices)
    assert len(model.responses) == 2
    assert result.status.value == "blocked"
    notes = result.metadata["remote_creative_brain_outcome"]["prompt_validation"]
    assert notes[-1]["field"] == "output_index"


def test_incomplete_required_ownership_has_a_position_not_a_raw_exception(monkeypatch):
    def missing_required_field(rows):
        rows[1]["human_developmental_presence_decision"].pop("owner")

    model, result = plan(monkeypatch, missing_required_field)
    assert result.status.value == "blocked"
    outcome = V3ProductApiService._generation_lifecycle_failure_from_runtime_result(result)["remote_creative_brain_outcome"]
    assert outcome["prompt_validation"][-1]["field"] == "human_developmental_presence_decision"
    assert outcome["prompt_validation"][-1]["output_index"] == 2


def test_successful_repair_does_not_hide_normalization_on_attempt_two(monkeypatch):
    model, result = plan(monkeypatch, lambda rows: rows[1].update(prompt=""),
                         lambda rows: rows[1].pop("review_status"))
    check_outlet(model, result, monkeypatch)
    notes = result.metadata["llm_brain"]["audit"]["prompt_validation"]
    assert [(note["attempt"], note["action"]) for note in notes] == [(1, "retry"), (2, "accepted")]


def test_annotation_does_not_confer_permission_for_other_lanes(monkeypatch):
    model, result = plan(monkeypatch, lambda rows: rows[1].pop("review_status"))
    provider, request = check_outlet(model, result, monkeypatch)
    for mutate in (
        lambda brain: brain["canonical_provider_prompts"][0].pop("review_status"),
        lambda brain: brain["canonical_provider_prompts"][0].pop("user_direction_integrity"),
        lambda brain: brain["canonical_provider_prompts"][0]["variation_execution_receipt"].update(
            contract_version="other"),
        lambda brain: brain["audit"].pop("prompt_source_digest"),
    ):
        altered = request.model_copy(deep=True)
        mutate(altered.metadata["llm_brain"])
        assert provider._brain_signed_provider_prompt(altered) == ""


def test_unchanged_plan_needs_no_repairs(monkeypatch):
    model, result = plan(monkeypatch)
    assert len(model.responses) == 1
    check_outlet(model, result, monkeypatch)
    assert result.metadata["llm_brain"]["audit"]["remote_brain_call_count"] == len(model.requests) == 2
    assert not result.metadata["llm_brain"]["audit"].get("prompt_validation")


@pytest.mark.parametrize("mode,count,brief", [
    ("selection_candidates", 2, BRIEF),
    ("delivery_suite", 2, "Continue in the same studio with the same clothing and new camera angles."),
    ("delivery_suite", 4, "Extend the same scene across four consecutive photographs."),
    ("creative_exploration", 2, "Try two new visual treatments for the same ceramic vase and retain the brand."),
    ("format_layout_adaptation", 2, "Adapt the same poster to a portrait and a landscape format."),
    ("selection_candidates", 1, "Photograph the original vase on the same table."),
])
def test_reloaded_plan_keeps_the_same_output_order_and_text(monkeypatch, mode, count, brief):
    def omit_secondary_fields(rows):
        for field in ("output_index", "review_status", "compression_decision", "semantic_coverage",
                      "variation_execution_receipt", "user_direction_integrity"):
            rows[-1].pop(field, None)

    for changes in ((), (omit_secondary_fields,)):
        model, result = plan(monkeypatch, *changes, mode=mode, count=count, brief=brief)
        assert len(model.responses) == 1
        restored = type(result).model_validate_json(result.model_dump_json())
        assert restored.generation_result is None
        check_outlet(model, restored, monkeypatch)
        assert bool(restored.metadata["llm_brain"]["audit"].get("prompt_validation")) == bool(changes)
