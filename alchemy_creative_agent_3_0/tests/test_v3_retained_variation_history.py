from types import SimpleNamespace

import pytest

from alchemy_creative_agent_3_0.app.llm_brain.adapter import V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.llm_brain.contracts import BrainRunRequest
from alchemy_creative_agent_3_0.app.llm_brain.prompts import (
    _ANCHOR_VIEWPOINT_SHOTS, _first_suite_anchor_shot_instruction, build_anthropic_structured_output,
)
from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainPromptContractInvalid
from alchemy_creative_agent_3_0.app.project_mode.contracts import ProjectOutputSelectionStateValue
from alchemy_creative_agent_3_0.app.project_mode.service import V3ProjectModeService
from alchemy_creative_agent_3_0.app.variation_history import axis_for, validate_variation_elements


def row(**elements):
    return {"retained_variation_elements": [{"axis": axis, "value": value} for axis, value in elements.items()]}


@pytest.mark.parametrize("dimension", ["viewpoint", "camera_angle", "context", "pose", "layout", "concept", "presentation"])
def test_new_combination_does_not_allow_reusing_one_element(dimension):
    with pytest.raises(ValueError, match="reused"):
        validate_variation_elements(
            [row(**{dimension: "A NORTH-view", "framing": "a new framing"})],
            {"used": {dimension: ["a_north_view"]}}, required_axes=[{dimension}],
        )


def test_duplicate_within_batch_even_with_different_angle_and_missing_axis():
    rows = [row(viewpoint="near gate", context="maple courtyard"),
            row(viewpoint="far gate", context="Maple-Courtyard")]
    with pytest.raises(ValueError, match="context=maple_courtyard"):
        validate_variation_elements(rows, {}, required_axes=[{"viewpoint", "context"}] * 2)
    with pytest.raises(ValueError, match="missing assigned"):
        validate_variation_elements([row(viewpoint="far gate")], {}, required_axes=[{"context"}])
    assert axis_for("format_square") == "layout"


def test_project_history_excludes_only_explicitly_removed_and_non_deliveries():
    def record(oid, mode="delivery_suite", **elements):
        return SimpleNamespace(output_id=oid, created_at="1", preview_url=f"/images/{oid}", metadata={
            "mode_role_recipe": {"role_key": oid, "metadata": {"mode": mode}},
            **row(**elements),
        })

    def state(oid, removed=False, note=None):
        return SimpleNamespace(output_id=oid, selection_state=ProjectOutputSelectionStateValue.UNSELECTED,
                               metadata={"removed_from_project_results": removed}, selection_note=note)

    initial = record("a", viewpoint="opposite_side", context="garden")
    second = record("b", context="garden", camera_angle="raised")
    legacy = record("legacy")
    legacy.metadata["final_provider_prompt"] = _ANCHOR_VIEWPOINT_SHOTS[2][1] + " Keep the same person."
    records = {
        "one": [initial, second, record("retry", viewpoint="wrong")],
        "two": [legacy, record("c", viewpoint="behind_column"), record("concept", "creative_exploration", concept="noir")],
        "pending": [record("pending", context="not-delivered")],
    }
    final_ids = {"one": ["a", "b"], "two": ["legacy", "c", "concept"], "pending": []}
    service = V3ProjectModeService.__new__(V3ProjectModeService)
    service.product_service = SimpleNamespace(
        output_store=SimpleNamespace(list_by_job=lambda j: records[j]),
        get_job=lambda j: SimpleNamespace(status="generated", metadata={
            "final_delivery": {"delivery_gate_applies": True, "automatic_delivery_available": True},
            "post_generation_review": {"recommended_output_ids": final_ids[j]},
        }),
    )
    project = SimpleNamespace(job_ids=list(records), selected_output_states=[state("a"), state("c", True)])

    def history(mode):
        elements = {}
        service._project_general_suite_delivery_history(project=project, mode=mode, retained_elements=elements)
        return elements

    assert history("delivery_suite") == {
        "viewpoint": {"opposite_side", "lowered_same_side"}, "context": {"garden"}, "camera_angle": {"raised"},
    }
    assert history("creative_exploration") == {"concept": {"noir"}}
    project.selected_output_states[0] = state("a", True)
    assert history("delivery_suite")["context"] == {"garden"}
    project.selected_output_states.append(state("b", note="用户从当前项目成果中移除了这张图。"))
    assert history("delivery_suite") == {"viewpoint": {"lowered_same_side"}}
    assert history("selection_candidates") == {}
    assert history("format_layout_adaptation") == {}


def test_auto_anchor_uses_project_history_to_choose_unused_existing_shot():
    context = {"delivery_suite_generated_anchor": True,
               "retained_variation_history": {"used": {"viewpoint": ["opposite_side", "raised_same_side"]}}}
    assert _first_suite_anchor_shot_instruction(context, ("viewpoint",)) == _ANCHOR_VIEWPOINT_SHOTS[2][1]


@pytest.mark.parametrize("mode", ["delivery_suite", "creative_exploration", "selection_candidates", "format_layout_adaptation"])
def test_finalizer_checks_history_and_claude_wire_keeps_typed_elements(mode):
    request = BrainRunRequest(user_input="A portrait in a garden.", stage="provider_prompt_finalize",
                              scenario_id="general_creative", template_id="general_template", requested_image_count=1,
                              metadata={"canonical_prompt_context": {
                                  "retained_variation_history": {"mode": mode, "used": {"context": ["maple_garden"]}},
                              }})
    _, wire, _ = build_anthropic_structured_output(request)
    wire_items = wire["schema"]["properties"]["canonical_provider_prompts"]["items"]
    assert "retained_variation_elements" in wire_items["required"]
    assert "retained_variation_elements" in wire_items["properties"]
    adapter = V3LLMBrainAdapter(provider=SimpleNamespace(provider="anthropic", model="test"))
    output = {"output_index": 1, "prompt": "Photograph a person in a courtyard.",
              "review_status": "approved", **row(context="Maple garden")}
    prompts, audit = adapter._validate_finalizer_response(request, {"canonical_provider_prompts": [output]}, {}, 1)
    assert prompts[0].prompt == output["prompt"]
    assert not prompts[0].retained_variation_elements
    assert audit["prompt_validation"] == [{
        "field": "retained_variation_elements", "output_index": 1,
        "action": "accepted", "reason": "duplicate", "attempt": 1,
    }]
    output.update(row(context="bamboo courtyard"))
    prompts, _ = adapter._validate_finalizer_response(request, {"canonical_provider_prompts": [output]}, {}, 1)
    assert prompts[0].retained_variation_elements[0].value == "bamboo courtyard"


@pytest.mark.parametrize("bad", [
    {}, {"retained_variation_elements": None}, {"retained_variation_elements": []},
    {"retained_variation_elements": [{"axis": "context", "value": "garden"}, {}]},
    {"retained_variation_elements": [{"axis": "context", "value": "garden"}] * 9},
    row(context="garden", viewpoint="north"),
])
def test_bad_annotation_does_not_reserve_a_direction_for_another_output(bad):
    request = BrainRunRequest(
        user_input="Show two possible venues.", stage="provider_prompt_finalize",
        scenario_id="general_creative", template_id="general_template", requested_image_count=2,
        metadata={"canonical_prompt_context": {"retained_variation_history": {
            "mode": "selection_candidates", "used": {"viewpoint": ["north"]},
        }}},
    )
    adapter = V3LLMBrainAdapter(provider=SimpleNamespace(provider="anthropic", model="test"))
    rows = [
        {"output_index": 1, "prompt": "A stone terrace.", "review_status": "approved", **bad},
        {"output_index": 2, "prompt": "A shaded garden.", "review_status": "approved", **row(context="garden")},
    ]
    prompts, audit = adapter._validate_finalizer_response(request, {"canonical_provider_prompts": rows}, {}, 1)
    assert not prompts[0].retained_variation_elements
    assert prompts[1].retained_variation_elements[0].value == "garden"
    assert [x.prompt for x in prompts] == [x["prompt"] for x in rows]
    assert [note["output_index"] for note in audit["prompt_validation"]] == [1]
    assert rows[0].get("retained_variation_elements") == bad.get("retained_variation_elements")



def test_three_successive_two_image_batches_refresh_and_release_last_use():
    saved = {}
    batches = [
        [row(viewpoint="front", context="gate"), row(viewpoint="west", context="pond")],
        [row(viewpoint="east", context="courtyard"), row(viewpoint="overhead", context="terrace")],
        [row(viewpoint="rear", context="path"), row(viewpoint="low", context="veranda")],
    ]

    def occupied():
        used = {}
        from alchemy_creative_agent_3_0.app.variation_history import element_key, retained_elements_from_output
        for output in saved.values():
            for element in retained_elements_from_output(output, known_shot=None):
                used.setdefault(element.axis, set()).add(element_key(element.value))
        return {"mode": "delivery_suite", "used": used}

    for batch_index, batch in enumerate(batches):
        validate_variation_elements(batch, occupied(), required_axes=[{"viewpoint", "context"}] * 2)
        saved.update({(batch_index, i): output for i, output in enumerate(batch)})

    for old in batches:
        with pytest.raises(ValueError, match="reused"):
            validate_variation_elements(old, occupied(), required_axes=[{"viewpoint", "context"}] * 2)
    del saved[(1, 0)]
    validate_variation_elements([row(viewpoint="east", context="courtyard")], occupied(),
                                required_axes=[{"viewpoint", "context"}])
    with pytest.raises(ValueError, match="reused"):
        validate_variation_elements([row(viewpoint="east", context="gate")], occupied(),
                                    required_axes=[{"viewpoint", "context"}])


def test_known_shot_cannot_be_renamed_in_receipt():
    from alchemy_creative_agent_3_0.app.variation_history import fixed_shot_element

    with pytest.raises(ValueError, match="known shot"):
        validate_variation_elements(
            [row(viewpoint="new_label_for_old_opposite_side")], {}, required_axes=[{"viewpoint"}],
            fixed_shots=[fixed_shot_element("opposite_side")],
        )



def test_fixed_choices_do_not_need_fake_variation_and_unassigned_axes_are_rejected():
    validate_variation_elements(
        [row(viewpoint="south")], {}, required_axes=[{"viewpoint", "context"}],
    )
    with pytest.raises(ValueError, match="unassigned"):
        validate_variation_elements(
            [row(viewpoint="south", palette="cyan")], {}, required_axes=[{"viewpoint", "context"}],
        )


def test_existing_anchor_catalogue_can_reopen_direction_after_deletion():
    used = [key for key, _ in _ANCHOR_VIEWPOINT_SHOTS]
    context = {"delivery_suite_generated_anchor": True,
               "retained_variation_history": {"used": {"viewpoint": used}}}
    with pytest.raises(BrainPromptContractInvalid, match="No unused first-shot direction"):
        _first_suite_anchor_shot_instruction(context, ("viewpoint",))
    context["retained_variation_history"]["used"]["viewpoint"] = used[1:]
    assert _first_suite_anchor_shot_instruction(context, ("viewpoint",)) == _ANCHOR_VIEWPOINT_SHOTS[0][1]



def test_ordinary_auto_single_does_not_enable_history_but_explicit_mode_does():
    from types import SimpleNamespace
    from alchemy_creative_agent_3_0.app.scenario_runtime.runtime import ScenarioRuntime

    history = {"mode": "delivery_suite", "used": {"context": ["courtyard"]}}
    projection = {"scenario_id": "general_creative", "template_id": "general_template", "effective_image_count": 1}
    base = {
        "effective_variation_mode": "delivery_suite",
        "project_context_snapshot": {"general_suite_role_plan": {"metadata": {
            "retained_variation_history": history,
        }}},
    }
    def compose(mode_source):
        return ScenarioRuntime._canonical_prompt_context(
            SimpleNamespace(metadata={**base, "variation_mode_source": mode_source}, uploaded_assets=[]),
            SimpleNamespace(dependency_order=[]),
            SimpleNamespace(envelope_id="envelope", execution_fingerprint="fingerprint"),
            SimpleNamespace(ledger_id="ledger", provider_projection=projection),
            SimpleNamespace(image_set_plan=SimpleNamespace(shot_plan=[]), visual_task_profile=None),
        )

    assert "retained_variation_history" not in compose("auto")
    assert compose("manual")["retained_variation_history"] == history
