"""Contracts for V3-native pre-generation thinking."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import ConfigDict, Field, PrivateAttr, StrictInt, field_validator, model_validator

from alchemy_creative_agent_3_0.app.variation_history import VariationElement

from ..schemas.models import V3BaseModel
from ..scenario_packs.ecommerce.contracts import (
    ProfessionalEcommercePoseRole,
    ProfessionalEcommerceStandingPresentationRequirement,
    ProfessionalEcommerceStandingRequirement,
)
from ..shared_capabilities.activation import (
    CapabilityActivationIntent,
    TemplateCapabilityPolicy,
    VisualTaskProfile,
    general_capability_policy,
)
from .prompt_policy import (
    V3_BRAIN_SOURCE_PROJECTION_CONTRACT_REV,
    V3_UNIFIED_PROMPT_COMPRESSION_THRESHOLD_CHARS,
    V3_UNIFIED_PROMPT_COMPRESSION_POLICY_REV,
    V3_UNIFIED_PROMPT_COMPRESSION_TARGET_MAX_CHARS,
)


# Transport-only Brain limits.  The per-call window is deliberately smaller
# than the shared preparation budget so a stalled call cannot consume an
# unbounded request lifetime or silently multiply downstream work.
BRAIN_TRANSPORT_TIMEOUT_MIN_SECONDS = 1.0
BRAIN_TRANSPORT_TIMEOUT_DEFAULT_SECONDS = 300.0
BRAIN_TRANSPORT_TIMEOUT_MAX_SECONDS = 360.0
# Three model candidates each receive enough room for two bounded 300-second
# calls plus their 30-second streaming-progress grace, with 220 seconds held
# for the canonical renderer sign-off: 3 * 660 + 220 = 2200 seconds.
BRAIN_EXECUTION_BUDGET_DEFAULT_SECONDS = 2200.0
BRAIN_EXECUTION_BUDGET_HANDOFF_SECONDS = 220.0
BRAIN_TRANSPORT_TIMEOUT_PHASES = frozenset(
    {
        "connect_timeout",
        "ttfb_timeout",
        "read_timeout",
        "complete_response_timeout",
        "json_parse_timeout",
        "unknown_transport_timeout",
    }
)


class BrainIntentSummary(V3BaseModel):
    user_goal: str
    scene: str | None = None
    audience: str | None = None
    output_use: str | None = None
    visual_mood: list[str] = Field(default_factory=list)
    must_keep: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)


class BrainProjectMemoryDigest(V3BaseModel):
    has_project_context: bool = False
    selected_reference_count: int = 0
    uploaded_reference_count: int = 0
    positive_style_rules: list[str] = Field(default_factory=list)
    continuity_rules: list[str] = Field(default_factory=list)
    negative_rules: list[str] = Field(default_factory=list)


class BrainOutputEvidenceContract(V3BaseModel):
    """A Brain-chosen, reviewable evidence purpose for one requested output."""

    output_index: int = Field(ge=1)
    evidence_dimensions: list[str] = Field(default_factory=list)
    professional_body_proportion_requirement: Literal[
        "not_required",
        "visible_body_required",
        "full_body_required",
    ] | None = None
    professional_body_view_kind: Literal["front_full", "side_full", "rear_full"] | None = None
    product_truth_selection_role: str | None = None
    selected_product_truth_asset_ids: list[str] = Field(default_factory=list, max_length=2)
    professional_ecommerce_pose_role: ProfessionalEcommercePoseRole | None = None
    standing_pose_requirements: list[ProfessionalEcommerceStandingRequirement] = Field(default_factory=list)
    standing_presentation_requirements: list[ProfessionalEcommerceStandingPresentationRequirement] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_professional_body_receipt(self) -> "BrainOutputEvidenceContract":
        requirement = self.professional_body_proportion_requirement
        view_kind = self.professional_body_view_kind
        if requirement is None:
            if view_kind is not None:
                raise ValueError("professional_body_view_kind requires a body proportion requirement")
            return self
        if requirement == "not_required":
            if view_kind is not None:
                raise ValueError("not_required body proportion receipt must not carry a body view")
        elif view_kind is None:
            raise ValueError("visible/full body proportion receipt requires a body view")
        return self


class BrainImageSetPlan(V3BaseModel):
    set_goal: str
    image_count: int = Field(default=2, ge=1)
    size: str | None = None
    aspect_ratio: str | None = None
    shot_plan: list[str] = Field(default_factory=list)
    evidence_dimensions_by_output: list[BrainOutputEvidenceContract] = Field(default_factory=list)
    composition_rules: list[str] = Field(default_factory=list)
    quality_bar: list[str] = Field(default_factory=list)
    # Optional transport hints on the existing plan call. Omit for all other
    # modes and old checkpoints; a missing hint never invalidates a shot.
    continuity_regions: list[list[int]] = Field(default_factory=list, exclude_if=lambda v: not v)

    @field_validator("continuity_regions", mode="before")
    @classmethod
    def _local_windows(cls, value):
        from ..suite_evidence import local_regions

        return local_regions(value)


class BrainPromptGuidance(V3BaseModel):
    optimized_direction: str
    visual_direction_addons: list[str] = Field(default_factory=list)
    style_notes: list[str] = Field(default_factory=list)
    layout_notes: list[str] = Field(default_factory=list)
    hard_constraints: list[str] = Field(default_factory=list)
    negative_prompt_addons: list[str] = Field(default_factory=list)
    consistency_strategy: str | None = None


class BrainPromptReview(V3BaseModel):
    status: str = "passed"
    checks: list[str] = Field(default_factory=list)
    fixes_applied: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BrainHumanNaturalnessDecision(V3BaseModel):
    """Safe receipt emitted by the existing Human Realism re-signing pass.

    The receipt is deliberately schema-only.  It records that the remote
    Brain kept or rewrote a complete candidate without exposing a rationale,
    a prompt fragment, or any renderer-facing repair instruction.
    """

    contract_version: Literal["v3_human_naturalness_decision_v1"]
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainReferenceChannelOwnershipDecision(V3BaseModel):
    """Safe receipt for the Brain's final reference-ownership reconciliation.

    The frozen reference policy remains a typed, non-creative contract.  This
    receipt only proves that the remote Brain kept or rewrote the one complete
    renderer prompt after comparing it with that contract; it never exposes a
    rationale or turns channel names into local renderer prose.
    """

    contract_version: Literal["v3_reference_channel_ownership_decision_v1"]
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainDevelopmentalAgeDecision(V3BaseModel):
    """Safe receipt for a current-request-owned developmental-age decision.

    This records ownership parity only.  It contains no age estimate, facial
    measurement, demographic profile, or renderer prompt fragment.
    """

    contract_version: Literal[
        "v3_human_developmental_age_decision_v1",
        "v3_human_developmental_age_decision_v2",
    ]
    age_fidelity: Literal["follow_explicit_prompt"]
    source_age_inheritance: Literal["not_automatic_when_current_prompt_assigns_age"]
    developmental_age_coherence: Literal["whole_person_requested_stage"]
    developmental_presence: Literal[
        "integrated_stage_coherent_face_attention_and_affect"
    ] | None = None
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainDevelopmentalPresenceDecision(V3BaseModel):
    """Safe receipt for integrated, age-general facial presence review.

    It proves only that the Brain reconsidered the complete prompt against the
    frozen semantic obligation. It contains no face type, age estimate,
    measurement, expression choice or renderer fragment.
    """

    contract_version: Literal[
        "v3_human_developmental_presence_decision_v1",
        "v3_human_developmental_presence_decision_v2",
    ]
    developmental_presence: Literal[
        "integrated_stage_coherent_face_attention_and_affect"
    ]
    resolution_mode: Literal[
        "holistic_person_and_situation_resolution"
    ] | None = None
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainProfessionalAnchorViewDecision(V3BaseModel):
    """Safe receipt for the frozen Professional anchor viewpoint.

    The view role is a structural output contract, not renderer prose.  The
    remote Brain must keep or rewrite the complete canonical prompt so it
    fulfills this exact role, then return this receipt.  No local component
    searches prompt keywords or appends a view instruction.
    """

    contract_version: Literal[
        "v3_professional_anchor_view_decision_v1",
        "v3_professional_anchor_view_decision_v2",
        "v3_professional_anchor_view_decision_v3",
    ]
    target_view_role: Literal[
        "standard_front",
        "left_front_25",
        "three_quarter",
        "profile",
        "right_front_25",
        "reverse_three_quarter",
        "rear_head",
    ]
    # Required and exact for v2/v3 by the adapter. Optional here keeps
    # historical v1 receipts readable without weakening new preparation.
    capture_presentation: Literal["neutral_identity_evidence_capture"] | None = None
    # V3 makes serial capture continuity explicit without describing any
    # clothing, background, lighting, crop, or facial recipe. The Brain owns
    # how the complete image preserves that semantic relationship.
    capture_continuity: Literal[
        "establish_neutral_capture",
        "preserve_approved_prior_capture",
    ] | None = None
    # Character Card Face Identity keeps the same shared anchor receipt while
    # explicitly limiting geometric review to the face/head capture scope.
    # Ordinary Anchor Pack records omit this field and retain legacy scope.
    capture_scope: Literal["character_card_face_identity"] | None = None
    # Required by the adapter for Character Card Face Identity.  It fixes
    # reusable face-card crop consistency without making a local renderer
    # prompt recipe or changing ordinary Anchor Pack behavior.
    framing_standard: Literal["consistent_head_and_upper_shoulders_reference_crop"] | None = None
    crop_policy: Literal["head_top_margin_full_face_neck_and_upper_shoulders_visible"] | None = None
    # Active Doc257 emits ``visible_neck_collar_and_upper_shoulders``.  The
    # legacy value stays readable for old signed receipts/history; active
    # adapter validation still compares against the current requirement.
    torso_scope: Literal[
        "visible_neck_collar_and_upper_shoulders",
        "upper_shoulders_only_no_half_body_or_big_head_crop",
    ] | None = None
    aspect_ratio_standard: Literal[
        "honor_frozen_rendering_size_as_reference_card_aspect_ratio"
    ] | None = None
    # Required only for Character Card ``standard_front``.  Source images may
    # be slightly angled; that angle is identity evidence only, not an owned
    # front-card viewpoint.
    source_viewpoint_inheritance: Literal[
        "identity_only_do_not_inherit_source_pose_angle"
    ] | None = None
    front_pose_normalization: Literal[
        "standard_front_model_card_view",
        "normalize_to_symmetric_camera_facing_front",
    ] | None = None
    face_axis_alignment: Literal[
        "camera_facing_front_model_card_view",
        "face_midline_vertical_eyes_level_nose_centered",
    ] | None = None
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainProviderAdmissionDecision(V3BaseModel):
    """Receipt that the Brain authored provider-safe renderer language.

    This is an admission receipt, not a local prompt filter.  The remote
    Brain remains the only component allowed to normalize safety-sensitive
    person language or rewrite the complete prompt.
    """

    contract_version: Literal["v3_provider_admission_decision_v1"]
    provider_admission_status: Literal["admitted"]
    prompt_language_mode: Literal["concise_positive_renderer_direction"]
    safety_sensitive_prompt_normalized: Literal["applied"]
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class BrainReferenceLedSlotDeltaDecision(V3BaseModel):
    """Receipt that later Character Card slots are reference-led deltas.

    The receipt is schema evidence only.  It proves the Brain intentionally
    kept stable person facts in approved references and typed contracts rather
    than restating them as renderer prose for every slot.
    """

    contract_version: Literal["v3_reference_led_slot_delta_decision_v1"]
    materialization_mode: Literal["reference_led_slot_delta"]
    stable_identity_source: Literal["approved_character_card_reference"]
    prompt_scope: Literal["slot_delta_only"]
    safety_sensitive_repetition_policy: Literal["avoid_repeating_stable_person_biology"]
    slot_delta_type: Literal["view_angle", "expression", "body_pose"]
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]


class VariationExecutionReceipt(V3BaseModel):
    """Typed binding proving a Brain prompt used the frozen variation contract."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    contract_version: Literal["v3_general_variation_execution_v1"]
    contract_digest: str = Field(min_length=64, max_length=64)
    output_index: StrictInt = Field(ge=1, le=16)
    status: Literal["approved", "rewritten"]
    owner: Literal["remote_v3_llm_brain"]
    # Fresh enforced General runs may require the Brain to acknowledge the
    # exact neutral semantic row it used. These fields remain optional so
    # historical/specialized records stay readable.
    semantic_output_purpose: str | None = None
    semantic_variation_axes: tuple[str, ...] = Field(default_factory=tuple, max_length=6)

    @field_validator("contract_digest")
    @classmethod
    def validate_contract_digest_shape(cls, value: str) -> str:
        value = str(value or "").lower()
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("variation execution receipt digest must be a SHA-256 hex digest")
        return value


class BrainPromptCompressionReceipt(V3BaseModel):
    """Brain-owned evidence for the one allowed semantic prompt rewrite."""

    contract_version: Literal["v3_prompt_compression_receipt_v1"]
    policy_revision: Literal[V3_UNIFIED_PROMPT_COMPRESSION_POLICY_REV]
    decision: Literal["brain_semantic_once"]
    source_chars: StrictInt = Field(gt=V3_UNIFIED_PROMPT_COMPRESSION_THRESHOLD_CHARS)
    final_chars: StrictInt = Field(gt=0, le=V3_UNIFIED_PROMPT_COMPRESSION_TARGET_MAX_CHARS)
    final_prompt_sha256: str
    semantic_status: Literal["complete"]
    owner: Literal["remote_v3_llm_brain"]

    @field_validator("final_prompt_sha256")
    @classmethod
    def validate_final_prompt_sha256_shape(cls, value: str) -> str:
        value = str(value or "").lower()
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("prompt compression receipt digest must be a SHA-256 hex digest")
        return value


class BrainSourceProjectionReceipt(V3BaseModel):
    """Brain-owned binding to the complete server-projected semantic source."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    contract_version: Literal[V3_BRAIN_SOURCE_PROJECTION_CONTRACT_REV]
    source_digest: str = Field(min_length=64, max_length=64)
    output_index: StrictInt = Field(ge=1)
    requested_image_count: StrictInt = Field(ge=1)
    semantic_coverage: Literal["complete"]
    owner: Literal["remote_v3_llm_brain"]
    receipt_digest: str = Field(min_length=64, max_length=64)

    @field_validator("source_digest")
    @classmethod
    def validate_source_digest_shape(cls, value: str) -> str:
        value = str(value or "").lower()
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("Brain source projection digest must be a SHA-256 hex digest")
        return value

    @field_validator("receipt_digest")
    @classmethod
    def validate_receipt_digest_shape(cls, value: str) -> str:
        value = str(value or "").lower()
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("Brain source projection receipt digest must be a SHA-256 hex digest")
        return value


class BrainCanonicalProviderPrompt(V3BaseModel):
    """One Brain-signed, renderer-ready prompt for a frozen output.

    This intentionally contains one complete natural-language instruction, not
    a list of local prompt atoms.  The provider may bind it to the frozen
    operation and reference inputs, but may not append creative, realism,
    scene, or retry wording after the Brain has approved it.
    """

    output_index: StrictInt = Field(ge=1)
    prompt: str
    # A final prompt with independent source evidence may arrive without
    # duplicate review confirmation. Never label that as a model approval.
    review_status: Literal["approved", "pending"] | None = "approved"
    # New unified policy fields are optional for historical records.  Fresh
    # runtime requests enable their validation explicitly in the adapter.
    prompt_status: Literal["complete"] | None = None
    semantic_coverage: Literal["complete"] | None = None
    compression_decision: Literal["none", "brain_semantic_once"] | None = None
    compression_receipt: BrainPromptCompressionReceipt | None = None
    source_projection_receipt: BrainSourceProjectionReceipt | None = None
    # General multi-image only. Optional keeps single-image, specialized, and
    # historical canonical prompt records readable.
    variation_execution_receipt: VariationExecutionReceipt | None = None
    retained_variation_elements: list[VariationElement] = Field(default_factory=list, max_length=8, exclude_if=lambda value: not value)
    # This receipt remains optional for historical record readability.  New
    # enforced Human Realism jobs validate that it was explicitly supplied by
    # the remote Brain before they can materialize a renderer operation.
    semantic_preflight_status: Literal["approved"] | None = None
    # Added by Doc142 only on the existing independent Human Realism re-sign.
    # Historical/finalizer records remain readable without this receipt.
    human_naturalness_decision: BrainHumanNaturalnessDecision | None = None
    # Historical records remain readable. New reference-conditioned enforced
    # jobs require this receipt when a frozen Doc93 ownership package applies.
    reference_channel_ownership_decision: BrainReferenceChannelOwnershipDecision | None = None
    # Required only when the frozen shared age policy assigns the target
    # developmental stage to the current request. Historical and same-age
    # records remain readable without this receipt.
    human_developmental_age_decision: BrainDevelopmentalAgeDecision | None = None
    # Fresh full-person Human Realism work requires this age-general receipt;
    # historical and detail-only records remain readable without it.
    human_developmental_presence_decision: BrainDevelopmentalPresenceDecision | None = None
    # Historical and non-anchor records remain readable without this field.
    # Formal Professional anchor preparation requires the exact frozen role.
    professional_anchor_view_decision: BrainProfessionalAnchorViewDecision | None = None
    # Character Card Face Identity requires an explicit provider-admission
    # receipt because its age-sensitive reference prompt must be concise and
    # positively authored before either renderer channel can be used.
    provider_admission_decision: BrainProviderAdmissionDecision | None = None
    # Required for later Character Card slots under Doc186. Historical and
    # first-front identity-defining prompts remain readable without it.
    reference_led_slot_delta_decision: BrainReferenceLedSlotDeltaDecision | None = None

    @field_validator("prompt")
    @classmethod
    def prompt_must_be_complete_text(cls, value: str) -> str:
        # Validate meaningful content without rewriting the signed renderer
        # text.  Exact whitespace belongs to the Brain receipt and must reach
        # the Provider unchanged.
        text = str(value or "")
        if not text.strip():
            raise ValueError("canonical provider prompt is required")
        return text


class BrainUserVisibleSummary(V3BaseModel):
    headline: str = "V3 已整理好画面方向。"
    done: list[str] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)
    progress_messages: list[str] = Field(default_factory=list)


class BrainCheckpoint(V3BaseModel):
    checkpoint_id: str
    stage: str
    status: str = "completed"
    summary: str
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BrainRunRequest(V3BaseModel):
    _creative_exploration_repair: dict[str, Any] | None = PrivateAttr(default=None)
    user_input: str
    # Server-owned job identity keeps the Brain task profile and the frozen
    # shared activation plan on the same logical V3 Job.
    job_id: str | None = None
    stage: str = "generate"
    scenario_id: str | None = None
    template_id: str | None = None
    project_id: str | None = None
    project_context: dict[str, Any] = Field(default_factory=dict)
    shared_capabilities: dict[str, Any] = Field(default_factory=dict)
    uploaded_assets: list[dict[str, Any]] = Field(default_factory=list)
    reference_assets: list[dict[str, Any]] = Field(default_factory=list)
    selected_output_assets: list[dict[str, Any]] = Field(default_factory=list)
    product_profile: dict[str, Any] = Field(default_factory=dict)
    brand_visual_context: dict[str, Any] = Field(default_factory=dict)
    requested_image_count: int = Field(default=2, ge=1)
    requested_image_size: str | None = None
    reasoning_depth: str = "balanced"
    # Transport-only guardrail. Payload builders deliberately do not include
    # this field, so it cannot become creative evidence or renderer context.
    transport_timeout_seconds: float | None = Field(
        default=None,
        ge=BRAIN_TRANSPORT_TIMEOUT_MIN_SECONDS,
        le=BRAIN_TRANSPORT_TIMEOUT_MAX_SECONDS,
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
    capability_catalog: dict[str, Any] = Field(default_factory=dict)
    pre_activation_capabilities: dict[str, Any] = Field(default_factory=dict)
    template_capability_policy: TemplateCapabilityPolicy = Field(default_factory=general_capability_policy)

    @field_validator("user_input")
    @classmethod
    def user_input_must_not_be_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("user_input is required")
        return value


class BrainRunResult(V3BaseModel):
    enabled: bool = True
    skipped: bool = False
    llm_used: bool = False
    fallback_used: bool = True
    provider: str = "local"
    model: str | None = None
    intent_summary: BrainIntentSummary
    project_memory_digest: BrainProjectMemoryDigest
    image_set_plan: BrainImageSetPlan
    prompt_guidance: BrainPromptGuidance
    prompt_review: BrainPromptReview
    user_visible_summary: BrainUserVisibleSummary
    checkpoints: list[BrainCheckpoint] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    audit: dict[str, Any] = Field(default_factory=dict)
    visual_task_profile: VisualTaskProfile | None = None
    capability_activation_intent: CapabilityActivationIntent | None = None
    canonical_provider_prompts: list[BrainCanonicalProviderPrompt] = Field(default_factory=list)

    def safe_metadata(self) -> dict[str, Any]:
        task_profile = self.visual_task_profile.model_dump(mode="json") if self.visual_task_profile is not None else None
        if isinstance(task_profile, dict) and self.visual_task_profile.template_id == "general_template":
            task_profile.pop("commercial_goal_tags", None)
        return {
            "enabled": self.enabled,
            "skipped": self.skipped,
            "llm_used": self.llm_used,
            "fallback_used": self.fallback_used,
            "provider": self.provider,
            "model": self.model,
            "intent_summary": self.intent_summary.model_dump(mode="json"),
            "project_memory_digest": self.project_memory_digest.model_dump(mode="json"),
            "image_set_plan": self.image_set_plan.model_dump(mode="json"),
            "prompt_guidance": self.prompt_guidance.model_dump(mode="json"),
            "prompt_review": self.prompt_review.model_dump(mode="json"),
            "user_visible_summary": self.user_visible_summary.model_dump(mode="json"),
            "checkpoints": [checkpoint.model_dump(mode="json") for checkpoint in self.checkpoints],
            "warnings": list(self.warnings),
            "audit": dict(self.audit),
            "visual_task_profile": task_profile,
            "capability_activation_intent": (
                self.capability_activation_intent.model_dump(mode="json")
                if self.capability_activation_intent is not None
                else None
            ),
            "canonical_provider_prompts": [
                item.model_dump(mode="json") for item in self.canonical_provider_prompts
            ],
        }
