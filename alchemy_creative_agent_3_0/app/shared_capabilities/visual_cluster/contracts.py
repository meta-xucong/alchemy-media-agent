"""Contracts for the V3-native visual capability cluster."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
import hashlib
import json
from typing import Any, Literal

from pydantic import ConfigDict, Field, StrictInt, field_serializer, field_validator, model_validator

from ...general_canvas import ORIENTATION_RATIOS, canvas_for
from ...schemas.models import V3BaseModel


class VisualGrammarProfile(V3BaseModel):
    profile_id: str
    scenario_id: str
    source: str = "v3_visual_capability_cluster"
    style_signals: list[str] = Field(default_factory=list)
    composition_rules: list[str] = Field(default_factory=list)
    palette_notes: list[str] = Field(default_factory=list)
    lighting_notes: list[str] = Field(default_factory=list)
    lens_notes: list[str] = Field(default_factory=list)
    layout_notes: list[str] = Field(default_factory=list)
    locked_elements: list[str] = Field(default_factory=list)
    replaceable_elements: list[str] = Field(default_factory=list)
    negative_rules: list[str] = Field(default_factory=list)
    reference_asset_ids: list[str] = Field(default_factory=list)
    selected_output_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectVisualGrammarSnapshot(V3BaseModel):
    snapshot_id: str
    project_id: str | None = None
    context_version: str | None = None
    source: str = "project_context"
    positive_anchor_output_ids: list[str] = Field(default_factory=list)
    active_reference_ids: list[str] = Field(default_factory=list)
    uploaded_reference_ids: list[str] = Field(default_factory=list)
    style_rules: list[str] = Field(default_factory=list)
    composition_rules: list[str] = Field(default_factory=list)
    lighting_rules: list[str] = Field(default_factory=list)
    palette_rules: list[str] = Field(default_factory=list)
    negative_directions: list[str] = Field(default_factory=list)
    continuity_strength: str = "weak"
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualReferenceBindingProfile(V3BaseModel):
    binding_id: str
    reference_count: int = 0
    hard_reference_ids: list[str] = Field(default_factory=list)
    soft_reference_ids: list[str] = Field(default_factory=list)
    negative_reference_ids: list[str] = Field(default_factory=list)
    provider_input_required_ids: list[str] = Field(default_factory=list)
    bindings: list[dict[str, Any]] = Field(default_factory=list)
    strong_bindings: list[dict[str, Any]] = Field(default_factory=list)
    usage_rules: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StrongReferenceBinding(V3BaseModel):
    binding_id: str
    source_type: str
    source_id: str
    asset_id: str | None = None
    output_id: str | None = None
    file_path: str | None = None
    preview_url: str | None = None
    role: str = "style_reference"
    strength: str = "soft"
    use_policy: str = "style"
    lock_targets: list[str] = Field(default_factory=list)
    provider_input_required: bool = False
    prompt_only_fallback: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    user_visible_label: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualIdentityLockProfile(V3BaseModel):
    lock_id: str
    project_id: str | None = None
    subject_type: str = "generic"
    lock_strength: str = "normal"
    source_binding_ids: list[str] = Field(default_factory=list)
    face_lock: dict[str, Any] = Field(default_factory=dict)
    hair_lock: dict[str, Any] = Field(default_factory=dict)
    wardrobe_lock: dict[str, Any] = Field(default_factory=dict)
    appearance_structure_lock: dict[str, Any] = Field(default_factory=dict)
    product_lock: dict[str, Any] = Field(default_factory=dict)
    brand_asset_lock: dict[str, Any] = Field(default_factory=dict)
    camera_lock: dict[str, Any] = Field(default_factory=dict)
    lighting_lock: dict[str, Any] = Field(default_factory=dict)
    keep_rules: list[str] = Field(default_factory=list)
    allowed_changes: list[str] = Field(default_factory=list)
    forbidden_drift: list[str] = Field(default_factory=list)
    prompt_constraints: list[str] = Field(default_factory=list)
    negative_constraints: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanIdentityAnchorProfile(V3BaseModel):
    applies: bool = False
    confidence: str = "low"
    anchor_source: str | None = None
    stable_identity_traits: list[str] = Field(default_factory=list)
    stable_body_traits: list[str] = Field(default_factory=list)
    stable_style_traits: list[str] = Field(default_factory=list)
    locked_traits: list[str] = Field(default_factory=list)
    flexible_traits: list[str] = Field(default_factory=list)
    forbidden_drift: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanNaturalVariationPlan(V3BaseModel):
    applies: bool = False
    variation_mode: str = "delivery_suite"
    identity_strength: str = "medium"
    diversity_strength: str = "medium"
    per_image_variation_axes: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    batch_review_rules: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanBatchDiversityReview(V3BaseModel):
    applies: bool = False
    status: str = "not_applicable"
    issue_codes: list[str] = Field(default_factory=list)
    observed_repetition: list[str] = Field(default_factory=list)
    preserved_identity_notes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectIdentityAnchor(V3BaseModel):
    anchor_id: str
    project_id: str | None = None
    subject_type: str = "generic"
    source_output_ids: list[str] = Field(default_factory=list)
    source_asset_ids: list[str] = Field(default_factory=list)
    source_candidate_ids: list[str] = Field(default_factory=list)
    source_binding_ids: list[str] = Field(default_factory=list)
    active: bool = True
    anchor_strength: str = "medium"
    identity_keep_rules: list[str] = Field(default_factory=list)
    style_keep_rules: list[str] = Field(default_factory=list)
    allowed_variations: list[str] = Field(default_factory=list)
    forbidden_drift: list[str] = Field(default_factory=list)
    provider_reference_required: bool = False
    prompt_only_fallback: bool = False
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StrongReferenceContinuationPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    active_anchor_ids: list[str] = Field(default_factory=list)
    provider_required_reference_ids: list[str] = Field(default_factory=list)
    prompt_only_reference_ids: list[str] = Field(default_factory=list)
    lock_targets: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    reference_mode: str = "prompt_only"
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class GeneralSuiteRole(V3BaseModel):
    role_id: str
    label: str
    purpose: str
    shot_instruction: str
    variation_axes: list[str] = Field(default_factory=list)
    keep_rules: list[str] = Field(default_factory=list)
    avoid_rules: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class GeneralSuiteRolePlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    variation_mode: str = "delivery_suite"
    requested_image_count: int = 1
    roles: list[GeneralSuiteRole] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    batch_review_rules: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


GeneralVariationMode = Literal[
    "selection_candidates",
    "delivery_suite",
    "creative_exploration",
    "format_layout_adaptation",
]

VariationAxis = Literal[
    "presentation",
    "framing",
    "scale",
    "layout",
    "expression",
    "attention",
    "pose",
    "gesture",
    "viewpoint",
    "context",
    "detail",
    "material",
    "styling",
    "mood",
    "palette",
    "depth",
    "placement",
    "concept",
    "composition",
    # These four axes are deliberately neutral semantic evidence for the
    # General format-layout bridge. They are not local role names and must
    # never be copied verbatim into renderer prompt text.
    "format_vertical",
    "format_square",
    "format_horizontal",
    "format_tight",
]

# One server-owned map is shared by the General role director, Central Brain,
# and Provider projection. Keeping the semantic axis, visible target, aspect
# ratio, and certified provider canvas together prevents a role from being
# acknowledged in metadata while the renderer still receives the job-level
# canvas. ``None`` for tight framing means preserve the frozen job canvas.
GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS: dict[str, dict[str, str | None]] = {
    "format_vertical": {
        "target": "vertical",
        "aspect_ratio": ORIENTATION_RATIOS["vertical"],
        "size": "1024x1536",
    },
    "format_square": {
        "target": "square",
        "aspect_ratio": ORIENTATION_RATIOS["square"],
        "size": "1024x1024",
    },
    "format_horizontal": {
        "target": "horizontal",
        "aspect_ratio": ORIENTATION_RATIOS["horizontal"],
        "size": "1536x1024",
    },
    "format_tight": {
        "target": "tight",
        "aspect_ratio": None,
        "size": None,
    },
}

GENERAL_FORMAT_LAYOUT_ROLE_RENDER_SPECS: dict[str, dict[str, str | None]] = {
    "vertical_cover": dict(GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS["format_vertical"]),
    "square_feed": dict(GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS["format_square"]),
    "horizontal_banner": dict(GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS["format_horizontal"]),
    "tight_crop_or_detail": dict(GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS["format_tight"]),
}

VariationPurpose = Literal[
    "primary_presentation",
    "detail_focus",
    "alternate_view",
    "context_expansion",
    "creative_direction",
    "format_adaptation",
]

VariationKeep = Literal[
    "subject_identity",
    "style_direction",
    "scene_continuity",
    "user_intent",
]

VariationAvoid = Literal[
    "duplicate_still",
    "unrelated_scene",
    "unrequested_style_shift",
    "collage_layout",
]

# Keep the General variation bridge aligned with the existing V3 Native
# planning range.  The bridge describes each requested output; it must not
# introduce a smaller batch limit than the public planning contract.
GENERAL_VARIATION_MAX_OUTPUTS = 16


class VariationExecutionOutput(V3BaseModel):
    """Neutral per-output variation evidence for the Brain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    output_index: StrictInt = Field(ge=1, le=GENERAL_VARIATION_MAX_OUTPUTS)
    output_purpose: VariationPurpose
    # Exclude the absent field so persisted v1 digests remain verifiable.
    format_canvas: str | None = Field(default=None, max_length=20, exclude_if=lambda value: value is None)
    variation_axes: tuple[VariationAxis, ...] = Field(default_factory=tuple, max_length=6)
    must_keep: tuple[VariationKeep, ...] = Field(default_factory=tuple, max_length=4)
    avoid_drift: tuple[VariationAvoid, ...] = Field(default_factory=tuple, max_length=4)


class VariationExecutionContract(V3BaseModel):
    """Compact projection of a General role plan without renderer recipes.

    The bridge normally describes a multi-output variation set.  An explicit
    single-output ``format_layout_adaptation`` request is also a real mode
    execution, so it uses one typed row rather than being forced through a
    multi-output-only contract or an untyped renderer fallback.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["v3_general_variation_execution_v1"]
    contract_digest: str = Field(default="", max_length=64)
    mode: GeneralVariationMode = "delivery_suite"
    requested_image_count: int = Field(ge=1, le=GENERAL_VARIATION_MAX_OUTPUTS)
    preserve_subject: bool = True
    preserve_style: bool = True
    outputs: tuple[VariationExecutionOutput, ...] = Field(
        min_length=1,
        max_length=GENERAL_VARIATION_MAX_OUTPUTS,
    )

    @model_validator(mode="after")
    def output_indices_cover_requested_count(self) -> "VariationExecutionContract":
        if self.requested_image_count == 1 and self.mode != "format_layout_adaptation":
            raise ValueError(
                "single-output variation execution is reserved for explicit format layout adaptation"
            )
        indices = [item.output_index for item in self.outputs]
        if indices != list(range(1, self.requested_image_count + 1)):
            raise ValueError("variation execution outputs must cover requested image count in order")
        signatures = [
            (item.output_purpose, tuple(item.variation_axes))
            for item in self.outputs
        ]
        if any(not axes for _, axes in signatures):
            raise ValueError("variation execution outputs require a non-empty semantic signature")
        if len(signatures) != len(set(signatures)):
            raise ValueError("variation execution outputs require unique semantic signatures")
        if self.contract_digest and self.contract_digest != self.computed_digest():
            raise ValueError("variation execution contract digest does not match its contents")
        return self

    @field_validator("contract_digest")
    @classmethod
    def validate_contract_digest_shape(cls, value: str) -> str:
        value = str(value or "").lower()
        if value and (len(value) != 64 or any(char not in "0123456789abcdef" for char in value)):
            raise ValueError("variation execution contract digest must be a SHA-256 hex digest")
        return value

    def computed_digest(self) -> str:
        payload = self.model_dump(mode="json", exclude={"contract_digest"})
        canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def bind_digest(self) -> "VariationExecutionContract":
        """Return an immutable-value copy bound to its semantic contents."""
        return self.model_copy(update={"contract_digest": self.computed_digest()})


class VariationExecutionContractResolutionError(ValueError):
    """Raised when a current General variation contract cannot be rendered safely."""


def resolve_general_format_layout_render_spec(
    raw_contract: VariationExecutionContract | Mapping[str, Any] | None,
    output_index: int | None,
    *,
    contract_binding: Mapping[str, Any] | None = None,
    require_binding: bool = False,
    require_format_mode: bool = False,
) -> dict[str, str | None] | None:
    """Resolve one format output from the immutable execution contract.

    This is the single authority consumed by Central Brain, Provider, and
    post-generation review.  A historical format contract whose rows contain
    no physical format axes remains readable and deliberately returns
    ``None`` so old jobs keep their original shared canvas.  A partially
    materialized or ambiguous current contract fails closed instead of
    silently falling back to a job-level canvas.
    """

    if raw_contract is None:
        return None
    try:
        contract = (
            raw_contract
            if isinstance(raw_contract, VariationExecutionContract)
            else VariationExecutionContract.model_validate(raw_contract)
        )
    except Exception as exc:
        raise VariationExecutionContractResolutionError(
            "general format-layout execution contract is invalid"
        ) from exc
    if contract.mode != "format_layout_adaptation":
        if require_format_mode:
            raise VariationExecutionContractResolutionError(
                "general format-layout execution contract mode is not format_layout_adaptation"
            )
        return None
    if not contract.contract_digest or contract.contract_digest != contract.computed_digest():
        raise VariationExecutionContractResolutionError(
            "general format-layout execution contract digest is not bound"
        )
    if type(output_index) is not int or output_index < 1 or output_index > len(contract.outputs):
        raise VariationExecutionContractResolutionError(
            "general format-layout output index is not bound to the execution contract"
        )
    expected_binding = {
        "contract_version": contract.contract_version,
        "contract_digest": contract.contract_digest,
    }
    if require_binding and dict(contract_binding or {}) != expected_binding:
        raise VariationExecutionContractResolutionError(
            "general format-layout execution contract binding is missing or mismatched"
        )
    if contract_binding is not None and dict(contract_binding) != expected_binding:
        raise VariationExecutionContractResolutionError(
            "general format-layout execution contract binding is mismatched"
        )

    target_specs_by_output: list[list[dict[str, str | None]]] = []
    for output in contract.outputs:
        target_specs_by_output.append(
            [
                GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS[axis]
                for axis in output.variation_axes
                if axis in GENERAL_FORMAT_LAYOUT_AXIS_RENDER_SPECS
            ]
        )
    if all(not specs for specs in target_specs_by_output):
        # v1 contracts created before the physical format bridge are
        # intentionally compatible with the old single-canvas renderer.
        return None
    if any(len(specs) != 1 for specs in target_specs_by_output):
        raise VariationExecutionContractResolutionError(
            "general format-layout execution contract must bind exactly one physical target per output"
        )
    spec = dict(target_specs_by_output[output_index - 1][0])
    value = contract.outputs[output_index - 1].format_canvas
    if value is not None:
        canvas = canvas_for(value, pixels=True)
        if not canvas or canvas.orientation != spec["target"]:
            raise VariationExecutionContractResolutionError("invalid bound format canvas")
        spec.update(aspect_ratio=canvas.ratio, size=canvas.api_size, pixels=canvas.pixels)
    return spec


class GeneralVariationModeBinding(V3BaseModel):
    """Typed server-owned provenance for an enforced General mode contract."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["v3_general_variation_mode_binding_v1"]
    requested_mode: Literal[
        "auto",
        "selection_candidates",
        "delivery_suite",
        "creative_exploration",
        "format_layout_adaptation",
    ]
    effective_mode: GeneralVariationMode
    source: str = Field(min_length=1, max_length=40)
    contract_version: Literal["v3_general_variation_execution_v1"] | None = None
    contract_digest: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def contract_binding_is_complete(self) -> "GeneralVariationModeBinding":
        if bool(self.contract_version) != bool(self.contract_digest):
            raise ValueError("general variation mode binding contract fields must be paired")
        if self.contract_digest and (
            len(self.contract_digest) != 64
            or any(char not in "0123456789abcdefABCDEF" for char in self.contract_digest)
        ):
            raise ValueError("general variation mode binding contract digest is invalid")
        return self


class ModeExecutionPolicy(V3BaseModel):
    policy_id: str
    mode: str = "delivery_suite"
    mode_meaning: str = ""
    visual_distance_budget: str = "moderate"
    anchor_strength: str = "strong"
    scene_change_allowed: bool = True
    role_strategy: str = "purposeful_delivery_roles"
    role_difference_requirement: str = ""
    review_priority: str = ""
    user_visible_label: str = ""
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModeRoleRecipe(V3BaseModel):
    role_id: str
    index: int = 1
    role_key: str
    label: str
    purpose: str
    shot_family: str = ""
    camera_distance: str = ""
    angle_rule: str = ""
    crop_rule: str = ""
    scene_rule: str = ""
    variation_axes: list[str] = Field(default_factory=list)
    must_keep_rules: list[str] = Field(default_factory=list)
    must_not_rules: list[str] = Field(default_factory=list)
    prompt_pressure: str = ""
    negative_pressure: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RoleSpecificGenerationPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    mode: str = "delivery_suite"
    subject_type: str = "generic"
    requested_image_count: int = 1
    policy: ModeExecutionPolicy
    role_recipes: list[ModeRoleRecipe] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModeDifferentiationReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    mode: str = "delivery_suite"
    status: str = "planned"
    role_coverage_status: str = "planned"
    issue_codes: list[str] = Field(default_factory=list)
    role_checks: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BatchIdentityDiversityReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    status: str = "not_applicable"
    issue_codes: list[str] = Field(default_factory=list)
    identity_keep_checks: list[str] = Field(default_factory=list)
    diversity_checks: list[str] = Field(default_factory=list)
    suite_role_checks: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualConsistencyGuardResult(V3BaseModel):
    status: str = "passed"
    continuity_strength: str = "weak"
    positive_context_from_selected_outputs_only: bool = True
    unselected_candidates_excluded: bool = True
    checks: list[str] = Field(default_factory=list)
    keep_rules: list[str] = Field(default_factory=list)
    avoid_rules: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualQualityReviewResult(V3BaseModel):
    status: str = "ready"
    review_mode: str = "metadata_preflight"
    checklist: list[str] = Field(default_factory=list)
    warning_notes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualQualityReviewReport(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    candidate_id: str | None = None
    output_id: str | None = None
    status: str = "pass"
    review_mode: str = "metadata_preflight"
    scores: dict[str, float] = Field(default_factory=dict)
    detected_issues: list[dict[str, Any]] = Field(default_factory=list)
    passed_checks: list[str] = Field(default_factory=list)
    warning_notes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CommercialQualityIssue(V3BaseModel):
    code: str
    severity: str = "watch"
    retryable: bool = True
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    summary: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualCommercialQualityReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    status: str = "pass"
    review_mode: str = "commercial_quality_closure"
    variation_mode: str = "delivery_suite"
    subject_type: str = "generic"
    reference_continuity_status: str = "not_applicable"
    suite_role_coverage_status: str = "not_applicable"
    commercial_finish_status: str = "pass"
    artifact_cleanliness_status: str = "pass"
    human_realism_status: str = "not_applicable"
    issue_codes: list[str] = Field(default_factory=list)
    issues: list[CommercialQualityIssue] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanPhotorealismGuidance(V3BaseModel):
    guidance_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    subject_type: str = "generic"
    realism_level: str = "not_applicable"
    variation_mode: str = "delivery_suite"
    semantic_contract: dict[str, Any] = Field(default_factory=dict)
    positive_prompt_fragments: list[str] = Field(default_factory=list)
    negative_prompt_fragments: list[str] = Field(default_factory=list)
    reference_preserve_rules: list[str] = Field(default_factory=list)
    reference_do_not_inherit_rules: list[str] = Field(default_factory=list)
    review_targets: list[str] = Field(default_factory=list)
    retry_patch_templates: dict[str, list[str]] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AntiAIFaceReviewResult(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    status: str = "not_applicable"
    issue_codes: list[str] = Field(default_factory=list)
    severity: str = "pass"
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StrongReferenceClosurePackage(V3BaseModel):
    closure_id: str
    project_id: str | None = None
    job_id: str | None = None
    active: bool = False
    subject_type: str = "generic"
    reference_strength: str = "none"
    provider_reference_required_ids: list[str] = Field(default_factory=list)
    prompt_only_reference_ids: list[str] = Field(default_factory=list)
    identity_keep_rules: list[str] = Field(default_factory=list)
    style_keep_rules: list[str] = Field(default_factory=list)
    allowed_variations: list[str] = Field(default_factory=list)
    forbidden_drift: list[str] = Field(default_factory=list)
    provider_prompt_rules: list[str] = Field(default_factory=list)
    negative_prompt_rules: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModeQualityProfile(V3BaseModel):
    profile_id: str
    mode: str = "delivery_suite"
    user_visible_label: str = ""
    review_priorities: list[str] = Field(default_factory=list)
    pass_conditions: list[str] = Field(default_factory=list)
    retry_triggers: list[str] = Field(default_factory=list)
    prompt_guidance: list[str] = Field(default_factory=list)
    negative_guidance: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RealReviewCandidateSignal(V3BaseModel):
    candidate_id: str | None = None
    output_id: str | None = None
    status: str = "pass"
    issue_codes: list[str] = Field(default_factory=list)
    retryable_issue_codes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    recommended_action: str = "keep"
    user_visible_summary: list[str] = Field(default_factory=list)
    # Provider-neutral observations retained for the next Brain decision.
    # These are evidence, never renderer instructions or local repair prose.
    observed_review_evidence: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RealReviewSignalPackage(V3BaseModel):
    package_id: str
    project_id: str | None = None
    job_id: str | None = None
    candidate_signals: list[RealReviewCandidateSignal] = Field(default_factory=list)
    retryable_candidate_ids: list[str] = Field(default_factory=list)
    retryable_output_ids: list[str] = Field(default_factory=list)
    non_retryable_candidate_ids: list[str] = Field(default_factory=list)
    issue_summary: dict[str, int] = Field(default_factory=dict)
    issue_groups: list[str] = Field(default_factory=list)
    mode_quality_status: str = "not_evaluated"
    reference_continuity_status: str = "not_evaluated"
    commercial_readiness_status: str = "not_evaluated"
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class GeneratedOutputResolution(V3BaseModel):
    resolution_id: str
    project_id: str | None = None
    job_id: str | None = None
    candidate_id: str | None = None
    asset_id: str | None = None
    output_id: str | None = None
    file_path: str | None = None
    preview_path: str | None = None
    thumbnail_path: str | None = None
    download_url: str | None = None
    preview_url: str | None = None
    thumbnail_url: str | None = None
    mime_type: str | None = None
    width: int | None = None
    height: int | None = None
    provider: str | None = None
    model: str | None = None
    status: str = "missing"
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualInspectionReport(V3BaseModel):
    inspection_id: str
    project_id: str | None = None
    job_id: str | None = None
    candidate_id: str | None = None
    asset_id: str | None = None
    output_id: str | None = None
    mode: str = "metadata_only"
    status: str = "manual_review"
    verification_state: Literal[
        "verified",
        "locally_checked",
        "unverified",
        "unavailable",
        "verification_failed",
        "verification_skipped",
    ] = "unverified"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    score_card: dict[str, float] = Field(default_factory=dict)
    detected_issues: list[dict[str, Any]] = Field(default_factory=list)
    preserved_elements: list[str] = Field(default_factory=list)
    drift_warnings: list[str] = Field(default_factory=list)
    artifact_warnings: list[str] = Field(default_factory=list)
    retryable: bool = False
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    evidence: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


_REVIEW_EVIDENCE_CHANNEL_NAMES = frozenset(
    {"product_truth", "person_identity", "prompt_semantics", "selected_output"}
)


class FrozenReviewEvidenceChannels(Mapping[str, "ReviewEvidenceChannel"]):
    """Tuple-backed immutable map for the exact four review channels."""

    __slots__ = ("_items",)

    def __init__(self, values: Mapping[str, Any]) -> None:
        if isinstance(values, FrozenReviewEvidenceChannels):
            object.__setattr__(self, "_items", values._items)
            return
        if not isinstance(values, Mapping):
            raise TypeError("ReviewEvidencePlan.channels must be a mapping")
        items = tuple(
            (str(name), ReviewEvidenceChannel.model_validate(channel))
            for name, channel in values.items()
        )
        object.__setattr__(self, "_items", items)

    def __setattr__(self, name: str, value: Any) -> None:
        raise TypeError("ReviewEvidencePlan.channels is immutable")

    def __getitem__(self, key: str) -> "ReviewEvidenceChannel":
        for name, channel in self._items:
            if name == key:
                return channel
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return (name for name, _ in self._items)

    def __len__(self) -> int:
        return len(self._items)

    def items(self) -> tuple[tuple[str, "ReviewEvidenceChannel"], ...]:
        return self._items

    def keys(self) -> tuple[str, ...]:
        return tuple(name for name, _ in self._items)

    def values(self) -> tuple["ReviewEvidenceChannel", ...]:
        return tuple(channel for _, channel in self._items)

    def __repr__(self) -> str:
        return f"FrozenReviewEvidenceChannels({dict(self._items)!r})"


class ReviewEvidenceChannel(V3BaseModel):
    """Closed, immutable applicability and resolution state for one channel."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid", frozen=True)

    applicability: Literal["not_applicable", "not_provided", "required"]
    evidence_state: Literal[
        "not_applicable",
        "not_provided",
        "available",
        "unavailable",
        "invalid",
    ]
    evidence_ids: tuple[str, ...] = ()
    comparison_allowed: bool = False
    source_type: str | None = None
    reason_codes: tuple[str, ...] = ()

    @field_validator("evidence_ids", "reason_codes")
    @classmethod
    def values_are_nonblank_and_unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(str(item).strip() for item in value)
        if any(not item for item in cleaned):
            raise ValueError("review evidence identifiers must be nonblank")
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("review evidence identifiers must be unique")
        return cleaned

    @model_validator(mode="after")
    def state_is_consistent(self) -> "ReviewEvidenceChannel":
        if self.applicability != "required":
            if self.evidence_state != self.applicability:
                raise ValueError("non-required applicability must match evidence_state")
            if self.evidence_ids or self.comparison_allowed or self.source_type:
                raise ValueError("non-required review evidence cannot carry evidence")
        elif self.evidence_state == "available" and not self.evidence_ids and self.source_type != "prompt_contract":
            raise ValueError("available review evidence requires an evidence id")
        elif self.evidence_state in {"not_applicable", "not_provided"}:
            raise ValueError("required review evidence cannot be not_applicable or not_provided")
        if self.evidence_state != "available" and self.comparison_allowed:
            raise ValueError("only available review evidence can be compared")
        return self


class ReviewEvidencePlan(V3BaseModel):
    """Closed, immutable, server-owned output-scoped evidence contract."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid", frozen=True, arbitrary_types_allowed=True)

    contract_version: Literal["review_evidence_plan_v1"] = "review_evidence_plan_v1"
    plan_id: str
    job_id: str
    output_id: str
    review_mode: Literal["real_pixel", "metadata_only"]
    channels: FrozenReviewEvidenceChannels
    source_binding_digest: str
    review_plan_digest: str

    @model_validator(mode="before")
    @classmethod
    def normalize_channels(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        normalized = dict(data)
        normalized["channels"] = FrozenReviewEvidenceChannels(normalized.get("channels", {}))
        return normalized

    @field_serializer("channels")
    def serialize_channels(self, value: FrozenReviewEvidenceChannels) -> dict[str, dict[str, Any]]:
        return {name: channel.model_dump(mode="json") for name, channel in value.items()}

    @field_validator("plan_id", "job_id", "output_id", "source_binding_digest", "review_plan_digest")
    @classmethod
    def bindings_are_nonblank(cls, value: str) -> str:
        cleaned = str(value).strip()
        if not cleaned:
            raise ValueError("review evidence plan bindings must be nonblank")
        return cleaned

    @model_validator(mode="after")
    def exact_channel_set(self) -> "ReviewEvidencePlan":
        if set(self.channels) != _REVIEW_EVIDENCE_CHANNEL_NAMES:
            raise ValueError("ReviewEvidencePlan requires the exact four Doc260 channels")
        return self


class PostGenerationReviewPackage(V3BaseModel):
    package_id: str
    project_id: str | None = None
    job_id: str
    resolutions: list[GeneratedOutputResolution] = Field(default_factory=list)
    inspections: list[VisualInspectionReport] = Field(default_factory=list)
    quality_review_reports: list[VisualQualityReviewReport] = Field(default_factory=list)
    auto_retry_decisions: list[dict[str, Any]] = Field(default_factory=list)
    real_review_signal_package: RealReviewSignalPackage | None = None
    recommended_output_ids: list[str] = Field(default_factory=list)
    hidden_output_ids: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    review_evidence_plans: dict[str, ReviewEvidencePlan] = Field(default_factory=dict)
    review_evidence_plan_digests: dict[str, str] = Field(default_factory=dict)
    review_evidence_receipt_status: Literal["complete", "closed"] = "complete"
    review_evidence_receipt_errors: tuple[str, ...] = ()
    real_pixel_review: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def output_scoped_plan_maps_are_exact(self) -> "PostGenerationReviewPackage":
        if set(self.review_evidence_plans) != set(self.review_evidence_plan_digests):
            raise ValueError("Doc260 plan and digest maps must cover the same outputs")
        for output_id, plan in self.review_evidence_plans.items():
            if output_id != plan.output_id or plan.job_id != self.job_id:
                raise ValueError("Doc260 plan map contains a mismatched output binding")
            if self.review_evidence_plan_digests[output_id] != plan.review_plan_digest:
                raise ValueError("Doc260 plan digest map contains a mismatched digest")
        ready_output_ids = {
            str(resolution.output_id).strip()
            for resolution in self.resolutions
            if str(resolution.status).strip() == "ready" and str(resolution.output_id or "").strip()
        }
        resolved_output_ids = {
            str(resolution.output_id).strip()
            for resolution in self.resolutions
            if str(resolution.output_id or "").strip()
        }
        unknown = set(self.review_evidence_plans).difference(resolved_output_ids)
        if unknown:
            raise ValueError("Doc260 plan map contains an output outside this package")
        if self.review_evidence_receipt_status == "complete":
            missing = ready_output_ids.difference(self.review_evidence_plans)
            if missing:
                raise ValueError("Doc260 complete receipt is missing ready-output review plans")
            if self.review_evidence_receipt_errors:
                raise ValueError("Doc260 complete receipt cannot retain closure errors")
        elif self.real_pixel_review:
            raise ValueError("Doc260 closed receipt cannot claim real pixel review")
        return self


class AutoRetryDecision(V3BaseModel):
    decision_id: str
    job_id: str | None = None
    project_id: str | None = None
    should_retry: bool = False
    retry_attempt: int = 0
    max_attempts: int = 1
    reason_codes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    blocked_reason: str | None = None
    user_visible_reason: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class CommercialOutputSelection(V3BaseModel):
    selection_id: str
    project_id: str | None = None
    job_id: str | None = None
    best_output_id: str | None = None
    recommended_output_ids: list[str] = Field(default_factory=list)
    warning_output_ids: list[str] = Field(default_factory=list)
    hidden_failed_output_ids: list[str] = Field(default_factory=list)
    slot_fit: dict[str, str] = Field(default_factory=dict)
    user_visible_reasons: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentityHeroSelectionPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    status: str = "not_applicable"
    subject_type: str = "generic"
    strategy: str = "none"
    primary_role_key: str | None = None
    identity_master_role_keys: list[str] = Field(default_factory=list)
    selected_output_id: str | None = None
    selected_candidate_id: str | None = None
    provider_reference_expected: bool = False
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SubjectIdentityCard(V3BaseModel):
    card_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    status: str = "not_applicable"
    subject_type: str = "generic"
    source_priority: str = "none"
    source_output_ids: list[str] = Field(default_factory=list)
    source_candidate_ids: list[str] = Field(default_factory=list)
    source_asset_ids: list[str] = Field(default_factory=list)
    source_anchor_ids: list[str] = Field(default_factory=list)
    source_binding_ids: list[str] = Field(default_factory=list)
    identity_keep_rules: list[str] = Field(default_factory=list)
    facial_feature_integrity_rules: list[str] = Field(default_factory=list)
    beautiful_realism_rules: list[str] = Field(default_factory=list)
    appearance_structure_rules: list[str] = Field(default_factory=list)
    allowed_variations: list[str] = Field(default_factory=list)
    forbidden_drift: list[str] = Field(default_factory=list)
    reference_requirements: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BeautifulRealismBalanceReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    status: str = "planned"
    issue_codes: list[str] = Field(default_factory=list)
    severity: str = "pass"
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    review_targets: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StrictVisualReviewPolicy(V3BaseModel):
    policy_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    strictness: str = "standard"
    subject_type: str = "generic"
    retryable_issue_codes: list[str] = Field(default_factory=list)
    pass_conditions: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    review_focus: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitBoneStructureLock(V3BaseModel):
    lock_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    source_reference_id: str | None = None
    source_asset_id: str | None = None
    source_output_id: str | None = None
    priority: str = "hard"
    stable_bone_traits: list[str] = Field(default_factory=list)
    stable_feature_relationships: list[str] = Field(default_factory=list)
    forbidden_geometry_drift: list[str] = Field(default_factory=list)
    allowed_surface_changes: list[str] = Field(default_factory=list)
    prompt_rules: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StylingDeltaPolicy(V3BaseModel):
    policy_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    allowed_changes: list[str] = Field(default_factory=list)
    disallowed_identity_changes: list[str] = Field(default_factory=list)
    style_prompt_scope: str = "surface_only"
    prompt_rules: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitReferenceInfluencePolicy(V3BaseModel):
    policy_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    identity_truth_strength: str = "hard"
    makeup_style_strength: str = "prompt_controlled"
    hair_strength: str = "medium_preserve"
    wardrobe_structure_strength: str = "prompt_controlled"
    lighting_color_scene_strength: str = "prompt_owned"
    camera_composition_strength: str = "prompt_owned"
    inherited_reference_channels: list[str] = Field(default_factory=list)
    blocked_reference_channels: list[str] = Field(default_factory=list)
    prompt_owned_channels: list[str] = Field(default_factory=list)
    prompt_rules: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReferenceOverinheritanceRetryPatch(V3BaseModel):
    patch_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    reason_codes: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    identity_reinforcement: list[str] = Field(default_factory=list)
    preserve_identity_truth: bool = True
    block_source_style_channels: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitIdentityStyleSeparationReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    output_id: str | None = None
    reference_asset_id: str | None = None
    status: str = "not_applicable"
    prompt_style_obedience_score: int | None = None
    lighting_color_scene_obedience_score: int | None = None
    beauty_realism_score: int | None = None
    reference_overinheritance_penalty: int | None = None
    issue_codes: list[str] = Field(default_factory=list)
    prompt_owned_pass_notes: list[str] = Field(default_factory=list)
    reference_boundary_notes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitIdentitySimilarityReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    output_id: str | None = None
    reference_asset_id: str | None = None
    status: str = "not_applicable"
    bone_structure_identity_score: int | None = None
    facial_feature_relationship_score: int | None = None
    styling_delta_correctness_score: int | None = None
    same_person_readability_score: int | None = None
    beauty_realism_score: int | None = None
    issue_codes: list[str] = Field(default_factory=list)
    allowed_difference_notes: list[str] = Field(default_factory=list)
    forbidden_drift_notes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentityMetricResult(V3BaseModel):
    status: str = "unavailable"
    calibrated_score: float | None = None
    raw_cosine_similarity: float | None = None
    geometry_score: float | None = None
    detection_confidence: float = 0.0
    metric_confidence: float = 0.0
    reference_face_count: int = 0
    output_face_count: int = 0
    selected_reference_index: int | None = None
    selected_output_index: int | None = None
    output_face_box: list[float] | None = None
    reason_codes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentityReviewFusion(V3BaseModel):
    objective_metric_score: float | None = None
    multimodal_same_person_score: float | None = None
    geometry_relationship_score: float | None = None
    fused_identity_score: float | None = None
    fusion_confidence: float = 0.0
    applied_weights: dict[str, float] = Field(default_factory=dict)
    hard_gate_passed: bool = False
    reason_codes: list[str] = Field(default_factory=list)


class PortraitReferenceBalancePolicy(V3BaseModel):
    policy_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    current_prompt_truth_rules: list[str] = Field(default_factory=list)
    uploaded_identity_truth_rules: list[str] = Field(default_factory=list)
    approved_visual_anchor_rules: list[str] = Field(default_factory=list)
    prompt_ordering_rules: list[str] = Field(default_factory=list)
    compact_negative_guidance: list[str] = Field(default_factory=list)
    stop_conditions: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitReferenceBalanceReview(V3BaseModel):
    review_id: str
    project_id: str | None = None
    job_id: str | None = None
    output_id: str | None = None
    status: str = "not_applicable"
    prompt_mood_preservation_score: int | None = None
    approved_anchor_obedience_score: int | None = None
    identity_prompt_balance_score: int | None = None
    issue_codes: list[str] = Field(default_factory=list)
    retry_patch: dict[str, Any] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PortraitReferenceBalanceRetryPatch(V3BaseModel):
    patch_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    reason_codes: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    identity_reinforcement: list[str] = Field(default_factory=list)
    preserve_prompt_mood: bool = True
    preserve_approved_visual_anchor: bool = True
    shorten_overconstrained_identity_guidance: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReferenceChannelPolicy(V3BaseModel):
    """Per-reference authority over independently controlled visual channels."""

    policy_id: str
    project_id: str | None = None
    job_id: str | None = None
    source_asset_id: str
    source_role: str
    source_type: str = "project_reference"
    identity_geometry: str = "off"
    body_identity: str = "off"
    natural_complexion_direction: str = "off"
    hair_direction: str = "prompt_owned"
    makeup_style: str = "prompt_owned"
    wardrobe_structure: str = "prompt_owned"
    accessory_system: str = "prompt_owned"
    product_identity: str = "off"
    lighting_color: str = "prompt_owned"
    scene_background: str = "prompt_owned"
    camera_composition: str = "prompt_owned"
    mood_art_direction: str = "prompt_owned"
    style_finish: str = "prompt_owned"
    prompt_owned_channels: list[str] = Field(default_factory=list)
    explicit_user_locks: list[str] = Field(default_factory=list)
    blocked_inheritance_channels: list[str] = Field(default_factory=list)
    allowed_reference_contributions: list[str] = Field(default_factory=list)
    conflict_resolutions: list[dict[str, Any]] = Field(default_factory=list)
    provider_prompt_rules: list[str] = Field(default_factory=list)
    provider_negative_rules: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PromptOwnershipDecision(V3BaseModel):
    """Current-job prompt ownership with deterministic evidence."""

    explicit_channels: list[str] = Field(default_factory=list)
    preserve_requests: list[str] = Field(default_factory=list)
    change_requests: list[str] = Field(default_factory=list)
    explicit_style_reference_ids: list[str] = Field(default_factory=list)
    explicit_identity_reference_ids: list[str] = Field(default_factory=list)
    explicit_appearance_reference_ids: list[str] = Field(default_factory=list)
    confidence_by_channel: dict[str, float] = Field(default_factory=dict)
    evidence_by_channel: dict[str, list[str]] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResolvedReferencePolicyPackage(V3BaseModel):
    """Single downstream authority for reference inheritance and prompt ownership."""

    package_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    policies: list[ReferenceChannelPolicy] = Field(default_factory=list)
    prompt_ownership: PromptOwnershipDecision = Field(default_factory=PromptOwnershipDecision)
    effective_channel_owners: dict[str, str] = Field(default_factory=dict)
    provider_prompt_rules: list[str] = Field(default_factory=list)
    provider_negative_rules: list[str] = Field(default_factory=list)
    review_targets: list[str] = Field(default_factory=list)
    retry_issue_map: dict[str, list[str]] = Field(default_factory=dict)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BoneStructureRetryPatch(V3BaseModel):
    patch_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    reason_codes: list[str] = Field(default_factory=list)
    prompt_additions: list[str] = Field(default_factory=list)
    negative_additions: list[str] = Field(default_factory=list)
    identity_reinforcement: list[str] = Field(default_factory=list)
    reduce_style_pressure: bool = False
    reduce_archetype_language: bool = False
    require_reference_image: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class SubjectContinuityEvidence(V3BaseModel):
    evidence_id: str
    source_id: str
    source_type: str
    asset_id: str | None = None
    output_id: str | None = None
    file_path: str | None = None
    subject_type: str = "generic"
    evidence_role: str = "subject_support"
    authority: str = "style_or_context_reference"
    view_hint: str = "unknown"
    framing_hint: str = "unknown"
    face_detection_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    identity_score: float | None = Field(default=None, ge=0.0, le=1.0)
    geometry_score: float | None = Field(default=None, ge=0.0, le=1.0)
    trust_score: float = Field(default=0.0, ge=0.0, le=1.0)
    provider_eligible: bool = False
    quarantine_reason: str | None = None
    user_selected: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class SubjectContinuityAssetPackage(V3BaseModel):
    package_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    subject_type: str = "generic"
    evidence: list[SubjectContinuityEvidence] = Field(default_factory=list)
    user_selected_master_ids: list[str] = Field(default_factory=list)
    uploaded_root_truth_ids: list[str] = Field(default_factory=list)
    accepted_generated_support_ids: list[str] = Field(default_factory=list)
    quarantined_ids: list[str] = Field(default_factory=list)
    provider_candidate_ids: list[str] = Field(default_factory=list)
    root_truth_preserved: bool = False
    embeddings_persisted: bool = False
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AdaptiveReferenceSelectionPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    subject_type: str = "generic"
    target_view: str = "unknown"
    target_framing: str = "unknown"
    ordered_source_ids: list[str] = Field(default_factory=list)
    required_source_ids: list[str] = Field(default_factory=list)
    optional_source_ids: list[str] = Field(default_factory=list)
    excluded_source_ids: list[str] = Field(default_factory=list)
    max_identity_sources: int = Field(default=3, ge=1, le=6)
    preserve_uploaded_root: bool = True
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentityDriftGuardPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    subject_type: str = "generic"
    status: str = "not_applicable"
    root_truth_ids: list[str] = Field(default_factory=list)
    accepted_generated_ids: list[str] = Field(default_factory=list)
    warning_generated_ids: list[str] = Field(default_factory=list)
    quarantined_generated_ids: list[str] = Field(default_factory=list)
    user_override_ids: list[str] = Field(default_factory=list)
    minimum_identity_score: float = Field(default=0.72, ge=0.0, le=1.0)
    commercial_identity_target: float = Field(default=0.82, ge=0.0, le=1.0)
    root_comparison_required: bool = False
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IdentityRepairStrategyPlan(V3BaseModel):
    plan_id: str
    project_id: str | None = None
    job_id: str | None = None
    applies: bool = False
    subject_type: str = "generic"
    strategy: str = "not_applicable"
    allow_face_local_repair: bool = False
    identity_native_provider_required: bool = False
    provider_capability_key: str = "gpt_image_2_rerender"
    fallback_strategy: str = "hold_best_reviewed_result"
    reason_codes: list[str] = Field(default_factory=list)
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualCapabilityClusterResult(V3BaseModel):
    cluster_id: str
    version: str
    scenario_id: str
    project_id: str | None = None
    context_version: str | None = None
    child_module_ids: list[str] = Field(default_factory=list)
    profile: VisualGrammarProfile
    project_snapshot: ProjectVisualGrammarSnapshot
    reference_binding_profile: VisualReferenceBindingProfile
    identity_lock_profiles: list[VisualIdentityLockProfile] = Field(default_factory=list)
    human_identity_anchor_profile: HumanIdentityAnchorProfile | None = None
    human_natural_variation_plan: HumanNaturalVariationPlan | None = None
    human_batch_diversity_review: HumanBatchDiversityReview | None = None
    project_identity_anchors: list[ProjectIdentityAnchor] = Field(default_factory=list)
    strong_reference_continuation_plan: StrongReferenceContinuationPlan | None = None
    general_suite_role_plan: GeneralSuiteRolePlan | None = None
    variation_execution_contract: VariationExecutionContract | None = None
    variation_mode_binding: GeneralVariationModeBinding | None = None
    mode_execution_policy: ModeExecutionPolicy | None = None
    role_specific_generation_plan: RoleSpecificGenerationPlan | None = None
    mode_differentiation_review: ModeDifferentiationReview | None = None
    batch_identity_diversity_review: BatchIdentityDiversityReview | None = None
    human_photorealism_guidance: HumanPhotorealismGuidance | None = None
    anti_ai_face_review: AntiAIFaceReviewResult | None = None
    visual_commercial_quality_review: VisualCommercialQualityReview | None = None
    strong_reference_closure_package: StrongReferenceClosurePackage | None = None
    mode_quality_profile: ModeQualityProfile | None = None
    consistency_guard: VisualConsistencyGuardResult
    quality_review: VisualQualityReviewResult
    quality_review_reports: list[VisualQualityReviewReport] = Field(default_factory=list)
    auto_retry_decisions: list[AutoRetryDecision] = Field(default_factory=list)
    commercial_output_selection: CommercialOutputSelection | None = None
    identity_hero_selection_plan: IdentityHeroSelectionPlan | None = None
    subject_identity_card: SubjectIdentityCard | None = None
    beautiful_realism_balance_review: BeautifulRealismBalanceReview | None = None
    strict_visual_review_policy: StrictVisualReviewPolicy | None = None
    portrait_bone_structure_lock: PortraitBoneStructureLock | None = None
    styling_delta_policy: StylingDeltaPolicy | None = None
    portrait_reference_influence_policy: PortraitReferenceInfluencePolicy | None = None
    portrait_reference_balance_policy: PortraitReferenceBalancePolicy | None = None
    portrait_identity_similarity_review: PortraitIdentitySimilarityReview | None = None
    portrait_identity_style_separation_review: PortraitIdentityStyleSeparationReview | None = None
    portrait_reference_balance_review: PortraitReferenceBalanceReview | None = None
    bone_structure_retry_patch: BoneStructureRetryPatch | None = None
    reference_overinheritance_retry_patch: ReferenceOverinheritanceRetryPatch | None = None
    portrait_reference_balance_retry_patch: PortraitReferenceBalanceRetryPatch | None = None
    resolved_reference_policy_package: ResolvedReferencePolicyPackage | None = None
    subject_continuity_asset_package: SubjectContinuityAssetPackage | None = None
    adaptive_reference_selection_plan: AdaptiveReferenceSelectionPlan | None = None
    identity_drift_guard_plan: IdentityDriftGuardPlan | None = None
    identity_repair_strategy_plan: IdentityRepairStrategyPlan | None = None
    negative_visual_memory: list[dict[str, Any]] = Field(default_factory=list)
    template_consistency_policy: dict[str, Any] = Field(default_factory=dict)
    has_visual_evidence: bool = False
    user_visible_summary: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("variation_execution_contract", mode="before")
    @classmethod
    def read_legacy_variation_contract(cls, value: Any) -> Any:
        """Keep old cluster records readable when the optional bridge is absent."""

        if value is None or value == "" or value == {}:
            return None
        if isinstance(value, VariationExecutionContract):
            contract = value
        else:
            try:
                contract = VariationExecutionContract.model_validate(value)
            except Exception:
                return None
        try:
            if not contract.contract_digest or contract.contract_digest != contract.computed_digest():
                return None
        except Exception:
            return None
        return contract
