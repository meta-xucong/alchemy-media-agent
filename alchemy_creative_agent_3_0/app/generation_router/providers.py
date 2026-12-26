"""V3-owned generation provider contracts."""

from __future__ import annotations

from ..reference_input_plan import PLAN_KEY, SCHEMA as NO_IMAGE_SHA_REFERENCE_PLAN_SCHEMA, plan_from_metadata, digest as reference_plan_digest
from .suite_reference import appearance_views, planned_regions, representation, use_appearance_views

import asyncio
from dataclasses import dataclass, field
import hashlib
import json
import math
from pathlib import Path
import re
import threading
import time
from types import SimpleNamespace
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..creative_core.prompt_language import (
    product_language_allowed,
    split_positive_and_negative_prompt,
    strip_negated_product_phrases,
)
from ..creative_core.mcp_reference_partition import (
    McpBodyReferencePartition,
    build_mcp_body_reference_partition,
)
from ..creative_core.rules import stable_id
from ..creative_core.doc281_output_plan_binding import (
    DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY,
    DOC73_AUTO_IDENTITY_ANCHOR_SKELETON_KEY,
    doc281_output_index_from_plan_position,
    issue_doc73_auto_identity_anchor_source_skeleton,
    issue_doc73_auto_identity_anchor_target_skeleton,
    issue_doc281_output_plan_binding,
)
from ..condition_engine.providers import ProviderCapabilities
from ..general_canvas import GeneralCanvas, canvas_for, prompt_canvas
from ..schemas import AssetSpec, CandidateResult, ConditionPlan, GenerationPlan, LayoutPlan, PromptCompilationResult
from ..shared_capabilities.visual_cluster.adaptive_reference import infer_target_framing, infer_target_view
from ..shared_capabilities.visual_cluster.contracts import (
    VariationExecutionContractResolutionError,
    VariationExecutionContract,
    resolve_general_format_layout_render_spec,
)
from ..visual_assets.body_silhouette_source_standard import (
    BODY_SILHOUETTE_MCP_CLOTHING_ABSENCE_FINDING,
    body_silhouette_age6_cross_view_naturalness_contract,
    body_silhouette_fixed_full_body_framing_contract,
    body_silhouette_mcp_materialization_channel_contract,
    body_silhouette_mcp_materialization_prompt_findings,
    body_silhouette_integrated_whole_person_synthesis_contract,
)
from ..visual_assets.character_card import (
    BodySilhouetteBackdropPresentationContract,
    default_body_silhouette_garment_continuity_contract,
    BodySilhouetteHairContinuityContract,
    BodyRefreshPresentationIntent,
    unspecified_body_refresh_presentation_intent,
)
from ..visual_assets.body_proportion_evidence_profile import (
    BODY_REFRESH_REFERENCE_AGE_SCOPE,
    BodyMorphologyEvidenceProfile,
    BodyRefreshAnalysisContext,
    require_current_body_refresh_analysis_context,
)
from ..llm_brain.finalizer_lifecycle import safe_prompt_validation
from ..llm_brain.prompt_policy import (
    V3_BRAIN_SOURCE_PROJECTION_CONTRACT_REV,
    V3_UNIFIED_PROMPT_COMPRESSION_POLICY_REV,
    V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_SAFE_UTF8_BYTES,
    V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_HARD_LIMIT_CHARS,
    validate_brain_source_projection_receipt,
    validate_unified_prompt_record,
)
from ..scenario_packs.ecommerce.reference_projection import (
    PhysicalProductReferenceProjection,
    ProductTruthAdmission,
)
from ..scenario_packs.ecommerce.contracts import (
    ecommerce_product_truth_reference_budget,
    ecommerce_product_truth_selection_contract_issues,
)
from ..scenario_packs.ecommerce.physical_renderer_reference_plan import (
    DOC269_MAX_REFERENCE_IMAGES,
    DOC269_PHYSICAL_PLAN_NO_IMAGE_SHA_SCHEMA,
    NativeEcommerceBodyReferenceBinding,
    NativeEcommerceIdentityBinding,
    PhysicalRendererReferencePlan,
)
from app.providers.base import ProviderRuntimeError
from .mcp_materialization import (
    McpMaterializationError,
    McpMaterializationHandoffStore,
)


def safe_runtime_execution_budget(execution_audit: Any) -> dict[str, Any]:
    """Project only deadline ownership facts that are safe for Job clients.

    The full Provider failure record is intentionally internal: it can contain
    messages, upstream transport details, and other material that does not
    belong on a Project or browser surface.  Acceptance still needs to know
    whether one gateway-owned outer operation was allowed to use its configured
    budget, so keep this deliberately small, bounded read model reusable by
    generic and specialized execution paths.
    """

    audit = execution_audit if isinstance(execution_audit, dict) else {}
    if not audit:
        return {}

    projected: dict[str, Any] = {}
    if isinstance(audit.get("gateway_managed_failover"), bool):
        projected["gateway_managed_failover"] = audit["gateway_managed_failover"]

    for source_keys, public_key, maximum in (
        (("gateway_managed_failover_timeout_seconds", "gateway_budget_seconds"), "gateway_budget_seconds", 7200.0),
        (("outer_timeout_seconds",), "outer_timeout_seconds", 7200.0),
    ):
        raw_value = next((audit.get(key) for key in source_keys if audit.get(key) is not None), None)
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and 0.0 < value <= maximum:
            projected[public_key] = value

    try:
        attempts = int(audit.get("outer_max_attempts"))
    except (TypeError, ValueError):
        attempts = 0
    if 1 <= attempts <= 10:
        projected["outer_max_attempts"] = attempts
    return projected


def configured_provider_execution_identity(
    *,
    provider_name: str,
    model: str,
    operation: str,
    transport_profile: str,
) -> dict[str, str]:
    """Canonical server-owned identity for the selected image execution route."""

    values = {
        "provider_name": str(provider_name or "").strip(),
        "model": str(model or "").strip(),
        "operation": str(operation or "").strip(),
        "transport_profile": str(transport_profile or "").strip(),
    }
    if not all(values.values()):
        raise ValueError("provider_execution_identity_incomplete")
    capability_suffix = (
        "hard_input_image_edit_v1"
        if values["operation"] == "image_edit"
        else "text_image_generate_v1"
        if values["operation"] == "image_generate"
        else f"{values['operation']}_v1"
    )
    return {
        "schema_version": "v3_provider_execution_audit_v1",
        "authority": "v3_generation_router",
        "provider_capability_id": f"{values['provider_name']}:{capability_suffix}",
        "provider_name": values["provider_name"],
        "model": values["model"],
        "operation": values["operation"],
        "route_identity": "configured:{provider_name}:{model}:{transport_profile}".format(**values),
    }


class ReferenceInputAdmissionError(ProviderRuntimeError, ValueError):
    """Backward-compatible local admission failure for a required reference.

    Doc109 callers already treat an unmaterialized selected reference as a
    ``ValueError``.  The mixed type preserves that public contract while also
    carrying the Provider-style provenance required by Doc117.
    """


REFERENCE_INPUT_CONTRACT_FAILURE_CLASSIFICATION = "non_retryable_input_contract_failure"
REFERENCE_INPUT_CONTRACT_FAILURE_CODES = frozenset(
    {
        "reference_input_unsupported",
        "reference_input_capability_mismatch",
        "reference_input_rejected",
        "ecommerce_product_truth_selection_missing",
        "ecommerce_product_truth_pool_invalid",
        "ecommerce_product_truth_selection_invalid",
        "ecommerce_product_truth_pool_mismatch",
        "ecommerce_product_truth_selection_unavailable",
        "body_mcp_reference_partition_invalid",
        "body_refresh_source_mode_invalid",
        "body_reference_partition_forbidden_for_inference",
        "body_refresh_target_age_scope_mismatch",
        "body_proportion_analysis_context_missing",
        "body_proportion_analysis_context_invalid",
        "body_proportion_analysis_context_mismatch",
    }
)
REFERENCE_INPUT_CONTRACT_FALLBACK_CODE = "reference_input_contract_invalid"


class McpHandoffProvenance(BaseModel):
    """Internal proof issued by the core consumer after handoff validation."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    handoff_id: str
    operation_id: str
    prompt_sha256: str
    reference_asset_hashes: list[str]
    rendering_contract_fingerprint: str


class GenerationRequest(BaseModel):
    asset_spec: AssetSpec | None = None
    layout_plan: LayoutPlan | None = None
    prompt_compilation: PromptCompilationResult
    condition_plan: ConditionPlan
    generation_plan: GenerationPlan
    metadata: dict = Field(default_factory=dict)
    body_refresh_analysis_context: BodyRefreshAnalysisContext | None = Field(
        default=None,
        exclude=True,
        repr=False,
    )
    mcp_handoff_provenance: McpHandoffProvenance | None = Field(
        default=None,
        exclude=True,
        repr=False,
    )
    native_ecommerce_identity_binding: NativeEcommerceIdentityBinding | None = Field(
        default=None,
        exclude=True,
        repr=False,
    )
    native_ecommerce_body_reference_binding: NativeEcommerceBodyReferenceBinding | None = Field(
        default=None,
        exclude=True,
        repr=False,
    )

@dataclass(frozen=True)
class ProviderPromptMaterialization:
    """The renderer-neutral portion of one GPT Image 2 request.

    This is deliberately produced before provider selection or client
    construction.  It is the only authority for the final prompt handed to a
    renderer, whether that renderer is the Web Provider or an explicitly
    enabled local Codex conversation bridge.
    """

    generation_prompt: str
    prompt_sha256: str
    size: str
    quality: str
    output_format: str
    reference_assets: list[dict[str, Any]]
    asset_plan: dict[str, Any]
    protected_user_direction: str
    prompt_audit: dict[str, Any]
    input_fidelity: str | None
    prompt_source: str = "legacy_local_materializer"
    size_adaptation: dict[str, Any] = field(default_factory=dict)
    background: str | None = None
    moderation: str | None = None
    output_compression: int | None = None


def build_provider_generation_request(
    *,
    asset_spec: AssetSpec,
    layout_plan: LayoutPlan,
    prompt_compilation: PromptCompilationResult,
    condition_plan: ConditionPlan,
    generation_plan: GenerationPlan,
    job_id: str | None = None,
    refine_round: int = 0,
    body_refresh_analysis_context: BodyRefreshAnalysisContext | None = None,
    mcp_handoff_provenance: McpHandoffProvenance | None = None,
    native_ecommerce_identity_binding: NativeEcommerceIdentityBinding | None = None,
    native_ecommerce_body_reference_binding: NativeEcommerceBodyReferenceBinding | None = None,
) -> GenerationRequest:
    """Build the frozen request shape consumed by the production provider.

    The Central Brain and every non-rendering adapter use this same factory.
    That prevents a planning surface from silently omitting frozen envelope or
    ledger facts before it asks the canonical prompt materializer to work.
    """

    metadata = generation_plan.metadata if isinstance(generation_plan.metadata, dict) else {}
    return GenerationRequest(
        asset_spec=asset_spec,
        layout_plan=layout_plan,
        prompt_compilation=prompt_compilation,
        condition_plan=condition_plan,
        generation_plan=generation_plan,
        body_refresh_analysis_context=body_refresh_analysis_context,
        mcp_handoff_provenance=mcp_handoff_provenance,
        native_ecommerce_identity_binding=native_ecommerce_identity_binding,
        native_ecommerce_body_reference_binding=native_ecommerce_body_reference_binding,
        metadata={
            "refine_round": refine_round,
            "mock_profile": metadata.get("mock_profile", "balanced"),
            **({PLAN_KEY:metadata[PLAN_KEY]} if PLAN_KEY in metadata else {}),
            "job_id": job_id or metadata.get("job_id"),
            "quality_mode": metadata.get("quality_mode", "standard"),
            "uploaded_assets": metadata.get("uploaded_assets", []),
            "reference_assets": metadata.get("reference_assets", []),
            "shared_capabilities": metadata.get("shared_capabilities", {}),
            "visual_cluster": metadata.get("visual_cluster", {}),
            "llm_brain": metadata.get("llm_brain", {}),
            "requested_image_count": metadata.get("requested_image_count"),
            "requested_image_size": metadata.get("requested_image_size"),
            "requested_image_size_source": metadata.get("requested_image_size_source"),
            "requested_image_aspect_ratio": metadata.get("requested_image_aspect_ratio"),
            "requested_image_aspect_ratio_source": metadata.get("requested_image_aspect_ratio_source"),
            "provider_image_options": metadata.get("provider_image_options"),
            "require_real_images": bool(metadata.get("require_real_images")),
            "real_image_generation": bool(metadata.get("real_image_generation")),
            "normalized_v3_job_intent": metadata.get("normalized_v3_job_intent"),
            "template_deliverable_plan": metadata.get("template_deliverable_plan"),
            "resolved_constraint_ledger": metadata.get("resolved_constraint_ledger"),
            "capability_execution_envelope": metadata.get("capability_execution_envelope"),
            "mode_execution_policy": metadata.get("mode_execution_policy", {}),
            "role_specific_generation_plan": metadata.get("role_specific_generation_plan", {}),
            "mode_role_recipe": metadata.get("mode_role_recipe", {}),
            "mode_role_key": metadata.get("mode_role_key"),
            "mode_role_label": metadata.get("mode_role_label"),
            "variation_mode_binding": metadata.get("variation_mode_binding"),
            "variation_execution_semantic_evidence_required": metadata.get(
                "variation_execution_semantic_evidence_required"
            ),
            "project_id": metadata.get("project_id"),
            "template_id": metadata.get("template_id"),
            "scenario_id": metadata.get("scenario_id"),
            "ecommerce_creative_context": metadata.get("ecommerce_creative_context"),
            "professional_product_truth_required": metadata.get(
                "professional_product_truth_required"
            ),
            "professional_ecommerce_product_truth_pool_asset_ids": metadata.get(
                "professional_ecommerce_product_truth_pool_asset_ids"
            ),
            "professional_ecommerce_contract_authority": metadata.get(
                "professional_ecommerce_contract_authority"
            ),
            "professional_ecommerce_product_truth_admission": metadata.get(
                "professional_ecommerce_product_truth_admission"
            ),
            "professional_ecommerce_physical_product_projection": metadata.get(
                "professional_ecommerce_physical_product_projection"
            ),
            "professional_ecommerce_physical_product_projections": metadata.get(
                "professional_ecommerce_physical_product_projections"
            ),
            "physical_renderer_reference_plans": metadata.get(
                "physical_renderer_reference_plans"
            ),
            "doc269_selected_continuation_admissions": metadata.get(
                "doc269_selected_continuation_admissions"
            ) or [],
            # Professional serial anchor stages are an explicit opt-in
            # materialization policy.  Preserve the server-owned strategy and
            # stage when the canonical planning result is projected into the
            # provider request; otherwise the provider cannot distinguish the
            # root anchor from a reviewed winner and silently falls back to
            # the ordinary two-derivative pair.
            "professional_identity_reference_strategy": metadata.get("professional_identity_reference_strategy"),
            "professional_reference_stage": metadata.get("professional_reference_stage"),
            "professional_anchor_capture_scope": metadata.get("professional_anchor_capture_scope"),
            "professional_anchor_reference_assets": metadata.get("professional_anchor_reference_assets"),
            "professional_anchor_initial_multi_source": metadata.get("professional_anchor_initial_multi_source"),
            "professional_character_card_preparation": metadata.get("professional_character_card_preparation"),
            "professional_character_card_stage": metadata.get("professional_character_card_stage"),
            "professional_character_card_slot": metadata.get("professional_character_card_slot"),
            "professional_character_card_candidate_index": metadata.get("professional_character_card_candidate_index"),
            "professional_character_card_candidate_count": metadata.get("professional_character_card_candidate_count"),
            "professional_character_card_source_class": metadata.get("professional_character_card_source_class"),
            "professional_character_card_body_refresh_source_mode": metadata.get(
                "professional_character_card_body_refresh_source_mode"
            ),
            "professional_character_card_body_model_context": metadata.get(
                "professional_character_card_body_model_context"
            ),
            "professional_character_card_body_refresh_contract_required": metadata.get(
                "professional_character_card_body_refresh_contract_required"
            ),
            "professional_character_card_body_refresh_presentation_intent": metadata.get(
                "professional_character_card_body_refresh_presentation_intent"
            ),
            "professional_character_card_face_view_binding": metadata.get(
                "professional_character_card_face_view_binding"
            ),
            "professional_body_refresh_analysis_context": metadata.get(
                "professional_body_refresh_analysis_context"
            ),
            "professional_character_card_attempt_round": metadata.get("professional_character_card_attempt_round"),
            "professional_character_card_reference_output_ids": metadata.get(
                "professional_character_card_reference_output_ids"
            ),
            "visual_auto_retry_active": metadata.get("visual_auto_retry_active", False),
            "visual_auto_retry_attempt": metadata.get("visual_auto_retry_attempt"),
            "retry_attempt": metadata.get("retry_attempt"),
            "visual_retry_reason_codes": metadata.get("visual_retry_reason_codes", []),
            "visual_retry_patch": metadata.get("visual_retry_patch", {}),
            "auto_batch_identity_anchor_policy": metadata.get("auto_batch_identity_anchor_policy", {}),
            "auto_batch_identity_anchor_applied": metadata.get("auto_batch_identity_anchor_applied", False),
            "auto_batch_identity_anchor_source_output_id": metadata.get("auto_batch_identity_anchor_source_output_id"),
            "auto_batch_identity_anchor_source_candidate_id": metadata.get("auto_batch_identity_anchor_source_candidate_id"),
            "doc73_batch_plan_digest": metadata.get("doc73_batch_plan_digest"),
            "doc73_auto_identity_anchor_receipt": metadata.get("doc73_auto_identity_anchor_receipt"),
            "doc73_auto_identity_anchor_reference": metadata.get("doc73_auto_identity_anchor_reference"),
            "output_index": metadata.get("output_index"),
            "industry": metadata.get("industry"),
            "user_input": metadata.get("user_input"),
            "normalized_input": metadata.get("normalized_input"),
            "veyra_user_id": metadata.get("veyra_user_id"),
            "provider_strategy": generation_plan.provider_strategy.value,
            "generation_channel": metadata.get("generation_channel", "provider"),
            "mcp_operation_id": metadata.get("mcp_operation_id"),
            "mcp_materialization": metadata.get("mcp_materialization"),
            # The central planner assigns one immutable output position. This
            # is server plan provenance, never a Provider response field.
            "doc281_output_plan_index": doc281_output_index_from_plan_position(
                metadata.get("output_index")
            ),
            "doc270_general_command_identity": metadata.get("doc270_general_command_identity"),
            "doc281_general_output_source_bindings_v1": metadata.get("doc281_general_output_source_bindings_v1"),
            "doc270_general_original_source_projection": metadata.get("doc270_general_original_source_projection"),
            "doc270_ecommerce_command_identity": metadata.get("doc270_ecommerce_command_identity"),
            "doc270_ecommerce_view_activation_receipts": metadata.get("doc270_ecommerce_view_activation_receipts"),
        },
    )


class GenerationResponse(BaseModel):
    candidates: list[CandidateResult]
    provider_metadata: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class GenerationProvider:
    """Provider interface for V3 generation and deterministic mock generation."""

    provider_name = "generation_provider"
    provider_version = "v3.2-generation-loop-mvp"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.provider_name,
            version=self.provider_version,
            supports_generation=True,
            supports_batch=True,
            requires_gpu=False,
            requires_network=False,
            is_deterministic=True,
        )

    def is_available(self) -> bool:
        return True

    def health_check(self) -> dict:
        return {"provider_name": self.provider_name, "available": self.is_available()}

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        raise NotImplementedError

    def _retry_patch(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            patch = projection.get("retry_patch") if isinstance(projection, dict) else None
            return dict(patch) if isinstance(patch, dict) else {}
        patch = request.metadata.get("visual_retry_patch")
        return dict(patch) if isinstance(patch, dict) else {}

    def _retry_attempt(self, request: GenerationRequest) -> int:
        raw = request.metadata.get("visual_auto_retry_attempt") or request.metadata.get("retry_attempt") or 0
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 0

    def _string_list(self, value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [part.strip() for part in value.split(",") if part.strip()]
        return []

    def _mode_role_recipe(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            if isinstance(projection, dict) and projection.get("template_id") == "ecommerce_template":
                # E-Commerce's Brain direction already belongs to the
                # template deliverable plan.  Do not relabel it as a generic
                # mode recipe or reintroduce a shared role vocabulary.
                return {}
            deliverables = projection.get("deliverables") if isinstance(projection, dict) else None
            if not isinstance(deliverables, list):
                return {}
            priority = getattr(request.asset_spec, "priority", None) if request.asset_spec is not None else None
            try:
                index = max(1, int(priority or 1))
            except (TypeError, ValueError):
                index = 1
            item = deliverables[index - 1] if index <= len(deliverables) else None
            if not isinstance(item, dict):
                return {}
            direction = str(item.get("image_intent") or "").strip()
            if not direction:
                return {}
            metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            general_role = metadata.get("general_mode_role_recipe")
            if (
                str(projection.get("template_id") or "").strip() == "general_template"
                and isinstance(general_role, dict)
                and str(general_role.get("role_key") or "").strip()
                and self._role_recipe_matches_output_index(general_role, index)
            ):
                # The General mode role was frozen alongside this exact
                # TemplateDeliverable.  Materialize its typed recipe here so
                # the Provider prompt compiler and output review see the
                # active mode role, while the raw recipe remains outside the
                # Brain prompt context.
                role = dict(general_role)
                role["index"] = index
                role["metadata"] = {
                    **(
                        dict(role.get("metadata"))
                        if isinstance(role.get("metadata"), dict)
                        else {}
                    ),
                    "source": "resolved_constraint_ledger",
                    "template_role_contract": True,
                    "static_recipe_present": False,
                }
                return role
            specialized_contract = metadata.get("specialized_role_contract")
            if isinstance(specialized_contract, dict) and specialized_contract.get("role_key"):
                # This contract entered the provider projection through the
                # frozen TemplateDeliverablePlan.  It is not a raw metadata
                # fallback: only active specialized templates can bind this
                # record before the execution envelope is frozen.
                role = dict(specialized_contract)
                role_metadata = role.get("metadata") if isinstance(role.get("metadata"), dict) else {}
                if str(projection.get("template_id") or "").strip() == "general_template":
                    # General multi-output mode has two identities by design:
                    # the asset-series view exposes the human-readable Doc59
                    # role, while the Provider candidate is bound to the
                    # opaque TemplateDeliverable id.  Keep the semantic role
                    # in metadata and make the output index explicit so
                    # Product API can verify the binding without guessing.
                    role["role_key"] = str(item.get("deliverable_id") or f"general_output_{index}")
                    role["index"] = index
                    role["metadata"] = {
                        **dict(role_metadata),
                        "source": "resolved_constraint_ledger",
                        "template_role_contract": True,
                        "static_recipe_present": False,
                        "semantic_role_key": metadata.get("specialized_role_key"),
                    }
                    return role
                role["role_key"] = str(metadata.get("specialized_role_key") or role["role_key"])
                role["metadata"] = {
                    **dict(role_metadata),
                    "source": "resolved_constraint_ledger",
                    "template_role_contract": True,
                    "static_recipe_present": False,
                }
                if isinstance(projection, dict) and projection.get("template_id") == "photographer_template":
                    # Photography's frozen record validates role lineage only.
                    # Materialize the actual provider direction exclusively
                    # from the remote Brain deliverable, never from a local
                    # role recipe.
                    role["purpose"] = direction
                    role["prompt_pressure"] = direction
                    role["metadata"] = {
                        **dict(role["metadata"]),
                        "creative_direction_owner": "remote_v3_llm_brain",
                        "remote_image_intent_bound": True,
                    }
                return role
            is_general_template = str(projection.get("template_id") or "").strip() == "general_template"
            return {
                "role_key": str(
                    (item.get("deliverable_id") or f"general_output_{index}")
                    if is_general_template
                    else metadata.get("specialized_role_key")
                    or item.get("deliverable_id")
                    or f"general_output_{index}"
                ),
                "index": index,
                "label": f"Output {index}",
                "purpose": direction,
                "prompt_pressure": direction,
                "metadata": {
                    "source": "resolved_constraint_ledger",
                    "static_recipe_present": False,
                    **(
                        {"semantic_role_key": metadata.get("specialized_role_key")}
                        if is_general_template
                        else {}
                    ),
                    **dict(metadata),
                },
            }
        for source in (request.metadata, request.generation_plan.metadata, request.prompt_compilation.provider_notes):
            value = source.get("mode_role_recipe") if isinstance(source, dict) else None
            if isinstance(value, dict):
                return dict(value)
        return {}

    @staticmethod
    def _role_recipe_matches_output_index(recipe: Any, output_index: int) -> bool:
        if not isinstance(recipe, dict) or type(output_index) is not int or output_index < 1:
            return False
        recipe_index = recipe.get("output_index", recipe.get("index"))
        return type(recipe_index) is int and recipe_index == output_index

    def _role_specific_generation_plan(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            deliverables = projection.get("deliverables") if isinstance(projection, dict) else None
            priority = getattr(request.asset_spec, "priority", None) if request.asset_spec is not None else None
            try:
                index = max(1, int(priority or 1))
            except (TypeError, ValueError):
                index = 1
            item = deliverables[index - 1] if isinstance(deliverables, list) and index <= len(deliverables) else None
            metadata = item.get("metadata") if isinstance(item, dict) and isinstance(item.get("metadata"), dict) else {}
            if isinstance(metadata.get("specialized_role_contract"), dict):
                # A specialized Template already froze the role that this
                # deliverable must perform.  The shared Suite Director cannot
                # append an older generic cover/context/detail recipe on top
                # of that contract.  Shared identity and Human Realism
                # capabilities are consumed through their own contributions.
                return {}
            if not self._active_capability(request, "suite_direction"):
                return {}
            cluster = self._visual_cluster(request)
            value = cluster.get("role_specific_generation_plan") if isinstance(cluster, dict) else None
            return dict(value) if isinstance(value, dict) else {}
        for source in (request.metadata, request.generation_plan.metadata):
            value = source.get("role_specific_generation_plan") if isinstance(source, dict) else None
            if isinstance(value, dict):
                return dict(value)
        cluster = request.metadata.get("visual_cluster") if isinstance(request.metadata, dict) else None
        value = cluster.get("role_specific_generation_plan") if isinstance(cluster, dict) else None
        return dict(value) if isinstance(value, dict) else {}

    def _mode_execution_policy(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            deliverables = projection.get("deliverables") if isinstance(projection, dict) else None
            priority = getattr(request.asset_spec, "priority", None) if request.asset_spec is not None else None
            try:
                index = max(1, int(priority or 1))
            except (TypeError, ValueError):
                index = 1
            item = deliverables[index - 1] if isinstance(deliverables, list) and index <= len(deliverables) else None
            metadata = item.get("metadata") if isinstance(item, dict) and isinstance(item.get("metadata"), dict) else {}
            specialized_policy = metadata.get("specialized_execution_policy")
            if isinstance(specialized_policy, dict) and specialized_policy:
                return dict(specialized_policy)
            cluster = self._visual_cluster(request)
            value = cluster.get("mode_execution_policy") if isinstance(cluster, dict) else None
            if isinstance(value, dict):
                return dict(value)
            plan = self._role_specific_generation_plan(request)
            value = plan.get("policy") if isinstance(plan, dict) else None
            return dict(value) if isinstance(value, dict) else {}
        for source in (request.metadata, request.generation_plan.metadata):
            value = source.get("mode_execution_policy") if isinstance(source, dict) else None
            if isinstance(value, dict):
                return dict(value)
        plan = self._role_specific_generation_plan(request)
        value = plan.get("policy") if isinstance(plan, dict) else None
        return dict(value) if isinstance(value, dict) else {}

    def _visual_cluster(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else None
            cluster = projection.get("capability_projection") if isinstance(projection, dict) else None
            return dict(cluster) if isinstance(cluster, dict) else {}
        cluster = request.metadata.get("visual_cluster") if isinstance(request.metadata, dict) else None
        if isinstance(cluster, dict):
            return dict(cluster)
        shared = request.metadata.get("shared_capabilities") if isinstance(request.metadata, dict) else None
        if isinstance(shared, dict) and isinstance(shared.get("visual_cluster"), dict):
            return dict(shared["visual_cluster"])
        return {}

    def _activation_plan_summary(self, request: GenerationRequest) -> dict[str, Any]:
        envelope = self._execution_envelope(request)
        if envelope:
            plan = envelope.get("activation_plan")
            if isinstance(plan, dict):
                return dict(plan)
        if self._legacy_enforced_plan_marker(request):
            # This marker is a fail-closed boundary check, not a legacy
            # provider input.  It prevents a pre-envelope enforced request
            # from reviving old cluster fields below.
            return {"activation_mode": "enforced", "legacy_envelope_missing": True}
        for source in (request.metadata, request.generation_plan.metadata):
            if not isinstance(source, dict):
                continue
            plan = source.get("capability_activation_plan")
            if isinstance(plan, dict):
                return dict(plan)
            summary = source.get("capability_activation_plan_summary")
            if isinstance(summary, dict):
                return dict(summary)
        # This legacy branch intentionally reads the raw payload directly.
        # Calling _visual_cluster() here would recurse because that helper
        # first asks whether activation is enforced.
        raw_metadata = request.metadata if isinstance(request.metadata, dict) else {}
        cluster = raw_metadata.get("visual_cluster") if isinstance(raw_metadata.get("visual_cluster"), dict) else {}
        shared = raw_metadata.get("shared_capabilities") if isinstance(raw_metadata.get("shared_capabilities"), dict) else {}
        if not cluster and isinstance(shared.get("visual_cluster"), dict):
            cluster = shared["visual_cluster"]
        summary = cluster.get("capability_activation_plan_summary") if isinstance(cluster, dict) else None
        return dict(summary) if isinstance(summary, dict) else {}

    def _activation_enforced(self, request: GenerationRequest) -> bool:
        plan = self._activation_plan_summary(request)
        return str(plan.get("activation_mode") or "").lower() == "enforced"

    def _active_capability(self, request: GenerationRequest, capability_id: str) -> bool:
        plan = self._activation_plan_summary(request)
        if not plan:
            return True
        values = plan.get("dependency_order") or plan.get("active_capability_ids") or []
        return capability_id in {str(item) for item in values}

    def _composed_visual_contribution(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else None
            if not isinstance(projection, dict):
                return {}
            return {
                "prompt_additions": self._string_list(projection.get("quality_guidance")),
                "negative_additions": self._string_list(projection.get("negative_guidance")),
            }
        cluster = self._visual_cluster(request)
        value = cluster.get("composed_visual_contribution") if isinstance(cluster, dict) else None
        if isinstance(value, dict):
            return dict(value)
        for source in (request.metadata, request.generation_plan.metadata):
            value = source.get("composed_visual_contribution") if isinstance(source, dict) else None
            if isinstance(value, dict):
                return dict(value)
        return {}

    def _human_photorealism_guidance(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not self._active_capability(request, "human_realism"):
            return {}
        cluster = self._visual_cluster(request)
        guidance = cluster.get("human_photorealism_guidance") if isinstance(cluster, dict) else None
        return dict(guidance) if isinstance(guidance, dict) and guidance.get("applies") else {}

    def _safety_sensitive_person_profile(
        self,
        request: GenerationRequest,
        *,
        human_guidance: dict[str, Any] | None = None,
    ) -> bool:
        """Return the shared Human Realism safety profile, never a template rule.

        The profile is activated by explicit Human Realism evidence.  It
        limits only framework-owned materializer text, so it cannot rewrite a
        user's request or silently recast the subject to bypass a Provider
        policy decision.
        """

        guidance = human_guidance if isinstance(human_guidance, dict) else self._human_photorealism_guidance(request)
        metadata = guidance.get("metadata") if isinstance(guidance.get("metadata"), dict) else {}
        profile = metadata.get("provider_safety_profile") if isinstance(metadata.get("provider_safety_profile"), dict) else {}
        plugin = metadata.get("human_realism_plugin") if isinstance(metadata.get("human_realism_plugin"), dict) else {}
        return bool(profile.get("applies") or plugin.get("safety_sensitive_person"))

    @staticmethod
    def _safety_sensitive_framework_fragments(values: list[str]) -> list[str]:
        """Drop framework anatomy/beauty micro-detail language for this profile.

        User-authored intent is carried separately and remains lossless.  This
        filter applies only to reusable Human Realism/retry compiler text.
        """

        detail_markers = (
            "skin",
            "pore",
            "face",
            "facial",
            "eye",
            "eyelid",
            "lip",
            "mouth",
            "jaw",
            "chin",
            "neck",
            "shoulder",
            "hand",
            "finger",
            "body",
            "anatom",
            "beauty",
            "makeup",
            "adultif",
            "infantiliz",
        )
        return [value for value in values if not any(marker in value.lower() for marker in detail_markers)]

    def _strong_reference_closure_package(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not self._active_capability(request, "portrait_identity"):
            return {}
        cluster = self._visual_cluster(request)
        package = cluster.get("strong_reference_closure_package") if isinstance(cluster, dict) else None
        return dict(package) if isinstance(package, dict) and package.get("active") else {}

    def _resolved_reference_policy_package(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not self._active_capability(request, "reference_channel_policy"):
            return {}
        cluster = self._visual_cluster(request)
        package = cluster.get("resolved_reference_policy_package") if isinstance(cluster, dict) else None
        if not isinstance(package, dict):
            role_plan = self._role_specific_generation_plan(request)
            metadata = role_plan.get("metadata") if isinstance(role_plan.get("metadata"), dict) else {}
            package = metadata.get("resolved_reference_policy_package") if isinstance(metadata, dict) else None
        return dict(package) if isinstance(package, dict) and package.get("applies") else {}

    def _adaptive_reference_selection_plan(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not any(
            self._active_capability(request, item)
            for item in ("portrait_identity", "product_identity", "scene_continuity")
        ):
            return {}
        cluster = self._visual_cluster(request)
        plan = cluster.get("adaptive_reference_selection_plan") if isinstance(cluster, dict) else None
        return dict(plan) if isinstance(plan, dict) and plan.get("applies") else {}

    def _identity_repair_strategy_plan(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not self._active_capability(request, "portrait_identity"):
            return {}
        cluster = self._visual_cluster(request)
        plan = cluster.get("identity_repair_strategy_plan") if isinstance(cluster, dict) else None
        return dict(plan) if isinstance(plan, dict) and plan.get("applies") else {}

    def _reference_channel_policy_for_asset(
        self,
        request: GenerationRequest,
        asset: dict[str, Any],
    ) -> dict[str, Any]:
        package = self._resolved_reference_policy_package(request)
        policies = package.get("policies") if isinstance(package, dict) else None
        if not isinstance(policies, list):
            return {}
        asset_ids = {
            str(value)
            for value in (
                asset.get("asset_id"),
                asset.get("source_id"),
                asset.get("asset_ref_id"),
                asset.get("output_id"),
            )
            if value
        }
        for policy in policies:
            if not isinstance(policy, dict):
                continue
            if str(policy.get("source_asset_id") or "") in asset_ids:
                return dict(policy)
        return {}

    def _mode_quality_profile(self, request: GenerationRequest) -> dict[str, Any]:
        if self._activation_enforced(request) and not self._active_capability(request, "suite_direction"):
            return {}
        cluster = self._visual_cluster(request)
        profile = cluster.get("mode_quality_profile") if isinstance(cluster, dict) else None
        return dict(profile) if isinstance(profile, dict) else {}

    def _execution_envelope(self, request: GenerationRequest) -> dict[str, Any]:
        generation_plan = getattr(request, "generation_plan", None)
        generation_metadata = getattr(generation_plan, "metadata", {}) if generation_plan is not None else {}
        for source in (request.metadata, generation_metadata):
            if not isinstance(source, dict):
                continue
            envelope = source.get("capability_execution_envelope")
            if isinstance(envelope, dict) and isinstance(envelope.get("activation_plan"), dict):
                return dict(envelope)
        return {}

    def _resolved_constraint_ledger(self, request: GenerationRequest) -> dict[str, Any]:
        envelope = self._execution_envelope(request)
        ledger = envelope.get("resolved_constraint_ledger") if isinstance(envelope, dict) else None
        if isinstance(ledger, dict) and isinstance(ledger.get("provider_projection"), dict):
            return dict(ledger)
        return {}

    def _legacy_enforced_plan_marker(self, request: GenerationRequest) -> bool:
        generation_plan = getattr(request, "generation_plan", None)
        generation_metadata = getattr(generation_plan, "metadata", {}) if generation_plan is not None else {}
        for source in (request.metadata, generation_metadata):
            if not isinstance(source, dict):
                continue
            plan = source.get("capability_activation_plan")
            if isinstance(plan, dict) and str(plan.get("activation_mode") or "").lower() == "enforced":
                return True
            summary = source.get("capability_activation_plan_summary")
            if isinstance(summary, dict) and str(summary.get("activation_mode") or "").lower() == "enforced":
                return True
        return False


class PlanningOnlyGenerationProvider(GenerationProvider):
    provider_name = "planning_only_generation_provider"
    provider_version = "v3.0-foundation"

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        candidate = CandidateResult(
            candidate_id=stable_id("candidate", request.generation_plan.asset_id, request.prompt_compilation.prompt_compilation_id),
            asset_id=request.generation_plan.asset_id,
            provider=self.provider_name,
            prompt_compilation_id=request.prompt_compilation.prompt_compilation_id,
            condition_plan_id=request.condition_plan.condition_plan_id,
            is_mock=True,
            metadata={"runtime_mode": "planning_only", "provider_version": self.provider_version},
        )
        return GenerationResponse(
            candidates=[candidate],
            provider_metadata={"provider_name": self.provider_name, "provider_version": self.provider_version},
            warnings=["No real image generation is executed in V3.0 foundation."],
        )


class MockGenerationProvider(GenerationProvider):
    """Deterministic V3.2 candidate provider used by the closed-loop MVP."""

    provider_name = "mock_generation_provider"
    provider_version = "v3.2-generation-loop-mvp"

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        candidate_count = max(1, request.generation_plan.candidate_count)
        refine_round = int(request.metadata.get("refine_round", request.generation_plan.metadata.get("refine_round", 0) or 0))
        profile = str(request.generation_plan.metadata.get("mock_profile", request.metadata.get("mock_profile", "balanced")))
        retry_attempt = self._retry_attempt(request)
        candidates: list[CandidateResult] = []
        warnings: list[str] = []

        for index in range(candidate_count):
            quality_score, problem_codes = self._candidate_profile(profile, index, refine_round)
            hard_failure = "provider_failure" in problem_codes or "missing_product_area" in problem_codes
            candidate_id_parts = [
                "candidate",
                request.generation_plan.asset_id,
                request.prompt_compilation.prompt_compilation_id,
                self.provider_name,
                refine_round,
                index,
                profile,
            ]
            if retry_attempt:
                candidate_id_parts.append(f"retry_{retry_attempt}")
            candidate_id = stable_id(
                *candidate_id_parts,
            )
            candidates.append(
                CandidateResult(
                    candidate_id=candidate_id,
                    asset_id=request.generation_plan.asset_id,
                    uri=f"mock://v3/{candidate_id}",
                    provider=self.provider_name,
                    prompt_compilation_id=request.prompt_compilation.prompt_compilation_id,
                    condition_plan_id=request.condition_plan.condition_plan_id,
                    is_mock=True,
                    metadata={
                        "runtime_mode": "mock_generation",
                        "provider_version": self.provider_version,
                        "candidate_index": index,
                        "refine_round": refine_round,
                        "mock_profile": profile,
                        "mock_quality_score": quality_score,
                        "forced_problem_codes": problem_codes,
                        "hard_failure": hard_failure,
                        "asset_id": request.generation_plan.asset_id,
                        "visual_auto_retry_attempt": retry_attempt,
                        "visual_retry_reason_codes": self._string_list(request.metadata.get("visual_retry_reason_codes")),
                        "retry_patch": self._retry_patch(request),
                        "mode_execution_policy": self._mode_execution_policy(request),
                        "role_specific_generation_plan": self._role_specific_generation_plan(request),
                        "mode_role_recipe": self._mode_role_recipe(request),
                        "mode_role_key": self._mode_role_recipe(request).get("role_key"),
                        "mode_role_label": self._mode_role_recipe(request).get("label"),
                    },
                )
            )
        if profile == "all_hard_failure":
            warnings.append("Mock profile produced only hard-failure candidates.")
        return GenerationResponse(
            candidates=candidates,
            provider_metadata={
                "provider_name": self.provider_name,
                "provider_version": self.provider_version,
                "runtime_mode": "mock_generation",
                "refine_round": refine_round,
                "mock_profile": profile,
            },
            warnings=warnings,
        )

    def _candidate_profile(self, profile: str, index: int, refine_round: int) -> tuple[float, list[str]]:
        if profile == "needs_refinement":
            if refine_round == 0:
                return (0.61 - index * 0.02, ["commercial_hook_missing"] if index == 0 else ["provider_native_text_fidelity_failure"])
            return (0.86 - index * 0.03, [])
        if profile == "exhaust_retries":
            return (0.61 - index * 0.02, ["commercial_hook_missing"] if index == 0 else ["brand_style_missing"])
        if profile == "hard_failure_first":
            if index == 0:
                return (0.30, ["missing_product_area"])
            return (0.84 - index * 0.02, [])
        if profile == "all_hard_failure":
            return (0.25, ["missing_product_area"])
        if index == 0:
            return (0.86, [])
        if index == 1:
            return (0.80, [])
        if index == 2:
            return (0.67, ["commercial_hook_missing"])
        return (0.42, ["provider_failure"])


class ProductionImageGenerationProvider(GenerationProvider):
    """V3-owned adapter that reuses configured V1/V2 image provider credentials."""

    provider_name = "production_image_generation_provider"
    provider_version = "v3.8e-doc100-gpt-image-2-sole-renderer"
    # Live GPT Image 2 reference runs showed that framework-expanded prompts
    # above roughly 16k characters can be rejected by an otherwise valid image
    # edit gateway. Keep the user's positive request lossless, but materialize
    # module-owned guidance into a concise provider transport contract.
    provider_prompt_target_chars = 15000
    max_provider_prompt_chars: int | None = None
    # Keep the historical five-image value as a framework-only fallback. The
    # live V3 route reads the active app Provider's certified capacity rather
    # than silently slicing caller-owned reference evidence.
    max_provider_reference_images = 5

    @classmethod
    def configured_reference_image_capacity(cls) -> int:
        """Read the active app Provider's certified edit cardinality."""

        try:
            from app.providers.openai_image import OpenAIGPTImageProvider

            return max(0, int(OpenAIGPTImageProvider(model="gpt-image-2").reference_image_capacity()))
        except (ImportError, TypeError, ValueError):
            # Framework-only tests can construct the V3 service without the
            # V1 provider package. Preserve the historical standard route in
            # that isolated composition; the live app always resolves above.
            return cls.max_provider_reference_images

    def __init__(self, output_store: Any | None = None) -> None:
        if output_store is None:
            from ..product_api.outputs import V3GeneratedOutputStore

            output_store = V3GeneratedOutputStore()
        self.output_store = output_store
        self._provider_failure_retry_local = threading.local()
        self._last_provider_failure_retry_summary: dict[str, Any] = {}

    @property
    def _last_provider_failure_retry_summary(self) -> dict[str, Any]:
        return getattr(self._provider_failure_retry_local, "summary", {})

    @_last_provider_failure_retry_summary.setter
    def _last_provider_failure_retry_summary(self, value: dict[str, Any]) -> None:
        self._provider_failure_retry_local.summary = dict(value or {})

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.provider_name,
            version=self.provider_version,
            supports_generation=True,
            supports_batch=True,
            requires_gpu=False,
            requires_network=True,
            is_deterministic=False,
        )

    def _allows_admitted_non_brain_prompt(
        self,
        request: GenerationRequest,
        app_request: Any | None,
    ) -> bool:
        """Keep the canonical Brain prompt gate closed for ordinary Providers."""

        return False

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        # A required reference is an input contract, rather than optional
        # prompt context.  Preserve a derived failure record when local
        # admission stops the operation before an upstream request exists.
        # This deliberately reuses the existing Provider failure channel: it
        # is not a second Job lifecycle or a reference-specific retry path.
        try:
            app_request, provider_name, reference_assets = self._build_app_request(request)
            prompt_variables = getattr(getattr(app_request, "prompt_plan", None), "variables", None)
            prompt_source = prompt_variables.get("provider_prompt_source") if isinstance(prompt_variables, dict) else None
            if prompt_source != "remote_brain_canonical" and not self._allows_admitted_non_brain_prompt(
                request,
                app_request,
            ):
                raise ProviderRuntimeError(
                    "Real image generation requires one approved canonical Provider prompt from the remote Brain.",
                    provider=self.provider_name,
                    detail={
                        "failure_code": "remote_creative_brain_prompt_signoff_missing",
                        "fallback": "blocked",
                    },
                )
        except Exception as exc:
            summary = self._preflight_provider_failure_summary(request, exc)
            self._last_provider_failure_retry_summary = summary
            try:
                setattr(exc, "provider_failure_retry", dict(summary))
            except Exception:
                pass
            raise
        asset_plan = app_request.prompt_plan.variables.get("asset_plan") if getattr(app_request.prompt_plan, "variables", None) else {}
        asset_plan = asset_plan if isinstance(asset_plan, dict) else {}
        provider_input_plan = asset_plan.get("provider_input_plan") if isinstance(asset_plan.get("provider_input_plan"), dict) else {}
        provider_reference_image_count = int(provider_input_plan.get("reference_image_count") or 0)
        reference_truth_package = provider_input_plan.get("reference_truth_package") if isinstance(provider_input_plan.get("reference_truth_package"), dict) else {}
        provider_reference_assets = self._provider_reference_asset_summary(asset_plan)
        provider_reference_resolution_audit = asset_plan.get("provider_reference_resolution_audit", {})
        reference_asset_ids = _dedupe([str(asset.get("asset_id") or "") for asset in reference_assets])
        reference_asset_count = len(reference_asset_ids)
        reference_input_execution = self._reference_input_execution_audit(
            request,
            reference_assets=reference_assets,
            operation="image_edit" if reference_assets else "image_generate",
            admission_outcome="admitted",
        )
        final_provider_prompt = str(app_request.prompt_plan.variables.get("generation_prompt") or "")
        provider_size_adaptation = (
            dict(app_request.prompt_plan.variables.get("provider_size_adaptation") or {})
            if isinstance(app_request.prompt_plan.variables.get("provider_size_adaptation"), dict)
            else {}
        )
        negative_constraints = self._negative_constraints(request)
        llm_brain = request.metadata.get("llm_brain") if isinstance(request.metadata.get("llm_brain"), dict) else {}
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            shared_capabilities = {
                "source": "resolved_constraint_ledger",
                "active_capability_ids": list(
                    (self._activation_plan_summary(request).get("dependency_order") or [])
                ),
            }
            visual_cluster = (
                dict(projection.get("capability_projection") or {})
                if isinstance(projection, dict)
                else {}
            )
        else:
            shared_capabilities = (
                request.metadata.get("shared_capabilities") if isinstance(request.metadata.get("shared_capabilities"), dict) else {}
            )
            visual_cluster = request.metadata.get("visual_cluster") if isinstance(request.metadata.get("visual_cluster"), dict) else {}
            if not visual_cluster and isinstance(shared_capabilities.get("visual_cluster"), dict):
                visual_cluster = shared_capabilities["visual_cluster"]
        mode_execution_facts: dict[str, Any] = {}
        if self._activation_enforced(request):
            ledger = self._resolved_constraint_ledger(request)
            ledger_projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
            capability_projection = (
                ledger_projection.get("capability_projection")
                if isinstance(ledger_projection, dict)
                else {}
            )
            if isinstance(capability_projection, dict):
                mode_execution_facts = {
                    key: capability_projection[key]
                    for key in (
                        "effective_variation_mode",
                        "variation_execution_contract",
                        "variation_execution_contract_binding",
                        "variation_execution_mode",
                        "variation_execution_requested_image_count",
                        "variation_execution_suite_direction_authoritative",
                        "variation_execution_contract_enforced",
                        "variation_mode_binding",
                        "variation_execution_semantic_evidence_required",
                    )
                    if capability_projection.get(key) not in (None, "", {}, [], False)
                }
        mode_role_recipe = self._mode_role_recipe(request)
        role_specific_plan = self._role_specific_generation_plan(request)
        mode_policy = self._mode_execution_policy(request)
        general_format_layout_spec = self._general_format_layout_render_spec(request)
        delivery = app_request.prompt_plan.variables.get("v3_bridge_primary_context") or {}
        exact_size = delivery.get("canvas") if delivery.get("exact_pixels") else None
        general_format_layout_audit = (
            {
                "source": "frozen_general_variation_execution_contract",
                "target": general_format_layout_spec.get("target"),
                "aspect_ratio": general_format_layout_spec.get("aspect_ratio"),
                "size": general_format_layout_spec.get("size"),
                "requested_size": app_request.prompt_plan.size,
                "frozen_job_size": self._base_size_for_request(request),
                "size_source": "explicit_provider_option" if self._typed_size(request) else "format_layout_contract",
                "exact_pixels": exact_size,
            }
            if general_format_layout_spec
            else {}
        )
        strong_reference_closure = self._strong_reference_closure_package(request)
        mode_quality_profile = self._mode_quality_profile(request)
        auto_identity_anchor_applied = bool(request.metadata.get("auto_batch_identity_anchor_applied"))
        result = self._run_app_provider_with_timeout_retry(
            provider_name,
            app_request,
            reference_assets,
            reference_input_execution=reference_input_execution,
            **self._timeout_retry_contract_kwargs(request),
        )
        provider_failure_retry = dict(self._last_provider_failure_retry_summary or {})
        candidates: list[CandidateResult] = []
        warnings: list[str] = []
        outputs = list(getattr(result, "outputs", []) or [])
        requested_group_count = self._group_count_for_request(request)
        retry_attempt = self._retry_attempt(request)
        if not outputs:
            # A transport can complete without raising while returning an
            # empty OpenAI-compatible ``data`` array.  That is still one
            # failed upstream request, not a successful generation and not a
            # reason for V3 to replay a gateway-managed call. Preserve a safe
            # response summary so the job record distinguishes this from a
            # local lifecycle error or a visual-review rejection.
            raw_summary = getattr(result, "raw_response_summary", {})
            safe_summary = {
                str(key): value
                for key, value in dict(raw_summary or {}).items()
                if str(key)
                in {
                    "output_count",
                    "requests",
                    "gateway_managed_failover",
                    "sdk_max_retries",
                    "client_timeout_seconds",
                }
                and isinstance(value, (str, int, float, bool, type(None)))
            }
            failed_attempts = [dict(item) for item in provider_failure_retry.get("attempts", []) if isinstance(item, dict)]
            if failed_attempts:
                failed_attempts[-1] = {
                    **failed_attempts[-1],
                    "status": "failed",
                    "classification": "empty_provider_output",
                    "error_type": "ProviderRuntimeError",
                    "message": "OpenAI-compatible image provider returned no image outputs.",
                    "retryable": True,
                }
            else:
                failed_attempts = [
                    {
                        "attempt": 1,
                        "status": "failed",
                        "classification": "empty_provider_output",
                        "error_type": "ProviderRuntimeError",
                        "message": "OpenAI-compatible image provider returned no image outputs.",
                        "retryable": True,
                    }
                ]
            provider_failure_retry = {
                **provider_failure_retry,
                "executed_count": 0,
                "fresh_upstream_requests": max(1, int(provider_failure_retry.get("fresh_upstream_requests") or 0)),
                "final_status": "failed",
                "final_classification": "empty_provider_output",
                "final_failure_code": "empty_provider_output",
                "attempts": failed_attempts,
                "provider_response_summary": safe_summary,
                "reference_input_execution": {
                    **reference_input_execution,
                    "operation_outcome": "empty_provider_output",
                    "outer_request_count": max(1, int(provider_failure_retry.get("fresh_upstream_requests") or 0)),
                    "failure_code": "empty_provider_output",
                    "failure_retry_link": "provider_failure_retry",
                    "safe_message": "The image provider returned no image pixels.",
                },
            }
            self._last_provider_failure_retry_summary = dict(provider_failure_retry)
            error = ProviderRuntimeError(
                "OpenAI-compatible image provider returned no image outputs.",
                provider=str(getattr(result, "provider", provider_name) or provider_name),
                detail={
                    "provider_response_summary": safe_summary,
                    "requested_output_count": requested_group_count,
                    "runtime_transport": provider_failure_retry.get("execution_audit", {}),
                },
            )
            setattr(error, "provider_failure_retry", dict(provider_failure_retry))
            raise error
        for index, output in enumerate(outputs):
            encoded = output.get("b64_json")
            if not encoded:
                warnings.append("Provider output did not include image bytes and was skipped.")
                continue
            candidate_id_parts = [
                "candidate",
                request.generation_plan.asset_id,
                request.prompt_compilation.prompt_compilation_id,
                getattr(result, "provider", provider_name),
                getattr(result, "model", ""),
                index,
            ]
            if retry_attempt:
                candidate_id_parts.append(f"retry_{retry_attempt}")
            candidate_id = stable_id(
                *candidate_id_parts,
            )
            mcp_materialization = (
                dict(output.get("mcp_materialization"))
                if isinstance(output.get("mcp_materialization"), dict)
                else {}
            )
            job_id = str(request.metadata.get("job_id") or request.generation_plan.metadata.get("job_id") or "v3_job")
            planned_output_index = request.metadata.get("doc281_output_plan_index")
            output_binding = (
                issue_doc281_output_plan_binding(
                    request.metadata,
                    job_id=job_id,
                    output_index=planned_output_index,
                    refine_round=retry_attempt,
                )
                if index == 0 and type(planned_output_index) is int
                else {}
            )
            bridge_provenance = output.get("render_bridge_primary")
            bridge_provenance = dict(bridge_provenance) if isinstance(bridge_provenance, dict) else {}
            checkpoint_output_id = self._native_output_checkpoint_id(request, output_index=index) or ""
            if bridge_provenance:
                from .bridge_primary import output_id as bridge_output_id
                checkpoint_output_id = bridge_output_id(bridge_provenance)
                candidate_id = stable_id("candidate", checkpoint_output_id)
            if isinstance(self, McpMaterializationProvider):
                checkpoint_output_id = str(
                    (mcp_materialization.get("expected_checkpoint") or {}).get("output_id") or ""
                ).strip()
            doc73_skeleton: dict[str, Any] = {}
            plan_position = request.metadata.get("output_index")
            project_id = str(request.metadata.get("project_id") or "").strip()
            source_receipt = request.metadata.get("doc73_auto_identity_anchor_receipt")
            if index == 0 and type(plan_position) is int:
                if isinstance(source_receipt, dict):
                    doc73_skeleton = issue_doc73_auto_identity_anchor_target_skeleton(
                        request.metadata,
                        source_binding=source_receipt,
                        job_id=job_id,
                        project_id=project_id,
                        asset_id=request.generation_plan.asset_id,
                        plan_position=plan_position,
                    )
                elif retry_attempt == 0 and type(planned_output_index) is int:
                    doc73_skeleton = issue_doc73_auto_identity_anchor_source_skeleton(
                        request.metadata,
                        job_id=job_id,
                        project_id=project_id,
                        asset_id=request.generation_plan.asset_id,
                        plan_position=plan_position,
                        output_index=planned_output_index,
                        candidate_id=candidate_id,
                        refine_round=int(request.metadata.get("refine_round") or 0),
                        retry_attempt=retry_attempt,
                    )
            must_check_canvas_checkpoint = (
                bridge_provenance.get("route") == "bridge"
                or bridge_provenance.get("reason") == "v3_certified_canvas"
            )
            if must_check_canvas_checkpoint:
                from .bridge_primary import assert_bridge_checkpoint_current
                _run_async_blocking(assert_bridge_checkpoint_current(
                    app_request, self.output_store, provenance=bridge_provenance,
                ), timeout_seconds=15.0)
            record = self.output_store.save_base64_output(
                job_id=job_id,
                candidate_id=candidate_id,
                asset_id=request.generation_plan.asset_id,
                provider=str(getattr(result, "provider", provider_name)),
                model=str(getattr(result, "model", "") or ""),
                encoded_image=str(encoded),
                # Provider pixels never author the persisted output identity.
                # Native checkpoints and the server-owned primary transport
                # journal can resume identity; renderer payloads cannot.
                output_id=checkpoint_output_id or None,
                **({"preserve_original_bytes": True} if (
                    bridge_provenance.get("route") == "bridge" or bridge_provenance.get("canvas")
                    and bridge_provenance.get("reason") == "v3_certified_canvas"
                ) else {}),
                **({"include_content_hash": False} if (
                    bridge_provenance
                    or self.provider_name == "render_bridge_receipt_provider"
                ) else {}),
                mime_type=output.get("mime_type"),
                output_format=output.get("format") or app_request.prompt_plan.output_format,
                # API metadata can echo the wire size. General delivery and
                # review must use dimensions decoded from the stored image.
                width=None if delivery.get("delivery_ratio") else output.get("width"),
                height=None if delivery.get("delivery_ratio") else output.get("height"),
                metadata={
                    "source": self.provider_name,
                    "render_bridge_primary": bridge_provenance,
                    "render_bridge_primary_checkpoint_complete": False,
                    "provider_version": self.provider_version,
                    "generation_channel": request.metadata.get("generation_channel", "provider"),
                    "prompt_compilation_id": request.prompt_compilation.prompt_compilation_id,
                    "condition_plan_id": request.condition_plan.condition_plan_id,
                    "reference_asset_count": reference_asset_count,
                    "provider_reference_image_count": provider_reference_image_count,
                    "provider_input_plan": provider_input_plan,
                    "reference_truth_package": reference_truth_package,
                    "provider_reference_assets": provider_reference_assets,
                    "provider_reference_resolution_audit": provider_reference_resolution_audit,
                    "reference_input_plan_receipt": asset_plan.get("reference_input_plan_receipt"),
                    "compiled_visual_direction": request.prompt_compilation.visual_prompt,
                    "final_provider_prompt": final_provider_prompt,
                    **({"retained_variation_elements": elements} if (
                        elements := (self._brain_canonical_provider_record(request) or {}).get("retained_variation_elements")
                    ) else {}),
                    "final_provider_prompt_chars": len(final_provider_prompt),
                    "provider_prompt_sha256": app_request.prompt_plan.variables.get("provider_prompt_sha256"),
                    "provider_prompt_target_chars": self.max_provider_prompt_chars or self.provider_prompt_target_chars,
                    "provider_prompt_materialization": "v3_semantic_budget_user_direction_lossless",
                    "provider_prompt_audit": app_request.prompt_plan.variables.get("provider_prompt_audit", {}),
                    "negative_constraints": negative_constraints,
                    "style_notes": list(request.prompt_compilation.style_notes),
                    "layout_notes": list(request.prompt_compilation.layout_notes),
                    "llm_brain": llm_brain,
                    "llm_brain_summary": request.prompt_compilation.provider_notes.get("llm_brain_summary", {}),
                    "llm_brain_consistency_strategy": request.prompt_compilation.provider_notes.get("llm_brain_consistency_strategy"),
                    "shared_capabilities": shared_capabilities,
                    "visual_capability_cluster": visual_cluster,
                    "reference_asset_ids": reference_asset_ids,
                    "reference_truth_source_ids": reference_truth_package.get("truth_source_ids") or [],
                    "reference_truth_derivative_ids": reference_truth_package.get("truth_derivative_ids") or [],
                    "provider_raw_summary": getattr(result, "raw_response_summary", {}) or {},
                    "mcp_materialization": mcp_materialization,
                    "provider_failure_retry": provider_failure_retry,
                    "reference_input_execution": {
                        **reference_input_execution,
                        "operation_outcome": "pixels_received",
                        "outer_request_count": max(1, int(provider_failure_retry.get("fresh_upstream_requests") or 0)),
                        "failure_code": None,
                        "failure_retry_link": "provider_failure_retry",
                        "safe_message": "Image pixels were received from the provider.",
                    },
                    "api_operation": output.get("api_operation"),
                    "input_fidelity_requested": output.get("input_fidelity_requested"),
                    "input_fidelity_required": bool(output.get("input_fidelity_required")),
                    "input_fidelity_applied": output.get("input_fidelity_applied"),
                    "input_fidelity_support_state": output.get("input_fidelity_support_state"),
                    "input_fidelity_fallback_reason": output.get("input_fidelity_fallback_reason"),
                    "identity_local_repair": bool(output.get("identity_local_repair")),
                    "request_index": output.get("request_index"),
                    "requested_image_count": requested_group_count,
                    "requested_image_size": app_request.prompt_plan.size,
                    "general_format_layout": general_format_layout_audit,
                    "provider_size_adaptation": provider_size_adaptation,
                    "requested_image_aspect_ratio": delivery.get("delivery_ratio") or request.metadata.get(
                        "requested_image_aspect_ratio"
                    ) or request.generation_plan.metadata.get("requested_image_aspect_ratio"),
                    "delivery_pixel_size": exact_size if delivery.get("delivery_ratio") else None,
                    "requested_image_aspect_ratio_source": request.metadata.get(
                        "requested_image_aspect_ratio_source"
                    ) or request.generation_plan.metadata.get("requested_image_aspect_ratio_source"),
                    "project_id": request.metadata.get("project_id"),
                    "template_id": request.metadata.get("template_id"),
                    "veyra_user_id": request.metadata.get("veyra_user_id"),
                    "visual_auto_retry_attempt": retry_attempt,
                    "visual_retry_reason_codes": self._string_list(request.metadata.get("visual_retry_reason_codes")),
                    "retry_patch": self._retry_patch(request),
                    "auto_batch_identity_anchor_applied": auto_identity_anchor_applied,
                    "auto_batch_identity_anchor_policy": request.metadata.get("auto_batch_identity_anchor_policy", {}),
                    "auto_batch_identity_anchor_source_output_id": request.metadata.get("auto_batch_identity_anchor_source_output_id"),
                    "auto_batch_identity_anchor_source_candidate_id": request.metadata.get("auto_batch_identity_anchor_source_candidate_id"),
                    "mode_execution_policy": mode_policy,
                    "role_specific_generation_plan": role_specific_plan,
                    "mode_role_recipe": mode_role_recipe,
                    "mode_role_key": mode_role_recipe.get("role_key"),
                    "mode_role_label": mode_role_recipe.get("label"),
                    "strong_reference_closure_package": strong_reference_closure,
                     "mode_quality_profile": mode_quality_profile,
                     **mode_execution_facts,
                    **(
                        {DOC73_AUTO_IDENTITY_ANCHOR_SKELETON_KEY: doc73_skeleton}
                        if doc73_skeleton
                        else {}
                    ),
                    **output_binding,
                },
            )
            if bridge_provenance.get("route") == "bridge":
                _run_async_blocking(assert_bridge_checkpoint_current(app_request, self.output_store), timeout_seconds=15.0)
            if bridge_provenance:
                from .bridge_primary import checkpoint
                _run_async_blocking(checkpoint(app_request, record), timeout_seconds=15.0)
                if must_check_canvas_checkpoint:
                    _run_async_blocking(assert_bridge_checkpoint_current(
                        app_request, self.output_store, provenance=bridge_provenance,
                    ), timeout_seconds=15.0)
                record = self.output_store.update_metadata(record.output_id, {"render_bridge_primary_checkpoint_complete": True}) or record
                try:
                    from .bridge_primary import retire_checkpoint
                    _run_async_blocking(retire_checkpoint(app_request, record), timeout_seconds=15.0)
                except Exception:
                    # Cleanup cannot invalidate a durable native checkpoint.
                    pass
            mcp_handoff_id = str(mcp_materialization.get("handoff_id") or "").strip()
            if mcp_handoff_id and hasattr(self, "handoff_store"):
                self.handoff_store.mark_output_checkpoint(
                    mcp_handoff_id,
                    job_id=record.job_id,
                    candidate_id=record.candidate_id,
                    output_id=record.output_id,
                    artifact_sha256=str(mcp_materialization.get("artifact_sha256") or ""),
                )
            candidates.append(
                CandidateResult(
                    candidate_id=candidate_id,
                    asset_id=request.generation_plan.asset_id,
                    file_path=record.file_path,
                    uri=record.thumbnail_url,
                    provider=str(getattr(result, "provider", provider_name)),
                    prompt_compilation_id=request.prompt_compilation.prompt_compilation_id,
                    condition_plan_id=request.condition_plan.condition_plan_id,
                    is_mock=False,
                    metadata={
                        "runtime_mode": "production_image_generation",
                        "render_bridge_primary": bridge_provenance,
                        "generation_channel": request.metadata.get("generation_channel", "provider"),
                        "provider_version": self.provider_version,
                        "actual_provider": str(getattr(result, "provider", provider_name)),
                        "actual_model": str(getattr(result, "model", "") or ""),
                        "output_id": record.output_id,
                        "url": record.download_url,
                        "download_url": record.download_url,
                        "preview_url": record.preview_url,
                        "thumbnail_url": record.thumbnail_url,
                        "mime_type": record.mime_type,
                        "format": record.output_format,
                        "width": record.width,
                        "height": record.height,
                        "reference_asset_count": reference_asset_count,
                        "provider_reference_image_count": provider_reference_image_count,
                        "provider_input_plan": provider_input_plan,
                        "reference_truth_package": reference_truth_package,
                        "provider_reference_assets": provider_reference_assets,
                        "provider_reference_resolution_audit": provider_reference_resolution_audit,
                    "reference_input_plan_receipt": asset_plan.get("reference_input_plan_receipt"),
                        "compiled_visual_direction": request.prompt_compilation.visual_prompt,
                        "final_provider_prompt": final_provider_prompt,
                        "final_provider_prompt_chars": len(final_provider_prompt),
                        "provider_prompt_sha256": app_request.prompt_plan.variables.get("provider_prompt_sha256"),
                        "provider_prompt_target_chars": self.max_provider_prompt_chars or self.provider_prompt_target_chars,
                        "provider_prompt_materialization": "v3_semantic_budget_user_direction_lossless",
                        "provider_prompt_audit": app_request.prompt_plan.variables.get("provider_prompt_audit", {}),
                        "negative_constraints": negative_constraints,
                        "style_notes": list(request.prompt_compilation.style_notes),
                        "layout_notes": list(request.prompt_compilation.layout_notes),
                        "llm_brain": llm_brain,
                        "llm_brain_summary": request.prompt_compilation.provider_notes.get("llm_brain_summary", {}),
                        "llm_brain_consistency_strategy": request.prompt_compilation.provider_notes.get("llm_brain_consistency_strategy"),
                        "shared_capabilities": shared_capabilities,
                        "visual_capability_cluster": visual_cluster,
                        "reference_asset_ids": reference_asset_ids,
                        "reference_truth_source_ids": reference_truth_package.get("truth_source_ids") or [],
                        "reference_truth_derivative_ids": reference_truth_package.get("truth_derivative_ids") or [],
                        "mcp_materialization": mcp_materialization,
                        "provider_failure_retry": provider_failure_retry,
                        "reference_input_execution": {
                            **reference_input_execution,
                            "operation_outcome": "pixels_received",
                            "outer_request_count": max(1, int(provider_failure_retry.get("fresh_upstream_requests") or 0)),
                            "failure_code": None,
                            "failure_retry_link": "provider_failure_retry",
                            "safe_message": "Image pixels were received from the provider.",
                        },
                        "api_operation": output.get("api_operation"),
                        "input_fidelity_requested": output.get("input_fidelity_requested"),
                        "input_fidelity_required": bool(output.get("input_fidelity_required")),
                        "input_fidelity_applied": output.get("input_fidelity_applied"),
                        "input_fidelity_support_state": output.get("input_fidelity_support_state"),
                        "input_fidelity_fallback_reason": output.get("input_fidelity_fallback_reason"),
                        "identity_local_repair": bool(output.get("identity_local_repair")),
                        "request_index": output.get("request_index"),
                        "v3_owned_output": True,
                        "requested_image_count": requested_group_count,
                        "requested_image_size": app_request.prompt_plan.size,
                        "general_format_layout": general_format_layout_audit,
                        "provider_size_adaptation": provider_size_adaptation,
                        "project_id": request.metadata.get("project_id"),
                        "template_id": request.metadata.get("template_id"),
                        "veyra_user_id": request.metadata.get("veyra_user_id"),
                        "visual_auto_retry_attempt": retry_attempt,
                        "visual_retry_reason_codes": self._string_list(request.metadata.get("visual_retry_reason_codes")),
                        "retry_patch": self._retry_patch(request),
                        "auto_batch_identity_anchor_applied": auto_identity_anchor_applied,
                        "auto_batch_identity_anchor_policy": request.metadata.get("auto_batch_identity_anchor_policy", {}),
                        "auto_batch_identity_anchor_source_output_id": request.metadata.get("auto_batch_identity_anchor_source_output_id"),
                        "auto_batch_identity_anchor_source_candidate_id": request.metadata.get("auto_batch_identity_anchor_source_candidate_id"),
                        "mode_execution_policy": mode_policy,
                        "role_specific_generation_plan": role_specific_plan,
                        "mode_role_recipe": mode_role_recipe,
                        "mode_role_key": mode_role_recipe.get("role_key"),
                        "mode_role_label": mode_role_recipe.get("label"),
                        "strong_reference_closure_package": strong_reference_closure,
                         "mode_quality_profile": mode_quality_profile,
                         **mode_execution_facts,
                        DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY: record.metadata.get(
                            DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY
                        ),
                    },
                )
            )
        if not candidates:
            raise ValueError("V3 production provider could not persist any generated image outputs.")
        return GenerationResponse(
            candidates=candidates,
            provider_metadata={
                "provider_name": self.provider_name,
                "provider_version": self.provider_version,
                "runtime_mode": "production_image_generation",
                "generation_channel": request.metadata.get("generation_channel", "provider"),
                "actual_provider": str(getattr(result, "provider", provider_name)),
                "actual_model": str(getattr(result, "model", "") or ""),
                "reference_asset_count": reference_asset_count,
                "provider_reference_image_count": provider_reference_image_count,
                "provider_input_plan": provider_input_plan,
                "reference_truth_package": reference_truth_package,
                "provider_reference_assets": provider_reference_assets,
                "provider_reference_resolution_audit": provider_reference_resolution_audit,
                    "reference_input_plan_receipt": asset_plan.get("reference_input_plan_receipt"),
                "reference_asset_ids": reference_asset_ids,
                "reference_truth_source_ids": reference_truth_package.get("truth_source_ids") or [],
                "reference_truth_derivative_ids": reference_truth_package.get("truth_derivative_ids") or [],
                "final_provider_prompt_chars": len(final_provider_prompt),
                "provider_prompt_target_chars": self.max_provider_prompt_chars or self.provider_prompt_target_chars,
                "provider_prompt_materialization": "v3_semantic_budget_user_direction_lossless",
                "provider_prompt_audit": app_request.prompt_plan.variables.get("provider_prompt_audit", {}),
                "llm_brain": llm_brain,
                "shared_capabilities": shared_capabilities,
                "visual_capability_cluster": visual_cluster,
                "requested_image_count": requested_group_count,
                "requested_image_size": app_request.prompt_plan.size,
                "general_format_layout": general_format_layout_audit,
                "provider_size_adaptation": provider_size_adaptation,
                "project_id": request.metadata.get("project_id"),
                "template_id": request.metadata.get("template_id"),
                "veyra_user_id": request.metadata.get("veyra_user_id"),
                "mode_execution_policy": mode_policy,
                "auto_batch_identity_anchor_applied": auto_identity_anchor_applied,
                "auto_batch_identity_anchor_policy": request.metadata.get("auto_batch_identity_anchor_policy", {}),
                "role_specific_generation_plan": role_specific_plan,
                "mode_role_recipe": mode_role_recipe,
                "strong_reference_closure_package": strong_reference_closure,
                "mode_quality_profile": mode_quality_profile,
                "provider_failure_retry": provider_failure_retry,
                "reference_input_execution": {
                    **reference_input_execution,
                    "operation_outcome": "pixels_received",
                    "outer_request_count": max(1, int(provider_failure_retry.get("fresh_upstream_requests") or 0)),
                    "failure_code": None,
                    "failure_retry_link": "provider_failure_retry",
                    "safe_message": "Image pixels were received from the provider.",
                },
                "api_operations": [output.get("api_operation") for output in outputs if output.get("api_operation")],
                "input_fidelity_requested": next(
                    (output.get("input_fidelity_requested") for output in outputs if output.get("input_fidelity_requested")),
                    None,
                ),
                "input_fidelity_required": any(bool(output.get("input_fidelity_required")) for output in outputs),
                "input_fidelity_applied": next(
                    (output.get("input_fidelity_applied") for output in outputs if output.get("input_fidelity_applied")),
                    None,
                ),
                "input_fidelity_support_states": _dedupe(
                    [str(output.get("input_fidelity_support_state")) for output in outputs if output.get("input_fidelity_support_state")]
                ),
            },
            warnings=warnings,
        )

    def _native_output_checkpoint_id(self, request: GenerationRequest, *, output_index: int) -> str | None:
        """Opt-in native transport hook; renderer payloads never choose IDs.

        Ordinary providers retain fresh identities. Existing MCP checkpoint
        handling remains unchanged above; only a dedicated server-composed
        result adapter may override this hook.
        """

        return None

    async def _generate_with_app_provider(self, provider_name: str, app_request):
        from .bridge_primary import generate

        # Resolve the legacy provider lazily: an unconfigured API key must not
        # block an otherwise available Bridge transport.
        async def legacy_generate(frozen_request):
            return await self._app_provider(provider_name).generate(frozen_request)

        return await generate(
            app_request,
            legacy_generate,
            self.output_store,
            poll_budget_seconds=self._app_provider_poll_budget_seconds(app_request),
            canvas_provider_factory=lambda: self._app_provider(provider_name),
        )

    def _run_app_provider_with_timeout_retry(
        self,
        provider_name: str,
        app_request,
        reference_assets: list[dict[str, Any]],
        *,
        reference_input_execution: dict[str, Any],
        output_index: int,
    ):
        timeout_seconds = self._app_provider_timeout_seconds(reference_assets, app_request=app_request)
        max_attempts = self._app_provider_max_attempts()
        execution_audit = self._provider_execution_audit(
            provider_name=provider_name,
            reference_assets=reference_assets,
            outer_timeout_seconds=timeout_seconds,
            max_attempts=max_attempts,
        )
        attempts: list[dict[str, Any]] = []
        last_error: BaseException | None = None
        provider_prompt_chars = self._app_request_prompt_chars(app_request)
        self._last_provider_failure_retry_summary = {
            "executed_count": 0,
            "max_attempts": max_attempts,
            "fresh_upstream_requests": 0,
            "final_status": "skipped",
            "attempts": attempts,
            "reference_asset_count": len(reference_assets),
            "provider_prompt_chars": provider_prompt_chars,
            "execution_audit": execution_audit,
            "reference_input_execution": dict(reference_input_execution),
        }
        for attempt in range(1, max_attempts + 1):
            retry_metadata = self._provider_failure_retry_metadata(
                attempt=attempt,
                max_attempts=max_attempts,
                previous_error=last_error,
            )
            self._apply_provider_retry_metadata(app_request, retry_metadata)
            try:
                result = _run_async_blocking(
                    self._generate_with_app_provider(provider_name, app_request),
                    timeout_seconds=timeout_seconds,
                )
                transport_audit = self._provider_result_transport_audit(result)
                if transport_audit is None:
                    success_attempts = [{"attempt": attempt, "status": "succeeded"}]
                    success_fresh_requests = attempt
                    success_max_attempts = max_attempts
                    success_execution_audit = execution_audit
                else:
                    success_attempts = list(transport_audit["attempts"])
                    success_fresh_requests = max(
                        1,
                        int(transport_audit.get("fresh_upstream_requests") or 0),
                    )
                    success_max_attempts = max(
                        1,
                        int(transport_audit.get("max_attempts") or max_attempts),
                    )
                    success_execution_audit = {
                        **execution_audit,
                        "transport_retry_owner": transport_audit["owner"],
                        "transport_max_attempts": success_max_attempts,
                    }
                attempts.extend(success_attempts)
                self._last_provider_failure_retry_summary = {
                    "executed_count": max(0, success_fresh_requests - 1),
                    "max_attempts": success_max_attempts,
                    "fresh_upstream_requests": success_fresh_requests,
                    "final_status": "succeeded",
                    "attempts": attempts,
                    "reference_asset_count": len(reference_assets),
                    "provider_prompt_chars": provider_prompt_chars,
                    "execution_audit": success_execution_audit,
                    "reference_input_execution": {
                        **reference_input_execution,
                        "operation_outcome": "pixels_received",
                        "outer_request_count": success_fresh_requests,
                        "failure_code": None,
                        "failure_retry_link": "provider_failure_retry",
                        "safe_message": "Image pixels were received from the provider.",
                    },
                }
                return result
            except BaseException as exc:
                last_error = exc
                transport_terminal = self._provider_transport_terminal(exc)
                classification = (
                    "non_retryable_provider_failure"
                    if transport_terminal
                    else self._classify_provider_failure(exc)
                )
                failure_code = self._provider_failure_code(exc, reference_assets=reference_assets)
                retryable = (
                    not transport_terminal
                    and classification in {"retryable_provider_failure", "unknown_retryable_failure"}
                )
                attempts.append(
                    {
                        "attempt": attempt,
                        "output_index": output_index,
                        # The shared executor has no specialized role key, but
                        # this is still the frozen output it attempted. Product
                        # API independently compares this to a specialized role
                        # record before Doc271 can consume it.
                        "role_output_index": output_index,
                        "status": "failed",
                        "classification": classification,
                        "failure_code": failure_code,
                        "upstream_code": self._provider_upstream_code(exc),
                        "execution_audit": dict(execution_audit),
                        "error_type": exc.__class__.__name__,
                        "message": self._provider_failure_message(exc),
                        "retryable": retryable,
                        **self._provider_error_transport_audit(exc),
                    }
                )
                if attempt >= max_attempts or not retryable:
                    self._last_provider_failure_retry_summary = {
                        "executed_count": max(0, attempt - 1),
                        "max_attempts": max_attempts,
                        "fresh_upstream_requests": attempt,
                        "final_status": (
                            "pending"
                            if failure_code == "bridge_wait_budget_exhausted"
                            else "failed"
                        ),
                        "attempts": attempts,
                        "reference_asset_count": len(reference_assets),
                        "provider_prompt_chars": provider_prompt_chars,
                        "execution_audit": execution_audit,
                        "final_classification": classification,
                        "final_failure_code": failure_code,
                        "reference_input_execution": {
                            **reference_input_execution,
                            "operation_outcome": "failed",
                            "outer_request_count": attempt,
                            "failure_code": failure_code,
                            "failure_retry_link": "provider_failure_retry",
                            "safe_message": self._safe_provider_failure_message(failure_code),
                        },
                    }
                    try:
                        setattr(exc, "provider_failure_retry", dict(self._last_provider_failure_retry_summary))
                    except Exception:
                        pass
                    raise
                time.sleep(self._app_provider_transient_cooldown_seconds())
        if last_error is not None:
            raise last_error
        raise TimeoutError("V3 production provider timed out.")

    @staticmethod
    def _frozen_output_index(request: GenerationRequest) -> int:
        """Return the server-frozen asset priority, never browser metadata."""

        try:
            value = int(getattr(getattr(request, "asset_spec", None), "priority", 0))
        except (TypeError, ValueError):
            value = 0
        if value < 1:
            raise ProviderRuntimeError("Generation output index is unavailable.")
        return value

    def _timeout_retry_contract_kwargs(self, request: GenerationRequest) -> dict[str, int]:
        """Keep the ordinary Provider's per-output retry audit server-bound."""

        return {"output_index": self._frozen_output_index(request)}

    @staticmethod
    def _provider_upstream_code(exc: BaseException) -> str:
        """Keep only explicit structured upstream attribution for durable evidence."""

        detail = getattr(exc, "detail", None)
        detail = detail if isinstance(detail, dict) else {}
        value = str(
            detail.get("upstream_code")
            or detail.get("code")
            or detail.get("error_code")
            or getattr(exc, "code", "")
            or ""
        ).strip().lower()
        return value if value.replace("_", "").isalnum() else ""

    def _provider_execution_audit(
        self,
        *,
        provider_name: str,
        reference_assets: list[dict[str, Any]],
        outer_timeout_seconds: float,
        max_attempts: int,
    ) -> dict[str, Any]:
        """Persist the owning V3 deadline without leaking provider secrets."""

        try:
            from app.config import settings as app_settings

            managed = bool(getattr(app_settings, "openai_image_gateway_managed_failover", False))
            managed_timeout = float(app_settings.openai_image_gateway_managed_failover_timeout_seconds)
        except Exception:
            managed = False
            managed_timeout = None
        identity = self.execution_identity(
            operation="image_edit" if reference_assets else "image_generate",
            provider_name=provider_name,
        )
        return {
            **identity,
            "gateway_managed_failover": managed,
            "gateway_managed_failover_timeout_seconds": managed_timeout,
            "outer_timeout_seconds": float(outer_timeout_seconds),
            "outer_max_attempts": int(max_attempts),
        }

    def execution_identity(
        self,
        *,
        operation: str,
        provider_name: str = "openai_gpt_image",
    ) -> dict[str, str]:
        """Read the same configured route identity used by V3 real rendering."""

        from app.config import settings

        provider = self._app_provider(provider_name)
        model = str(getattr(provider, "model", "") or "gpt-image-2").strip()
        transport_profile = (
            str(getattr(settings, "openai_image_edit_transport_profile", "") or "").strip()
            if operation == "image_edit"
            else ""
        )
        if not transport_profile:
            transport_profile = str(getattr(settings, "openai_image_transport_profile", "") or "").strip()
        return configured_provider_execution_identity(
            provider_name=provider_name,
            model=model,
            operation=operation,
            transport_profile=transport_profile,
        )

    @staticmethod
    def _provider_error_transport_audit(exc: BaseException) -> dict[str, Any]:
        detail = getattr(exc, "detail", None)
        if not isinstance(detail, dict):
            return {}
        result: dict[str, Any] = {}
        provenance = detail.get("render_bridge_primary")
        if isinstance(provenance, dict):
            route = str(provenance.get("route") or "").strip()
            reason = str(provenance.get("reason") or "").strip()
            safe_code = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
            if route in {"bridge", "api"}:
                result["route"] = route
            if reason and safe_code.fullmatch(reason):
                result["route_reason"] = reason
            canvas = provenance.get("canvas")
            if reason == "bridge_canvas_mismatch" and isinstance(canvas, dict):
                fields = ("target_width", "target_height", "native_width", "native_height")
                if all(type(canvas.get(k)) is int and 0 < canvas[k] <= 100_000 for k in fields):
                    result["canvas_mismatch"] = {k: canvas[k] for k in fields}
            rejection = provenance.get("capability_rejection")
            if isinstance(rejection, dict):
                safe_rejection = {}
                if str(rejection.get("code") or "").strip() and safe_code.fullmatch(
                    str(rejection.get("code") or "").strip()
                ):
                    safe_rejection["code"] = str(rejection["code"]).strip()
                safe_fields = {
                    "width", "height", "seed", "quality", "output_format",
                    "transparent_background", "exact_dimensions", "reference_fusion",
                    "reference_semantics", "mask", "background", "output_compression",
                    "input_fidelity", "input_fidelity_required", "strong_identity",
                    "required_reference_conditioning", "moderation", "deterministic_postprocess",
                }
                for key in ("field",):
                    value = str(rejection.get(key) or "").strip()
                    if value in safe_fields:
                        safe_rejection[key] = value
                if safe_rejection:
                    result["capability_rejection"] = safe_rejection
        api_error_type = str(detail.get("api_error_type") or "").strip()
        if api_error_type and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", api_error_type):
            result["api_error_type"] = api_error_type
        api_outcome = detail.get("api_transport_outcome")
        if isinstance(api_outcome, dict):
            safe_api_outcome = {}
            for key in ("request_state", "retryability", "phase", "upstream_code"):
                value = str(api_outcome.get(key) or "").strip()
                if value and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", value):
                    safe_api_outcome[key] = value
            status_code = api_outcome.get("status_code")
            if type(status_code) is int and 100 <= status_code <= 599:
                safe_api_outcome["status_code"] = status_code
            if safe_api_outcome:
                result["api_transport_outcome"] = safe_api_outcome
        transport = detail.get("runtime_transport")
        if isinstance(transport, dict):
            result["runtime_transport"] = dict(transport)
        upstream_error: dict[str, Any] = {}
        status_code = detail.get("status_code")
        if isinstance(status_code, int) and 100 <= status_code <= 599:
            upstream_error["status_code"] = status_code
        for key in ("upstream_code", "upstream_error_type", "upstream_request_id"):
            value = str(detail.get(key) or "").strip()
            if value and len(value) <= 180 and all(
                character.isalnum() or character in {"_", "-", "."}
                for character in value
            ):
                upstream_error[key] = value
        if upstream_error:
            result["upstream_error"] = upstream_error
        transport_outcome = detail.get("transport_outcome")
        if isinstance(transport_outcome, dict):
            allowed = {
                "schema_version",
                "phase",
                "output_index",
                "attempt",
                "status",
                "request_state",
                "retryability",
                "failure_code",
                "status_code",
                "retry_after_seconds",
                "elapsed_ms",
                "fresh_upstream_request",
                "explicit_failure",
                "acceptance_unknown",
            }
            result["transport_outcome"] = {
                key: value
                for key, value in transport_outcome.items()
                if key in allowed
                and isinstance(value, (str, int, float, bool, type(None)))
            }
        owner = str(detail.get("transport_retry_owner") or "").strip()
        if owner and len(owner) <= 80 and all(
            character.isalnum() or character in {"_", "-", "."}
            for character in owner
        ):
            result["transport_retry_owner"] = owner
        for key in ("transport_retry_terminal", "transport_retry_exhausted"):
            if isinstance(detail.get(key), bool):
                result[key] = detail[key]
        return result

    @staticmethod
    def _provider_result_transport_audit(result: Any) -> dict[str, Any] | None:
        raw_summary = getattr(result, "raw_response_summary", None)
        if not isinstance(raw_summary, dict):
            return None
        raw = raw_summary.get("transport_retry")
        if not isinstance(raw, dict):
            return None
        if raw.get("schema_version") != "v3_provider_transport_retry_v1":
            return None
        owner = str(raw.get("owner") or "").strip()
        if not owner or len(owner) > 80 or not all(
            character.isalnum() or character in {"_", "-", "."}
            for character in owner
        ):
            return None
        attempts: list[dict[str, Any]] = []
        allowed = {
            "schema_version",
            "phase",
            "output_index",
            "attempt",
            "status",
            "request_state",
            "retryability",
            "failure_code",
            "status_code",
            "retry_after_seconds",
            "elapsed_ms",
            "fresh_upstream_request",
            "explicit_failure",
            "acceptance_unknown",
        }
        for item in raw.get("attempts", []):
            if not isinstance(item, dict):
                continue
            attempts.append(
                {
                    key: value
                    for key, value in item.items()
                    if key in allowed
                    and isinstance(value, (str, int, float, bool, type(None)))
                }
            )
        try:
            max_attempts = max(1, int(raw.get("max_attempts") or 0))
            fresh_requests = max(0, int(raw.get("fresh_upstream_requests") or 0))
        except (TypeError, ValueError):
            return None
        if not attempts and fresh_requests == 0:
            return None
        return {
            "owner": owner,
            "max_attempts": max_attempts,
            "fresh_upstream_requests": fresh_requests,
            "attempts": attempts,
        }

    @staticmethod
    def _provider_transport_terminal(exc: BaseException) -> bool:
        detail = getattr(exc, "detail", None)
        if not isinstance(detail, dict):
            return False
        if detail.get("transport_retry_terminal") is True:
            return True
        outcome = detail.get("transport_outcome")
        return isinstance(outcome, dict) and (
            outcome.get("request_state") == "accepted_unknown"
            and outcome.get("retryability") == "status_required"
        )

    def _app_request_prompt_chars(self, app_request) -> int:
        prompt_plan = getattr(app_request, "prompt_plan", None)
        variables = getattr(prompt_plan, "variables", None)
        if isinstance(variables, dict):
            return len(str(variables.get("generation_prompt") or ""))
        return 0

    def _provider_failure_retry_metadata(self, *, attempt: int, max_attempts: int, previous_error: BaseException | None) -> dict[str, Any]:
        metadata = {
            "provider_failure_retry_attempt": attempt,
            "provider_failure_retry_max_attempts": max_attempts,
            "fresh_upstream_request": True,
        }
        if previous_error is not None:
            metadata["previous_provider_error_type"] = previous_error.__class__.__name__
            metadata["previous_provider_error"] = self._provider_failure_message(previous_error)
        return metadata

    def _apply_provider_retry_metadata(self, app_request, retry_metadata: dict[str, Any]) -> None:
        existing = dict(getattr(app_request, "metadata", {}) or {})
        merged = {**existing, **retry_metadata}
        try:
            app_request.metadata = merged
        except Exception:
            return

    def _classify_provider_failure(self, exc: BaseException) -> str:
        if isinstance(exc, ReferenceInputAdmissionError):
            return REFERENCE_INPUT_CONTRACT_FAILURE_CLASSIFICATION
        if self._provider_transport_terminal(exc):
            return "non_retryable_provider_failure"
        code = str(getattr(exc, "code", "") or "").lower()
        detail = getattr(exc, "detail", None)
        declared_failure_code = ""
        if isinstance(detail, dict):
            declared_failure_code = str(detail.get("failure_code") or "").strip().lower()
        # These are local contract failures raised before an upstream request
        # exists.  They must never consume the visual-retry budget or be
        # reported as a transient Provider outage.
        if declared_failure_code.startswith("mcp_materialization_"):
            # MCP handoff state is controlled by the local Codex bridge.  It
            # must be resumed with the same handoff, never replayed through
            # V3's Provider retry budget or silently sent to Web mode.
            return "non_retryable_provider_failure"
        if declared_failure_code in {
            "remote_creative_brain_prompt_signoff_missing",
            "canonical_provider_prompt_exceeds_transport_limit",
        }:
            return "non_retryable_provider_failure"
        detail_text = ""
        if isinstance(detail, dict):
            detail_text = " ".join(str(value) for value in detail.values() if value is not None).lower()
        message = f"{exc.__class__.__name__} {code} {str(exc)} {detail_text}".lower()
        wrapped_reference_upstream_failure = (
            "image reference generation failed" in message
            and "bad_response_status_code" in message
            and "openai_error" in message
        )
        if wrapped_reference_upstream_failure:
            # Some OpenAI-compatible gateways wrap a transient upstream rejection
            # in HTTP 400. Permit the existing single fresh-request retry without
            # making explicit client-side 400 errors retryable.
            return "retryable_provider_failure"
        non_retryable_markers = [
            "provider_capability_mismatch",
            "transport_profile",
            "only supports 1024x1024 text-to-image generation",
            "supports text-to-image generation only",
            "provider_not_configured",
            "not configured",
            "missing api key",
            "invalid api key",
            "authentication",
            "unauthorized",
            "insufficient",
            "balance",
            "policy",
            "safety",
            "invalid uploaded asset",
            "source file was not found",
            "unsupported media type",
            "bad request",
            "400",
        ]
        if any(marker in message for marker in non_retryable_markers):
            return "non_retryable_provider_failure"
        retryable_markers = [
            "timeouterror",
            "timeout",
            "timed out",
            "image reference generation failed",
            "image generation failed",
            "could not be downloaded",
            "no image outputs",
            "did not include image bytes",
            "bad_response_status_code",
            "gateway timeout",
            "bad gateway",
            "502",
            "503",
            "504",
            "500",
            "408",
            "429",
            "transport",
            "connection",
            "read timeout",
            "internal_server_error",
        ]
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or any(marker in message for marker in retryable_markers):
            return "retryable_provider_failure"
        return "unknown_retryable_failure"

    def _provider_failure_code(
        self,
        exc: BaseException,
        *,
        reference_assets: list[dict[str, Any]],
    ) -> str:
        """Classify a terminal materialization failure without guessing policy.

        The existing retry classifier intentionally stays coarse because it
        owns transport behaviour.  This narrower code is provenance only: a
        generic HTTP 400 must remain unattributed unless its structured error
        evidence explicitly identifies a reference or policy decision.
        """

        detail = getattr(exc, "detail", None)
        detail = dict(detail) if isinstance(detail, dict) else {}
        local_contract_failure = str(detail.get("failure_code") or "").strip()
        api_outcome = detail.get("api_transport_outcome")
        if (isinstance(api_outcome, dict)
                and api_outcome.get("request_state") in {"not_submitted", "terminal_failed"}
                and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", local_contract_failure)):
            return local_contract_failure
        if local_contract_failure in {"api_execution_unknown", "api_output_contract_invalid"}:
            return local_contract_failure
        if local_contract_failure.startswith(("mcp_materialization_", "bridge_")):
            return local_contract_failure
        if local_contract_failure in {
            "remote_creative_brain_prompt_signoff_missing",
            "canonical_provider_prompt_exceeds_transport_limit",
        }:
            return local_contract_failure
        declared = str(detail.get("reference_input_failure_code") or "").strip()
        if declared in REFERENCE_INPUT_CONTRACT_FAILURE_CODES:
            return declared
        if declared:
            return REFERENCE_INPUT_CONTRACT_FALLBACK_CODE

        code = str(getattr(exc, "code", "") or detail.get("code") or detail.get("error_code") or "").lower()
        detail_text = " ".join(str(value) for value in detail.values() if value is not None).lower()
        message = f"{exc.__class__.__name__} {code} {str(exc)} {detail_text}".lower()
        has_references = bool(reference_assets)

        # A policy conclusion requires an explicit provider signal.  Do not
        # infer it from a child, a garment, an opaque 400, or the word
        # "unsuitable" in an otherwise ambiguous gateway message.
        explicit_policy_markers = (
            "content_policy_violation",
            "content policy violation",
            "safety_policy_violation",
            "safety policy violation",
            "policy_violation",
        )
        if any(marker in message for marker in explicit_policy_markers):
            return "provider_policy_blocked"

        if "providercapabilitymismatcherror" in message or "provider_capability_mismatch" in message:
            return "reference_input_capability_mismatch" if has_references else "provider_unavailable"

        reference_markers = (
            "invalid uploaded asset",
            "reference image rejected",
            "invalid reference image",
            "unsupported reference image",
            "reference input rejected",
        )
        if has_references and any(marker in message for marker in reference_markers):
            return "reference_input_rejected"

        structured_status_code = detail.get("status_code")
        try:
            structured_status_code = int(structured_status_code)
        except (TypeError, ValueError):
            structured_status_code = None
        # The provider adapter deliberately carries operation timeout *settings*
        # in its diagnostic detail. Those settings are not evidence that an
        # upstream 4xx was a timeout. A concrete client-side 4xx therefore
        # wins over generic text markers such as ``operation_timeout_seconds``.
        # Explicit policy/reference conclusions above still have precedence.
        if (
            structured_status_code is not None
            and 400 <= structured_status_code < 500
            and structured_status_code not in {408, 429}
        ):
            return (
                "image_edit_invalid_request_unattributed"
                if has_references
                else "image_generation_invalid_request_unattributed"
            )
        # A concrete upstream 5xx is an availability failure even when the
        # adapter also includes timeout settings in nested transport audit.
        # Those settings describe the configured deadline, not the observed
        # terminal cause. Prefer the typed response status over diagnostic
        # text so an explicit 502 is not projected as provider_timeout.
        if structured_status_code is not None and 500 <= structured_status_code < 600:
            return "provider_unavailable"

        timeout_markers = ("timeouterror", "timeout", "timed out", "gateway timeout", "read timeout")
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or any(marker in message for marker in timeout_markers):
            return "provider_timeout"

        unavailable_markers = (
            "connection",
            "temporary unavailable",
            "bad gateway",
            "upstream request failed",
            "502",
            "503",
            "504",
            "500",
        )
        if any(marker in message for marker in unavailable_markers):
            return "provider_unavailable"

        # Invalid-request variants remain intentionally unattributed.  The
        # operation is known, but the gateway may have rejected its prompt,
        # parameter, reference, or its own transport wrapper.
        if "400" in message or "bad request" in message or "invalid_request" in message:
            return "image_edit_invalid_request_unattributed" if has_references else "image_generation_invalid_request_unattributed"
        return "provider_unavailable"

    @staticmethod
    def _safe_provider_failure_message(failure_code: str) -> str:
        messages = {
            "reference_input_unsupported": "The supplied reference image could not be admitted by the configured image route.",
            "reference_input_capability_mismatch": "The configured image route cannot accept the required reference image.",
            "reference_input_rejected": "The image provider rejected the submitted reference input.",
            "image_edit_invalid_request_unattributed": "The image-edit request was rejected before image pixels were returned.",
            "image_generation_invalid_request_unattributed": "The image-generation request was rejected before image pixels were returned.",
            "provider_policy_blocked": "The image provider blocked this request before image pixels were returned.",
            "provider_timeout": "The image provider timed out before image pixels were returned.",
            "provider_unavailable": "The image provider was unavailable before image pixels were returned.",
            "ecommerce_product_truth_pool_mismatch": (
                "The bound product references did not match the frozen product-truth plan; "
                "no image request was sent."
            ),
            "ecommerce_product_truth_selection_invalid": (
                "The selected product-reference contract was invalid; no image request was sent."
            ),
            "ecommerce_product_truth_selection_unavailable": (
                "The selected product-reference image was unavailable; no image request was sent."
            ),
            "reference_input_contract_invalid": (
                "The visual-reference contract was invalid before an image request was sent."
            ),
            "empty_provider_output": "The image provider returned no image pixels.",
            "api_execution_unknown": "The API fallback execution has an unknown outcome; automatic retry is disabled until its status is checked.",
            "provider_not_configured": "The API image provider is not configured; no image request was sent.",
            "api_output_contract_invalid": "The API fallback returned an unusable image response; its outcome must be checked before retrying.",
            "remote_creative_brain_prompt_signoff_missing": "The creative plan did not contain an approved Provider prompt, so no image request was sent.",
            "canonical_provider_prompt_exceeds_transport_limit": "The approved Provider prompt exceeds the configured transport limit, so no image request was sent.",
        }
        return messages.get(failure_code, "The image provider did not return image pixels.")

    def _provider_failure_message(self, exc: BaseException) -> str:
        message = str(exc).strip() or exc.__class__.__name__
        detail = getattr(exc, "detail", None)
        if isinstance(detail, dict):
            detail_message = str(detail.get("message") or detail.get("error_message") or detail.get("error_type") or "").strip()
            if detail_message and detail_message not in message:
                message = f"{message} {detail_message}"
        return message[:500]

    def _preflight_provider_failure_summary(
        self,
        request: GenerationRequest,
        exc: BaseException,
    ) -> dict[str, Any]:
        """Attach local reference-admission failures to the existing ledger."""

        audit = request.metadata.get("provider_reference_resolution_audit")
        audit = dict(audit) if isinstance(audit, dict) else {}
        raw_assets = self._raw_reference_assets(request)
        operation = "image_edit" if raw_assets else "image_generate"
        failure_code = self._provider_failure_code(exc, reference_assets=raw_assets)
        local_contract_failure = isinstance(exc, ReferenceInputAdmissionError)
        classification = (
            REFERENCE_INPUT_CONTRACT_FAILURE_CLASSIFICATION
            if local_contract_failure
            else "non_retryable_provider_failure"
        )
        reference_execution = self._reference_input_execution_audit(
            request,
            reference_assets=raw_assets,
            operation=operation,
            admission_outcome=(
                "ineligible"
                if local_contract_failure
                or failure_code
                in {
                    "reference_input_unsupported",
                    "reference_input_capability_mismatch",
                    "reference_input_rejected",
                }
                else "admitted"
            ),
        )
        reference_execution = {
            **reference_execution,
            "operation_outcome": "failed",
            "outer_request_count": 0,
            "failure_code": failure_code,
            "failure_retry_link": "provider_failure_retry",
            "safe_message": self._safe_provider_failure_message(failure_code),
        }
        if audit.get("required_reference_unresolved"):
            reference_execution["admission_outcome"] = "ineligible"
            reference_execution["reference_requirement"] = "required"
        return {
            "executed_count": 0,
            "max_attempts": 0,
            "fresh_upstream_requests": 0,
            "outer_request_count": 0,
            "final_status": "failed",
            "final_classification": classification,
            "final_failure_code": failure_code,
            "attempts": [
                {
                    "attempt": 0,
                    "status": "failed",
                    "classification": classification,
                    "failure_code": failure_code,
                    "error_type": exc.__class__.__name__,
                    "message": self._provider_failure_message(exc),
                    "retryable": False,
                }
            ],
            "reference_asset_count": len(raw_assets),
            "execution_audit": {
                "gateway_managed_failover": False,
                "operation": operation,
                "preflight": True,
            },
            "reference_input_execution": reference_execution,
        }

    def _raw_reference_assets(self, request: GenerationRequest) -> list[dict[str, Any]]:
        """Read declared reference evidence without materializing or mutating it."""

        plan = plan_from_metadata(ProductionImageGenerationProvider._generation_request_metadata(request))
        if plan is not None:
            no_image_sha = bool(getattr(self, "_bridge_transport", False)) or (
                request.metadata.get("render_bridge_primary_no_image_sha") is True
            ) or plan.as_dict().get("schema_version") == NO_IMAGE_SHA_REFERENCE_PLAN_SCHEMA
            return plan.references(verify_bytes=not no_image_sha)
        values: list[Any] = []
        for source in (
            request.metadata.get("reference_assets"),
            request.metadata.get("uploaded_assets"),
            request.generation_plan.metadata.get("reference_assets"),
            request.generation_plan.metadata.get("uploaded_assets"),
        ):
            if isinstance(source, list):
                values.extend(source)
        records: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for item in values:
            try:
                record = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            except (TypeError, ValueError):
                continue
            identity = (
                str(record.get("asset_id") or record.get("output_id") or record.get("reference_id") or ""),
                str(record.get("file_path") or ""),
            )
            if identity in seen:
                continue
            seen.add(identity)
            records.append(record)
        return records

    def _reference_input_execution_audit(
        self,
        request: GenerationRequest,
        *,
        reference_assets: list[dict[str, Any]],
        operation: str,
        admission_outcome: str,
    ) -> dict[str, Any]:
        """Create a safe, derived Doc117 audit projection for one operation."""

        reference_ids = [str(asset.get("asset_id") or asset.get("output_id") or "") for asset in reference_assets]
        required = any(
            bool(asset.get("provider_input_required"))
            or bool((asset.get("metadata") or {}).get("provider_input_required"))
            for asset in reference_assets
            if isinstance(asset, dict)
        )
        try:
            from app.config import settings as app_settings

            gateway_managed = bool(getattr(app_settings, "openai_image_gateway_managed_failover", False))
        except Exception:
            gateway_managed = False
        return {
            "schema_version": "v3_reference_input_execution_v1",
            "delivery_binding_id": stable_id(
                "reference_materialization",
                request.metadata.get("job_id"),
                request.generation_plan.asset_id,
                *reference_ids,
            ),
            "admission_outcome": admission_outcome,
            "operation_outcome": "submitted" if admission_outcome == "admitted" else "failed",
            "reference_requirement": "required" if required else "optional" if reference_assets else "not_applicable",
            "operation": operation,
            "reference_count": len(reference_assets),
            "transport_profile": "openai_gpt_image",
            "request_budget_owner": "gateway" if gateway_managed else "direct_provider",
            "outer_request_count": 0,
            "failure_code": None,
            "failure_retry_link": None,
            "safe_message": None,
        }

    def _build_app_request(self, request: GenerationRequest):
        from app import schemas as app_schemas
        from app.services.canvas_intent import resolve_canvas_intent

        metadata = self._generation_request_metadata(request)
        image_request_cls = getattr(app_schemas, "ImageGenerationRequest")
        prompt_plan_cls = getattr(app_schemas, "Image" + "PromptPlan")

        materialization = self.materialize_final_prompt(
            request, bridge_transport=(
                bool(getattr(self, "_bridge_transport", False))
                or metadata.get("render_bridge_primary_no_image_sha") is True
            )
        )
        provider_name = self._select_provider(materialization.reference_assets)
        canvas = self._general_canvas(request)
        requested_canvas, exact = resolve_canvas_intent(
            metadata.get("user_input") or metadata.get("normalized_input") or ""
        ) if not canvas else (canvas.target, bool(canvas.pixels))
        if not canvas:
            typed = self._typed_size(request)
            preset = metadata.get("requested_image_size")
            ratio = metadata.get("requested_image_aspect_ratio")
            requested_canvas = (typed or requested_canvas or (ratio if ratio != "auto" else None)
                                or (preset if preset != "auto" else None)
                                or (request.asset_spec.aspect_ratio if request.asset_spec and preset != "auto" else None))
            exact = bool(typed or exact)
        prompt_plan = prompt_plan_cls(
            main_subject=request.asset_spec.purpose if request.asset_spec else request.prompt_compilation.asset_id,
            scene=self._scene_for_request(request),
            style=", ".join(request.prompt_compilation.style_notes),
            composition=self._composition_for_request(request),
            brand_constraints=list(request.prompt_compilation.hard_constraints),
            negative_constraints=self._negative_constraints(request),
            text={},
            count=1,
            size=materialization.size,
            quality=materialization.quality,
            output_format=materialization.output_format,
            background=materialization.background,
            moderation=materialization.moderation,
            output_compression=materialization.output_compression,
            variables={
                "generation_prompt": materialization.generation_prompt,
                "v3_bridge_primary_context": {
                    "canvas": requested_canvas,
                    "exact_pixels": exact,
                    "delivery_ratio": canvas.ratio if canvas else None,
                    "job_id": str(metadata.get("job_id") or ""),
                    "owner_id": str(metadata.get("veyra_user_id") or metadata.get("owner_user_id") or "server")
                        + ":" + str(metadata.get("project_id") or "project"),
                    "unit_id": ":".join(str(value) for value in (
                        metadata.get("job_id") or "", request.generation_plan.asset_id,
                        self._frozen_output_index(request), metadata.get("refine_round") or 0,
                        metadata.get("visual_auto_retry_attempt") or 0,
                    )),
                    "strong_identity": bool(self._strong_reference_closure_package(request)),
                    "reference_fusion": bool(metadata.get("reference_fusion") or metadata.get("strong_reference_fusion")),
                },
                "provider_prompt_sha256": materialization.prompt_sha256,
                "provider_prompt_chars": len(materialization.generation_prompt),
                "provider_prompt_target_chars": self.max_provider_prompt_chars or self.provider_prompt_target_chars,
                "protected_user_direction_chars": len(materialization.protected_user_direction),
                "provider_prompt_materialization": "v3_semantic_budget_user_direction_lossless",
                "provider_prompt_source": materialization.prompt_source,
                "provider_prompt_audit": materialization.prompt_audit,
                "asset_plan": materialization.asset_plan,
                "v3_prompt_compilation_id": request.prompt_compilation.prompt_compilation_id,
                "v3_generation_plan_id": request.generation_plan.generation_plan_id,
                "v3_provider_strategy": request.generation_plan.provider_strategy.value,
                "requested_image_count": self._group_count_for_request(request),
                "requested_image_size": materialization.size,
                "requested_image_aspect_ratio": request.metadata.get(
                    "requested_image_aspect_ratio"
                ) or request.generation_plan.metadata.get("requested_image_aspect_ratio"),
                "requested_image_aspect_ratio_source": request.metadata.get(
                    "requested_image_aspect_ratio_source"
                ) or request.generation_plan.metadata.get("requested_image_aspect_ratio_source"),
                "provider_size_adaptation": materialization.size_adaptation,
                "provider_image_options": self._provider_image_options(request),
                "input_fidelity": materialization.input_fidelity,
                "input_fidelity_required": self._input_fidelity_is_required(materialization.asset_plan),
                "generation_channel": metadata.get("generation_channel", "provider"),
                "mcp_operation_id": metadata.get("mcp_operation_id"),
                "identity_repair_canvas_path": metadata.get("identity_repair_canvas_path"),
                "identity_repair_mask_path": metadata.get("identity_repair_mask_path"),
            },
        )
        return (
            image_request_cls(
                prompt_plan=prompt_plan,
                asset_ids=[item["asset_id"] for item in materialization.asset_plan.get("assets", [])],
                asset_mode="advanced" if materialization.reference_assets else "basic",
                asset_plan=materialization.asset_plan if materialization.reference_assets else None,
                provider_preference=provider_name,
                idempotency_key=stable_id(
                    "v3_image",
                    request.metadata.get("job_id"),
                    request.generation_plan.asset_id,
                    request.prompt_compilation.prompt_compilation_id,
                ),
                trace_id=stable_id("trace", request.metadata.get("job_id"), request.generation_plan.asset_id),
            ),
            provider_name,
            materialization.reference_assets,
        )

    def materialize_final_prompt(
        self, request: GenerationRequest, *, bridge_transport: bool = False, read_only: bool = False
    ) -> ProviderPromptMaterialization:
        """Build the canonical final renderer prompt without selecting or calling a Provider.

        The Web route and Codex Native ImageGen use this exact boundary.  Any
        failure here is a planning/materialization failure, never an excuse to
        compose a second, locally improvised prompt.
        """

        # Doc269 E-Commerce records have an already frozen physical input
        # plan. Do not let generic source-list admission rebuild, combine, or
        # derivative-expand its renderer sequence before it is verified.
        if self._has_doc263_ecommerce_contract(request) and not self._has_doc269_ecommerce_physical_plan(request):
            raise ReferenceInputAdmissionError(
                "The server-issued E-Commerce renderer reference plan is missing; no image request was sent.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_contract_invalid",
                    "fallback": "blocked",
                },
            )
        admitted_reference_assets = [] if self._has_doc269_ecommerce_physical_plan(request) else self._reference_assets(
            request, bridge_transport=bridge_transport,
        )
        asset_plan = self._asset_plan(request, admitted_reference_assets)
        asset_plan = self._provider_materialization_asset_plan(request, asset_plan)
        inline = self._bind_reference_materialization_receipt(
            request, asset_plan, bridge_transport=bridge_transport, read_only=read_only)
        self._assert_professional_view_evidence_ready(request, asset_plan)
        # ``asset_plan`` is the single provider-input authority.  The Web
        # adapter reads its ``storage_path`` entries, so this materializer and
        # the Codex relay must project those same resolved files rather than
        # accidentally handing a renderer the earlier, full-frame admission
        # list.  This is transport parity, not a second reference policy.
        reference_assets = self._materialized_provider_reference_assets(asset_plan)
        if inline is not None:
            # Only the read-only facade accepts an in-memory view. Keep its
            # bytes out of all receipts, frozen plans and persistent metadata.
            reference_assets[0].update(file_path=None, inline_content=inline)
        asset_plan["provider_reference_resolution_audit"] = dict(
            request.metadata.get("provider_reference_resolution_audit") or {}
        )
        self._assert_nonhuman_identity_reference_materialized(request, asset_plan)
        size, size_adaptation = self._resolve_provider_size(request, reference_assets)
        canonical_prompt = self._brain_signed_provider_prompt(request)
        if (
            self._requires_brain_signed_provider_prompt(request)
            and not canonical_prompt
            and not self._allows_admitted_non_brain_prompt(request, None)
        ):
            # ScenarioRuntime normally rejects this earlier. Keep the
            # materializer as a second, non-bypassable boundary for every
            # normalized real-image contract; actual Provider execution has
            # an additional unconditional check in ``generate`` below.
            raise ProviderRuntimeError(
                "LLM-first real-image rendering requires an approved canonical Provider prompt from the remote Brain.",
                provider=self.provider_name,
                detail={
                    "failure_code": "remote_creative_brain_prompt_signoff_missing",
                    "fallback": "blocked",
                },
            )
        generation_prompt = self._generation_prompt(request, reference_assets, asset_plan=asset_plan)
        if canonical_prompt:
            self._assert_canonical_prompt_fits_transport(generation_prompt, request=request)
        protected_user_direction = self._provider_user_direction(request)
        image_options = self._provider_image_options(request)
        output_format = str(image_options.get("output_format") or "png").strip().lower()
        if output_format not in {"png", "jpeg", "webp"}:
            output_format = "png"
        background = str(image_options.get("background") or "").strip().lower() or None
        if background not in {"transparent", "opaque", "auto", None}:
            background = None
        moderation = str(image_options.get("moderation") or "").strip().lower() or None
        if moderation not in {"auto", "low", None}:
            moderation = None
        compression = image_options.get("output_compression")
        try:
            compression = int(compression) if compression is not None else None
        except (TypeError, ValueError):
            compression = None
        return ProviderPromptMaterialization(
            generation_prompt=generation_prompt,
            prompt_sha256=hashlib.sha256(generation_prompt.encode("utf-8")).hexdigest(),
            size=size,
            quality=self._quality_for_request(request),
            output_format=output_format,
            reference_assets=reference_assets,
            asset_plan=asset_plan,
            protected_user_direction=protected_user_direction,
            prompt_audit=self._provider_prompt_audit(
                generation_prompt,
                protected_user_direction,
                prompt_source="remote_brain_canonical" if canonical_prompt else "legacy_local_materializer",
                user_direction_integrity=self._brain_user_direction_integrity(request),
            ),
            input_fidelity=self._input_fidelity_for_asset_plan(asset_plan),
            prompt_source="remote_brain_canonical" if canonical_prompt else "legacy_local_materializer",
            size_adaptation=size_adaptation,
            background=background,
            moderation=moderation,
            output_compression=compression,
        )

    @staticmethod
    def _provider_image_options(request: GenerationRequest) -> dict[str, Any]:
        """Read the frozen typed output options before mutable request metadata."""

        plan_metadata = getattr(getattr(request, "generation_plan", None), "metadata", None)
        if isinstance(plan_metadata, dict) and isinstance(plan_metadata.get("provider_image_options"), dict):
            return dict(plan_metadata["provider_image_options"])
        request_metadata = getattr(request, "metadata", None)
        if isinstance(request_metadata, dict) and isinstance(request_metadata.get("provider_image_options"), dict):
            return dict(request_metadata["provider_image_options"])
        return {}

    def _input_fidelity_for_asset_plan(self, asset_plan: dict[str, Any]) -> str | None:
        input_plan = asset_plan.get("provider_input_plan") if isinstance(asset_plan, dict) else {}
        truth_layers = input_plan.get("reference_truth_layers") if isinstance(input_plan, dict) else []
        for item in truth_layers if isinstance(truth_layers, list) else []:
            if not isinstance(item, dict):
                continue
            if str(item.get("truth_layer") or "") in {
                "portrait_identity_truth",
                "product_identity_truth",
                "nonhuman_subject_identity_truth",
            }:
                return "high"
        return None

    def _input_fidelity_is_required(self, asset_plan: dict[str, Any]) -> bool:
        input_plan = asset_plan.get("provider_input_plan") if isinstance(asset_plan, dict) else {}
        truth_layers = input_plan.get("reference_truth_layers") if isinstance(input_plan, dict) else []
        return any(
            isinstance(item, dict) and str(item.get("truth_layer") or "") == "nonhuman_subject_identity_truth"
            for item in (truth_layers if isinstance(truth_layers, list) else [])
        )

    def _assert_nonhuman_identity_reference_materialized(
        self,
        request: GenerationRequest,
        asset_plan: dict[str, Any],
    ) -> None:
        raw_plan = request.metadata.get("capability_activation_plan")
        plan = dict(raw_plan) if isinstance(raw_plan, dict) else {}
        active_ids = self._string_list(plan.get("dependency_order")) if plan else []
        raw_assets = request.metadata.get("uploaded_assets") if isinstance(request.metadata.get("uploaded_assets"), list) else []
        raw_requires_native_reference = any(
            self._is_nonhuman_truth_reference(
                item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            )
            for item in raw_assets
        )
        requires_native_reference = "nonhuman_subject_identity" in active_ids or raw_requires_native_reference
        if not requires_native_reference:
            return
        if self._input_fidelity_is_required(asset_plan):
            return
        from app.providers.base import ProviderCapabilityMismatchError

        raise ProviderCapabilityMismatchError(
            "Non-human subject identity requires a readable typed reference image and cannot fall back to text-only conditioning.",
            provider=self.provider_name,
            detail={
                "capability_id": "nonhuman_subject_identity",
                "required_asset_role": "nonhuman_identity_reference",
                "fallback": "blocked",
            },
        )

    def _app_provider(self, provider_name: str):
        if provider_name != "openai_gpt_image":
            raise ValueError(f"V3 production rendering requires GPT Image 2, not {provider_name}.")
        from app.providers.openai_image import OpenAIGPTImageProvider

        return OpenAIGPTImageProvider(model="gpt-image-2")

    def _select_provider(self, reference_assets: list[dict[str, Any]]) -> str:
        from app.config import settings

        self._import_v1_v2_provider_config(settings)
        if settings.openai_api_key:
            return "openai_gpt_image"
        from render_bridge_primary import PrimarySettings
        primary_settings = PrimarySettings.from_env(product="v3")
        if primary_settings.enabled or (primary_settings.state_dir / "primary.sqlite3").exists():
            # Configuration is checked only if a proven non-admission selects
            # the legacy route. Bridge generation does not require an API key.
            return "openai_gpt_image"
        raise ValueError(
            "GPT Image 2 is the sole production renderer for V3 and its OpenAI-compatible "
            "API is not configured. Configure OPENAI_API_KEY/OPENAI_BASE_URL or the shared "
            "Lab OpenAI-compatible settings before starting real V3 generation."
        )

    def _import_v1_v2_provider_config(self, settings) -> None:
        if not settings.openai_api_key and getattr(settings, "lab_openai_api_key", None):
            settings.openai_api_key = settings.lab_openai_api_key
        if not settings.openai_base_url and getattr(settings, "lab_openai_base_url", None):
            settings.openai_base_url = settings.lab_openai_base_url

    def _reference_assets(self, request: GenerationRequest, *, bridge_transport=False) -> list[dict[str, Any]]:
        plan = plan_from_metadata(self._generation_request_metadata(request), job_id=str(request.metadata.get("job_id") or "") or None)
        bridge_transport = bridge_transport or bool(getattr(self, "_bridge_transport", False)) or (
            request.metadata.get("render_bridge_primary_no_image_sha") is True
        )
        if plan is not None:
            bridge_transport = bridge_transport or plan.as_dict().get("schema_version") == NO_IMAGE_SHA_REFERENCE_PLAN_SCHEMA
            sources = plan.references(verify_bytes=not bridge_transport)
            mode = plan.as_dict()["project_mode"]
            if mode == "ecommerce":
                sources = self._reference_input_scope(request, sources)
            exact, seen = [], set()
            for source in sources:
                ok, reason = self._reference_technical_admission(Path(source["file_path"]))
                if not ok:
                    raise ReferenceInputAdmissionError("A frozen reference is not usable.", provider=self.provider_name,
                        detail={"reference_input_failure_code":"reference_input_unsupported", "reason":reason})
                # Approved Professional views have distinct provenance even when
                # test/source bytes coincide; Standard deduplicates identical bytes.
                key = source["asset_id"] if bridge_transport or mode != "standard" else source["content_sha256"]
                if key not in seen:
                    exact.append(source); seen.add(key)
            limit = self._reference_capacity_limit(request, exact)
            if limit is not None and len(exact) > limit:
                raise ReferenceInputAdmissionError("Frozen reference plan exceeds provider capacity.", provider=self.provider_name,
                    detail={"reference_input_failure_code":"reference_input_plan_over_capacity", "reference_count":len(exact), "maximum_reference_images":limit})
            return exact
        raw_assets = request.metadata.get("uploaded_assets")
        if not isinstance(raw_assets, list):
            raw_assets = request.generation_plan.metadata.get("uploaded_assets", [])
        raw_project_refs = request.metadata.get("reference_assets")
        if not isinstance(raw_project_refs, list):
            raw_project_refs = request.generation_plan.metadata.get("reference_assets", [])
        combined_assets = [
            *(raw_project_refs if isinstance(raw_project_refs, list) else []),
            *(raw_assets if isinstance(raw_assets, list) else []),
        ]
        # Professional serial anchor stages carry an explicit, server-owned
        # ordered chain.  The generic adaptive selector may intentionally
        # reduce identity sources for ordinary jobs, but it must not trim a
        # frozen root/winner chain before the bounded 2/3/5 derivative policy
        # is materialized.
        if request.metadata.get("professional_identity_reference_strategy") == "serial_anchor_pack_root_reuse_v1":
            combined_assets = [
                item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
                for item in combined_assets
            ]
        elif self._has_doc263_ecommerce_contract(request):
            # Doc263 admission owns the complete canonical product pool.  The
            # physical projection must be frozen before generic adaptive
            # ranking can omit any non-required source.
            combined_assets = self._reference_input_scope(request, combined_assets)
            combined_assets = self._apply_adaptive_reference_selection(request, combined_assets)
        else:
            combined_assets = self._apply_adaptive_reference_selection(request, combined_assets)
        # Specialized routes may separate server-owned evidence from the
        # physical renderer inputs before this base method resolves files and
        # enforces the route's reference cap.  The default preserves the
        # historical provider behavior.
        if not self._has_doc263_ecommerce_contract(request):
            combined_assets = self._reference_input_scope(request, combined_assets)
        assets: list[dict[str, Any]] = []
        seen_evidence: dict[tuple[str, str], int] = {}
        resolution_audit: dict[str, Any] = {
            "retained": [],
            "suppressed": [],
            "unresolved": [],
            "required_unavailable": [],
        }
        for item in combined_assets:
            data = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            path = data.get("file_path")
            metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            provider_input_required = bool(data.get("provider_input_required") or metadata.get("provider_input_required"))
            # UploadedAssetInfo carries a compatibility default of
            # ``source_type=uploaded`` at the top level.  Prefer the
            # adapter's explicit metadata marker when present so a reviewed
            # generated winner is not misclassified as a second uploaded root
            # and incorrectly reduced to the root-anchor derivative policy.
            source_type = str(metadata.get("source_type") or data.get("source_type") or "")
            source_id = str(
                data.get("output_id")
                or data.get("asset_id")
                or data.get("asset_ref_id")
                or data.get("reference_id")
                or ""
            )
            is_selected_generated = source_type in {"selected_output", "generated_selected"}
            requires_canonical_binding = bool(
                is_selected_generated
                and (
                    request.metadata.get("project_id")
                    or provider_input_required
                    or metadata.get("selected_project_anchor")
                )
            )
            selected_file_is_materialized = False
            if path:
                try:
                    selected_file_is_materialized = Path(str(path)).is_file()
                except TypeError:
                    selected_file_is_materialized = False
            has_canonical_binding = bool(
                data.get("output_id")
                and path
                and (metadata.get("canonical_output_binding") or data.get("source_integrity_id") or metadata.get("source_integrity_id"))
                and selected_file_is_materialized
            )
            if requires_canonical_binding and not has_canonical_binding:
                resolution_audit["unresolved"].append(
                    {
                        "source_id": source_id,
                        "reason": "selected_generated_output_not_materialized"
                        if path and not selected_file_is_materialized
                        else "selected_generated_output_not_canonical",
                    }
                )
                if provider_input_required:
                    resolution_audit["required_unavailable"].append(
                        {"source_id": source_id, "reason": "selected_generated_output_not_materialized"}
                    )
                continue
            if not path:
                resolution_audit["suppressed"].append({"source_id": source_id, "reason": "missing_file_path"})
                if provider_input_required:
                    resolution_audit["required_unavailable"].append({"source_id": source_id, "reason": "missing_file_path"})
                continue
            try:
                file_path = Path(str(path))
            except TypeError:
                resolution_audit["suppressed"].append({"source_id": source_id, "reason": "invalid_file_path"})
                if provider_input_required:
                    resolution_audit["required_unavailable"].append({"source_id": source_id, "reason": "invalid_file_path"})
                continue
            if not file_path.exists() or not file_path.is_file():
                resolution_audit["suppressed"].append({"source_id": source_id, "reason": "file_not_available"})
                if provider_input_required:
                    resolution_audit["required_unavailable"].append({"source_id": source_id, "reason": "file_not_available"})
                continue
            admitted, admission_reason = self._reference_technical_admission(file_path)
            if not admitted:
                resolution_audit["suppressed"].append({"source_id": source_id, "reason": admission_reason})
                if provider_input_required:
                    resolution_audit["required_unavailable"].append({"source_id": source_id, "reason": admission_reason})
                continue
            resolved_path = str(file_path.resolve())
            role = str(data.get("role") or data.get("use_policy") or "unknown_reference")
            use_policy = str(data.get("use_policy") or "")
            lock_targets = tuple(
                sorted(str(value).strip() for value in data.get("lock_targets", []) if str(value).strip())
            )
            bridge_transport = bool(getattr(self, "_bridge_transport", False)) or (
                request.metadata.get("render_bridge_primary_no_image_sha") is True
            )
            content_fingerprint = None if bridge_transport else self._reference_content_fingerprint(file_path)
            canonical_role = self._reference_evidence_role(role, use_policy)
            stable_source_id = source_id or str(data.get("asset_id") or data.get("output_id") or file_path.stem)
            evidence_key = (
                stable_source_id if bridge_transport else (content_fingerprint or f"path:{resolved_path}"),
                canonical_role,
            )
            if evidence_key in seen_evidence:
                existing = assets[seen_evidence[evidence_key]]
                existing["lock_targets"] = sorted(set(existing.get("lock_targets", [])) | set(lock_targets))
                if not existing.get("use_policy") and use_policy:
                    existing["use_policy"] = use_policy
                if not existing.get("source_type") and source_type:
                    existing["source_type"] = source_type
                existing["provider_input_required"] = bool(
                    existing.get("provider_input_required") or provider_input_required
                )
                metadata = dict(existing.get("metadata") or {})
                duplicate_ids = self._string_list(metadata.get("deduplicated_source_asset_ids"))
                duplicate_ids.append(
                    str(data.get("asset_id") or data.get("source_id") or data.get("output_id") or file_path.stem)
                )
                metadata["deduplicated_source_asset_ids"] = _dedupe(duplicate_ids)
                metadata["doc93_content_role_deduplicated"] = True
                existing["metadata"] = metadata
                resolution_audit["suppressed"].append(
                    {
                        "source_id": source_id,
                        "reason": "duplicate_source_identity" if bridge_transport else "duplicate_source_content",
                        "retained_source_id": existing.get("asset_id"),
                    }
                )
                continue
            seen_evidence[evidence_key] = len(assets)
            assets.append(
                {
                    "asset_id": str(data.get("asset_id") or data.get("source_id") or data.get("output_id") or file_path.stem),
                    "role": role,
                    "source_type": str(data.get("source_type") or (data.get("metadata") or {}).get("source_type") or ""),
                    "asset_ref_id": data.get("asset_ref_id") or data.get("reference_id"),
                    "output_id": data.get("output_id") or metadata.get("output_id"),
                    "filename": data.get("filename") or file_path.name,
                    "mime_type": data.get("mime_type"),
                    "file_path": str(file_path),
                    "uri": data.get("uri"),
                    "strength": data.get("strength"),
                    "use_policy": use_policy,
                    "lock_targets": list(lock_targets),
                    "provider_input_required": provider_input_required,
                    "prompt_only_fallback": bool(data.get("prompt_only_fallback")),
                    "metadata": data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
                }
            )
            resolution_audit["retained"].append(
                {
                    "source_id": source_id or str(data.get("asset_id") or file_path.stem),
                    "output_id": data.get("output_id"),
                }
            )
            if not bridge_transport:
                resolution_audit["retained"][-1]["source_integrity_id"] = (
                    data.get("source_integrity_id") or metadata.get("source_integrity_id") or content_fingerprint
                )
        required_unresolved = [
            entry
            for entry in [*resolution_audit["unresolved"], *resolution_audit["required_unavailable"]]
            if entry.get("source_id")
        ]
        resolution_audit["no_substitution"] = True
        resolution_audit["required_reference_unresolved"] = bool(required_unresolved)
        request.metadata["provider_reference_resolution_audit"] = resolution_audit
        if required_unresolved:
            raise ReferenceInputAdmissionError(
                "A required reference image could not be admitted for provider materialization; no substitute provider input is allowed.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_unsupported",
                    "required_reference_count": len(required_unresolved),
                },
            )
        reference_limit = self._reference_capacity_limit(request, assets)
        if reference_limit is not None and len(assets) > reference_limit:
            # Reference count is a technical admission fact, not creative
            # evidence that V3 may trim.  A required or optional image input
            # must either fit the declared GPT Image 2 contract or stop before
            # any gateway request; otherwise an omitted source could silently
            # change the user-authorized reference truth.
            resolution_audit["capacity_exceeded"] = {
                "reference_count": len(assets),
                "maximum_reference_images": reference_limit,
            }
            request.metadata["provider_reference_resolution_audit"] = resolution_audit
            raise ReferenceInputAdmissionError(
                "The configured image route cannot accept all declared reference images; no reference may be silently omitted.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_capability_mismatch",
                    "reference_count": len(assets),
                    "maximum_reference_images": reference_limit,
                },
            )
        return assets

    def _has_doc263_ecommerce_contract(self, request: GenerationRequest) -> bool:
        metadata = self._generation_request_metadata(request)
        return any(
            metadata.get(key) is not None
            for key in (
                "professional_ecommerce_product_truth_admission",
                "professional_ecommerce_physical_product_projection",
                "professional_ecommerce_physical_product_projections",
            )
        )

    def _doc263_ecommerce_contract(
        self,
        request: GenerationRequest,
    ) -> tuple[ProductTruthAdmission, PhysicalProductReferenceProjection]:
        metadata = self._generation_request_metadata(request)
        if metadata.get("professional_ecommerce_contract_authority") != "v3_product_api":
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth admission is not server-issued.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "product_truth_admission_invalid",
                    "fallback": "blocked",
                },
            )
        try:
            admission = ProductTruthAdmission.from_mapping(
                metadata.get("professional_ecommerce_product_truth_admission")
            )
            raw_projections = metadata.get("professional_ecommerce_physical_product_projections")
            if not isinstance(raw_projections, dict) or any(
                not isinstance(key, str) for key in raw_projections
            ):
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce product truth selection projection receipt is missing.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                        "fallback": "blocked",
                    },
                )
            output_key = str(getattr(request.asset_spec, "priority", 1) or 1)
            raw_projection = raw_projections.get(output_key)
            if raw_projection is None:
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce product truth selection is missing.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                        "fallback": "blocked",
                    },
                )
            projection = PhysicalProductReferenceProjection.from_mapping(raw_projection)
            projection.validate_against(admission)
            authoritative_job_id = str(
                metadata.get("job_id")
                or request.generation_plan.metadata.get("job_id")
                or ""
            ).strip()
            authoritative_project_id = str(metadata.get("project_id") or "").strip()
            authoritative_output_index = int(getattr(request.asset_spec, "priority", 1) or 1)
            if (
                not authoritative_job_id
                or admission.job_id != authoritative_job_id
                or projection.job_id != authoritative_job_id
                or not authoritative_project_id
                or admission.project_id != authoritative_project_id
                or projection.output_index != authoritative_output_index
            ):
                raise ValueError("doc263_ecommerce_binding_mismatch")
            if authoritative_output_index == 1:
                singular = metadata.get("professional_ecommerce_physical_product_projection")
                if (
                    not isinstance(singular, dict)
                    or PhysicalProductReferenceProjection.from_mapping(singular)
                    != projection
                ):
                    raise ValueError("doc263_ecommerce_projection_receipt_mismatch")
        except ReferenceInputAdmissionError:
            raise
        except (TypeError, ValueError, KeyError) as exc:
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth admission or projection is invalid.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "product_truth_admission_invalid",
                    "fallback": "blocked",
                },
            ) from exc
        return admission, projection

    def _reference_input_scope(
        self,
        request: GenerationRequest,
        combined_assets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Return the server-owned physical reference scope for this route."""

        metadata = self._generation_request_metadata(request)
        if not self._has_doc263_ecommerce_contract(request):
            if metadata.get("professional_product_truth_required"):
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce product truth admission is missing.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                )
            return combined_assets
        admission, projection = self._doc263_ecommerce_contract(request)

        plan = metadata.get("template_deliverable_plan")
        if not isinstance(plan, dict) or str(plan.get("scenario_id") or "").strip() != "ecommerce":
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth requires a frozen deliverable plan selection.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                    "fallback": "blocked",
                },
            )
        pool_ids = list(admission.canonical_asset_ids)
        if not pool_ids or len(pool_ids) != len(set(pool_ids)):
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth pool is missing or malformed.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_pool_invalid",
                    "fallback": "blocked",
                },
            )
        deliverables = plan.get("deliverables")
        if not isinstance(deliverables, list):
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth selection is missing.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                    "fallback": "blocked",
                },
            )
        raw_projections = metadata.get("professional_ecommerce_physical_product_projections")
        expected_output_indexes: list[int] = []
        for item in deliverables:
            raw_output_index = item.get("output_index") if isinstance(item, dict) else None
            if (
                not isinstance(raw_output_index, int)
                or isinstance(raw_output_index, bool)
                or raw_output_index <= 0
            ):
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce product truth deliverable receipt is invalid.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "ecommerce_product_truth_selection_invalid",
                        "fallback": "blocked",
                    },
                )
            expected_output_indexes.append(raw_output_index)
        if (
            len(expected_output_indexes) != len(set(expected_output_indexes))
            or not isinstance(raw_projections, dict)
            or set(raw_projections) != {str(index) for index in expected_output_indexes}
        ):
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce physical projection receipt is incomplete.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                    "fallback": "blocked",
                },
            )
        for expected_output_index in expected_output_indexes:
            try:
                mapped_projection = PhysicalProductReferenceProjection.from_mapping(
                    raw_projections[str(expected_output_index)]
                )
                mapped_projection.validate_against(admission)
            except (TypeError, ValueError, KeyError) as exc:
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce physical projection receipt is invalid.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                ) from exc
            if (
                mapped_projection.job_id != admission.job_id
                or mapped_projection.output_index != expected_output_index
            ):
                raise ReferenceInputAdmissionError(
                    "Professional E-Commerce physical projection receipt is mismatched.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                )
        try:
            output_index = int(getattr(request.asset_spec, "priority", 1) or 1)
        except (TypeError, ValueError):
            output_index = 0
        deliverable = next(
            (
                item
                for item in deliverables
                if isinstance(item, dict) and item.get("output_index") == output_index
            ),
            None,
        )
        deliverable_metadata = (
            deliverable.get("metadata")
            if isinstance(deliverable, dict) and isinstance(deliverable.get("metadata"), dict)
            else None
        )
        if deliverable_metadata is None:
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth selection is missing.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_missing",
                    "fallback": "blocked",
                },
            )
        id_fields = ("product_truth_pool_asset_ids", "selected_product_truth_asset_ids", "admitted_product_truth_asset_ids")
        if any(not isinstance(deliverable_metadata.get(key), list) or not deliverable_metadata[key] or any(not isinstance(item, str) or not item.strip() for item in deliverable_metadata[key]) for key in id_fields):
            raise ReferenceInputAdmissionError("Professional E-Commerce product truth selection is invalid.", provider=self.provider_name, detail={"reference_input_failure_code": "ecommerce_product_truth_selection_invalid", "fallback": "blocked"})
        declared_pool, selected_from_plan, admitted = ([item.strip() for item in deliverable_metadata[key]] for key in id_fields)
        selection_source = str(
            deliverable_metadata.get("product_truth_selection_source") or ""
        ).strip()
        selection_role = str(
            deliverable_metadata.get("product_truth_selection_role") or ""
        ).strip()
        raw_max_product_refs = deliverable_metadata.get(
            "max_product_truth_source_refs_per_output"
        )
        max_product_refs = ecommerce_product_truth_reference_budget(raw_max_product_refs)
        semantic_issues = ecommerce_product_truth_selection_contract_issues(
            [
                {
                    "output_index": 1,
                    "product_truth_selection_role": selection_role,
                    "selected_product_truth_asset_ids": selected_from_plan,
                }
            ],
            expected_count=1,
            allowed_asset_ids=set(pool_ids),
            max_source_refs=raw_max_product_refs,
        )
        if semantic_issues:
            issue_to_provider_code = {
                "selection_duplicate": "ecommerce_product_truth_selection_duplicate",
                "selection_unknown_asset": "ecommerce_product_truth_selection_unknown_asset",
                "selection_capacity_exceeded": "ecommerce_product_truth_selection_capacity_exceeded",
                "selection_capacity_contract_missing": "ecommerce_product_truth_selection_capacity_contract_missing",
                "selection_invalid": "ecommerce_product_truth_selection_invalid",
                "selection_missing_or_incomplete": "ecommerce_product_truth_selection_missing_or_incomplete",
            }
            failure_code = next(
                (issue_to_provider_code.get(issue) for issue in semantic_issues if issue in issue_to_provider_code),
                "ecommerce_product_truth_selection_invalid",
            )
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth selection is invalid.",
                provider=self.provider_name,
                detail={"reference_input_failure_code": failure_code, "fallback": "blocked"},
            )
        if (
            declared_pool != pool_ids
            or not selected_from_plan
            or len(selected_from_plan) != len(set(selected_from_plan))
            or admitted != selected_from_plan
            or selection_source
            != "remote_brain_image_set_plan.evidence_dimensions_by_output"
            or max_product_refs is None
        ):
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth selection is invalid.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_invalid",
                    "fallback": "blocked",
                },
            )
        selected = list(projection.selected_product_asset_ids)
        if (
            selected != selected_from_plan
            or projection.output_index != output_index
            or projection.cap_reservation != max_product_refs
        ):
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce physical product projection does not match the Brain plan.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_projection_drift",
                    "fallback": "blocked",
                },
            )

        def product_reference_claim(data: dict[str, Any]) -> tuple[bool, str, str]:
            metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            scopes = [metadata]
            asset_metadata = metadata.get("asset_metadata")
            if isinstance(asset_metadata, dict):
                scopes.append(asset_metadata)
                candidate_metadata = asset_metadata.get("candidate_metadata")
                if isinstance(candidate_metadata, dict):
                    scopes.append(candidate_metadata)
            candidate_metadata = metadata.get("candidate_metadata")
            if isinstance(candidate_metadata, dict):
                scopes.append(candidate_metadata)
            role_claims = [
                str(value or "").strip().lower()
                for value in [data.get("role"), *(scope.get("role") for scope in scopes)]
                if str(value or "").strip()
            ]
            channel_claims = [
                str(value or "").strip().lower()
                for scope in scopes
                for value in (
                    scope.get("codex_native_reference_channel"),
                    scope.get("reference_truth_channel"),
                )
                if str(value or "").strip()
            ]
            role = str(data.get("role") or "").strip().lower()
            channel = str(metadata.get("codex_native_reference_channel") or "").strip().lower()
            is_product = "product_reference" in role_claims or "product_truth" in channel_claims
            if is_product and (
                role != "product_reference"
                or any(claim != "product_reference" for claim in role_claims)
                or not channel_claims
                or any(claim != "product_truth" for claim in channel_claims)
            ):
                raise ReferenceInputAdmissionError(
                    "A canonical Professional E-Commerce product reference has a conflicting claim.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                )
            return is_product, role, channel

        actual_product_ids = []
        for item in combined_assets:
            data = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            is_product, _role, _channel = product_reference_claim(data)
            if is_product:
                asset_id = str(data.get("asset_id") or data.get("source_id") or "").strip()
                if asset_id:
                    actual_product_ids.append(asset_id)
        if actual_product_ids != pool_ids or len(actual_product_ids) != len(set(actual_product_ids)):
            failure_code = (
                "reference_projection_drift"
                if projection.projection_state == "legacy_drift_recovery"
                else "product_truth_admission_invalid"
            )
            raise ReferenceInputAdmissionError(
                "Professional E-Commerce product truth admission does not match current canonical references.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": failure_code,
                    "fallback": "blocked",
                },
            )
        if not set(actual_product_ids).intersection(selected):
            raise ReferenceInputAdmissionError(
                "Selected Professional E-Commerce product truth is unavailable.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "ecommerce_product_truth_selection_unavailable",
                    "fallback": "blocked",
                },
            )

        source_by_id = {item.asset_id: item for item in admission.sources}
        for item in combined_assets:
            data = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            item_metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            is_product, role, channel = product_reference_claim(data)
            if not is_product:
                continue
            asset_id = str(data.get("asset_id") or data.get("source_id") or "").strip()
            source = source_by_id.get(asset_id)
            path = Path(str(data.get("file_path") or ""))
            if (
                source is None
                or role != "product_reference"
                or channel != "product_truth"
                or not path.is_file()
            ):
                raise ReferenceInputAdmissionError(
                    "A canonical Professional E-Commerce product reference is unavailable.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                )
            no_image_sha = metadata.get("render_bridge_primary_no_image_sha") is True
            if not no_image_sha and self._reference_content_fingerprint(path) != getattr(source, "content_sha256", None):
                raise ReferenceInputAdmissionError(
                    "A canonical Professional E-Commerce product reference changed after admission.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "product_truth_admission_invalid",
                        "fallback": "blocked",
                    },
                )
        suppressed = [asset_id for asset_id in pool_ids if asset_id not in selected]
        scoped: list[dict[str, Any]] = []
        for item in combined_assets:
            data = item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})
            item_metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            is_product, _role, _channel = product_reference_claim(data)
            if is_product:
                asset_id = str(data.get("asset_id") or data.get("source_id") or "").strip()
                if asset_id not in selected:
                    continue
                data["provider_input_required"] = True
                data["metadata"] = {
                    **item_metadata,
                    "provider_input_required": True,
                    "doc263_physical_product_reference_required": True,
                }
            scoped.append(data)
        request.metadata["professional_ecommerce_product_truth_projection"] = {
            "output_index": output_index,
            "selected_product_truth_asset_ids": list(selected),
            "suppressed_product_truth_asset_ids": suppressed,
        }
        return scoped

    def _reference_capacity_limit(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
    ) -> int | None:
        """Return the route-specific input limit without changing the base cap."""

        return self.configured_reference_image_capacity()

    @staticmethod
    def _reference_technical_admission(file_path: Path) -> tuple[bool, str]:
        """Verify that a file is real image media without judging its content.

        The upstream remains the only authority for content-policy eligibility.
        This local check guards against corrupt bytes, zero-size images, and
        file-name/MIME spoofing before a required reference could silently
        disappear from an image-edit request.
        """

        try:
            if file_path.stat().st_size <= 0:
                return False, "empty_reference_file"
            from PIL import Image

            with Image.open(file_path) as image:
                image.verify()
            with Image.open(file_path) as image:
                width, height = image.size
            if width <= 0 or height <= 0:
                return False, "invalid_reference_dimensions"
        except (OSError, ValueError, SyntaxError):
            return False, "unreadable_reference_image"
        return True, "admitted"

    def _apply_adaptive_reference_selection(
        self,
        request: GenerationRequest,
        combined_assets: list[Any],
    ) -> list[dict[str, Any]]:
        cluster = self._visual_cluster(request)
        plan = cluster.get("adaptive_reference_selection_plan") if isinstance(cluster, dict) else None
        package = cluster.get("subject_continuity_asset_package") if isinstance(cluster, dict) else None
        if not isinstance(plan, dict) or not plan.get("applies") or not isinstance(package, dict):
            return [item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {}) for item in combined_assets]

        evidence_items = package.get("evidence") if isinstance(package.get("evidence"), list) else []
        evidence_by_alias: dict[str, dict[str, Any]] = {}
        for evidence in evidence_items:
            if not isinstance(evidence, dict):
                continue
            for value in (evidence.get("source_id"), evidence.get("asset_id"), evidence.get("output_id")):
                if value:
                    evidence_by_alias[str(value)] = evidence

        role_recipe = self._mode_role_recipe(request)
        runtime_direction = " ".join(
            value
            for value in (
                self._provider_user_direction(request),
                str(role_recipe.get("angle_rule") or ""),
                str(role_recipe.get("camera_distance") or ""),
                str(role_recipe.get("crop_rule") or ""),
                str(role_recipe.get("shot_family") or ""),
            )
            if value
        )

        runtime_view = infer_target_view(runtime_direction)
        runtime_framing = infer_target_framing(runtime_direction)
        if runtime_view == "unknown":
            runtime_view = str(plan.get("target_view") or "unknown")
        if runtime_framing == "unknown":
            runtime_framing = str(plan.get("target_framing") or "unknown")

        requested_order = [str(value) for value in plan.get("ordered_source_ids", []) if value]
        requested_rank = {source_id: index for index, source_id in enumerate(requested_order)}
        excluded = {str(value) for value in plan.get("excluded_source_ids", []) if value}
        try:
            max_identity_sources = max(1, min(int(plan.get("max_identity_sources") or 3), 6))
        except (TypeError, ValueError):
            max_identity_sources = 3
        prepared: list[tuple[dict[str, Any], dict[str, Any] | None, str, bool]] = []
        for raw in combined_assets:
            data = raw.model_dump(mode="json") if hasattr(raw, "model_dump") else dict(raw or {})
            raw_metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
            provider_input_required = bool(data.get("provider_input_required") or raw_metadata.get("provider_input_required"))
            aliases = [
                str(value)
                for value in (
                    data.get("source_id"),
                    data.get("asset_id"),
                    data.get("asset_ref_id"),
                    data.get("reference_id"),
                    data.get("output_id"),
                    data.get("created_from_output_id"),
                )
                if value
            ]
            evidence = next((evidence_by_alias[value] for value in aliases if value in evidence_by_alias), None)
            source_id = str(evidence.get("source_id") or aliases[0]) if evidence else (aliases[0] if aliases else "")
            if evidence and source_id in excluded and source_id not in requested_rank and not provider_input_required:
                continue
            metadata = dict(data.get("metadata") or {})
            if evidence:
                metadata.update(
                    {
                        "doc97_subject_continuity": True,
                        "subject_continuity_source_id": source_id,
                        "subject_continuity_authority": evidence.get("authority"),
                        "subject_continuity_view_hint": evidence.get("view_hint"),
                        "subject_continuity_framing_hint": evidence.get("framing_hint"),
                        "subject_continuity_trust_score": evidence.get("trust_score"),
                    }
                )
            data["metadata"] = metadata
            prepared.append((data, evidence, source_id, provider_input_required))

        # Provider-required references are hard input contracts.  Adaptive
        # reference selection may rank identity support for ordinary jobs, but
        # it must never silently drop a required image before the provider
        # capacity gate sees the complete declared set.  If the route cannot
        # carry every required source, _reference_assets fails closed with a
        # capability mismatch instead of letting one source disappear.
        required_entries = [item for item in prepared if item[3]]
        identity_entries = [item for item in prepared if item[1] is not None and not item[3]]
        other_entries = [item for item in prepared if item[1] is None and not item[3]]
        identity_entries.sort(
            key=lambda item: self._adaptive_reference_sort_key(
                item[1] or {},
                source_id=item[2],
                requested_rank=requested_rank,
                target_view=runtime_view,
                target_framing=runtime_framing,
            )
        )
        identity_entries = identity_entries[:max_identity_sources]
        applied_ids = [item[2] for item in [*required_entries, *identity_entries] if item[2]]
        ordered_assets = [item[0] for item in [*required_entries, *identity_entries, *other_entries]]
        for data in ordered_assets:
            metadata = dict(data.get("metadata") or {})
            metadata["doc97_adaptive_reference_selection"] = {
                "requested_source_ids": requested_order,
                "applied_source_ids": applied_ids,
                "target_view": runtime_view,
                "target_framing": runtime_framing,
                "max_identity_sources": max_identity_sources,
            }
            data["metadata"] = metadata
        return ordered_assets

    def _adaptive_reference_sort_key(
        self,
        evidence: dict[str, Any],
        *,
        source_id: str,
        requested_rank: dict[str, int],
        target_view: str,
        target_framing: str,
    ) -> tuple[int, int, int, int, float]:
        authority = str(evidence.get("authority") or "")
        authority_rank = {
            "user_selected_master": 0,
            "uploaded_root_truth": 1,
            "reviewed_generated_support": 2,
            "unreviewed_generated_support": 3,
        }.get(authority, 4)
        view_hint = str(evidence.get("view_hint") or "unknown")
        framing_hint = str(evidence.get("framing_hint") or "unknown")
        view_rank = 0 if _doc97_view_matches(view_hint, target_view) else 1 if view_hint == "unknown" else 2
        framing_rank = 0 if target_framing == "unknown" or framing_hint == target_framing else 1
        return (
            authority_rank,
            view_rank,
            framing_rank,
            requested_rank.get(source_id, len(requested_rank) + 1),
            -_doc97_score(evidence.get("trust_score")),
        )

    def _reference_evidence_role(self, role: str, use_policy: str) -> str:
        value = f"{role} {use_policy}".lower()
        if role.strip().lower() == "body_proportion_reference":
            return "body_proportion_reference"
        if "nonhuman_identity_reference" in value or "nonhuman_subject_identity" in value:
            return "nonhuman_subject_identity"
        if any(term in value for term in ("face", "portrait", "identity", "person", "character")):
            return "portrait_identity"
        if any(term in value for term in ("product", "packaging", "sku")):
            return "product_identity"
        if any(term in value for term in ("appearance", "wardrobe", "garment", "outfit", "clothing")):
            return "structured_appearance"
        if any(term in value for term in ("scene", "background")):
            return "scene"
        if any(term in value for term in ("style", "mood", "lighting", "color", "composition")):
            return "visual_direction"
        return value.strip() or "generic_reference"

    def _reference_content_fingerprint(self, file_path: Path) -> str:
        try:
            digest = hashlib.sha256()
            with file_path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        except OSError:
            return ""

    def _standard_direct_asset_plan(self, request, references: list[dict], plan) -> dict:
        # One physical representation per declared source. Do not even construct
        # product/portrait crops for Standard Jobs; no downstream trimming.
        truth = self._reference_truth_package(request, references,
            allow_product_language=self._product_language_allowed(request,references),
            human_photo_context=bool(self._human_photorealism_guidance(request)))
        assets=[]
        for index, source in enumerate(references):
            entry=dict(truth.get("sources",{}).get(source["asset_id"],{}))
            layers=list(entry.get("truth_layers") or [])
            if source.get("reference_channel") == "continuity":
                layers=[]  # Continuity is not a new uploaded-identity certification.
            policy=self._reference_channel_policy_for_asset(request,source)
            assets.append({"asset_id":source["asset_id"],"source_asset_id":source["asset_id"],
                "role":_v1_reference_role(source.get("role")),"source_type":source.get("source_type"),
                "priority":100-index,"provider_input_mode":"reference_image","storage_path":source["file_path"],
                "filename":source.get("filename") or Path(source["file_path"]).name,"mime_type":source.get("mime_type"),
                "provider_input_required":True,"provider_reference_derivative":False,"selected_representation":"original_full_frame",
                "prompt_constraints":self._string_list(policy.get("provider_prompt_rules")),
                "negative_constraints":[],"truth_layers":layers,"reference_truth_layer":next((v for v in layers if v != "style_context_truth"), layers[0] if layers else None),
                "provider_reference_bytes":Path(source["file_path"]).stat().st_size})
        return {"asset_mode":"advanced","assets":assets,
            "provider_requirements":{"needs_image_reference":bool(assets),"needs_image_edit":False},
            "provider_input_plan":{"operation":"image_edit_with_reference_images" if assets else "generate",
                "reference_image_asset_ids":[a["asset_id"] for a in assets],"reference_image_count":len(assets),
                "original_reference_asset_ids":[a["asset_id"] for a in assets],
                "requires_image_reference":bool(assets),"reference_truth_package":truth,
                "reference_truth_layers":[{"asset_id":a["asset_id"],"source_asset_id":a["source_asset_id"],
                    "truth_layer":a["reference_truth_layer"],"truth_layers":a["truth_layers"],"provider_reference_derivative":False} for a in assets]}}

    def _bind_reference_materialization_receipt(self, request, asset_plan: dict, *, bridge_transport=False,
                                                read_only=False) -> bytes | None:
        plan=plan_from_metadata(self._generation_request_metadata(request), job_id=str(request.metadata.get("job_id") or "") or None)
        if plan is None:
            return
        logical=plan.as_dict()
        bridge_transport = bridge_transport or logical.get("schema_version") == NO_IMAGE_SHA_REFERENCE_PLAN_SCHEMA
        sources=plan.references(verify_bytes=not bridge_transport)
        allowed={s["asset_id"]:s for s in sources}
        physical=[a for a in asset_plan.get("assets",[]) if a.get("provider_input_mode")=="reference_image"]
        limit=self._reference_capacity_limit(request, sources)
        if limit is not None and len(physical)>limit:
            raise ReferenceInputAdmissionError("Frozen reference plan exceeds provider capacity.",provider=self.provider_name,
                detail={"reference_input_failure_code":"reference_input_plan_over_capacity","reference_count":len(physical),"maximum_reference_images":limit})
        records=[]
        for item in physical:
            source_id=str(item.get("source_asset_id") or item.get("asset_id") or "")
            if source_id not in allowed:
                raise ValueError("reference_input_plan_unbound_source")
            content_hash = None if bridge_transport else hashlib.sha256(Path(item["storage_path"]).read_bytes()).hexdigest()
            if logical["project_mode"]=="standard" and (
                    item.get("provider_reference_derivative")
                    or (not bridge_transport and content_hash!=allowed[source_id]["content_sha256"])):
                raise ValueError("reference_input_plan_unapproved_representation")
            record = {"source_asset_id":source_id,"asset_id":item["asset_id"],
                "selected_representation":item.get("derivative_kind") or "original_full_frame",
                "derived":item.get("provider_reference_derivative") is True,"required":True}
            if not bridge_transport:
                record["content_sha256"] = content_hash
            records.append(record)
        if logical["project_mode"] == "standard":
            if bridge_transport:
                expected = list(dict.fromkeys(source["asset_id"] for source in sources))
                actual = [record["source_asset_id"] for record in records]
            else:
                seen_hashes = set()
                expected = []
                for source in sources:
                    if source["content_sha256"] not in seen_hashes:
                        expected.append((source["asset_id"], source["content_sha256"]))
                        seen_hashes.add(source["content_sha256"])
                actual = [(record["source_asset_id"], record["content_sha256"]) for record in records]
            if actual != expected or (not bridge_transport and len(records) != logical["physical_provider_reference_count"]):
                raise ValueError("reference_input_plan_physical_count_mismatch")
        anchor=logical.get("continuity_anchor")
        if anchor and anchor["reference"]["asset_id"] not in {r["source_asset_id"] for r in records}:
            raise ValueError("reference_input_plan_anchor_missing")
        # Validate the unchanged ordered inputs above, before constructing any
        # transport evidence. Never accept a caller-provided alternate file.
        inline = None
        generation_md = getattr(getattr(request, "generation_plan", None), "metadata", None)
        if use_appearance_views(logical, generation_md):
            kind = representation(logical)
            views = appearance_views(logical, regions=planned_regions(generation_md), read_only=read_only)
            if views is not None:
                item, = physical
                record, = records
                if isinstance(views, bytes):
                    inline = views
                    item["provider_reference_bytes"] = len(views)
                else:
                    item.update(storage_path=str(views), filename=views.name, provider_reference_bytes=views.stat().st_size)
                item.update(mime_type="image/png", provider_reference_derivative=True,
                            derivative_kind=kind, selected_representation=kind)
                record.update(selected_representation=kind, derived=True)
                if not bridge_transport:
                    record["content_sha256"] = (hashlib.sha256(inline).hexdigest() if inline is not None
                                                else self._reference_content_fingerprint(views))
                layer, = asset_plan["provider_input_plan"]["reference_truth_layers"]
                layer.update(provider_reference_derivative=True, derivative_kind=kind)
        receipt={"schema_version":"v3_reference_materialization_receipt_v1","job_id":logical["job_id"],
            "project_id":logical["project_id"],"plan_digest":logical["plan_digest"],**plan.facts(),
            "physical_count_state":"verified","physical_provider_reference_count":len(records),
            "max_physical_provider_reference_count":limit,"derived_evidence_count":sum(r["derived"] for r in records),
            "suppressed_reference_count":len(allowed.keys()-{r["source_asset_id"] for r in records}),
            "representations":records}
        receipt["receipt_digest"]=reference_plan_digest(receipt)
        asset_plan["reference_input_plan_receipt"]=receipt
        request.metadata["reference_input_plan_receipt"]=receipt
        return inline

    def _asset_plan(self, request: GenerationRequest, reference_assets: list[dict[str, Any]]) -> dict[str, Any]:
        scoped_plan = plan_from_metadata(self._generation_request_metadata(request))
        if scoped_plan is not None and scoped_plan.as_dict()["project_mode"] == "standard":
            return self._standard_direct_asset_plan(request, reference_assets, scoped_plan)
        if (scoped_plan is not None and scoped_plan.as_dict()["project_mode"] == "ecommerce"
                and reference_assets and not self._has_doc269_ecommerce_physical_plan(request)):
            raise ValueError("reference_input_plan_ecommerce_physical_plan_missing")
        allow_product_language = self._product_language_allowed(request, reference_assets)
        human_guidance = self._human_photorealism_guidance(request)
        human_photo_context = bool(human_guidance) or self._looks_like_human_photo_request(request)
        truth_package = self._reference_truth_package(
            request,
            reference_assets,
            allow_product_language=allow_product_language,
            human_photo_context=human_photo_context,
        )
        closure = self._strong_reference_closure_package(request)
        adaptive_reference_plan = self._adaptive_reference_selection_plan(request)
        adaptive_reference_audit = next(
            (
                dict((asset.get("metadata") or {}).get("doc97_adaptive_reference_selection") or {})
                for asset in reference_assets
                if isinstance(asset.get("metadata"), dict)
                and isinstance((asset.get("metadata") or {}).get("doc97_adaptive_reference_selection"), dict)
            ),
            {},
        )
        do_not_inherit_rules = self._string_list(human_guidance.get("reference_do_not_inherit_rules"))
        reference_conflict_rules = self._reference_identity_conflict_rules(request, reference_assets)
        closure_provider_ids = set(self._string_list(closure.get("provider_reference_required_ids")))
        closure_prompt_rules = self._string_list(closure.get("provider_prompt_rules"))
        closure_negative_rules = self._string_list(closure.get("negative_prompt_rules"))
        prompt_constraint = (
            "Use this uploaded image as visual evidence for product identity, material, style, or composition."
            if allow_product_language
            else "Use this uploaded image only for the visual channels assigned by the resolved reference policy."
            if human_photo_context
            else "Use this uploaded image as visual evidence for subject style, lighting, composition, or mood."
        )
        assets = []
        suppressed_original_ids: list[str] = []
        reference_sanitization_records: list[dict[str, Any]] = []
        for index, asset in enumerate(reference_assets):
            if scoped_plan is not None and asset.get("reference_channel") == "continuity":
                assets.extend(self._standard_direct_asset_plan(request, [asset], scoped_plan)["assets"])
                continue
            role = str(asset.get("role") or "")
            use_policy = str(asset.get("use_policy") or role)
            truth_entry = dict((truth_package.get("sources") or {}).get(asset["asset_id"]) or {})
            truth_layers = self._string_list(truth_entry.get("truth_layers"))
            reference_policy = self._reference_channel_policy_for_asset(request, asset)
            policy_rules = self._string_list(reference_policy.get("provider_prompt_rules"))
            lock_targets = (
                self._string_list(reference_policy.get("explicit_user_locks"))
                if reference_policy
                else [str(item) for item in asset.get("lock_targets", []) if str(item).strip()]
            )
            if "nonhuman_subject_identity_truth" in truth_layers:
                reference_constraint = self._truth_layer_constraint("nonhuman_subject_identity_truth", asset)
            elif policy_rules:
                reference_constraint = " ".join(policy_rules[:4])
            elif "product" in use_policy:
                reference_constraint = (
                    "Use as a strong product identity reference; preserve shape, material, color, proportions, "
                    "logo/label position, and existing label readability without rewriting, translating, blurring, "
                    "darkening, cropping, or covering the label/logo."
                )
            elif "identity" in use_policy or "face" in role:
                if "portrait_identity_truth" in truth_layers:
                    reference_constraint = (
                        "Use as exact same-person portrait identity truth, not as a whole-image style, lighting, scene, "
                        "or beauty-template anchor. Preserve face outline width, face width/length ratio, temple-cheek-jaw "
                        "contour, cheek fullness, eye spacing and base eye size, eyebrow-eye relationship, nose-mouth "
                        "relationship, mouth scale, lip contour family, jaw/chin direction, age impression, body type, "
                        "and natural skin-tone direction. The prompt may change makeup, wardrobe, hair styling, lighting, "
                        "pose, expression, head angle, camera angle, crop, scene, and mood, but it must not turn the person "
                        "into a narrower, sharper, larger-eyed, smaller-mouthed, or generic scenario-specific beauty model."
                    )
                else:
                    reference_constraint = (
                        "Use as a strong identity anchor; preserve broad face shape, eye shape and spacing, "
                        "nose-mouth relationship, jawline direction, age impression, body type, and broad hair color/length "
                        "while allowing natural expression, pose, head angle, camera angle, crop, small hair styling variation, "
                        "and prompt-owned lighting or scene changes."
                    )
                if do_not_inherit_rules:
                    reference_constraint = f"{reference_constraint} Do not inherit: {'; '.join(do_not_inherit_rules[:4])}."
            elif human_photo_context:
                reference_constraint = (
                    "Use as a same-person portrait identity reference; preserve recognizable facial feature "
                    "relationships, face shape direction, age impression, body type, and skin-tone direction. The written "
                    "prompt controls hair, makeup, wardrobe, scene, lighting, camera, mood, and style unless explicitly locked."
                )
            elif "brand" in use_policy or "logo" in role:
                reference_constraint = "Use as a strong brand asset reference; preserve brand colors, symbol shape, and placement logic."
            else:
                reference_constraint = prompt_constraint
            if lock_targets:
                reference_constraint = f"{reference_constraint} Lock: {', '.join(lock_targets[:5])}."
            if closure_prompt_rules and (asset["asset_id"] in closure_provider_ids or not closure_provider_ids):
                reference_constraint = f"{reference_constraint} Selected-reference closure: {'; '.join(closure_prompt_rules[:4])}."
            if reference_conflict_rules and human_photo_context and "product" not in use_policy and "brand" not in use_policy:
                reference_constraint = f"{reference_constraint} Prompt conflict rule: {'; '.join(reference_conflict_rules[:4])}."
            portrait_identity_derivative_kinds = self._portrait_identity_derivative_kinds(request, asset)
            derivatives = self._reference_truth_derivatives(
                asset,
                truth_layers,
                reference_policy=reference_policy,
                portrait_identity_derivative_kinds=portrait_identity_derivative_kinds,
            )
            for derivative in derivatives:
                assets.append(
                    {
                        "asset_id": f"{asset['asset_id']}::{derivative['derivative_kind']}",
                        "source_asset_id": asset["asset_id"],
                        "role": self._truth_layer_provider_role(derivative.get("truth_layer"), asset.get("role")),
                        "priority": self._truth_layer_priority(derivative.get("truth_layer"), asset, index)
                        + (
                            8
                            if derivative.get("derivative_kind")
                            in {
                                "portrait_identity_crop",
                                "portrait_identity_stage_flexible_feature_crop",
                            }
                            else 0
                        ),
                        "provider_input_mode": "reference_image",
                        "storage_path": derivative["path"],
                        "filename": derivative.get("path_name") or asset.get("filename"),
                        "mime_type": "image/jpeg",
                        "prompt_constraints": [
                            constraint
                            for constraint in [
                                self._truth_derivative_constraint(derivative, asset)
                            ]
                            if constraint
                        ],
                        "negative_constraints": closure_negative_rules[:8],
                        "strength": asset.get("strength"),
                        "use_policy": asset.get("use_policy"),
                        "reference_truth_layer": derivative.get("truth_layer"),
                        "truth_layers": truth_layers,
                        "provider_reference_derivative": True,
                        "derivative_kind": derivative.get("derivative_kind"),
                        "body_view_kind": derivative.get("body_view_kind"),
                        "body_reference_policy": derivative.get("body_reference_policy"),
                        "forbidden_inheritance_channels": derivative.get("forbidden_inheritance_channels") or [],
                        "fallback_to_original": bool(derivative.get("fallback_to_original")),
                        "identity_color_neutralized": bool(derivative.get("identity_color_neutralized")),
                        "identity_color_retention": derivative.get("identity_color_retention"),
                        "identity_outer_color_retention": derivative.get("identity_outer_color_retention"),
                        "identity_channel_isolation_applied": bool(
                            derivative.get("identity_channel_isolation_applied")
                        ),
                        "identity_channel_isolation_profile": derivative.get(
                            "identity_channel_isolation_profile"
                        ),
                        "identity_face_localization_applied": bool(
                            derivative.get("identity_face_localization_applied")
                        ),
                        "identity_face_localization_status": derivative.get(
                            "identity_face_localization_status"
                        ),
                        "identity_nonidentity_pixel_suppression_profile": derivative.get(
                            "identity_nonidentity_pixel_suppression_profile"
                        ),
                        "identity_prompt_owned_channels": derivative.get("identity_prompt_owned_channels") or [],
                        "identity_outer_context_softened": bool(
                            derivative.get("identity_outer_context_softened")
                        ),
                        "identity_outer_context_neutralized": bool(
                            derivative.get("identity_outer_context_neutralized")
                        ),
                        "identity_stage_dependent_contour_suppressed": bool(
                            derivative.get("identity_stage_dependent_contour_suppressed")
                        ),
                        "identity_source_complexion_authority_suppressed": bool(
                            derivative.get("identity_source_complexion_authority_suppressed")
                        ),
                        "identity_background_neutralized": bool(derivative.get("identity_background_neutralized")),
                        "identity_context_reduced_by_tight_crop": bool(
                            derivative.get("identity_context_reduced_by_tight_crop")
                        ),
                        "identity_gateway_min_edge_px": derivative.get("identity_gateway_min_edge_px"),
                        "identity_evidence_scope": derivative.get("identity_evidence_scope"),
                        "identity_evidence_group_id": (
                            f"portrait_identity::{asset['asset_id']}"
                            if derivative.get("truth_layer") == "portrait_identity_truth"
                            else None
                        ),
                        "provider_reference_bytes": self._provider_reference_file_size(derivative.get("path")),
                    }
                )
            reference_sanitization = self._full_frame_reference_sanitization(
                request,
                asset,
                derivatives=derivatives,
                truth_layers=truth_layers,
                reference_policy=reference_policy,
            )
            professional_reference_stage = str(
                self._generation_request_metadata(request).get("professional_reference_stage") or ""
            ).strip()
            reverse_45_bridge_source = (
                professional_reference_stage == "reverse_three_quarter"
                and str(asset.get("output_id") or asset.get("asset_id") or "").strip()
                == self._professional_character_card_reverse_45_bridge_source_id(request)
            )
            if portrait_identity_derivative_kinds in {
                ("portrait_identity_geometry_crop",),
                ("portrait_identity_pose_geometry_crop",),
            } and not reverse_45_bridge_source:
                reference_sanitization = {
                    "applies": True,
                    "reason_codes": ["professional_root_identity_anchor_reused"],
                }
            character_card_full_frame_framing = self._professional_character_card_full_frame_framing_source(
                request,
                asset,
            )
            if (character_card_full_frame_framing or not reference_sanitization.get("applies")) and self._should_include_original_reference(
                request=request,
                asset=asset,
                truth_layers=truth_layers,
                derivatives=derivatives,
                reference_policy=reference_policy,
            ):
                framing_path = str(asset.get("file_path") or "")
                framing_derivative_kind = "character_card_full_frame_framing_reference"
                original_constraint = (
                    (
                        "Use as an auxiliary right-side pose and serial angle-continuity bridge only: preserve the approved "
                        "right-front transition direction and card-family crop context, but do not treat this bridge as a "
                        "feature-detail identity source for the opposite 45-degree slot."
                    )
                    if reverse_45_bridge_source
                    else
                    (
                        "Use as the approved Character Card full-frame framing authority only: match the card-family camera distance, "
                        "head size, head-top margin, upper-shoulders crop, shoulder-line white padding, plain white field and clean card boundaries; "
                        + (
                            "for the opposite 45-degree slot, keep this as scale/framing evidence only and generate an independent opposite-side view "
                            "from the approved front identity rather than a horizontal flip or copied left-side face; "
                            if professional_reference_stage == "reverse_three_quarter"
                            else ""
                        )
                        +
                        "do not copy it as a broader scene, wardrobe, lighting or beauty-template anchor."
                    )
                    if character_card_full_frame_framing
                    else reference_constraint
                )
                assets.append(
                    {
                        "asset_id": asset["asset_id"],
                        "source_asset_id": asset["asset_id"],
                        "role": _v1_reference_role(asset.get("role")),
                        "priority": (
                            self._original_reference_priority(asset, truth_layers, index) + 16
                            if character_card_full_frame_framing
                            else self._original_reference_priority(asset, truth_layers, index)
                        ),
                        "provider_input_mode": "reference_image",
                        "storage_path": framing_path,
                        "filename": asset.get("filename"),
                        "mime_type": asset.get("mime_type"),
                        "prompt_constraints": [original_constraint],
                        "negative_constraints": closure_negative_rules[:8],
                        "strength": asset.get("strength"),
                        "use_policy": asset.get("use_policy"),
                        "source_type": asset.get("source_type"),
                        "reference_truth_layer": (
                            "character_card_framing_truth"
                            if character_card_full_frame_framing
                            else (
                                "style_context_truth"
                                if "style_context_truth" in truth_layers
                                else truth_layers[0]
                                if truth_layers
                                else None
                            )
                        ),
                        "truth_layers": (
                            _dedupe([*truth_layers, "character_card_framing_truth"])
                            if character_card_full_frame_framing
                            else truth_layers
                        ),
                        "provider_reference_derivative": False,
                        "derivative_kind": framing_derivative_kind if character_card_full_frame_framing else None,
                        "identity_evidence_scope": "card_framing" if character_card_full_frame_framing else None,
                        "character_card_framing_mirrored": False,
                        "character_card_framing_reference_mode": (
                            "independent_original_card_framing"
                            if character_card_full_frame_framing
                            else None
                        ),
                    }
                )
            else:
                suppressed_original_ids.append(asset["asset_id"])
                if reference_sanitization.get("applies"):
                    reference_sanitization_records.append(
                        {
                            "source_asset_id": asset["asset_id"],
                            "action": "suppress_full_frame_provider_reference",
                            "reason_codes": reference_sanitization.get("reason_codes") or [],
                            "retained_derivative_ids": [
                                f"{asset['asset_id']}::{item['derivative_kind']}"
                                for item in derivatives
                                if item.get("derivative_kind")
                            ],
                        }
                    )
        # Keep the provider boundary idempotent even when a historical job or
        # a legacy-to-envelope adapter supplied the same logical source twice.
        # Runtime normalization is the primary defence; this guard prevents a
        # duplicate source from becoming duplicate crop/original uploads and
        # therefore avoids extra model inputs, cost, and competing evidence.
        assets = self._dedupe_provider_reference_assets(assets)
        capacity_adaptation = self._adapt_provider_reference_assets_to_capacity(
            request,
            reference_assets,
            assets,
        )
        assets = capacity_adaptation["assets"]
        assets = self._character_card_provider_reference_order(request, assets)
        suppressed_original_ids = _dedupe(suppressed_original_ids)
        reference_sanitization_records = self._dedupe_reference_sanitization_records(reference_sanitization_records)
        truth_package = {
            **truth_package,
            "truth_derivative_ids": _dedupe([
                item["asset_id"]
                for item in assets
                if item.get("provider_reference_derivative") and item.get("provider_input_mode") == "reference_image"
            ]),
            "provider_reference_image_count": len(assets),
            "reference_sanitization": reference_sanitization_records,
            "capacity_adaptation": capacity_adaptation["audit"],
        }
        return {
            "asset_mode": "advanced",
            "assets": assets,
            "provider_requirements": {"needs_image_reference": bool(assets), "needs_image_edit": False},
            "provider_input_plan": {
                "operation": "image_edit_with_reference_images" if assets else "generate",
                "reference_image_asset_ids": [item["asset_id"] for item in assets],
                "reference_image_count": len(assets),
                "provider_reference_total_bytes": sum(
                    int(item.get("provider_reference_bytes") or 0) for item in assets
                ),
                "capacity_adaptation": capacity_adaptation["audit"],
                "identity_evidence_scopes": _dedupe(
                    [
                        str(item.get("identity_evidence_scope") or "")
                        for item in assets
                        if item.get("identity_evidence_scope")
                    ]
                ),
                "view_conditioned_evidence": self._professional_view_conditioned_evidence(
                    request,
                    assets,
                    reference_assets,
                ),
                "original_reference_asset_ids": _dedupe([asset["asset_id"] for asset in reference_assets]),
                "suppressed_full_frame_identity_asset_ids": suppressed_original_ids,
                "suppressed_full_frame_reference_asset_ids": suppressed_original_ids,
                "reference_sanitization": reference_sanitization_records,
                "reference_truth_layers": [
                    {
                        "asset_id": item.get("asset_id"),
                        "source_asset_id": item.get("source_asset_id") or item.get("asset_id"),
                        "role": item.get("role"),
                        "truth_layer": item.get("reference_truth_layer"),
                        "truth_layers": item.get("truth_layers") or [],
                        "derivative_kind": item.get("derivative_kind"),
                        "provider_reference_derivative": bool(item.get("provider_reference_derivative")),
                        "fallback_to_original": bool(item.get("fallback_to_original")),
                        "body_view_kind": item.get("body_view_kind"),
                        "body_reference_policy": item.get("body_reference_policy"),
                        "forbidden_inheritance_channels": item.get("forbidden_inheritance_channels") or [],
                    }
                    for item in assets
                    if item.get("provider_input_mode") == "reference_image"
                ],
                "reference_truth_package": truth_package,
                "requires_image_reference": bool(assets),
                "adaptive_reference_selection_plan": adaptive_reference_plan,
                "adaptive_reference_selection_applied": bool(adaptive_reference_plan),
                "adaptive_reference_requested_source_ids": self._string_list(
                    adaptive_reference_audit.get("requested_source_ids")
                ),
                "adaptive_reference_applied_source_ids": self._string_list(
                    adaptive_reference_audit.get("applied_source_ids")
                ),
                "adaptive_reference_target_view": adaptive_reference_audit.get("target_view"),
                "adaptive_reference_target_framing": adaptive_reference_audit.get("target_framing"),
            },
        }

    def _adapt_provider_reference_assets_to_capacity(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
        assets: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Fit one logical source to a singular transport without hiding source truth.

        Some configured image gateways accept one physical input even though
        the shared identity policy can prepare complementary derivatives from
        one source.  In that case, retain the highest-priority derivative for
        that same source and record the adaptation.  Distinct source identities
        remain untrimmed and fail closed at this boundary.
        """

        maximum = self._reference_capacity_limit(request, reference_assets)
        if maximum is None or len(assets) <= maximum:
            return {"assets": assets, "audit": None}
        if maximum != 1:
            raise ReferenceInputAdmissionError(
                "The configured image route cannot accept all declared reference images; no reference may be silently omitted.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_capability_mismatch",
                    "reference_count": len(assets),
                    "maximum_reference_images": maximum,
                    "materialized_reference_count": len(assets),
                },
            )

        source_ids = {
            str(item.get("source_asset_id") or item.get("asset_id") or "").strip()
            for item in assets
        }
        source_ids.discard("")
        if len(source_ids) != 1:
            raise ReferenceInputAdmissionError(
                "The configured image route cannot accept all distinct reference sources; no source may be silently omitted.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_capability_mismatch",
                    "reference_count": len(assets),
                    "maximum_reference_images": maximum,
                    "materialized_reference_count": len(assets),
                },
            )

        ranked = sorted(
            enumerate(assets),
            key=lambda pair: (
                int(pair[1].get("priority") or 0),
                1 if pair[1].get("derivative_kind") == "portrait_identity_crop" else 0,
                -pair[0],
            ),
            reverse=True,
        )
        retained = dict(ranked[0][1])
        suppressed = [
            str(item.get("asset_id") or "").strip()
            for _, item in ranked[1:]
            if str(item.get("asset_id") or "").strip()
        ]
        audit = {
            "schema_version": "v3_provider_reference_capacity_adaptation_v1",
            "applied": True,
            "reason": "one_logical_source_on_singular_transport",
            "maximum_reference_images": maximum,
            "original_materialized_reference_count": len(assets),
            "retained_asset_id": retained.get("asset_id"),
            "suppressed_materialized_asset_ids": suppressed,
            "logical_source_asset_id": next(iter(source_ids)),
        }
        return {"assets": [retained], "audit": audit}

    def _dedupe_provider_reference_assets(self, assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Coalesce repeated physical provider inputs without collapsing distinct truth sources."""

        unique: list[dict[str, Any]] = []
        index_by_key: dict[tuple[str, str], int] = {}
        for asset in assets:
            source_id = str(asset.get("source_asset_id") or asset.get("asset_id") or "").strip()
            derivative_kind = str(asset.get("derivative_kind") or "original").strip()
            key = (source_id, derivative_kind)
            if not source_id or key not in index_by_key:
                index_by_key[key] = len(unique)
                unique.append(dict(asset))
                continue

            retained = unique[index_by_key[key]]
            retained["prompt_constraints"] = _dedupe(
                [
                    *self._string_list(retained.get("prompt_constraints")),
                    *self._string_list(asset.get("prompt_constraints")),
                ]
            )
            retained["negative_constraints"] = _dedupe(
                [
                    *self._string_list(retained.get("negative_constraints")),
                    *self._string_list(asset.get("negative_constraints")),
                ]
            )
            retained["truth_layers"] = _dedupe(
                [
                    *self._string_list(retained.get("truth_layers")),
                    *self._string_list(asset.get("truth_layers")),
                ]
            )
            retained["priority"] = max(
                int(retained.get("priority") or 0),
                int(asset.get("priority") or 0),
            )
            retained["provider_input_deduplicated"] = True
        return unique

    @staticmethod
    def _character_card_provider_reference_order(
        request: GenerationRequest,
        assets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Put the front card framing authority first for expression edits.

        Expression Set slots are not new angle captures; they are expression
        deltas on the approved ``face.front`` card.  If tight identity crops
        reach the renderer before the full-frame card, both Provider and MCP
        can over-weight the crop and return a big-head portrait.  Keep the
        same reference budget and evidence set, but make the framing authority
        the first native input for this one stage.
        """

        metadata = ProductionImageGenerationProvider._generation_request_metadata(request)
        if (
            metadata.get("professional_identity_reference_strategy") != "character_card_shared_identity_v1"
            or str(metadata.get("professional_character_card_stage") or "").strip() != "expression_set"
        ):
            return assets
        framing = [
            dict(item)
            for item in assets
            if str(item.get("identity_evidence_scope") or "").strip() == "card_framing"
            and str(item.get("derivative_kind") or "").strip()
            == "character_card_full_frame_framing_reference"
        ]
        if not framing:
            return assets
        framing_keys = {
            (
                str(item.get("source_asset_id") or item.get("asset_id") or "").strip(),
                str(item.get("derivative_kind") or "original").strip(),
            )
            for item in framing
        }
        rest = [
            dict(item)
            for item in assets
            if (
                str(item.get("source_asset_id") or item.get("asset_id") or "").strip(),
                str(item.get("derivative_kind") or "original").strip(),
            )
            not in framing_keys
        ]
        return [*framing, *rest]

    @staticmethod
    def _generation_request_metadata(request: GenerationRequest) -> dict[str, Any]:
        metadata: dict[str, Any] = {}
        generation_plan_metadata = getattr(getattr(request, "generation_plan", None), "metadata", None)
        if isinstance(generation_plan_metadata, dict):
            metadata.update(generation_plan_metadata)
        if isinstance(request.metadata, dict):
            if (PLAN_KEY in metadata and PLAN_KEY in request.metadata
                    and metadata[PLAN_KEY] != request.metadata[PLAN_KEY]):
                raise ValueError("reference_input_plan_transport_conflict")
            metadata.update(request.metadata)
        return metadata

    @staticmethod
    def _dedupe_reference_sanitization_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        unique: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for record in records:
            key = (str(record.get("source_asset_id") or ""), str(record.get("action") or ""))
            if key in seen:
                continue
            seen.add(key)
            unique.append(record)
        return unique

    def _should_include_original_reference(
        self,
        *,
        request: GenerationRequest | None = None,
        asset: dict[str, Any] | None = None,
        truth_layers: list[str],
        derivatives: list[dict[str, Any]],
        reference_policy: dict[str, Any],
    ) -> bool:
        if request is not None and asset is not None:
            metadata = self._generation_request_metadata(request)
            if (
                metadata.get("professional_identity_reference_strategy")
                == "visual_asset_library_product_model_v1"
                and bool(asset.get("codex_native_server_owned_reference"))
            ):
                return True
        if request is not None and asset is not None and self._professional_character_card_full_frame_framing_source(
            request,
            asset,
        ):
            return True
        if not derivatives or not reference_policy:
            return True
        if set(truth_layers) != {"portrait_identity_truth"}:
            return True
        has_identity_crop = any(
            item.get("derivative_kind")
            in {
                "portrait_identity_crop",
                "portrait_identity_stage_flexible_feature_crop",
            }
            for item in derivatives
        )
        if not has_identity_crop:
            return True
        non_identity_channels = (
            "hair_direction",
            "makeup_style",
            "wardrobe_structure",
            "accessory_system",
            "lighting_color",
            "scene_background",
            "camera_composition",
            "mood_art_direction",
            "style_finish",
        )
        has_explicit_reference_channel = any(
            str(reference_policy.get(channel) or "") in {"hard", "medium", "soft"}
            for channel in non_identity_channels
        )
        return has_explicit_reference_channel

    def _full_frame_reference_sanitization(
        self,
        request: GenerationRequest,
        asset: dict[str, Any],
        *,
        derivatives: list[dict[str, Any]],
        truth_layers: list[str],
        reference_policy: dict[str, Any],
    ) -> dict[str, Any]:
        """Apply an explicit, auditable source-artifact policy to provider input.

        The original upload is always retained in project history.  This policy
        only withholds its full frame from the upstream provider when a caller
        has established that a source artifact (for example, a social watermark)
        is not product, person, or subject truth and a focused truth derivative
        is available to retain the required evidence.
        """
        metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
        raw_policy = metadata.get("reference_sanitization")
        policy = dict(raw_policy) if isinstance(raw_policy, dict) else {}
        requested = bool(policy.get("suppress_full_frame_provider_reference"))
        usable_derivatives = [
            item
            for item in derivatives
            if item.get("derivative_kind") and not bool(item.get("fallback_to_original"))
        ]
        if requested and usable_derivatives:
            reason_codes = self._string_list(policy.get("reason_codes"))
            return {
                "applies": True,
                "reason_codes": reason_codes or ["source_artifact_excluded_from_truth"],
            }

        request_metadata = self._generation_request_metadata(request)
        codex_native_channel = str(
            asset.get("codex_native_reference_channel")
            or metadata.get("codex_native_reference_channel")
            or ""
        ).strip()
        codex_native_server_owned = bool(
            asset.get("codex_native_server_owned_reference")
            or metadata.get("codex_native_server_owned_reference")
        )
        if (
            request_metadata.get("professional_body_proportion_projection_active") is True
            and codex_native_server_owned
            and codex_native_channel in {"portrait_identity", "selected_identity_reference"}
            and "portrait_identity_truth" in truth_layers
            and usable_derivatives
        ):
            return {
                "applies": True,
                "reason_codes": ["professional_body_projection_uses_single_identity_derivative"],
            }

        # A product/appearance reference normally owns product facts only.
        # If no source-frame visual channel is explicitly assigned, passing
        # the full upload alongside its focused truth derivative lets a
        # renderer copy background, light or composition that the frozen
        # request assigns to the Brain.  Withhold only that extra full frame;
        # the user upload remains append-only project evidence and the
        # derivative keeps the product truth.  This does not author a prompt
        # or classify a product category.
        focused_product_truth = any(
            item.get("derivative_kind") in {"product_truth_crop", "appearance_truth_crop"}
            and not bool(item.get("fallback_to_original"))
            for item in derivatives
        )
        product_or_appearance_truth = bool(
            {"product_identity_truth", "structured_appearance_truth"} & set(truth_layers)
        )
        if "body_proportion_truth" in truth_layers and usable_derivatives:
            return {
                "applies": True,
                "reason_codes": ["professional_body_proportion_uses_body_only_derivative"],
            }
        source_frame_channels = (
            "lighting_color",
            "scene_background",
            "camera_composition",
            "mood_art_direction",
            "style_finish",
        )
        source_frame_is_assigned = any(
            str(reference_policy.get(channel) or "") in {"hard", "medium", "soft"}
            for channel in source_frame_channels
        )
        if focused_product_truth and product_or_appearance_truth and reference_policy and not source_frame_is_assigned:
            return {
                "applies": True,
                "reason_codes": ["reference_channel_policy_excludes_full_frame_context"],
            }
        reason_codes = self._string_list(policy.get("reason_codes"))
        return {"applies": False, "reason_codes": reason_codes}

    @staticmethod
    def _materialized_provider_reference_assets(asset_plan: dict[str, Any]) -> list[dict[str, Any]]:
        """Project exactly the asset-plan files that a Web image adapter reads.

        The pre-plan admission list deliberately retains source provenance.
        It is not, however, the image list that reaches `/images/edits`: the
        provider adapter resolves ``storage_path`` from the frozen asset plan.
        Keeping this projection here prevents a Local MCP relay or execution
        audit from silently restoring a withheld original frame.
        """

        resolved: list[dict[str, Any]] = []
        for item in asset_plan.get("assets", []) if isinstance(asset_plan, dict) else []:
            if item.get("provider_input_mode") != "reference_image":
                continue
            storage_path = item.get("storage_path")
            if not storage_path:
                continue
            try:
                file_path = Path(str(storage_path)).resolve()
            except (OSError, TypeError, ValueError):
                continue
            if not file_path.is_file():
                continue
            resolved.append(
                {
                    "asset_id": item.get("asset_id"),
                    "source_asset_id": item.get("source_asset_id") or item.get("asset_id"),
                    "file_path": str(file_path),
                    "role": item.get("role"),
                    "source_type": item.get("source_type"),
                    "mime_type": item.get("mime_type"),
                    "reference_truth_layer": item.get("reference_truth_layer"),
                    "truth_layers": item.get("truth_layers") or [],
                    "provider_reference_derivative": bool(item.get("provider_reference_derivative")),
                    "derivative_kind": item.get("derivative_kind"),
                    "identity_evidence_scope": item.get("identity_evidence_scope"),
                    "identity_evidence_group_id": item.get("identity_evidence_group_id"),
                    "character_card_framing_reference_mode": item.get(
                        "character_card_framing_reference_mode"
                    ),
                    "character_card_framing_mirrored": item.get("character_card_framing_mirrored"),
                    "body_view_kind": item.get("body_view_kind"),
                    "body_reference_policy": item.get("body_reference_policy"),
                    "forbidden_inheritance_channels": item.get("forbidden_inheritance_channels") or [],
                }
            )
        return resolved

    def _provider_materialization_asset_plan(
        self,
        request: GenerationRequest,
        asset_plan: dict[str, Any],
    ) -> dict[str, Any]:
        """Allow a route to close its physical provider-input projection."""

        if self._has_doc269_ecommerce_physical_plan(request):
            return self._doc269_ecommerce_materialization_asset_plan(request)
        return asset_plan

    def _has_doc269_ecommerce_physical_plan(self, request: GenerationRequest) -> bool:
        metadata = self._generation_request_metadata(request)
        return self._has_doc263_ecommerce_contract(request) and (
            metadata.get("physical_renderer_reference_plans") is not None
            # This singular field is never emitted by Product API. Retaining
            # it here makes internal persisted corruption fail before an
            # adapter can receive a generic reconstructed list.
            or metadata.get("physical_renderer_reference_plan") is not None
        )

    def _doc269_ecommerce_materialization_asset_plan(
        self,
        request: GenerationRequest,
    ) -> dict[str, Any]:
        """Verify and consume Doc269's final E-Commerce physical plan directly."""

        metadata = self._generation_request_metadata(request)
        try:
            _admission, projection = self._doc263_ecommerce_contract(request)
            output_index = int(getattr(request.asset_spec, "priority", 1) or 1)
            # The singular value is not a supported transport field. When it
            # appears beside a normal plan, it represents persisted internal
            # corruption and must win only to fail closed before dispatch.
            raw_plan = metadata.get("physical_renderer_reference_plan")
            if raw_plan is None:
                raw_plans = metadata.get("physical_renderer_reference_plans")
                if not isinstance(raw_plans, dict):
                    raise ValueError("plans_missing")
                raw_plan = raw_plans.get(str(output_index))
            plan = PhysicalRendererReferencePlan.model_validate(raw_plan)
            no_image_sha = plan.schema_version == DOC269_PHYSICAL_PLAN_NO_IMAGE_SHA_SCHEMA
            if (
                plan.job_id != projection.job_id
                or plan.output_index != projection.output_index
                or plan.projection_digest != projection.projection_digest
                or plan.maximum_reference_images > self.configured_reference_image_capacity()
            ):
                raise ValueError("lineage_mismatch")
            product_entries = [entry for entry in plan.references if entry.channel == "product_truth"]
            identity_entries = [entry for entry in plan.references if entry.channel == "people_identity"]
            continuation_entries = [entry for entry in plan.references if entry.channel == "generated_selected"]
            if (
                [entry.source_id for entry in product_entries]
                != list(projection.selected_product_asset_ids)
                or any(entry.role != "product_reference" for entry in product_entries)
            ):
                raise ValueError("product_projection_mismatch")
            native_identity_binding = request.native_ecommerce_identity_binding
            native_body_binding = request.native_ecommerce_body_reference_binding
            if native_identity_binding is not None:
                if metadata.get("professional_anchor_reference_assets") not in (None, []):
                    raise ValueError("identity_plan_mismatch")
                self._validate_doc269_native_identity_binding(
                    request,
                    admission=_admission,
                    projection=projection,
                    plan=plan,
                    identity_entries=identity_entries,
                    binding=native_identity_binding,
                )
                locked_references = None
                expected_identity_ids = [entry.source_id for entry in native_identity_binding.entries]
            else:
                if native_body_binding is not None:
                    raise ValueError("body_binding_without_native_identity")
                locked_references = metadata.get("professional_anchor_reference_assets")
                if not isinstance(locked_references, list):
                    if metadata.get("ecommerce_locked_identity_authority") != "v3_product_api":
                        locked_references = []
                    else:
                        raise ValueError("identity_sources_missing")
                if not locked_references and metadata.get("ecommerce_locked_identity_authority") != "v3_product_api":
                    if identity_entries:
                        raise ValueError("identity_plan_mismatch")
                    self._verify_doc269_selected_continuation_admission(
                        metadata,
                        continuation_entries,
                    )
                    locked_references = None
                if locked_references is None:
                    expected_identity_ids = []
                else:
                    if (
                        len(locked_references) != 3
                        or any(
                            not isinstance(item, dict)
                            or str(item.get("role") or "").strip() != "face_reference"
                            or str(item.get("source_type") or "").strip()
                            != "visual_asset_library"
                            or str(item.get("use_policy") or "").strip() != "identity"
                            or not bool((item.get("metadata") or {}).get("doc267_locked_people_identity"))
                            or not bool((item.get("metadata") or {}).get("canonical_output_binding"))
                            or not bool((item.get("metadata") or {}).get("visual_asset_library_evidence"))
                            for item in locked_references
                        )
                    ):
                        raise ValueError("identity_sources_invalid")
                    expected_identity_ids = [
                        str(item.get("output_id") or item.get("asset_id") or "").strip()
                        for item in locked_references
                    ]
            if (
                (locked_references is not None and len(expected_identity_ids) != 3)
                or len(expected_identity_ids) != len(set(expected_identity_ids))
                or any(not source_id for source_id in expected_identity_ids)
                or (locked_references is not None and len(identity_entries) != 3)
                or [entry.source_id for entry in identity_entries] != expected_identity_ids
                or any(
                    entry.role != "face_reference"
                    or entry.channel != "people_identity"
                    or entry.source_type != "visual_asset_library"
                    for entry in identity_entries
                )
            ):
                raise ValueError("identity_plan_mismatch")
            self._verify_doc269_selected_continuation_admission(
                metadata,
                continuation_entries,
            )
            assets: list[dict[str, Any]] = []
            for entry in plan.references:
                path = Path(entry.file_path).resolve(strict=True)
                if not path.is_file() or (
                    not no_image_sha and self._reference_content_fingerprint(path) != entry.content_sha256
                ):
                    raise ValueError("file_drift")
                assets.append(
                    {
                        "asset_id": entry.reference_id,
                        "source_asset_id": entry.source_id,
                        "role": entry.role,
                        "source_type": entry.source_type,
                        "provider_input_mode": "reference_image",
                        "storage_path": str(path),
                        "filename": path.name,
                        "provider_reference_order": entry.ordinal,
                        "doc269_physical_renderer_reference_plan": True,
                        "reference_truth_layer": entry.channel,
                        "truth_layers": [entry.channel],
                        "provider_reference_derivative": False,
                        "derivative_kind": None,
                    }
                )
            if native_body_binding is not None:
                self._validate_doc269_native_body_reference_binding(
                    request,
                    admission=_admission,
                    projection=projection,
                    plan=plan,
                    binding=native_body_binding,
                    existing_assets=assets,
                )
                body_path = Path(native_body_binding.file_path).resolve(strict=True)
                assets.append(
                    {
                        "asset_id": f"{native_body_binding.source_id}::body_proportion_reference",
                        "source_asset_id": native_body_binding.source_id,
                        "role": native_body_binding.role,
                        "source_type": native_body_binding.source_type,
                        "provider_input_mode": "reference_image",
                        "storage_path": str(body_path),
                        "filename": body_path.name,
                        "provider_reference_order": len(assets) + 1,
                        "doc269_physical_renderer_reference_plan": False,
                        "codex_native_server_owned_reference": True,
                        "codex_native_reference_channel": native_body_binding.channel,
                        "reference_truth_layer": "body_proportion_truth",
                        "truth_layers": ["body_proportion_truth"],
                        "body_view_kind": native_body_binding.body_view_kind,
                        "body_reference_policy": (
                            "body_scale_neck_shoulder_torso_limb_developmental_stage_only"
                        ),
                        "forbidden_inheritance_channels": [
                            "wardrobe",
                            "pose",
                            "lighting",
                            "camera",
                            "background",
                            "expression",
                            "scene",
                            "product_identity",
                        ],
                        "provider_reference_derivative": True,
                        "derivative_kind": "body_proportion_reference",
                    }
                )
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            raise ReferenceInputAdmissionError(
                "The server-issued E-Commerce renderer reference plan could not be verified; no image request was sent.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "reference_input_contract_invalid",
                    "fallback": "blocked",
                },
            ) from exc
        return {
            "asset_mode": "advanced",
            "assets": assets,
            "provider_requirements": {
                "needs_image_reference": True,
                "needs_image_edit": False,
            },
            "provider_input_plan": {
                "operation": "image_edit_with_reference_images",
                "reference_image_asset_ids": [item["asset_id"] for item in assets],
                "reference_image_count": len(assets),
                "maximum_reference_images": plan.maximum_reference_images,
                "physical_renderer_reference_plan_digest": plan.plan_digest,
                "physical_renderer_reference_plan": "doc269_v3_product_api",
                "provider_reference_total_bytes": sum(path["storage_path"] and Path(path["storage_path"]).stat().st_size for path in assets),
                "reference_truth_layers": [
                    {
                        "asset_id": item["asset_id"],
                        "source_asset_id": item["source_asset_id"],
                        "role": item["role"],
                        "truth_layer": item["reference_truth_layer"],
                        "truth_layers": item["truth_layers"],
                        "body_view_kind": item.get("body_view_kind"),
                        "derivative_kind": item["derivative_kind"],
                        "provider_reference_derivative": item["provider_reference_derivative"],
                    }
                    for item in assets
                ],
            },
        }

    def _validate_doc269_native_body_reference_binding(
        self,
        request: GenerationRequest,
        *,
        admission: ProductTruthAdmission,
        projection: PhysicalProductReferenceProjection,
        plan: PhysicalRendererReferencePlan,
        binding: NativeEcommerceBodyReferenceBinding,
        existing_assets: list[dict[str, Any]],
    ) -> None:
        """Validate the Native-only body input beside the frozen Doc269 plan."""

        output_index = getattr(request.asset_spec, "priority", None)
        request_job_id = str(request.metadata.get("job_id") or "").strip()
        if (
            binding.project_id != admission.project_id
            or binding.job_id != admission.job_id
            or binding.job_id != plan.job_id
            or binding.job_id != request_job_id
            or binding.asset_id != str(getattr(request.asset_spec, "asset_id", "") or "")
            or type(output_index) is not int
            or binding.output_index != output_index
            or binding.output_index != projection.output_index
            or binding.output_index != plan.output_index
            or binding.plan_digest != plan.plan_digest
            or binding.maximum_reference_images != plan.maximum_reference_images
            or binding.maximum_reference_images != DOC269_MAX_REFERENCE_IMAGES
            or binding.maximum_reference_images > ProductionImageGenerationProvider.max_provider_reference_images
            or len(existing_assets) + 1 > binding.maximum_reference_images
            or binding.source_id in {str(item.get("source_asset_id") or "") for item in existing_assets}
            or binding.role != "body_proportion_reference"
            or binding.channel != "body_proportion_reference"
            or binding.source_type != "visual_asset_library"
            or binding.body_view_kind not in {"front_full", "side_full", "rear_full"}
        ):
            raise ValueError("body_reference_binding_mismatch")
        try:
            path = Path(binding.file_path).resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            raise ValueError("body_reference_binding_mismatch") from None
        if (
            not path.is_file()
            or str(path) != binding.file_path
            or (
                plan.schema_version != DOC269_PHYSICAL_PLAN_NO_IMAGE_SHA_SCHEMA
                and self._reference_content_fingerprint(path) != binding.content_sha256
            )
            or str(path)
            in {
                str(Path(str(item.get("storage_path") or "")).resolve())
                for item in existing_assets
                if str(item.get("storage_path") or "").strip()
            }
        ):
            raise ValueError("body_reference_binding_mismatch")

    def _validate_doc269_native_identity_binding(
        self,
        request: GenerationRequest,
        *,
        admission: ProductTruthAdmission,
        projection: PhysicalProductReferenceProjection,
        plan: PhysicalRendererReferencePlan,
        identity_entries: list[Any],
        binding: NativeEcommerceIdentityBinding,
    ) -> None:
        """Validate the Native host projection without using public metadata as authority."""

        output_index = getattr(request.asset_spec, "priority", None)
        request_job_id = str(request.metadata.get("job_id") or "").strip()
        if (
            binding.project_id != admission.project_id
            or binding.job_id != admission.job_id
            or binding.job_id != plan.job_id
            or binding.job_id != request_job_id
            or binding.asset_id != str(getattr(request.asset_spec, "asset_id", "") or "")
            or type(output_index) is not int
            or binding.output_index != output_index
            or binding.output_index != projection.output_index
            or binding.output_index != plan.output_index
            or binding.plan_digest != plan.plan_digest
            or binding.maximum_reference_images != plan.maximum_reference_images
            or binding.maximum_reference_images != DOC269_MAX_REFERENCE_IMAGES
            or binding.maximum_reference_images > ProductionImageGenerationProvider.max_provider_reference_images
        ):
            raise ValueError("identity_plan_mismatch")

        if not identity_entries or len(binding.entries) != len(identity_entries):
            raise ValueError("identity_plan_mismatch")
        if len(binding.entries) > binding.maximum_reference_images:
            raise ValueError("identity_plan_mismatch")

        seen_ids: set[str] = set()
        seen_paths: set[str] = set()
        for bound, planned in zip(binding.entries, identity_entries, strict=True):
            try:
                path = Path(bound.file_path).resolve(strict=True)
            except (OSError, RuntimeError, ValueError):
                raise ValueError("identity_plan_mismatch") from None
            if (
                bound.source_id in seen_ids
                or str(path) in seen_paths
                or bound.source_id != planned.source_id
                or str(path) != str(Path(planned.file_path).resolve())
                or (
                    plan.schema_version != DOC269_PHYSICAL_PLAN_NO_IMAGE_SHA_SCHEMA
                    and bound.content_sha256 != planned.content_sha256
                )
                or bound.role != planned.role
                or bound.channel != planned.channel
                or bound.source_type != planned.source_type
                or bound.role != "face_reference"
                or bound.channel != "people_identity"
                or bound.source_type != "visual_asset_library"
                or (
                    plan.schema_version != DOC269_PHYSICAL_PLAN_NO_IMAGE_SHA_SCHEMA
                    and self._reference_content_fingerprint(path) != bound.content_sha256
                )
            ):
                raise ValueError("identity_plan_mismatch")
            seen_ids.add(bound.source_id)
            seen_paths.add(str(path))

    @staticmethod
    def _verify_doc269_selected_continuation_admission(
        metadata: dict[str, Any],
        continuation_entries: list[Any],
    ) -> None:
        """Ensure the optional fifth input is exactly Project Mode's Doc265 selection."""

        admissions = metadata.get("doc269_selected_continuation_admissions", [])
        no_image_sha = metadata.get("render_bridge_primary_no_image_sha") is True or any(
            getattr(entry, "content_sha256", None) is None for entry in continuation_entries
        )
        if not isinstance(admissions, list) or len(admissions) > 1:
            raise ValueError("continuation_admission_invalid")
        if not admissions:
            if continuation_entries:
                raise ValueError("continuation_admission_missing")
            return
        if len(continuation_entries) != 1 or not isinstance(admissions[0], dict):
            raise ValueError("continuation_admission_mismatch")
        entry = continuation_entries[0]
        admission = admissions[0]
        binding = getattr(entry, "selection_binding", None)
        expected = {
            "selection_authority": "doc265_project_mode",
            "project_id": str(metadata.get("project_id") or "").strip(),
            "reference_id": getattr(binding, "reference_id", ""),
            "output_id": entry.source_id,
            "source_job_id": getattr(binding, "source_job_id", ""),
            "source_type": "generated_selected",
            "use_policy": "style",
            "role": "selected_continuation_reference",
            "channel": "generated_selected",
            "file_path": str(Path(entry.file_path).resolve()),
        }
        if not no_image_sha:
            expected["content_sha256"] = entry.content_sha256
        if (
            not expected["project_id"]
            or admission.get("project_job_ids") != list(getattr(binding, "project_job_ids", ()))
            or any(
            str(admission.get(key) or "").strip() != value
            for key, value in expected.items()
            )
        ):
            raise ValueError("continuation_admission_mismatch")

    def _reference_truth_package(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
        *,
        allow_product_language: bool,
        human_photo_context: bool,
    ) -> dict[str, Any]:
        if not reference_assets:
            return {}
        resolved_policy_package = self._resolved_reference_policy_package(request)
        policy_payloads = resolved_policy_package.get("policies") if isinstance(resolved_policy_package, dict) else []
        structured_context = any(
            isinstance(policy, dict)
            and str(policy.get("wardrobe_structure") or "") in {"hard", "medium"}
            for policy in (policy_payloads if isinstance(policy_payloads, list) else [])
        )
        has_uploaded_human_truth = any(
            self._is_uploaded_truth_source(asset)
            and self._is_human_truth_reference(asset, human_photo_context=human_photo_context, allow_product_language=allow_product_language)
            for asset in reference_assets
        )
        has_uploaded_product_truth = any(
            self._is_uploaded_truth_source(asset)
            and self._is_product_truth_reference(asset, allow_product_language=allow_product_language)
            for asset in reference_assets
        )
        has_uploaded_nonhuman_truth = any(
            self._is_uploaded_truth_source(asset) and self._is_nonhuman_truth_reference(asset)
            for asset in reference_assets
        )
        sources: dict[str, dict[str, Any]] = {}
        source_order: list[str] = []
        truth_source_ids: list[str] = []
        metadata = ProductionImageGenerationProvider._generation_request_metadata(request)
        professional_server_owned_identity_chain = metadata.get(
            "professional_identity_reference_strategy"
        ) in {
            "serial_anchor_pack_root_reuse_v1",
            "character_card_shared_identity_v1",
            "visual_asset_library_product_model_v1",
        }
        for index, asset in enumerate(reference_assets):
            asset_id = str(asset.get("asset_id") or f"reference_{index + 1}")
            source_order.append(asset_id)
            asset_metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
            is_doc73_continuity = self._is_doc73_auto_continuity_source(asset)
            codex_native_channel = str(
                asset.get("codex_native_reference_channel")
                or asset_metadata.get("codex_native_reference_channel")
                or ""
            ).strip()
            codex_native_server_owned = bool(
                asset.get("codex_native_server_owned_reference")
                or asset_metadata.get("codex_native_server_owned_reference")
            )
            is_body_proportion = (
                codex_native_server_owned
                and codex_native_channel == "body_proportion_reference"
                and str(asset.get("role") or "").strip().lower() == "body_proportion_reference"
            )
            is_selected = self._is_selected_generated_source(asset)
            is_nonhuman = self._is_nonhuman_truth_reference(asset)
            is_product = self._is_product_truth_reference(asset, allow_product_language=allow_product_language)
            is_human = self._is_human_truth_reference(
                asset,
                human_photo_context=human_photo_context,
                allow_product_language=allow_product_language,
            )
            layers: list[str] = []
            priority_note = "style_or_context_reference"
            channel_policy = self._reference_channel_policy_for_asset(request, asset)
            if asset.get("reference_channel") == "continuity":
                priority_note = "single_project_continuity_input"
            elif is_doc73_continuity:
                # Same-batch continuity is provider input context only.  It is
                # deliberately represented in the package without any formal
                # truth layer so the review resolver cannot manufacture a
                # person_identity requirement from it.
                priority_note = "doc73_auto_batch_continuity_input"
            elif is_body_proportion:
                layers = ["body_proportion_truth"]
                priority_note = "professional_server_owned_body_proportion_truth"
            elif (
                professional_server_owned_identity_chain
                and codex_native_server_owned
                and codex_native_channel in {"portrait_identity", "selected_identity_reference"}
                and (
                    str(asset.get("role") or "").strip().lower() == "face_reference"
                    or is_selected
                    or "face" in str(asset.get("role") or "").strip().lower()
                )
            ):
                layers = ["portrait_identity_truth"]
                priority_note = "professional_server_owned_identity_anchor_truth"
            elif is_nonhuman:
                layers = ["nonhuman_subject_identity_truth"]
                priority_note = (
                    "selected_nonhuman_identity_truth_source"
                    if is_selected and not has_uploaded_nonhuman_truth
                    else "nonhuman_subject_identity_truth_source"
                )
            elif channel_policy:
                if str(channel_policy.get("product_identity") or "") in {"hard", "medium"}:
                    layers.append("product_identity_truth")
                if str(channel_policy.get("identity_geometry") or "") in {"hard", "medium"}:
                    layers.append("portrait_identity_truth")
                if str(channel_policy.get("wardrobe_structure") or "") in {"hard", "medium"}:
                    layers.append("structured_appearance_truth")
                if any(
                    str(channel_policy.get(channel) or "") in {"hard", "medium", "soft"}
                    for channel in (
                        "lighting_color",
                        "scene_background",
                        "camera_composition",
                        "mood_art_direction",
                        "style_finish",
                    )
                ):
                    layers.append("style_context_truth")
                priority_note = "doc93_channel_policy_truth_source"
                if is_selected and (has_uploaded_human_truth or has_uploaded_product_truth or has_uploaded_nonhuman_truth):
                    priority_note = "selected_output_channels_below_uploaded_truth"
            elif is_product:
                if is_selected and has_uploaded_product_truth:
                    layers = ["style_context_truth"]
                    priority_note = "selected_output_context_below_uploaded_product_truth"
                else:
                    layers = ["product_identity_truth", "style_context_truth"]
                    priority_note = "product_truth_source"
            elif is_human:
                if is_selected and has_uploaded_human_truth:
                    layers = ["style_context_truth"]
                    priority_note = "selected_output_context_below_uploaded_portrait_truth"
                else:
                    layers = ["portrait_identity_truth", "style_context_truth"]
                    priority_note = "portrait_identity_truth_source"
                    if self._asset_mentions_structured_appearance(asset):
                        layers.insert(1, "structured_appearance_truth")
                        priority_note = "portrait_and_structured_appearance_truth_source"
            else:
                layers = ["style_context_truth"]
            if any(layer.endswith("_truth") and layer != "style_context_truth" for layer in layers):
                truth_source_ids.append(asset_id)
            sources[asset_id] = {
                "asset_id": asset_id,
                "source_type": asset.get("source_type") or "",
                "role": asset.get("role") or "",
                "use_policy": asset.get("use_policy") or "",
                "truth_layers": layers,
                "priority_note": priority_note,
                "uploaded_truth_source": self._is_uploaded_truth_source(asset),
                "selected_generated_source": is_selected,
                "source_rank": index + 1,
            }
        return {
            "version": "doc85_reference_truth_v1",
            "active": bool(sources),
            "source_order": _dedupe(source_order),
            "truth_source_ids": _dedupe(truth_source_ids),
            "truth_derivative_ids": [],
            "sources": sources,
            "priority_rules": [
                "uploaded human, product, or non-human subject truth remains highest for identity-critical details",
                "selected generated outputs contribute only their resolved channels and never replace uploaded truth or a new explicit prompt",
                "reference truth beats generic archetype wording",
            ],
            "structured_appearance_context": structured_context,
        }

    def _reference_truth_derivatives(
        self,
        asset: dict[str, Any],
        truth_layers: list[str],
        *,
        reference_policy: dict[str, Any] | None = None,
        portrait_identity_derivative_kinds: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        if "body_proportion_truth" in truth_layers:
            path = str(asset.get("file_path") or "")
            if not path:
                return []
            metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
            body_view_kind = str(
                asset.get("body_view_kind")
                or metadata.get("body_view_kind")
                or metadata.get("professional_body_view_kind")
                or ""
            ).strip()
            if body_view_kind not in {"front_full", "side_full", "rear_full"}:
                return []
            return [
                {
                    "derivative_kind": "body_proportion_reference",
                    "truth_layer": "body_proportion_truth",
                    "path": path,
                    "path_name": asset.get("filename"),
                    "body_view_kind": body_view_kind,
                    "fallback_to_original": False,
                    "body_reference_policy": "body_scale_neck_shoulder_torso_limb_developmental_stage_only",
                    "forbidden_inheritance_channels": [
                        "wardrobe",
                        "pose",
                        "lighting",
                        "camera",
                        "background",
                        "expression",
                        "scene",
                        "product_identity",
                    ],
                }
            ]
        provider_layers = [layer for layer in truth_layers if layer in {"portrait_identity_truth", "product_identity_truth", "structured_appearance_truth"}]
        if not provider_layers:
            return []
        if portrait_identity_derivative_kinds == ():
            return []
        try:
            from app.services.provider_reference import prepare_reference_truth_derivatives

            return prepare_reference_truth_derivatives(
                asset.get("file_path"),
                asset_id=str(asset.get("asset_id") or ""),
                truth_layers=provider_layers,
                reference_policy=reference_policy,
                portrait_identity_derivative_kinds=portrait_identity_derivative_kinds,
            )
        except Exception:
            return []

    def _professional_identity_derivative_kinds(
        self,
        request: GenerationRequest,
        asset: dict[str, Any],
    ) -> tuple[str, ...] | None:
        """Reuse one prepared root anchor in later serial identity stages.

        The Professional anchor-pack contract keeps the immutable root truth
        as a single view-conditioned geometry anchor after the front stage.
        Reviewed generated winners retain the complementary feature/view
        geometry pair. The
        strategy is opt-in and therefore cannot change Standard Mode or an
        ordinary uploaded-portrait job.
        """

        metadata = ProductionImageGenerationProvider._generation_request_metadata(request)
        if metadata.get("professional_identity_reference_strategy") == "character_card_shared_identity_v1":
            asset_metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
            server_owned = bool(
                asset.get("codex_native_server_owned_reference")
                or asset_metadata.get("codex_native_server_owned_reference")
            )
            channel = str(
                asset.get("codex_native_reference_channel")
                or asset_metadata.get("codex_native_reference_channel")
                or ""
            ).strip()
            stage = str(metadata.get("professional_character_card_stage") or "").strip()
            if stage == "body_silhouette":
                # The view binding selects one exact Face winner before this
                # derivative expansion. Keep both Doc95 identity scopes even
                # when Body physical-input isolation is active.
                return ("portrait_identity_crop", "portrait_identity_pose_geometry_crop")
            if (
                metadata.get("professional_body_proportion_projection_active") is True
                and server_owned
                and channel in {"portrait_identity", "selected_identity_reference"}
            ):
                return ("portrait_identity_crop",)
            if stage == "expression_set":
                return ("portrait_identity_crop", "portrait_identity_pose_geometry_crop")
        if metadata.get("professional_identity_reference_strategy") == "visual_asset_library_product_model_v1":
            asset_metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
            server_owned = bool(
                asset.get("codex_native_server_owned_reference")
                or asset_metadata.get("codex_native_server_owned_reference")
            )
            channel = str(
                asset.get("codex_native_reference_channel")
                or asset_metadata.get("codex_native_reference_channel")
                or ""
            ).strip()
            if server_owned and channel in {"portrait_identity", "selected_identity_reference"}:
                if metadata.get("professional_body_proportion_projection_active") is True:
                    return ("portrait_identity_crop",)
                return None
            return None
        if metadata.get("professional_identity_reference_strategy") != "serial_anchor_pack_root_reuse_v1":
            return None
        stage = str(metadata.get("professional_reference_stage") or "").strip()
        if (
            stage == "standard_front"
            and metadata.get("professional_anchor_initial_multi_source") is True
            and self._is_uploaded_truth_source(asset)
            and not asset.get("output_id")
        ):
            # The declared primary and one supplementary source each receive
            # one stage-flexible feature crop.  This is evidence routing only:
            # it does not author prompt text, infer a face, or carry the
            # supplementary image into later serial views.
            return ("portrait_identity_stage_flexible_feature_crop",)
        if stage not in {
            "left_front_25",
            "three_quarter",
            "profile",
            "right_front_25",
            "reverse_three_quarter",
            "rear_head",
        }:
            return None
        if self._is_uploaded_truth_source(asset) and not asset.get("output_id"):
            return ("portrait_identity_pose_geometry_crop",)
        if self._is_selected_generated_source(asset):
            if stage == "reverse_three_quarter":
                source_id = str(asset.get("output_id") or asset.get("asset_id") or "").strip()
                if self._professional_character_card_full_frame_framing_source(request, asset):
                    return ("portrait_identity_crop",)
                if source_id == self._professional_character_card_reverse_45_bridge_source_id(request):
                    # The right_front_25 bridge is an auxiliary serial
                    # angle-continuity source. Its own output metadata does
                    # not carry reusable face-localized feature-detail
                    # evidence for the opposite 45-degree formal slot.
                    return ("portrait_identity_pose_geometry_crop",)
                # 45° cards use a symmetric same-side bridge plan: root pose,
                # front feature/framing, and the same-side 25° pose/raw
                # continuity.  Profile is not a 45° generation input; it keeps
                # its own formal slot and later rear-continuity role.
                return ("portrait_identity_pose_geometry_crop",)
            if self._professional_character_card_full_frame_framing_source(request, asset):
                return ("portrait_identity_crop",)
            return ("portrait_identity_crop", "portrait_identity_pose_geometry_crop")
        return None

    def _portrait_identity_derivative_kinds(
        self,
        request: GenerationRequest,
        asset: dict[str, Any],
    ) -> tuple[str, ...] | None:
        """Select identity evidence from frozen ownership, never face semantics.

        Same-stage portrait continuity keeps Doc95's complementary feature and
        head-geometry evidence.  Professional serial anchor preparation keeps
        its independently frozen 2/3/5 reference contract.  The only shared
        exception is an uploaded identity root whose current-request-owned
        developmental stage is explicitly allowed to differ from the source:
        its first transition uses the stage-flexible feature relationship crop
        without hard-locking the source head geometry.  A reviewed result can
        then become ordinary same-stage continuity evidence.

        This is an evidence-authority decision.  It does not infer an age,
        describe a face, author Provider prose, or classify a scenario.
        """

        professional_kinds = self._professional_identity_derivative_kinds(request, asset)
        if professional_kinds is not None:
            return professional_kinds

        metadata = self._generation_request_metadata(request)
        if (
            metadata.get("professional_anchor_pack_preparation")
            or metadata.get("professional_identity_reference_strategy")
        ):
            return None
        if not self._is_uploaded_truth_source(asset) or asset.get("output_id"):
            return None
        if self._human_realism_age_fidelity(request) != "follow_explicit_prompt":
            return None
        return ("portrait_identity_stage_flexible_feature_crop",)

    def _assert_professional_view_evidence_ready(
        self,
        request: GenerationRequest,
        asset_plan: dict[str, Any],
    ) -> None:
        input_plan = asset_plan.get("provider_input_plan") if isinstance(asset_plan, dict) else {}
        evidence = input_plan.get("view_conditioned_evidence") if isinstance(input_plan, dict) else None
        if not isinstance(evidence, dict) or evidence.get("ready") is not False:
            return
        missing = evidence.get("missing")
        if not missing:
            return
        raise ProviderRuntimeError(
            "Professional supplementary-stage reference evidence is incomplete.",
            provider=self.provider_name,
            detail={
                "failure_code": "professional_view_conditioned_evidence_incomplete",
                "fallback": "blocked",
                "professional_reference_stage": evidence.get("stage"),
                "missing": missing,
            },
        )

    def _professional_view_conditioned_evidence(
        self,
        request: GenerationRequest,
        assets: list[dict[str, Any]],
        reference_assets: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Report the serial view evidence contract without adding inputs.

        Supplementary stages use a pose-aware geometry derivative for the
        immutable root and a feature/pose pair for each reviewed winner. This
        is a readiness record consumed by the shared materializer; it never
        invents missing evidence or changes the hard 2/3/5 input budget.
        """

        metadata = self._generation_request_metadata(request)
        if metadata.get("professional_identity_reference_strategy") != "serial_anchor_pack_root_reuse_v1":
            return None
        stage = str(metadata.get("professional_reference_stage") or "").strip()
        if stage not in {
            "standard_front",
            "left_front_25",
            "three_quarter",
            "profile",
            "right_front_25",
            "reverse_three_quarter",
            "rear_head",
        }:
            return None
        # The front stage keeps the long-standing complementary pair and is
        # admitted by the existing identity truth policy. The new readiness
        # record is only needed where a later view must carry pose evidence.
        if stage == "standard_front":
            return None
        sources: dict[str, dict[str, Any]] = {}
        for item in assets:
            source_id = str(item.get("source_asset_id") or item.get("asset_id") or "").strip()
            scope = str(item.get("identity_evidence_scope") or "").strip()
            if not source_id or not scope:
                continue
            record = sources.setdefault(source_id, {"scopes": [], "derivative_kinds": []})
            if scope not in record["scopes"]:
                record["scopes"].append(scope)
            derivative_kind = str(item.get("derivative_kind") or "").strip()
            if derivative_kind and derivative_kind not in record["derivative_kinds"]:
                record["derivative_kinds"].append(derivative_kind)
        expected: dict[str, list[str]] = {}
        raw_reference_assets = reference_assets or metadata.get("uploaded_assets") or []
        reverse_45_bridge_source_id = self._professional_character_card_reverse_45_bridge_source_id(request)
        framing_source_id = self._professional_character_card_framing_source_id(request)
        for raw_asset in raw_reference_assets:
            if not isinstance(raw_asset, dict):
                continue
            source_id = str(raw_asset.get("asset_id") or raw_asset.get("output_id") or "").strip()
            if not source_id:
                continue
            raw_metadata = raw_asset.get("metadata") if isinstance(raw_asset.get("metadata"), dict) else {}
            generated = self._is_selected_generated_source({**raw_asset, **raw_metadata})
            expected[source_id] = (
                ["pose_geometry"]
                if (
                    generated
                    and stage == "reverse_three_quarter"
                    and source_id == reverse_45_bridge_source_id
                )
                else
                ["pose_geometry"]
                if (
                    generated
                    and stage == "reverse_three_quarter"
                    and source_id != framing_source_id
                )
                else ["feature_detail", "pose_geometry"]
                if generated
                else ["pose_geometry"]
                if stage in {
                    "left_front_25",
                    "three_quarter",
                    "profile",
                    "right_front_25",
                    "reverse_three_quarter",
                    "rear_head",
                }
                else ["feature_detail", "head_geometry"]
            )
        if framing_source_id and framing_source_id in expected and "feature_detail" in expected[framing_source_id]:
            # Character Card later views need one approved full-frame card as
            # a camera-distance/crop reference. It replaces the generated
            # source's second pose crop, keeping the 2/3/5 native budget while
            # making the card-family framing explicit for both Provider and
            # MCP materialization.
            expected[framing_source_id] = ["feature_detail", "card_framing"]
        missing: list[dict[str, Any]] = []
        for source_id, required_scopes in expected.items():
            present = set(sources.get(source_id, {}).get("scopes") or [])
            absent = [scope for scope in required_scopes if scope not in present]
            if absent:
                missing.append({"source_asset_id": source_id, "missing_scopes": absent})
        return {
            "schema_version": "professional_view_conditioned_evidence_v1",
            "strategy": "serial_anchor_pack_root_reuse_v1",
            "stage": stage,
            "reference_budget": {
                "standard_front": 2,
                "left_front_25": 3,
                "three_quarter": 5,
                "profile": 5,
                "right_front_25": 5,
                "reverse_three_quarter": 5,
                "rear_head": 5,
            }[stage],
            "required_source_scopes": expected,
            "admitted_sources": sources,
            "ready": not missing and bool(expected),
            "missing": missing,
        }

    def _is_uploaded_truth_source(self, asset: dict[str, Any]) -> bool:
        source_type = str(asset.get("source_type") or "").lower()
        if "upload" in source_type:
            return True
        if asset.get("asset_ref_id") and not asset.get("output_id"):
            return True
        asset_id = str(asset.get("asset_id") or "").lower()
        return asset_id.startswith("v3_asset") or asset_id.startswith("uploaded")

    @staticmethod
    def _is_doc73_auto_continuity_source(asset: dict[str, Any]) -> bool:
        metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
        binding = asset.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY)
        if not isinstance(binding, dict):
            binding = metadata.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY)
        return isinstance(binding, dict) and binding.get("origin") == "auto_batch_continuity"

    def _is_selected_generated_source(self, asset: dict[str, Any]) -> bool:
        source_type = str(asset.get("source_type") or "").lower()
        if "selected" in source_type or "generated" in source_type:
            return True
        asset_id = str(asset.get("asset_id") or "").lower()
        return bool(asset.get("output_id")) or asset_id.startswith("v3_output")

    def _professional_character_card_full_frame_framing_source(
        self,
        request: GenerationRequest,
        asset: dict[str, Any],
    ) -> bool:
        if not self._is_selected_generated_source(asset):
            return False
        framing_source_id = self._professional_character_card_framing_source_id(request)
        if not framing_source_id:
            return False
        source_id = str(asset.get("output_id") or asset.get("asset_id") or "").strip()
        return bool(source_id and source_id == framing_source_id)

    def _professional_character_card_ordered_generated_reference_ids(self, request: GenerationRequest) -> list[str]:
        metadata = self._generation_request_metadata(request)
        strategy = metadata.get("professional_identity_reference_strategy")
        if strategy not in {
            "serial_anchor_pack_root_reuse_v1",
            "character_card_shared_identity_v1",
            "visual_asset_library_product_model_v1",
        }:
            return []
        if strategy == "serial_anchor_pack_root_reuse_v1" and metadata.get("professional_anchor_capture_scope") != "character_card_face_identity":
            return []
        reference_assets = metadata.get("professional_anchor_reference_assets")
        if not isinstance(reference_assets, list):
            reference_assets = metadata.get("uploaded_assets") if isinstance(metadata.get("uploaded_assets"), list) else []
        ordered_ids: list[str] = []
        for item in reference_assets:
            if not isinstance(item, dict):
                continue
            raw_metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            if not self._is_selected_generated_source({**item, **raw_metadata}):
                continue
            source_id = str(item.get("output_id") or item.get("asset_id") or "").strip()
            if source_id and source_id not in ordered_ids:
                ordered_ids.append(source_id)
        return ordered_ids

    def _professional_character_card_framing_source_id(self, request: GenerationRequest) -> str:
        metadata = self._generation_request_metadata(request)
        if metadata.get("professional_identity_reference_strategy") == "character_card_shared_identity_v1":
            if str(metadata.get("professional_character_card_stage") or "").strip() != "expression_set":
                return ""
            ordered_ids = self._professional_character_card_ordered_generated_reference_ids(request)
            return ordered_ids[0] if ordered_ids else ""
        stage = str(metadata.get("professional_reference_stage") or "").strip()
        if stage not in {
            "left_front_25",
            "three_quarter",
            "profile",
            "right_front_25",
            "reverse_three_quarter",
            "rear_head",
        }:
            return ""
        ordered_ids = self._professional_character_card_ordered_generated_reference_ids(request)
        if not ordered_ids:
            return ""
        return ordered_ids[-1] if stage == "rear_head" else ordered_ids[0]

    def _professional_character_card_reverse_45_bridge_source_id(self, request: GenerationRequest) -> str:
        metadata = self._generation_request_metadata(request)
        if str(metadata.get("professional_reference_stage") or "").strip() != "reverse_three_quarter":
            return ""
        ordered_ids = self._professional_character_card_ordered_generated_reference_ids(request)
        return ordered_ids[-1] if len(ordered_ids) >= 2 else ""

    def _is_product_truth_reference(self, asset: dict[str, Any], *, allow_product_language: bool) -> bool:
        text = self._asset_reference_text(asset)
        if "product" in text or "packaging" in text or "logo" in text or "brand" in text:
            return allow_product_language or "product" in text
        return False

    def _is_nonhuman_truth_reference(self, asset: dict[str, Any]) -> bool:
        role = str(asset.get("role") or "").strip().lower()
        use_policy = str(asset.get("use_policy") or "").strip().lower()
        return role in {"nonhuman_identity_reference", "nonhuman_subject_identity"} or use_policy in {
            "nonhuman_identity_reference",
            "nonhuman_subject_identity",
        }

    def _is_human_truth_reference(
        self,
        asset: dict[str, Any],
        *,
        human_photo_context: bool,
        allow_product_language: bool,
    ) -> bool:
        text = self._asset_reference_text(asset)
        if any(term in text for term in ["portrait", "identity", "face", "character", "person", "human"]):
            return not self._is_product_truth_reference(asset, allow_product_language=allow_product_language)
        return human_photo_context and not allow_product_language and "logo" not in text and "brand" not in text

    def _asset_mentions_structured_appearance(self, asset: dict[str, Any]) -> bool:
        text = self._asset_reference_text(asset)
        terms = [
            "outfit",
            "wardrobe",
            "garment",
            "clothing",
            "dress",
            "robe",
            "collar",
            "sleeve",
            "sash",
            "belt",
            "layer",
            "pattern",
            "embroidery",
            "trim",
            "accessory",
        ]
        return any(term in text for term in terms)

    def _asset_reference_text(self, asset: dict[str, Any]) -> str:
        parts = [
            asset.get("role"),
            asset.get("use_policy"),
            asset.get("strength"),
            asset.get("filename"),
            asset.get("source_type"),
            " ".join(str(item) for item in asset.get("lock_targets", []) if str(item).strip()),
        ]
        metadata = asset.get("metadata") if isinstance(asset.get("metadata"), dict) else {}
        parts.extend(str(value) for value in metadata.values() if isinstance(value, (str, int, float)))
        return " ".join(str(part or "") for part in parts).lower()

    def _truth_layer_provider_role(self, truth_layer: Any, fallback_role: Any) -> str:
        layer = str(truth_layer or "")
        if layer == "portrait_identity_truth":
            return "portrait_identity"
        if layer == "body_proportion_truth":
            return "body_proportion_reference"
        if layer == "nonhuman_subject_identity_truth":
            return "subject_reference"
        if layer in {"product_identity_truth", "structured_appearance_truth"}:
            return "subject_reference"
        return _v1_reference_role(str(fallback_role or "unknown_reference"))

    def _truth_layer_priority(self, truth_layer: Any, asset: dict[str, Any], index: int) -> int:
        layer = str(truth_layer or "")
        source_bonus = 40 if self._is_uploaded_truth_source(asset) else 0
        base = {
            "portrait_identity_truth": 260,
            "body_proportion_truth": 257,
            "nonhuman_subject_identity_truth": 258,
            "product_identity_truth": 255,
            "structured_appearance_truth": 250,
        }.get(layer, 180)
        return base + source_bonus - index

    def _original_reference_priority(self, asset: dict[str, Any], truth_layers: list[str], index: int) -> int:
        source_bonus = 30 if self._is_uploaded_truth_source(asset) else 0
        if any(layer in {"portrait_identity_truth", "nonhuman_subject_identity_truth", "product_identity_truth", "structured_appearance_truth"} for layer in truth_layers):
            return 170 + source_bonus - index
        return (120 if asset.get("strength") == "hard" else 100) + source_bonus - index

    def _truth_layer_constraint(self, truth_layer: Any, asset: dict[str, Any]) -> str:
        layer = str(truth_layer or "")
        filename = asset.get("filename") or asset.get("asset_id") or "uploaded reference"
        if layer == "portrait_identity_truth":
            return (
                f"Reference truth layer from {filename}: exact portrait identity truth. Preserve the same recognizable person, "
                "including face outline width, face width/length ratio, temple-cheek-jaw contour, cheek fullness, eye shape and spacing, "
                "base eye size, eyelid direction, eyebrow arc and thickness, nose-mouth relationship, mouth scale, lip contour family, "
                "jaw/chin direction, midface temperament, natural age impression, body identity direction, and natural skin-tone direction. "
                "The prompt may change expression, gaze, pose, head angle, camera angle, crop, scene, lighting, makeup, and costume, "
                "but must not replace the face with a narrower, sharper, larger-eyed, smaller-mouthed, V-chin, or generic AI beauty model."
            )
        if layer == "nonhuman_subject_identity_truth":
            return (
                f"Reference truth layer from {filename}: exact individual non-human subject identity truth. Preserve stable morphology, "
                "head geometry, body proportions, distinctive markings or pattern, and visible coat, feather, scale, or surface character. "
                "The prompt may change habitat, action, camera, lighting, color treatment, and finish, but must not replace the individual "
                "or use the source habitat, lighting, or whole-image style as an unrequested template."
            )
        if layer == "body_proportion_truth":
            return (
                f"Reference truth layer from {filename}: Professional Body Silhouette body-proportion truth only. "
                "Use only body scale, neck-to-shoulder transition, torso-to-limb proportion, and developmental-stage coherence. "
                "Do not inherit wardrobe, pose, lighting, camera, background, expression, scene, or product identity from this reference."
            )
        if layer == "product_identity_truth":
            return (
                f"Reference truth layer from {filename}: exact product truth. Preserve the same product instance, shape, proportions, material identity, "
                "color identity, packaging silhouette, surface finish, and visible label/logo placement. The scene, crop, camera angle, and lighting may change, "
                "but do not invent a new product or drift label/logo positions."
            )
        if layer == "structured_appearance_truth":
            return (
                f"Reference truth layer from {filename}: exact structured appearance truth. Preserve silhouette, layer order, collar or neckline logic, "
                "sleeve and cuff logic, closure/sash/belt logic, material behavior, transparency family, pattern or embroidery family, trim placement, "
                "and accessory placement while allowing pose, crop, camera, scene, and fabric motion to vary."
            )
        return f"Use {filename} as style and context truth only."

    def _truth_derivative_constraint(self, derivative: dict[str, Any], asset: dict[str, Any]) -> str:
        base = self._truth_layer_constraint(derivative.get("truth_layer"), asset)
        kind = str(derivative.get("derivative_kind") or "")
        if kind == "portrait_identity_crop":
            return (
                "Complementary crop 1 of one single uploaded person, not a separate candidate: use this feature-detail "
                "view for brow-eye geometry, eye shape and spacing, nose bridge/tip/wings, nose-mouth relationship, "
                "philtrum, mouth width, and lip contour. Ignore its hair styling, clothing, background, light, and color grade. "
                + base
            )
        if kind == "portrait_identity_stage_flexible_feature_crop":
            # Brain owns all Provider prose for fresh forward execution.  This
            # derivative changes only which source pixels are authoritative.
            return ""
        if kind == "portrait_identity_geometry_crop":
            return (
                "Complementary crop 2 of the same single uploaded person, not a separate candidate: use this head-geometry "
                "view for forehead-midface-lower-face proportion, temple-cheek-jaw contour, face width/length, cheek volume, "
                "jaw slope, and chin scale. Ignore its hair styling, clothing, background, light, and color grade. "
                + base
            )
        if kind == "portrait_identity_pose_geometry_crop":
            return (
                "View-conditioned geometry evidence of the same single person, not a separate candidate: use it to preserve "
                "the requested head direction, visible ear relationship, forehead-to-midface-to-lower-face plane, cheek-to-jaw "
                "silhouette, chin projection, neck entry, and shoulder/head-axis continuity. It is allowed to carry neutral "
                "pose evidence, but ignore its hair styling, clothing, background, light, color grade, and whole-image style. "
                + base
            )
        if kind == "body_proportion_reference":
            return (
                "Single body-only Professional Character Card evidence input: preserve body scale, neck/shoulder transition, "
                "torso/limb proportion, and developmental-stage body coherence only. Ignore and do not copy its wardrobe, pose, "
                "studio background, lighting, camera, expression, scene, or product appearance. "
                + base
            )
        return base

    def _provider_reference_file_size(self, path: Any) -> int | None:
        try:
            return int(Path(str(path)).stat().st_size)
        except (OSError, TypeError, ValueError):
            return None

    def _provider_reference_asset_summary(self, asset_plan: dict[str, Any]) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for item in asset_plan.get("assets", []) if isinstance(asset_plan, dict) else []:
            if item.get("provider_input_mode") != "reference_image":
                continue
            summaries.append(
                {
                    "asset_id": item.get("asset_id"),
                    "source_asset_id": item.get("source_asset_id") or item.get("asset_id"),
                    "role": item.get("role"),
                    "truth_layer": item.get("reference_truth_layer"),
                    "truth_layers": item.get("truth_layers") or [],
                    "provider_reference_derivative": bool(item.get("provider_reference_derivative")),
                    "derivative_kind": item.get("derivative_kind"),
                    "fallback_to_original": bool(item.get("fallback_to_original")),
                    "identity_color_neutralized": bool(item.get("identity_color_neutralized")),
                    "identity_color_retention": item.get("identity_color_retention"),
                    "identity_outer_color_retention": item.get("identity_outer_color_retention"),
                    "identity_channel_isolation_applied": bool(
                        item.get("identity_channel_isolation_applied")
                    ),
                    "identity_channel_isolation_profile": item.get("identity_channel_isolation_profile"),
                    "identity_face_localization_applied": bool(
                        item.get("identity_face_localization_applied")
                    ),
                    "identity_face_localization_status": item.get(
                        "identity_face_localization_status"
                    ),
                    "identity_nonidentity_pixel_suppression_profile": item.get(
                        "identity_nonidentity_pixel_suppression_profile"
                    ),
                    "identity_prompt_owned_channels": item.get("identity_prompt_owned_channels") or [],
                    "identity_outer_context_softened": bool(item.get("identity_outer_context_softened")),
                    "identity_outer_context_neutralized": bool(
                        item.get("identity_outer_context_neutralized")
                    ),
                    "identity_stage_dependent_contour_suppressed": bool(
                        item.get("identity_stage_dependent_contour_suppressed")
                    ),
                    "identity_source_complexion_authority_suppressed": bool(
                        item.get("identity_source_complexion_authority_suppressed")
                    ),
                    "identity_background_neutralized": bool(item.get("identity_background_neutralized")),
                    "identity_context_reduced_by_tight_crop": bool(
                        item.get("identity_context_reduced_by_tight_crop")
                    ),
                    "identity_gateway_min_edge_px": item.get("identity_gateway_min_edge_px"),
                    "identity_evidence_scope": item.get("identity_evidence_scope"),
                    "identity_evidence_group_id": item.get("identity_evidence_group_id"),
                    "provider_reference_bytes": item.get("provider_reference_bytes"),
                    "filename": item.get("filename"),
                }
            )
        return summaries

    def _generation_prompt(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
        *,
        asset_plan: dict[str, Any] | None = None,
    ) -> str:
        canonical_prompt = self._brain_signed_provider_prompt(request)
        if canonical_prompt:
            # The Brain's approved text is the complete provider instruction.
            # Local code still binds references, canvas and transport options,
            # but it must not append Human Realism, scene, recipe, retry, or
            # any other natural-language fragments after this boundary.
            return canonical_prompt
        prompt = request.prompt_compilation
        asset = request.asset_spec
        layout = request.layout_plan
        user_direction = self._provider_user_direction(request)
        remote_general_contract = self._uses_remote_brain_native_general_contract(request)
        visual_direction = self._provider_visual_direction(request, user_direction=user_direction)
        allow_product_language = self._product_language_allowed(request, reference_assets)
        provider_text_instruction = self._provider_native_text_instruction(
            request,
            product_language_allowed=allow_product_language,
        )
        human_guidance = self._human_photorealism_guidance(request)
        safety_sensitive_person = self._safety_sensitive_person_profile(
            request,
            human_guidance=human_guidance,
        )
        human_photo_context = bool(human_guidance) or self._looks_like_human_photo_request(request)
        reference_channel_contract = self._reference_channel_prompt_guidance(request)
        portrait_identity_contract = self._portrait_bone_structure_prompt_guidance(request)
        # A real General image whose remote Brain plan has been frozen already
        # owns its creative direction.  General's optional suite helpers may
        # describe lineage in the audit trail, but must not re-expand a single
        # Brain-authored image into local camera, role, crop, or scene recipes.
        role_guidance = [] if remote_general_contract else self._mode_role_prompt_guidance(request)
        apparel_construction_guidance = self._apparel_construction_prompt_guidance(request)
        include_supporting_notes = (allow_product_language or len(user_direction) < 180) and not remote_general_contract
        resolved_reference_policy = self._resolved_reference_policy_package(request)
        identity_evidence_prompt = self._identity_evidence_prompt(asset_plan)
        provider_hard_constraints = self._provider_hard_constraints(
            request,
            has_role_guidance=bool(role_guidance),
            has_reference_policy=bool(resolved_reference_policy),
        )
        if remote_general_contract:
            # The lossless user intent and the matched remote shot direction
            # carry the factual visual contract.  Retaining a generic reminder
            # avoids replaying the local prompt compiler's duplicated recipe
            # stack into GPT Image 2.
            provider_hard_constraints = [
                "The user's explicit factual, safety, and negative constraints are mandatory."
            ]
        composed = self._composed_visual_contribution(request) if self._activation_enforced(request) else {}
        composed_prompt = [] if remote_general_contract else self._string_list(composed.get("prompt_additions"))
        if safety_sensitive_person:
            composed_prompt = self._safety_sensitive_framework_fragments(composed_prompt)
        parts = [
            (
                "Create a camera-real, directly usable creative image asset for a human photo, with publishable craft."
                if safety_sensitive_person and human_photo_context and not allow_product_language
                else "Create a camera-real, directly usable creative image asset for a human photo, with publishable craft but no beauty-filter retouch."
                if human_photo_context and not allow_product_language
                else
                "Create a polished, directly usable commercial product image asset."
                if allow_product_language
                else "Create a polished, directly usable creative image asset."
            ),
            (
                "Primary operation: identity-preserving portrait edit. Depict the exact same person shown in the supplied portrait evidence; edit that person's styling and scene instead of casting, averaging, beautifying, or generating a similar-looking new model. Same-person facial geometry outranks generic beauty, premium, delicate, elegant, genre, or style words."
                if identity_evidence_prompt
                else ""
            ),
            self._identity_local_repair_prompt(request),
            f"Visual direction:\n{visual_direction}",
            (
                "Active capability guidance:\n" + "\n".join(f"- {item}" for item in composed_prompt[:24])
                if composed_prompt
                else ""
            ),
            reference_channel_contract,
            portrait_identity_contract,
            identity_evidence_prompt,
            f"Asset purpose: {asset.purpose}" if asset and not remote_general_contract else "",
            (
                "Output goal: create a polished, directly usable image with a clear subject and atmosphere."
                if not remote_general_contract and not allow_product_language and len(user_direction) < 180
                else ""
            ),
            self._asset_canvas_instruction(request, asset),
            "Composition is owned by the LLM creative brief and image provider; use any planning focus only as advisory context, never as fixed coordinates or overlay lanes.",
            "Generate exactly one image; it must be a single complete image frame. Do not create a collage, split screen, contact sheet, storyboard, before-after comparison, duplicated frame, or grid of separate images inside the same output.",
            provider_text_instruction,
            *(
                [
                    "Only preserve text already visible on the supplied product label if it remains in frame; keep it readable and unobscured, and do not translate, rewrite, enlarge, blur, darken, cover, crop, or invent label copy.",
                    "Preserve supplied product facts, visible product identity, logos, label placement, material cues, proportions, and packaging silhouette.",
                ]
                if allow_product_language
                else [
                    (
                        "Preserve the requested subject, scene, style, and mood, plus explicit lighting, composition, and natural proportions."
                        if not remote_general_contract
                        else "Preserve the remote Brain's matched image direction without adding an unrelated scene or subject."
                    ),
                    "Do not add unrelated props, unrelated labels, logos, distracting objects, or objects not requested by the user.",
                ]
            ),
            f"Style notes: {', '.join(prompt.style_notes)}" if include_supporting_notes and prompt.style_notes else "",
            f"Layout notes: {', '.join(prompt.layout_notes)}" if include_supporting_notes and prompt.layout_notes else "",
            f"Hard constraints: {'; '.join(provider_hard_constraints)}" if provider_hard_constraints else "",
            apparel_construction_guidance,
        ]
        if role_guidance:
            parts.append("Role-specific generation contract:\n" + "\n".join(role_guidance))
        mode_quality = {} if remote_general_contract else self._mode_quality_profile(request)
        if mode_quality:
            mode_lines = [
                f"Mode quality: {mode_quality.get('user_visible_label') or mode_quality.get('mode')}",
                "Mode guidance: " + "; ".join(self._string_list(mode_quality.get("prompt_guidance"))[:4]),
            ]
            parts.append("Mode quality contract:\n" + "\n".join(line for line in mode_lines if not line.endswith(": ")))
        if human_guidance or (human_photo_context and not allow_product_language):
            positive = self._string_list(human_guidance.get("positive_prompt_fragments"))
            do_not_inherit = self._string_list(human_guidance.get("reference_do_not_inherit_rules"))
            lines = (
                [
                    "Safety-sensitive person contract: keep the person fully dressed, age-appropriate, family-friendly, and in an ordinary everyday setting.",
                    "Use ordinary activity and full-frame or medium-distance framing; do not introduce intimate framing or change the requested age direction.",
                    "Use natural camera realism through relaxed expression, coherent lighting, clothing materials, and environment; do not add framework micro-detail guidance.",
                    "Human Realism improves rendering quality only and does not override the remote Brain's prompt-owned wardrobe, scene, lighting, camera, or styling decisions.",
                ]
                if safety_sensitive_person
                else
                [
                    "Real-person fidelity: preserve the requested age direction, natural proportions, visible skin texture, and believable hands; never beauty-filter, adultify, or reshape the person.",
                    "Human Realism improves rendering quality only and does not override the remote Brain's prompt-owned wardrobe, scene, lighting, camera, or styling decisions.",
                ]
                if remote_general_contract
                else [
                    "Polish interpretation: camera-ready real-person photography, never beauty-app face reshaping, face slimming, enlarged eyes, V-shaped chin, or skin-blur retouch.",
                    "Attractive realism balance: the reference person's own feature geometry and individual attractiveness are identity-owned; present them through prompt-consistent makeup, expression, camera, light, complexion, and believable texture without facial optimization, whitening, tanning, or beauty-filter remodeling.",
                    "Identity continuity: Human Realism improves rendering only; it never expands reference ownership into hair, wardrobe, lighting, scene, camera, or style.",
                    "Universal complexion and proportion guard: preserve reference or explicit prompt complexion, age direction, and natural head-to-body, neck, shoulder, and upper-body proportions; do not impose demographic lightness, tanning, or beauty-template geometry.",
                    "Batch naturalness: vary expression, gaze, pose, and angle; do not use the same expression as every output.",
                ]
            )
            if safety_sensitive_person:
                positive = self._safety_sensitive_framework_fragments(positive)
                do_not_inherit = self._safety_sensitive_framework_fragments(do_not_inherit)
            if positive:
                lines.append("Photoreal human rendering: " + "; ".join(positive[:4]))
            if do_not_inherit and reference_assets:
                lines.append("Reference cleanup: " + "; ".join(do_not_inherit[:2]))
            if lines:
                parts.append("Human realism contract:\n" + "\n".join(lines))
        closure = self._strong_reference_closure_package(request)
        if closure:
            closure_lines = [
                "Reference strength: " + str(closure.get("reference_strength") or "strong"),
                "Use selected references as identity truth only for their resolved identity channels.",
                "Allow variation: " + "; ".join(self._string_list(closure.get("allowed_variations"))[:4]),
                "Do not drift: " + "; ".join(self._string_list(closure.get("forbidden_drift"))[:4]),
            ]
            parts.append("Selected reference closure:\n" + "\n".join(line for line in closure_lines if not line.endswith(": ")))
        if reference_assets:
            reference_lines = [
                (
                    f"{index + 1}. {asset.get('role') or 'reference'}"
                    f" ({asset.get('strength') or 'normal'}) - {asset.get('filename') or asset.get('asset_id')}"
                )
                for index, asset in enumerate(reference_assets)
            ]
            parts.append("Uploaded reference images must guide the result:\n" + "\n".join(reference_lines))
            conflict_rules = (
                []
                if resolved_reference_policy
                else self._reference_identity_conflict_rules(request, reference_assets)
            )
            if conflict_rules:
                parts.append("Uploaded portrait reference priority:\n" + "\n".join(conflict_rules[:6]))
            if not self._resolved_reference_policy_package(request):
                strong_reference_rules = []
                for asset in reference_assets:
                    use_policy = str(asset.get("use_policy") or asset.get("role") or "")
                    if "product" in use_policy:
                        strong_reference_rules.append(
                            "Preserve the selected product identity instead of inventing a new product; keep existing label/logo details readable and unobscured when visible."
                        )
                    elif "identity" in use_policy or human_photo_context:
                        strong_reference_rules.append(
                            "Use the portrait reference as same-person identity truth while the current prompt controls hair, makeup, wardrobe, lighting, scene, camera, mood, and style."
                        )
                    elif "brand" in use_policy:
                        strong_reference_rules.append("Preserve selected brand asset colors, symbol shape, and placement logic.")
                if strong_reference_rules:
                    parts.append("Strong reference rules: " + " ".join(dict.fromkeys(strong_reference_rules)))
            truth_prompt = self._reference_truth_prompt(
                request,
                reference_assets,
                allow_product_language=allow_product_language,
                human_photo_context=human_photo_context,
            )
            if truth_prompt:
                parts.append(truth_prompt)
        retry_guidance = self._retry_prompt_guidance(request)
        if retry_guidance:
            parts.append("Retry repair guidance: " + " ".join(retry_guidance))
        negative_guidance = self._provider_negative_guidance(request)
        if negative_guidance:
            parts.append(f"Avoid: {negative_guidance}")
        return self._provider_prompt_for_delivery(
            "\n".join(part for part in parts if str(part or "").strip()),
            protected_user_direction=user_direction,
        )

    def _apparel_construction_prompt_guidance(self, request: GenerationRequest) -> str:
        """Materialize only the frozen garment facts from the resolved ledger."""

        if not self._activation_enforced(request):
            return ""
        ledger = self._resolved_constraint_ledger(request)
        projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
        package = projection.get("apparel_construction") if isinstance(projection, dict) else None
        if not isinstance(package, dict) or not package.get("applies"):
            return ""
        facts = package.get("facts")
        if not isinstance(facts, list):
            return ""
        labels = {
            "product_silhouette": "silhouette and proportion",
            "product_pattern_registration": "print or pattern placement and scale",
            "product_layer_topology": "layer order and transparency or mesh topology",
            "product_construction_detail": "seams, hems, trim, fastenings, and accessory placement",
            "product_material_response": "material weight and surface response",
            "product_drape_behavior": "fold, tension, gravity, and drape behavior",
        }
        lines: list[str] = []
        for fact in facts:
            if not isinstance(fact, dict):
                continue
            values = self._string_list(fact.get("values"))
            label = labels.get(str(fact.get("channel") or ""))
            if label and values:
                strength = str(fact.get("strength") or "soft")
                action = "Preserve" if strength == "hard" else "Keep materially consistent" if strength == "strong" else "Treat as a soft supplied signal for"
                lines.append(f"- {action} {label}: {'; '.join(values)}")
        if not lines:
            return ""
        lines.append("These are garment construction facts only; the current brief still owns pose, expression, camera, scene, lighting, mood, and styling unless separately constrained.")
        return "Garment construction truth:\n" + "\n".join(lines)

    def _identity_local_repair_prompt(self, request: GenerationRequest) -> str:
        if not bool(request.metadata.get("identity_local_repair_active")):
            return ""
        if self._safety_sensitive_person_profile(request):
            # A face-local micro-repair is an optional shared quality path.
            # It must not turn a safety-sensitive person request into an
            # anatomy/identity-detail edit.  The ordinary Provider policy and
            # final review gates remain authoritative.
            return ""
        return (
            "Identity-local repair operation: image 1 is the current generated canvas and its transparent mask is the only repair region. "
            "Restore the uploaded person's face width/length, forehead-midface-lower-face proportion, brow-eye geometry, eye spacing, "
            "nose-mouth relationship, cheek-jaw contour, and chin scale inside that region. Preserve the canvas outside the mask and keep "
            "its prompt-owned makeup direction, expression, hairstyle, wardrobe, pose, scene, lighting, camera, mood, and finish. Do not "
            "cast a new model, face-slim, enlarge eyes, sharpen the chin, copy source hair, or copy the source scene."
        )

    def _identity_evidence_prompt(self, asset_plan: dict[str, Any] | None) -> str:
        assets = asset_plan.get("assets", []) if isinstance(asset_plan, dict) else []
        identity_assets = [
            item
            for item in assets
            if item.get("reference_truth_layer") == "portrait_identity_truth"
            and item.get("provider_input_mode") == "reference_image"
        ]
        scopes = {
            str(item.get("identity_evidence_scope") or "")
            for item in identity_assets
            if item.get("identity_evidence_scope")
        }
        if not {"feature_detail", "head_geometry"}.issubset(scopes):
            return ""
        source_ids = _dedupe(
            [str(item.get("source_asset_id") or "") for item in identity_assets if item.get("source_asset_id")]
        )
        if len(source_ids) != 1:
            return ""
        return "\n".join(
            [
                "Portrait identity evidence:",
                "The two portrait reference images are complementary crops of one single uploaded person, not two people and not alternative identities.",
                "Use the feature-detail crop for brow-eye, eye spacing, nose-mouth, philtrum, mouth width, and lip-contour relationships.",
                "Use the head-geometry crop for face width/length, forehead-midface-lower-face proportion, temple-cheek-jaw contour, cheek volume, jaw slope, and chin scale.",
                "Fuse both crops into the same-person identity. Do not average them into a generic beauty face, and do not inherit their hair styling, clothing, background, lighting, or color grade unless the reference-channel policy explicitly assigns that channel.",
            ]
        )

    def _provider_user_direction(self, request: GenerationRequest) -> str:
        ledger = self._resolved_constraint_ledger(request) if self._activation_enforced(request) else {}
        projection = ledger.get("provider_projection") if isinstance(ledger, dict) else {}
        raw = str(
            projection.get("protected_user_intent")
            if isinstance(projection, dict) and projection.get("protected_user_intent")
            else request.metadata.get("normalized_input")
            or request.metadata.get("user_input")
            or ""
        ).strip()
        if not raw:
            return ""
        positive, _explicit_negative = split_positive_and_negative_prompt(raw)
        value = str(positive or raw)
        if not self._product_language_allowed(request, []):
            value = strip_negated_product_phrases(value)
        return " ".join(value.split()).strip()

    def _provider_visual_direction(self, request: GenerationRequest, *, user_direction: str) -> str:
        remote_direction = self._remote_brain_native_general_direction(request)
        if remote_direction:
            lines = [f"User request (verbatim): {user_direction}"] if user_direction else []
            lines.append(f"Remote Central Brain image direction: {remote_direction}")
            return "\n".join(lines)
        if not user_direction:
            return str(request.prompt_compilation.visual_prompt or "").strip()
        lines = [f"User request (verbatim): {user_direction}"]
        llm_brain = request.metadata.get("llm_brain") if isinstance(request.metadata.get("llm_brain"), dict) else {}
        guidance = llm_brain.get("prompt_guidance") if isinstance(llm_brain.get("prompt_guidance"), dict) else {}
        if llm_brain.get("llm_used"):
            refinements = self._provider_brain_refinement_clauses(
                str(guidance.get("optimized_direction") or ""),
                user_direction=user_direction,
            )
            if refinements:
                lines.append("Brain-refined visual decisions: " + "; ".join(refinements[:4]))
        elif len(user_direction) < 180:
            refinements = self._provider_brain_refinement_clauses(
                str(request.prompt_compilation.visual_prompt or ""),
                user_direction=user_direction,
            )
            if refinements:
                lines.append("Provider-neutral refined direction: " + "; ".join(refinements[:4]))
        if len(user_direction) < 180:
            style_notes = self._string_list(guidance.get("style_notes"))
            if style_notes:
                lines.append("Brain-refined style: " + "; ".join(_dedupe(style_notes)[:4]))
        consistency = " ".join(str(guidance.get("consistency_strategy") or "").split()).strip()
        if consistency and not self._provider_text_overlaps_user(consistency, user_direction):
            lines.append("Project continuity decision: " + consistency)
        return "\n".join(lines)

    def _uses_remote_brain_native_general_contract(self, request: GenerationRequest) -> bool:
        """Recognize the real-image General path that must stay LLM-first."""

        metadata = dict(request.metadata or {})
        scenario_id = str(
            metadata.get("scenario_id")
            or request.generation_plan.metadata.get("scenario_id")
            or ""
        ).strip()
        if scenario_id != "general_creative" or not bool(metadata.get("require_real_images")):
            return False
        llm_brain = metadata.get("llm_brain")
        if not isinstance(llm_brain, dict) or not llm_brain.get("llm_used") or llm_brain.get("fallback_used"):
            return False
        plan = llm_brain.get("image_set_plan")
        return bool(isinstance(plan, dict) and self._string_list(plan.get("shot_plan")))

    def _remote_brain_native_general_direction(self, request: GenerationRequest) -> str:
        if not self._uses_remote_brain_native_general_contract(request):
            return ""
        metadata = dict(request.metadata or {})
        llm_brain = metadata.get("llm_brain") if isinstance(metadata.get("llm_brain"), dict) else {}
        plan = llm_brain.get("image_set_plan") if isinstance(llm_brain.get("image_set_plan"), dict) else {}
        directions = self._string_list(plan.get("shot_plan"))
        try:
            output_index = int(metadata.get("output_index") or request.generation_plan.metadata.get("output_index") or 0)
        except (TypeError, ValueError):
            output_index = 0
        if output_index < 0 or output_index >= len(directions):
            return ""
        return directions[output_index]

    def _provider_brain_refinement_clauses(self, value: str, *, user_direction: str) -> list[str]:
        text = " ".join(str(value or "").split()).strip()
        if not text:
            return []
        clauses = re.split(r"(?<=[.!?。！？])\s*|\s*[;；]\s*", text)
        selected: list[str] = []
        generic_fragments = (
            "create a professionally polished image set for",
            "create a commercially polished image set for",
            "use clean composition",
            "no generated text overlays",
        )
        for clause in clauses:
            clean = " ".join(str(clause or "").split()).strip(" .;；")
            if not clean:
                continue
            lowered = clean.lower()
            if any(marker in lowered for marker in generic_fragments):
                continue
            if self._provider_text_overlaps_user(clean, user_direction):
                continue
            if clean not in selected:
                selected.append(clean)
            if len(selected) >= 4:
                break
        return selected

    def _provider_text_overlaps_user(self, value: str, user_direction: str) -> bool:
        def semantic_key(text: str) -> str:
            return "".join(character.lower() for character in str(text or "") if character.isalnum())

        value_key = semantic_key(value)
        user_key = semantic_key(user_direction)
        if not value_key or not user_key:
            return False
        if value_key in user_key or user_key in value_key:
            return True
        if len(value_key) >= 24:
            windows = [value_key[index : index + 24] for index in range(0, len(value_key) - 23, 12)]
            return bool(windows) and sum(1 for window in windows if window in user_key) >= max(1, len(windows) // 2)
        return False

    def _provider_negative_guidance(self, request: GenerationRequest) -> str:
        raw_user = str(request.metadata.get("normalized_input") or request.metadata.get("user_input") or "")
        _positive, explicit_negative = split_positive_and_negative_prompt(raw_user)
        llm_brain = request.metadata.get("llm_brain") if isinstance(request.metadata.get("llm_brain"), dict) else {}
        guidance = llm_brain.get("prompt_guidance") if isinstance(llm_brain.get("prompt_guidance"), dict) else {}
        brain_negative = self._string_list(guidance.get("negative_prompt_addons"))[:8]
        human_guidance = self._human_photorealism_guidance(request)
        human_negative = self._string_list(human_guidance.get("negative_prompt_fragments"))[:8]
        compiled_negative = [
            part.strip()
            for part in str(request.prompt_compilation.negative_prompt or "").replace("，", ",").split(",")
            if part.strip()
        ]
        safety_sensitive_person = self._safety_sensitive_person_profile(
            request,
            human_guidance=human_guidance,
        )
        if safety_sensitive_person:
            brain_negative = self._safety_sensitive_framework_fragments(brain_negative)
            human_negative = []
            compiled_negative = self._safety_sensitive_framework_fragments(compiled_negative)
        approved_literals = self._provider_native_text_literals(request)
        framework_negative: list[str] = []
        priority_markers = (
            "identity",
            "face",
            "skin",
            "watermark",
            "text",
            "collage",
            "split screen",
            "contact sheet",
            "distorted",
            "artifact",
            "unrelated",
            "unrequested",
            "clutter",
        )
        for value in compiled_negative:
            value = self._text_safe_negative_constraint(value, approved_literals)
            if any(marker in value.lower() for marker in priority_markers):
                framework_negative.append(value)
            if len(framework_negative) >= 18:
                break
        return ", ".join(_dedupe([*explicit_negative, *brain_negative, *human_negative, *framework_negative]))

    def _reference_truth_prompt(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
        *,
        allow_product_language: bool,
        human_photo_context: bool,
    ) -> str:
        package = self._reference_truth_package(
            request,
            reference_assets,
            allow_product_language=allow_product_language,
            human_photo_context=human_photo_context,
        )
        sources = package.get("sources") if isinstance(package, dict) else {}
        if not isinstance(sources, dict) or not sources:
            return ""
        lines = [
            "Reference truth layering contract:",
            "Uploaded truth sources remain identity-critical for their assigned channels; selected generated references never override uploaded truth or a new explicit prompt.",
        ]
        if any("portrait_identity_truth" in self._string_list(item.get("truth_layers")) for item in sources.values()):
            age_fidelity = self._human_realism_age_fidelity(request)
            lines.append(
                (
                    "Portrait identity truth: preserve the same person's identity-critical face geometry and feature relationships; when the current prompt explicitly owns an age direction, do not inherit the source person's apparent age or body maturity as an additional lock. The current prompt owns the requested age, hair, makeup, wardrobe, camera, scene, light, mood, and style unless another frozen channel explicitly locks them."
                    if age_fidelity == "follow_explicit_prompt"
                    else
                    "Portrait identity truth: preserve the same person's face geometry, feature relationships, and age continuity; the current prompt still owns hair, makeup, wardrobe, camera, scene, light, mood, and style unless explicitly locked."
                )
            )
            lines.append(
                "Same-person identity is stricter than same archetype; same archetype is not enough."
            )
            lines.append(
                "Forbidden portrait drift: generic AI beauty replacement, face slimming, enlarged eyes, V-chin distortion, new age or ethnicity direction, or a merely similar model."
            )
        if any("nonhuman_subject_identity_truth" in self._string_list(item.get("truth_layers")) for item in sources.values()):
            lines.append(
                "Non-human subject identity truth: preserve the referenced individual's stable morphology, head geometry, body proportions, distinctive markings or pattern, and visible coat, feather, scale, or surface character; the current prompt owns habitat, action, camera, lighting, color treatment, and finish."
            )
            lines.append(
                "Do not replace the individual with a generic subject or inherit the source habitat, lighting, or whole-image style by default."
            )
        if any("product_identity_truth" in self._string_list(item.get("truth_layers")) for item in sources.values()):
            lines.append(
                "Product identity truth: preserve product shape, proportions, material, color, packaging silhouette, surface finish, and visible label/logo placement while scene and camera may vary."
            )
        if any("structured_appearance_truth" in self._string_list(item.get("truth_layers")) for item in sources.values()):
            lines.append(
                "Structured appearance truth: preserve silhouette, layer order, neckline, sleeve/cuff, closure, material, pattern/trim, and accessory placement while pose, camera, scene, and fabric motion may vary."
            )
        return "\n".join(lines)

    def _human_realism_age_fidelity(self, request: GenerationRequest) -> str:
        """Read the existing typed age policy for legacy prompt compatibility.

        This is not a local age classifier and it never authors a creative
        transition. Modern enforced requests use the Brain-signed canonical
        prompt before this compatibility materializer; this helper only keeps
        the historical reference-truth line from contradicting an already
        resolved ``age_fidelity`` value.
        """

        guidance = self._human_photorealism_guidance(request)
        metadata = guidance.get("metadata") if isinstance(guidance, dict) else {}
        if not isinstance(metadata, dict):
            return ""
        plugin = metadata.get("human_realism_plugin")
        plugin = plugin if isinstance(plugin, dict) else {}
        profile = plugin.get("universal_rendering_profile")
        if not isinstance(profile, dict):
            profile = metadata.get("universal_rendering_profile")
        return str(profile.get("age_fidelity") or "").strip().lower() if isinstance(profile, dict) else ""

    def _provider_prompt_for_delivery(self, raw_prompt: str, *, protected_user_direction: str = "") -> str:
        raw_prompt = str(raw_prompt or "").strip()
        if not raw_prompt:
            return ""
        normalized_prompt = "\n".join(self._normalised_unique_prompt_lines(raw_prompt)).strip()
        configured_max = self._transport_prompt_char_cap() or self.max_provider_prompt_chars or self.provider_prompt_target_chars
        internal_budget = 6000
        max_chars = min(configured_max, len(protected_user_direction) + internal_budget) if protected_user_direction else min(configured_max, internal_budget)
        if max_chars <= 0 or len(normalized_prompt) <= max_chars:
            return normalized_prompt
        return self._compact_provider_prompt(
            normalized_prompt,
            max_chars=max_chars,
            protected_user_direction=protected_user_direction,
        )

    def _transport_prompt_char_cap(self) -> int:
        try:
            from app.config import settings

            return max(0, int(getattr(settings, "openai_image_transport_max_prompt_chars", 0) or 0))
        except (ImportError, TypeError, ValueError):
            return 0

    def _assert_canonical_prompt_fits_transport(
        self,
        prompt: str,
        *,
        request: GenerationRequest | None = None,
    ) -> None:
        """Fail closed instead of compacting a Brain-signed renderer prompt."""

        llm_brain = request.metadata.get("llm_brain") if request is not None else None
        llm_brain = llm_brain if isinstance(llm_brain, dict) else {}
        audit = llm_brain.get("audit") if isinstance(llm_brain.get("audit"), dict) else {}
        unified_policy = audit.get("unified_prompt_compression_policy_revision") == V3_UNIFIED_PROMPT_COMPRESSION_POLICY_REV
        configured_limit = self._transport_prompt_char_cap()
        if unified_policy:
            if configured_limit and configured_limit < V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_HARD_LIMIT_CHARS:
                raise ProviderRuntimeError(
                    "The selected image route cannot satisfy the unified canonical prompt contract.",
                    provider=self.provider_name,
                    detail={
                        "failure_code": "canonical_provider_prompt_transport_capability_unsupported",
                        "fallback": "blocked",
                        "configured_transport_limit_chars": configured_limit,
                        "required_transport_limit_chars": V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_HARD_LIMIT_CHARS,
                    },
                )
            limit = V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_HARD_LIMIT_CHARS
        else:
            limit = configured_limit or self.max_provider_prompt_chars or self.provider_prompt_target_chars
        try:
            prompt_utf8_bytes = len(str(prompt).encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise ProviderRuntimeError(
                "The approved canonical Provider prompt is not valid UTF-8.",
                provider=self.provider_name,
                detail={
                    "failure_code": "canonical_provider_prompt_invalid_utf8",
                    "fallback": "blocked",
                    "prompt_chars": len(str(prompt)),
                },
            ) from exc
        safe_utf8_limit = (
            V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_SAFE_UTF8_BYTES
            if unified_policy and limit == V3_UNIFIED_PROMPT_TRANSPORT_REQUIRED_HARD_LIMIT_CHARS
            else limit * 4
        )
        if len(prompt) <= limit and prompt_utf8_bytes <= safe_utf8_limit:
            return
        raise ProviderRuntimeError(
            "The approved canonical Provider prompt exceeds the configured transport limit.",
            provider=self.provider_name,
            detail={
                "failure_code": "canonical_provider_prompt_exceeds_transport_limit",
                "fallback": "blocked",
                "prompt_chars": len(prompt),
                "prompt_utf8_bytes": prompt_utf8_bytes,
                "transport_limit_chars": limit,
                "transport_safe_utf8_bytes": safe_utf8_limit,
            },
        )

    def _provider_prompt_audit(
        self,
        prompt: str,
        protected_user_direction: str,
        *,
        prompt_source: str = "legacy_local_materializer",
        user_direction_integrity: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        prompt = str(prompt or "")
        user_chars = len(str(protected_user_direction or ""))
        internal_chars = max(0, len(prompt) - user_chars)
        literal_user_direction_in_prompt = bool(
            not protected_user_direction or str(protected_user_direction) in prompt
        )
        semantic_status = str((user_direction_integrity or {}).get("status") or "").strip().lower()
        semantic_user_direction_verified = (
            prompt_source == "remote_brain_canonical"
            and semantic_status in {"preserved", "rewritten"}
        )
        return {
            "user_direction_chars": user_chars,
            "internal_guidance_chars": internal_chars,
            "final_provider_prompt_chars": len(prompt),
            "internal_guidance_target_chars": 6000,
            "prompt_budget_warning": internal_chars > 6000,
            "prompt_source": prompt_source,
            "protected_sections": [
                *(["user_direction"] if protected_user_direction else []),
                *(["identity_operation"] if "Primary operation:" in prompt else []),
                *(["reference_channel_policy"] if "Reference channel policy:" in prompt else []),
                *(["identity_repair_delta"] if "Identity-local repair operation:" in prompt else []),
            ],
            # Doc293 makes the Brain's signed semantic decision authoritative
            # for canonical prompts. Literal substring containment remains a
            # diagnostic, not a semantic acceptance rule.
            "user_direction_lossless": bool(
                semantic_user_direction_verified
                if prompt_source == "remote_brain_canonical"
                else literal_user_direction_in_prompt
            ),
            "user_direction_literal_in_prompt": literal_user_direction_in_prompt,
            "user_direction_semantic_status": semantic_status or "unverified",
        }

    @staticmethod
    def _brain_canonical_provider_record(request: GenerationRequest) -> dict[str, Any] | None:
        """Select the verified Brain record for the current output lane.

        Prompt text and its integrity receipt must come from the same
        output-index binding. Keeping this selector shared prevents the
        provider prompt path and its audit path from disagreeing on a
        multi-output batch.
        """

        metadata = request.metadata if isinstance(request.metadata, dict) else {}
        llm_brain = metadata.get("llm_brain")
        if not isinstance(llm_brain, dict):
            return None
        records = llm_brain.get("canonical_provider_prompts")
        if not isinstance(records, list):
            return None
        generation_plan = getattr(request, "generation_plan", None)
        generation_metadata = getattr(generation_plan, "metadata", None)
        generation_metadata = generation_metadata if isinstance(generation_metadata, dict) else {}
        raw_index = generation_metadata.get("output_index", metadata.get("output_index", 0))
        # Output position is a server-owned integer binding. Coercing a
        # string, float, or bool here can select a different Brain receipt
        # than the frozen generation lane and breaks prompt/audit closure.
        if type(raw_index) is not int or raw_index < 0:
            return None
        output_index = raw_index + 1
        integrity_required = ProductionImageGenerationProvider._brain_user_direction_integrity_required(
            request,
            llm_brain=llm_brain,
        )
        audit = llm_brain.get("audit") or {}
        if not isinstance(audit, dict):
            return None
        if "suite_source_digest" in audit or "prompt_source_digest" in audit or (
            integrity_required and audit.get("variation_execution_contract_required") is True
            and audit.get("variation_execution_receipts_signed") is False
        ):
            return ProductionImageGenerationProvider._source_bound_record(
                request, llm_brain, audit, records, output_index,
            )
        matches = [
            item
            for item in records
            if isinstance(item, dict)
            and type(item.get("output_index")) is int
            and item.get("output_index") == output_index
            and isinstance(item.get("prompt"), str) and item["prompt"].strip()
            and item.get("review_status") == "approved"
            and (
                not integrity_required
                or ProductionImageGenerationProvider._valid_user_direction_integrity(
                    item.get("user_direction_integrity")
                )
            )
        ]
        if len(matches) != 1:
            return None
        return matches[0]

    @staticmethod
    def _source_bound_record(
        request: GenerationRequest, brain: dict[str, Any], audit: dict[str, Any],
        records: list[Any], output_index: int,
    ) -> dict[str, Any] | None:
        """Verify the whole frozen batch, including any source-backed omissions."""
        metadata = ProductionImageGenerationProvider._generation_request_metadata(request)
        count = metadata.get("requested_image_count")
        if (
            metadata.get("scenario_id") != "general_creative" or metadata.get("template_id") != "general_template"
            or type(count) is not int or count != len(records) or not 1 <= output_index <= count
            or brain.get("llm_used") is not True or brain.get("fallback_used") is not False
            or audit.get("remote_canonical_provider_prompts_received") is not True
            or audit.get("brain_source_projection_required") is not True
            or audit.get("brain_source_projection_contract_version") != V3_BRAIN_SOURCE_PROJECTION_CONTRACT_REV
            or audit.get("brain_source_projection_receipts") != ["valid"] * count
        ):
            return None
        suite = "prompt_source_digest" not in audit
        allowed = {
            (note.get("output_index"), note["field"])
            for note in safe_prompt_validation(audit.get("prompt_validation"))
            if note["action"] == "accepted"
        }
        if not suite and (not allowed or "suite_source_digest" in audit):
            return None
        binding = metadata.get("variation_mode_binding")
        if count > 1 or (suite and binding) or audit.get("variation_execution_contract_required") is True:
            mode = "delivery_suite" if suite else audit.get("prompt_source_mode")
            if (
                not mode or not isinstance(binding, dict) or binding.get("effective_mode") != mode
                or not binding.get("contract_digest")
                or binding["contract_digest"] != audit.get("variation_execution_contract_digest")
                or audit.get("variation_execution_contract_required") is not True
                or (suite and audit.get("variation_execution_receipts_signed") is not False)
            ):
                return None
        digest = audit.get("suite_source_digest" if suite else "prompt_source_digest")
        if suite and "suite_source_digest" not in audit:
            # Earlier frozen suites stored per-row validity plus a mode binding,
            # but no separate copy of the common source digest in the audit.
            if count < 2:
                return None
            first = records[0].get("source_projection_receipt") if isinstance(records[0], dict) else None
            digest = first.get("source_digest") if isinstance(first, dict) else None
        for position, row in enumerate(records, 1):
            if (
                not isinstance(row, dict) or type(row.get("output_index")) is not int
                or row["output_index"] != position
                or not isinstance(row.get("prompt"), str) or not row["prompt"].strip()
            ):
                return None
            if row.get("review_status") != "approved" and not (
                (position, "review_status") in allowed and row.get("review_status") in (None, "pending")
            ):
                return None
            if not suite:
                direction = row.get("user_direction_integrity")
                if not (direction is None and (position, "user_direction_integrity") in allowed):
                    if not ProductionImageGenerationProvider._valid_user_direction_integrity(direction):
                        return None
                if audit.get("variation_execution_contract_required") is True:
                    receipt = row.get("variation_execution_receipt")
                    if receipt is None and (position, "variation_execution_receipt") in allowed:
                        if audit.get("variation_execution_receipts_signed") is not False:
                            return None
                    elif not (
                        isinstance(receipt, dict) and type(receipt.get("output_index")) is int
                        and receipt["output_index"] == position
                        and receipt.get("contract_version") == binding.get("contract_version")
                        and receipt.get("contract_digest") == audit["variation_execution_contract_digest"]
                        and receipt.get("status") in ("approved", "rewritten")
                        and receipt.get("owner") == "remote_v3_llm_brain"
                    ):
                        return None
            valid, _ = validate_brain_source_projection_receipt(
                row, required=True, expected_digest=digest,
                expected_output_index=position, expected_requested_image_count=count,
            )
            if not valid or not validate_unified_prompt_record(row, required=True)[0]:
                return None
        return records[output_index - 1]

    @staticmethod
    def _valid_user_direction_integrity(value: Any) -> dict[str, Any] | None:
        """Return a valid Brain integrity receipt without coercing fields."""

        if not isinstance(value, dict):
            return None
        if (
            value.get("contract_version") != "v3_user_direction_integrity_v1"
            or value.get("owner") != "remote_v3_llm_brain"
            or value.get("status") not in ("preserved", "rewritten")
        ):
            return None
        return dict(value)

    @staticmethod
    def _brain_user_direction_integrity_required(
        request: GenerationRequest,
        *,
        llm_brain: dict[str, Any],
    ) -> bool:
        """Require integrity for complete real-image prompts, not slot deltas."""

        metadata = request.metadata if isinstance(request.metadata, dict) else {}
        audit = llm_brain.get("audit") if isinstance(llm_brain.get("audit"), dict) else {}
        if metadata.get("require_lossless_user_direction") is True:
            return True
        if audit.get("user_direction_integrity_required") is True:
            return True
        if not ProductionImageGenerationProvider._requires_brain_signed_provider_prompt(request):
            return False
        # Character-card slot-delta prompts intentionally have a narrower
        # scope and are governed by their slot receipt instead of the
        # complete user-direction receipt.
        return not (
            audit.get("character_card_slot_delta_recovery_used") is True
            or audit.get("reference_led_slot_delta_decision_required") is True
        )

    @staticmethod
    def _brain_user_direction_integrity(request: GenerationRequest) -> dict[str, Any]:
        record = ProductionImageGenerationProvider._brain_canonical_provider_record(request)
        if (
            record and record.get("source_projection_receipt") and not record.get("user_direction_integrity")
            and ProductionImageGenerationProvider._brain_user_direction_integrity_required(
                request, llm_brain=request.metadata["llm_brain"],
            )
        ):
            return {"status": "source_bound"}
        integrity = ProductionImageGenerationProvider._valid_user_direction_integrity(
            record.get("user_direction_integrity") if isinstance(record, dict) else None
        )
        return integrity or {}

    def _brain_signed_provider_prompt(self, request: GenerationRequest) -> str:
        """Return the one exact provider prompt signed by the remote Brain.

        This is intentionally a narrow read of already-frozen metadata.  It
        never concatenates a local fallback clause, strips a phrase, or turns
        a missing record into a locally compiled substitute.  ScenarioRuntime
        rejects LLM-first work before it reaches the provider when this record
        is absent or has the wrong cardinality.
        """

        llm_brain = request.metadata.get("llm_brain")
        if not isinstance(llm_brain, dict):
            return ""
        audit = llm_brain.get("audit") if isinstance(llm_brain.get("audit"), dict) else {}
        unified_policy_required = (
            audit.get("unified_prompt_compression_policy_revision")
            == V3_UNIFIED_PROMPT_COMPRESSION_POLICY_REV
        )
        record = self._brain_canonical_provider_record(request)
        if record is None:
            return ""
        if unified_policy_required:
            valid, _reason, _decision = validate_unified_prompt_record(record, required=True)
            if not valid:
                return ""
        return str(record.get("prompt") or "")

    @staticmethod
    def _requires_brain_signed_provider_prompt(request: GenerationRequest) -> bool:
        """Identify a normalized real-image contract without guessing intent.

        Legacy read-only diagnostics may still inspect archived prompt
        compilation records, but new real-image contracts are marked by the
        immutable runtime flags or an enforced normalized intent and must fail
        before local materialization can supply executable wording.
        """

        metadata = ProductionImageGenerationProvider._generation_request_metadata(request)
        if bool(metadata.get("require_real_images") or metadata.get("real_image_generation")):
            return True
        normalized = metadata.get("normalized_v3_job_intent")
        envelope = metadata.get("capability_execution_envelope")
        plan = envelope.get("activation_plan") if isinstance(envelope, dict) else None
        return bool(
            isinstance(normalized, dict)
            and isinstance(plan, dict)
            and str(plan.get("activation_mode") or "").lower() == "enforced"
        )

    def _provider_hard_constraints(
        self,
        request: GenerationRequest,
        *,
        has_role_guidance: bool,
        has_reference_policy: bool,
    ) -> list[str]:
        values = self._string_list(request.prompt_compilation.hard_constraints)
        retained: list[str] = []
        generic_prefixes = (
            "use the v3-owned generation strategy",
            "generated subject, scene, style, and mood must match the user request",
            "preserve the user's detailed scene literally",
            "each generated output must be one single complete image frame",
            "each output is one single complete image frame",
            "preserve the user's requested subject and usage scenario",
            "do not change the core subject identity",
            "follow the planned suite roles",
            "follow active project reference images",
            "keep confirmed style:",
        )
        role_prefixes = (
            "follow the role-specific output direction",
            "do not repeat another planned role",
            "role difference requirement",
            "same recognizable person direction",
            "same body identity direction",
            "prompt-directed hair, wardrobe, and lighting",
            "preserve broad face shape",
            "allow expression, gaze, pose, crop",
            "identity consistency must come from stable traits",
        )
        reference_prefixes = (
            "current prompt owns its explicit visual channels",
            "reference v3_asset",
            "preserve underlying face geometry",
            "follow the current prompt for hair styling",
            "do not copy the reference image's original lighting",
            "uploaded person identity has highest priority",
            "prompt person descriptors guide styling",
            "preserve same-person bone structure",
            "keep facial features attractive",
            "realism must not make the face less beautiful",
            "keep clean attractive eyebrow design",
            "\u4fdd\u6301\u540c\u4e00\u4eba\u7269\u53ef\u8bc6\u522b\u8138\u90e8\u7ed3\u6784",
            "\u4e0d\u5f97\u6539\u53d8\u4e94\u5b98\u6bd4\u4f8b",
            "\u4e0d\u5f97\u590d\u5236\u53c2\u8003\u56fe\u539f\u59cb\u6574\u4f53\u98ce\u683c",
        )
        for value in values:
            lowered = value.lower().strip()
            if lowered.startswith("avoid:"):
                continue
            if lowered.startswith(generic_prefixes):
                continue
            if has_role_guidance and lowered.startswith(role_prefixes):
                continue
            if has_reference_policy and lowered.startswith(reference_prefixes):
                continue
            if lowered.startswith("\u4e0d\u5f97\u751f\u6210\u6587\u5b57"):
                continue
            retained.append(value)
        return _dedupe(retained)

    def _reference_identity_conflict_rules(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
    ) -> list[str]:
        if not reference_assets:
            return []
        if self._product_language_allowed(request, reference_assets):
            return []
        if not (self._human_photorealism_guidance(request) or self._looks_like_human_photo_request(request)):
            return []
        prompt_text = " ".join(
            str(value or "")
            for value in [
                request.prompt_compilation.visual_prompt,
                request.prompt_compilation.negative_prompt,
                " ".join(request.prompt_compilation.hard_constraints or []),
            ]
        )
        strict_face_terms = [
            "different face",
            "new face",
            "replace face",
            "change identity",
            "\u6362\u8138",
            "\u6362\u4e00\u4e2a\u4eba",
            "\u6539\u6210\u53e6\u4e00\u4e2a\u4eba",
        ]
        lower = prompt_text.lower()
        reference_policy_package = self._resolved_reference_policy_package(request)
        effective_owners = (
            reference_policy_package.get("effective_channel_owners")
            if isinstance(reference_policy_package.get("effective_channel_owners"), dict)
            else {}
        )
        wardrobe_owner = str(effective_owners.get("wardrobe_structure") or "")
        structured_appearance = wardrobe_owner.startswith("reference:") and wardrobe_owner.rsplit(":", 1)[-1] in {
            "hard",
            "medium",
        }
        rules = [
            "The uploaded portrait reference has higher priority for identity than generic beauty words in the written prompt.",
            "Generic beauty, mood, wardrobe, and scene wording must not replace facial feature relationships from the uploaded portrait identity truth.",
            "Preserve the same recognizable person: face outline width, face width/length ratio, temple-cheek-jaw contour, cheek fullness, eye shape and spacing, base eye size, nose-mouth relationship, mouth scale, lip contour family, jaw/chin direction, age impression, body type, and natural skin-tone direction.",
            (
                "Allow the prompt to change pose, expression, gaze, camera angle, scene, lighting, crop, and limited fabric motion; do not redesign the core appearance asset unless the user explicitly asks for a new one."
                if structured_appearance
                else "Allow the prompt to change pose, expression, gaze, camera angle, scene, lighting, crop, and wardrobe styling unless the user explicitly asks for exact copy."
            ),
            "Do not force a new facial geometry, narrower/sharper face, V-shaped chin, enlarged eyes, smaller mouth, new ethnicity, new age band, darker/tanned skin, or generic AI-beauty face just because the prompt asks for a mood, outfit, styling change, or location.",
        ]
        if any(term in lower or term in prompt_text for term in strict_face_terms):
            rules.append("If the prompt explicitly asks to replace the identity, follow only when it is clear; otherwise keep the uploaded reference identity.")
        return rules

    def _compact_provider_prompt(
        self,
        raw_prompt: str,
        *,
        max_chars: int | None = None,
        protected_user_direction: str = "",
    ) -> str:
        lines = self._normalised_unique_prompt_lines(raw_prompt)
        if not lines:
            return ""
        protected_indexes: set[int] = set()
        critical_prefixes = (
            "Create ",
            "Primary operation: identity-preserving portrait edit",
            "Identity-local repair operation:",
            "Reference channel policy:",
            "Doc93 channel rule:",
            "Current prompt owns",
            "Do not copy the reference image's original lighting",
            "Portrait identity contract:",
            "Reference inheritance boundary:",
            "Same person under changed styling",
            "Bone structure to preserve:",
            "Facial-feature relationships to preserve:",
            "Styling may change; preserve the reference face",
            "Forbidden identity drift:",
            "Do not inherit from source reference:",
            "Identity hero selection:",
            "Allowed identity-safe variation:",
            "Structured appearance lock:",
            "Portrait identity evidence:",
            "The two portrait reference images are complementary crops",
            "Use the feature-detail crop",
            "Use the head-geometry crop",
            "Fuse both crops into the same-person identity",
            "Generate exactly one image; it must be a single complete image frame",
            "Render user-approved literal text",
            "No literal copy is preselected",
            "Do not invent marketing text",
            "The final provider-rendered image must contain no added visible text",
            "Preserve the requested subject, scene, style, and mood",
            # These labels are the shared, ledger-backed garment truth
            # contract.  They are dynamic fact values, not a recipe: once
            # declared hard/strong truth reaches the provider boundary, prompt
            # compaction must not silently erase it.
            "Garment construction truth:",
            "- Preserve silhouette and proportion:",
            "- Preserve print or pattern placement and scale:",
            "- Preserve layer order and transparency or mesh topology:",
            "- Preserve seams, hems, trim, fastenings, and accessory placement:",
            "- Keep materially consistent material weight and surface response:",
            "- Keep materially consistent fold, tension, gravity, and drape behavior:",
            "These are garment construction facts only;",
        )
        for index, line in enumerate(lines):
            if line.startswith(critical_prefixes):
                protected_indexes.add(index)
        if protected_user_direction:
            for index, line in enumerate(lines):
                if line.startswith("User request (verbatim):") or protected_user_direction in line:
                    protected_indexes.add(index)
                    if index > 0 and lines[index - 1] == "Visual direction:":
                        protected_indexes.add(index - 1)
        protected_lines = [line for index, line in enumerate(lines) if index in protected_indexes]
        body: list[tuple[int, int, str]] = []
        avoid: list[tuple[int, int, str]] = []
        for index, line in enumerate(lines):
            if index in protected_indexes:
                continue
            clipped = self._clip_prompt_line(line, self._provider_prompt_line_limit(line))
            priority = self._provider_prompt_priority(line)
            item = (priority, index, clipped)
            if priority >= 90:
                avoid.append(item)
            else:
                body.append(item)

        if max_chars is None:
            max_chars = self.max_provider_prompt_chars
        if max_chars is None or max_chars <= 0:
            return str(raw_prompt or "").strip()
        protected_text = "\n".join(protected_lines)
        if len(protected_text) >= max_chars:
            return protected_text
        avoid_budget = min(700, max(450, max_chars // 5))
        selected = self._fit_prompt_lines(
            sorted(body, key=lambda item: (item[0], item[1])),
            max_chars=max_chars - len(protected_text) - (1 if protected_text else 0) - avoid_budget,
        )
        used_text = "\n".join([*protected_lines, *selected])
        remaining = max_chars - len(used_text) - (1 if used_text else 0)
        selected.extend(
            self._fit_prompt_lines(
                sorted(avoid, key=lambda item: (item[0], item[1])),
                max_chars=max(0, remaining),
            )
        )
        selected_values = set(selected)
        selected_by_index = {
            index: value
            for _priority, index, value in [*body, *avoid]
            if value in selected_values
        }
        compacted = "\n".join(
            line if index in protected_indexes else selected_by_index[index]
            for index, line in enumerate(lines)
            if index in protected_indexes or index in selected_by_index
        ).strip()
        if len(compacted) <= max_chars:
            return compacted
        return protected_text or compacted[: max_chars - 1].rstrip() + "..."

    def _normalised_unique_prompt_lines(self, raw_prompt: str) -> list[str]:
        lines: list[str] = []
        seen: set[str] = set()
        for raw_line in str(raw_prompt or "").splitlines():
            line = " ".join(str(raw_line or "").split()).strip()
            if not line:
                continue
            key = line.lower()
            if key in seen:
                continue
            seen.add(key)
            lines.append(line)
        return lines

    def _fit_prompt_lines(self, items: list[tuple[int, int, str]], *, max_chars: int) -> list[str]:
        if max_chars <= 0:
            return []
        selected: list[str] = []
        used = 0
        for _priority, _index, line in items:
            if not line:
                continue
            extra = len(line) + (1 if selected else 0)
            if used + extra <= max_chars:
                selected.append(line)
                used += extra
                continue
            remaining = max_chars - used - (1 if selected else 0)
            if remaining >= 80:
                selected.append(self._clip_prompt_line(line, remaining))
            break
        return selected

    def _provider_prompt_priority(self, line: str) -> int:
        lowered = line.lower()
        if line.startswith("Create ") or line.startswith("Visual direction:"):
            return 0
        if line.startswith("Primary operation:") or line.startswith("Identity-local repair operation:"):
            return 0
        if "doc90" in lowered or "advanced reference priority" in lowered or "doc93" in lowered or "reference channel policy" in lowered:
            return 0
        if "doc88 prompt truth" in lowered or "doc88 balance contract" in lowered:
            return 0
        if "portrait identity contract" in lowered or "bone-structure identity" in lowered:
            return 1
        if line.startswith("Reference truth layering contract") or line.startswith("Uploaded portrait reference priority"):
            return 0
        if "portrait identity truth" in lowered or "same-person identity is stricter" in lowered:
            return 1
        if "human realism" in lowered or "photoreal human" in lowered or "universal complexion" in lowered:
            return 1
        if "attractive realism" in lowered or "identity continuity" in lowered or "subject identity" in lowered:
            return 1
        if (
            line.startswith("Generate exactly one")
            or line.startswith("Render user-approved literal text")
            or line.startswith("No literal copy is preselected")
            or line.startswith("Do not invent marketing text")
            or line.startswith("The final provider-rendered image must contain no added visible text")
            or line.startswith("Preserve the requested subject, scene, style, and mood")
        ):
            return 4
        if line.startswith("Role-specific generation contract") or line.startswith("Mode:") or line.startswith("This image role:"):
            return 3
        if line.startswith("Purpose:") or line.startswith("Required shot:") or line.startswith("Suite director rules:"):
            return 3
        if "strict visual" in lowered or "mode quality" in lowered or "pass conditions" in lowered:
            return 4
        if "reference" in lowered or line.startswith("Keep:") or line.startswith("Allow variation:") or line.startswith("Do not drift:"):
            return 5
        if line.startswith("Avoid:") or lowered.startswith("do not:") or " avoid:" in lowered:
            return 90
        return 20

    def _provider_prompt_line_limit(self, line: str) -> int:
        if line.startswith("Visual direction:"):
            return 1200
        if line.startswith("Avoid:"):
            return 700
        if "Doc90" in line or "advanced reference priority" in line or "Doc93" in line or "Reference channel policy" in line:
            return 900
        if line.startswith("Reference truth layering contract") or "portrait identity truth" in line:
            return 760
        if "Human realism" in line or "Photoreal human" in line or "Identity continuity" in line:
            return 520
        if "Reference inheritance boundary" in line:
            return 720
        if "Portrait identity" in line or "bone-structure" in line:
            return 700
        if "Strict visual" in line or "Suite director rules" in line or "Subject identity" in line:
            return 420
        if "reference" in line.lower():
            return 420
        return 360

    def _clip_prompt_line(self, line: str, max_chars: int) -> str:
        value = str(line or "").strip()
        if max_chars <= 0 or len(value) <= max_chars:
            return value
        return value[: max(1, max_chars - 3)].rstrip(" ,;") + "..."

    def _reference_channel_prompt_guidance(self, request: GenerationRequest) -> str:
        package = self._resolved_reference_policy_package(request)
        if not package:
            return ""
        prompt_rules = self._string_list(package.get("provider_prompt_rules"))
        selected_rules: list[str] = []
        for marker in (
            "current prompt owns",
            "preserve underlying face geometry",
        ):
            match = next((rule for rule in prompt_rules if marker in rule.lower()), None)
            if match and match not in selected_rules:
                selected_rules.append(match)
        channel_rules = [
            rule
            for rule in prompt_rules
            if "current-prompt-owned" in rule.lower()
        ]
        for rule in channel_rules:
            if rule not in selected_rules:
                selected_rules.append(rule)
        fallback_markers = (
            ("do not copy the reference image's original lighting",)
            if channel_rules
            else (
                "follow the current prompt",
                "do not copy the reference image's original lighting",
            )
        )
        for marker in fallback_markers:
            match = next((rule for rule in prompt_rules if marker in rule.lower()), None)
            if match and match not in selected_rules:
                selected_rules.append(match)
        effective_owners = package.get("effective_channel_owners")
        owner_lines = []
        if isinstance(effective_owners, dict):
            owner_lines = [
                f"{channel}={str(owner).rsplit(':', 1)[-1]}"
                for channel, owner in effective_owners.items()
                if str(owner or "").startswith("reference:")
            ]
        lines = [
            "Doc93 reference-channel contract: reference images may influence only their assigned channels.",
            *(f"Doc93 channel rule: {rule}" for rule in selected_rules[:10]),
            "Effective reference-owned channels: " + "; ".join(owner_lines[:10]) if owner_lines else "",
        ]
        return "Reference channel policy:\n" + "\n".join(line for line in lines if line)

    def _portrait_bone_structure_prompt_guidance(self, request: GenerationRequest) -> str:
        if self._activation_enforced(request) and not self._active_capability(request, "portrait_identity"):
            return ""
        role_plan = self._role_specific_generation_plan(request)
        plan_metadata = role_plan.get("metadata") if isinstance(role_plan.get("metadata"), dict) else {}
        cluster = self._visual_cluster(request)
        lock = plan_metadata.get("portrait_bone_structure_lock")
        if not isinstance(lock, dict) or not lock.get("applies"):
            lock = cluster.get("portrait_bone_structure_lock") if isinstance(cluster.get("portrait_bone_structure_lock"), dict) else {}
        styling = plan_metadata.get("styling_delta_policy")
        if not isinstance(styling, dict) or not styling.get("applies"):
            styling = cluster.get("styling_delta_policy") if isinstance(cluster.get("styling_delta_policy"), dict) else {}
        reference_policy = plan_metadata.get("portrait_reference_influence_policy")
        if not isinstance(reference_policy, dict) or not reference_policy.get("applies"):
            reference_policy = (
                cluster.get("portrait_reference_influence_policy")
                if isinstance(cluster.get("portrait_reference_influence_policy"), dict)
                else {}
            )
        balance_policy = plan_metadata.get("portrait_reference_balance_policy")
        if not isinstance(balance_policy, dict) or not balance_policy.get("applies"):
            balance_policy = (
                cluster.get("portrait_reference_balance_policy")
                if isinstance(cluster.get("portrait_reference_balance_policy"), dict)
                else {}
            )
        if not isinstance(lock, dict) or not lock.get("applies"):
            return ""
        prompt_rules = self._string_list(lock.get("prompt_rules"))
        bone_traits = self._string_list(lock.get("stable_bone_traits"))
        feature_traits = self._string_list(lock.get("stable_feature_relationships"))
        allowed = self._string_list(lock.get("allowed_surface_changes"))
        forbidden = self._string_list(lock.get("forbidden_geometry_drift"))
        styling_rules = self._string_list(styling.get("prompt_rules")) if isinstance(styling, dict) else []
        reference_rules = (
            self._string_list(reference_policy.get("prompt_rules")) if isinstance(reference_policy, dict) else []
        )
        blocked_channels = (
            self._string_list(reference_policy.get("blocked_reference_channels"))
            if isinstance(reference_policy, dict)
            else []
        )
        prompt_owned = (
            self._string_list(reference_policy.get("prompt_owned_channels")) if isinstance(reference_policy, dict) else []
        )
        prompt_truth_rules = (
            self._string_list(balance_policy.get("current_prompt_truth_rules")) if isinstance(balance_policy, dict) else []
        )
        compact_negatives = (
            self._string_list(balance_policy.get("compact_negative_guidance")) if isinstance(balance_policy, dict) else []
        )
        approved_anchor_rules = (
            self._string_list(balance_policy.get("approved_visual_anchor_rules")) if isinstance(balance_policy, dict) else []
        )
        approved_anchor_rule = next(
            (rule for rule in approved_anchor_rules if "positive visual direction anchors" in rule.lower()),
            approved_anchor_rules[0] if approved_anchor_rules else "",
        )
        selected_bone_traits = _dedupe(bone_traits[:6])
        selected_feature_traits = _dedupe(feature_traits[:7])
        lines = [
            "Doc88 balance contract: keep current prompt mood, uploaded identity truth, and approved visual direction together."
            if balance_policy
            else "",
            *prompt_truth_rules[:1],
            "Reference inheritance boundary: Identity comes from the reference; direction comes from the prompt."
            if reference_rules
            else "",
            *reference_rules[:1],
            approved_anchor_rule,
            "Prompt-owned channels: " + "; ".join(prompt_owned[:8]) if prompt_owned else "",
            "Do not inherit from source reference: " + "; ".join(blocked_channels[:8]) if blocked_channels else "",
            "Same person under changed styling; not a similar-looking new model.",
            "Same-person identity is stricter than same archetype; same archetype is not enough.",
            "Styling may change; preserve the reference face without redesigning the face.",
            *prompt_rules[:1],
            "Bone structure to preserve: " + "; ".join(selected_bone_traits) if selected_bone_traits else "",
            "Facial-feature relationships to preserve: " + "; ".join(selected_feature_traits) if selected_feature_traits else "",
            "Allowed surface styling changes: " + "; ".join(allowed[:5]) if allowed else "",
            "Forbidden identity drift: " + "; ".join(_dedupe([*compact_negatives[:3], *forbidden[:7]])) if forbidden else "",
            "Styling scope: " + "; ".join(styling_rules[:1]) if styling_rules else "",
        ]
        return "Portrait identity contract:\n" + "\n".join(line for line in lines if line)

    def _mode_role_prompt_guidance(self, request: GenerationRequest) -> list[str]:
        recipe = self._mode_role_recipe(request)
        role_plan = self._role_specific_generation_plan(request)
        if not recipe:
            role_recipes = role_plan.get("role_recipes") if isinstance(role_plan.get("role_recipes"), list) else []
            recipe = next((dict(item) for item in role_recipes if isinstance(item, dict)), {})
        if not recipe:
            return []
        policy = self._mode_execution_policy(request)
        lines = [
            f"Mode: {policy.get('mode') or recipe.get('metadata', {}).get('mode') or 'delivery_suite'}",
            f"This image role: {recipe.get('label') or recipe.get('role_key')}",
            f"Purpose: {recipe.get('purpose')}" if recipe.get("purpose") else "",
            (
                f"Required shot: {self._role_prompt_pressure_for_provider(str(recipe.get('prompt_pressure') or ''))}"
                if recipe.get("prompt_pressure")
                else ""
            ),
            f"Shot family: {recipe.get('shot_family')}" if recipe.get("shot_family") else "",
            f"Camera distance: {recipe.get('camera_distance')}" if recipe.get("camera_distance") else "",
            f"Angle: {recipe.get('angle_rule')}" if recipe.get("angle_rule") else "",
            f"Crop/layout: {recipe.get('crop_rule')}" if recipe.get("crop_rule") else "",
            f"Scene: {recipe.get('scene_rule')}" if recipe.get("scene_rule") else "",
            f"Role difference rule: {policy.get('role_difference_requirement')}" if policy.get("role_difference_requirement") else "",
        ]
        keep = self._string_list(recipe.get("must_keep_rules"))
        avoid = self._string_list(recipe.get("must_not_rules"))
        variation_axes = self._string_list(recipe.get("variation_axes"))
        metadata = recipe.get("metadata") if isinstance(recipe.get("metadata"), dict) else {}
        role_lanes = [
            ("Role expression lane", metadata.get("expression_lane")),
            ("Role gaze lane", metadata.get("gaze_lane")),
            ("Role pose lane", metadata.get("pose_lane")),
            ("Role gesture lane", metadata.get("gesture_lane")),
            ("Role subject scale", metadata.get("subject_scale_lane")),
            ("Role scene depth", metadata.get("scene_depth_lane")),
            ("Clone avoidance", metadata.get("clone_avoidance_rule")),
        ]
        if variation_axes:
            lines.append("Role variation axes: " + "; ".join(variation_axes[:8]))
        for label, value in role_lanes:
            text = str(value or "").strip()
            if text:
                lines.append(f"{label}: {text}")
        plan_prompt_additions = self._string_list(role_plan.get("prompt_additions"))
        if plan_prompt_additions:
            concise_additions: list[str] = []
            for marker in (
                "doc90 person priority",
                "doc90 conflict rule",
                "doc90 identity geometry",
                "output 1 must serve the role",
            ):
                value = next((item for item in plan_prompt_additions if marker in item.lower()), "")
                concise = self._role_prompt_pressure_for_provider(value)
                if concise and concise not in concise_additions:
                    concise_additions.append(concise)
            if concise_additions:
                lines.append("Suite director rules: " + "; ".join(concise_additions))
        plan_metadata = role_plan.get("metadata") if isinstance(role_plan.get("metadata"), dict) else {}
        identity_plan = plan_metadata.get("identity_hero_selection_plan") if isinstance(plan_metadata, dict) else {}
        if isinstance(identity_plan, dict) and identity_plan.get("applies"):
            identity_rules = self._string_list(identity_plan.get("prompt_additions"))
            if identity_rules:
                lines.append("Identity hero selection: " + "; ".join(identity_rules[:2]))
        subject_identity_card = plan_metadata.get("subject_identity_card") if isinstance(plan_metadata, dict) else {}
        if isinstance(subject_identity_card, dict) and subject_identity_card.get("applies"):
            keep_rules = self._string_list(subject_identity_card.get("identity_keep_rules"))
            feature_rules = self._string_list(subject_identity_card.get("facial_feature_integrity_rules"))
            realism_rules = self._string_list(subject_identity_card.get("beautiful_realism_rules"))
            appearance_rules = self._string_list(subject_identity_card.get("appearance_structure_rules"))
            allowed_variations = self._string_list(subject_identity_card.get("allowed_variations"))
            forbidden_drift = self._string_list(subject_identity_card.get("forbidden_drift"))
            if keep_rules or feature_rules:
                lines.append("Subject identity card: " + "; ".join([*keep_rules[:1], *feature_rules[:1]]))
            if realism_rules:
                lines.append("Beautiful realism balance: " + "; ".join(realism_rules[:1]))
            if appearance_rules:
                selected_appearance = _dedupe(
                    [
                        *appearance_rules[:1],
                        *[rule for rule in appearance_rules if "pattern family" in rule.lower()][:1],
                    ]
                )
                lines.append("Structured appearance lock: " + "; ".join(selected_appearance))
            if allowed_variations:
                lines.append("Allowed identity-safe variation: " + "; ".join(allowed_variations[:4]))
            if forbidden_drift:
                lines.append("Identity drift to avoid: " + "; ".join(forbidden_drift[:3]))
        strict_policy = plan_metadata.get("strict_visual_review_policy") if isinstance(plan_metadata, dict) else {}
        if isinstance(strict_policy, dict) and strict_policy.get("applies"):
            strict_rules = self._string_list(strict_policy.get("prompt_additions"))
            if strict_rules:
                selected_strict = [
                    strict_rules[index]
                    for index in (0, 2, 3)
                    if index < len(strict_rules)
                ]
                lines.append("Strict visual review rules: " + "; ".join(selected_strict))
            pass_conditions = self._string_list(strict_policy.get("pass_conditions"))
            if pass_conditions:
                lines.append("Strict visual pass conditions: " + "; ".join(_dedupe([pass_conditions[0], pass_conditions[-1]])))
            negative_rules = self._string_list(strict_policy.get("negative_additions"))
            if negative_rules:
                priority_negative_rules = [
                    rule
                    for rule in negative_rules
                    if rule
                    in {
                        "poreless glass-like skin",
                        "oily shiny face",
                        "nose-tip highlight",
                        "silicone face",
                        "over-smoothed skin",
                        "plastic texture",
                        "generic AI beauty identity",
                        "same type but different person",
                        "style changed face geometry",
                        "3D render",
                        "generic stock photo finish",
                        "overprocessed HDR finish",
                    }
                ]
                lines.append("Strict visual avoid: " + "; ".join(_dedupe(priority_negative_rules)))
        if keep:
            lines.append("Keep: " + "; ".join(keep[:3]))
        if avoid:
            approved_literals = self._provider_native_text_literals(request)
            lines.append(
                "Do not: "
                + "; ".join(
                    self._text_safe_negative_constraint(value, approved_literals)
                    for value in avoid[:3]
                )
            )
        return [line for line in lines if str(line or "").strip()]

    def _role_prompt_pressure_for_provider(self, value: str) -> str:
        text = " ".join(str(value or "").split()).strip()
        for marker in (
            "Use a real-photo portrait atom stack:",
            "Real-camera imperfection should win over beauty-app polish",
            "; real camera photograph",
        ):
            if marker in text:
                text = text.split(marker, 1)[0].rstrip(" ;.")
        return text

    def _concise_module_prompt_line(self, value: str, *, max_items: int = 4) -> str:
        line = " ".join(str(value or "").split()).strip()
        heading, separator, body = line.partition(":")
        if not separator:
            return line
        items = [item.strip() for item in body.split(";") if item.strip()]
        return f"{heading}: {'; '.join(items[:max_items])}" if items else line

    def _negative_constraints(self, request: GenerationRequest) -> list[str]:
        allow_product_language = self._product_language_allowed(request, [])
        approved_literals = self._provider_native_text_literals(request)
        human_guidance = self._human_photorealism_guidance(request)
        safety_sensitive_person = self._safety_sensitive_person_profile(
            request,
            human_guidance=human_guidance,
        )
        values = [
            "new visible text",
            "invented captions",
            "typography overlays",
            "infographic icons",
            "claim badges",
            "bottom feature strips",
            "unreadable text",
            "fake brand marks",
            "watermarks",
            "signatures",
            "AI-generated marks",
            "cluttered composition",
            "collage",
            "split screen",
            "multi-panel layout",
            "contact sheet",
            "storyboard",
            "before-after comparison",
            "duplicated frames",
            "grid of separate images inside one output",
        ]
        if allow_product_language:
            values.extend(["unsupported product claims", "distorted product identity"])
        else:
            values.extend(
                [
                    "unrelated props",
                    "unrelated labels",
                    "unrequested distracting objects",
                ]
            )
        if request.prompt_compilation.negative_prompt:
            values.extend(part.strip() for part in request.prompt_compilation.negative_prompt.split(",") if part.strip())
        retry_patch = self._retry_patch(request)
        if not safety_sensitive_person:
            values.extend(self._string_list(retry_patch.get("negative_additions")))
            values.extend(self._string_list(retry_patch.get("negative_prompt_additions")))
            values.extend(self._string_list(retry_patch.get("object_removal_instruction")))
            values.extend(self._string_list(retry_patch.get("artifact_repair")))
        role_recipe = self._mode_role_recipe(request)
        values.extend(self._string_list(role_recipe.get("negative_pressure")))
        values.extend(self._string_list(role_recipe.get("must_not_rules")))
        role_plan = self._role_specific_generation_plan(request)
        values.extend(self._string_list(role_plan.get("negative_additions")))
        if not safety_sensitive_person:
            values.extend(self._string_list(human_guidance.get("negative_prompt_fragments")))
        closure = self._strong_reference_closure_package(request)
        if not safety_sensitive_person:
            values.extend(self._string_list(closure.get("negative_prompt_rules")))
        mode_quality = self._mode_quality_profile(request)
        values.extend(self._string_list(mode_quality.get("negative_guidance")))
        if self._activation_enforced(request) and not safety_sensitive_person:
            values.extend(
                self._string_list(self._composed_visual_contribution(request).get("negative_additions"))
            )
        return list(
            dict.fromkeys(
                self._text_safe_negative_constraint(value, approved_literals)
                for value in values
                if value
            )
        )

    def _retry_prompt_guidance(self, request: GenerationRequest) -> list[str]:
        retry_patch = self._retry_patch(request)
        if retry_patch and self._safety_sensitive_person_profile(request):
            # Retain a meaningful repair direction without serializing
            # vision issue codes or anatomy/beauty micro-detail wording.
            return [
                "Keep the established age-appropriate, fully dressed, family-friendly everyday context and supplied reference channels. "
                "Improve only overall photographic naturalness, clothing-material clarity, and scene coherence; do not add intimate framing or change the requested age direction."
            ]
        guidance: list[str] = []
        prompt_additions = self._string_list(retry_patch.get("prompt_additions"))
        if prompt_additions:
            guidance.append("Improve: " + "; ".join(prompt_additions))
        identity = self._string_list(retry_patch.get("identity_reinforcement"))
        if identity:
            guidance.append("Keep identity: " + "; ".join(identity))
        product = self._string_list(retry_patch.get("product_reinforcement"))
        if product:
            guidance.append("Keep product: " + "; ".join(product))
        composition = self._string_list(retry_patch.get("composition_repair"))
        if composition:
            guidance.append("Fix composition: " + "; ".join(composition))
        artifacts = self._string_list(retry_patch.get("artifact_repair"))
        if artifacts:
            guidance.append("Fix artifacts: " + "; ".join(artifacts))
        removals = self._string_list(retry_patch.get("object_removal_instruction"))
        if removals:
            guidance.append("Remove: " + "; ".join(removals))
        references = self._string_list(retry_patch.get("reference_requirements"))
        if references:
            guidance.append("Strengthen references: " + "; ".join(references))
        return guidance

    def _product_language_allowed(self, request: GenerationRequest, reference_assets: list[dict[str, Any]]) -> bool:
        if self._activation_enforced(request):
            return self._active_capability(request, "product_identity")
        asset = request.asset_spec
        return product_language_allowed(
            template_id=request.metadata.get("template_id"),
            scenario_id=request.metadata.get("scenario_id"),
            industry=request.metadata.get("industry"),
            asset_type=asset.asset_type if asset else None,
            platform=asset.platform if asset else None,
            user_input=request.metadata.get("user_input"),
            metadata=request.metadata,
            uploaded_assets=request.metadata.get("uploaded_assets", []),
            reference_assets=[*request.metadata.get("reference_assets", []), *reference_assets],
        )

    def _provider_native_text_instruction(
        self,
        request: GenerationRequest,
        *,
        product_language_allowed: bool,
    ) -> str:
        """Express text intent to the image provider without a local overlay contract."""

        notes = request.prompt_compilation.provider_notes
        policy = str(notes.get("provider_native_text_policy") or request.prompt_compilation.text_policy or "")
        approved = self._provider_native_text_literals(request)
        if policy == "provider_native_text_forbidden" or bool(notes.get("model_text_forbidden")):
            reference_text_clause = (
                "Existing product-label evidence may remain only when supplied by the reference."
                if product_language_allowed
                else "Existing reference text may remain only when supplied by the reference."
            )
            return (
                "The final provider-rendered image must contain no added visible text, captions, badges, or claims. "
                f"Check the final pixels for text artifacts; {reference_text_clause}"
            )
        if approved:
            literals = "; ".join(f'"{value}"' for value in approved)
            return (
                f"Render user-approved literal text exactly once as part of this single complete image: {literals}. "
                "Choose typography and placement from the creative brief, generate it in the image pixels, add no extra generated text, "
                "and never create a local overlay, footer strip, or fixed text lane."
            )
        if policy == "provider_native_text_optional":
            return (
                "No literal copy is preselected. Let the LLM creative brief decide whether in-image text materially improves the requested image; "
                "do not use a canned promotional phrase, unsupported claim, watermarks, signatures, AI-generated marks, or external overlay. "
                "Any chosen text must be generated in the final image pixels and reviewed there."
            )
        prohibited = (
            "marketing copy, captions, badges, seals, watermarks, signatures, AI-generated marks, or product claims"
            if product_language_allowed
            else "marketing copy, captions, badges, seals, watermarks, signatures, AI-generated marks, or unsupported claims"
        )
        return (
            f"Do not invent {prohibited}. If the user explicitly requests in-image text, "
            "render it directly in this complete provider-generated image rather than using a local overlay."
        )

    def _provider_native_text_literals(self, request: GenerationRequest) -> list[str]:
        notes = request.prompt_compilation.provider_notes
        raw_text = notes.get("provider_native_text")
        values = raw_text if isinstance(raw_text, list) else [raw_text]
        return list(dict.fromkeys(str(value).strip() for value in values if str(value or "").strip()))

    def _text_safe_negative_constraint(self, value: str, approved_literals: list[str]) -> str:
        """Keep generic no-text safeguards from negating approved literal copy."""

        text = str(value or "").strip()
        if not text or not approved_literals:
            return text
        normalized = " ".join(text.lower().replace("-", " ").split())
        conflicting = {
            "new visible text",
            "visible text",
            "do not add visible text",
            "do not add any visible text",
            "unintended generated text",
        }
        if normalized in conflicting:
            return "extra generated text beyond the approved literal"
        return text

    def _looks_like_human_photo_request(self, request: GenerationRequest) -> bool:
        if self._activation_enforced(request):
            return self._active_capability(request, "human_realism")
        recipe = self._mode_role_recipe(request)
        metadata = recipe.get("metadata") if isinstance(recipe.get("metadata"), dict) else {}
        if str(metadata.get("subject_type") or "").strip().lower() == "character":
            return True
        text = " ".join(
            [
                str(request.metadata.get("user_input") or ""),
                str(request.prompt_compilation.visual_prompt or ""),
                str(request.asset_spec.purpose if request.asset_spec else ""),
                str(recipe.get("purpose") or ""),
                str(recipe.get("prompt_pressure") or ""),
            ]
        ).lower()
        english_terms = (
            "portrait",
            "human photo",
            "real person",
            "person",
            "woman",
            "girl",
            "man",
            "model",
            "face",
            "beauty photo",
            "fashion photo",
            "editorial photo",
        )
        chinese_terms = (
            "\u4eba\u50cf",
            "\u771f\u4eba",
            "\u5199\u771f",
            "\u6444\u5f71",
            "\u6a21\u7279",
            "\u7f8e\u5973",
            "\u4eba\u7269",
            "\u5973\u751f",
            "\u5973\u5b69",
            "\u8138",
        )
        return any(
            re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text) for term in english_terms
        ) or any(term in text for term in chinese_terms)

    def _scene_for_request(self, request: GenerationRequest) -> str | None:
        if request.layout_plan and request.layout_plan.background_strategy:
            return request.layout_plan.background_strategy
        if request.asset_spec:
            return request.asset_spec.purpose
        return None

    def _composition_for_request(self, request: GenerationRequest) -> str | None:
        layout = request.layout_plan
        if not layout:
            return None
        notes = [layout.product_area.position, *layout.visual_hierarchy]
        return ", ".join(item for item in notes if item)

    def _group_count_for_request(self, request: GenerationRequest) -> int:
        raw = (
            request.metadata.get("requested_image_count")
            or request.generation_plan.metadata.get("requested_image_count")
            or 2
        )
        try:
            return max(1, int(raw))
        except (TypeError, ValueError):
            return 2

    def _general_format_layout_render_spec(self, request: GenerationRequest) -> dict[str, str | None]:
        """Resolve the current output's typed General format target.

        The role recipe is useful for local planning, but it is not a
        renderer authority on an enforced request.  Only the validated,
        output-index-bound variation contract may choose a per-output canvas.
        Missing or historical contracts deliberately return no override and
        leave the existing job-level size path untouched.
        """

        metadata = self._generation_request_metadata(request)
        if (
            str(metadata.get("scenario_id") or "").strip() != "general_creative"
            or str(metadata.get("template_id") or "").strip() != "general_template"
        ):
            return {}
        # A Boolean compatibility marker is not enough to authorize a new
        # renderer canvas. The live route must be enforced so that
        # ``_visual_cluster`` reads the resolved ledger projection rather than
        # a mutable request payload.
        if not self._activation_enforced(request):
            return {}
        cluster = self._visual_cluster(request)
        raw_contract = cluster.get("variation_execution_contract") if isinstance(cluster, dict) else None
        if not isinstance(raw_contract, dict):
            mode_source = str(metadata.get("variation_mode_source") or "").strip().lower()
            explicit_mode_sources = [
                metadata.get("variation_mode_override"),
                metadata.get("variation_execution_mode"),
            ]
            role_plan = metadata.get("role_specific_generation_plan")
            explicit_format_mode = any(
                str(value or "").strip() == "format_layout_adaptation"
                for value in explicit_mode_sources
            ) or (
                mode_source == "manual"
                and any(
                    str(metadata.get(key) or "").strip() == "format_layout_adaptation"
                    for key in ("effective_variation_mode", "variation_mode")
                )
            )
            role_plan_format_mode = isinstance(role_plan, dict) and str(
                role_plan.get("mode") or ""
            ).strip() == "format_layout_adaptation"
            if explicit_format_mode or (self._group_count_for_request(request) > 1 and role_plan_format_mode):
                raise ProviderRuntimeError(
                    "General format-layout execution contract is missing.",
                    provider=self.provider_name,
                    detail={"failure_code": "general_format_layout_contract_missing"},
                )
            return {}
        try:
            contract_mode = VariationExecutionContract.model_validate(raw_contract).mode
        except Exception as exc:
            raise ProviderRuntimeError(
                "General variation execution contract is invalid.",
                provider=self.provider_name,
                detail={"failure_code": "general_variation_execution_contract_invalid"},
            ) from exc
        if contract_mode != "format_layout_adaptation":
            return {}
        generation_plan = getattr(request, "generation_plan", None)
        generation_metadata = getattr(generation_plan, "metadata", None)
        generation_metadata = generation_metadata if isinstance(generation_metadata, dict) else {}
        raw_index = generation_metadata.get("output_index", metadata.get("output_index"))
        if type(raw_index) is not int or raw_index < 0:
            raise ProviderRuntimeError(
                "General format-layout generation output index is unavailable.",
                provider=self.provider_name,
                detail={"failure_code": "general_format_layout_output_index_missing"},
            )
        try:
            resolved = resolve_general_format_layout_render_spec(
                raw_contract,
                raw_index + 1,
                contract_binding=cluster.get("variation_execution_contract_binding"),
                require_binding=True,
                require_format_mode=True,
            )
        except VariationExecutionContractResolutionError as exc:
            raise ProviderRuntimeError(
                "General format-layout execution contract cannot authorize a physical canvas.",
                provider=self.provider_name,
                detail={
                    "failure_code": "general_format_layout_contract_invalid",
                    "reason": str(exc),
                },
            ) from exc
        return dict(resolved or {})

    def _base_size_for_request(self, request: GenerationRequest) -> str:
        """Return the frozen job-level canvas before a format override."""

        image_options = self._provider_image_options(request)
        requested_size = str(
            image_options.get("size")
            or request.metadata.get("requested_image_size")
            or request.generation_plan.metadata.get("requested_image_size")
            or ""
        ).strip()
        canonical_size = self._canonical_provider_size(requested_size)
        if canonical_size:
            return canonical_size
        ratio = str((request.asset_spec.aspect_ratio if request.asset_spec else "") or "").strip()
        mapping = {
            "1:1": "1024x1024",
            "2:3": "1024x1536",
            "3:4": "1024x1536",
            "4:5": "1024x1536",
            "9:16": "1024x1536",
            "3:2": "1536x1024",
            "4:3": "1536x1024",
            "5:4": "1536x1024",
            "16:9": "2048x1152",
        }
        return mapping.get(ratio, "1024x1024")

    def _typed_size(self, request: GenerationRequest) -> str | None:
        # Brain-generated transport sizes do not imply pixel-perfect delivery.
        meta = self._generation_request_metadata(request)
        if meta.get("requested_image_size_source") == "remote_brain_user_intent":
            return None
        size = self._provider_image_options(request).get("size")
        return size if size and size != "auto" else None

    def _general_canvas(self, request: GenerationRequest) -> GeneralCanvas | None:
        meta = self._generation_request_metadata(request)
        if meta.get("scenario_id") != "general_creative" or meta.get("template_id") not in (None, "", "general_template"):
            return None
        spec = self._general_format_layout_render_spec(request)
        typed = self._typed_size(request)
        if typed:
            return canvas_for(typed, pixels=True)
        preset = meta.get("requested_image_size")
        if spec:
            contract = self._visual_cluster(request)["variation_execution_contract"]
            # Old single-output contracts may have only the default vertical
            # role. Never apply that default over an explicit single frame.
            if contract["requested_image_count"] == 1 and "pixels" not in spec:
                explicit = prompt_canvas(meta.get("user_input") or meta.get("normalized_input"), preferred=preset)
                if explicit:
                    return explicit
            if spec.get("size"):
                return canvas_for(spec.get("pixels") or spec["size"], pixels=bool(spec.get("pixels")))
        return (prompt_canvas(meta.get("user_input") or meta.get("normalized_input"), preferred=preset)
                or canvas_for(meta.get("requested_image_aspect_ratio"), preferred=preset)
                or canvas_for(preset))

    def _size_for_request(self, request: GenerationRequest) -> str:
        canvas = self._general_canvas(request)
        return canvas.api_size if canvas else self._base_size_for_request(request)

    def _resolve_provider_size(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        """Resolve a renderer size against the active transport capabilities.

        ``AssetSpec.aspect_ratio`` and an unproven plan size are derived
        planning signals.  They may not be sent as an unsupported canvas size
        to a certified square edit transport.  A size with explicit server
        provenance, or an explicit aspect-ratio decision, remains hard and is
        left unchanged so the normal provider capability guard can close the
        request rather than silently changing the user's canvas.
        """

        canvas = self._general_canvas(request)
        planned_size = canvas.api_size if canvas else self._base_size_for_request(request)
        # A format contract is a hard output-canvas requirement. A constrained
        # reference-edit transport may only support a square wire canvas, but
        # changing a vertical/horizontal/tight target to square would produce
        # a successful-looking output for the wrong mode. Preserve the typed
        # size and let the provider capability guard reject the request (or
        # accept it when the configured edit transport supports that canvas).
        format_spec = self._general_format_layout_render_spec(request)
        provider_image_options = self._provider_image_options(request)
        if format_spec.get("target"):
            return planned_size, {}
        if canvas:
            metadata = self._generation_request_metadata(request)
            if prompt_canvas(metadata.get("user_input") or metadata.get("normalized_input")):
                return planned_size, {}
        if not reference_assets or planned_size == "1024x1024":
            return planned_size, {}

        explicit_size_source = str(
            request.metadata.get("requested_image_size_source")
            or request.generation_plan.metadata.get("requested_image_size_source")
            or ""
        ).strip()
        explicit_aspect = str(
            request.metadata.get("requested_image_aspect_ratio")
            or request.generation_plan.metadata.get("requested_image_aspect_ratio")
            or ""
        ).strip()
        if provider_image_options.get("size") or explicit_size_source or explicit_aspect:
            return planned_size, {}

        try:
            from app.providers.openai_image import OpenAIGPTImageProvider

            provider = OpenAIGPTImageProvider(model="gpt-image-2")
            if not provider._uses_square_b64_transport(image_edit=True):  # noqa: SLF001
                return planned_size, {}
            transport_profile = provider._transport_profile(image_edit=True)  # noqa: SLF001
        except (ImportError, AttributeError, TypeError, ValueError):
            return planned_size, {}

        return "1024x1024", {
            "schema_version": "v3_provider_size_adaptation_v1",
            "applied": True,
            "reason": "derived_aspect_on_square_edit_transport",
            "planned_size": planned_size,
            "transport_size": "1024x1024",
            "transport_profile": transport_profile,
        }

    def _asset_canvas_instruction(self, request: GenerationRequest, asset: AssetSpec | None) -> str:
        if asset is None:
            return ""
        requested_size = self._size_for_request(request)
        if requested_size == "auto":
            return f"Platform: {asset.platform.value}"
        try:
            width, height = (int(part) for part in requested_size.split("x"))
            divisor = math.gcd(width, height)
            aspect_ratio = f"{width // divisor}:{height // divisor}"
        except (ValueError, ZeroDivisionError):
            aspect_ratio = asset.aspect_ratio
        return f"Platform: {asset.platform.value}; aspect ratio: {aspect_ratio}"

    def _quality_for_request(self, request: GenerationRequest) -> str:
        image_options = self._provider_image_options(request)
        requested_quality = str(image_options.get("quality") or "").strip().lower()
        if requested_quality in {"low", "medium", "high", "auto"}:
            return requested_quality
        if image_options and "quality" not in image_options:
            return "auto"
        quality_mode = str(request.metadata.get("quality_mode") or request.generation_plan.metadata.get("quality_mode") or "standard")
        return "high" if quality_mode == "strict" else "medium"

    @staticmethod
    def _canonical_provider_size(value: object) -> str | None:
        normalized = str(value or "").strip().lower().replace("\u00d7", "x").replace(" ", "")
        if normalized == "auto":
            return "auto"
        if normalized.count("x") != 1:
            return None
        width_text, height_text = normalized.split("x", 1)
        try:
            width = int(width_text)
            height = int(height_text)
        except (TypeError, ValueError):
            return None
        if width <= 0 or height <= 0:
            return None
        return f"{width}x{height}"

    def _app_provider_timeout_seconds(self, reference_assets: list[dict[str, Any]], *, app_request=None) -> float:
        from .bridge_primary import bridge_provider_timeout_seconds, bridge_wait_enabled

        gateway_managed = False
        try:
            from app.config import settings as app_settings
            from app.providers.openai_image import OpenAIGPTImageProvider

            plan = getattr(app_request, "prompt_plan", None)
            value = OpenAIGPTImageProvider(model="gpt-image-2")._client_timeout_seconds(
                image_edit=bool(reference_assets),
                plan=plan,
            )
            gateway_managed = bool(getattr(app_settings, "openai_image_gateway_managed_failover", False))
        except Exception:
            value = 240.0
        if gateway_managed:
            value = max(660.0, float(value))
        if bridge_wait_enabled():
            return bridge_provider_timeout_seconds(float(value), gateway_managed=gateway_managed)
        if gateway_managed:
            return value + 5.0
        # Keep fifteen seconds after the provider response budget to record
        # and materialize the terminal image result.
        return max(300.0, float(value) + 15.0)

    def _app_provider_poll_budget_seconds(self, app_request) -> float:
        from .bridge_primary import FINAL_STATUS_CHECK_SECONDS, bridge_wait_enabled

        plan = getattr(app_request, "prompt_plan", None)
        variables = getattr(plan, "variables", None) or {}
        asset_plan = getattr(app_request, "asset_plan", None) or variables.get("asset_plan") or {}
        reference_assets = asset_plan.get("assets") or []
        outer_timeout = self._app_provider_timeout_seconds(reference_assets, app_request=app_request)
        try:
            from app.config import settings as app_settings

            finalization_margin = 5.0 if bool(
                getattr(app_settings, "openai_image_gateway_managed_failover", False)
            ) else 15.0
        except Exception:
            finalization_margin = 15.0
        if bridge_wait_enabled():
            finalization_margin += FINAL_STATUS_CHECK_SECONDS
        return max(0.0, outer_timeout - finalization_margin)

    def _app_provider_max_attempts(self) -> int:
        try:
            from app.config import settings as app_settings

            if bool(getattr(app_settings, "openai_image_gateway_managed_failover", False)):
                return 1
        except Exception:
            pass
        return 2

    def _app_provider_transient_cooldown_seconds(self) -> float:
        try:
            from app.config import settings as app_settings

            value = app_settings.openai_image_edit_transient_cooldown_seconds
        except Exception:
            value = 12.0
        return max(0.0, min(float(value), 30.0))


_BODY_REFRESH_PRESENTATION_INTENT_KEY = "professional_character_card_body_refresh_presentation_intent"
_BODY_REFRESH_SOURCE_MODE_KEY = "professional_character_card_body_refresh_source_mode"
_BODY_REFRESH_CONTRACT_REQUIRED_KEY = "professional_character_card_body_refresh_contract_required"
_SUPERSEDED_BODY_WARDROBE_CONTRACT_VERSION = "professional_body_silhouette_wardrobe_v1"


class McpMaterializationProvider(ProductionImageGenerationProvider):
    """Codex/MCP transport adapter over the ordinary V3 Provider pipeline.

    It inherits prompt materialization, output persistence, failure records and
    candidate metadata from ``ProductionImageGenerationProvider``.  The only
    transport difference is that a local MCP client supplies one image to the
    frozen handoff instead of an OpenAI-compatible HTTP client.
    """

    provider_name = "mcp_codex_native_materialization"
    provider_version = "v3.1-doc183-shared-materialization"

    def _timeout_retry_contract_kwargs(self, request: GenerationRequest) -> dict[str, int]:
        """MCP consumes one explicit handoff; it has no Provider retry index."""

        return {}

    def _allows_admitted_non_brain_prompt(
        self,
        request: GenerationRequest,
        app_request: Any | None,
    ) -> bool:
        """Allow only a server-validated submitted handoff to bypass Brain.

        ``_build_app_request`` writes this materialization marker only after
        ``_existing_mcp_handoff_context`` has validated a submitted handoff.
        Pending or malformed handoffs therefore remain subject to the normal
        canonical-prompt gate.
        """

        raw_variables = getattr(getattr(app_request, "prompt_plan", None), "variables", None)
        variables = raw_variables if isinstance(raw_variables, dict) else {}
        provenance = request.mcp_handoff_provenance
        if provenance is None:
            return False

        try:
            handoff = self.handoff_store.get(provenance.handoff_id)
            provenance_values = (
                provenance.handoff_id,
                provenance.operation_id,
                provenance.prompt_sha256,
                provenance.rendering_contract_fingerprint,
            )
            handoff_prompt = handoff.get("canonical_prompt") if isinstance(handoff, dict) else None
            stored_reference_hashes = handoff.get("reference_asset_hashes") if isinstance(handoff, dict) else None
            if not (
                isinstance(handoff, dict)
                and all(type(value) is str and value.strip() for value in provenance_values)
                and type(handoff.get("handoff_id")) is str
                and type(handoff.get("status")) is str
                and type(handoff.get("operation_id")) is str
                and type(handoff.get("prompt_sha256")) is str
                and type(handoff_prompt) is str
                and handoff_prompt.strip()
                and type(handoff.get("rendering_contract_fingerprint")) is str
                and isinstance(stored_reference_hashes, list)
                and all(type(value) is str and value.strip() for value in stored_reference_hashes)
                and provenance.handoff_id == handoff["handoff_id"]
                and handoff["status"] == "submitted"
                and provenance.operation_id == handoff["operation_id"]
                and provenance.prompt_sha256 == handoff["prompt_sha256"]
                and hashlib.sha256(handoff_prompt.encode("utf-8")).hexdigest() == handoff["prompt_sha256"]
                and provenance.reference_asset_hashes == stored_reference_hashes
                and provenance.rendering_contract_fingerprint == handoff["rendering_contract_fingerprint"]
            ):
                return False
            if app_request is None:
                return True
            if variables.get("provider_prompt_materialization") != "v3_mcp_frozen_handoff_resume":
                return False
            context = variables.get("mcp_materialization_context")
            if not isinstance(context, dict):
                return False
            rendering_contract = context.get("rendering_contract")
            context_values = (
                context.get("handoff_id"),
                context.get("operation_id"),
                context.get("canonical_prompt"),
                context.get("prompt_sha256"),
            )
            generation_prompt = variables.get("generation_prompt")
            provider_prompt_sha256 = variables.get("provider_prompt_sha256")
            context_reference_hashes = context.get("reference_asset_hashes")
            if not (
                all(type(value) is str and value.strip() for value in context_values)
                and isinstance(context_reference_hashes, list)
                and all(type(value) is str and value.strip() for value in context_reference_hashes)
                and type(generation_prompt) is str
                and generation_prompt.strip()
                and type(provider_prompt_sha256) is str
                and provider_prompt_sha256.strip()
                and isinstance(rendering_contract, dict)
            ):
                return False
            return (
                provenance.handoff_id == context["handoff_id"]
                and provenance.operation_id == context["operation_id"]
                and provenance.prompt_sha256 == context["prompt_sha256"]
                and hashlib.sha256(context["canonical_prompt"].encode("utf-8")).hexdigest()
                == context["prompt_sha256"]
                and context["canonical_prompt"] == handoff_prompt
                and generation_prompt == context["canonical_prompt"]
                and provider_prompt_sha256 == context["prompt_sha256"]
                and hashlib.sha256(generation_prompt.encode("utf-8")).hexdigest()
                == provider_prompt_sha256
                and provenance.reference_asset_hashes == context_reference_hashes
                and provenance.rendering_contract_fingerprint
                == self.handoff_store._rendering_contract_fingerprint(rendering_contract)
            )
        except Exception:
            return False

    def __init__(self, output_store: Any | None = None, handoff_store: McpMaterializationHandoffStore | None = None) -> None:
        super().__init__(output_store=output_store)
        self.handoff_store = handoff_store or McpMaterializationHandoffStore()

    @staticmethod
    def _reference_item_dict(item: Any) -> dict[str, Any]:
        return item.model_dump(mode="json") if hasattr(item, "model_dump") else dict(item or {})

    def _body_partition_source_assets(
        self,
        request: GenerationRequest,
        renderer_assets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        metadata = self._generation_request_metadata(request)
        anchor_assets = metadata.get("professional_anchor_reference_assets")
        source_assets = [
            self._reference_item_dict(item)
            for item in (anchor_assets if isinstance(anchor_assets, list) else [])
        ]
        # Body truth is admitted only through this server-owned anchor list.
        # The request's ordinary reference list may contribute Face identity
        # refs, but it can never promote a client-supplied Body role into Body
        # truth merely because it appears before the provider cap.
        source_assets.extend(
            self._reference_item_dict(item)
            for item in renderer_assets
            if str(item.get("role") or "").strip().lower() == "face_reference"
        )
        deduped: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for item in source_assets:
            key = (
                str(item.get("asset_id") or item.get("source_integrity_id") or ""),
                str(item.get("file_path") or item.get("storage_path") or ""),
            )
            if key == ("", "") or key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        return deduped

    def _ensure_reference_assisted_body_partition(
        self,
        request: GenerationRequest,
        renderer_assets: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        metadata = self._generation_request_metadata(request)
        existing = metadata.get("body_mcp_reference_partition")
        if existing is not None:
            try:
                partition = McpBodyReferencePartition.model_validate(existing)
            except ValidationError as exc:
                raise ReferenceInputAdmissionError(
                    "Reference-assisted Body MCP requires a valid typed Body/Face partition.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "body_mcp_reference_partition_invalid",
                        "fallback": "blocked",
                    },
                ) from exc
            payload = partition.model_dump(mode="json")
            request.metadata["body_mcp_reference_partition"] = payload
            return payload

        source_assets = self._body_partition_source_assets(request, renderer_assets)
        if not source_assets:
            return None
        try:
            partition = build_mcp_body_reference_partition(source_assets)
        except ValueError as exc:
            raise ReferenceInputAdmissionError(
                "Reference-assisted Body MCP requires separate Body evidence and Face identity refs.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": str(exc) or "body_mcp_reference_partition_invalid",
                    "fallback": "blocked",
                },
            ) from exc
        payload = partition.model_dump(mode="json")
        request.metadata["body_mcp_reference_partition"] = payload
        return payload

    def _reference_input_scope(
        self,
        request: GenerationRequest,
        combined_assets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        metadata = self._generation_request_metadata(request)
        if not (
            self._is_character_card_body_mcp_materialization(metadata)
            and self._is_strict_character_card_body_refresh(metadata)
            and str(metadata.get(_BODY_REFRESH_SOURCE_MODE_KEY) or "").strip() == "reference_assisted"
        ):
            return super()._reference_input_scope(request, combined_assets)

        anchor_assets = metadata.get("professional_anchor_reference_assets")
        anchor_list = anchor_assets if isinstance(anchor_assets, list) else []
        if not combined_assets and not anchor_list and metadata.get("body_mcp_reference_partition") is None:
            # Submitted/resume requests may recover the frozen partition later
            # from the handoff store; do not invent physical inputs here.
            return combined_assets
        self._ensure_reference_assisted_body_partition(request, combined_assets)

        candidate_assets = combined_assets
        if not any(str(item.get("role") or "").strip().lower() == "face_reference" for item in candidate_assets):
            candidate_assets = [self._reference_item_dict(item) for item in anchor_list]
        renderer_assets = [
            self._reference_item_dict(item)
            for item in candidate_assets
            if str(item.get("role") or "").strip().lower() == "face_reference"
        ]
        return renderer_assets

    def _reference_capacity_limit(
        self,
        request: GenerationRequest,
        reference_assets: list[dict[str, Any]],
    ) -> int | None:
        metadata = self._generation_request_metadata(request)
        if not (
            self._is_character_card_body_mcp_materialization(metadata)
            and self._is_strict_character_card_body_refresh(metadata)
        ):
            return super()._reference_capacity_limit(request, reference_assets)
        source_mode = str(metadata.get(_BODY_REFRESH_SOURCE_MODE_KEY) or "").strip()
        if source_mode not in {"inference_first", "reference_assisted"}:
            raise ReferenceInputAdmissionError(
                "Strict Body MCP materialization requires a closed source mode.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_refresh_source_mode_invalid",
                    "fallback": "blocked",
                },
            )
        if source_mode == "inference_first":
            if metadata.get("body_mcp_reference_partition") is not None:
                raise ReferenceInputAdmissionError(
                    "Inference-first Body MCP materialization cannot carry Body truth references.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": "body_reference_partition_forbidden_for_inference",
                        "fallback": "blocked",
                    },
                )
            # Inference-first preserves the ordinary MCP/Face-reference cap;
            # it does not manufacture or admit a Body truth partition.
            return super()._reference_capacity_limit(request, reference_assets)
        if metadata.get("body_mcp_reference_partition") is not None:
            self._ensure_reference_assisted_body_partition(request, reference_assets)
            # Body evidence is already captured in the typed partition; only
            # the Face renderer projection reaches the unchanged base cap.
            # A Face-only projection above five remains a closed capability
            # failure; this boundary never trims it silently.
            return super()._reference_capacity_limit(request, reference_assets)
        if not reference_assets:
            # Exact submitted/resume requests may rebuild the provider request
            # without replaying the original reference list.  Recover the
            # partition only from the server-owned frozen handoff (or an
            # already projected typed partition), never from a generic client
            # reference field.  Missing/invalid strict fields remain closed.
            partition_payload = metadata.get("body_mcp_reference_partition")
            if not isinstance(partition_payload, dict):
                materialization = metadata.get("mcp_materialization")
                handoff_id = (
                    str(materialization.get("handoff_id") or "").strip()
                    if isinstance(materialization, dict)
                    else ""
                )
                handoff = self.handoff_store.get(handoff_id) if handoff_id else None
                frozen_contract = (
                    handoff.get("rendering_contract")
                    if isinstance(handoff, dict)
                    else None
                )
                partition_payload = (
                    frozen_contract.get("body_mcp_reference_partition")
                    if isinstance(frozen_contract, dict)
                    else None
                )
            try:
                partition = McpBodyReferencePartition.model_validate(partition_payload)
            except ValueError as exc:
                raise ReferenceInputAdmissionError(
                    "Strict Body MCP materialization requires a frozen reference partition.",
                    provider=self.provider_name,
                    detail={
                        "reference_input_failure_code": (
                            "body_mcp_reference_partition_missing"
                            if partition_payload is None
                            else str(exc) or "body_mcp_reference_partition_invalid"
                        ),
                        "fallback": "blocked",
                    },
                ) from exc
            request.metadata["body_mcp_reference_partition"] = partition.model_dump(mode="json")
            return None
        try:
            partition = self._ensure_reference_assisted_body_partition(request, reference_assets)
            if partition is None:
                raise ValueError("body_mcp_reference_partition_channel_missing")
        except ValueError as exc:
            raise ReferenceInputAdmissionError(
                "Strict Body MCP materialization requires separate Body and Face reference partitions.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": str(exc) or "body_mcp_reference_partition_invalid",
                    "fallback": "blocked",
                },
            ) from exc
        request.metadata["body_mcp_reference_partition"] = partition
        # MCP has no direct GPT image-edit reference-count contract.  The
        # typed partition above is the admission boundary; retain every
        # admitted Body and Face input rather than changing the base provider
        # cap or silently trimming the request.
        return None

    def _provider_materialization_asset_plan(
        self,
        request: GenerationRequest,
        asset_plan: dict[str, Any],
    ) -> dict[str, Any]:
        metadata = self._generation_request_metadata(request)
        if not (
            self._is_character_card_body_mcp_materialization(metadata)
            and self._is_strict_character_card_body_refresh(metadata)
            and str(metadata.get(_BODY_REFRESH_SOURCE_MODE_KEY) or "").strip() == "reference_assisted"
        ):
            return super()._provider_materialization_asset_plan(request, asset_plan)

        physical_assets = [
            dict(item or {})
            for item in asset_plan.get("assets", [])
            if str(item.get("role") or "").strip() == "portrait_identity"
            and str(item.get("reference_truth_layer") or "").strip() == "portrait_identity_truth"
            and item.get("provider_input_mode") == "reference_image"
        ]
        view_kind = str(metadata.get("professional_character_card_slot") or "").strip().lower()
        view_kind = {
            "body.front_full": "front_full",
            "body.side_full": "side_full",
            "body.rear_full": "rear_full",
        }.get(view_kind, "")
        binding = metadata.get("professional_character_card_face_view_binding")
        if not isinstance(binding, dict):
            raise ProviderRuntimeError(
                "Strict Body MCP materialization requires an admitted Face view binding.",
                provider=self.provider_name,
                detail={
                    "failure_code": "professional_face_view_binding_missing",
                    "fallback": "blocked",
                },
            )
        physical_assets = self._view_aware_face_identity_renderer_plan(
            physical_assets,
            view_kind=view_kind,
            face_view_binding=binding,
        )
        filtered = dict(asset_plan)
        filtered["assets"] = physical_assets
        filtered["provider_requirements"] = {
            **dict(asset_plan.get("provider_requirements") or {}),
            "needs_image_reference": bool(physical_assets),
        }
        provider_plan = dict(asset_plan.get("provider_input_plan") or {})
        provider_plan.update(
            {
                "operation": "image_edit_with_reference_images" if physical_assets else "generate",
                "reference_image_asset_ids": [item.get("asset_id") for item in physical_assets],
                "reference_image_count": len(physical_assets),
                "provider_reference_total_bytes": sum(
                    int(item.get("provider_reference_bytes") or 0) for item in physical_assets
                ),
                "requires_image_reference": bool(physical_assets),
                "identity_evidence_scopes": _dedupe(
                    [
                        str(item.get("identity_evidence_scope") or "")
                        for item in physical_assets
                        if item.get("identity_evidence_scope")
                    ]
                ),
                "reference_truth_layers": [
                    {
                        "asset_id": item.get("asset_id"),
                        "source_asset_id": item.get("source_asset_id") or item.get("asset_id"),
                        "role": item.get("role"),
                        "truth_layer": item.get("reference_truth_layer"),
                        "truth_layers": item.get("truth_layers") or [],
                        "derivative_kind": item.get("derivative_kind"),
                        "provider_reference_derivative": bool(item.get("provider_reference_derivative")),
                        "fallback_to_original": bool(item.get("fallback_to_original")),
                        "body_view_kind": item.get("body_view_kind"),
                        "body_reference_policy": item.get("body_reference_policy"),
                        "forbidden_inheritance_channels": item.get("forbidden_inheritance_channels") or [],
                    }
                    for item in physical_assets
                ],
            }
        )
        truth_package = dict(provider_plan.get("reference_truth_package") or {})
        truth_package["truth_derivative_ids"] = [
            item.get("asset_id")
            for item in physical_assets
            if item.get("provider_reference_derivative")
        ]
        truth_package["provider_reference_image_count"] = len(physical_assets)
        provider_plan["reference_truth_package"] = truth_package
        filtered["provider_input_plan"] = provider_plan
        return filtered

    @staticmethod
    def _view_aware_face_identity_renderer_plan(
        references: list[dict[str, Any]],
        *,
        view_kind: str,
        face_view_binding: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Apply Doc95 complementary Face evidence selection at provider scope."""

        candidates = [
            dict(item)
            for item in references
            if isinstance(item, dict)
            and str(item.get("role") or "").strip() == "portrait_identity"
            and str(item.get("provider_input_mode") or "").strip() == "reference_image"
        ]
        if not candidates:
            raise ProviderRuntimeError(
                "Strict Body MCP Face view binding has no renderer evidence.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_mismatch", "fallback": "blocked"},
            )
        view = str(view_kind or "").strip().lower()
        binding = face_view_binding.get(view) or face_view_binding.get(f"body.{view}")
        if not isinstance(binding, dict):
            raise ProviderRuntimeError(
                "Strict Body MCP materialization requires a Face binding for the requested view.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_missing", "fallback": "blocked"},
            )
        slot_key = str(binding.get("face_slot") or "").strip()
        binding_source_id = str(binding.get("source_asset_id") or "").strip()
        if not binding_source_id:
            source_ids = [str(item).strip() for item in (binding.get("source_asset_ids") or []) if str(item).strip()]
            if len(source_ids) != 1:
                raise ProviderRuntimeError(
                    "Strict Body MCP Face binding must identify one canonical Face source.",
                    provider="codex_builtin_imagegen",
                    detail={"failure_code": "professional_face_view_binding_invalid", "fallback": "blocked"},
                )
            binding_source_id = source_ids[0]
        if not slot_key or not binding_source_id:
            raise ProviderRuntimeError(
                "Strict Body MCP Face binding is incomplete.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_invalid", "fallback": "blocked"},
            )
        candidates = [
            item
            for item in candidates
            if str(item.get("source_asset_id") or "").strip() == binding_source_id
            and str(item.get("face_slot") or slot_key).strip() == slot_key
        ]
        if not candidates:
            raise ProviderRuntimeError(
                "Strict Body MCP Face view binding has no matching renderer evidence.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_mismatch", "fallback": "blocked"},
            )
        matching = [
            item
            for item in candidates
            if str(item.get("body_view_kind") or "").strip().lower() in {view, "", "all"}
        ]
        if matching:
            candidates = matching
        groups: dict[str, list[dict[str, Any]]] = {}
        for item in candidates:
            candidate_source_id = str(
                item.get("source_asset_id") or item.get("asset_id") or ""
            ).strip()
            if candidate_source_id:
                groups.setdefault(candidate_source_id, []).append(item)
        if set(groups) != {binding_source_id}:
            raise ProviderRuntimeError(
                "Strict Body MCP Face binding resolved an ambiguous source group.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_mismatch", "fallback": "blocked"},
            )
        # The server-owned binding identifies one exact Face source. Select
        # only its complementary Doc95 derivatives; never choose a source by
        # ordering and never mix full frames or other Face views.
        group = groups[binding_source_id]
        priority = {"feature_detail": 0, "head_geometry": 1, "pose_geometry": 1}
        crops = [
            item
            for item in group
            if str(item.get("identity_evidence_scope") or "").strip() in priority
            and str(item.get("derivative_kind") or "").strip()
            in {"portrait_identity_crop", "portrait_identity_pose_geometry_crop"}
        ]
        crops.sort(key=lambda item: priority.get(str(item.get("identity_evidence_scope") or ""), 9))
        selected_by_scope: dict[str, dict[str, Any]] = {}
        for item in crops:
            scope = str(item.get("identity_evidence_scope") or "").strip()
            canonical_scope = "head_geometry" if scope == "pose_geometry" else scope
            if canonical_scope in selected_by_scope:
                raise ProviderRuntimeError(
                    "Strict Body MCP Face binding contains duplicate identity evidence scope.",
                    provider="codex_builtin_imagegen",
                    detail={"failure_code": "professional_face_view_binding_duplicate_scope", "fallback": "blocked"},
                )
            selected_by_scope[canonical_scope] = item
        if set(selected_by_scope) != {"feature_detail", "head_geometry"}:
            raise ProviderRuntimeError(
                "Strict Body MCP Face binding requires complementary feature_detail and head_geometry crops.",
                provider="codex_builtin_imagegen",
                detail={"failure_code": "professional_face_view_binding_incomplete", "fallback": "blocked"},
            )
        return [selected_by_scope["feature_detail"], selected_by_scope["head_geometry"]]

    def _select_provider(self, reference_assets: list[dict[str, Any]]) -> str:
        return "codex_builtin_imagegen"

    def _submitted_body_handoff_reference_assets(
        self,
        metadata: dict[str, Any],
    ) -> list[dict[str, Any]] | None:
        """Return the frozen physical refs for an exact submitted Body resume."""

        if not self._is_character_card_body_mcp_materialization(metadata):
            return None
        materialization = metadata.get("mcp_materialization")
        if not isinstance(materialization, dict):
            return None
        handoff_id = str(materialization.get("handoff_id") or "").strip()
        if not handoff_id:
            return None
        handoff = self.handoff_store.get(handoff_id)
        if not isinstance(handoff, dict):
            return None
        if str(handoff.get("status") or "").strip().lower() not in {
            "submitted",
            "job_checkpointed",
        }:
            return None
        frozen = handoff.get("reference_assets")
        if not isinstance(frozen, list):
            return None
        return [dict(item or {}) for item in frozen]

    def _build_app_request(self, request: GenerationRequest):
        metadata = self._generation_request_metadata(request)
        frozen_handoff_references = self._submitted_body_handoff_reference_assets(metadata)
        if frozen_handoff_references is not None:
            # The submitted handoff owns the exact physical files and hashes.
            # Do not let the generic provider resolver replace them with a
            # newer derivative selected by the same asset id.
            request_metadata = dict(request.metadata or {})
            request_metadata["reference_assets"] = frozen_handoff_references
            request_metadata["uploaded_assets"] = []
            generation_plan_metadata = dict(request.generation_plan.metadata or {})
            generation_plan_metadata["reference_assets"] = frozen_handoff_references
            generation_plan_metadata["uploaded_assets"] = []
            request = request.model_copy(
                update={
                    "metadata": request_metadata,
                    "generation_plan": request.generation_plan.model_copy(
                        update={"metadata": generation_plan_metadata}
                    ),
                }
            )
        app_request, provider_name, reference_assets = super()._build_app_request(request)
        variables = dict(getattr(app_request.prompt_plan, "variables", {}) or {})
        metadata = self._generation_request_metadata(request)
        if frozen_handoff_references is not None:
            reference_assets = frozen_handoff_references
        contract = {
            "renderer": "codex_builtin_imagegen",
            "model": "gpt-image-2",
            "size": app_request.prompt_plan.size,
            "quality": app_request.prompt_plan.quality,
            "output_format": app_request.prompt_plan.output_format,
            "background": app_request.prompt_plan.background,
            "moderation": app_request.prompt_plan.moderation,
            "output_compression": app_request.prompt_plan.output_compression,
            "count": 1,
            "api_operation": "image_edit" if reference_assets else "image_generate",
            "input_fidelity": variables.get("input_fidelity"),
            "input_fidelity_required": bool(variables.get("input_fidelity_required")),
            "size_normalization": "white_matte_contain_to_contract_size",
        }
        if self._is_character_card_body_mcp_materialization(metadata):
            self._reject_superseded_body_wardrobe_payload(metadata)
            contract["body_silhouette_mcp_materialization_channel_contract"] = (
                body_silhouette_mcp_materialization_channel_contract()
            )
            contract["body_silhouette_integrated_whole_person_synthesis_contract"] = (
                body_silhouette_integrated_whole_person_synthesis_contract()
            )
            contract["body_silhouette_fixed_full_body_framing_contract"] = (
                body_silhouette_fixed_full_body_framing_contract()
            )
            if self._is_strict_character_card_body_refresh(metadata):
                source_mode = str(metadata.get(_BODY_REFRESH_SOURCE_MODE_KEY) or "").strip()
                if source_mode not in {"inference_first", "reference_assisted"}:
                    raise ReferenceInputAdmissionError(
                        "Strict Body MCP materialization requires a closed source mode.",
                        provider=self.provider_name,
                        detail={
                            "reference_input_failure_code": "body_refresh_source_mode_invalid",
                            "fallback": "blocked",
                        },
                    )
                contract["body_refresh_source_mode"] = source_mode
                if source_mode == "reference_assisted":
                    safe_context = metadata.get("professional_body_refresh_analysis_context")
                    if not isinstance(safe_context, dict) or safe_context.get(
                        "target_age_scope"
                    ) != BODY_REFRESH_REFERENCE_AGE_SCOPE:
                        raise ReferenceInputAdmissionError(
                            "Strict Body MCP requires the closed six-year evidence scope.",
                            provider=self.provider_name,
                            detail={
                                "reference_input_failure_code": "body_refresh_target_age_scope_mismatch",
                                "fallback": "blocked",
                            },
                        )
                    contract["target_age_scope"] = BODY_REFRESH_REFERENCE_AGE_SCOPE
                    contract["body_silhouette_age6_cross_view_naturalness_contract"] = (
                        body_silhouette_age6_cross_view_naturalness_contract()
                    )
                    contract["body_mcp_reference_partition"] = McpBodyReferencePartition.model_validate(
                        metadata.get("body_mcp_reference_partition")
                    ).model_dump(mode="json")
                elif metadata.get("body_mcp_reference_partition") is not None:
                    raise ReferenceInputAdmissionError(
                        "Inference-first Body MCP materialization cannot carry Body truth references.",
                        provider=self.provider_name,
                        detail={
                            "reference_input_failure_code": "body_reference_partition_forbidden_for_inference",
                            "fallback": "blocked",
                        },
                    )
                body_refresh_presentation_intent = self._safe_body_refresh_presentation_intent(
                    metadata
                )
                contract["body_refresh_presentation_intent"] = body_refresh_presentation_intent
                if body_refresh_presentation_intent != unspecified_body_refresh_presentation_intent():
                    contract["body_silhouette_garment_continuity_contract"] = (
                        default_body_silhouette_garment_continuity_contract()
                    )
                contract["body_silhouette_hair_continuity_contract"] = (
                    self._safe_body_silhouette_hair_continuity_contract(metadata)
                )
                contract["body_silhouette_backdrop_presentation_contract"] = (
                    self._safe_body_silhouette_backdrop_presentation_contract(metadata)
                )
                if source_mode == "reference_assisted":
                    safe_context = metadata.get("professional_body_refresh_analysis_context")
                    if isinstance(safe_context, dict):
                        contract["slot_key"] = metadata.get("professional_character_card_slot")
                        contract["candidate_index"] = metadata.get("professional_character_card_candidate_index")
                        contract["candidate_count"] = metadata.get("professional_character_card_candidate_count")
                        contract["professional_body_refresh_analysis_context"] = safe_context
                    contract["body_morphology_profile"] = self._body_morphology_rendering_contract(
                        request,
                        metadata,
                    )
        require_body_rendering_contract = (
            self._is_character_card_body_mcp_materialization(metadata)
            and self._is_strict_character_card_body_refresh(metadata)
        )
        reference_receipt = (variables.get("asset_plan") or {}).get("reference_input_plan_receipt")
        if isinstance(reference_receipt, dict):
            contract["reference_input_plan_digest"] = reference_receipt["plan_digest"]
            contract["reference_input_receipt_digest"] = reference_receipt["receipt_digest"]
        context = {
            "operation_id": str(
                metadata.get("mcp_operation_id")
                or variables.get("mcp_operation_id")
                or stable_id(
                    "mcp_operation",
                    metadata.get("job_id"),
                    request.generation_plan.asset_id,
                    request.prompt_compilation.prompt_compilation_id,
                )
            ),
            "canonical_prompt": str(variables.get("generation_prompt") or ""),
            "prompt_sha256": str(variables.get("provider_prompt_sha256") or ""),
            "reference_assets": [dict(item or {}) for item in reference_assets],
            "rendering_contract": contract,
            "require_body_rendering_contract": require_body_rendering_contract,
        }
        context["expected_checkpoint"] = self._mcp_expected_checkpoint_context(
            request,
            context=context,
            reference_assets=reference_assets,
            rendering_contract=contract,
        )
        frozen_context = self._existing_mcp_handoff_context(
            request,
            current_context=context,
            current_reference_assets=reference_assets,
            current_rendering_contract=contract,
        )
        if frozen_context is not None:
            context = frozen_context
            reference_assets = [dict(item or {}) for item in context.get("reference_assets", [])]
            variables["generation_prompt"] = str(context.get("canonical_prompt") or "")
            variables["provider_prompt_sha256"] = str(context.get("prompt_sha256") or "")
            variables["provider_prompt_chars"] = len(str(context.get("canonical_prompt") or ""))
            variables["provider_prompt_materialization"] = "v3_mcp_frozen_handoff_resume"
            if not isinstance(context.get("expected_checkpoint"), dict):
                context["expected_checkpoint"] = self._mcp_expected_checkpoint_context(
                    request,
                    context=context,
                    reference_assets=reference_assets,
                    rendering_contract=dict(context.get("rendering_contract") or contract),
                )
            context["require_body_rendering_contract"] = require_body_rendering_contract
        variables["mcp_materialization_context"] = context
        self._assert_character_card_body_mcp_materialization_prompt_current(
            metadata,
            str(variables.get("generation_prompt") or ""),
        )
        prompt_plan = app_request.prompt_plan.model_copy(update={"variables": variables})
        return app_request.model_copy(update={"prompt_plan": prompt_plan}), provider_name, reference_assets

    def _body_morphology_rendering_contract(
        self,
        request: GenerationRequest,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """Build fresh morphology from the typed context or reuse a frozen submitted handoff.

        The full profile is intentionally ephemeral and never reconstructed
        from durable digest metadata.  A submitted handoff is the sole resume
        exception because its rendering contract was already frozen and is
        verified later by ``_existing_mcp_handoff_context``.
        """

        context = request.body_refresh_analysis_context
        if context is None:
            frozen = self._submitted_body_morphology_rendering_contract(metadata)
            if frozen is not None:
                return frozen
            raise ReferenceInputAdmissionError(
                "Strict reference-assisted Body MCP requires the typed refresh analysis context.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_proportion_analysis_context_missing",
                    "fallback": "blocked",
                },
            )
        try:
            current_context = require_current_body_refresh_analysis_context(context)
        except ValueError as exc:
            raise ReferenceInputAdmissionError(
                "Strict reference-assisted Body MCP requires the current morphology context.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_proportion_analysis_context_invalid",
                    "fallback": "blocked",
                },
            ) from exc
        if current_context.target_age_scope != BODY_REFRESH_REFERENCE_AGE_SCOPE:
            raise ReferenceInputAdmissionError(
                "Strict reference-assisted Body MCP requires the six-year evidence scope.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_refresh_target_age_scope_mismatch",
                    "fallback": "blocked",
                },
            )
        safe_context = metadata.get("professional_body_refresh_analysis_context")
        if not isinstance(safe_context, dict) or safe_context != current_context.safe_metadata():
            raise ReferenceInputAdmissionError(
                "Strict reference-assisted Body MCP morphology context does not match its safe projection.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_proportion_analysis_context_mismatch",
                    "fallback": "blocked",
                },
            )
        profile = current_context.profile
        if not isinstance(profile, BodyMorphologyEvidenceProfile):
            raise ReferenceInputAdmissionError(
                "Strict reference-assisted Body MCP requires the frozen v2 morphology profile.",
                provider=self.provider_name,
                detail={
                    "reference_input_failure_code": "body_proportion_analysis_context_invalid",
                    "fallback": "blocked",
                },
            )
        morphology_bands = {
            field_name: getattr(profile, field_name)
            for field_name in (
                "relative_head_to_stature",
                "shoulder_to_head",
                "torso_to_leg",
                "arm_to_leg",
                "build",
                "neck_shoulder",
                "developmental_stage_context",
                "stance_ground",
                "cross_view_support",
            )
        }
        return {
            "schema_version": "body_morphology_evidence_profile_v2",
            "profile_digest": current_context.profile_digest,
            "target_age_scope": current_context.target_age_scope,
            "bands_digest": hashlib.sha256(
                json.dumps(
                    morphology_bands,
                    ensure_ascii=True,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest(),
            "bands": morphology_bands,
        }

    def _submitted_body_morphology_rendering_contract(
        self,
        metadata: dict[str, Any],
    ) -> dict[str, Any] | None:
        materialization = metadata.get("mcp_materialization")
        if not isinstance(materialization, dict):
            return None
        handoff_id = str(materialization.get("handoff_id") or "").strip()
        if not handoff_id:
            return None
        handoff = self.handoff_store.get(handoff_id)
        if handoff is None or str(handoff.get("status") or "").strip().lower() not in {
            "submitted",
            "job_checkpointed",
        }:
            return None
        try:
            frozen_contract = self.handoff_store._safe_rendering_contract(
                dict(handoff.get("rendering_contract") or {}),
                require_body_rendering_contract=True,
            )
        except McpMaterializationError:
            return None
        morphology = frozen_contract.get("body_morphology_profile")
        safe_context = metadata.get("professional_body_refresh_analysis_context")
        if not isinstance(morphology, dict) or not isinstance(safe_context, dict):
            return None
        if str(morphology.get("profile_digest") or "") != str(
            safe_context.get("profile_digest") or ""
        ):
            return None
        return dict(morphology)

    @staticmethod
    def _is_character_card_body_mcp_materialization(metadata: dict[str, Any]) -> bool:
        return (
            str(metadata.get("professional_character_card_stage") or "").strip() == "body_silhouette"
            and str(metadata.get("professional_character_card_slot") or "").strip().startswith("body.")
        )

    @staticmethod
    def _is_strict_character_card_body_refresh(metadata: dict[str, Any]) -> bool:
        if metadata.get(_BODY_REFRESH_CONTRACT_REQUIRED_KEY) is True:
            return True
        return str(metadata.get(_BODY_REFRESH_SOURCE_MODE_KEY) or "").strip() in {
            "inference_first",
            "reference_assisted",
        }

    def _safe_body_refresh_presentation_intent(self, metadata: dict[str, Any]) -> dict[str, Any]:
        raw = metadata.get(_BODY_REFRESH_PRESENTATION_INTENT_KEY)
        if raw is None:
            return unspecified_body_refresh_presentation_intent()
        try:
            parsed = BodyRefreshPresentationIntent.model_validate(raw)
        except ValidationError as exc:
            raise ProviderRuntimeError(
                "MCP Body Silhouette refresh presentation intent is invalid.",
                provider=self.provider_name,
                detail={
                    "failure_code": "character_card_body_refresh_presentation_intent_invalid",
                    "stage": "body_silhouette",
                    "fallback": "blocked",
                },
            ) from exc
        return parsed.model_dump(mode="json")

    def _safe_body_silhouette_hair_continuity_contract(
        self,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        source = metadata.get("professional_body_silhouette_source_contract")
        if not isinstance(source, dict):
            planning_metadata = metadata.get("professional_planning_metadata")
            if isinstance(planning_metadata, dict):
                source = planning_metadata.get("professional_body_silhouette_source_contract")
        raw = source.get("hair_continuity_contract") if isinstance(source, dict) else None
        if raw is None:
            raise ProviderRuntimeError(
                "MCP Body Silhouette hair continuity contract is missing.",
                provider=self.provider_name,
                detail={
                    "failure_code": "character_card_body_hair_continuity_contract_missing",
                    "stage": "body_silhouette",
                    "fallback": "blocked",
                },
            )
        try:
            return BodySilhouetteHairContinuityContract.model_validate(raw).model_dump(mode="json")
        except ValidationError as exc:
            raise ProviderRuntimeError(
                "MCP Body Silhouette hair continuity contract is invalid.",
                provider=self.provider_name,
                detail={
                    "failure_code": "character_card_body_hair_continuity_contract_invalid",
                    "stage": "body_silhouette",
                    "fallback": "blocked",
                },
            ) from exc

    def _safe_body_silhouette_backdrop_presentation_contract(
        self,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        source = metadata.get("professional_body_silhouette_source_contract")
        if not isinstance(source, dict):
            planning_metadata = metadata.get("professional_planning_metadata")
            if isinstance(planning_metadata, dict):
                source = planning_metadata.get("professional_body_silhouette_source_contract")
        raw = source.get("backdrop_presentation_contract") if isinstance(source, dict) else None
        if raw is None:
            raise ProviderRuntimeError(
                "MCP Body Silhouette backdrop presentation contract is missing.",
                provider=self.provider_name,
                detail={
                    "failure_code": "character_card_body_backdrop_presentation_contract_missing",
                    "stage": "body_silhouette",
                    "fallback": "blocked",
                },
            )
        try:
            return BodySilhouetteBackdropPresentationContract.model_validate(raw).model_dump(mode="json")
        except ValidationError as exc:
            raise ProviderRuntimeError(
                "MCP Body Silhouette backdrop presentation contract is invalid.",
                provider=self.provider_name,
                detail={
                    "failure_code": "character_card_body_backdrop_presentation_contract_invalid",
                    "stage": "body_silhouette",
                    "fallback": "blocked",
                },
            ) from exc

    def _reject_superseded_body_wardrobe_payload(self, metadata: dict[str, Any]) -> None:
        if not self._contains_superseded_body_wardrobe_payload(metadata):
            return
        raise ProviderRuntimeError(
            "MCP Body Silhouette refresh received a superseded wardrobe payload.",
            provider=self.provider_name,
            detail={
                "failure_code": "character_card_body_refresh_superseded_wardrobe_payload",
                "stage": "body_silhouette",
                "fallback": "blocked",
            },
        )

    def _contains_superseded_body_wardrobe_payload(self, value: Any) -> bool:
        if isinstance(value, dict):
            for key, item in value.items():
                if str(key) == "body_silhouette_wardrobe_contract":
                    return True
                if (
                    str(key) == "contract_version"
                    and str(item) == _SUPERSEDED_BODY_WARDROBE_CONTRACT_VERSION
                ):
                    return True
                if self._contains_superseded_body_wardrobe_payload(item):
                    return True
            return False
        if isinstance(value, list):
            return any(self._contains_superseded_body_wardrobe_payload(item) for item in value)
        return False

    def _assert_character_card_body_mcp_materialization_prompt_current(
        self,
        metadata: dict[str, Any],
        prompt: str,
    ) -> None:
        if not self._is_character_card_body_mcp_materialization(metadata):
            return
        findings = body_silhouette_mcp_materialization_prompt_findings(prompt)
        if not findings:
            return
        failure_code = (
            "character_card_body_mcp_clothing_absence_contract_invalid"
            if BODY_SILHOUETTE_MCP_CLOTHING_ABSENCE_FINDING in findings
            else "character_card_body_mcp_source_contract_invalid"
        )
        raise ProviderRuntimeError(
            "MCP Body Silhouette handoff carries non-Body-owned prompt channels.",
            provider=self.provider_name,
            detail={
                "failure_code": failure_code,
                "contract_version": body_silhouette_mcp_materialization_channel_contract()["contract_version"],
                "forbidden_channel_findings": list(findings),
                "stage": "body_silhouette",
                "fallback": "blocked",
            },
        )

    def _mcp_expected_checkpoint_context(
        self,
        request: GenerationRequest,
        *,
        context: dict[str, Any],
        reference_assets: list[dict[str, Any]],
        rendering_contract: dict[str, Any],
    ) -> dict[str, Any]:
        metadata = self._generation_request_metadata(request)
        job_id = str(metadata.get("job_id") or "v3_job")
        retry_attempt = self._retry_attempt(request)
        candidate_id_parts: list[Any] = [
            "candidate",
            request.generation_plan.asset_id,
            request.prompt_compilation.prompt_compilation_id,
            "codex_builtin_imagegen",
            "gpt-image-2",
            0,
        ]
        if retry_attempt:
            candidate_id_parts.append(f"retry_{retry_attempt}")
        candidate_id = stable_id(*candidate_id_parts)
        reference_hashes = self.handoff_store._reference_hashes(reference_assets)
        reference_fingerprint = self.handoff_store._reference_semantic_fingerprint(
            reference_assets,
            reference_hashes,
        )
        rendering_fingerprint = self.handoff_store._rendering_contract_fingerprint(rendering_contract)
        output_id = "v3_output_" + hashlib.sha256(
            "|".join(
                [
                    "mcp_output_checkpoint",
                    str(context.get("operation_id") or ""),
                    candidate_id,
                    str(context.get("prompt_sha256") or ""),
                    reference_fingerprint,
                    rendering_fingerprint,
                ]
            ).encode("utf-8")
        ).hexdigest()[:20]
        return {
            "operation_id": str(context.get("operation_id") or ""),
            "job_id": job_id,
            "candidate_id": candidate_id,
            "output_id": output_id,
            "prompt_sha256": str(context.get("prompt_sha256") or ""),
            "reference_semantic_fingerprint": reference_fingerprint,
            "rendering_contract_fingerprint": rendering_fingerprint,
        }

    def _existing_mcp_handoff_context(
        self,
        request: GenerationRequest,
        *,
        current_context: dict[str, Any],
        current_reference_assets: list[dict[str, Any]],
        current_rendering_contract: dict[str, Any],
    ) -> dict[str, Any] | None:
        metadata = self._generation_request_metadata(request)
        materialization = metadata.get("mcp_materialization")
        if not isinstance(materialization, dict):
            return None
        handoff_id = str(materialization.get("handoff_id") or "").strip()
        if not handoff_id:
            return None
        handoff = self.handoff_store.get(handoff_id)
        if handoff is None:
            raise ProviderRuntimeError(
                "MCP materialization handoff is missing.",
                provider=self.provider_name,
                detail={"failure_code": "mcp_materialization_not_found", "handoff_id": handoff_id},
            )
        if str(handoff.get("operation_id") or "") != str(current_context.get("operation_id") or ""):
            raise ProviderRuntimeError(
                "MCP materialization operation does not match the current stage.",
                provider=self.provider_name,
                detail={"failure_code": "mcp_materialization_operation_mismatch", "handoff_id": handoff_id},
            )
        handoff_status = str(handoff.get("status") or "").strip().lower()
        expected_hashes = list(handoff.get("reference_asset_hashes") or [])
        current_hashes = self.handoff_store._reference_hashes(current_reference_assets)
        if current_hashes != expected_hashes:
            if handoff_status == "pending":
                return None
            raise ProviderRuntimeError(
                "MCP materialization references do not match the current stage.",
                provider=self.provider_name,
                detail={"failure_code": "mcp_materialization_reference_mismatch", "handoff_id": handoff_id},
            )
        handoff_reference_fingerprint = self.handoff_store._existing_reference_semantic_fingerprint(handoff)
        current_reference_fingerprint = self.handoff_store._reference_semantic_fingerprint(
            current_reference_assets,
            current_hashes,
        )
        if handoff_reference_fingerprint and handoff_reference_fingerprint != current_reference_fingerprint:
            if handoff_status == "pending":
                return None
            raise ProviderRuntimeError(
                "MCP materialization reference semantics do not match the current stage.",
                provider=self.provider_name,
                detail={"failure_code": "mcp_materialization_reference_semantic_mismatch", "handoff_id": handoff_id},
            )
        handoff_contract = dict(handoff.get("rendering_contract") or {})
        try:
            handoff_rendering_fingerprint = self.handoff_store._rendering_contract_fingerprint(
                handoff_contract
            )
            current_rendering_fingerprint = self.handoff_store._rendering_contract_fingerprint(
                current_rendering_contract
            )
        except McpMaterializationError as exc:
            if handoff_status == "pending":
                return None
            raise ProviderRuntimeError(
                "MCP materialization rendering contract does not match the current stage.",
                provider=self.provider_name,
                detail={
                    "failure_code": "mcp_materialization_rendering_contract_mismatch",
                    "handoff_id": handoff_id,
                },
            ) from exc
        if handoff_rendering_fingerprint != current_rendering_fingerprint:
            if handoff_status == "pending":
                return None
            if not self._strict_body_handoff_resume_contract_compatible(
                metadata,
                frozen_rendering_contract=handoff_contract,
                current_rendering_contract=current_rendering_contract,
            ):
                raise ProviderRuntimeError(
                    "MCP materialization rendering contract does not match the current stage.",
                    provider=self.provider_name,
                    detail={
                        "failure_code": "mcp_materialization_rendering_contract_mismatch",
                        "handoff_id": handoff_id,
                    },
                )
        frozen_checkpoint = handoff.get("output_checkpoint")
        if not isinstance(frozen_checkpoint, dict):
            frozen_checkpoint = handoff.get("mcp_checkpoint")
        return {
            "operation_id": handoff["operation_id"],
            "canonical_prompt": handoff["canonical_prompt"],
            "prompt_sha256": handoff["prompt_sha256"],
            "reference_assets": [dict(item or {}) for item in handoff.get("reference_assets", [])],
            "reference_asset_hashes": expected_hashes,
            "rendering_contract": handoff_contract,
            "handoff_id": handoff_id,
            "resume_from_handoff": True,
            "expected_checkpoint": (
                dict(frozen_checkpoint)
                if isinstance(frozen_checkpoint, dict)
                else None
            ),
        }

    def _strict_body_handoff_resume_contract_compatible(
        self,
        metadata: dict[str, Any],
        *,
        frozen_rendering_contract: dict[str, Any],
        current_rendering_contract: dict[str, Any],
    ) -> bool:
        """Permit only the known ProductApi strict/body resume envelope drift.

        The submitted handoff's rendering contract is the frozen server-owned
        authority once nonce, operation id, prompt hash and references have
        matched.  A ProductApi resume can rebuild the current app request from
        the strict job envelope, which may surface ``quality=strict`` or
        ``quality=medium`` and omit ``input_fidelity`` even though the original
        MCP renderer handoff was frozen as ``quality=high`` with high input
        fidelity.  This exception is deliberately limited to strict Body
        Silhouette handoffs whose Body channel contract and request-scoped
        presentation intent still match.
        """

        if not (
            self._is_character_card_body_mcp_materialization(metadata)
            and self._is_strict_character_card_body_refresh(metadata)
        ):
            return False
        try:
            frozen = self.handoff_store._safe_rendering_contract(
                frozen_rendering_contract,
                require_body_rendering_contract=True,
            )
            current = self.handoff_store._safe_rendering_contract(
                current_rendering_contract,
                require_body_rendering_contract=True,
            )
        except McpMaterializationError:
            return False
        body_keys = {
            "body_silhouette_mcp_materialization_channel_contract",
            "body_refresh_presentation_intent",
        }
        for key in body_keys:
            if frozen.get(key) != current.get(key):
                return False
        ignored_resume_envelope_keys = {"quality", "input_fidelity"}
        frozen_stable = {
            key: value
            for key, value in frozen.items()
            if key not in ignored_resume_envelope_keys
        }
        current_stable = {
            key: value
            for key, value in current.items()
            if key not in ignored_resume_envelope_keys
        }
        if frozen_stable != current_stable:
            return False
        frozen_quality = str(frozen.get("quality") or "").strip()
        current_quality = str(current.get("quality") or "").strip()
        allowed_quality_drifts = {("high", "strict"), ("high", "medium")}
        if frozen_quality != current_quality and (frozen_quality, current_quality) not in allowed_quality_drifts:
            return False
        frozen_input_fidelity = frozen.get("input_fidelity")
        current_input_fidelity = current.get("input_fidelity")
        if frozen_input_fidelity != current_input_fidelity and not (
            frozen_input_fidelity == "high" and current_input_fidelity is None
        ):
            return False
        return True

    def _run_app_provider_with_timeout_retry(
        self,
        provider_name: str,
        app_request,
        reference_assets: list[dict[str, Any]],
        *,
        reference_input_execution: dict[str, Any],
    ):
        variables = dict(getattr(app_request.prompt_plan, "variables", {}) or {})
        context = dict(variables.get("mcp_materialization_context") or {})
        if not context:
            raise ProviderRuntimeError(
                "MCP materialization context is missing.",
                provider=self.provider_name,
                detail={"failure_code": "mcp_materialization_contract_incomplete"},
            )
        try:
            handoff_id = str(context.get("handoff_id") or "").strip()
            handoff = self.handoff_store.get(handoff_id) if handoff_id else None
            if handoff is None:
                handoff = self.handoff_store.ensure_pending(
                    operation_id=str(context.get("operation_id") or ""),
                    prompt=str(context.get("canonical_prompt") or ""),
                    prompt_sha256=str(context.get("prompt_sha256") or ""),
                    reference_assets=list(context.get("reference_assets") or []),
                    rendering_contract=dict(context.get("rendering_contract") or {}),
                    require_body_rendering_contract=(
                        context.get("require_body_rendering_contract") is True
                    ),
                )
            expected_checkpoint = (
                dict(context.get("expected_checkpoint"))
                if isinstance(context.get("expected_checkpoint"), dict)
                else {}
            )
            artifact = self.handoff_store.consume(
                str(handoff["handoff_id"]),
                expected_checkpoint=expected_checkpoint,
            )
        except McpMaterializationError as exc:
            code = exc.code
            summary = {
                "executed_count": 0,
                "max_attempts": 1,
                "fresh_upstream_requests": 0,
                "final_status": "pending" if code == "mcp_materialization_pending" else "failed",
                "final_classification": "mcp_handoff_pending" if code == "mcp_materialization_pending" else "non_retryable_provider_failure",
                "final_failure_code": code,
                "attempts": [],
                "execution_audit": {"generation_channel": "mcp", "outer_max_attempts": 1},
                "mcp_handoff_id": handoff.get("handoff_id") if "handoff" in locals() else None,
            }
            self._last_provider_failure_retry_summary = summary
            error = ProviderRuntimeError(
                "MCP image handoff is waiting for one submitted image artifact." if code == "mcp_materialization_pending" else "MCP image handoff failed.",
                provider=self.provider_name,
                detail={
                    "failure_code": code,
                    "handoff_id": summary.get("mcp_handoff_id"),
                    "safe_message": "Submit the image from the local Codex ImageGen conversation, then resume the same Character Card stage.",
                },
            )
            setattr(error, "provider_failure_retry", summary)
            raise error from exc
        self._last_provider_failure_retry_summary = {
            "executed_count": 0,
            "max_attempts": 1,
            "fresh_upstream_requests": 0,
            "final_status": "succeeded",
            "final_classification": "mcp_materialization_submitted",
            "final_failure_code": None,
            "attempts": [{"attempt": 1, "status": "succeeded"}],
            "execution_audit": {"generation_channel": "mcp", "outer_max_attempts": 1},
            "mcp_handoff_id": handoff["handoff_id"],
            "mcp_expected_checkpoint": dict(context.get("expected_checkpoint") or {}),
        }
        expected_checkpoint = (
            dict(context.get("expected_checkpoint"))
            if isinstance(context.get("expected_checkpoint"), dict)
            else {}
        )
        return SimpleNamespace(
            outputs=[
                {
                    "b64_json": artifact["artifact_base64"],
                    "mime_type": artifact["artifact_mime_type"],
                    "format": artifact["artifact_format"],
                    "output_id": expected_checkpoint.get("output_id"),
                    "api_operation": (context.get("rendering_contract") or {}).get("api_operation"),
                    "request_index": 0,
                    "mcp_materialization": {
                        "handoff_id": handoff["handoff_id"],
                        "operation_id": str(context.get("operation_id") or ""),
                        "checkpoint_status": artifact.get("checkpoint_status"),
                        "expected_checkpoint": expected_checkpoint,
                        "artifact_sha256": artifact.get("artifact_sha256"),
                    },
                }
            ],
            provider="codex_builtin_imagegen",
            model="gpt-image-2",
            raw_response_summary={
                "output_count": 1,
                "mcp_handoff_id": handoff["handoff_id"],
                "mcp_expected_checkpoint": expected_checkpoint,
                "artifact_sha256": artifact.get("artifact_sha256"),
            },
        )

def _run_async_blocking(coro, *, timeout_seconds: float | None = None):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        if timeout_seconds and timeout_seconds > 0:
            return asyncio.run(asyncio.wait_for(coro, timeout=timeout_seconds))
        return asyncio.run(coro)

    result: dict[str, Any] = {}

    def runner() -> None:
        try:
            result["value"] = asyncio.run(coro)
        except BaseException as exc:
            result["error"] = exc

    thread = threading.Thread(target=runner, name="v3-production-provider", daemon=True)
    thread.start()
    thread.join(timeout=max(0.0, float(timeout_seconds or 0.0)) or None)
    if thread.is_alive():
        raise TimeoutError(f"V3 production provider timed out after {timeout_seconds:.0f} seconds.")
    if "error" in result:
        raise result["error"]
    return result.get("value")


def _v1_reference_role(role: str | None) -> str:
    mapping = {
        "product_reference": "subject_reference",
        "unknown_reference": "subject_reference",
        "logo_reference": "logo_overlay",
        "face_reference": "portrait_identity",
        "portrait_identity": "portrait_identity",
        "identity_reference": "portrait_identity",
        "character_reference": "portrait_identity",
        "background_reference": "background_reference",
        "composition_reference": "composition_reference",
        "style_reference": "style_reference",
        "color_reference": "style_reference",
        "negative_reference": "negative_reference",
    }
    return mapping.get(str(role or ""), "subject_reference")


def _doc97_view_matches(view_hint: str, target_view: str) -> bool:
    if target_view == "unknown":
        return view_hint in {"front", "unknown"}
    if target_view == "profile":
        return view_hint in {"left_profile", "right_profile", "profile"}
    return view_hint == target_view


def _doc97_score(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
