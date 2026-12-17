"""Central Creative Brain for V3.0 planning foundation."""

from __future__ import annotations

from ..reference_input_plan import PLAN_KEY, plan_from_metadata

import hashlib
from pathlib import Path
from typing import Any

from .context import PipelineContext
from .rules import RULE_VERSION, stable_id
from .doc281_output_plan_binding import (
    DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY,
    doc73_batch_plan_digest,
    validate_doc73_binding,
)
from ..agents import (
    AssetPackagerAgent,
    BrandMemoryAgent,
    CommercialStrategyAgent,
    CreativeDirectorAgent,
    GenerationRouterAgent,
    IntentAgent,
    LayoutAgent,
    PromptCompilerAgent,
    SeriesPlannerAgent,
)
from ..brand_memory.profile_service import BrandProfileService
from ..evaluation import MockScoringProvider, RuleBasedPlanningScorer, RuleBasedRefinementProvider
from ..generation_router import (
    GenerationRouter,
    build_provider_generation_request,
    safe_runtime_execution_budget,
    select_best_candidate,
)
from ..schemas import CandidateResult, EvaluationReport, PlanningResult, ProviderStrategy, Recommendation, ReferenceAsset
from ..visual_assets.body_proportion_evidence_profile import BodyRefreshAnalysisContext
from ..vertical_agents import VerticalAgentRegistry
from ..shared_capabilities.visual_cluster.contracts import (
    VariationExecutionContractResolutionError,
    resolve_general_format_layout_render_spec,
)


def _bounded_requested_image_count(value: object) -> int:
    try:
        return max(1, int(value or 2))
    except (TypeError, ValueError):
        return 2


def _requested_image_count_for_context(context: PipelineContext) -> int | None:
    raw_count = context.metadata.get("requested_image_count")
    if raw_count is not None:
        return _bounded_requested_image_count(raw_count)
    return len(context.series_plan.assets) if context.series_plan else None


class GenerationOutputCountMismatch(RuntimeError):
    """Raised when generic generation cannot materialize every planned output."""

    code = "v3_output_count_mismatch"


class CentralCreativeBrain:
    """Orchestrates the V3 planning-only commercial creative pipeline."""

    def __init__(
        self,
        brand_profile_service: BrandProfileService | None = None,
        vertical_registry: VerticalAgentRegistry | None = None,
        generation_router: GenerationRouter | None = None,
    ) -> None:
        self.intent_agent = IntentAgent()
        self.commercial_strategy_agent = CommercialStrategyAgent()
        self.brand_memory_agent = BrandMemoryAgent(brand_profile_service)
        self.creative_director_agent = CreativeDirectorAgent()
        self.series_planner_agent = SeriesPlannerAgent()
        self.layout_agent = LayoutAgent()
        self.prompt_compiler_agent = PromptCompilerAgent()
        self.generation_router_agent = GenerationRouterAgent()
        self.asset_packager_agent = AssetPackagerAgent()
        self.scorer = RuleBasedPlanningScorer()
        self.generation_scorer = MockScoringProvider()
        self.refinement_provider = RuleBasedRefinementProvider()
        self.generation_router = generation_router or GenerationRouter()
        self.vertical_registry = vertical_registry or VerticalAgentRegistry()

    def run_creative_planning(
        self,
        user_input: str,
        optional_brand_id: str | None = None,
        optional_template_id: str | None = None,
        runtime_metadata: dict | None = None,
    ) -> PlanningResult:
        context = self._create_base_context(
            user_input,
            optional_brand_id,
            optional_template_id=optional_template_id,
            runtime_metadata=runtime_metadata,
        )
        job = context.creative_job
        brand_profile = context.brand_profile
        selected_pack = context.selected_vertical_pack

        for index, asset in enumerate(context.series_plan.assets):
            asset = self._asset_with_mode_role(context, asset, index)
            layout_plan = self.layout_agent.create_layout_plan(
                job,
                asset,
                context.commercial_brief,
                context.creative_plan,
                brand_profile,
            ).output
            layout_plan = selected_pack.refine_layout_plan(context, layout_plan)
            prompt = self.prompt_compiler_agent.compile_prompt(
                context.commercial_brief,
                context.creative_plan,
                layout_plan,
                brand_profile,
                llm_brain=self._llm_brain_metadata(context),
            ).output
            prompt = selected_pack.refine_prompt_compilation(context, prompt)
            condition_plan, generation_plan = self.generation_router_agent.create_generation_contracts(
                asset,
                brand_profile,
                prompt,
                layout_plan=layout_plan,
                creative_plan=context.creative_plan,
            ).output
            mode_role_recipe = self._mode_role_recipe_for_asset(context, asset, index)
            role_plan = self._role_specific_generation_plan_metadata(context)
            mode_policy = self._mode_execution_policy_metadata(context)
            generation_plan.metadata = {
                **generation_plan.metadata,
                "job_id": job.job_id,
                "uploaded_assets": context.metadata.get("uploaded_assets", []),
                "reference_assets": context.metadata.get("reference_assets", []),
                "provider_image_options": context.metadata.get("provider_image_options"),
                # Doc269's Product API-issued E-Commerce renderer plan is a
                # per-output transport receipt. It is not interpreted by the
                # shared planner; it must only survive until the specialized
                # provider materializer verifies it.
                "physical_renderer_reference_plans": context.metadata.get(
                    "physical_renderer_reference_plans"
                ),
                "doc269_selected_continuation_admissions": context.metadata.get(
                    "doc269_selected_continuation_admissions"
                ),
                "shared_capabilities": context.metadata.get("shared_capabilities", {}),
                "visual_cluster": self._visual_cluster_metadata(context),
                "llm_brain": self._llm_brain_metadata(context),
                "require_real_images": bool(
                    context.metadata.get("require_real_images")
                    or context.metadata.get("real_image_generation")
                ),
                "real_image_generation": bool(context.metadata.get("real_image_generation")),
                "mode_execution_policy": mode_policy,
                "role_specific_generation_plan": role_plan,
                "mode_role_recipe": mode_role_recipe,
                "mode_role_key": mode_role_recipe.get("role_key") if mode_role_recipe else None,
                "mode_role_label": mode_role_recipe.get("label") if mode_role_recipe else None,
                "variation_mode_binding": context.metadata.get("variation_mode_binding"),
                "variation_execution_semantic_evidence_required": context.metadata.get(
                    "variation_execution_semantic_evidence_required"
                ),
                "output_index": index,
                # Doc281 has a frozen server receipt per planned output. The
                # router may transport these digest-only facts but Provider
                # response fields cannot create or select them.
                "doc270_general_command_identity": context.metadata.get(
                    "doc270_general_command_identity"
                ),
                "doc281_general_output_source_bindings_v1": context.metadata.get(
                    "doc281_general_output_source_bindings_v1"
                ),
                "doc270_general_original_source_projection": context.metadata.get(
                    "doc270_general_original_source_projection"
                ),
                "doc270_ecommerce_command_identity": context.metadata.get(
                    "doc270_ecommerce_command_identity"
                ),
                "doc270_ecommerce_view_activation_receipts": context.metadata.get(
                    "doc270_ecommerce_view_activation_receipts"
                ),
                "project_id": context.metadata.get("project_id"),
                "template_id": context.metadata.get("template_id"),
                "scenario_id": context.metadata.get("scenario_id"),
                "ecommerce_creative_context": context.metadata.get("ecommerce_creative_context"),
                "professional_product_truth_required": context.metadata.get(
                    "professional_product_truth_required"
                ),
                "professional_ecommerce_product_truth_pool_asset_ids": context.metadata.get(
                    "professional_ecommerce_product_truth_pool_asset_ids"
                ),
                # Product API issues these typed, output-bound contracts before
                # planning. Keep them on every generation plan so the later
                # execution pass cannot retain only the pool summary and lose
                # the admission/projection authority needed by Provider.
                "professional_ecommerce_contract_authority": context.metadata.get(
                    "professional_ecommerce_contract_authority"
                ),
                "professional_ecommerce_product_truth_admission": context.metadata.get(
                    "professional_ecommerce_product_truth_admission"
                ),
                "professional_ecommerce_physical_product_projection": context.metadata.get(
                    "professional_ecommerce_physical_product_projection"
                ),
                "professional_ecommerce_physical_product_projections": context.metadata.get(
                    "professional_ecommerce_physical_product_projections"
                ),
                "physical_renderer_reference_plans": context.metadata.get(
                    "physical_renderer_reference_plans"
                ),
                "doc269_selected_continuation_admissions": context.metadata.get(
                    "doc269_selected_continuation_admissions"
                ),
                # Renderer choice is transport provenance, not creative
                # direction. Preserve it in the frozen plan so the shared
                # output record cannot mislabel a Codex/MCP materialization
                # as an ordinary Provider result.
                "generation_channel": context.metadata.get("generation_channel", "provider"),
                "mcp_operation_id": context.metadata.get("mcp_operation_id"),
                "mcp_materialization": context.metadata.get("mcp_materialization"),
                # These values were already validated against the immutable
                # activation-plan metadata by ScenarioRuntime.  Preserve them
                # when CentralCreativeBrain creates the per-output plan;
                # otherwise the Provider sees the ordinary identity-reference
                # policy and expands every source into two derivatives.
                "professional_identity_reference_strategy": context.metadata.get(
                    "professional_identity_reference_strategy"
                ),
                "professional_reference_stage": context.metadata.get(
                    "professional_reference_stage"
                ),
                "professional_anchor_capture_scope": context.metadata.get("professional_anchor_capture_scope"),
                "professional_anchor_reference_assets": context.metadata.get(
                    "professional_anchor_reference_assets"
                ),
                "professional_anchor_initial_multi_source": context.metadata.get(
                    "professional_anchor_initial_multi_source"
                ),
                # Character Card stage jobs use the same Provider/MCP
                # materialization path as anchor-pack stages, but their
                # stage/slot/round/reference identity is owned by the
                # Product API lifecycle request.  Keep those immutable fields
                # on the per-output generation plan so Provider factory,
                # MCP handoff matching and slot review all read the same
                # authority instead of falling back to ordinary portrait
                # reference ordering.
                "professional_character_card_preparation": context.metadata.get(
                    "professional_character_card_preparation"
                ),
                "professional_character_card_stage": context.metadata.get(
                    "professional_character_card_stage"
                ),
                "professional_character_card_slot": context.metadata.get(
                    "professional_character_card_slot"
                ),
                "professional_character_card_source_class": context.metadata.get(
                    "professional_character_card_source_class"
                ),
                "professional_character_card_candidate_index": context.metadata.get(
                    "professional_character_card_candidate_index"
                ),
                "professional_character_card_candidate_count": context.metadata.get(
                    "professional_character_card_candidate_count"
                ),
                "professional_character_card_body_refresh_source_mode": context.metadata.get(
                    "professional_character_card_body_refresh_source_mode"
                ),
                "professional_character_card_body_model_context": context.metadata.get(
                    "professional_character_card_body_model_context"
                ),
                "professional_character_card_body_refresh_contract_required": context.metadata.get(
                    "professional_character_card_body_refresh_contract_required"
                ),
                "professional_character_card_body_refresh_presentation_intent": context.metadata.get(
                    "professional_character_card_body_refresh_presentation_intent"
                ),
                "professional_character_card_attempt_round": context.metadata.get(
                    "professional_character_card_attempt_round"
                ),
                "professional_character_card_reference_output_ids": context.metadata.get(
                    "professional_character_card_reference_output_ids"
                ),
                "professional_planning_metadata": context.metadata.get("professional_planning_metadata"),
                "visual_auto_retry_active": context.metadata.get("visual_auto_retry_active", False),
                "visual_auto_retry_attempt": context.metadata.get("visual_auto_retry_attempt"),
                "retry_attempt": context.metadata.get("retry_attempt"),
                "visual_retry_reason_codes": context.metadata.get("visual_retry_reason_codes", []),
                "visual_retry_patch": context.metadata.get("visual_retry_patch", {}),
                "industry": context.commercial_brief.industry.value if context.commercial_brief else None,
                "user_input": context.user_input,
                "normalized_input": context.commercial_brief.metadata.get("normalized_input")
                if context.commercial_brief
                else context.user_input,
            }
            evaluation = self.scorer.score(
                asset_spec=asset,
                commercial_brief=context.commercial_brief,
                brand_profile=brand_profile,
                creative_plan=context.creative_plan,
                layout_plan=layout_plan,
                prompt_compilation=prompt,
            )
            context.layout_plans.append(layout_plan)
            context.prompt_compilations.append(prompt)
            context.condition_plans.append(condition_plan)
            context.generation_plans.append(generation_plan)
            context.evaluation_reports.append(evaluation)

        memory_update = self.brand_memory_agent.propose_memory_update(
            brand_profile,
            accepted_asset_ids=[asset.asset_id for asset in context.series_plan.assets],
            style_tags=context.creative_plan.color_strategy + context.commercial_brief.visual_tone,
            planning_only=True,
        )
        asset_pack = self.asset_packager_agent.create_asset_pack(
            job,
            brand_profile,
            context.series_plan,
            context.layout_plans,
            context.prompt_compilations,
            context.evaluation_reports,
            memory_update,
        ).output
        context.asset_pack = asset_pack

        return PlanningResult(
            planning_result_id=stable_id("planning_result", job.job_id, context.series_plan.series_plan_id),
            creative_job=job,
            commercial_brief=context.commercial_brief,
            brand_profile=brand_profile,
            creative_plan=context.creative_plan,
            series_plan=context.series_plan,
            layout_plans=context.layout_plans,
            prompt_compilations=context.prompt_compilations,
            condition_plans=context.condition_plans,
            generation_plans=context.generation_plans,
            evaluation_reports=context.evaluation_reports,
            asset_pack=asset_pack,
            metadata={
                "source_agent": "CentralCreativeBrain",
                "rules_version": RULE_VERSION,
                "selected_vertical_pack": selected_pack.name,
                "vertical_pack_metadata": selected_pack.metadata(),
                "planning_only": True,
                "v3_independent_runtime": True,
                "llm_brain": self._llm_brain_metadata(context),
                "scenario_id": context.metadata.get("scenario_id"),
                "template_id": context.metadata.get("template_id"),
                "shared_capabilities": context.metadata.get("shared_capabilities", {}),
                "visual_cluster": self._visual_cluster_metadata(context),
                "requested_image_count": _requested_image_count_for_context(context),
                "requested_image_aspect_ratio": context.metadata.get("requested_image_aspect_ratio"),
                "requested_image_aspect_ratio_source": context.metadata.get(
                    "requested_image_aspect_ratio_source"
                ),
                "effective_variation_mode": context.metadata.get("effective_variation_mode")
                or context.metadata.get("variation_mode"),
            },
        )

    def run_generation_loop(
        self,
        user_input: str,
        optional_brand_id: str | None = None,
        optional_template_id: str | None = None,
        mock_profile: str = "balanced",
        apply_memory_update: bool = False,
        provider_strategy: ProviderStrategy = ProviderStrategy.MOCK_GENERATION,
        runtime_metadata: dict | None = None,
        body_refresh_analysis_context: BodyRefreshAnalysisContext | None = None,
        generation_asset_ids: list[str] | None = None,
    ) -> PlanningResult:
        context = self._create_base_context(
            user_input,
            optional_brand_id,
            optional_template_id=optional_template_id,
            runtime_metadata=runtime_metadata,
        )
        job = context.creative_job
        brand_profile = context.brand_profile
        selected_pack = context.selected_vertical_pack
        pack_warnings: list[str] = []
        use_mock_generation = provider_strategy == ProviderStrategy.MOCK_GENERATION
        explicit_references_present = self._has_explicit_user_reference_assets(context)
        auto_identity_anchor_state = self._project_auto_identity_anchor_state(context)
        frozen_reference_plan = plan_from_metadata(context.metadata)
        frozen_plan_facts = frozen_reference_plan.facts() if frozen_reference_plan else {}
        same_batch_plan_eligible = frozen_reference_plan is None or (
            frozen_plan_facts.get("project_mode") == "standard"
            and not frozen_plan_facts.get("has_explicit_continuity_anchor")
            and not frozen_plan_facts.get("has_direct_reference_inputs")
            and frozen_reference_plan.as_dict().get("anchor_auto_enabled") is True
        )
        auto_identity_anchor_enabled = (
            same_batch_plan_eligible
            and not use_mock_generation
            and not explicit_references_present
            and self._is_human_identity_suite_context(context)
            and self._generated_output_reference_chain_allowed(context)
            and auto_identity_anchor_state not in {"unbound", "invalid"}
        )
        auto_identity_anchor_reference: dict[str, Any] | None = None
        role_execution_records: list[dict[str, Any]] = []
        require_independent_role_terminal_states = self._requires_independent_role_terminal_states(context)
        requested_image_count = _requested_image_count_for_context(context)
        planned_asset_count = len(context.series_plan.assets) if context.series_plan else 0
        batch_plan_digest = self._doc73_batch_plan_digest(context)
        context.metadata["doc73_batch_plan_digest"] = batch_plan_digest
        if auto_identity_anchor_enabled:
            auto_identity_anchor_reference = self._auto_identity_anchor_reference_from_receipt(
                context.metadata.get("doc73_auto_identity_anchor_receipt"),
                context.metadata.get("doc73_auto_identity_anchor_reference"),
                context=context,
            )
        if (
            not require_independent_role_terminal_states
            and requested_image_count is not None
            and planned_asset_count != requested_image_count
        ):
            raise GenerationOutputCountMismatch(
                f"expected={requested_image_count}; planned={planned_asset_count}"
            )

        execution_ids = set(generation_asset_ids) if generation_asset_ids is not None else None
        if execution_ids is not None and (
            not execution_ids or not execution_ids <= {asset.asset_id for asset in context.series_plan.assets}
        ):
            raise GenerationOutputCountMismatch("retry asset scope does not match the frozen plan")
        execution_count = len(execution_ids) if execution_ids is not None else requested_image_count
        # General images have independent signed directions. A confirmed Bridge
        # failure has no pixels for that slot; it must not erase ready siblings.
        allow_partial_images = (
            not use_mock_generation
            and execution_ids is None
            and context.metadata.get("template_id") == "general_template"
            and context.metadata.get("generation_channel") != "mcp"
        )
        failed_image_slots: list[dict[str, Any]] = []
        first_image_failure: Exception | None = None
        for index, asset in enumerate(context.series_plan.assets):
            if execution_ids is not None and asset.asset_id not in execution_ids:
                continue
            asset = self._asset_with_mode_role(context, asset, index)
            layout_plan = self.layout_agent.create_layout_plan(
                job,
                asset,
                context.commercial_brief,
                context.creative_plan,
                brand_profile,
            ).output
            layout_plan = selected_pack.refine_layout_plan(context, layout_plan)
            prompt = self.prompt_compiler_agent.compile_prompt(
                context.commercial_brief,
                context.creative_plan,
                layout_plan,
                brand_profile,
                llm_brain=self._llm_brain_metadata(context),
            ).output
            prompt = selected_pack.refine_prompt_compilation(context, prompt)
            condition_plan, generation_plan = self.generation_router_agent.create_generation_contracts(
                asset,
                brand_profile,
                prompt,
                provider_strategy=provider_strategy,
                layout_plan=layout_plan,
                creative_plan=context.creative_plan,
            ).output
            mode_role_recipe = self._mode_role_recipe_for_asset(context, asset, index)
            role_plan = self._role_specific_generation_plan_metadata(context)
            mode_policy = self._mode_execution_policy_metadata(context)
            generation_plan.metadata = {
                **generation_plan.metadata,
                "mock_profile": mock_profile,
                "job_id": job.job_id,
                "quality_mode": context.metadata.get("quality_mode", "standard"),
                PLAN_KEY: frozen_reference_plan.as_dict() if frozen_reference_plan else None,
                "uploaded_assets": context.metadata.get("uploaded_assets", []),
                "reference_assets": context.metadata.get("reference_assets", []),
                "llm_brain": self._llm_brain_metadata(context),
                "shared_capabilities": context.metadata.get("shared_capabilities", {}),
                "visual_cluster": self._visual_cluster_metadata(context),
                # The Scenario Runtime freezes these five records before the
                # Central Brain starts materializing assets.  Keep the full
                # execution envelope with every provider request so enforced
                # providers do not fall back to mutable cluster/metadata
                # fields while rendering an individual asset.
                "normalized_v3_job_intent": context.metadata.get("normalized_v3_job_intent"),
                "template_deliverable_plan": context.metadata.get("template_deliverable_plan"),
                "resolved_constraint_ledger": context.metadata.get("resolved_constraint_ledger"),
                "capability_execution_envelope": context.metadata.get("capability_execution_envelope"),
                "requested_image_count": _bounded_requested_image_count(context.metadata.get("requested_image_count")),
                "requested_image_size": context.metadata.get("requested_image_size"),
                "requested_image_size_source": context.metadata.get("requested_image_size_source"),
                "provider_image_options": context.metadata.get("provider_image_options"),
                "requested_image_aspect_ratio": context.metadata.get("requested_image_aspect_ratio"),
                "requested_image_aspect_ratio_source": context.metadata.get(
                    "requested_image_aspect_ratio_source"
                ),
                # A later Project Mode generate request does not repeat this
                # immutable fact.  Carry it with every materialized asset so
                # the Provider recognizes the frozen LLM-first real-image
                # contract instead of replaying local suite recipes.
                "require_real_images": bool(
                    context.metadata.get("require_real_images")
                    or context.metadata.get("real_image_generation")
                ),
                "real_image_generation": bool(context.metadata.get("real_image_generation")),
                "mode_execution_policy": mode_policy,
                "role_specific_generation_plan": role_plan,
                "mode_role_recipe": mode_role_recipe,
                "mode_role_key": mode_role_recipe.get("role_key") if mode_role_recipe else None,
                "mode_role_label": mode_role_recipe.get("label") if mode_role_recipe else None,
                "variation_mode_binding": context.metadata.get("variation_mode_binding"),
                "variation_execution_semantic_evidence_required": context.metadata.get(
                    "variation_execution_semantic_evidence_required"
                ),
                "output_index": index,
                "doc270_general_command_identity": context.metadata.get(
                    "doc270_general_command_identity"
                ),
                "doc281_general_output_source_bindings_v1": context.metadata.get(
                    "doc281_general_output_source_bindings_v1"
                ),
                "doc270_general_original_source_projection": context.metadata.get(
                    "doc270_general_original_source_projection"
                ),
                "doc270_ecommerce_command_identity": context.metadata.get(
                    "doc270_ecommerce_command_identity"
                ),
                "doc270_ecommerce_view_activation_receipts": context.metadata.get(
                    "doc270_ecommerce_view_activation_receipts"
                ),
                "doc73_batch_plan_digest": batch_plan_digest,
                "doc73_auto_identity_anchor_receipt": context.metadata.get(
                    "doc73_auto_identity_anchor_receipt"
                ),
                "doc73_auto_identity_anchor_reference": context.metadata.get(
                    "doc73_auto_identity_anchor_reference"
                ),
                "project_id": context.metadata.get("project_id"),
                "template_id": context.metadata.get("template_id"),
                "scenario_id": context.metadata.get("scenario_id"),
                "ecommerce_creative_context": context.metadata.get("ecommerce_creative_context"),
                "professional_product_truth_required": context.metadata.get(
                    "professional_product_truth_required"
                ),
                "professional_ecommerce_product_truth_pool_asset_ids": context.metadata.get(
                    "professional_ecommerce_product_truth_pool_asset_ids"
                ),
                "professional_ecommerce_contract_authority": context.metadata.get(
                    "professional_ecommerce_contract_authority"
                ),
                "professional_ecommerce_product_truth_admission": context.metadata.get(
                    "professional_ecommerce_product_truth_admission"
                ),
                "professional_ecommerce_physical_product_projection": context.metadata.get(
                    "professional_ecommerce_physical_product_projection"
                ),
                "professional_ecommerce_physical_product_projections": context.metadata.get(
                    "professional_ecommerce_physical_product_projections"
                ),
                "physical_renderer_reference_plans": context.metadata.get(
                    "physical_renderer_reference_plans"
                ),
                "doc269_selected_continuation_admissions": context.metadata.get(
                    "doc269_selected_continuation_admissions"
                ),
                # Keep the explicit renderer channel attached to every
                # materialization plan. The shared Provider/MCP adapter reads
                # this field; it must never infer the channel from the image
                # bytes or from a post-generation fallback.
                "generation_channel": context.metadata.get("generation_channel", "provider"),
                "mcp_operation_id": context.metadata.get("mcp_operation_id"),
                "mcp_materialization": context.metadata.get("mcp_materialization"),
                "professional_identity_reference_strategy": context.metadata.get(
                    "professional_identity_reference_strategy"
                ),
                "professional_reference_stage": context.metadata.get(
                    "professional_reference_stage"
                ),
                "professional_anchor_capture_scope": context.metadata.get("professional_anchor_capture_scope"),
                "professional_anchor_reference_assets": context.metadata.get(
                    "professional_anchor_reference_assets"
                ),
                "professional_anchor_initial_multi_source": context.metadata.get(
                    "professional_anchor_initial_multi_source"
                ),
                "professional_character_card_preparation": context.metadata.get(
                    "professional_character_card_preparation"
                ),
                "professional_character_card_stage": context.metadata.get(
                    "professional_character_card_stage"
                ),
                "professional_character_card_slot": context.metadata.get(
                    "professional_character_card_slot"
                ),
                "professional_character_card_source_class": context.metadata.get(
                    "professional_character_card_source_class"
                ),
                "professional_character_card_candidate_index": context.metadata.get(
                    "professional_character_card_candidate_index"
                ),
                "professional_character_card_candidate_count": context.metadata.get(
                    "professional_character_card_candidate_count"
                ),
                "professional_character_card_body_refresh_source_mode": context.metadata.get(
                    "professional_character_card_body_refresh_source_mode"
                ),
                "professional_character_card_body_model_context": context.metadata.get(
                    "professional_character_card_body_model_context"
                ),
                "professional_character_card_body_refresh_contract_required": context.metadata.get(
                    "professional_character_card_body_refresh_contract_required"
                ),
                "professional_character_card_body_refresh_presentation_intent": context.metadata.get(
                    "professional_character_card_body_refresh_presentation_intent"
                ),
                "professional_character_card_face_view_binding": context.metadata.get(
                    "professional_character_card_face_view_binding"
                ),
                "professional_body_refresh_analysis_context": context.metadata.get(
                    "professional_body_refresh_analysis_context"
                ),
                "professional_character_card_attempt_round": context.metadata.get(
                    "professional_character_card_attempt_round"
                ),
                "professional_character_card_reference_output_ids": context.metadata.get(
                    "professional_character_card_reference_output_ids"
                ),
                "professional_planning_metadata": context.metadata.get("professional_planning_metadata"),
                "visual_auto_retry_active": context.metadata.get("visual_auto_retry_active", False),
                "visual_auto_retry_attempt": context.metadata.get("visual_auto_retry_attempt"),
                "retry_attempt": context.metadata.get("retry_attempt"),
                "visual_retry_reason_codes": context.metadata.get("visual_retry_reason_codes", []),
                "visual_retry_patch": context.metadata.get("visual_retry_patch", {}),
                "industry": context.commercial_brief.industry.value if context.commercial_brief else None,
                "user_input": context.user_input,
                "normalized_input": context.commercial_brief.metadata.get("normalized_input")
                if context.commercial_brief
                else context.user_input,
                "veyra_user_id": context.metadata.get("veyra_user_id"),
                "auto_batch_identity_anchor_policy": {
                    "doc": "73",
                    "enabled": auto_identity_anchor_enabled,
                    "user_reference_priority": True,
                    "explicit_references_present": explicit_references_present,
                    "source_rule": "first_generated_output_if_no_user_reference",
                },
            }
            if frozen_reference_plan is None:
                generation_plan.metadata.pop(PLAN_KEY, None)
            if auto_identity_anchor_reference is not None:
                generation_plan.metadata = self._with_auto_identity_anchor_reference(
                    generation_plan.metadata,
                    auto_identity_anchor_reference,
                )
                if frozen_reference_plan is not None:
                    generation_plan.metadata[PLAN_KEY] = frozen_reference_plan.with_same_batch_continuity_reference(
                        auto_identity_anchor_reference,
                        receipt=dict(auto_identity_anchor_reference.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY) or {}),
                    ).as_dict()
            if not use_mock_generation:
                generation_plan.candidate_count = 1
                generation_plan.max_refine_rounds = 0
            context.layout_plans.append(layout_plan)
            context.prompt_compilations.append(prompt)
            context.condition_plans.append(condition_plan)
            context.generation_plans.append(generation_plan)

            try:
                selected_candidate, selected_evaluation, asset_warnings = self._run_asset_generation_loop(
                    context,
                    asset,
                    layout_plan,
                    prompt,
                    condition_plan,
                    generation_plan,
                    body_refresh_analysis_context=body_refresh_analysis_context,
                )
            except Exception as exc:
                if not require_independent_role_terminal_states:
                    detail = getattr(exc, "detail", None)
                    bridge = detail.get("render_bridge_primary") if isinstance(detail, dict) else None
                    if (
                        allow_partial_images
                        and (not auto_identity_anchor_enabled or index != 0)
                        and isinstance(bridge, dict)
                        and bridge.get("state") == "failed"
                        and (
                            (bridge.get("route") == "bridge" and bridge.get("task_id")
                             and (detail.get("failure_code") == "bridge_failed"
                                  or (detail.get("failure_code") == "bridge_canvas_mismatch"
                                      and bridge.get("receipt_id") and bridge.get("canvas"))))
                            or (bridge.get("route") == "api"
                                and detail.get("failure_code") in {"bridge_canvas_mismatch", "v3_canvas_invalid_output"}
                                and (detail.get("transport_outcome") or {}).get("request_state") == "terminal_failed")
                        )
                    ):
                        failed_image_slots.append({
                            "asset_id": asset.asset_id,
                            "output_index": index + 1,
                            "failure_code": detail["failure_code"],
                        })
                        first_image_failure = first_image_failure or exc
                        continue
                    raise
                role_execution_records.append(
                    self._role_execution_record(
                        asset,
                        mode_role_recipe,
                        status="failed",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                        provider_failure=self._safe_provider_failure_projection(exc),
                    )
                )
                pack_warnings.append(
                    f"specialized role {mode_role_recipe.get('role_key') or asset.asset_id} failed: {str(exc)[:240]}"
                )
                continue
            if not require_independent_role_terminal_states and selected_candidate is None:
                raise GenerationOutputCountMismatch(
                    f"expected={requested_image_count}; missing_asset={asset.asset_id}"
                )
            pack_warnings.extend(asset_warnings)
            if selected_candidate is not None:
                context.selected_candidates.append(selected_candidate)
                if (
                    auto_identity_anchor_enabled
                    and auto_identity_anchor_reference is None
                    and index == 0
                    and (
                        not selected_candidate.is_mock
                        or selected_evaluation is not None
                        and selected_evaluation.recommendation == Recommendation.ACCEPT
                    )
                ):
                    auto_identity_anchor_reference = self._auto_identity_anchor_reference_from_candidate(
                        selected_candidate,
                        asset=asset,
                        context=context,
                    )
            if require_independent_role_terminal_states:
                role_execution_records.append(
                    self._role_execution_record(
                        asset,
                        mode_role_recipe,
                        status="generated" if selected_candidate is not None else "failed",
                        candidate_id=selected_candidate.candidate_id if selected_candidate is not None else None,
                        error_type=None if selected_candidate is not None else "NoCandidateProduced",
                        error_message=None if selected_candidate is not None else "shared generation returned no selected candidate",
                    )
                )
            if (
                selected_evaluation is not None
                and not selected_evaluation.metadata.get("planning_only")
                and selected_evaluation.recommendation != Recommendation.ACCEPT
            ):
                pack_warnings.append(
                    f"asset {asset.asset_id} packaged with {selected_evaluation.recommendation} recommendation"
                )

        if first_image_failure is not None and not context.selected_candidates:
            raise first_image_failure
        if (
            not require_independent_role_terminal_states
            and execution_count is not None
            and len(context.selected_candidates) + len(failed_image_slots) != execution_count
        ):
            raise GenerationOutputCountMismatch(
                f"expected={execution_count}; selected={len(context.selected_candidates)}"
            )

        accepted_candidates = [
            candidate
            for candidate in context.selected_candidates
            if self._evaluation_for_candidate(context.evaluation_reports, candidate)
            and self._evaluation_for_candidate(context.evaluation_reports, candidate).recommendation == Recommendation.ACCEPT
        ]
        memory_update = None
        if accepted_candidates:
            assets_by_id = {asset.asset_id: asset for asset in context.series_plan.assets}
            memory_update = self.brand_memory_agent.propose_memory_update(
                brand_profile,
                accepted_asset_ids=[candidate.asset_id for candidate in accepted_candidates],
                style_tags=context.creative_plan.color_strategy + context.commercial_brief.visual_tone,
                planning_only=False,
            )
            memory_update.new_reference_assets = [
                ReferenceAsset(
                    asset_id=f"ref_{candidate.candidate_id}",
                    asset_type="accepted_mock_candidate" if candidate.is_mock else "accepted_generated_candidate",
                    source="v3_generation_loop",
                    purpose="style continuation reference proposal",
                    style_tags=list(dict.fromkeys(context.commercial_brief.visual_tone + context.creative_plan.color_strategy)),
                    uri=candidate.uri,
                    score=self._evaluation_for_candidate(context.evaluation_reports, candidate).overall_score,
                    metadata={
                        "candidate_id": candidate.candidate_id,
                        "asset_id": candidate.asset_id,
                        "platform": assets_by_id[candidate.asset_id].platform.value,
                        "provider": candidate.provider,
                        "selected_vertical_pack": selected_pack.name,
                    },
                )
                for candidate in accepted_candidates
                if candidate.asset_id in assets_by_id
            ]
            memory_update.metadata = {
                **memory_update.metadata,
                "candidate_rejected": False,
                "selected_candidate_ids": [candidate.candidate_id for candidate in accepted_candidates],
                "apply_configured": apply_memory_update,
            }
            if apply_memory_update:
                self.brand_memory_agent.profile_service.apply_memory_update(memory_update)

        failed_asset_ids = {slot["asset_id"] for slot in failed_image_slots}
        asset_pack = self.asset_packager_agent.create_generated_asset_pack(
            job,
            brand_profile,
            context.series_plan.model_copy(update={
                "assets": [
                    asset for asset in context.series_plan.assets
                    if asset.asset_id not in failed_asset_ids
                    and (execution_ids is None or asset.asset_id in execution_ids)
                ],
            }),
            context.layout_plans,
            context.prompt_compilations,
            context.selected_candidates,
            context.evaluation_reports,
            memory_update,
            warnings=list(dict.fromkeys(pack_warnings)),
        ).output
        if role_execution_records:
            role_execution_payload = {
                "schema_version": "specialized_role_execution_v1",
                "status": "complete" if all(item["status"] == "generated" for item in role_execution_records) else "incomplete",
                "roles": role_execution_records,
                "shared_execution_only": True,
            }
            asset_pack = asset_pack.model_copy(
                update={
                    "manifest": {**dict(asset_pack.manifest), "specialized_role_execution": role_execution_payload},
                    "metadata": {**dict(asset_pack.metadata), "specialized_role_execution": role_execution_payload},
                }
            )
        context.asset_pack = asset_pack

        return PlanningResult(
            planning_result_id=stable_id("generation_result", job.job_id, context.series_plan.series_plan_id),
            creative_job=job,
            commercial_brief=context.commercial_brief,
            brand_profile=brand_profile,
            creative_plan=context.creative_plan,
            series_plan=context.series_plan,
            layout_plans=context.layout_plans,
            prompt_compilations=context.prompt_compilations,
            condition_plans=context.condition_plans,
            generation_plans=context.generation_plans,
            evaluation_reports=context.evaluation_reports,
            asset_pack=asset_pack,
            metadata={
                "source_agent": "CentralCreativeBrain",
                "rules_version": RULE_VERSION,
                "selected_vertical_pack": selected_pack.name,
                "vertical_pack_metadata": selected_pack.metadata(),
                "vertical_evaluation_policy": selected_pack.refine_evaluation_policy(context),
                "planning_only": False,
                "candidate_loop": True,
                **({"specialized_role_execution": role_execution_payload} if role_execution_records else {}),
                **({"failed_image_slots": failed_image_slots} if failed_image_slots else {}),
                "candidate_count": len(context.candidate_results),
                "selected_candidate_ids": [candidate.candidate_id for candidate in context.selected_candidates],
                "refinement_plan_count": len(context.refinement_plans),
                "refinement_plans": [plan.model_dump(mode="json") for plan in context.refinement_plans],
                "v3_independent_runtime": True,
                "llm_brain": self._llm_brain_metadata(context),
                "scenario_id": context.metadata.get("scenario_id"),
                "template_id": context.metadata.get("template_id"),
                "shared_capabilities": context.metadata.get("shared_capabilities", {}),
                "visual_cluster": self._visual_cluster_metadata(context),
                **({PLAN_KEY:frozen_reference_plan.as_dict(), "reference_input_summary":frozen_reference_plan.facts(),
                    "doc322_auto_anchor_candidate":(not use_mock_generation and self._is_human_identity_context(context)
                        and self._generated_output_reference_chain_allowed(context))} if frozen_reference_plan else {}),
                "requested_image_count": _requested_image_count_for_context(context),
                "requested_image_aspect_ratio": context.metadata.get("requested_image_aspect_ratio"),
                "requested_image_aspect_ratio_source": context.metadata.get(
                    "requested_image_aspect_ratio_source"
                ),
                "effective_variation_mode": context.metadata.get("effective_variation_mode")
                or context.metadata.get("variation_mode"),
                "doc73_batch_plan_digest": batch_plan_digest,
                **(
                    {
                        "doc73_auto_identity_anchor_receipt": dict(
                            auto_identity_anchor_reference.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY) or {}
                        ),
                        "doc73_auto_identity_anchor_reference": dict(auto_identity_anchor_reference),
                    }
                    if isinstance(auto_identity_anchor_reference, dict)
                    and isinstance(
                        auto_identity_anchor_reference.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY),
                        dict,
                    )
                    else {}
                ),
            },
        )

    def _create_base_context(
        self,
        user_input: str,
        optional_brand_id: str | None,
        optional_template_id: str | None = None,
        runtime_metadata: dict | None = None,
    ) -> PipelineContext:
        context = PipelineContext(
            user_input=user_input,
            optional_brand_id=optional_brand_id,
            metadata={
                "source_agent": "CentralCreativeBrain",
                "rules_version": RULE_VERSION,
                **(runtime_metadata or {}),
            },
        )
        job = self.intent_agent.create_job(
            user_input,
            optional_brand_id=optional_brand_id,
            optional_template_id=optional_template_id,
            job_instance_id=str((runtime_metadata or {}).get("v3_job_instance_id") or "") or None,
        ).output
        job.metadata = {
            **job.metadata,
            **{
                key: value
                for key, value in context.metadata.items()
                if key
                in {
                    "scenario_id",
                    "scenario_mode_id",
                    "scenario_preset_id",
                    "scenario_parameters",
                    "platform_profile",
                    "product_profile",
                    "uploaded_asset_ids",
                    "requested_image_count",
                    "requested_image_size",
                    "provider_image_options",
                    "requested_image_aspect_ratio",
                    "requested_image_aspect_ratio_source",
                    "project_id",
                    "template_id",
                    "veyra_user_id",
                    "reference_assets",
                    "llm_brain",
                }
            },
        }
        brief = self.commercial_strategy_agent.create_brief(job).output
        brief.metadata = {
            **brief.metadata,
            "template_id": context.metadata.get("template_id") or job.optional_template_id,
            "scenario_id": context.metadata.get("scenario_id") or job.metadata.get("scenario_id"),
        }
        selected_pack = self.vertical_registry.select_pack(job, brief)
        legacy_vertical_pack = selected_pack.name
        if self._uses_brain_owned_forward_execution(context):
            # Keyword-selected vertical packs were part of the old local
            # creative assembly path.  A current enforced job already has a
            # remote Brain direction, a frozen deliverable contract and a
            # canonical finalizer.  Letting a local pack rewrite the brief,
            # plan, layout or compatibility prompt would quietly put a second
            # creative author before that sign-off.  Specialized Scenario
            # Packs remain represented by their separately frozen structural
            # execution plan; this neutral pack deliberately adds no visual
            # recipe of its own.
            selected_pack = self.vertical_registry.default_pack
            context.metadata["legacy_vertical_pack_suppressed"] = legacy_vertical_pack
        job.metadata["selected_vertical_pack"] = selected_pack.name
        if legacy_vertical_pack != selected_pack.name:
            job.metadata["legacy_vertical_pack_suppressed"] = legacy_vertical_pack
        brief.metadata["selected_vertical_pack"] = selected_pack.name
        if legacy_vertical_pack != selected_pack.name:
            brief.metadata["legacy_vertical_pack_suppressed"] = legacy_vertical_pack
        context.creative_job = job
        context.commercial_brief = brief
        context.commercial_brief = selected_pack.refine_commercial_brief(context)
        self._apply_llm_brain_to_brief(context)
        context.selected_vertical_pack = selected_pack

        brand_profile = self.brand_memory_agent.resolve_profile(job, context.commercial_brief).output
        creative_plan = self.creative_director_agent.create_plan(job, context.commercial_brief, brand_profile).output
        context.brand_profile = brand_profile
        context.creative_plan = creative_plan
        context.creative_plan = selected_pack.refine_creative_plan(context)
        self._apply_llm_brain_to_creative_plan(context)

        series_plan = self.series_planner_agent.create_series_plan(job, context.commercial_brief, brand_profile).output
        context.series_plan = series_plan
        context.series_plan = selected_pack.refine_series_plan(context)
        context.series_plan = context.series_plan.model_copy(
            update={
                "assets": [
                    self._asset_with_mode_role(context, asset, index)
                    for index, asset in enumerate(context.series_plan.assets)
                ],
                "metadata": {
                    **dict(context.series_plan.metadata),
                    "role_specific_generation_plan": self._role_specific_generation_plan_metadata(context),
                    "mode_execution_policy": self._mode_execution_policy_metadata(context),
                },
            }
        )
        return context

    def _llm_brain_metadata(self, context: PipelineContext) -> dict[str, Any]:
        value = context.metadata.get("llm_brain")
        return value if isinstance(value, dict) else {}

    def _doc73_batch_plan_digest(self, context: PipelineContext) -> str:
        # The digest is derived from the frozen server plan at the point where
        # the Brain has materialized that plan.  A same-shaped value in
        # runtime metadata is not an authority and must not select a different
        # continuity batch.
        return doc73_batch_plan_digest(
            job_id=context.creative_job.job_id if context.creative_job else "",
            assets=list(context.series_plan.assets if context.series_plan else []),
        )

    def _uses_brain_owned_forward_execution(self, context: PipelineContext) -> bool:
        """Return whether local vertical creative refinements are forbidden.

        This is deliberately based on the frozen execution envelope and the
        remote finalizer receipt, never on prompt keywords or a template name.
        The same rule covers General, E-Commerce and Photography once a new
        enforced job reaches Central Brain materialization.
        """

        envelope = context.metadata.get("capability_execution_envelope")
        plan = envelope.get("activation_plan") if isinstance(envelope, dict) else None
        brain = self._llm_brain_metadata(context)
        audit = brain.get("audit") if isinstance(brain.get("audit"), dict) else {}
        prompts = brain.get("canonical_provider_prompts")
        return bool(
            isinstance(plan, dict)
            and str(plan.get("activation_mode") or "").lower() == "enforced"
            and brain.get("llm_used")
            and not brain.get("fallback_used")
            and audit.get("remote_canonical_provider_prompts_received")
            and isinstance(prompts, list)
            and prompts
        )

    def _visual_cluster_metadata(self, context: PipelineContext) -> dict[str, Any]:
        shared = context.metadata.get("shared_capabilities")
        if not isinstance(shared, dict):
            return {}
        visual_cluster = shared.get("visual_cluster")
        cluster = dict(visual_cluster) if isinstance(visual_cluster, dict) else {}
        if context.series_plan is not None:
            series_metadata = dict(getattr(context.series_plan, "metadata", {}) or {})
            role_plan = series_metadata.get("role_specific_generation_plan")
            mode_policy = series_metadata.get("mode_execution_policy")
            if isinstance(role_plan, dict):
                cluster["role_specific_generation_plan"] = dict(role_plan)
            if isinstance(mode_policy, dict):
                cluster["mode_execution_policy"] = dict(mode_policy)
        specialized_plan = context.metadata.get("specialized_role_execution_plan")
        if isinstance(specialized_plan, dict) and specialized_plan:
            # This is a server-frozen shared-runtime execution plan, never a
            # General Template deliverable map.  The generic role machinery
            # below is intentionally reused by active specialized templates.
            cluster["role_specific_generation_plan"] = dict(specialized_plan)
            policy = specialized_plan.get("policy")
            if isinstance(policy, dict):
                cluster["mode_execution_policy"] = dict(policy)
        return cluster

    def _apply_llm_brain_to_brief(self, context: PipelineContext) -> None:
        brain = self._llm_brain_metadata(context)
        if not brain or brain.get("skipped") or context.commercial_brief is None:
            return
        intent = brain.get("intent_summary")
        if not isinstance(intent, dict):
            return
        visual_mood = self._string_list(intent.get("visual_mood"))
        must_keep = self._string_list(intent.get("must_keep"))
        avoid = self._string_list(intent.get("avoid"))
        context.commercial_brief.visual_tone = self._dedupe([*context.commercial_brief.visual_tone, *visual_mood])
        context.commercial_brief.commercial_hooks = self._dedupe([*context.commercial_brief.commercial_hooks, *must_keep[:4]])
        context.commercial_brief.risks = self._dedupe([*context.commercial_brief.risks, *avoid[:4]])
        context.commercial_brief.metadata = {
            **context.commercial_brief.metadata,
            "llm_brain_intent_summary": intent,
            "llm_brain_user_visible_summary": brain.get("user_visible_summary")
            if isinstance(brain.get("user_visible_summary"), dict)
            else {},
        }

    def _apply_llm_brain_to_creative_plan(self, context: PipelineContext) -> None:
        brain = self._llm_brain_metadata(context)
        if not brain or brain.get("skipped") or context.creative_plan is None:
            return
        guidance = brain.get("prompt_guidance")
        if not isinstance(guidance, dict):
            return
        image_plan = brain.get("image_set_plan")
        memory_digest = brain.get("project_memory_digest")
        optimized = str(guidance.get("optimized_direction") or "").strip()
        addons = self._string_list(guidance.get("visual_direction_addons"))
        layout_notes = self._string_list(guidance.get("layout_notes"))
        style_notes = self._string_list(guidance.get("style_notes"))
        negatives = self._string_list(guidance.get("negative_prompt_addons"))
        if optimized and optimized not in context.creative_plan.visual_direction:
            context.creative_plan.visual_direction = f"{context.creative_plan.visual_direction}. {optimized}"
        if addons:
            context.creative_plan.materials_and_props = self._dedupe([*context.creative_plan.materials_and_props, *addons[:6]])
        if style_notes:
            context.creative_plan.color_strategy = self._dedupe([*context.creative_plan.color_strategy, *style_notes[:6]])
        if layout_notes:
            context.creative_plan.composition_strategy = (
                f"{context.creative_plan.composition_strategy}. Layout intent: {'; '.join(layout_notes[:4])}"
            )
        consistency = str(guidance.get("consistency_strategy") or "").strip()
        if consistency:
            context.creative_plan.consistency_strategy = consistency
        if negatives:
            context.creative_plan.negative_direction = self._dedupe([*context.creative_plan.negative_direction, *negatives])
        context.creative_plan.metadata = {
            **context.creative_plan.metadata,
            "llm_brain_prompt_guidance": guidance,
            "llm_brain_image_set_plan": image_plan if isinstance(image_plan, dict) else {},
            "llm_brain_project_memory_digest": memory_digest if isinstance(memory_digest, dict) else {},
        }

    def _string_list(self, values: Any) -> list[str]:
        if not isinstance(values, list):
            return []
        return [str(item).strip() for item in values if str(item).strip()]

    def _dedupe(self, values: list[str]) -> list[str]:
        return list(dict.fromkeys(item for item in values if item))

    def _role_specific_generation_plan_metadata(self, context: PipelineContext) -> dict[str, Any]:
        specialized = context.metadata.get("specialized_role_execution_plan")
        if isinstance(specialized, dict) and specialized:
            return dict(specialized)
        if context.series_plan is not None:
            series_plan = dict(getattr(context.series_plan, "metadata", {}) or {})
            plan = series_plan.get("role_specific_generation_plan")
            if isinstance(plan, dict):
                return dict(plan)
        cluster = self._visual_cluster_metadata(context)
        plan = cluster.get("role_specific_generation_plan")
        if isinstance(plan, dict):
            return dict(plan)
        suite = cluster.get("general_suite_role_plan")
        if isinstance(suite, dict):
            metadata = suite.get("metadata")
            if isinstance(metadata, dict) and isinstance(metadata.get("role_specific_generation_plan"), dict):
                return dict(metadata["role_specific_generation_plan"])
        return {}

    def _mode_execution_policy_metadata(self, context: PipelineContext) -> dict[str, Any]:
        specialized = context.metadata.get("specialized_role_execution_plan")
        if isinstance(specialized, dict) and self._requires_independent_role_terminal_states(context):
            policy = specialized.get("policy")
            if isinstance(policy, dict):
                return dict(policy)
        if context.series_plan is not None:
            series_plan = dict(getattr(context.series_plan, "metadata", {}) or {})
            policy = series_plan.get("mode_execution_policy")
            if isinstance(policy, dict):
                return dict(policy)
        cluster = self._visual_cluster_metadata(context)
        policy = cluster.get("mode_execution_policy")
        if isinstance(policy, dict):
            return dict(policy)
        plan = self._role_specific_generation_plan_metadata(context)
        policy = plan.get("policy")
        return dict(policy) if isinstance(policy, dict) else {}

    def _mode_role_recipe_for_asset(self, context: PipelineContext, asset, index: int) -> dict[str, Any]:
        metadata = dict(getattr(asset, "metadata", {}) or {})
        if self._remote_brain_directed_specialized_execution(context):
            # A frozen specialized deliverable plan owns its creative language.
            # Do not carry a dormant General/Doc59 recipe from the base series
            # into the per-output provider plan.  A role identity is different
            # from role language, however: the shared executor and Product API
            # still need the frozen role key to reconcile a generated output
            # with its deliverable.  Keep only that typed identity here.  The
            # Provider derives any remote-owned direction from the resolved
            # ledger, so this projection cannot reintroduce local prompt text.
            plan = self._role_specific_generation_plan_metadata(context)
            recipes = plan.get("role_recipes")
            plan_metadata = plan.get("metadata")
            if (
                self._requires_independent_role_terminal_states(context)
                and isinstance(recipes, list)
                and recipes
                and not (
                    isinstance(plan_metadata, dict)
                    and bool(plan_metadata.get("terminal_evidence_only"))
                )
            ):
                recipe = recipes[min(index, len(recipes) - 1)]
                if isinstance(recipe, dict) and str(recipe.get("role_key") or "").strip():
                    return {
                        "role_id": recipe.get("role_id"),
                        "index": recipe.get("index", index + 1),
                        "role_key": str(recipe["role_key"]).strip(),
                        "label": recipe.get("label"),
                        "metadata": {
                            "source": "specialized_role_execution_plan",
                            "template_role_contract": True,
                            "static_recipe_present": False,
                        },
                    }
            return {}
        plan = self._role_specific_generation_plan_metadata(context)
        recipes = plan.get("role_recipes")
        if self._requires_independent_role_terminal_states(context) and isinstance(recipes, list) and recipes:
            recipe = recipes[min(index, len(recipes) - 1)]
            return dict(recipe) if isinstance(recipe, dict) else {}
        existing = metadata.get("mode_role_recipe")
        if isinstance(existing, dict):
            return dict(existing)
        if isinstance(recipes, list) and recipes:
            recipe = recipes[min(index, len(recipes) - 1)]
            return dict(recipe) if isinstance(recipe, dict) else {}
        return {}

    def _asset_with_mode_role(self, context: PipelineContext, asset, index: int):
        recipe = self._mode_role_recipe_for_asset(context, asset, index)
        if not recipe:
            if self._remote_brain_directed_specialized_execution(context):
                metadata = dict(getattr(asset, "metadata", {}) or {})
                for key in (
                    "mode_role_recipe",
                    "mode_role_key",
                    "mode_role_label",
                    "mode_role_purpose",
                    "role_specific_prompt_pressure",
                    "role_specific_generation_plan",
                    "mode_execution_policy",
                    "variation_mode",
                ):
                    metadata.pop(key, None)
                return asset.model_copy(update={"metadata": metadata})
            return asset
        role_plan = self._role_specific_generation_plan_metadata(context)
        policy = self._mode_execution_policy_metadata(context)
        metadata = {
            **dict(asset.metadata),
            "mode_role_recipe": recipe,
            "mode_role_key": recipe.get("role_key"),
            "mode_role_label": recipe.get("label"),
            "mode_role_purpose": recipe.get("purpose"),
            "role_specific_prompt_pressure": recipe.get("prompt_pressure"),
            "role_specific_generation_plan": role_plan,
            "mode_execution_policy": policy,
            "variation_mode": role_plan.get("mode") or policy.get("mode") or dict(asset.metadata).get("variation_mode"),
        }
        # The General format role owns an output-specific canvas. Apply the
        # same server-owned target used later by the typed Brain contract so
        # Layout Agent and Provider cannot observe different aspect ratios.
        # Tight framing intentionally keeps the frozen job canvas. There is
        # no role-key fallback here: the frozen contract row is the only
        # authority shared with Provider and post-generation review.
        format_render_spec = None
        if (
            str(context.metadata.get("scenario_id") or "").strip() == "general_creative"
            and str(context.metadata.get("template_id") or "").strip() == "general_template"
            and str(role_plan.get("mode") or "").strip() == "format_layout_adaptation"
        ):
            raw_contract = context.metadata.get("variation_execution_contract")
            requested_count = _bounded_requested_image_count(
                role_plan.get("requested_image_count")
                or context.metadata.get("requested_image_count")
            )
            mode_source = str(context.metadata.get("variation_mode_source") or "").strip().lower()
            explicit_format_mode = any(
                str(context.metadata.get(key) or "").strip() == "format_layout_adaptation"
                for key in ("variation_mode_override", "variation_execution_mode")
            ) or (
                mode_source == "manual"
                and any(
                    str(context.metadata.get(key) or "").strip() == "format_layout_adaptation"
                    for key in ("effective_variation_mode", "variation_mode")
                )
            )
            if (requested_count > 1 or explicit_format_mode) and not isinstance(raw_contract, dict):
                raise VariationExecutionContractResolutionError(
                    "general format-layout execution contract is missing"
                )
            if isinstance(raw_contract, dict):
                format_render_spec = resolve_general_format_layout_render_spec(
                    raw_contract,
                    index + 1,
                    contract_binding=context.metadata.get("variation_execution_contract_binding"),
                    require_binding=True,
                    require_format_mode=True,
                )
        target_aspect_ratio = (
            str(format_render_spec.get("aspect_ratio") or "").strip()
            if isinstance(format_render_spec, dict)
            else ""
        )
        if target_aspect_ratio:
            return asset.model_copy(update={"aspect_ratio": target_aspect_ratio, "metadata": metadata})
        return asset.model_copy(update={"metadata": metadata})

    def _has_explicit_user_reference_assets(self, context: PipelineContext) -> bool:
        metadata = dict(context.metadata or {})
        frozen = plan_from_metadata(metadata)
        if frozen is not None:
            # Direct uploads are evidence, not proof of a bound generated anchor.
            return frozen.facts()["has_explicit_continuity_anchor"]
        for key in ("reference_assets", "uploaded_assets"):
            if self._non_empty_dict_list(metadata.get(key)):
                return True
        project_context = metadata.get("project_context_snapshot")
        if isinstance(project_context, dict):
            for key in (
                "selected_output_assets",
                "selected_reference_assets",
                "uploaded_reference_assets",
                "selected_visual_references",
                "strong_reference_bindings",
            ):
                if self._non_empty_dict_list(project_context.get(key)):
                    return True
        shared = metadata.get("shared_capabilities")
        visual_cluster = shared.get("visual_cluster") if isinstance(shared, dict) else None
        if not isinstance(visual_cluster, dict):
            visual_cluster = metadata.get("visual_cluster")
        if isinstance(visual_cluster, dict):
            closure = visual_cluster.get("strong_reference_closure_package")
            if isinstance(closure, dict) and closure.get("active"):
                return True
        return False

    @staticmethod
    def _project_auto_identity_anchor_state(context: PipelineContext) -> str | None:
        """Read the server-owned automatic-anchor state from the frozen snapshot."""

        snapshot = (context.metadata or {}).get("project_context_snapshot")
        if not isinstance(snapshot, dict):
            return None
        snapshot_metadata = snapshot.get("metadata")
        if (
            not isinstance(snapshot_metadata, dict)
            or snapshot_metadata.get("source") != "V3ProjectModeService"
        ):
            return None
        state = str(snapshot_metadata.get("doc73_auto_identity_anchor_state") or "").strip().lower()
        return state if state in {"bound", "unbound", "invalid"} else None

    def _requires_independent_role_terminal_states(self, context: PipelineContext) -> bool:
        """Return the generic specialized-execution opt-in, if any.

        The Central Brain deliberately does not know Photography role names.
        An active specialized Scenario Pack can freeze this one execution
        property; General and inactive templates keep the pre-existing path.
        """

        plan = context.metadata.get("specialized_role_execution_plan")
        if not isinstance(plan, dict):
            return False
        metadata = plan.get("metadata")
        return isinstance(metadata, dict) and bool(metadata.get("require_independent_role_terminal_states"))

    def _remote_brain_directed_specialized_execution(self, context: PipelineContext) -> bool:
        """Detect a frozen remote-owned specialized deliverable contract.

        This is an execution-shape predicate, not a vertical-template branch.
        It lets the shared Brain preserve General's role recipes while keeping
        a specialized template's remote deliverable direction from being
        relabeled as a dormant generic suite recipe.
        """

        envelope = context.metadata.get("capability_execution_envelope")
        if not isinstance(envelope, dict):
            return False
        activation_plan = envelope.get("activation_plan")
        if not isinstance(activation_plan, dict) or str(
            activation_plan.get("activation_mode") or envelope.get("activation_mode") or ""
        ).strip().lower() != "enforced":
            return False
        ledger = envelope.get("resolved_constraint_ledger")
        projection = ledger.get("provider_projection") if isinstance(ledger, dict) else None
        if not isinstance(projection, dict):
            return False
        template_plan = context.metadata.get("template_deliverable_plan")
        if not isinstance(template_plan, dict):
            template_plan = {}
        template_id = str(projection.get("template_id") or template_plan.get("template_id") or "").strip()
        deliverables = projection.get("deliverables")
        if not isinstance(deliverables, list):
            deliverables = template_plan.get("deliverables")
        creative_direction_owner = str(
            projection.get("creative_direction_owner") or template_plan.get("creative_direction_owner") or ""
        ).strip().lower()
        return bool(
            template_id
            and template_id != "general_template"
            and creative_direction_owner == "remote_v3_llm_brain"
            and isinstance(deliverables, list)
            and deliverables
        )

    def _generated_output_reference_chain_allowed(self, context: PipelineContext) -> bool:
        """Respect a frozen template policy before deriving image-edit inputs.

        A generated first output is never user reference evidence.  The
        policy gives a specialized set a way to require independent T2I roles
        while leaving the established General same-person suite behavior
        untouched.
        """

        policy = self._mode_execution_policy_metadata(context)
        return str(policy.get("generated_output_reference_chain") or "").strip().lower() not in {
            "disabled",
            "explicit_references_only",
        }

    @staticmethod
    def _role_execution_record(
        asset,
        role_recipe: dict[str, Any],
        *,
        status: str,
        candidate_id: str | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        provider_failure: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        record = {
            "role_key": str(role_recipe.get("role_key") or getattr(asset, "asset_id", "")),
            "asset_id": getattr(asset, "asset_id", None),
            "output_index": getattr(asset, "priority", None),
            "status": status,
            "candidate_id": candidate_id,
            "error_type": error_type,
            "error_message": error_message[:500] if error_message else None,
        }
        if provider_failure:
            record["provider_failure"] = dict(provider_failure)
        return record

    @staticmethod
    def _safe_provider_failure_projection(exc: BaseException) -> dict[str, Any]:
        """Carry a safe shared-provider outcome through specialized roles.

        A specialized template may ask the shared executor to materialize
        several roles. When one operation fails, retaining only its exception
        class hides the existing provider/retry provenance from Project Mode.
        This projection keeps only user-safe operational facts; provider
        messages, URLs, raw responses and candidate IDs remain internal.
        """

        summary = getattr(exc, "provider_failure_retry", None)
        detail = getattr(exc, "detail", None)
        if not isinstance(summary, dict) and isinstance(detail, dict):
            candidate = detail.get("provider_failure_retry")
            summary = candidate if isinstance(candidate, dict) else None
        if not isinstance(summary, dict):
            return {}

        reference = summary.get("reference_input_execution")
        reference = reference if isinstance(reference, dict) else {}
        operation = str(reference.get("operation") or "").strip().lower()
        if operation not in {"image_generate", "image_edit"}:
            operation = None
        failure_code = str(
            summary.get("final_failure_code") or reference.get("failure_code") or ""
        ).strip().lower()
        if not failure_code or not failure_code.replace("_", "").isalnum():
            failure_code = None
        classification = str(summary.get("final_classification") or "").strip().lower()
        if classification not in {
            "non_retryable_provider_failure",
            "non_retryable_input_contract_failure",
            "retryable_provider_failure",
            "unknown_retryable_failure",
            "empty_provider_output",
        }:
            classification = None
        try:
            reference_count = max(
                0,
                min(
                    6,
                    int(
                        reference.get("reference_count")
                        or summary.get("reference_asset_count")
                        or 0
                    ),
                ),
            )
        except (TypeError, ValueError):
            reference_count = 0
        try:
            outer_request_count = max(
                0,
                int(
                    reference.get("outer_request_count")
                    or summary.get("fresh_upstream_requests")
                    or 0
                ),
            )
        except (TypeError, ValueError):
            outer_request_count = 0
        outcome = str(reference.get("operation_outcome") or "").strip().lower()
        state = "blocked" if outcome in {"failed", "empty_provider_output"} else "unknown"
        attempts = [item for item in summary.get("attempts", []) if isinstance(item, dict)]
        terminal_attempt = attempts[-1] if attempts else {}
        try:
            output_index = int(terminal_attempt.get("output_index"))
        except (TypeError, ValueError):
            output_index = None
        projection = {
            "state": state,
            "classification": classification,
            "failure_code": failure_code,
            "operation": operation,
            "reference_count": reference_count,
            "outer_request_count": outer_request_count,
            "output_index": output_index,
            "upstream_code": str(terminal_attempt.get("upstream_code") or "").strip().lower() or None,
        }
        execution_audit = summary.get("execution_audit")
        if isinstance(execution_audit, dict):
            projection["execution_audit"] = dict(execution_audit)
        safe_attempts: list[dict[str, Any]] = []
        for attempt in attempts:
            try:
                output_index = int(attempt.get("output_index"))
                role_output_index = int(attempt.get("role_output_index"))
            except (AttributeError, TypeError, ValueError):
                continue
            safe_attempts.append(
                {
                    "attempt": attempt.get("attempt"),
                    "output_index": output_index,
                    "role_output_index": role_output_index,
                    "status": str(attempt.get("status") or "").strip().lower(),
                    "classification": str(attempt.get("classification") or "").strip().lower(),
                    "failure_code": str(attempt.get("failure_code") or "").strip().lower(),
                    "upstream_code": str(attempt.get("upstream_code") or "").strip().lower(),
                    "execution_audit": dict(execution_audit) if isinstance(execution_audit, dict) else {},
                }
            )
        if safe_attempts:
            projection["attempts"] = safe_attempts
        runtime_budget = safe_runtime_execution_budget(execution_audit)
        if runtime_budget:
            projection["runtime_budget"] = runtime_budget
        return projection

    def _is_human_identity_suite_context(self, context: PipelineContext) -> bool:
        requested_count = _bounded_requested_image_count(context.metadata.get("requested_image_count"))
        asset_count = len(context.series_plan.assets) if context.series_plan is not None else 0
        return max(requested_count, asset_count) >= 2 and self._is_human_identity_context(context)

    def _is_human_identity_context(self, context: PipelineContext) -> bool:
        if str(context.metadata.get("scenario_id") or "").strip().lower() == "ecommerce":
            return False
        profile_subject_types = self._llm_profile_subject_entity_types(context)
        # Doc344: typed character identity is independent of image count and
        # rendering style. Prompt words and role labels do not establish it.
        return bool(
            profile_subject_types
            & {"person", "human", "character", "stylized_character", "portrait", "portrait_subject", "human_subject"}
        )

    def _llm_profile_subject_entity_types(self, context: PipelineContext) -> set[str]:
        """Return non-empty subject types from the frozen central-brain profile.

        Profiles are intentionally open-ended under Doc102.  This helper only
        exposes their normalized names; callers decide which known types are
        relevant to a particular shared capability.
        """

        profile = self._llm_brain_metadata(context).get("visual_task_profile")
        if not isinstance(profile, dict):
            return set()
        entities = profile.get("subject_entities")
        if not isinstance(entities, list):
            return set()
        return {
            str(entity.get("entity_type") or "").strip().lower()
            for entity in entities
            if isinstance(entity, dict) and str(entity.get("entity_type") or "").strip()
        }

    def _with_auto_identity_anchor_reference(
        self,
        metadata: dict[str, Any],
        auto_reference: dict[str, Any],
    ) -> dict[str, Any]:
        existing_refs = [dict(item) for item in metadata.get("reference_assets", []) if isinstance(item, dict)]
        return {
            **metadata,
            "reference_assets": self._dedupe_reference_assets([*existing_refs, auto_reference]),
            "auto_batch_identity_anchor_applied": True,
            "auto_batch_identity_anchor_source_output_id": auto_reference.get("output_id"),
            "auto_batch_identity_anchor_source_candidate_id": auto_reference.get("candidate_id"),
            "doc73_auto_identity_anchor_receipt": dict(
                auto_reference.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY) or {}
            ),
            "doc73_auto_identity_anchor_reference": dict(auto_reference),
        }

    def _auto_identity_anchor_reference_from_receipt(
        self,
        receipt: Any,
        transport_reference: Any,
        *,
        context: PipelineContext,
    ) -> dict[str, Any] | None:
        if not isinstance(receipt, dict) or not isinstance(transport_reference, dict):
            return None
        source_output_id = str(receipt.get("source_output_id") or "").strip()
        source_job_id = str(receipt.get("job_id") or "").strip()
        source_project_id = str(receipt.get("project_id") or "").strip()
        source_batch_plan_digest = str(receipt.get("batch_plan_digest") or "").strip()
        source_asset_id = str(receipt.get("source_asset_id") or "").strip()
        source_candidate_id = str(receipt.get("source_candidate_id") or "").strip()
        file_path = str(transport_reference.get("file_path") or "").strip()
        current_project_id = str(context.metadata.get("project_id") or "").strip()
        if (
            not source_output_id
            or not source_job_id
            or not source_project_id
            or not source_batch_plan_digest
            or not source_asset_id
            or not source_candidate_id
            or not file_path
            or current_project_id != source_project_id
            or transport_reference.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY) not in (None, receipt)
        ):
            return None
        if not validate_doc73_binding(
            receipt,
            # The receipt belongs to the source Job.  A continuation must
            # validate that immutable source identity, not the new target Job.
            expected_job_id=source_job_id,
            expected_project_id=source_project_id,
            expected_batch_plan_digest=source_batch_plan_digest,
            expected_output_id=source_output_id,
            expected_source_asset_id=source_asset_id,
            expected_source_plan_position=0,
            expected_source_candidate_id=source_candidate_id,
        ):
            return None
        path = Path(file_path)
        try:
            if not path.is_file():
                return None
            if context.metadata.get("render_bridge_primary_no_image_sha") is not True and hashlib.sha256(
                path.read_bytes()
            ).hexdigest() != str(receipt.get("source_content_sha256") or "").strip().lower():
                return None
        except OSError:
            return None
        return self._auto_identity_anchor_reference_from_binding(
            receipt,
            file_path=file_path,
            candidate_id=source_candidate_id,
            context=context,
        )

    def _auto_identity_anchor_reference_from_candidate(
        self,
        candidate: CandidateResult,
        *,
        asset,
        context: PipelineContext,
    ) -> dict[str, Any] | None:
        binding = candidate.metadata.get(DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY)
        if not isinstance(binding, dict):
            return None
        output_id = str(binding.get("source_output_id") or "").strip()
        file_path = str(candidate.file_path or "").strip()
        project_id = str(context.metadata.get("project_id") or "").strip()
        batch_digest = str(context.metadata.get("doc73_batch_plan_digest") or "").strip()
        if (
            not output_id
            or not file_path
            or not project_id
            or not validate_doc73_binding(
                binding,
                expected_job_id=context.creative_job.job_id if context.creative_job else None,
                expected_project_id=project_id,
                expected_batch_plan_digest=batch_digest,
                expected_output_id=output_id,
                expected_source_asset_id=str(getattr(asset, "asset_id", "") or "").strip(),
                expected_source_plan_position=0,
                expected_source_candidate_id=candidate.candidate_id,
            )
        ):
            return None
        try:
            path = Path(file_path)
            if not path.is_file():
                return None
            if context.metadata.get("render_bridge_primary_no_image_sha") is not True and hashlib.sha256(
                path.read_bytes()
            ).hexdigest() != str(binding.get("source_content_sha256") or "").strip().lower():
                return None
        except OSError:
            return None
        return self._auto_identity_anchor_reference_from_binding(
            binding,
            file_path=file_path,
            candidate_id=candidate.candidate_id,
            context=context,
        )

    def _auto_identity_anchor_reference_from_binding(
        self,
        binding: dict[str, Any],
        *,
        file_path: str,
        candidate_id: str,
        context: PipelineContext,
    ) -> dict[str, Any]:
        output_id = str(binding.get("source_output_id") or "").strip()
        return {
            "asset_id": output_id,
            "source_id": output_id,
            "output_id": output_id,
            "candidate_id": candidate_id,
            "source_type": "auto_batch_continuity",
            "origin": "auto_batch_continuity",
            "role": "continuity_reference",
            "use_policy": "continuity",
            "strength": "hard",
            "provider_input_required": True,
            "file_path": file_path,
            "filename": Path(file_path).name,
            "mime_type": "image/png",
            "lock_targets": [
                "broad face shape",
                "eye shape and spacing",
                "nose-mouth relationship",
                "jawline direction",
                "age impression",
                "body type and proportions",
            ],
            "metadata": {
                "doc": "73",
                "auto_batch_identity_anchor": True,
                "origin": "auto_batch_continuity",
                DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY: dict(binding),
                "source_asset_id": binding.get("source_asset_id"),
                "project_id": context.metadata.get("project_id"),
                "template_id": context.metadata.get("template_id"),
                "user_reference_priority": True,
                "doc93_reference_channel_safe": True,
            },
            DOC73_AUTO_IDENTITY_ANCHOR_BINDING_KEY: dict(binding),
        }

    def _non_empty_dict_list(self, value: Any) -> bool:
        return isinstance(value, list) and any(isinstance(item, dict) and item for item in value)

    def _dedupe_reference_assets(self, references: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        result: list[dict[str, Any]] = []
        for item in references:
            key = str(
                item.get("file_path")
                or item.get("output_id")
                or item.get("asset_id")
                or item.get("source_id")
                or item.get("candidate_id")
                or ""
            ).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            result.append(item)
        return result

    def _run_asset_generation_loop(
        self,
        context: PipelineContext,
        asset,
        layout_plan,
        prompt,
        condition_plan,
        generation_plan,
        *,
        body_refresh_analysis_context: BodyRefreshAnalysisContext | None = None,
    ) -> tuple[CandidateResult | None, EvaluationReport | None, list[str]]:
        selected_candidate: CandidateResult | None = None
        selected_evaluation: EvaluationReport | None = None
        warnings: list[str] = []
        for refine_round in range(generation_plan.max_refine_rounds + 1):
            request = build_provider_generation_request(
                asset_spec=asset,
                layout_plan=layout_plan,
                prompt_compilation=prompt,
                condition_plan=condition_plan,
                generation_plan=generation_plan,
                job_id=context.creative_job.job_id if context.creative_job else None,
                refine_round=refine_round,
                body_refresh_analysis_context=body_refresh_analysis_context,
            )
            response = self.generation_router.generate(request)
            warnings.extend(response.warnings)
            round_evaluations: list[EvaluationReport] = []
            retry_budget_exhausted = refine_round >= generation_plan.max_refine_rounds
            evaluation_policy = (
                context.selected_vertical_pack.refine_evaluation_policy(context)
                if context.selected_vertical_pack
                else {"pack": "none", "mode": "noop"}
            )
            for candidate in response.candidates:
                scorer = self.generation_scorer.score_candidate if candidate.is_mock else self.scorer.score_candidate_preflight
                evaluation = scorer(
                    candidate=candidate,
                    asset_spec=asset,
                    commercial_brief=context.commercial_brief,
                    brand_profile=context.brand_profile,
                    creative_plan=context.creative_plan,
                    layout_plan=layout_plan,
                    prompt_compilation=prompt,
                    refine_round=refine_round,
                    retry_budget_exhausted=retry_budget_exhausted,
                    evaluation_policy=evaluation_policy,
                )
                round_evaluations.append(evaluation)
                context.evaluation_reports.append(evaluation)
            context.candidate_results.extend(response.candidates)
            selected_candidate, selected_evaluation = select_best_candidate(response.candidates, round_evaluations)
            if selected_evaluation is None:
                warnings.append(f"asset {asset.asset_id} produced no evaluated candidates")
                break
            # A real candidate advances to shared pixel review, never metadata refinement.
            if selected_candidate is not None and not selected_candidate.is_mock:
                break
            if selected_evaluation.recommendation == Recommendation.ACCEPT:
                break
            if retry_budget_exhausted:
                warnings.append(f"asset {asset.asset_id} exhausted refine budget")
                break
            refinement_plan = self.refinement_provider.propose_refinement(selected_evaluation)
            if refinement_plan is None:
                warnings.append(f"asset {asset.asset_id} had no available refinement plan")
                break
            refinement_plan.metadata = {
                **refinement_plan.metadata,
                "next_refine_round": refine_round + 1,
                "selected_candidate_id": selected_candidate.candidate_id if selected_candidate else None,
            }
            context.refinement_plans.append(refinement_plan)
            self._apply_refinement_metadata(generation_plan, prompt, layout_plan, refinement_plan, refine_round + 1)
        return selected_candidate, selected_evaluation, warnings

    def _apply_refinement_metadata(self, generation_plan, prompt, layout_plan, refinement_plan, next_round: int) -> None:
        history_entry = {
            "refinement_plan_id": refinement_plan.refinement_plan_id,
            "source_evaluation_id": refinement_plan.source_evaluation_id,
            "prompt_modifications": refinement_plan.prompt_modifications,
            "layout_modifications": refinement_plan.layout_modifications,
            "condition_modifications": refinement_plan.condition_modifications,
            "provider_modifications": refinement_plan.provider_modifications,
            "next_refine_round": next_round,
        }
        generation_plan.metadata = {
            **generation_plan.metadata,
            "refine_round": next_round,
            "refinement_history": [*generation_plan.metadata.get("refinement_history", []), history_entry],
        }
        prompt.metadata = {
            **prompt.metadata,
            "refinement_history": [*prompt.metadata.get("refinement_history", []), history_entry],
        }
        layout_plan.metadata = {
            **layout_plan.metadata,
            "refinement_history": [*layout_plan.metadata.get("refinement_history", []), history_entry],
        }

    def _evaluation_for_candidate(
        self,
        reports: list[EvaluationReport],
        candidate: CandidateResult,
    ) -> EvaluationReport | None:
        matches = [report for report in reports if report.candidate_id == candidate.candidate_id]
        if not matches:
            return None
        return sorted(matches, key=lambda report: report.metadata.get("refine_round", 0), reverse=True)[0]
