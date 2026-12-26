import base64
import json
import sys
from types import SimpleNamespace
from io import BytesIO
from pathlib import Path

import pytest

from alchemy_creative_agent_3_0.app.generation_router import GenerationRequest, ProductionImageGenerationProvider
from alchemy_creative_agent_3_0.app.llm_brain import BrainRunRequest, V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.llm_brain.fallback import build_fallback_result
from alchemy_creative_agent_3_0.app.llm_brain.providers import (
    BrainCreativeExplorationRepairExhausted,
    BrainPolicyRefusalError,
    BrainProviderUnavailable,
    BrainInvalidJsonResponse,
    BrainOutputTruncated,
    BrainProtocolMismatchError,
    V3LLMBrainProvider,
    pop_transport_receipt,
)
from alchemy_creative_agent_3_0.app.llm_brain.prompts import (
    build_anthropic_structured_output,
    build_remote_payload,
    restore_anthropic_structured_output,
)
from alchemy_creative_agent_3_0.app.product_api import ProductJobStatusValue, V3GeneratedOutputStore
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
from alchemy_creative_agent_3_0.app.project_mode import PersistentProjectStore
from alchemy_creative_agent_3_0.app.scenario_runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.shared_capabilities.activation import photography_capability_policy
from alchemy_creative_agent_3_0.app.schemas import (
    AssetSpec,
    AssetType,
    ConditionPlan,
    GenerationPlan,
    Platform,
    PromptCompilationResult,
    ProviderStrategy,
)
from app.schemas import ImageGenerationResult


def _png_base64(width: int = 80, height: int = 80) -> str:
    from PIL import Image

    image = Image.new("RGB", (width, height), color=(80, 120, 160))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _write_reference(path: Path) -> Path:
    path.write_bytes(base64.b64decode(_png_base64()))
    return path


@pytest.mark.parametrize(
    ("scope", "new_shot", "first_prompt", "accepted"),
    [
        (True, None, "Photograph her leaning against the pole from the side.", False),
        (True, "Use the same side view with her back against the pole.", "Use the same side view with her back against the pole.\nRainy alley.", False),
        (True, "Photograph her from the front, with one hand on the pole.", "Photograph her leaning against the pole from the side.", False),
        (True, "Photograph her from the front, with one hand on the pole.", "Photograph her from the front, with one hand on the pole.\nKeep the silver glasses and rainy alley.", True),
        (True, "Photograph her from the front, with one hand on the pole.", "Photograph her from the front, with one hand on the pole. Keep the silver glasses and rainy alley.", True),
        (True, "正面から撮り、片手をポールに添える。", "正面から撮り、片手をポールに添える。銀縁眼鏡と雨の路地はそのまま。", True),
        (True, "Show her from the front", "Show her from the front only as an inset; the main image preserves the old side shot.", False),
        (False, None, "Photograph her leaning against the pole from the side.", True),
        pytest.param(
            "anchor_viewpoint",
            "Three-quarter side view of the woman leaning against the metal pole, her torso turned left while her head swivels back toward camera with chin lowered, gazing up through her silver rectangular glasses.",
            "Three-quarter side view of the woman leaning against the metal pole, her torso turned left while her head swivels back toward camera with chin lowered, gazing up through her silver rectangular glasses.",
            False,
            id="reject-live-anchor-paraphrase",
        ),
        pytest.param(
            "anchor_viewpoint",
            "Move the camera to the other side of the subject relative to the selected continuation reference, making the previously far side the near side of the new shot.",
            "Move the camera to the other side of the subject relative to the selected continuation reference, making the previously far side the near side of the new shot. Keep the silver glasses and rainy alley.",
            True,
            id="accept-opposite-view-in-signed-prompt",
        ),
        pytest.param(
            "anchor_pose",
            "Turn the subject itself by a visible quarter turn from the anchor pose while keeping the anchor's camera position.",
            "Turn the subject itself by a visible quarter turn from the anchor pose while keeping the anchor's camera position. Keep the silver glasses and rainy alley.",
            True,
            id="accept-changed-contact-and-silhouette",
        ),
        pytest.param(
            "anchor_raised",
            "Keep the anchor's camera side but raise the camera well above the subject and aim down at a clear oblique angle.",
            "Keep the anchor's camera side but raise the camera well above the subject and aim down at a clear oblique angle. Keep the silver glasses and rainy alley.",
            True,
            id="accept-unused-camera-position",
        ),
        pytest.param(
            "anchor_raised",
            "Move the camera to the other side of the subject relative to the selected continuation reference, making the previously far side the near side of the new shot.",
            "Move the camera to the other side of the subject relative to the selected continuation reference, making the previously far side the near side of the new shot. Keep the rainy alley.",
            False,
            id="reject-already-delivered-camera-position",
        ),
    ],
)
def test_finalizer_binds_first_suite_continuation_shot_to_actual_prompt(
    monkeypatch, scope, new_shot, first_prompt, accepted
) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import adapter as brain_adapter
    from alchemy_creative_agent_3_0.app.llm_brain import prompts as brain_prompts
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
        VariationExecutionContract,
        VariationExecutionOutput,
    )

    anchored = scope in ("anchor_viewpoint", "anchor_pose", "anchor_raised")
    contract = VariationExecutionContract.model_construct(
        contract_version="v3_general_variation_execution_v1",
        contract_digest="a" * 64,
        mode="delivery_suite",
        requested_image_count=2,
        preserve_subject=True,
        preserve_style=True,
        outputs=[
            VariationExecutionOutput(
                output_index=1,
                output_purpose="primary_presentation",
                variation_axes=["viewpoint"] if scope in ("anchor_viewpoint", "anchor_raised") else ["pose"],
            ),
            VariationExecutionOutput(output_index=2, output_purpose="detail_focus", variation_axes=["framing"]),
        ],
    )
    response = {
        "canonical_provider_prompts": [
            {
                "output_index": index,
                "prompt": prompt,
                "review_status": "approved",
                "user_direction_integrity": {
                    "contract_version": "v3_user_direction_integrity_v1",
                    "status": "rewritten",
                    "owner": "remote_v3_llm_brain",
                },
                "variation_execution_receipt": {
                    "contract_version": contract.contract_version,
                    "contract_digest": contract.contract_digest,
                    "output_index": index,
                    "status": "approved",
                    "owner": "remote_v3_llm_brain",
                },
            }
            for index, prompt in enumerate((first_prompt, "Frame a detail of her silver glasses and rain droplets."), 1)
        ],
    }
    if new_shot is not None and (not anchored or not accepted):
        response["first_continuation_shot"] = {
            "baseline": "Use the same side view with her back against the pole.",
            "direction": new_shot,
        }
    request = BrainRunRequest(
        user_input="Keep the silver glasses and rainy alley. Photograph her sideways with her back against the pole.",
        stage="provider_prompt_finalize",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=2,
        metadata={
            "canonical_prompt_context": {
                "delivery_suite_continuation": bool(scope),
                "delivery_suite_generated_anchor": anchored,
                "delivery_suite_used_anchor_shots": ["opposite_side"] if scope == "anchor_raised" else [],
            },
            "require_lossless_user_direction": True,
        },
    )
    monkeypatch.setattr(brain_adapter, "_enabled", lambda: True)
    monkeypatch.setattr(V3LLMBrainAdapter, "_activation_scope_enabled", lambda self, request: True)
    monkeypatch.setattr(brain_adapter, "_validate_finalizer_request_contract", lambda request: None)
    monkeypatch.setattr(brain_adapter, "_general_variation_execution_contract_for_request", lambda request: contract)
    provider = SimpleNamespace(
        provider="anthropic",
        model="test",
        availability=lambda **kwargs: {"available": True},
        run=lambda request: response,
    )
    adapter = V3LLMBrainAdapter(provider=provider)
    if not accepted:
        with pytest.raises(brain_adapter.BrainPromptContractInvalid, match="continuation shot") as failure:
            adapter.finalize_canonical_provider_prompts(request)
        audit = adapter.provider_failure_audit(failure.value, stage=request.stage)
        assert audit["remote_brain_finalizer_lifecycle"]["failure_code"] == "continuation_shot_invalid"
        return
    signed, audit = adapter.finalize_canonical_provider_prompts(request)
    assert signed[0].prompt == first_prompt
    assert audit.get("first_continuation_shot_direction") == new_shot
    monkeypatch.setattr(brain_prompts, "_validated_general_variation_contract_for_finalizer", lambda *_: contract)
    body, structured, _ = build_anthropic_structured_output(request)
    payload = json.loads(body)
    assert ("first_continuation_shot" in payload["return_schema"]) is (bool(scope) and not anchored)
    assert ("first_continuation_shot" in structured["schema"]["required"]) is (bool(scope) and not anchored)
    assert ("supersede the conflicting baseline" in payload["user_direction_contract"]) is bool(scope)
    if anchored:
        assert new_shot in payload["remote_response_contract"]


@pytest.mark.parametrize(
    ("mode", "suite_mode", "with_history", "exposes_history"),
    [
        ("creative_exploration", "creative_exploration", True, True),
        ("creative_exploration", "creative_exploration", False, False),
        ("creative_exploration", "delivery_suite", True, False),
        ("delivery_suite", "creative_exploration", True, False),
        ("selection_candidates", "creative_exploration", True, False),
        ("format_layout_adaptation", "creative_exploration", True, False),
    ],
)
def test_real_brain_planning_uses_delivered_concepts_only_for_creative_exploration(
    mode, suite_mode, with_history, exposes_history,
) -> None:
    history = {
        "delivered_one": "A woman in silver glasses leans on a pole in a cool rain-soaked alley.",
        "delivered_two": "A profile view of the same woman leaning on the pole in the same cool rainy alley.",
    } if with_history else {}
    request = V3LLMBrainAdapter().build_request(
        user_input="Keep the same person and silver glasses in the rainy-alley project.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={
            "require_real_images": True,
            "requested_image_count": 2,
            "variation_mode_override": mode,
            "project_context_snapshot": {
                "general_suite_role_plan": {
                    "variation_mode": suite_mode,
                    "metadata": {"creative_exploration_history": history},
                },
            },
        },
    )

    payload = json.loads(build_remote_payload(request))

    assert payload["user_input"] == request.user_input
    if exposes_history:
        assert payload["creative_exploration_history"] == history
        assert "image_set_plan.shot_plan" in payload["creative_exploration_instructions"]
        assert "not a new concept" in payload["creative_exploration_instructions"]
    else:
        assert "creative_exploration_history" not in payload
        assert "creative_exploration_instructions" not in payload


@pytest.mark.parametrize(
    ("mismatch", "count"),
    [
        (None, 1), (None, 2), ("missing", 2), ("old_treatment", 2), ("wrong_output", 2),
        ("same_batch", 2), ("role_only", 2), ("wrong_concept_axis", 2),
        ("camera_only_receipt", 2), ("preserved_old_treatment", 2),
    ],
)
def test_creative_exploration_finalizer_uses_delivered_concept_evidence(monkeypatch, mismatch, count) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import adapter as brain_adapter
    from alchemy_creative_agent_3_0.app.llm_brain import prompts as brain_prompts
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
        VariationExecutionContract,
        VariationExecutionOutput,
    )

    contract = VariationExecutionContract.model_construct(
        contract_version="v3_general_variation_execution_v1",
        contract_digest="a" * 64,
        mode="creative_exploration",
        requested_image_count=2,
        preserve_style=False,
        outputs=[
            VariationExecutionOutput(output_index=1, output_purpose="creative_direction", variation_axes=["concept", "palette"]),
            VariationExecutionOutput(output_index=2, output_purpose="creative_direction", variation_axes=["context"]),
        ],
    )
    history = {
        "delivered_editorial": "Use a red studio background and an editorial cut-paper layout.",
        "delivered_night": "Place the subject in a shadowy alley with stark backlighting.",
    }
    directions = [
        "Render the scene as a bright cyanotype with white botanical silhouettes.",
        "Stage the subject inside a miniature paper theatre with layered painted scenery.",
    ][:count]
    request = BrainRunRequest(
        user_input=(
            "Keep the same adult subject and silver-rimmed glasses. The previous portrait is a vertical "
            "photograph in a cool rainy alley, leaning against a pole with hard white light."
        ),
        stage="provider_prompt_finalize", scenario_id="general_creative", template_id="general_template",
        requested_image_count=count, metadata={
            "canonical_prompt_context": {
                "creative_exploration_history": history,
                "brain_draft_directions": [
                    {"output_index": index, "direction": direction}
                    for index, direction in enumerate(directions, 1)
                ],
            },
            "require_lossless_user_direction": True,
        },
    )
    response = {
        "canonical_provider_prompts": [
            {
                "output_index": index,
                "prompt": f"Keep the same recognizable adult subject and silver-rimmed glasses. {direction}",
                "review_status": "approved",
                "user_direction_integrity": {
                    "contract_version": "v3_user_direction_integrity_v1",
                    "status": "rewritten", "owner": "remote_v3_llm_brain",
                },
                "variation_execution_receipt": {
                    "contract_version": contract.contract_version, "contract_digest": contract.contract_digest,
                    "output_index": index, "status": "approved", "owner": "remote_v3_llm_brain",
                },
            }
            for index, direction in enumerate(directions, 1)
        ],
        "creative_exploration_contrasts": {
            str(index): {
                "delivered_output_id": output_id,
                "changed_dimension": ("visual_style", "scene_story")[index - 1],
            }
            for index, output_id in enumerate(list(history)[:count], 1)
        },
    }
    contrasts = response["creative_exploration_contrasts"]
    if mismatch == "missing":
        response.pop("creative_exploration_contrasts")
    elif mismatch == "old_treatment":
        response["canonical_provider_prompts"][0]["prompt"] = history["delivered_night"].upper()
    elif mismatch == "wrong_output":
        contrasts["1"]["delivered_output_id"] = "not_formally_delivered"
    elif mismatch == "same_batch":
        response["canonical_provider_prompts"][1]["prompt"] = response["canonical_provider_prompts"][0]["prompt"]
    elif mismatch == "role_only":
        contrasts["1"]["changed_dimension"] = "role"
    elif mismatch == "wrong_concept_axis":
        contrasts["2"]["changed_dimension"] = "lighting_palette"
    elif mismatch == "camera_only_receipt":
        contract = contract.model_copy(update={"outputs": [
            contract.outputs[0].model_copy(update={"variation_axes": ("viewpoint", "pose")}),
            contract.outputs[1],
        ]})
    elif mismatch == "preserved_old_treatment":
        response["canonical_provider_prompts"][0]["prompt"] = (
            "A woman in silver glasses remains leaning against a metal pole in the same cold, rain-soaked alley "
            "at night, but now she raises her arm and turns toward a new camera angle."
        )
        response["canonical_provider_prompts"][0]["user_direction_integrity"]["status"] = "preserved"

    if count == 1:
        response["canonical_provider_prompts"][0].pop("variation_execution_receipt")
    frozen_contract = contract if count > 1 else None
    monkeypatch.setattr(brain_adapter, "_enabled", lambda: True)
    monkeypatch.setattr(V3LLMBrainAdapter, "_activation_scope_enabled", lambda self, request: True)
    monkeypatch.setattr(brain_adapter, "_validate_finalizer_request_contract", lambda request: None)
    monkeypatch.setattr(brain_adapter, "_general_variation_execution_contract_for_request", lambda request: frozen_contract)
    adapter = V3LLMBrainAdapter(provider=SimpleNamespace(
        provider="anthropic", model="test", availability=lambda **_: {"available": True},
        run=lambda request: response,
    ))
    if mismatch:
        with pytest.raises(brain_adapter.BrainPromptContractInvalid, match="creative exploration") as rejected:
            adapter.finalize_canonical_provider_prompts(request)
        if mismatch == "wrong_concept_axis":
            assert rejected.value.feedback == {"output_index": 2, "reason": "dimension_not_allowed"}
        if mismatch == "preserved_old_treatment":
            assert rejected.value.feedback == {"output_index": 1, "reason": "treatment_not_rewritten"}
        return

    signed, audit = adapter.finalize_canonical_provider_prompts(request)
    assert audit["creative_exploration_contrasts_signed"] is True
    assert [prompt.prompt for prompt in signed] == [row["prompt"] for row in response["canonical_provider_prompts"]]
    assert all(
        direction in prompt.prompt and not prompt.prompt.startswith(direction)
        for prompt, direction in zip(signed, directions)
    )
    monkeypatch.setattr(brain_prompts, "_validated_general_variation_contract_for_finalizer", lambda *_: frozen_contract)
    body, structured, _ = build_anthropic_structured_output(request)
    payload = json.loads(body)
    assert payload["frozen_render_context"]["creative_exploration_history"] == history
    assert [item["direction"] for item in payload["frozen_render_context"]["brain_draft_directions"]] == directions
    assert "matching brain_draft_directions entry" in payload["remote_response_contract"]
    assert "creative_exploration_contrasts" in structured["schema"]["required"]
    contrast_schema = structured["schema"]["properties"]["creative_exploration_contrasts"]
    assert contrast_schema["required"] == [str(index) for index in range(1, count + 1)]
    assert contrast_schema["additionalProperties"] is False
    for output_key, output_schema in contrast_schema["properties"].items():
        assert set(output_schema["required"]) == {"delivered_output_id", "changed_dimension"}
        assert output_schema["properties"]["changed_dimension"]["enum"] == (
            ["visual_style", "scene_story", "lighting_palette", "visual_hierarchy"] if count == 1
            else ["visual_style", "lighting_palette"] if output_key == "1" else ["scene_story"]
        )
    assert payload["user_input"] == request.user_input
    assert "protected_user_direction" not in payload
    assert "Preserve fixed facts" in payload["user_direction_contract"]
    assert "inherited treatment as a baseline, not a lock" in payload["user_direction_contract"]
    assert "Every item must include user_direction_integrity" in payload["remote_response_contract"]
    assert "Do not require a camera-side change." in payload["remote_response_contract"]
    assert structured["schema"]["properties"]["canonical_provider_prompts"]["items"]["properties"][
        "user_direction_integrity"
    ]["properties"]["status"]["enum"] == ["rewritten"]
    ordinary = request.model_copy(update={"metadata": {"require_lossless_user_direction": True}})
    _, ordinary_structured, _ = build_anthropic_structured_output(ordinary)
    ordinary_item = ordinary_structured["schema"]["properties"]["canonical_provider_prompts"]["items"]
    assert ordinary_item["properties"]["user_direction_integrity"]["properties"]["status"]["enum"] == [
        "preserved", "rewritten",
    ]


@pytest.mark.parametrize("claude_result,kimi_result,expected_calls", [
    ("valid", "unused", [False]),
    ("wrong_axis", "valid", [False, True]),
    ("wrong_slot", "valid", [False, True]),
    ("bad_receipt", "valid", [False, True]),
    ("wrong_axis", "wrong_axis", [0, 1, 2]),
        ("refused", "unused", [False]),
])
def test_creative_exploration_targets_only_rejected_output(monkeypatch, claude_result, kimi_result, expected_calls):
    from copy import deepcopy
    from alchemy_creative_agent_3_0.app.llm_brain import adapter as brain_adapter
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
        VariationExecutionContract, VariationExecutionOutput,
    )

    contract = VariationExecutionContract.model_construct(
        contract_version="v3_general_variation_execution_v1", mode="creative_exploration",
        requested_image_count=2, preserve_style=False,
        outputs=(
            VariationExecutionOutput(output_index=1, output_purpose="creative_direction", variation_axes=["concept"]),
            VariationExecutionOutput(output_index=2, output_purpose="creative_direction", variation_axes=["context"]),
        ),
    )
    contract = contract.model_copy(update={"contract_digest": contract.computed_digest()})
    context = {
        "creative_exploration_history": {"delivered": "A previously delivered charcoal scene."},
        "variation_execution_contract": contract.model_dump(mode="json"),
        "variation_execution_contract_required": True,
        "frozen_binding": {"variation_execution_contract": {
            "contract_version": contract.contract_version, "contract_digest": contract.contract_digest,
        }},
    }
    request = BrainRunRequest(
        user_input="Explore new illustrations of the same subject.", stage="provider_prompt_finalize",
        scenario_id="general_creative", template_id="general_template", requested_image_count=2,
        metadata={"canonical_prompt_context": context},
    )
    original = {
        "canonical_provider_prompts": [
            {"output_index": index, "prompt": prompt, "review_status": "approved", "variation_execution_receipt": {
                "contract_version": contract.contract_version, "contract_digest": contract.contract_digest,
                "output_index": index, "status": "approved", "owner": "remote_v3_llm_brain",
            }}
            for index, prompt in enumerate(("Keep this approved embroidered illustration exactly.",
                                            "A proposed treatment with an unsigned change of style."), 1)
        ],
        "creative_exploration_contrasts": {
            "1": {"delivered_output_id": "delivered", "changed_dimension": "visual_style"},
            "2": {"delivered_output_id": "delivered", "changed_dimension": "visual_style"},
        },
    }
    saved_row = deepcopy(original["canonical_provider_prompts"][0])
    fixed_text = "Place the same subject in a handmade paper theatre scene."
    calls = []
    full_calls = []
    wire_payloads = []

    def full_call(unchanged):
        full_calls.append(unchanged)
        return deepcopy(original)

    def run_repair(repair, *, candidate_index):
        calls.append(candidate_index)
        model_payload = json.loads(build_remote_payload(repair))
        wire_payloads.append(model_payload)
        assert repair.requested_image_count == 2
        assert repair.metadata == request.metadata
        assert model_payload["response_output_indices"] == [2]
        assert model_payload["creative_exploration_repair"]["rejected_outputs"] == {
            "2": {"reason": "dimension_not_allowed", "allowed_dimensions": ["scene_story"]},
        }
        assert model_payload["creative_exploration_repair"]["retained_prompts"] == {"1": saved_row["prompt"]}
        assert set(model_payload["return_schema"]["creative_exploration_contrasts"]) == {"2"}
        _, wire, _ = build_anthropic_structured_output(repair)
        shapes = wire["schema"]["properties"]
        assert shapes["canonical_provider_prompts"]["items"]["properties"]["output_index"]["enum"] == [2]
        assert shapes["creative_exploration_contrasts"]["required"] == ["2"]

        result = kimi_result if candidate_index else claude_result
        if result == "refused":
            raise BrainPolicyRefusalError("Provider refused")
        row = deepcopy(original["canonical_provider_prompts"][1])
        row["prompt"] = fixed_text
        if result == "wrong_slot":
            row["output_index"] = 1
        if result == "bad_receipt":
            row["variation_execution_receipt"]["output_index"] = 1
        dimension = "visual_style" if result == "wrong_axis" else "scene_story"
        return {"canonical_provider_prompts": [row], "creative_exploration_contrasts": {
            "2": {"delivered_output_id": "delivered", "changed_dimension": dimension},
        }}

    monkeypatch.setattr(brain_adapter, "_enabled", lambda: True)
    monkeypatch.setattr(V3LLMBrainAdapter, "_activation_scope_enabled", lambda *_: True)
    monkeypatch.setattr(brain_adapter, "_validate_finalizer_request_contract", lambda _request: None)
    finalizer = V3LLMBrainAdapter(provider=SimpleNamespace(
        provider="anthropic", model="claude-sonnet-5-5", availability=lambda **_: {"available": True},
        run=full_call, run_targeted_exploration_repair=run_repair,
    ))

    if claude_result == "refused":
        with pytest.raises(BrainPolicyRefusalError):
            finalizer.finalize_canonical_provider_prompts(request)
    elif kimi_result == "wrong_axis":
        with pytest.raises(BrainCreativeExplorationRepairExhausted):
            finalizer.finalize_canonical_provider_prompts(request)
    else:
        signed, audit = finalizer.finalize_canonical_provider_prompts(request)
        assert [row.prompt for row in signed] == [saved_row["prompt"], fixed_text]
        saved_receipt = saved_row["variation_execution_receipt"]
        assert signed[0].variation_execution_receipt.model_dump(mode="json", include=set(saved_receipt)) == saved_receipt
        assert audit["creative_exploration_repaired_output_indices"] == [2]
        assert audit["creative_exploration_repair_used_kimi"] is expected_calls[-1]
        assert audit["remote_brain_call_count"] == 1 + len(expected_calls)
    assert full_calls == [request]
    assert request._creative_exploration_repair is None
    assert calls == expected_calls
    assert all(payload == wire_payloads[0] for payload in wire_payloads)


@pytest.fixture
def generic_brain_gateway(monkeypatch):
    # These tests assert generic provider model names, independent of any
    # developer's configured gateway-specific Claude alias.
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")


@pytest.mark.usefixtures("generic_brain_gateway")
@pytest.mark.parametrize(("primary", "stage", "has_history", "require_real_images", "expected"), [
    ("claude-sonnet-5-5", "provider_prompt_finalize", True, True, "claude-sonnet-5-5-alchemy-structured"),
    ("claude-sonnet-5-5", "provider_prompt_finalize", False, True, "claude-sonnet-5-5-alchemy-structured"),
    ("claude-sonnet-5-5", "plan", True, True, "claude-sonnet-5-5-alchemy-structured"),
    ("claude-sonnet-5-5", "plan", False, True, "claude-sonnet-5-5-alchemy-structured"),
    ("claude-sonnet-5-5", "plan", False, False, "claude-sonnet-5-5"),
    ("claude-sonnet-5-5", "provider_prompt_human_naturalness_resign", True, True, "claude-sonnet-5-5"),
    ("kimi-k3", "provider_prompt_finalize", True, True, "claude-sonnet-5-5-alchemy-structured"),
    ("kimi-k3", "plan", False, True, "claude-sonnet-5-5-alchemy-structured"),
])
def test_v3_astra_precedes_structured_claude_variant(
    monkeypatch, primary, stage, has_history, require_real_images, expected,
) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", primary)
    monkeypatch.setenv("V3_LLM_BRAIN_STRUCTURED_CLAUDE_MODEL", "claude-sonnet-5-5-alchemy-structured")
    calls = []

    def run_single(provider, request):
        calls.append(provider.model)
        if len(calls) == 1:
            from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainCandidateBudgetExceeded
            raise BrainCandidateBudgetExceeded("first slot unavailable")
        return {}

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", run_single)
    request = BrainRunRequest(
        user_input="Explore a synthetic concept.", stage=stage,
        scenario_id="general_creative", template_id="general_template",
        metadata={
            "require_real_images": require_real_images,
            "effective_variation_mode": "creative_exploration",
            "canonical_prompt_context": {
                "creative_exploration_history": {"previous": "Synthetic baseline"} if has_history else {},
            },
        },
        project_context={
            "general_suite_role_plan": {
                "variation_mode": "creative_exploration",
                "metadata": {"creative_exploration_history": {"previous": "Synthetic baseline"} if has_history else {}},
            },
        },
    )
    V3LLMBrainProvider().run(request)
    assert calls == ["gpt-6.3-astra", expected]


def test_compact_claude_plan_restores_original_visual_profile_types() -> None:
    request = BrainRunRequest(
        user_input="Explore a synthetic concept.", stage="plan", metadata={"require_real_images": True},
    )
    plain = json.loads(build_remote_payload(request))
    body, wire, paths = build_anthropic_structured_output(request, compact_visual_profile=True)
    plan_schema = json.loads(body)["return_schema"]
    assert plan_schema["visual_task_profile"] == plain["return_schema"]["visual_task_profile"]
    assert plan_schema["image_set_plan"]["image_count"] == request.requested_image_count
    assert set(plan_schema["image_set_plan"]["shot_plan"]) == {"1", "2"}
    assert wire["schema"]["properties"]["visual_task_profile"] == {"type": "string"}
    assert wire["schema"]["properties"]["image_set_plan"]["type"] == "object"
    profile = {"evidence": [{"value": ["synthetic"], "metadata": {"concrete": True}}]}
    received = {"visual_task_profile": json.dumps(profile)}
    restore_anthropic_structured_output(received, paths)
    assert received["visual_task_profile"] == profile


def test_targeted_exploration_repair_uses_one_attempt_per_configured_route(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("V3_LLM_BRAIN_BACKUP_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_STRUCTURED_CLAUDE_MODEL", "claude-sonnet-5-5-alchemy-structured")
    request = BrainRunRequest(
        user_input="Explore a new concept.", stage="provider_prompt_finalize",
        scenario_id="general_creative", template_id="general_template",
        metadata={"canonical_prompt_context": {"creative_exploration_history": {"previous": "Synthetic baseline"}}},
    )
    request._creative_exploration_repair = {"errors": {2: "dimension_not_allowed"}}
    calls = []

    def run_attempt(provider, runner, repair, *, json_recovery):
        assert repair is request
        assert json_recovery is False
        calls.append((provider.model, runner.__name__))
        return {}

    monkeypatch.setattr(V3LLMBrainProvider, "_run_remote_attempt", run_attempt)
    provider = V3LLMBrainProvider()
    for index, expected_model in enumerate(("gpt-6.3-astra", "claude-sonnet-5-5-alchemy-structured", "kimi-k3")):
        response = provider.run_targeted_exploration_repair(request, candidate_index=index)
        assert pop_transport_receipt(response)["selected_model"] == expected_model
    assert calls == [
        ("gpt-6.3-astra", "_run_openai_compatible"),
        ("claude-sonnet-5-5-alchemy-structured", "_run_anthropic_compatible"),
        ("kimi-k3", "_run_openai_compatible"),
    ]


@pytest.mark.parametrize("exhausted", [False, True])
def test_creative_exploration_signoff_retry_carries_first_rejected_output(monkeypatch, exhausted) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain.contracts import (
        BrainCanonicalProviderPrompt, BrainImageSetPlan, BrainRunResult,
    )
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainCreativeExplorationSignoffInvalid
    from alchemy_creative_agent_3_0.app.scenario_runtime.contracts import ScenarioRuntimeRequest
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import general_capability_policy
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation.planner import CapabilityActivationError

    history = {"delivered": "A portrait in a cool rainy alley leaning against a metal pole."}
    frozen_context = {"creative_exploration_history": history}
    attempts = []

    def finalize(request):
        attempts.append(request)
        if exhausted:
            raise BrainCreativeExplorationRepairExhausted("Neither targeted repair passed.")
        if len(attempts) == 1:
            raise BrainCreativeExplorationSignoffInvalid("dimension_not_allowed", output_index=1)
        return [BrainCanonicalProviderPrompt(
            output_index=1, prompt="Design a warm shop-window reflection scene with the same person.",
            review_status="approved",
        )], {"creative_exploration_contrasts_signed": True}

    runtime = ScenarioRuntime(llm_brain_adapter=SimpleNamespace(
        finalize_canonical_provider_prompts=finalize, execution_budget_receipt=lambda: None,
        provider_failure_audit=lambda *_args, **_kwargs: {},
    ))
    monkeypatch.setattr(runtime, "_canonical_prompt_context", lambda *_: frozen_context)
    monkeypatch.setattr(runtime, "_runtime_job_id", lambda *_: "job_creative_retry")
    monkeypatch.setattr(runtime, "_template_id", lambda *_: "general_template")
    arguments = (
        ScenarioRuntimeRequest(
            user_input="Explore a new concept with the same subject.",
            metadata={"requested_image_count": 1, "require_real_images": True},
        ),
        SimpleNamespace(manifest=SimpleNamespace(scenario_id="general_creative")),
        general_capability_policy(),
        BrainRunResult.model_construct(audit={}, image_set_plan=BrainImageSetPlan.model_construct(shot_plan=[])),
        SimpleNamespace(dependency_order=[], plan_id="activation"),
        SimpleNamespace(envelope_id="envelope"),
        SimpleNamespace(provider_projection={}, ledger_id="ledger"),
    )

    if exhausted:
        with pytest.raises(CapabilityActivationError, match="remote_creative_brain_prompt_signoff_invalid"):
            runtime._finalize_canonical_provider_prompts(*arguments)
        assert len(attempts) == 1
        return
    result = runtime._finalize_canonical_provider_prompts(*arguments)
    assert len(attempts) == 2
    assert attempts[0].metadata["canonical_prompt_context"] == attempts[1].metadata["canonical_prompt_context"]
    feedback = {"output_index": 1, "reason": "dimension_not_allowed"}
    assert attempts[1].metadata["canonical_prompt_signoff_recovery"]["creative_exploration_rejection"] == feedback
    provider_request = attempts[1].model_copy(update={"metadata": {
        **attempts[1].metadata, "brain_source_projection_required": False,
    }})
    assert json.loads(build_remote_payload(provider_request))["canonical_prompt_signoff_recovery"][
        "creative_exploration_rejection"
    ] == feedback
    assert result.audit["canonical_prompt_signoff_recovery_succeeded"] is True


def _mark_output_formally_delivered(handlers, *, project_id: str, output) -> None:
    """Create the closure receipt required before a result becomes a reference."""

    envelope = {
        "execution_fingerprint": f"fingerprint_{output.output_id}",
        "envelope_id": f"envelope_{output.output_id}",
        "resolved_constraint_ledger": {
            "ledger_id": f"ledger_{output.output_id}",
            "provider_projection": {"capability_projection": {}},
        },
    }
    updated = handlers.service.output_store.update_metadata(
        output.output_id,
        {
            "project_id": project_id,
            "capability_execution_envelope": envelope,
            "output_index": 1,
        },
    )
    assert updated is not None
    handlers.service.output_store.save_job_closure(
        output.job_id,
        {
            "schema_version": "v3_output_delivery_closure_v1",
            "job_id": output.job_id,
            "status": "complete",
            "review_evidence_receipt_status": "complete",
            "final_delivery_status": "ready",
            "automatic_delivery_available": True,
            "eligible_output_ids": [output.output_id],
            "execution_fingerprint": envelope["execution_fingerprint"],
            "envelope_id": envelope["envelope_id"],
            "ledger_id": envelope["resolved_constraint_ledger"]["ledger_id"],
            "outputs": [
                {
                    "output_id": output.output_id,
                    "job_id": output.job_id,
                    "asset_id": output.asset_id,
                    "candidate_id": output.candidate_id,
                    "content_sha256": updated.metadata["content_sha256"],
                }
            ],
        },
    )


def test_general_runtime_runs_v3_brain_before_prompt_compilation(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    runtime = ScenarioRuntime()

    response = runtime.plan_job(
        {
            "user_input": "生成一张清爽高级的夏季饮料宣传图，画面干净明亮，适合社媒封面",
            "scenario_selection": {
                "scenario_id": "general_creative",
                "preset_id": "campaign_poster",
                "parameters": {"requested_image_count": 3},
            },
            "metadata": {
                "template_id": "general_template",
                "requested_image_count": 3,
                "project_context_snapshot": {
                    "project_id": "project_brain_test",
                    "goal_summary": "清爽高级的夏季饮料宣传图",
                    "confirmed_visual_tone": ["清爽", "高级"],
                    "selected_output_assets": [{"output_id": "v3_output_selected", "selection_reason": "bright premium style"}],
                    "selected_reference_assets": [
                        {
                            "asset_ref_id": "v3_output_selected",
                            "source_type": "generated_selected",
                            "use_policy": "style",
                        }
                    ],
                    "negative_direction_notes": ["不要暗色脏乱背景"],
                },
            },
        }
    )

    assert response.status == "planned"
    assert response.metadata["llm_brain"]["enabled"] is True
    assert response.metadata["llm_brain"]["fallback_used"] is True
    assert response.metadata["llm_brain"]["checkpoints"]
    assert response.metadata["llm_brain"]["checkpoints"][0]["checkpoint_id"] == "intent"
    assert response.metadata["shared_capabilities"]["visual_cluster"]["project_id"] == "project_brain_test"
    result = response.planning_result
    assert result is not None
    assert result.metadata["llm_brain"]["project_memory_digest"]["selected_reference_count"] == 1
    prompt = result.prompt_compilations[0]
    assert "V3 refined direction" in prompt.visual_prompt
    assert "夏季饮料" in prompt.visual_prompt
    assert "不要暗色脏乱背景" in prompt.negative_prompt
    assert prompt.metadata["llm_brain_enabled"] is True


def test_llm_brain_adapter_skips_non_general_scope(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    request = BrainRunRequest(
        user_input="生成一组商品图",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
    )

    result = V3LLMBrainAdapter().run(request)

    assert result.skipped is True
    assert result.enabled is False
    assert result.provider == "disabled"
    assert "general template" in result.audit["skip_reason"]


def test_real_image_request_with_reasoning_off_still_blocks_without_local_creative_fallback(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    request = BrainRunRequest(
        user_input="Create one real-camera portrait of a person.",
        scenario_id="general_creative",
        template_id="general_template",
        reasoning_depth="off",
        requested_image_count=1,
        metadata={"require_real_images": True},
    )

    result = V3LLMBrainAdapter().run(request)

    assert result.fallback_used is True
    assert result.prompt_guidance.optimized_direction == ""
    assert result.audit["creative_fallback_executed"] is False
    assert result.audit["source"] == "v3_remote_brain_required"


def test_required_remote_photography_contract_uses_compact_schema() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import photography_capability_policy

    request = BrainRunRequest(
        user_input="Create one natural landscape photograph.",
        scenario_id="photography",
        template_id="photographer_template",
        requested_image_count=1,
        capability_catalog={"scene_continuity": {"id": "scene_continuity"}},
        template_capability_policy=photography_capability_policy(),
        metadata={
            "specialized_scenario_plan": {
                "execution_plan": {"role_recipes": [{"role_key": "session_hero"}]}
            }
        },
    )

    payload = json.loads(build_remote_payload(request))

    assert set(payload["return_schema"]) == {
        "capability_activation_intent",
        "image_set_plan",
        "prompt_guidance",
        "visual_task_profile",
    }
    assert payload["return_schema"]["image_set_plan"]["image_count"] == "integer exactly equal to requested_image_count"
    assert payload["return_schema"]["visual_task_profile"]["rendering_intent"]["decision_owner"] == "remote_brain"
    assert {"subject_entities", "visual_intent_tags", "unknown_requirements", "confidence", "evidence"} <= set(
        payload["return_schema"]["visual_task_profile"]
    )
    assert "project_memory_digest" not in payload["return_schema"]
    assert "prompt_review" not in payload["return_schema"]
    assert "user_visible_summary" not in payload["return_schema"]
    assert "ecommerce_creative_context" not in payload
    assert "compact schema" in payload["remote_response_contract"]
    assert "strictly valid JSON" in payload["remote_response_contract"]
    assert "applicability to exactly `applicable`" not in payload["remote_response_contract"]


def test_reference_inputs_make_remote_ownership_applicability_explicit() -> None:
    request = BrainRunRequest(
        user_input="Continue from the selected project image.",
        scenario_id="general_creative",
        template_id="general_template",
        selected_output_assets=[{"output_id": "continuity_anchor"}],
        metadata={
            "require_real_images": True,
            "reference_input_summary": {"logical_continuity_reference_count": 1},
        },
    )

    payload = json.loads(build_remote_payload(request))
    recovery_request = request.model_copy(
        update={
            "metadata": {
                **request.metadata,
                "remote_semantic_contract_recovery": {
                    "contract_version": "v3_remote_semantic_contract_recovery_v1",
                    "attempt": 1,
                    "rejected_sections": ["visual_task_profile"],
                    "same_frozen_request": True,
                },
            }
        },
        deep=True,
    )
    recovery_payload = json.loads(build_remote_payload(recovery_request))

    for candidate in (payload, recovery_payload):
        assert "applicability to exactly `applicable`" in candidate["remote_response_contract"]
        assert "remote Brain still owns the semantic decision" in candidate["remote_response_contract"]


def test_required_remote_specialized_payload_keeps_only_relevant_evidence() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    request = BrainRunRequest(
        user_input="Create one product image from the supplied bottle facts.",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        project_context={
            "goal_summary": "Preserve the approved bottle.",
            "negative_direction_notes": ["No claims"],
            "selected_output_assets": [{"output_id": "v3_output_selected", "file_path": "D:/private/selected.png"}],
            "general_suite_role_plan": {"roles": ["must_not_reach_brain"]},
        },
        uploaded_assets=[{"asset_id": "product_reference", "role": "product", "file_path": "D:/private/product.jpg"}],
        reference_assets=[{"asset_ref_id": "product_reference", "use_policy": "product_identity", "uri": "private://asset"}],
        product_profile={"product_name": "Pink bottle", "must_keep_facts": ["cork", "pink liquid"]},
        requested_image_count=1,
        capability_catalog={"private_capability": {"internal": True}},
        pre_activation_capabilities={"private_trace": {"file_path": "D:/private/trace.json"}},
        metadata={
            "ecommerce_creative_context": {
                "product_truth": {"hard_facts": ["cork", "pink liquid"]},
                "platform_constraints": {"content_constraints": ["no claim"]},
            }
        },
        template_capability_policy=ecommerce_capability_policy(),
    )

    payload = json.loads(build_remote_payload(request))
    serialized = json.dumps(payload, ensure_ascii=False)

    assert payload["project_context"]["selected_output_ids"] == ["v3_output_selected"]
    assert payload["reference_assets"] == [{"asset_id": "product_reference", "use_policy": "product_identity"}]
    assert payload["uploaded_assets"] == [{"asset_id": "product_reference", "role": "product"}]
    assert payload["ecommerce_creative_context"]["product_truth"]["hard_facts"] == ["cork", "pink liquid"]
    assert "file_path" not in serialized
    assert "private_capability" not in serialized
    assert "pre_activation_capabilities" not in serialized
    assert "general_suite_role_plan" not in serialized


def test_real_general_image_contract_is_compact_and_keeps_declared_garment_truth() -> None:
    request = BrainRunRequest(
        user_input="Create one factual apparel image from the declared garment facts.",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        requested_image_size="1024x1536",
        capability_catalog={"private_capability": {"internal": True}},
        pre_activation_capabilities={"private_trace": {"file_path": "D:/private/trace.json"}},
        product_profile={
            "product_name": "Blue floral dress",
            "apparel_construction": {
                "silhouette_and_proportion": "A-line knee-length dress with a fitted bodice and full skirt",
                "print_or_pattern_registration": "small blue floral print aligns across bodice and skirt",
                "layer_order": "cotton lining beneath a light tulle overlay",
                "seam_hem_edge_trim_fastening": "waist seam, scalloped hem, back button fastening",
                "material_weight_and_surface_response": "light cotton with a soft matte surface",
                "fold_tension_gravity_and_drape": "natural folds follow gravity from the waist seam",
            },
        },
        metadata={"require_real_images": True},
    )

    payload = json.loads(build_remote_payload(request))
    serialized = json.dumps(payload, ensure_ascii=False)

    assert set(payload["return_schema"]) == {
        "capability_activation_intent",
        "image_set_plan",
        "prompt_guidance",
        "visual_task_profile",
    }
    assert payload["product_profile"]["apparel_construction"]["layer_order"] == (
        "cotton lining beneath a light tulle overlay"
    )
    assert "private_capability" not in serialized
    assert "pre_activation_capabilities" not in serialized
    assert "ecommerce_creative_context" not in payload
    assert "photography_creative_context" not in payload


def test_general_brain_uses_variation_mode_for_candidate_batches(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    adapter = V3LLMBrainAdapter()
    request = adapter.build_request(
        user_input="同一个东方夏日人物，小幅变化姿势，多给几张相似备选写真",
        stage="generate",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={
            "requested_image_count": 3,
            "variation_mode": "selection_candidates",
            "effective_variation_mode": "selection_candidates",
            "variation_mode_source": "manual",
        },
    )

    result = adapter.run(request)

    assert result.fallback_used is True
    assert result.image_set_plan.shot_plan[0].startswith("near-identical candidate")
    assert "near-neighbor options" in result.prompt_guidance.visual_direction_addons[-1]
    assert "general variation mode applied: selection_candidates" in result.prompt_review.checks
    assert result.audit["human_natural_variation"]["applies"] is True
    addons = " ".join(result.prompt_guidance.visual_direction_addons)
    negatives = " ".join(result.prompt_guidance.negative_prompt_addons)
    assert "same recognizable person and body type" in addons
    assert "natural professional variation in expression" in addons
    assert "same exact expression in every image" in negatives
    assert "human identity and natural variation balanced" in result.prompt_review.checks


def test_ecommerce_adapter_preserves_role_specific_lifestyle_context_for_both_brain_stages() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    adapter = V3LLMBrainAdapter()
    role_intent = [
        "joyful laugh",
        "playful beach/water interaction",
        "natural walking or looking-back movement",
        "back/structure garment view",
    ]
    metadata = {
        "requested_image_count": 6,
        "professional_product_truth_required": True,
        "professional_product_model_planning": True,
        "ecommerce_creative_context": {
            "product_truth": {"pool_asset_ids": ["product_front", "product_detail"]},
            "product_truth_reference_pool": [
                {"asset_id": "product_front", "reference_channel": "product_truth", "source_type": "uploaded"},
                {"asset_id": "product_detail", "reference_channel": "product_truth", "source_type": "uploaded"},
            ],
            "product_set_style": "kidswear_beach_lifestyle_product_on_model",
            "role_specific_creative_intent": role_intent,
            "unsafe_internal_note": "must_not_cross_adapter_boundary",
        },
    }

    plan_request = adapter.build_request(
        user_input="Create a happy beach-play kidswear product-on-model set.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )
    finalizer_request = adapter.build_request(
        user_input="Create a happy beach-play kidswear product-on-model set.",
        stage="provider_prompt_finalize",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )

    for request in (plan_request, finalizer_request):
        context = request.metadata["ecommerce_creative_context"]
        assert context["product_set_style"] == "kidswear_beach_lifestyle_product_on_model"
        assert context["role_specific_creative_intent"] == role_intent
        assert "unsafe_internal_note" not in context
        payload = json.loads(build_remote_payload(request))
        assert payload["ecommerce_creative_context"]["role_specific_creative_intent"] == role_intent
        assert payload["ecommerce_creative_context"]["product_truth_reference_pool"] == [
            {"asset_id": "product_front", "reference_channel": "product_truth", "source_type": "uploaded"},
            {"asset_id": "product_detail", "reference_channel": "product_truth", "source_type": "uploaded"},
        ]
        assert "preserving product truth" in payload["ecommerce_context_instructions"]
        serialized_payload = json.dumps(payload, ensure_ascii=False)
        assert "Avoid unsafe or playful action framing" not in serialized_payload
        assert "must_not_cross_adapter_boundary" not in serialized_payload

    general_request = adapter.build_request(
        user_input="Create a general beach illustration.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        metadata=metadata,
    )
    photography_request = adapter.build_request(
        user_input="Create a beach portrait session.",
        stage="plan",
        scenario_id="photography",
        template_id="photographer_template",
        metadata=metadata,
        template_capability_policy=photography_capability_policy(),
    )

    assert "ecommerce_creative_context" not in general_request.metadata
    assert "ecommerce_creative_context" not in photography_request.metadata


def test_ecommerce_adapter_keeps_brain_intent_separate_from_doc270_source_binding() -> None:
    adapter = V3LLMBrainAdapter()
    metadata = {
        "requested_image_count": 1,
        "professional_product_truth_required": True,
        "doc270_ecommerce_view_activation_enabled": True,
        "doc270_ecommerce_view_activation_selection": [
            {
                "output_index": 1,
                "selected_product_asset_id": "asset_product_front",
                "source_receipt_digest": "a" * 64,
                "source_library_snapshot_digest": "b" * 64,
            }
        ],
        "ecommerce_creative_context": {
            "product_truth_reference_pool": [
                {
                    "asset_id": "asset_product_front",
                    "reference_channel": "product_truth",
                    "source_type": "uploaded",
                }
            ],
        },
    }

    request = adapter.build_request(
        user_input="Create a product-on-model image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
    )

    assert request.metadata["doc270_ecommerce_view_activation_authoritative"] is True
    payload = json.loads(build_remote_payload(request))
    evidence_schema = payload["return_schema"]["image_set_plan"]["evidence_dimensions_by_output"][0]
    assert "selected_product_truth_asset_ids" not in evidence_schema
    assert "selected_product_truth_asset_ids" not in payload["ecommerce_context_instructions"]


def test_ecommerce_adapter_preserves_creative_risk_preflight_for_both_brain_stages() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    adapter = V3LLMBrainAdapter()
    preflight = {
        "contract_version": "ecommerce_creative_risk_preflight_v1",
        "owner": "ecommerce_specialized_preflight",
        "applies_to": "ecommerce",
        "mode": "standard",
        "risk_items_by_output": [
            {
                "output_index": 1,
                "risk_family": ["template_expression", "pasted_face"],
                "primary_goal_hint": "emotion_hero",
                "risk_level": "medium",
                "strategy_policy": ["action_triggered_expression", "avoid_static_presenter_grin"],
                "stop": False,
                "fail_closed_reason": None,
                "professional_identity_hint": None,
            }
        ],
        "global_risks": ["template_expression"],
    }
    metadata = {
        "requested_image_count": 2,
        "ecommerce_creative_context": {
            "product_truth": {"hard_facts": ["blue swimsuit"]},
            "creative_risk_preflight": preflight,
            "asset_id": "internal_asset_id_must_not_leak",
            "path": "D:/private/source.png",
            "provider_payload": {"secret": True},
        },
    }

    plan_request = adapter.build_request(
        user_input="Create a two image ecommerce set.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )
    finalizer_request = adapter.build_request(
        user_input="Create a two image ecommerce set.",
        stage="provider_prompt_finalize",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )

    for request in (plan_request, finalizer_request):
        context = request.metadata["ecommerce_creative_context"]
        assert context["creative_risk_preflight"] == preflight
        assert "asset_id" not in context
        assert "path" not in context
        assert "provider_payload" not in context
        payload = json.loads(build_remote_payload(request))
        assert payload["ecommerce_creative_context"]["creative_risk_preflight"] == preflight
        assert "template_expression" not in payload["remote_response_contract"]
        assert "pasted_face" not in payload["remote_response_contract"]
        serialized_payload = json.dumps(payload, ensure_ascii=False)
        assert "internal_asset_id_must_not_leak" not in serialized_payload
        assert "D:/private/source.png" not in serialized_payload
        assert "secret" not in serialized_payload

    general_request = adapter.build_request(
        user_input="Create a general product-inspired poster.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        metadata=metadata,
    )
    photography_request = adapter.build_request(
        user_input="Create a product photography session.",
        stage="provider_prompt_finalize",
        scenario_id="photography",
        template_id="photographer_template",
        metadata=metadata,
        template_capability_policy=photography_capability_policy(),
    )

    assert "ecommerce_creative_context" not in general_request.metadata
    assert "ecommerce_creative_context" not in photography_request.metadata
    assert "creative_risk_preflight" not in build_remote_payload(general_request)
    assert "creative_risk_preflight" not in build_remote_payload(photography_request)


def test_ecommerce_adapter_validates_but_does_not_invent_professional_identity_hint() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    adapter = V3LLMBrainAdapter()
    professional_preflight = {
        "contract_version": "ecommerce_creative_risk_preflight_v1",
        "owner": "ecommerce_specialized_preflight",
        "applies_to": "ecommerce",
        "mode": "professional",
        "risk_items_by_output": [
            {
                "output_index": 1,
                "risk_family": ["identity_angle_mismatch", "pasted_face"],
                "primary_goal_hint": "walking_or_lookback",
                "risk_level": "high",
                "strategy_policy": ["coherent_secondary_turn", "avoid_over_twisted_head"],
                "stop": False,
                "fail_closed_reason": None,
                "professional_identity_hint": {
                    "preferred_identity_view_kind": "front",
                    "identity_strategy": "front_primary",
                    "source": "professional_binding_resolver",
                },
            }
        ],
        "global_risks": ["identity_angle_mismatch"],
    }
    metadata = {
        "requested_image_count": 1,
        "professional_mode": "professional",
        "professional_mode_binding_record": {
            "job_id": "job_professional",
            "project_id": "project_professional",
            "people_asset_id": "person_1",
            "face_module_id": "face_v1",
            "pack_version_id": "pack_v1",
            "identity_view_ids": ["face_front", "face_profile"],
        },
        "ecommerce_creative_context": {
            "product_truth": {"hard_facts": ["blue swimsuit"]},
            "creative_risk_preflight": professional_preflight,
        },
    }

    plan_request = adapter.build_request(
        user_input="Create a professional ecommerce product-on-model image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )
    finalizer_request = adapter.build_request(
        user_input="Create a professional ecommerce product-on-model image.",
        stage="provider_prompt_finalize",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )

    for request in (plan_request, finalizer_request):
        preflight = request.metadata["ecommerce_creative_context"]["creative_risk_preflight"]
        hint = preflight["risk_items_by_output"][0]["professional_identity_hint"]
        assert hint == {
            "preferred_identity_view_kind": "front",
            "identity_strategy": "front_primary",
            "source": "professional_binding_resolver",
        }
        payload = json.loads(build_remote_payload(request))
        payload_hint = payload["ecommerce_creative_context"]["creative_risk_preflight"][
            "risk_items_by_output"
        ][0]["professional_identity_hint"]
        assert payload_hint == hint
        serialized_payload = json.dumps(payload, ensure_ascii=False)
        assert "face_profile" not in serialized_payload
        assert "face_front" not in serialized_payload
        assert "person_1" not in serialized_payload
        assert "job_professional" not in serialized_payload
        assert "pack_v1" not in serialized_payload


def test_ecommerce_adapter_preserves_missing_professional_identity_hint_without_ranking() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    adapter = V3LLMBrainAdapter()
    professional_preflight = {
        "contract_version": "ecommerce_creative_risk_preflight_v1",
        "owner": "ecommerce_specialized_preflight",
        "applies_to": "ecommerce",
        "mode": "professional",
        "risk_items_by_output": [
            {
                "output_index": 1,
                "risk_family": ["identity_angle_mismatch"],
                "primary_goal_hint": "walking_or_lookback",
                "risk_level": "medium",
                "strategy_policy": ["coherent_secondary_turn"],
                "stop": False,
                "fail_closed_reason": None,
                "professional_identity_hint": None,
            }
        ],
        "global_risks": ["identity_angle_mismatch"],
    }
    request = adapter.build_request(
        user_input="Create a professional ecommerce product-on-model image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={
            "requested_image_count": 1,
            "professional_mode": "professional",
            "professional_mode_binding_record": {
                "job_id": "job_professional",
                "project_id": "project_professional",
                "people_asset_id": "person_1",
                "face_module_id": "face_v1",
                "pack_version_id": "pack_v1",
                "identity_view_ids": ["face_front", "face_profile"],
            },
            "ecommerce_creative_context": {
                "creative_risk_preflight": professional_preflight,
            },
        },
        template_capability_policy=ecommerce_capability_policy(),
    )

    preflight = request.metadata["ecommerce_creative_context"]["creative_risk_preflight"]
    assert preflight["risk_items_by_output"][0]["professional_identity_hint"] is None
    serialized_payload = build_remote_payload(request)
    assert "preferred_identity_view_kind" not in serialized_payload
    assert "face_profile" not in serialized_payload
    assert "face_front" not in serialized_payload


def test_standard_ecommerce_adapter_does_not_inject_professional_identity_hint() -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    adapter = V3LLMBrainAdapter()
    standard_preflight = {
        "contract_version": "ecommerce_creative_risk_preflight_v1",
        "owner": "ecommerce_specialized_preflight",
        "applies_to": "ecommerce",
        "mode": "standard",
        "risk_items_by_output": [
            {
                "output_index": 1,
                "risk_family": ["template_expression"],
                "primary_goal_hint": "emotion_hero",
                "risk_level": "medium",
                "strategy_policy": ["action_triggered_expression"],
                "stop": False,
                "fail_closed_reason": None,
                "professional_identity_hint": None,
            }
        ],
        "global_risks": ["template_expression"],
    }
    metadata = {
        "requested_image_count": 1,
        "professional_mode_binding_record": {
            "job_id": "job_should_not_cross",
            "project_id": "project_should_not_cross",
            "people_asset_id": "person_should_not_cross",
            "face_module_id": "face_v1",
            "pack_version_id": "pack_v1",
            "identity_view_ids": ["face_profile"],
        },
        "ecommerce_creative_context": {
            "product_truth": {"hard_facts": ["blue swimsuit"]},
            "creative_risk_preflight": standard_preflight,
        },
    }

    request = adapter.build_request(
        user_input="Create a standard ecommerce product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata=metadata,
        template_capability_policy=ecommerce_capability_policy(),
    )

    preflight = request.metadata["ecommerce_creative_context"]["creative_risk_preflight"]
    assert preflight == standard_preflight
    assert preflight["risk_items_by_output"][0]["professional_identity_hint"] is None
    payload = json.loads(build_remote_payload(request))
    serialized_payload = json.dumps(payload, ensure_ascii=False)
    assert "face_profile" not in serialized_payload
    assert "person_should_not_cross" not in serialized_payload
    assert "job_should_not_cross" not in serialized_payload


def test_nonhuman_multiframe_project_context_does_not_invent_person_or_product_evidence(monkeypatch) -> None:
    """A generic Project Mode transport record is not semantic subject truth."""

    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    adapter = V3LLMBrainAdapter()
    request = adapter.build_request(
        user_input=(
            "Create a three-image dawn landscape photography set of a misty lake "
            "and distant forest; no people or visible text."
        ),
        stage="plan",
        scenario_id="photography",
        template_id="photographer_template",
        metadata={"requested_image_count": 3},
        product_profile={
            "brand_or_project_name": "P10 landscape acceptance",
            "project_goal": "A quiet non-human landscape study.",
            "project_context": {"template_id": "photographer_template"},
        },
        template_capability_policy=photography_capability_policy(),
    )

    result = build_fallback_result(request)

    assert [entity.entity_type for entity in result.visual_task_profile.subject_entities] == ["scene"]
    requested = {item.capability_id for item in result.capability_activation_intent.requested_capabilities}
    assert "product_identity" not in requested
    assert "suite_direction" in requested
    assert result.audit["human_natural_variation"]["applies"] is False
    assert result.audit["human_identity_anchor"] == {}
    joined = " ".join(result.prompt_guidance.visual_direction_addons + result.prompt_guidance.hard_constraints)
    assert "same recognizable person" not in joined


def test_brain_request_excludes_retired_internal_copy_render_plans() -> None:
    adapter = V3LLMBrainAdapter()
    request = adapter.build_request(
        user_input="Create one neutral creative image.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={
            "text_pixel_delivery_internal": {
                "copy_render_plans": [
                    {
                        "expected_copy": "Private approved headline",
                        "locale": "zh-CN",
                        "source_lineage": {"source_asset_id": "asset_private"},
                        "metadata": {"slot": "private-template-role", "platform": "private-platform"},
                    }
                ]
            }
        },
    )

    assert "text_pixel_delivery_internal" not in request.metadata
    assert "copy_render_plan" not in request.metadata
    assert "Private approved headline" not in str(request.metadata)
    assert "private-template-role" not in str(request.metadata)
    assert "private-platform" not in str(request.metadata)


def test_brain_request_exposes_literal_provider_native_copy_without_template_geometry() -> None:
    request = V3LLMBrainAdapter().build_request(
        user_input="Create one neutral creative image.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={
            "scenario_parameters": {
                "approved_copy": "Approved provider-native headline",
            }
        },
    )

    assert request.metadata["provider_native_text_requirements"] == ["Approved provider-native headline"]
    assert "feature_image_1" not in str(request.metadata["provider_native_text_requirements"])


def test_general_brain_uses_doc58_suite_roles_and_strong_anchor(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "false")
    adapter = V3LLMBrainAdapter()
    request = adapter.build_request(
        user_input="Create a green-haired East Asian summer portrait suite with the same model but different useful shots",
        stage="generate",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={
            "requested_image_count": 3,
            "variation_mode": "delivery_suite",
            "project_context_snapshot": {
                "project_id": "project_doc58_brain",
                "context_version": "context_doc58",
                "goal_summary": "green-haired East Asian summer portrait suite",
                "confirmed_visual_tone": ["summer daylight", "clean portrait"],
                "selected_output_assets": [
                    {
                        "output_id": "v3_output_anchor",
                        "asset_id": "asset_anchor",
                        "candidate_id": "candidate_anchor",
                        "selection_reason": "best identity anchor",
                        "metadata": {"file_path": "D:/tmp/anchor.png"},
                    }
                ],
                "strong_reference_continuation_plan": {
                    "active_anchor_ids": ["anchor_1"],
                    "provider_required_reference_ids": ["asset_anchor"],
                    "prompt_additions": ["use selected project output as the strongest positive reference"],
                    "negative_additions": ["same exact expression, pose, and head angle across the full batch"],
                },
                "general_suite_role_plan": {
                    "variation_mode": "delivery_suite",
                    "requested_image_count": 3,
                    "roles": [
                        {"label": "cover_hero", "purpose": "Cover image", "shot_instruction": "hero portrait with strongest first impression"},
                        {"label": "portrait_or_subject_focus", "purpose": "Subject focus", "shot_instruction": "closer subject-led frame"},
                        {"label": "side_or_three_quarter_angle", "purpose": "Angle variation", "shot_instruction": "three-quarter angle from the same shoot"},
                    ],
                },
                "batch_identity_diversity_review": {
                    "applies": True,
                    "retry_patch": {"negative_additions": ["cloned stills"]},
                },
                "visual_grammar_snapshot": {
                    "snapshot_id": "snapshot_doc58",
                    "project_id": "project_doc58_brain",
                    "context_version": "context_doc58",
                    "positive_anchor_output_ids": ["v3_output_anchor"],
                    "style_rules": ["summer daylight", "green hair direction"],
                    "continuity_strength": "strong",
                },
            },
        },
    )

    result = adapter.run(request)

    assert result.fallback_used is True
    assert result.image_set_plan.shot_plan[0].startswith("Cover image")
    assert result.image_set_plan.shot_plan[2].startswith("Angle variation")
    joined_addons = " ".join(result.prompt_guidance.visual_direction_addons)
    joined_negatives = " ".join(result.prompt_guidance.negative_prompt_addons)
    assert "Planned image role 1 (cover_hero)" in joined_addons
    assert "strongest positive reference" in joined_addons
    assert "cloned stills" in joined_negatives
    assert "Doc58 identity anchor and suite director applied" in result.prompt_review.checks
    assert result.audit["doc58"]["strong_reference_plan"]["active_anchor_ids"] == ["anchor_1"]


def test_real_image_request_allows_remote_brain_without_v3_specific_key(monkeypatch) -> None:
    monkeypatch.delenv("V3_LLM_BRAIN_REMOTE_ENABLED", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_API_KEY", raising=False)

    class FakeBrainProvider:
        provider = "openai"
        model = "test-brain-model"
        force_seen = False

        def available(self, *, force: bool = False) -> bool:
            self.force_seen = force
            return force

        def run(self, request):  # noqa: ANN001
            assert request.metadata["require_real_images"] is True
            return {
                "image_set_plan": {
                    "set_goal": "refined summer portrait set",
                    "image_count": 2,
                    "shot_plan": [
                        "sunlit natural portrait with calm summer atmosphere",
                        "a related but distinct outdoor portrait direction",
                    ],
                },
                "prompt_guidance": {
                    "optimized_direction": "remote refined summer portrait direction",
                    "style_notes": ["remote premium summer light"],
                    "consistency_strategy": "remote selected references stay strongest",
                },
                "user_visible_summary": {
                    "headline": "V3 has refined this image direction.",
                    "progress_messages": ["Remote brain understood the project"],
                },
                "checkpoints": [
                    {
                        "checkpoint_id": "intent",
                        "stage": "remote_intent",
                        "status": "completed",
                        "summary": "Remote brain clarified the intent.",
                    }
                ],
                "_alchemy_brain_transport": {
                    "attempts": 2,
                    "json_serialization_recovery_attempted": True,
                    "json_serialization_recovery_succeeded": True,
                },
            }

    provider = FakeBrainProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create a refined summer portrait set",
        stage="generate",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={"require_real_images": True, "requested_image_count": 2},
    )

    result = adapter.run(request)

    assert provider.force_seen is True
    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.provider == "openai"
    assert result.audit["remote_brain_transport"]["attempts"] == 2
    assert result.audit["remote_brain_transport"]["json_serialization_recovery_attempted"] is True
    assert result.audit["remote_brain_transport"]["json_serialization_recovery_succeeded"] is True
    assert result.audit["remote_brain_transport"]["stage"] == "generate"
    assert result.audit["remote_brain_transport"]["elapsed_ms"] >= 0
    assert result.prompt_guidance.optimized_direction == "remote refined summer portrait direction"
    assert len(result.checkpoints) == 1
    assert result.checkpoints[0].stage == "remote_intent"
    assert result.checkpoints[0].checkpoint_id == "intent"


def test_required_remote_json_decode_failure_records_serialization_recovery_without_creative_fallback(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class InvalidJsonProvider:
        provider = "openai"
        model = "remote-json-invalid-test"

        def __init__(self) -> None:
            self.requests = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests += 1
            raise BrainInvalidJsonResponse(
                "remote brain returned malformed JSON after one bounded serialization recovery",
                stage=request.stage,
                attempts=2,
                json_recovery_attempted=True,
                json_recovery_succeeded=False,
                json_parse_started=True,
                json_parse_completed=False,
                json_failure_kind="malformed_json",
            )

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = InvalidJsonProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert provider.requests == 1
    assert result.provider == "remote_required"
    assert result.llm_used is False
    assert result.fallback_used is True
    assert result.audit["creative_fallback_executed"] is False
    assert result.audit["remote_provider_error_class"] == "invalid_response"
    assert result.audit["remote_brain_serialization_failure"] == {
        "schema_version": "v3_brain_serialization_failure_v1",
        "stage": "plan",
        "transport_error_class": "invalid_json_response",
        "error_family": "json_decode",
        "json_failure_kind": "malformed_json",
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": False,
        "json_parse_started": True,
        "json_parse_completed": False,
    }
    assert "remote_image_set_validation_audit" not in result.audit


def test_required_remote_n2_complete_malformed_json_is_classified_without_host_retry(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class CompleteMalformedJsonProvider:
        provider = "openai"
        model = "remote-n2-malformed-json-test"

        def __init__(self) -> None:
            self.requests = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests += 1
            raise BrainInvalidJsonResponse(
                "remote brain returned malformed JSON after one bounded serialization recovery",
                stage=request.stage,
                attempts=2,
                json_recovery_attempted=True,
                json_recovery_succeeded=False,
                json_parse_started=True,
                json_parse_completed=False,
                json_failure_kind="malformed_json",
            )

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = CompleteMalformedJsonProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create exactly two Professional E-Commerce poolside product-on-person images.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 2, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert provider.requests == 1
    assert result.provider == "remote_required"
    assert result.llm_used is False
    assert result.fallback_used is True
    assert result.audit["creative_fallback_executed"] is False
    assert result.audit["remote_provider_error_class"] == "invalid_response"
    assert result.audit["remote_brain_stage"] == "plan"
    assert result.audit["remote_brain_serialization_failure"] == {
        "schema_version": "v3_brain_serialization_failure_v1",
        "stage": "plan",
        "transport_error_class": "invalid_json_response",
        "error_family": "json_decode",
        "json_failure_kind": "malformed_json",
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": False,
        "json_parse_started": True,
        "json_parse_completed": False,
    }
    assert "remote_image_set_validation_audit" not in result.audit
    assert "remote_contract_validation_audit" not in result.audit


def test_required_remote_truncated_response_is_not_reported_as_json_decode(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class TruncatedProvider:
        provider = "openai"
        model = "remote-truncated-test"

        def __init__(self) -> None:
            self.requests = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests += 1
            raise BrainOutputTruncated(
                "remote brain response was truncated after one bounded serialization recovery",
                stage=request.stage,
                attempts=2,
                json_recovery_attempted=True,
                json_recovery_succeeded=False,
                json_parse_started=True,
                json_parse_completed=False,
            )

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = TruncatedProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert provider.requests == 1
    assert result.provider == "remote_required"
    assert result.llm_used is False
    assert result.fallback_used is True
    assert result.audit["creative_fallback_executed"] is False
    assert result.audit["remote_provider_error_class"] == "truncated_response"
    assert result.audit["remote_brain_serialization_failure"] == {
        "schema_version": "v3_brain_truncated_response_v1",
        "stage": "plan",
        "transport_error_class": "truncated_response",
        "error_family": "output_truncated",
        "json_failure_kind": "output_truncated",
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": False,
        "json_parse_started": False,
        "json_parse_completed": False,
    }
    assert "remote_image_set_validation_audit" not in result.audit


def _complete_required_remote_response(request) -> dict[str, object]:  # noqa: ANN001
    return {
        "image_set_plan": {
            "set_goal": "complete remote product-on-person plan",
            "image_count": request.requested_image_count,
            "size": request.requested_image_size,
            "shot_plan": [f"remote shot {index}" for index in range(1, request.requested_image_count + 1)],
            "evidence_dimensions_by_output": [
                {
                    "output_index": index,
                    "evidence_dimensions": [],
                }
                for index in range(1, request.requested_image_count + 1)
            ],
        },
        "visual_task_profile": {
            "profile_id": "profile_remote_complete",
            "project_id": request.project_id,
            "job_id": request.job_id,
            "template_id": request.template_id,
            "scenario_id": request.scenario_id,
            "subject_entities": [
                {
                    "entity_id": "subject_remote_1",
                    "entity_type": "person",
                    "role": "model",
                    "source_asset_ids": [],
                    "visible_in_target": True,
                    "preservation_level": "balanced",
                    "confidence": 0.91,
                    "attributes": {},
                }
            ],
            "visual_intent_tags": ["product_on_person"],
            "unknown_requirements": [],
            "confidence": 0.92,
            "evidence": [
                {
                    "evidence_id": "evidence_remote_1",
                    "evidence_type": "semantic_contract",
                    "source": "remote_brain",
                    "value": "complete",
                    "confidence": 0.9,
                    "metadata": {},
                }
            ],
            "rendering_intent": {
                "rendering_mode": "photoreal",
                "stylization_scope": "none",
                "decision_owner": "remote_brain",
            },
            "developmental_age_intent": "current_request_assigns_stage",
            "reference_channel_ownership_intent": {
                "applicability": "not_applicable",
                "decision_owner": "remote_brain",
                "reference_owned_channels": [],
                "current_request_owned_channels": [],
                "evidence_ids": [],
                "confidence": 0.9,
            },
        },
        "capability_activation_intent": {
            "intent_id": "intent_remote_complete",
            "task_profile_id": "profile_remote_complete",
            "requested_capabilities": [],
            "rejected_capabilities": [],
            "unresolved_signals": [],
            "confidence": 0.9,
        },
        "prompt_guidance": {"optimized_direction": "complete remote direction"},
    }


def test_required_remote_visual_task_profile_contract_passes_without_validation_audit(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class CompleteVisualTaskProfileProvider:
        provider = "openai"
        model = "remote-visual-task-valid-test"

        def __init__(self) -> None:
            self.requests = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests += 1
            return _complete_required_remote_response(request)

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = CompleteVisualTaskProfileProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert provider.requests == 1
    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.audit["remote_visual_task_profile_received"] is True
    assert "remote_contract_validation_audit" not in result.audit
    assert result.audit["remote_semantic_contract_recovery_attempted"] is False


@pytest.mark.parametrize("initial_applicability", ["ambiguous", "not_applicable"])
def test_reference_anchor_requires_applicable_remote_ownership_and_uses_bounded_recovery(
    monkeypatch,
    initial_applicability: str,
) -> None:
    from copy import deepcopy

    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class ReferenceOwnershipRecoveryProvider:
        provider = "openai"
        model = "remote-reference-ownership-recovery-test"

        def __init__(self) -> None:
            self.requests = []

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests.append(request)
            response = deepcopy(_complete_required_remote_response(request))
            intent = response["visual_task_profile"]["reference_channel_ownership_intent"]
            intent["applicability"] = initial_applicability if len(self.requests) == 1 else "applicable"
            if len(self.requests) > 1:
                intent["reference_owned_channels"] = ["identity_geometry"]
                intent["current_request_owned_channels"] = ["camera_composition", "scene_background"]
                intent["evidence_ids"] = ["continuity_anchor"]
            return response

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = ReferenceOwnershipRecoveryProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    ).model_copy(update={"selected_output_assets": [{"output_id": "continuity_anchor"}]}, deep=True)

    result = adapter.run(request)

    assert len(provider.requests) == 2
    recovery_marker = provider.requests[1].metadata["remote_semantic_contract_recovery"]
    assert recovery_marker["same_frozen_request"] is True
    assert recovery_marker["rejected_sections"] == ["visual_task_profile"]
    assert provider.requests[1].selected_output_assets == request.selected_output_assets
    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.visual_task_profile is not None
    assert result.visual_task_profile.reference_channel_ownership_intent.applicability == "applicable"
    assert result.audit["remote_semantic_contract_recovery_attempted"] is True
    assert result.audit["remote_semantic_contract_recovery_succeeded"] is True
    audit = result.audit["remote_semantic_contract_recovery_initial_validation_audit"]
    assert audit["sections"]["visual_task_profile"]["validation_error_paths"] == [
        "visual_task_profile.reference_channel_ownership_intent.applicability"
    ]
    assert audit["sections"]["visual_task_profile"]["validation_error_types"] == ["literal_error"]


@pytest.mark.parametrize(
    ("mutator", "expected_path", "expected_type"),
    [
        (
            lambda profile: profile.pop("developmental_age_intent"),
            "visual_task_profile.developmental_age_intent",
            "missing",
        ),
        (
            lambda profile: profile["reference_channel_ownership_intent"].update(
                {"reference_owned_channels": ["D:/unsafe/raw.png"]}
            ),
            "visual_task_profile.reference_channel_ownership_intent.reference_owned_channels.item",
            "literal_error",
        ),
        (
            lambda profile: profile.update({"subject_entities": "D:/unsafe/raw.png"}),
            "visual_task_profile.subject_entities",
            "list_type",
        ),
        (
            lambda profile: profile.update({"confidence": "D:/unsafe/raw.png"}),
            "visual_task_profile.confidence",
            "float_type",
        ),
    ],
)
def test_required_remote_visual_task_profile_validation_audit_is_public_safe(
    monkeypatch,
    tmp_path,
    mutator,
    expected_path,
    expected_type,
) -> None:
    from copy import deepcopy

    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class VisualTaskProfileRecoveryProvider:
        provider = "openai"
        model = "remote-visual-task-invalid-test"

        def __init__(self) -> None:
            self.requests = []

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests.append(request)
            response = deepcopy(_complete_required_remote_response(request))
            if len(self.requests) == 1:
                mutator(response["visual_task_profile"])
            return response

    trace_file = tmp_path / "brain-stage-trace.jsonl"
    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    monkeypatch.setenv("V3_BRAIN_STAGE_TRACE_FILE", str(trace_file))
    provider = VisualTaskProfileRecoveryProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert len(provider.requests) == 2
    recovery_marker = provider.requests[1].metadata["remote_semantic_contract_recovery"]
    assert recovery_marker["same_frozen_request"] is True
    assert recovery_marker["rejected_sections"] == ["visual_task_profile"]
    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.audit["remote_semantic_contract_recovery_attempted"] is True
    assert result.audit["remote_semantic_contract_recovery_succeeded"] is True
    assert result.audit["remote_semantic_contract_recovery_call_count"] == 1
    audit = result.audit["remote_semantic_contract_recovery_initial_validation_audit"]
    section_audit = audit["sections"]["visual_task_profile"]
    assert section_audit["validation_error_paths"] == [expected_path]
    assert expected_type in section_audit["validation_error_types"]
    serialized = json.dumps(audit, ensure_ascii=False)
    assert "D:/unsafe" not in serialized
    assert "raw.png" not in serialized
    assert "provider_payload" not in serialized
    assert "prompt" not in serialized
    assert "remote_brain_serialization_failure" not in result.audit
    trace_events = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    schema_events = [
        event for event in trace_events if event["event"] in {"semantic_plan_schema_validated", "semantic_recovery_provider_call"}
    ]
    assert schema_events
    assert any(expected_path in event.get("validation_error_paths", []) for event in schema_events)
    assert any(expected_type in event.get("validation_error_types", []) for event in schema_events)
    serialized_trace = json.dumps(trace_events, ensure_ascii=False)
    assert "D:/unsafe" not in serialized_trace
    assert "raw.png" not in serialized_trace
    assert "provider_payload" not in serialized_trace


def test_remote_json_failure_safe_metadata_sanitizes_stage() -> None:
    unsafe_stage = "D:/unsafe/original.png?provider_payload=secret"

    invalid_json = BrainInvalidJsonResponse(
        "malformed",
        stage=unsafe_stage,
        attempts=2,
        json_recovery_attempted=True,
    )
    truncated = BrainOutputTruncated(
        "truncated",
        stage=unsafe_stage,
        attempts=2,
        json_recovery_attempted=True,
    )

    invalid_metadata = invalid_json.safe_metadata()
    truncated_metadata = truncated.safe_metadata()

    assert invalid_metadata["stage"] == "unknown"
    assert invalid_metadata["error_family"] == "json_decode"
    assert invalid_metadata["json_failure_kind"] == "unknown"
    assert invalid_metadata["transport_error_class"] == "invalid_json_response"
    assert unsafe_stage not in json.dumps(invalid_metadata, sort_keys=True)
    assert truncated_metadata["stage"] == "unknown"
    assert truncated_metadata["error_family"] == "output_truncated"
    assert truncated_metadata["json_failure_kind"] == "output_truncated"
    assert truncated_metadata["transport_error_class"] == "truncated_response"
    assert unsafe_stage not in json.dumps(truncated_metadata, sort_keys=True)


def test_required_remote_schema_validation_failure_is_not_serialization_failure(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.activation import ecommerce_capability_policy

    class InvalidSchemaProvider:
        provider = "openai"
        model = "remote-schema-invalid-test"

        def __init__(self) -> None:
            self.requests = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            self.requests += 1
            return {
                "image_set_plan": {
                    "set_goal": "remote object with invalid image-set evidence",
                    "image_count": 1,
                    "size": request.requested_image_size,
                    "shot_plan": ["valid count but invalid evidence payload"],
                    "evidence_dimensions_by_output": [
                        {
                            "output_index": 0,
                            "evidence_dimensions": [{"not": "a string"}],
                        }
                    ],
                },
                "visual_task_profile": {
                    "profile_id": "profile_remote_schema_invalid",
                    "project_id": request.project_id,
                    "job_id": request.job_id,
                    "template_id": request.template_id,
                    "scenario_id": request.scenario_id,
                    "subject_entities": ["product"],
                    "visual_intent_tags": ["product"],
                    "unknown_requirements": [],
                    "confidence": 0.9,
                    "evidence": [],
                    "rendering_intent": {
                        "rendering_mode": "photoreal",
                        "stylization_scope": "none",
                        "decision_owner": "remote_brain",
                    },
                },
                "capability_activation_intent": {
                    "intent_id": "intent_remote_schema_invalid",
                    "task_profile_id": "profile_remote_schema_invalid",
                    "requested_capabilities": [],
                    "rejected_capabilities": [],
                    "unresolved_signals": [],
                    "confidence": 0.9,
                },
                "prompt_guidance": {"optimized_direction": "remote direction"},
            }

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    provider = InvalidSchemaProvider()
    adapter = V3LLMBrainAdapter(provider=provider)
    request = adapter.build_request(
        user_input="Create one real product image.",
        stage="plan",
        scenario_id="ecommerce",
        template_id="ecommerce_template",
        metadata={"requested_image_count": 1, "real_image_generation": True},
        template_capability_policy=ecommerce_capability_policy(),
    )

    result = adapter.run(request)

    assert provider.requests == 2
    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.audit["remote_semantic_contract_recovery_attempted"] is True
    assert "remote_brain_serialization_failure" not in result.audit
    validation_audit = result.audit["remote_image_set_validation_audit"]
    assert validation_audit["validation_error_paths"] == [
        "image_set_plan.evidence_dimensions_by_output.item.output_index",
        "image_set_plan.evidence_dimensions_by_output.item.evidence_dimensions.item",
    ]
    assert validation_audit["validation_error_types"]


def test_remote_brain_default_timeout_allows_slow_reasoning(monkeypatch) -> None:
    # The local runtime .env carries explicit production values. Empty keeps
    # this default-contract test independent from that operator configuration.
    monkeypatch.setenv("V3_LLM_BRAIN_TIMEOUT_SECONDS", "")
    monkeypatch.setenv("V3_LLM_BRAIN_EXECUTION_BUDGET_SECONDS", "")

    provider = V3LLMBrainProvider()

    assert provider.timeout == 300
    assert provider.execution_budget_seconds >= provider.timeout + 220


def test_remote_brain_default_output_budget_allows_complete_reasoning_contract(monkeypatch) -> None:
    """The default must not truncate a valid JSON plan during private reasoning."""

    monkeypatch.delenv("V3_LLM_BRAIN_MAX_TOKENS", raising=False)

    provider = V3LLMBrainProvider()

    assert provider.max_tokens == 20000


def test_remote_brain_uses_unified_gateway_with_astra_then_claude(monkeypatch) -> None:
    """All V3 text candidates use one canonical gateway credential."""
    from app.config import settings

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "old-per-model-key-must-be-ignored")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://old-gateway.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "one-gateway-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "openai_api_key", "image-only-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://image.example.test/v1")

    provider = V3LLMBrainProvider()
    api_key, base_url = provider._credentials()  # noqa: SLF001 - config boundary assertion

    assert provider.provider == "openai"
    assert provider.model == "gpt-6.3-astra"
    assert provider.backup_provider == "anthropic"
    assert provider.backup_model == "claude-sonnet-5-5"
    assert api_key == "one-gateway-key"
    assert base_url == "https://brain.example.test/v1"


@pytest.mark.usefixtures("generic_brain_gateway")
def test_v3_tries_claude_after_classified_astra_failure_with_same_request(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainTransportTimeoutError

    provider = V3LLMBrainProvider()
    request = BrainRunRequest(
        user_input="Frozen request",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"canonical_prompt_context": {"marker": "same"}},
    )
    seen: list[tuple[str, BrainRunRequest]] = []

    def fake_run_one(self, same_request):
        seen.append((self.model, same_request))
        if self.model == "gpt-6.3-astra":
            error = BrainTransportTimeoutError(
                stage="plan",
                timeout_seconds=1,
                elapsed_ms=1000,
                timeout_phase="read_timeout",
                request_dispatched=True,
                request_acceptance="unknown",
            )
            setattr(error, providers._TRANSPORT_WORKER_STOPPED_ATTR, True)
            raise error
        return {providers._TRANSPORT_RECEIPT_KEY: {"schema_version": "test"}, "decision": "accepted"}

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", fake_run_one)
    result = provider.run(request)

    assert [model for model, _ in seen] == ["gpt-6.3-astra", "claude-sonnet-5-5"]
    assert all(same_request is request for _, same_request in seen)
    assert result["decision"] == "accepted"
    assert result[providers._TRANSPORT_RECEIPT_KEY]["fallback_used"] is True
    assert result[providers._TRANSPORT_RECEIPT_KEY]["selected_model"] == "claude-sonnet-5-5"


@pytest.mark.usefixtures("generic_brain_gateway")
def test_v3_falls_through_claude_to_kimi_after_eligible_failure(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainTransportTimeoutError

    provider = V3LLMBrainProvider()
    request = BrainRunRequest(user_input="same frozen request", stage="plan")
    calls: list[str] = []

    def fail_first_two(self, same_request):
        calls.append(self.model)
        if self.model in {"gpt-6.3-astra", "claude-sonnet-5-5"}:
            error = BrainTransportTimeoutError(
                stage=same_request.stage,
                timeout_seconds=1,
                elapsed_ms=1000,
                timeout_phase="read_timeout",
                request_dispatched=True,
                request_acceptance="unknown",
            )
            setattr(error, providers._TRANSPORT_WORKER_STOPPED_ATTR, True)
            raise error
        return {providers._TRANSPORT_RECEIPT_KEY: {"schema_version": "test"}, "decision": "kimi accepted"}

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", fail_first_two)
    result = provider.run(request)
    assert calls == ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
    assert result["decision"] == "kimi accepted"
    assert result[providers._TRANSPORT_RECEIPT_KEY]["selected_model"] == "kimi-k3"


@pytest.mark.usefixtures("generic_brain_gateway")
def test_v3_does_not_fall_over_for_shared_key_401(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainProviderError, transport_failure_receipt

    provider = V3LLMBrainProvider()
    request = BrainRunRequest(
        user_input="Frozen request",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"canonical_prompt_context": {}},
    )
    calls: list[str] = []

    class Unauthorized(BrainProviderError):
        status_code = 401

    def fake_run_one(self, _request):
        calls.append(self.model)
        raise Unauthorized("shared key rejected")

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", fake_run_one)
    with pytest.raises(Unauthorized) as failure:
        provider.run(request)
    assert calls == ["gpt-6.3-astra"]
    receipt = transport_failure_receipt(failure.value)
    assert [item["model"] for item in receipt["model_attempts"]] == ["gpt-6.3-astra"]
    assert receipt["fallback_used"] is False


@pytest.mark.usefixtures("generic_brain_gateway")
def test_v3_terminal_failure_retains_bounded_three_model_attempts(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainProviderError

    provider = V3LLMBrainProvider()
    provider.backup_model = "gpt-custom-backup"
    request = BrainRunRequest(
        user_input="Do not persist this prompt",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"canonical_prompt_context": {}},
    )
    calls: list[str] = []

    class Unavailable(BrainProviderError):
        status_code = 503

    def fake_run_one(self, _request):
        calls.append(self.model)
        raise Unavailable("private upstream body and secret must not persist")

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", fake_run_one)
    with pytest.raises(Unavailable) as failure:
        provider.run(request)
    receipt = providers.transport_failure_receipt(failure.value)
    assert calls == ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
    assert receipt["primary_model"] == "gpt-6.3-astra"
    assert receipt["selected_model"] == "kimi-k3"
    assert receipt["fallback_used"] is True
    assert [item["outcome"] for item in receipt["model_attempts"]] == ["failed"] * 3
    assert [item["failure_class"] for item in receipt["model_attempts"]] == ["retryable_upstream"] * 3
    assert "Do not persist this prompt" not in str(receipt)
    assert "private upstream body" not in str(receipt)
    assert "secret" not in str(receipt)


@pytest.mark.usefixtures("generic_brain_gateway")
def test_v3_candidate_budget_exhaustion_allows_backup_with_remaining_shared_budget(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers
    from alchemy_creative_agent_3_0.app.llm_brain.providers import (
        BrainCandidateBudgetExceeded,
        _ACTIVE_EXECUTION_BUDGET,
        _BrainExecutionBudget,
    )

    provider = V3LLMBrainProvider()
    request = BrainRunRequest(
        user_input="Frozen request",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"canonical_prompt_context": {}, "require_real_images": True},
    )
    seen: list[str] = []
    fallback_timeout: list[float] = []

    def fake_run_one(self, same_request):
        seen.append(self.model)
        assert same_request is request
        if self.model == "gpt-6.3-astra":
            raise BrainCandidateBudgetExceeded("Astra candidate slice exhausted")
        fallback_timeout.append(self._effective_timeout_seconds(same_request))
        return {providers._TRANSPORT_RECEIPT_KEY: {"schema_version": "test"}, "decision": "accepted"}

    monkeypatch.setattr(V3LLMBrainProvider, "_run_single_model", fake_run_one)
    elapsed_remote_start = providers.time.perf_counter() - 100.0
    budget = _BrainExecutionBudget(
        total_seconds=520.0,
        started_at=elapsed_remote_start,
        remote_started_at=elapsed_remote_start,
    )
    token = _ACTIVE_EXECUTION_BUDGET.set(budget)
    try:
        result = provider.run(request)
        receipt = provider.execution_budget_receipt()
    finally:
        _ACTIVE_EXECUTION_BUDGET.reset(token)

    assert seen == ["gpt-6.3-astra", "claude-sonnet-5-5"]
    assert len(fallback_timeout) == 1
    assert 60.0 <= fallback_timeout[0] <= 80.0
    assert receipt["remaining_ms"] >= 220_000
    assert result["decision"] == "accepted"
    assert result[providers._TRANSPORT_RECEIPT_KEY]["fallback_used"] is True


def test_v3_403_failover_requires_structured_candidate_scope() -> None:
    import httpx
    from alchemy_creative_agent_3_0.app.llm_brain.providers import _is_model_failover_eligible

    request = httpx.Request("POST", "https://gateway.test")
    candidate = httpx.Response(403, json={"error": {"code": "model_access_denied", "scope": "candidate"}}, request=request)
    unscoped = httpx.Response(403, json={"error": {"message": "model_access_denied"}}, request=request)
    assert _is_model_failover_eligible(httpx.HTTPStatusError("403", request=request, response=candidate))
    assert not _is_model_failover_eligible(httpx.HTTPStatusError("403", request=request, response=unscoped))


def test_remote_brain_strips_leading_utf8_bom_from_api_key(monkeypatch) -> None:
    """A BOM at the key boundary must not break ASCII Authorization headers."""

    from app.config import settings

    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "\ufeffbrain-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "true")

    provider = V3LLMBrainProvider()

    api_key, base_url = provider._credentials()  # noqa: SLF001 - config boundary regression
    assert api_key == "brain-test-key"
    assert base_url == "https://brain.example.test/v1"


def test_remote_brain_does_not_reuse_image_or_legacy_key_without_gateway(monkeypatch) -> None:
    """Image credentials and old model-specific aliases do not configure text routing."""

    from app.config import settings

    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "legacy-text-key")
    monkeypatch.setattr(settings, "llm_gateway_api_key", None)
    monkeypatch.setattr(settings, "llm_gateway_base_url", None)
    monkeypatch.setattr(settings, "openai_api_key", "image-only-key")
    monkeypatch.setattr(settings, "openai_base_url", "https://image.example.test/v1")

    provider = V3LLMBrainProvider()

    assert provider.available() is False
    with pytest.raises(BrainProviderUnavailable):
        provider._credentials()


def test_remote_brain_requires_explicit_gateway_base_url(monkeypatch) -> None:
    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    monkeypatch.delenv("V3_LLM_BRAIN_REMOTE_ENABLED", raising=False)
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "")
    monkeypatch.setattr(settings, "llm_gateway_api_key", "unified-test-key")
    monkeypatch.setattr(settings, "llm_gateway_base_url", None)

    provider = V3LLMBrainProvider()
    assert brain_providers._remote_enabled() is False  # noqa: SLF001 - configuration status contract
    assert provider.available() is False
    with pytest.raises(BrainProviderUnavailable, match="base URL"):
        provider._credentials()


def _claude_transport():
    provider = V3LLMBrainProvider()
    provider.provider, provider.model = provider.backup_provider, provider.backup_model
    return provider


def _openai_transport(model: str):
    """Exercise one protocol adapter directly, without changing production routing."""
    from alchemy_creative_agent_3_0.app.llm_brain.providers import _configured_reasoning_effort
    provider = V3LLMBrainProvider()
    provider.model, provider.provider = model, "openai"
    provider.reasoning_effort = _configured_reasoning_effort(provider.provider)
    return provider


def test_legacy_gpt_chat_adapter_uses_unified_gateway(monkeypatch) -> None:
    """GPT-6.1-sol uses the same canonical key on the compatible chat route."""

    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: dict[str, object] = {}

    def fake_stream(**kwargs):  # noqa: ANN003
        calls.update(kwargs)
        return '{"remote": true}'

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "max")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    # The production path is configured non-streaming.  This test covers the
    # retained legacy collector explicitly and must not inherit the developer
    # .env transport selection.
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_stream")
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    provider = _openai_transport("gpt-6.1-sol")
    result = provider._run_openai_compatible(  # noqa: SLF001 - provider transport contract
        BrainRunRequest(user_input="Create one remote photography direction.")
    )

    assert result == {"remote": True}
    assert calls["url"] == "https://brain.example.test/v1/chat/completions"
    assert calls["api_key"] == "unified-test-key"
    payload = calls["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "gpt-6.1-sol"
    assert payload["response_format"] == {"type": "json_object"}
    assert "temperature" not in payload
    assert payload["reasoning_effort"] == "max"
    assert payload["max_completion_tokens"] == 20000
    assert "max_tokens" not in payload


def test_v3_kimi_k3_uses_supported_chat_controls_without_sampling_fields(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: dict[str, object] = {}

    def fake_stream(**kwargs):  # noqa: ANN003
        calls.update(kwargs)
        return '{"remote": true}'

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "kimi-k3")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "medium")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_stream")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    provider = _openai_transport("kimi-k3")
    assert provider._run_openai_compatible(  # noqa: SLF001
        BrainRunRequest(user_input="Make a visual plan.")
    ) == {"remote": True}
    payload = calls["payload"]
    assert payload["reasoning_effort"] == "high"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["max_tokens"] == 20000
    assert "max_completion_tokens" not in payload
    assert not {"temperature", "top_p", "top_k", "n", "presence_penalty", "frequency_penalty"} & set(payload)


def test_v3_kimi_k3_nonstream_payload_keeps_legal_effort_and_token_field(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"remote": true}', refusal=None),
                        finish_reason="stop",
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "kimi-k3")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "xhigh")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_nonstream")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    result = _openai_transport("kimi-k3")._run_single_model(BrainRunRequest(user_input="Create a visual plan."))

    assert result["remote"] is True
    assert len(calls) == 1
    payload = calls[0]
    assert payload["model"] == "kimi-k3"
    assert payload["reasoning_effort"] == "max"
    assert payload["max_tokens"] == 20000
    assert "max_completion_tokens" not in payload
    assert payload["response_format"] == {"type": "json_object"}
    assert not {"temperature", "top_p", "top_k", "n", "presence_penalty", "frequency_penalty"} & set(payload)


def test_v3_claude_sonnet_55_sends_output_effort_without_sampling_fields(monkeypatch) -> None:
    import httpx
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"content": [{"type": "text", "text": '{"remote": true}'}]}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, _url, *, headers, json):
            captured.update(json)
            return FakeResponse()

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "medium")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = _claude_transport()
    assert provider._run_anthropic_compatible(  # noqa: SLF001
        BrainRunRequest(user_input="Make a visual plan.")
    ) == {"remote": True}
    assert captured["output_config"] == {"effort": "medium"}
    assert not {"temperature", "top_p", "top_k"} & set(captured)


def test_v3_model_parameter_matrix_preserves_gpt6_effort_and_maps_kimi_effort() -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    assert brain_providers._chat_model_parameters("gpt-6.3-astra", "max", streaming=True) == {"reasoning_effort": "max"}  # noqa: SLF001
    assert brain_providers._responses_model_parameters("gpt-6.3-astra", "xhigh") == {"reasoning": {"effort": "xhigh"}}  # noqa: SLF001
    assert brain_providers._chat_model_parameters("kimi-k3", "medium", streaming=True) == {"reasoning_effort": "high"}  # noqa: SLF001


def test_v3_gpt6_responses_transport_uses_responses_effort_and_no_sampling_fields(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    captured: dict[str, object] = {}
    envelope = {"status": "completed"}

    class FakeResponses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                output_text='{"remote": true}',
                output=[],
                **envelope,
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.3-astra")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "xhigh")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_nonstream")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    provider = _openai_transport("gpt-6.3-astra")
    assert provider._run_openai_compatible(  # noqa: SLF001
        BrainRunRequest(user_input="Make a visual plan.")
    ) == {"remote": True}
    assert captured["store"] is False
    assert captured["reasoning"] == {"effort": "xhigh"}
    assert not {"temperature", "top_p", "top_logprobs"} & set(captured)
    envelope.update(status="incomplete")
    with pytest.raises(brain_providers.BrainInvalidJsonResponse):
        provider._run_openai_compatible(BrainRunRequest(user_input="Make a visual plan."))
    envelope.update(status="completed", refusal="blocked")
    with pytest.raises(BrainPolicyRefusalError):
        provider._run_openai_compatible(BrainRunRequest(user_input="Make a visual plan."))


def test_reasoning_effort_is_explicit_and_supported_only(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    monkeypatch.delenv("V3_LLM_BRAIN_REASONING_EFFORT", raising=False)
    assert brain_providers._configured_reasoning_effort("deepseek") is None  # noqa: SLF001

    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "low")
    assert brain_providers._configured_reasoning_effort("deepseek") == "low"  # noqa: SLF001

    for value in ("none", "minimal", "invalid"):
        monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", value)
        assert brain_providers._configured_reasoning_effort("deepseek") is None  # noqa: SLF001


def test_openai_brain_negotiates_chat_when_gateway_rejects_responses(monkeypatch) -> None:
    """Protocol negotiation keeps the remote Brain contract and changes no creative fallback."""

    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls = {"responses": 0, "chat": 0}

    class UnsupportedResponsesError(RuntimeError):
        status_code = 426

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            calls["responses"] += 1
            raise UnsupportedResponsesError("Responses is not supported")

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    def fake_stream(**kwargs):  # noqa: ANN003
        calls["chat"] += 1
        assert kwargs["url"] == "https://brain.example.test/v1/chat/completions"
        return '{"remote": true}'

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-5.6-terra")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "responses")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_llm_model", "gpt-5.6-terra")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    result = _openai_transport("gpt-5.6-terra")._run_single_model(
        BrainRunRequest(user_input="Create one remote photography direction.")
    )

    assert result["remote"] is True
    assert result["_alchemy_brain_transport"]["transport_attempt"]["protocol_fallback_attempted"] is True
    assert calls == {"responses": 1, "chat": 1}


def test_openai_responses_refusal_is_detected_even_when_output_text_exists() -> None:
    from alchemy_creative_agent_3_0.app.llm_brain.providers import _openai_response_has_policy_refusal

    response = SimpleNamespace(
        output_text='{"usable": true}',
        output=[SimpleNamespace(type="message", content=[SimpleNamespace(type="refusal", text="blocked")])],
    )
    assert _openai_response_has_policy_refusal(response)  # noqa: SLF001


def test_openai_brain_uses_portable_chat_transport_by_default(monkeypatch) -> None:
    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls = {"responses": 0, "chat": 0}

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            calls["responses"] += 1
            raise AssertionError("Responses must be opt-in")

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    def fake_stream(**kwargs):  # noqa: ANN003
        calls["chat"] += 1
        return '{"remote": true}'

    # Current main routes through the unified gateway; no real credentials.
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "brain-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.delenv("V3_LLM_BRAIN_TRANSPORT", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    result = _openai_transport("gpt-6.1-sol")._run_openai_compatible(  # noqa: SLF001 - transport contract
        BrainRunRequest(user_input="Create one remote photography direction.")
    )

    assert result == {"remote": True}
    assert calls == {"responses": 0, "chat": 1}


@pytest.mark.parametrize(
    ("base_url", "expected_url"),
    [
        (None, "https://api.openai.com/v1/chat/completions"),
        ("https://gateway.example/v1", "https://gateway.example/v1/chat/completions"),
        ("https://gateway.example/v1/", "https://gateway.example/v1/chat/completions"),
        ("https://gateway.example/", "https://gateway.example/v1/chat/completions"),
    ],
)
def test_openai_brain_chat_url_is_absolute_and_uses_configured_or_default_base(
    base_url: str | None, expected_url: str
) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain.providers import _chat_completions_url

    assert _chat_completions_url(base_url) == expected_url


def test_openai_brain_availability_and_chat_transport_share_unified_gateway_base(monkeypatch) -> None:
    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: list[dict[str, object]] = []

    def fake_stream(**kwargs):  # noqa: ANN003
        calls.append(kwargs)
        return '{"remote": true}'

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_stream")
    monkeypatch.setattr(settings, "openai_base_url", None)
    monkeypatch.setattr(settings, "lab_openai_base_url", None)
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    # Exercise the mocked chat adapter. The default Astra route always uses
    # Responses and would bypass this test's offline transport entirely.
    provider = _openai_transport("gpt-6.1-sol")
    assert provider.availability(force=True)["available"] is True
    result = provider._run_openai_compatible(BrainRunRequest(user_input="Create one direction."))
    assert result["remote"] is True
    assert calls[0]["url"] == "https://gateway.example.test/v1/chat/completions"


def test_anthropic_brain_sends_version_auth_path_and_message_body(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: list[dict[str, object]] = []
    request = BrainRunRequest(user_input="Create one direction.")

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"content": [{"type": "text", "text": '{"remote": true}'}]}

    class FakeClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def post(self, url: str, *, headers: dict[str, str], json: dict[str, object]):
            calls.append({"url": url, "headers": headers, "json": json})
            return FakeResponse()

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-anthropic-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setitem(
        sys.modules,
        "httpx",
        SimpleNamespace(Client=FakeClient, Timeout=lambda timeout, **_kwargs: timeout),
    )

    result = _claude_transport()._run_anthropic_compatible(  # noqa: SLF001 - outbound contract
        request
    )

    assert result == {"remote": True}
    assert calls[0]["url"] == "https://gateway.example.test/v1/messages"
    assert calls[0]["headers"] == {
        "content-type": "application/json",
        "x-api-key": "unified-anthropic-test-key",
        "authorization": "Bearer unified-anthropic-test-key",
        "anthropic-version": "2023-06-01",
    }
    assert calls[0]["json"]["model"] == V3LLMBrainProvider().backup_model
    assert calls[0]["json"]["max_tokens"] == V3LLMBrainProvider().max_tokens
    assert calls[0]["json"]["system"]
    assert calls[0]["json"]["messages"] == [
        {"role": "user", "content": brain_providers.build_remote_payload(request)}
    ]


def test_anthropic_plan_uses_closed_json_schema_and_round_trips_open_values() -> None:
    request = BrainRunRequest(
        user_input="Create one real-camera portrait of a person.",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"require_real_images": True},
    )

    prepared = build_anthropic_structured_output(request)

    assert prepared is not None
    wire_payload, output_schema, wire_value_paths = prepared
    payload = json.loads(wire_payload)
    schema = output_schema["schema"]
    profile_schema = schema["properties"]["visual_task_profile"]
    entity_schema = profile_schema["properties"]["subject_entities"]["items"]
    evidence_schema = profile_schema["properties"]["evidence"]["items"]
    assert output_schema["type"] == "json_schema"
    assert schema["additionalProperties"] is False
    assert entity_schema["properties"]["attributes"]["type"] == "string"
    assert evidence_schema["properties"]["value"]["type"] == "string"
    assert evidence_schema["properties"]["metadata"]["type"] == "string"
    assert payload["return_schema"]["visual_task_profile"]["subject_entities"][0]["attributes"] == (
        "JSON-encoded object string; serialize the complete object as JSON inside this string."
    )
    assert "wire response encodes" in payload["remote_response_contract"]

    result = {
        "visual_task_profile": {
            "subject_entities": [{"attributes": '{"face_visible": true, "custom": [1, "x"]}'}],
            "evidence": [{"value": '{"source": "prompt"}', "metadata": '{"kind": "user_request"}'}],
        }
    }
    restore_anthropic_structured_output(result, wire_value_paths)
    assert result["visual_task_profile"]["subject_entities"][0]["attributes"] == {
        "face_visible": True,
        "custom": [1, "x"],
    }
    assert result["visual_task_profile"]["evidence"][0] == {
        "value": {"source": "prompt"},
        "metadata": {"kind": "user_request"},
    }


@pytest.mark.parametrize("count", [1, 4, 10])
def test_claude_plan_numbered_directions_round_trip_in_output_order(count: int) -> None:
    request = BrainRunRequest(
        user_input="Create studio photos of a ceramic vase.",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=count,
        metadata={"require_real_images": True},
    )
    for compact in (False, True):
        payload, fmt, paths = build_anthropic_structured_output(request, compact_visual_profile=compact)
        slots = [str(index) for index in range(1, count + 1)]
        plan_schema = fmt["schema"]["properties"]["image_set_plan"]["properties"]
        assert plan_schema["image_count"] == {"type": "integer", "enum": [count]}
        assert plan_schema["shot_plan"] == {
            "type": "object",
            "required": slots,
            "additionalProperties": False,
            "properties": {slot: {"type": "string"} for slot in slots},
        }
        plan_prompt = json.loads(payload)["return_schema"]["image_set_plan"]
        assert plan_prompt["image_count"] == count
        assert set(plan_prompt["shot_plan"]) == set(slots)
        reply = {"image_set_plan": {"shot_plan": {slot: f"Direction {slot}" for slot in reversed(slots)}}}
        restore_anthropic_structured_output(reply, paths, shot_plan_count=count)
        assert reply["image_set_plan"]["shot_plan"] == [f"Direction {slot}" for slot in slots]


def _anthropic_finalizer_context_with_all_dynamic_receipts(user_input: str) -> dict[str, object]:
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.mode_role_director import (
        ModeAwareRoleDirector,
    )

    director = ModeAwareRoleDirector()
    role_plan = director.build(
        project_id="project_anthropic_schema",
        job_id="job_anthropic_schema",
        user_input=user_input,
        mode="creative_exploration",
        requested_image_count=2,
        subject_type="generic",
        scenario_id="general_creative",
        template_id="general_template",
        has_identity_anchor=False,
    )
    variation_contract = director.build_variation_execution_contract(
        role_plan=role_plan,
        scenario_id="general_creative",
        template_id="general_template",
    )
    assert variation_contract is not None
    binding = {
        "activation_plan_id": "plan",
        "execution_envelope_id": "envelope",
        "constraint_ledger_id": "ledger",
    }
    return {
        "final_prompt_semantic_preflight": {"required": True},
        "human_naturalness_decision": {
            "required": True,
            "contract_version": "v3_human_naturalness_decision_v1",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "reference_channel_ownership_decision": {
            "required": True,
            "contract_version": "v3_reference_channel_ownership_decision_v1",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "human_developmental_age_decision": {
            "required": True,
            "contract_version": "v3_human_developmental_age_decision_v2",
            "age_fidelity": "follow_explicit_prompt",
            "source_age_inheritance": "not_automatic_when_current_prompt_assigns_age",
            "developmental_age_coherence": "whole_person_requested_stage",
            "developmental_presence": "integrated_stage_coherent_face_attention_and_affect",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "human_developmental_presence_decision": {
            "required": True,
            "contract_version": "v3_human_developmental_presence_decision_v2",
            "developmental_presence": "integrated_stage_coherent_face_attention_and_affect",
            "resolution_mode": "holistic_person_and_situation_resolution",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "professional_anchor_view_decision": {
            "required": True,
            "contract_version": "v3_professional_anchor_view_decision_v1",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
            "target_view_role": "standard_front",
        },
        "provider_admission_decision": {
            "required": True,
            "contract_version": "v3_provider_admission_decision_v1",
            "provider_admission_status": "admitted",
            "prompt_language_mode": "concise_positive_renderer_direction",
            "safety_sensitive_prompt_normalized": "applied",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "reference_led_slot_delta_decision": {
            "required": True,
            "contract_version": "v3_reference_led_slot_delta_decision_v1",
            "materialization_mode": "reference_led_slot_delta",
            "stable_identity_source": "approved_character_card_reference",
            "prompt_scope": "slot_delta_only",
            "safety_sensitive_repetition_policy": "avoid_repeating_stable_person_biology",
            "slot_delta_type": "view_angle",
            "owner": "remote_v3_llm_brain",
            "frozen_binding": binding,
        },
        "variation_execution_contract": variation_contract.model_dump(mode="json"),
        "variation_execution_contract_required": True,
        "variation_execution_semantic_evidence_required": True,
        "frozen_binding": {
            "variation_execution_contract": {
                "contract_version": variation_contract.contract_version,
                "contract_digest": variation_contract.contract_digest,
            }
        },
        "brain_source_projection": {"source_digest": "a" * 64},
    }


def test_anthropic_prompt_finalizer_schema_uses_all_dynamic_receipts() -> None:
    user_input = "Create a complete natural landscape photograph with detailed camera direction."
    request = BrainRunRequest(
        user_input=user_input,
        scenario_id="general_creative",
        template_id="general_template",
        stage="provider_prompt_finalize",
        requested_image_count=2,
        metadata={
            "canonical_prompt_context": _anthropic_finalizer_context_with_all_dynamic_receipts(user_input),
            "require_lossless_user_direction": True,
            "variation_execution_semantic_evidence_required": True,
            "brain_source_projection_required": True,
        },
    )

    prepared = build_anthropic_structured_output(request)

    assert prepared is not None
    wire_payload, output_schema, wire_value_paths = prepared
    payload = json.loads(wire_payload)
    prompt_shape = payload["return_schema"]["canonical_provider_prompts"][0]
    item_schema = output_schema["schema"]["properties"]["canonical_provider_prompts"]["items"]
    direction_schema = item_schema["properties"]["user_direction_integrity"]
    dynamic_receipts = {
        "human_developmental_age_decision",
        "human_developmental_presence_decision",
        "human_naturalness_decision",
        "professional_anchor_view_decision",
        "provider_admission_decision",
        "reference_channel_ownership_decision",
        "reference_led_slot_delta_decision",
        "source_projection_receipt",
        "variation_execution_receipt",
        "user_direction_integrity",
    }
    assert wire_value_paths == ()
    assert item_schema["properties"]["output_index"]["type"] == "integer"
    assert item_schema["properties"]["prompt"]["type"] == "string"
    assert dynamic_receipts <= set(prompt_shape)
    assert dynamic_receipts <= set(item_schema["properties"])
    assert dynamic_receipts <= set(item_schema["required"])
    assert item_schema["properties"]["compression_decision"]["enum"] == [
        "none",
        "brain_semantic_once",
    ]
    assert "compression_receipt" in item_schema["properties"]
    assert "compression_receipt" not in item_schema["required"]
    assert direction_schema["additionalProperties"] is False
    assert direction_schema["required"] == ["contract_version", "status", "owner"]
    assert direction_schema["properties"]["status"]["enum"] == ["preserved", "rewritten"]
    assert "user_direction_integrity" in item_schema["required"]
    assert "required_only_when" not in prompt_shape["compression_receipt"]
    assert "required only when compression_decision" in payload["remote_response_contract"]


def test_anthropic_structured_output_does_not_expand_to_specialized_resign_stages() -> None:
    request = BrainRunRequest(
        user_input="Create a natural portrait with soft window light and a calm expression.",
        stage="provider_prompt_human_naturalness_resign",
        requested_image_count=1,
        metadata={
            "canonical_prompt_context": {
                "human_naturalness_decision": {
                    "required": True,
                    "contract_version": "v3_human_naturalness_decision_v1",
                    "owner": "remote_v3_llm_brain",
                    "frozen_binding": {"activation_plan_id": "plan"},
                }
            },
            "candidate_canonical_provider_prompts": [
                {
                    "output_index": 1,
                    "prompt": "A complete natural portrait with soft window light and a calm expression.",
                }
            ]
        },
    )

    assert build_anthropic_structured_output(request) is None


def test_claude_real_image_plan_sends_native_schema_and_restores_wire_values(monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: list[dict[str, object]] = []
    response_data = {
        "image_set_plan": {"image_count": 1, "shot_plan": {"1": "Front view"}},
        "visual_task_profile": {
            "subject_entities": [{"attributes": '{"face_visible": true}'}],
            "evidence": [{"value": '"user request"', "metadata": "{}"}],
        }
    }

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"```json\n{json.dumps(response_data)}\n```",
                    }
                ]
            }

    class FakeClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def post(self, _url, *, headers, json):
            calls.append(json)
            return FakeResponse()

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setattr(brain_providers, "_is_claude_sonnet_55", lambda _model: True)
    import httpx

    monkeypatch.setattr(httpx, "Client", FakeClient)
    request = BrainRunRequest(
        user_input="Create one real-camera portrait of a person.",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"require_real_images": True},
    )

    result = _claude_transport()._run_anthropic_compatible(request)  # noqa: SLF001 - outbound contract

    output_config = calls[0]["output_config"]
    assert output_config["format"]["type"] == "json_schema"
    assert output_config["format"]["schema"]["additionalProperties"] is False
    assert result["image_set_plan"]["shot_plan"] == ["Front view"]
    assert result["visual_task_profile"]["subject_entities"][0]["attributes"] == {"face_visible": True}
    assert result["visual_task_profile"]["evidence"][0] == {
        "value": "user request",
        "metadata": {},
    }


@pytest.mark.parametrize(
    ("termination", "stop_reason", "response_text", "failure_kind", "field_path"),
    [
        ({"stop_reason": "max_tokens"}, "max_tokens", "private-response-marker", "output_truncated", "$"),
        ({"finish_reason": "length"}, "length", "", "output_truncated", "$"),
        ({"incomplete_details": {"reason": "max_output_tokens"}}, "max_output_tokens", "", "output_truncated", "$"),
        ({"stop_reason": "end_turn"}, "end_turn", '{"data":"private-response-marker"', "malformed_json", "$"),
        ({"stop_reason": "end_turn"}, "end_turn", "", "empty_json", "$"),
        ({"stop_reason": "end_turn"}, "end_turn", "[]", "non_object_json", "$"),
        (
            {"stop_reason": "end_turn", "content": {"private-answer-key": "private-response-marker"}},
            "end_turn",
            "",
            "invalid_response_envelope",
            "content",
        ),
        (
            {"stop_reason": "private-stop-marker"},
            "other",
            '{"visual_task_profile":{"evidence":[{"metadata":"private-response-marker"}]}}',
            "invalid_wire_json_value",
            "visual_task_profile.evidence[].metadata",
        ),
    ],
)
def test_claude_diagnostics_record_each_attempt_without_content(
    monkeypatch, caplog, termination, stop_reason, response_text, failure_kind, field_path,
) -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers
    import httpx

    responses = iter(
        [
            {"content": [{"type": "text", "text": response_text}], **termination},
            {
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": '{"private-answer-key":"private-response-marker"}'}],
            },
        ]
    )

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return next(responses)

    class FakeClient:
        def __init__(self, *, timeout) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            pass

        def post(self, _url, *, headers, json):
            return FakeResponse()

    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "private-api-key-marker")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    # This fixture implements Claude's wire format only. A model environment
    # variable alone no longer selects the first provider.
    monkeypatch.setattr(brain_providers, "build_v3_model_candidates",
                        lambda *_: (("anthropic", "claude-sonnet-5-5"),))
    monkeypatch.setattr(httpx, "Client", FakeClient)
    caplog.set_level("INFO", logger="uvicorn.error")
    request = BrainRunRequest(
        user_input="private-prompt-marker",
        stage="plan",
        scenario_id="general_creative",
        template_id="general_template",
        requested_image_count=1,
        metadata={"require_real_images": True},
    )
    operation_id = "doc277_project_planning_123456abcd"
    operation_context = brain_providers.claude_planning_operation_id
    token = operation_context.set(operation_id)
    try:
        result = V3LLMBrainProvider().run(request)
    finally:
        operation_context.reset(token)

    assert result["private-answer-key"] == "private-response-marker"
    marker = "V3_CLAUDE_ATTEMPT "
    attempts = [json.loads(entry.message.removeprefix(marker)) for entry in caplog.records if entry.message.startswith(marker)]
    assert len(attempts) == 2
    assert [item["operation_id"] for item in attempts] == [operation_id, operation_id]
    assert [item["stage"] for item in attempts] == ["plan", "plan"]
    assert [item["retry_kind"] for item in attempts] == ["initial", "serialization_retry"]
    assert attempts[0]["stop_reason"] == stop_reason
    assert attempts[0]["failure_kind"] == failure_kind
    assert attempts[0]["field_path"] == field_path
    assert attempts[1]["stop_reason"] == "end_turn"
    assert attempts[1]["failure_kind"] is None
    assert attempts[1]["field_path"] is None
    assert attempts[0]["client_request_id"] != attempts[1]["client_request_id"]
    assert attempts[0]["schema_sha256"] == attempts[1]["schema_sha256"]
    assert len(attempts[1]["schema_sha256"]) == 64
    assert attempts[1]["response_shape"] == {
        "image_set_plan": "missing",
        "visual_task_profile": "missing",
        "capability_activation_intent": "missing",
        "prompt_guidance": "missing",
    }
    assert "private-" not in caplog.text
    assert "gateway.example.test" not in caplog.text


def test_claude_json_fence_unwrap_rejects_prose_and_partial_wrappers() -> None:
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    wrapped = '```json\n{"ok": true}\n```'
    assert brain_providers._unwrap_anthropic_json_markdown_fence(wrapped) == '{"ok": true}'  # noqa: SLF001
    invalid_wrappers = (
        'Here is the JSON:\n' + wrapped,
        '```json\n{"ok": true}',
    )
    for invalid in invalid_wrappers:
        unchanged = brain_providers._unwrap_anthropic_json_markdown_fence(invalid)  # noqa: SLF001
        assert unchanged == invalid
        with pytest.raises(BrainInvalidJsonResponse, match="malformed JSON"):
            brain_providers._loads_json_object(unchanged)  # noqa: SLF001


@pytest.mark.parametrize(
    ("encoded", "target"),
    [
        ('{"x":1,"x":2}', "attributes"),
        ('{"nested":{"x":1,"x":2}}', "metadata"),
        ("NaN", "value"),
        ("Infinity", "value"),
        ("-Infinity", "value"),
    ],
)
def test_anthropic_wire_restoration_rejects_non_strict_json(encoded, target) -> None:
    paths = {
        "attributes": (("visual_task_profile", "subject_entities", "[]", "attributes"), "object"),
        "metadata": (("visual_task_profile", "evidence", "[]", "metadata"), "object"),
        "value": (("visual_task_profile", "evidence", "[]", "value"), "any"),
    }
    path, field_expected = paths[target]
    response = {
        "visual_task_profile": {
            "subject_entities": [{"attributes": "{}"}],
            "evidence": [{"value": "null", "metadata": "{}"}],
        }
    }
    if target == "attributes":
        response["visual_task_profile"]["subject_entities"][0]["attributes"] = encoded
    else:
        response["visual_task_profile"]["evidence"][0][target] = encoded

    with pytest.raises(ValueError, match="valid serialized JSON"):
        restore_anthropic_structured_output(response, ((path, field_expected),))


def test_anthropic_refusal_block_stops_before_kimi_backup(monkeypatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "stop_reason": "end_turn",
                "content": [{"type": "refusal", "text": "blocked"}],
            }

    class FakeClient:
        def __init__(self, *, timeout) -> None:
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "one-unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("V3_LLM_BRAIN_BACKUP_MODEL", "gpt-6.1-sol")
    import httpx

    monkeypatch.setattr(httpx, "Client", FakeClient)
    provider = V3LLMBrainProvider()
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainCandidateBudgetExceeded
    openai_calls = []

    def fail_primary(self, *args, **kwargs):
        openai_calls.append(self.model)
        raise BrainCandidateBudgetExceeded("first slot unavailable")

    monkeypatch.setattr(V3LLMBrainProvider, "_run_openai_compatible", fail_primary)
    with pytest.raises(BrainPolicyRefusalError):
        provider.run(BrainRunRequest(user_input="Create one direction."))
    assert openai_calls == ["gpt-6.3-astra"]


def test_openai_brain_can_use_codex_compatible_complete_chat_transport(monkeypatch) -> None:
    from app.config import settings

    calls: list[dict[str, object]] = []

    class FakeCompletions:
        def create(self, **kwargs):  # noqa: ANN003
            calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"remote": true}'),
                        finish_reason="stop",
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_nonstream")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-5.6-terra")
    monkeypatch.setenv("V3_LLM_BRAIN_TIMEOUT_SECONDS", "120")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_llm_model", "gpt-5.6-terra")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    result = _openai_transport("gpt-5.6-terra")._run_single_model(
        BrainRunRequest(user_input="Create one remote photography direction.")
    )

    assert result["remote"] is True
    assert len(calls) == 1
    payload = calls[0]
    assert payload["model"] == "gpt-5.6-terra"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["temperature"] == 0
    assert payload["max_tokens"] == 20000
    import httpx

    assert isinstance(payload["timeout"], httpx.Timeout)
    assert payload["timeout"].connect == 8.0
    assert payload["timeout"].read == 120.0
    assert payload["timeout"].write == 120.0
    assert payload["timeout"].pool == 120.0
    assert "stream" not in payload


def test_gpt6_nonstream_chat_uses_max_completion_tokens(monkeypatch) -> None:
    from app.config import settings

    calls: list[dict[str, object]] = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"remote": true}'),
                        finish_reason="stop",
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_nonstream")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_REASONING_EFFORT", "high")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    result = _openai_transport("gpt-6.1-sol")._run_single_model(BrainRunRequest(user_input="Create a visual plan."))

    assert result["remote"] is True
    assert len(calls) == 1
    payload = calls[0]
    assert payload["max_completion_tokens"] == 20000
    assert "max_tokens" not in payload
    assert payload["reasoning_effort"] == "high"
    assert "temperature" not in payload


def test_openai_responses_transport_caps_connect_timeout(monkeypatch) -> None:
    from app.config import settings

    calls: list[dict[str, object]] = []

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            calls.append(kwargs)
            return SimpleNamespace(output_text='{"remote": true}')

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "responses")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-5.6-terra")
    monkeypatch.setenv("V3_LLM_BRAIN_TIMEOUT_SECONDS", "120")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_llm_model", "gpt-5.6-terra")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    result = V3LLMBrainProvider().run(
        BrainRunRequest(user_input="Create one remote photography direction.")
    )

    assert result["remote"] is True
    assert len(calls) == 1
    import httpx

    timeout = calls[0]["timeout"]
    assert isinstance(timeout, httpx.Timeout)
    assert timeout.connect == 8.0
    assert timeout.read == 120.0
    assert timeout.write == 120.0
    assert timeout.pool == 120.0


def test_openai_chat_protocol_mismatch_remains_typed_and_is_not_rewrapped(monkeypatch) -> None:
    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls = {"stream": 0}

    def fake_stream(**kwargs):  # noqa: ANN003
        calls["stream"] += 1
        raise BrainProtocolMismatchError("Chat Completions endpoint returned a Responses API stream event")

    # Current main routes through the unified gateway; no real credentials.
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "brain-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.delenv("V3_LLM_BRAIN_TRANSPORT", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=object))
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    with pytest.raises(BrainProtocolMismatchError, match="Responses API stream event"):
        _openai_transport("gpt-6.1-sol")._run_single_model(BrainRunRequest(user_input="Create one remote photography direction."))
    assert calls["stream"] == 1


def test_openai_brain_does_not_switch_protocol_on_auth_failure(monkeypatch) -> None:
    """Authentication failures remain a hard remote-Brain failure."""

    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls = {"chat": 0}

    class UnauthorizedError(RuntimeError):
        status_code = 401

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            raise UnauthorizedError("unauthorized")

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    def fake_stream(**kwargs):  # noqa: ANN003
        calls["chat"] += 1
        return '{"remote": true}'

    # Current main routes through the unified gateway; no real credentials.
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "brain-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "responses")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "openai")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    with pytest.raises(brain_providers.BrainProviderError, match="remote brain provider failed"):
        V3LLMBrainProvider()._run_openai_compatible(  # noqa: SLF001 - transport contract
            BrainRunRequest(user_input="Create one remote photography direction.")
        )
    assert calls["chat"] == 0


@pytest.mark.parametrize("first_content", ['{"remote": ', ""])
def test_remote_brain_recovers_one_unusable_json_reply_without_local_repair(monkeypatch, first_content) -> None:
    """The same remote Brain may redo serialization once, never a local plan."""

    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: list[dict[str, object]] = []

    def fake_stream(**kwargs):  # noqa: ANN003
        calls.append(kwargs)
        return first_content if len(calls) == 1 else '{"remote": true}'

    monkeypatch.delenv("V3_LLM_BRAIN_PROVIDER", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_API_KEY", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_BASE_URL", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_stream")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_llm_model", "deepseek-primary")
    monkeypatch.setattr(settings, "deepseek_llm_api_key", "deepseek-test-key")
    monkeypatch.setattr(settings, "deepseek_llm_base_url", "https://brain.example.test/v1")
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    provider = V3LLMBrainProvider()
    provider.model = "gpt-6.1-sol"
    provider.provider = "openai"
    result = provider._run_single_model(BrainRunRequest(user_input="Create one natural portrait."))  # noqa: SLF001 - same-candidate recovery

    assert result["remote"] is True
    transport = result["_alchemy_brain_transport"]
    assert {
        key: transport[key]
        for key in (
            "attempts",
            "json_serialization_recovery_attempted",
            "json_serialization_recovery_succeeded",
        )
    } == {
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": True,
    }
    assert len(calls) == 2
    assert calls[0]["payload"]["messages"][1] == calls[1]["payload"]["messages"][1]
    assert "TRANSPORT RECOVERY" not in calls[0]["payload"]["messages"][0]["content"]
    assert "TRANSPORT RECOVERY" in calls[1]["payload"]["messages"][0]["content"]
    assert all("temperature" not in call["payload"] for call in calls)


def test_remote_brain_stops_after_one_invalid_json_recovery(monkeypatch) -> None:
    """Two malformed replies fail closed; no third remote request is allowed."""

    from app.config import settings

    attempts = 0

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            nonlocal attempts
            attempts += 1
            return SimpleNamespace(output_text='{"remote":')

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "responses")
    monkeypatch.delenv("V3_LLM_BRAIN_MODEL", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_llm_model", "deepseek-primary")
    monkeypatch.setattr(settings, "deepseek_llm_api_key", "deepseek-test-key")
    monkeypatch.setattr(settings, "deepseek_llm_base_url", "https://brain.example.test/v1")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    with pytest.raises(BrainInvalidJsonResponse, match="after one bounded serialization recovery") as exc_info:
        provider = V3LLMBrainProvider()
        provider.model = "gpt-6.1-sol"
        provider.provider = "openai"
        provider._run_single_model(BrainRunRequest(user_input="Create one natural portrait."))  # noqa: SLF001 - same-candidate recovery

    assert attempts == 2
    assert exc_info.value.safe_metadata() == {
        "schema_version": "v3_brain_serialization_failure_v1",
        "stage": "generate",
        "transport_error_class": "invalid_json_response",
        "error_family": "json_decode",
        "json_failure_kind": "malformed_json",
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": False,
        "json_parse_started": True,
        "json_parse_completed": False,
    }


def test_remote_brain_recovers_one_output_token_truncation_without_local_repair(monkeypatch) -> None:
    """A transport length finish may recover once through the same frozen request."""

    from app.config import settings
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain_providers

    calls: list[dict[str, object]] = []

    def fake_stream(**kwargs):  # noqa: ANN003
        calls.append(kwargs)
        if len(calls) == 1:
            raise BrainOutputTruncated("test output limit")
        return '{"remote": true}'

    monkeypatch.delenv("V3_LLM_BRAIN_PROVIDER", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_API_KEY", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_BASE_URL", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_MAX_TOKENS", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "chat_stream")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_llm_model", "deepseek-primary")
    monkeypatch.setattr(settings, "deepseek_llm_api_key", "deepseek-test-key")
    monkeypatch.setattr(settings, "deepseek_llm_base_url", "https://brain.example.test/v1")
    monkeypatch.setattr(brain_providers, "_collect_openai_chat_completion_stream", fake_stream)

    provider = V3LLMBrainProvider()
    provider.model = "gpt-6.1-sol"
    provider.provider = "openai"
    result = provider._run_single_model(BrainRunRequest(user_input="Create one natural portrait."))  # noqa: SLF001 - same-candidate recovery

    assert result["remote"] is True
    assert result["_alchemy_brain_transport"]["attempts"] == 2
    assert len(calls) == 2
    assert calls[0]["payload"]["messages"][1] == calls[1]["payload"]["messages"][1]
    assert all(call["payload"]["max_completion_tokens"] == 20000 for call in calls)
    assert all("max_tokens" not in call["payload"] for call in calls)


def test_remote_brain_stops_after_one_output_token_truncation(monkeypatch) -> None:
    """Two length finishes remain fail-closed and retain their safe diagnosis."""

    from app.config import settings

    attempts = 0

    class FakeResponses:
        def create(self, **kwargs):  # noqa: ANN003
            nonlocal attempts
            attempts += 1
            return SimpleNamespace(
                output_text='{"remote":',
                incomplete_details=SimpleNamespace(reason="max_output_tokens"),
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            self.responses = FakeResponses()

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_TRANSPORT", "responses")
    monkeypatch.delenv("V3_LLM_BRAIN_MODEL", raising=False)
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-test-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://brain.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_llm_model", "deepseek-primary")
    monkeypatch.setattr(settings, "deepseek_llm_api_key", "deepseek-test-key")
    monkeypatch.setattr(settings, "deepseek_llm_base_url", "https://brain.example.test/v1")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))

    with pytest.raises(BrainOutputTruncated, match="truncated after one bounded") as exc_info:
        provider = V3LLMBrainProvider()
        provider.model = "gpt-6.1-sol"
        provider.provider = "openai"
        provider._run_single_model(BrainRunRequest(user_input="Create one natural portrait."))  # noqa: SLF001 - same-candidate recovery

    assert attempts == 2
    assert exc_info.value.safe_metadata() == {
        "schema_version": "v3_brain_truncated_response_v1",
        "stage": "generate",
        "transport_error_class": "truncated_response",
        "error_family": "output_truncated",
        "json_failure_kind": "output_truncated",
        "attempts": 2,
        "json_serialization_recovery_attempted": True,
        "json_serialization_recovery_succeeded": False,
        "json_parse_started": False,
        "json_parse_completed": False,
    }


def test_remote_brain_uses_astra_first_and_uses_unified_credentials(monkeypatch) -> None:
    from app.config import settings

    monkeypatch.setenv("V3_LLM_BRAIN_PROVIDER", "openai")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("V3_LLM_BRAIN_API_KEY", "brain-override-key")
    monkeypatch.setenv("V3_LLM_BRAIN_BASE_URL", "https://override.example.test/v1")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "unified-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://unified.example.test/v1")
    monkeypatch.setattr(settings, "default_llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_llm_api_key", "deepseek-test-key")

    provider = V3LLMBrainProvider()

    assert provider.provider == "openai"
    assert provider.model == "gpt-6.3-astra"
    api_key, base_url = provider._credentials()  # noqa: SLF001 - configuration boundary assertion
    assert api_key == "unified-key"
    assert base_url == "https://unified.example.test/v1"


def test_remote_brain_unknown_model_cannot_override_primary(monkeypatch) -> None:
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "true")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "custom-unmapped-model")
    provider = V3LLMBrainProvider()

    assert provider.provider == "openai"
    assert provider.model == "gpt-6.3-astra"


def test_remote_brain_rejects_internally_inconsistent_image_set_plan(monkeypatch) -> None:
    class InconsistentImageSetProvider:
        provider = "openai"
        model = "remote-cardinality-test"

        def available(self, *, force: bool = False) -> bool:
            return True

        def run(self, request):  # noqa: ANN001
            return {
                "image_set_plan": {
                    "set_goal": "incorrectly over-expanded plan",
                    "image_count": 1,
                    "shot_plan": ["first", "second", "third"],
                },
                "prompt_guidance": {"optimized_direction": "remote creative direction remains usable"},
            }

    monkeypatch.setenv("V3_LLM_BRAIN_ENABLED", "true")
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "true")
    adapter = V3LLMBrainAdapter(provider=InconsistentImageSetProvider())
    request = adapter.build_request(
        user_input="Create one calm continuation image.",
        stage="generate",
        scenario_id="general_creative",
        template_id="general_template",
        metadata={"requested_image_count": 1, "require_real_images": True},
    )

    result = adapter.run(request)

    assert result.llm_used is True
    assert result.fallback_used is False
    assert result.image_set_plan.image_count == 1
    assert result.image_set_plan.shot_plan == []
    assert result.audit["remote_contract_partial_fallback"] is True
    assert result.audit["remote_contract_rejected_sections"] == [
        "image_set_plan",
        "visual_task_profile",
        "capability_activation_intent",
    ]


def test_provider_reads_project_reference_assets_for_continuation(tmp_path, monkeypatch) -> None:
    from app.config import settings

    old_key = settings.openai_api_key
    old_provider = settings.default_image_provider
    settings.openai_api_key = "test-key"
    settings.default_image_provider = "openai_gpt_image"

    reference_path = _write_reference(tmp_path / "selected-style.png")
    asset = AssetSpec(
        asset_id="asset_v3_brain",
        asset_type=AssetType.SINGLE_IMAGE,
        platform=Platform.GENERIC_SOCIAL,
        aspect_ratio="1:1",
        purpose="same-style continuation",
    )
    prompt = PromptCompilationResult(
        prompt_compilation_id="prompt_v3_brain",
        asset_id=asset.asset_id,
        visual_prompt="clean bright social cover",
        negative_prompt="fake text",
        text_policy="do_not_render_final_text_in_image_model",
        style_notes=["clean"],
        layout_notes=["center subject"],
    )
    request = GenerationRequest(
        asset_spec=asset,
        prompt_compilation=prompt,
        condition_plan=ConditionPlan(condition_plan_id="condition_v3_brain", asset_id=asset.asset_id),
        generation_plan=GenerationPlan(
            generation_plan_id="generation_v3_brain",
            asset_id=asset.asset_id,
            provider_strategy=ProviderStrategy.REFERENCE_CONDITIONED_PROVIDER,
            candidate_count=1,
            max_refine_rounds=0,
        ),
        metadata={
            "job_id": "job_v3_brain_provider",
            "llm_brain": {
                "llm_used": True,
                "fallback_used": False,
                "canonical_provider_prompts": [
                    {
                        "output_index": 1,
                        "prompt": "A clean bright social cover continuing the admitted reference direction.",
                        "review_status": "approved",
                    }
                ],
            },
            "reference_assets": [
                {
                    "asset_id": "v3_output_selected",
                    "role": "style",
                    "file_path": str(reference_path),
                    "filename": reference_path.name,
                    "mime_type": "image/png",
                }
            ],
        },
    )

    async def fake_generate(self, provider_name, app_request):  # noqa: ANN001
        assert provider_name == "openai_gpt_image"
        assert app_request.asset_plan["provider_input_plan"]["reference_image_count"] == 1
        assert app_request.asset_plan["assets"][0]["storage_path"] == str(reference_path)
        return ImageGenerationResult(
            provider="openai_gpt_image",
            model="test-image-model",
            outputs=[{"b64_json": _png_base64(), "mime_type": "image/png", "format": "png"}],
        )

    monkeypatch.setattr(ProductionImageGenerationProvider, "_generate_with_app_provider", fake_generate)
    try:
        provider = ProductionImageGenerationProvider(output_store=V3GeneratedOutputStore(tmp_path / "outputs"))
        response = provider.generate(request)
    finally:
        settings.openai_api_key = old_key
        settings.default_image_provider = old_provider

    assert response.provider_metadata["reference_asset_count"] == 1
    assert response.candidates[0].metadata["reference_asset_ids"] == ["v3_output_selected"]


def test_selected_generated_output_context_keeps_public_identity_without_file_path(tmp_path) -> None:
    project_store = PersistentProjectStore(tmp_path / "v3_projects")
    output_store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    service = V3ProductApiService(output_store=output_store)
    handlers = V3ProductRouteHandlers(service=service, project_store=project_store)
    project = handlers.post_projects({"user_goal": "Create a clean bright portrait-led project"})["project"]
    job = handlers.post_project_job(project["project_id"], {"user_input": "Create the first portrait cover"})
    record = output_store.save_base64_output(
        job_id=job["job_id"],
        candidate_id="candidate_selected_file_path",
        asset_id="asset_selected_file_path",
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
    )
    _mark_output_formally_delivered(handlers, project_id=project["project_id"], output=record)
    restarted = V3ProductRouteHandlers(
        service=V3ProductApiService(output_store=output_store),
        project_store=PersistentProjectStore(tmp_path / "v3_projects"),
    )

    selected = restarted.post_project_job_select(
        project["project_id"],
        job["job_id"],
        {"selected_candidate_id": "candidate_selected_file_path"},
    )

    context_ref = selected["context"]["selected_reference_assets"][0]
    assert selected["context"]["selected_output_assets"][0]["output_id"] == record.output_id
    assert selected["context"]["visual_continuity_strength"] == "strong"
    assert record.output_id in selected["context"]["visual_grammar_snapshot"]["positive_anchor_output_ids"]
    assert selected["context"]["selected_visual_references"]
    assert context_ref["source_type"] == "generated_selected"
    assert "file_path" not in context_ref
    assert context_ref["output_id"] == record.output_id
    internal_project = restarted.project_service._require_project(project["project_id"])
    assert internal_project.latest_context is not None
    assert internal_project.latest_context.selected_reference_assets[0]["file_path"] == record.file_path


def test_project_can_select_a_persisted_partial_output_while_the_job_record_remains_blocked(tmp_path) -> None:
    project_store = PersistentProjectStore(tmp_path / "v3_projects")
    output_store = V3GeneratedOutputStore(storage_root=tmp_path / "v3_outputs")
    service = V3ProductApiService(output_store=output_store)
    handlers = V3ProductRouteHandlers(service=service, project_store=project_store)
    project = handlers.post_projects({"user_goal": "Create a clean glass still-life project"})["project"]
    job = handlers.post_project_job(
        project["project_id"],
        {"user_input": "Create a two-image clean glass still-life set."},
    )
    job_record = service.job_store.get(job["job_id"])
    assert job_record is not None
    job_record.status = ProductJobStatusValue.BLOCKED
    job_record.warnings.append("later_role_provider_failure")
    service.job_store.save(job_record)
    output = output_store.save_base64_output(
        job_id=job["job_id"],
        candidate_id="candidate_partial_project_output",
        asset_id="asset_partial_project_output",
        provider="test_provider",
        model="gpt-image-2",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
    )
    # The completed partial output is independently deliverable even though
    # the later role left the append-only Job blocked.  Persist that closure
    # so selection tests the partial-recovery contract, not an unverified
    # output masquerading as a continuation anchor.
    _mark_output_formally_delivered(handlers, project_id=project["project_id"], output=output)

    selected = handlers.post_project_job_select(
        project["project_id"],
        job["job_id"],
        {"selected_candidate_id": "candidate_partial_project_output"},
    )

    assert selected["status"] == "selected"
    assert selected["job_status"]["metadata"]["selected_from_restored_outputs"] is True
    assert selected["context"]["selected_output_assets"][0]["output_id"] == output.output_id
