"""Post-generation visual inspection helpers for Doc55."""

from __future__ import annotations

from copy import copy
import math
import os
from pathlib import Path
import threading
import time
from typing import Any

from ...suite_evidence import observed_shot, read_comparison

# Bound global provider concurrency; retry safety also requires worker exit.
# Keep two active multimodal requests at most, with an explicit one-slot
# setting for low-memory deployments, so review cannot become
# an unbounded image-memory fan-out; higher throughput belongs in a larger
# deployment rather than in this process-wide guard.


def _vision_inspection_concurrency_limit() -> int:
    raw_value = os.getenv("V3_VISION_INSPECTION_CONCURRENCY", "2")
    try:
        value = int(raw_value.strip() or "1")
    except (TypeError, ValueError):
        value = 1
    return max(1, min(2, value))


_VISION_INSPECTION_CONCURRENCY_LIMIT = _vision_inspection_concurrency_limit()
_vision_inspection_semaphore = threading.Semaphore(_VISION_INSPECTION_CONCURRENCY_LIMIT)

from ...creative_core.rules import stable_id
from ..apparel_construction import APPAREL_CONSTRUCTION_REVIEW_ISSUES
from .contracts import GeneratedOutputResolution, ReviewEvidencePlan, VisualInspectionReport
from .distinct_views import repeated_view_evidence
from .review_evidence import review_plan_digest
from .vision_provider import (
    OpenAIVisionInspectionProvider,
    VisionInspectionProvider,
    VisionInspectionProviderError,
    VisionInspectionProviderMalformedJSON,
    VisionInspectionProviderUnavailable,
    create_default_vision_provider,
    active_review_contract,
    inspection_reference_paths,
    review_feedback_contract,
    signed_output_direction,
)
from .identity_metric import create_default_identity_metric_provider
from .human_photorealism import HUMAN_REALISM_REVIEW_DIMENSIONS, normalize_human_realism_issue_code
from .reference_channel_policy import reference_channel_retry_patch
from ...visual_assets.body_silhouette_source_standard import (
    BODY_SILHOUETTE_BLOCKING_ISSUE_EVALUATION_EVIDENCE_CODE,
    BODY_SILHOUETTE_SOURCE_STANDARD_BLOCKING_ISSUE_CODES,
    validate_integrated_whole_person_review_evidence,
)


_WATERMARK_OR_TEXT_ISSUES = {
    "visible_text_artifact",
    "watermark_or_signature",
    "faint_corner_watermark",
    "ai_generated_badge_trace",
    "signature_like_artifact",
    "lower_right_mark_artifact",
    "third_party_aigc_metadata",
    "provider_provenance_mismatch",
}

_AESTHETIC_STABILITY_ISSUES = {
    "weak_aesthetic_finish",
    "generic_stock_photo_finish",
    "flat_low_contrast_finish",
    "overexposed_washout",
    "underexposed_muddy_frame",
    "unbalanced_color_grade",
    "weak_subject_readability",
    "weak_depth_and_material_separation",
    "unstable_composition_balance",
    "overprocessed_hdr_finish",
    "uncanny_micro_detail",
    "low_resolution_output",
}

_BEAUTIFUL_REALISM_ISSUES = {
    "identity_card_missing",
    "identity_card_not_applied",
    "identity_feature_drift",
    "eyebrow_shape_drift",
    "eye_shape_or_spacing_drift",
    "nose_mouth_relationship_drift",
    "jaw_chin_direction_drift",
    "unflattering_feature_degradation",
    "beautiful_realism_balance_failure",
    "realism_made_subject_less_attractive",
    "pretty_but_too_ai_filtered",
    "real_but_unflattering",
    "skin_texture_beauty_balance_failure",
}

_DOC86_PORTRAIT_IDENTITY_ISSUES = {
    "bone_structure_drift",
    "face_shape_drift",
    "cheek_jaw_chin_drift",
    "eye_shape_or_spacing_identity_drift",
    "eyebrow_eye_relationship_drift",
    "nose_mouth_relationship_identity_drift",
    "lip_contour_identity_drift",
    "age_impression_drift",
    "styling_changed_face_geometry",
    "archetype_overrode_reference_identity",
    "same_type_not_same_person",
    "identity_reference_underweighted",
    "identity_metric_below_commercial_target",
    "identity_metric_low",
    "feedback_direction_not_resolved",
    "near_duplicate_risk",
}

_DOC87_REFERENCE_BOUNDARY_ISSUES = {
    "source_lighting_overinherited",
    "source_color_temperature_overinherited",
    "source_scene_overinherited",
    "source_wardrobe_overinherited",
    "source_camera_mood_overinherited",
    "reference_used_as_style_when_identity_only",
    "prompt_style_underweighted",
    "makeup_changed_face_geometry",
    "hair_change_replaced_identity",
    "retry_repaired_artifact_but_changed_identity",
}

_DOC88_REFERENCE_BALANCE_ISSUES = {
    "prompt_mood_regression",
    "prompt_color_tone_regression",
    "approved_style_anchor_ignored",
    "identity_repair_damaged_prompt_direction",
    "overconstrained_identity_prompt",
    "scenario_specific_negative_overfit",
}

_DOC90_ADVANCED_REFERENCE_PRIORITY_ISSUES = {
    "beauty_archetype_overrode_reference",
    "same_type_but_different_person",
    "prompt_face_description_replaced_reference_geometry",
    "generic_sweet_model_replaced_reference",
    "product_silhouette_drift",
    "label_or_pattern_drift",
    "material_structure_drift",
    "generic_product_replacement",
    "scene_identity_drift",
    "background_space_drift",
    "camera_mood_drift",
    "reference_scene_replaced",
}

_PURE_IDENTITY_DRIFT_ISSUES = {
    *_DOC86_PORTRAIT_IDENTITY_ISSUES,
    "identity_drift",
    "identity_feature_drift",
    "eyebrow_shape_drift",
    "eye_shape_or_spacing_drift",
    "nose_mouth_relationship_drift",
    "jaw_chin_direction_drift",
    "beauty_archetype_overrode_reference",
    "same_type_but_different_person",
    "prompt_face_description_replaced_reference_geometry",
    "generic_sweet_model_replaced_reference",
}

_DOC93_REFERENCE_CHANNEL_ISSUES = {
    "source_hair_overinherited",
    "source_makeup_overinherited",
    "source_wardrobe_overinherited",
    "source_lighting_overinherited",
    "source_color_grade_overinherited",
    "source_scene_overinherited",
    "source_camera_overinherited",
    "source_whole_style_overinherited",
    "reference_used_as_style_when_identity_only",
    "prompt_owned_channel_ignored",
    "selected_anchor_overrode_current_prompt",
    "structured_appearance_lock_misapplied",
}

RETRYABLE_ISSUE_CODES = {
    *_AESTHETIC_STABILITY_ISSUES,
    *_BEAUTIFUL_REALISM_ISSUES,
    *_DOC86_PORTRAIT_IDENTITY_ISSUES,
    *_DOC87_REFERENCE_BOUNDARY_ISSUES,
    *_DOC88_REFERENCE_BALANCE_ISSUES,
    *_DOC90_ADVANCED_REFERENCE_PRIORITY_ISSUES,
    *_DOC93_REFERENCE_CHANNEL_ISSUES,
    "visible_text_artifact",
    "watermark_or_signature",
    "faint_corner_watermark",
    "ai_generated_badge_trace",
    "signature_like_artifact",
    "lower_right_mark_artifact",
    "third_party_aigc_metadata",
    "provider_provenance_mismatch",
    "commercial_cleanliness_failure",
    "collage_or_split_panel",
    "identity_drift",
    "hair_or_outfit_drift",
    "camera_distance_drift",
    "lighting_mismatch",
    "unrelated_object",
    "unrelated_product",
    "product_identity_drift",
    *APPAREL_CONSTRUCTION_REVIEW_ISSUES.values(),
    "nonhuman_subject_identity_drift",
    "nonhuman_subject_marking_drift",
    "nonhuman_subject_proportion_drift",
    "nonhuman_reference_used_as_style",
    "product_label_drift",
    "product_label_unreadable",
    "product_logo_or_label_obscured",
    "brand_asset_drift",
    "required_content_missing",
    "deliverable_intent_mismatch",
    "delivery_set_role_mismatch",
    "delivery_evidence_dimension_mismatch",
    "bad_hands_or_body",
    "face_artifact",
    "ai_face_render",
    "plastic_skin",
    "over_smoothed_skin",
    "missing_skin_texture",
    "over_retouching",
    "poreless_beauty_surface",
    "synthetic_fashion_face",
    "weak_photographic_imperfection",
    "synthetic_beauty_filter",
    "doll_like_face",
    "template_smile",
    "over_perfect_symmetry",
    "wax_skin_highlight",
    "uncanny_eye_expression",
    "same_ai_face_repetition",
    "beauty_app_face",
    "idol_photocard_polish",
    "skin_blur_retouching",
    "over_uniform_skin_tone",
    "over_sharp_ai_detail",
    "perfect_smile_repetition",
    "face_slimming_filter",
    "beautified_facial_geometry",
    "generic_ai_beauty_identity",
    "dull_complexion",
    "muddy_skin_tone",
    "underexposed_face",
    "harsh_facial_shadow",
    "overly_matte_documentary_look",
    "tired_expression",
    "unflattering_color_cast",
    "suppressed_fair_complexion",
    "forced_tan_or_bronze_cast",
    "gray_brown_skin_cast",
    "head_body_proportion_distortion",
    "oversized_head",
    "compressed_neck_shoulders",
    "unflattering_face_drift",
    "doll_like_child_face",
    "adultified_child_model",
    "synthetic_child_skin",
    "pageant_polish_child_face",
    "frozen_child_smile",
    "unreal_child_eyes",
    "unreal_child_teeth",
    "child_face_ai_render",
    "same_expression_repetition",
    "same_head_angle_repetition",
    "same_pose_repetition",
    "studio_only_when_lifestyle_requested",
    "role_collapse",
    "flat_catalog_lighting",
    "weak_lifestyle_context",
    "repeated_concept_or_prop",
    "reference_guard_ignored",
    "low_commercial_finish",
    "identity_metric_below_commercial_target",
    "identity_metric_low",
    # Doc143 uses the same generic Human Realism dimensions in a frozen pixel
    # attestation.  They remain capability evidence, never local retry prose.
    *HUMAN_REALISM_REVIEW_DIMENSIONS,
    *BODY_SILHOUETTE_SOURCE_STANDARD_BLOCKING_ISSUE_CODES,
}

# Broad observations describe *where* a direction differs. They do not
# establish an unusable result. A material violation must carry the specific
# evidence code (wrong role, lost identity, missing required copy, etc.).
_DIRECTION_ADVICE = frozenset({
    "composition_mismatch", "prompt_owned_channel_ignored",
    "same_pose_repetition", "same_head_angle_repetition", "same_expression_repetition",
    "repeated_concept_or_prop",
})

# A matter of degree needs a material failure verdict from the pixel reviewer.
# Actual substitutions, broken identity, missing content and certified
# contract violations remain independently actionable, even in a mixed report.
_DEGREE_ISSUES = (_AESTHETIC_STABILITY_ISSUES - {"low_resolution_output"}) | {
    "nonhuman_subject_proportion_drift", "background_space_drift", "camera_mood_drift",
    "beautiful_realism_balance_failure", "realism_made_subject_less_attractive",
    "pretty_but_too_ai_filtered", "real_but_unflattering", "skin_texture_beauty_balance_failure",
    "camera_distance_drift", "hair_or_outfit_drift", "lighting_mismatch",
    "prompt_style_underweighted", "prompt_mood_regression", "prompt_color_tone_regression",
    "flat_catalog_lighting", "weak_lifestyle_context", "low_commercial_finish",
    "weak_photographic_imperfection", "over_perfect_symmetry", "unflattering_color_cast",
    "dull_complexion", "gray_brown_skin_cast", "harsh_facial_shadow",
    "source_lighting_overinherited", "source_color_temperature_overinherited",
    "source_color_grade_overinherited", "source_camera_mood_overinherited",
}


def advisory_review_issue(code: str, verdict: str) -> bool:
    return code in _DIRECTION_ADVICE or (
        verdict in {"pass", "warning"} and code in _DEGREE_ISSUES
    )


FINAL_ISSUE_CODES = {
    "policy_or_safety_block",
    "severe_face_artifact",
    "severe_body_artifact",
}


def confirmed_retry_codes(issues: list[dict[str, Any]], evidence: dict[str, Any]) -> list[str]:
    """Recheck the same output's observations when consuming a persisted retry signal."""
    verdict = str(evidence.get("provider_status") or "").strip().lower()
    missing = evidence.get("required_content")
    has_content_evidence = isinstance(missing, dict) and all(
        isinstance(missing.get(key), str) and missing[key].strip() for key in ("expected_excerpt", "observed")
    )
    return _dedupe(
        issue["code"] for issue in issues
        if isinstance(issue, dict) and issue.get("retryable") is True and isinstance(issue.get("code"), str)
        and not advisory_review_issue(issue["code"], verdict)
        and (issue["code"] != "required_content_missing" or has_content_evidence)
    )

MANUAL_REVIEW_ISSUE_CODES = {
    "file_missing",
    "file_unreadable",
    "vision_provider_unavailable",
    "low_confidence_review",
    "provider_error",
    "provider_malformed_json",
    "face_integrity_unverified",
    "face_reference_comparison_unverified",
    "provider_timeout",
    "metadata_only_non_certifying",
    "hard_semantic_contract_unverified",
    "reference_evidence_unavailable",
    "feedback_or_similarity_not_verifiable",
    "human_naturalness_unverified",
}


def _vision_provider_timeout_seconds(metadata: dict[str, Any]) -> float:
    raw = metadata.get("vision_inspection_timeout_seconds")
    if raw is None and str(metadata.get("professional_anchor_capture_scope") or "") == "character_card_face_identity":
        raw = os.getenv("V3_CHARACTER_CARD_VISION_TIMEOUT_SECONDS")
    if raw is None:
        raw = os.getenv("V3_VISION_INSPECTION_TIMEOUT_SECONDS", "300")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = 300.0
    return max(0.05, min(300.0, value))


class VisionInspectionTimeoutError(TimeoutError):
    """Timeout outcome that records whether its provider worker has stopped."""

    def __init__(
        self,
        message: str,
        *,
        worker_stopped: bool,
        route_receipt: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.worker_stopped = bool(worker_stopped)
        self.vision_route_receipt = dict(route_receipt or {})


def _inspect_with_timeout(
    provider: VisionInspectionProvider,
    resolution: GeneratedOutputResolution,
    *,
    metadata: dict[str, Any],
    timeout_seconds: float,
    provider_request_timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Wait for actual completion; only the provider transport owns its timeout."""
    timeout_seconds = max(0.05, float(timeout_seconds))
    request_timeout_seconds = max(
        0.05,
        min(
            300.0,
            float(provider_request_timeout_seconds)
            if provider_request_timeout_seconds is not None
            else timeout_seconds,
        ),
    )

    _vision_inspection_semaphore.acquire()
    try:
        payload = provider.inspect(
            resolution, metadata={**metadata, "_inner_timeout_seconds": request_timeout_seconds},
        )
        return payload if isinstance(payload, dict) else {}
    except TimeoutError as error:
        raise VisionInspectionTimeoutError(
            str(error) or f"Vision provider timed out after {request_timeout_seconds:.2f} seconds.",
            worker_stopped=True,
            route_receipt=getattr(error, "vision_route_receipt", None),
        ) from error
    finally:
        # Never leave a daemon working after the caller claims completion.
        _vision_inspection_semaphore.release()


def _vision_route_evidence(error: Exception) -> dict[str, Any]:
    receipt = getattr(error, "vision_route_receipt", None)
    return {"vision_route_receipt": dict(receipt)} if isinstance(receipt, dict) and receipt else {}


class VisionOutputInspector:
    """Inspect resolved generated outputs without owning provider execution."""

    max_concurrent_inspections = _VISION_INSPECTION_CONCURRENCY_LIMIT

    def __init__(
        self,
        *,
        vision_provider: VisionInspectionProvider | None = None,
        identity_metric_provider: Any | None = None,
        min_confidence: float = 0.65,
    ) -> None:
        self.vision_provider = vision_provider
        self.identity_metric_provider = identity_metric_provider
        self.min_confidence = max(0.0, min(1.0, min_confidence))

    def inspect(
        self,
        resolution: GeneratedOutputResolution,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> VisualInspectionReport:
        metadata = dict(metadata or {})
        fake_codes = _string_list(metadata.get("post_generation_fake_issue_codes"))
        fake_confidence = _safe_float(metadata.get("post_generation_fake_confidence"), default=0.9)
        if fake_codes:
            return self._fake_report(resolution, fake_codes, fake_confidence, metadata)
        if resolution.status != "ready":
            return self._manual_report(resolution, resolution.status, metadata)
        mode = self._inspection_mode(metadata)
        evidence_gate = _review_evidence_gate(metadata, resolution)
        if evidence_gate is not None:
            reason_code, evidence_extra = evidence_gate
            return self._manual_report(
                resolution,
                reason_code,
                metadata,
                mode=mode,
                evidence_extra=evidence_extra,
            )
        review_contract = active_review_contract(metadata)
        if review_contract["requires_pixel_review"] and mode == "local_image_heuristic":
            # A local check cannot certify semantic fidelity, but it can still
            # detect objective file-level failures such as provenance marks or
            # unreadable pixels.  Keep those bounded retry signals intact.
            local_report = self._local_report(resolution, metadata)
            if local_report.status in {"fail_retryable", "fail_final"}:
                return local_report
            return self._manual_report(
                resolution,
                "hard_semantic_contract_unverified",
                metadata,
                mode=mode,
                evidence_extra={
                    "required_pixel_review": True,
                    "review_contract": review_contract,
                    "local_preflight": local_report.evidence,
                    "not_verifiable": [
                        "hard_identity_or_product_truth",
                        "human_or_anatomy_fidelity",
                        "explicit_text_policy",
                        "multi_output_role_contract",
                    ],
                },
            )
        if review_contract["requires_pixel_review"] and mode not in {"vision_model", "hybrid"}:
            return self._manual_report(
                resolution,
                "hard_semantic_contract_unverified",
                metadata,
                mode=mode,
                evidence_extra={
                    "required_pixel_review": True,
                    "review_contract": review_contract,
                    "not_verifiable": [
                        "hard_identity_or_product_truth",
                        "human_or_anatomy_fidelity",
                        "explicit_text_policy",
                        "multi_output_role_contract",
                    ],
                },
            )
        if mode in {"vision_model", "hybrid"}:
            return self._vision_model_report(resolution, mode=mode, metadata=metadata)
        if mode == "metadata_only":
            return self._metadata_report(resolution, metadata)
        return self._local_report(resolution, metadata)

    def _inspection_mode(self, metadata: dict[str, Any]) -> str:
        raw_mode = str(
            metadata.get("vision_inspection_mode")
            or metadata.get("post_generation_inspection_mode")
            or ""
        ).strip().lower()
        if _truthy(metadata.get("enable_real_vision_inspection")) and not raw_mode:
            raw_mode = "hybrid"
        if raw_mode in {"metadata_only", "local_image_heuristic", "vision_model", "hybrid"}:
            return raw_mode
        provider = self._provider()
        if provider is not None and provider.available(force=False):
            return "hybrid"
        return "local_image_heuristic"

    def _provider(self) -> VisionInspectionProvider | None:
        if self.vision_provider is None:
            self.vision_provider = create_default_vision_provider()
        return self.vision_provider

    def batch_recovery(self, reports: list[VisualInspectionReport]) -> tuple[int, VisionOutputInspector] | None:
        """Before sealing a batch, use a sibling's working route, never its verdict."""
        provider = self.vision_provider
        if not isinstance(provider, OpenAIVisionInspectionProvider) or len(reports) < 2:
            return None
        for index, failed in enumerate(reports):
            if (not failed.job_id or not failed.output_id or failed.verification_state != "verification_failed"
                    or failed.status != "manual_review" or failed.evidence.get("provider_error_class") != "provider_error"
                    or failed.evidence.get("provider_review_attempts") != 1):
                continue
            for peer in reports:
                if (peer.job_id != failed.job_id or peer.project_id != failed.project_id
                        or not peer.output_id or peer.output_id == failed.output_id
                        or peer.verification_state != "verified"
                        or peer.evidence.get("provider_pixel_result_certified") is not True):
                    continue
                route = peer.evidence.get("vision_route_receipt") or {}
                attempts = route.get("model_attempts") or []
                if not attempts or attempts[-1].get("outcome") != "accepted":
                    continue
                candidate = provider.for_batch_recovery(
                    failed.evidence.get("vision_route_receipt") or {}, attempts[-1]["model"])
                if candidate is not None:
                    inspector = copy(self)
                    inspector.vision_provider = candidate
                    return index, inspector
        return None

    def _vision_model_report(
        self,
        resolution: GeneratedOutputResolution,
        *,
        mode: str,
        metadata: dict[str, Any],
    ) -> VisualInspectionReport:
        provider = self._provider()
        if provider is None or not provider.available(force=True):
            return self._manual_report(resolution, "vision_provider_unavailable", metadata, mode=mode)
        timeout_seconds = _vision_provider_timeout_seconds(metadata)
        provider_request_timeout_seconds = timeout_seconds
        provider_attempts = max(1, int(getattr(provider, "max_request_attempts", 1) or 1))
        chain_timeout_seconds = min(300.0 * provider_attempts, timeout_seconds * provider_attempts)
        try:
            # One provider call per inspection. Batch recovery is restricted
            # to confirmed HTTP outages after peer inspections finish.
            payload = _inspect_with_timeout(
                provider,
                resolution,
                metadata=dict(metadata),
                timeout_seconds=chain_timeout_seconds,
                provider_request_timeout_seconds=provider_request_timeout_seconds,
            )
        except TimeoutError as exc:
            return self._manual_report(
                resolution,
                "provider_timeout",
                metadata,
                mode=mode,
                evidence_extra={
                    "provider_error": str(exc)[:240],
                    "provider_review_attempts": 1,
                    "provider_timeout_seconds": chain_timeout_seconds,
                    "provider_request_timeout_seconds": provider_request_timeout_seconds,
                    **_vision_route_evidence(exc),
                    "provider_timeout_recovery_attempted": False,
                    "provider_timeout_recovery_succeeded": False,
                    "provider_worker_stopped": getattr(exc, "worker_stopped", False) is True,
                },
            )
        except VisionInspectionProviderUnavailable as exc:
            return self._manual_report(
                resolution,
                "vision_provider_unavailable",
                metadata,
                mode=mode,
                evidence_extra=_vision_route_evidence(exc),
            )
        except VisionInspectionProviderMalformedJSON as exc:
            return self._manual_report(
                resolution,
                "provider_malformed_json",
                metadata,
                mode=mode,
                evidence_extra={
                    "provider_error": str(exc)[:240],
                    "provider_review_attempts": 1,
                    "provider_error_class": "malformed_json",
                    **_vision_route_evidence(exc),
                    "provider_json_recovery_attempted": False,
                    "provider_json_recovery_succeeded": False,
                },
            )
        except VisionInspectionProviderError as exc:
            return self._manual_report(
                resolution,
                "provider_error",
                metadata,
                mode=mode,
                evidence_extra={
                    "provider_error": str(exc)[:240],
                    "provider_review_attempts": 1,
                    "provider_error_class": "provider_error",
                    **_vision_route_evidence(exc),
                    "provider_json_recovery_attempted": False,
                    "provider_json_recovery_succeeded": False,
                },
            )
        return self._from_provider_payload(
            resolution,
            payload,
            mode=mode,
            provider_name=getattr(provider, "provider_name", "vision_provider"),
            metadata=metadata,
            provider_review_attempts=1,
            vision_route_receipt=(
                payload.get("_vision_route_receipt")
                if isinstance(payload.get("_vision_route_receipt"), dict)
                else None
            ),
        )

    def _from_provider_payload(
        self,
        resolution: GeneratedOutputResolution,
        payload: dict[str, Any],
        *,
        mode: str,
        provider_name: str,
        metadata: dict[str, Any],
        provider_review_attempts: int = 1,
        vision_route_receipt: dict[str, Any] | None = None,
        provider_timeout_recovery_attempted: bool = False,
        provider_timeout_recovery_succeeded: bool = False,
        provider_json_recovery_attempted: bool = False,
        provider_json_recovery_succeeded: bool = False,
    ) -> VisualInspectionReport:
        # A historical provider payload may still carry a detailed Human
        # Realism label. Normalize it before the frozen review contract filters
        # scope, so legacy data remains legible but cannot revive old prompt
        # atoms or a child-specific review path.
        issue_codes = _dedupe(
            normalize_human_realism_issue_code("watermark_or_signature" if code == "visible_watermark" else code)
            for code in _provider_issue_codes(payload)
        )
        review_contract = active_review_contract(metadata)
        # An ungrounded code or a prose warning alone must never spend a retry.
        issue_codes = [code for code in issue_codes if code != "required_content_missing"]
        confidence = _safe_float(payload.get("confidence"), default=0.5)
        content_finding = _required_content_finding(payload, metadata, resolution.output_id)
        distinct_views = {}
        goal = metadata.get("user_input") or metadata.get("original_user_input")
        if (not content_finding and isinstance(goal, str) and confidence >= self.min_confidence
                and payload.get("status") in ("pass", "warning", "fail_retryable")
                and "required_content_missing" in review_contract["issue_codes"]):
            distinct_views = repeated_view_evidence(resolution, goal, signed_output_direction(metadata))
            if distinct_views:
                content_finding = {key: distinct_views[key] for key in ("expected_excerpt", "observed")}
        if content_finding and "required_content_missing" in review_contract["issue_codes"]:
            issue_codes.append("required_content_missing")
        professional_review = review_contract.get("professional_identity_quality")
        body_review = (
            professional_review.get("body_silhouette_review")
            if isinstance(professional_review, dict)
            else None
        )
        integrated_review_evidence: dict[str, Any] = {}
        if isinstance(body_review, dict) and body_review.get("applies"):
            raw_integrated = payload.get("integrated_whole_person_review_evidence")
            evidence_codes = _string_list(payload.get("evidence_codes"))
            if (
                BODY_SILHOUETTE_BLOCKING_ISSUE_EVALUATION_EVIDENCE_CODE
                in evidence_codes
                and validate_integrated_whole_person_review_evidence(raw_integrated)
            ):
                integrated_review_evidence = dict(raw_integrated)
            else:
                issue_codes = _dedupe(
                    [*issue_codes, "body_silhouette_integrated_review_evidence_missing"]
                )
        feedback_evidence, feedback_issue_codes = _feedback_review_evidence(
            payload,
            review_feedback_contract(metadata),
        )
        issue_codes = _dedupe([*issue_codes, *feedback_issue_codes])
        ignored_out_of_scope_issue_codes: list[str] = []
        if review_contract.get("enforced"):
            allowed = set(review_contract.get("issue_codes") or [])
            ignored_out_of_scope_issue_codes = [code for code in issue_codes if code not in allowed]
            issue_codes = [code for code in issue_codes if code in allowed]
        human_attestation, human_attestation_issue_codes = _human_naturalness_attestation(
            payload,
            review_contract,
            observed_issue_codes=issue_codes,
        )
        issue_codes = _dedupe([*issue_codes, *human_attestation_issue_codes])
        face_attestation, reference_comparison, face_integrity_issue_codes = _face_integrity_evidence(
            payload,
            resolution=resolution,
            metadata=metadata,
            review_contract=review_contract,
        )
        issue_codes = _dedupe([*issue_codes, *face_integrity_issue_codes])
        lighting_finding = {}
        lighting_unverified = False
        if "lighting_mismatch" in issue_codes:
            lighting_finding = _grounded_lighting_finding(payload, metadata, resolution.output_id)
            if not lighting_finding:
                lighting_unverified = True
                issue_codes.remove("lighting_mismatch")
                issue_codes.append("review_evidence_lighting_unverified")
        suite_evidence = {}
        comparison = {}
        if "_suite_images" in metadata:
            count = len(metadata["_suite_images"])
            observed = observed_shot(payload.get("observed_shot"))
            comparison = read_comparison(payload, count)
            if observed:
                suite_evidence["observed_shot"] = observed
            if count or metadata.get("_suite_missing"):
                suite_evidence["suite_comparison"] = comparison or {"result": "unverified"}
                issue_codes = [code for code in issue_codes if code != "role_collapse"]
                allowed = not review_contract.get("enforced") or "role_collapse" in review_contract["issue_codes"]
                # A new role label, or a reference similarity alone, proves nothing.
                # Only a concrete failed duty against a real frame merits repair.
                if (comparison.get("result") == "duplicate" and allowed and not metadata.get("_suite_missing")
                        and len(observed) >= 2
                        and confidence >= self.min_confidence):
                    issue_codes = _dedupe([*issue_codes, "role_collapse"])
                elif (not observed or metadata.get("_suite_missing")
                      or comparison.get("result") not in ("fixed", "distinct")):
                    issue_codes = _dedupe([*issue_codes, "suite_comparison_unverified"])
        score_card = _provider_score_card(payload.get("scores"), str(payload.get("status") or ""))
        if review_contract.get("enforced"):
            allowed_dimensions = set(review_contract.get("score_dimensions") or [])
            score_card = {key: value for key, value in score_card.items() if key in allowed_dimensions}
        if "portrait_identity" in set(review_contract.get("active_capability_ids") or []) or not review_contract.get("enforced"):
            identity_metric, identity_fusion = self._identity_metric_fusion(
                resolution,
                metadata=metadata,
                multimodal_score=score_card.get("same_person_readability", score_card.get("identity_consistency")),
            )
        else:
            identity_metric, identity_fusion = {}, {}
        if identity_fusion:
            fused_score = float(identity_fusion["fused_identity_score"])
            score_card["objective_identity_metric"] = float(identity_fusion["objective_metric_score"])
            score_card["identity_metric_geometry"] = float(identity_fusion["geometry_relationship_score"])
            score_card["same_person_readability"] = fused_score
            score_card["identity_consistency"] = fused_score
            if fused_score >= 0.82:
                issue_codes = [code for code in issue_codes if code not in _PURE_IDENTITY_DRIFT_ISSUES]
            elif fused_score < 0.72:
                issue_codes = _dedupe([*issue_codes, "identity_metric_low"])
            elif fused_score < 0.82:
                issue_codes = _dedupe([*issue_codes, "identity_metric_below_commercial_target"])
        if confidence < self.min_confidence:
            issue_codes = _dedupe([*issue_codes, "low_confidence_review"])
            status = "manual_review"
            retryable = False
        elif any(code in MANUAL_REVIEW_ISSUE_CODES for code in issue_codes):
            status = "manual_review"
            retryable = False
        else:
            status = _status_from_issues(issue_codes, str(payload.get("status") or ""))
            if lighting_unverified and status != "fail_final" and not any(
                code in RETRYABLE_ISSUE_CODES or code in FINAL_ISSUE_CODES for code in issue_codes
            ):
                status = "manual_review"
            retryable = status == "fail_retryable"
        preserve_portrait_identity = "portrait_identity" in set(review_contract.get("active_capability_ids") or [])
        # Keep the complete observations for the user. Only confirmed repair
        # reasons can elect this output or enter another generation request.
        repair_codes = [
            code for code in issue_codes
            if retryable and code in RETRYABLE_ISSUE_CODES
            and not advisory_review_issue(code, str(payload.get("status") or "").strip().lower())
        ]
        retry_patch = _merge_retry_patches(
            _retry_patch_for_issues(repair_codes, preserve_portrait_identity=preserve_portrait_identity,
                                    suite_duplicate=comparison.get("result") == "duplicate"),
            payload.get("retry_patch") if retryable and not lighting_unverified else {},
        )
        detected_issues = [_issue_payload(code, confidence, retryable=code in repair_codes) for code in issue_codes]
        for issue in detected_issues:
            if issue["code"] == "role_collapse" and comparison.get("result") == "duplicate":
                issue["message"] = f"与已交付镜头重复。{comparison['shared']}。未实现的变化为{comparison['unmet']}"
            elif issue["code"] == "suite_comparison_unverified":
                issue["message"] = "未能确认与历史镜头的差异，请对照查看。"
        if "required_content_missing" in repair_codes:
            for issue in detected_issues:
                if issue["code"] == "required_content_missing":
                    issue.update(severity="high", message=content_finding["observed"])
        if lighting_finding:
            for issue in detected_issues:
                if issue["code"] == "lighting_mismatch":
                    issue["message"] = f"光线不符（{lighting_finding['region']}）。{lighting_finding['observed']}"
        if not identity_fusion:
            score_card = _provider_score_card(payload.get("scores"), status)
            if review_contract.get("enforced"):
                allowed_dimensions = set(review_contract.get("score_dimensions") or [])
                score_card = {key: value for key, value in score_card.items() if key in allowed_dimensions}
        user_summary = _string_list(payload.get("summary")) or _summary_for_status(status, issue_codes)
        if comparison.get("result") == "duplicate" and "role_collapse" in issue_codes:
            user_summary = [f"{comparison['shared']} / {comparison['unmet']}", *user_summary]
        if lighting_unverified:
            user_summary = [issue["message"] for issue in detected_issues]
        if "required_content_missing" in repair_codes:
            # Do not forward a contradicted claim of full coverage to the user or retry planner.
            if distinct_views:
                user_summary = [issue["message"] for issue in detected_issues if issue["retryable"]]
            user_summary = _dedupe([content_finding["observed"], *user_summary])
        return VisualInspectionReport(
            inspection_id=stable_id("visual_inspection", resolution.job_id, resolution.candidate_id, resolution.output_id, mode, ",".join(issue_codes)),
            project_id=resolution.project_id,
            job_id=resolution.job_id,
            candidate_id=resolution.candidate_id,
            asset_id=resolution.asset_id,
            output_id=resolution.output_id,
            mode=mode,
            status=status,
            verification_state="verified",
            confidence=confidence,
            score_card=score_card,
            detected_issues=detected_issues,
            preserved_elements=_string_list(payload.get("preserved_elements")),
            drift_warnings=_string_list(payload.get("drift_warnings")),
            artifact_warnings=_string_list(payload.get("artifact_warnings")),
            retryable=retryable,
            retry_patch=retry_patch if retryable else {},
            evidence={
                **suite_evidence,
                "resolution_status": resolution.status,
                "file_path": resolution.file_path,
                "provider_name": provider_name,
                "provider_status": payload.get("status"),
                "provider_pixel_result_certified": True,
                "provider_review_attempts": max(1, int(provider_review_attempts)),
                **({"vision_route_receipt": dict(vision_route_receipt)} if vision_route_receipt else {}),
                "provider_json_recovery_attempted": bool(provider_json_recovery_attempted),
                "provider_json_recovery_succeeded": bool(provider_json_recovery_succeeded),
                "provider_timeout_recovery_attempted": bool(provider_timeout_recovery_attempted),
                "provider_timeout_recovery_succeeded": bool(provider_timeout_recovery_succeeded),
                "provider_issue_codes": issue_codes,
                **({"signed_lighting_mismatch": lighting_finding} if lighting_finding else {}),
                **({"required_content": content_finding} if "required_content_missing" in repair_codes else {}),
                **({"distinct_view_evidence": distinct_views} if distinct_views else {}),
                "identity_deltas": _string_list(payload.get("identity_deltas")),
                "identity_metric": identity_metric,
                "identity_review_fusion": identity_fusion,
                "activation_plan_id": review_contract.get("activation_plan_id"),
                "active_capability_ids": review_contract.get("active_capability_ids", []),
                "review_capability_sources": review_contract.get("review_capability_sources", []),
                "ignored_out_of_scope_issue_codes": ignored_out_of_scope_issue_codes,
                "feedback_review": feedback_evidence,
                "human_naturalness_attestation": human_attestation,
                "integrated_whole_person_review_evidence": integrated_review_evidence,
                **(
                    {
                        "face_integrity_attestation": face_attestation,
                        "reference_comparison_certification": reference_comparison,
                    }
                    if face_attestation or reference_comparison
                    else {}
                ),
                **_review_evidence_payload(metadata),
            },
            user_visible_summary=user_summary[:4],
            metadata={"doc": "55", "vision_provider": provider_name, **_public_metadata(metadata)},
        )

    def _identity_metric_fusion(
        self,
        resolution: GeneratedOutputResolution,
        *,
        metadata: dict[str, Any],
        multimodal_score: Any,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        if not resolution.file_path or not _portrait_identity_metric_requested(metadata):
            return None, None
        references = inspection_reference_paths(metadata, identity_only=True)
        if not references:
            return None, None
        if self.identity_metric_provider is None:
            self.identity_metric_provider = create_default_identity_metric_provider()
        result = self.identity_metric_provider.evaluate(resolution.file_path, references)
        payload = result.model_dump(mode="json") if hasattr(result, "model_dump") else dict(result or {})
        objective = _safe_float(payload.get("calibrated_score"), default=None)
        geometry = _safe_float(payload.get("geometry_score"), default=None)
        if objective is None or geometry is None:
            return payload, None
        llm_score = _safe_float(multimodal_score, default=objective)
        metric_confidence = _safe_float(payload.get("metric_confidence"), default=0.0)
        metric_metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        viewpoint_relationship = str(metric_metadata.get("viewpoint_relationship") or "unknown").strip().lower()
        geometry_comparability = str(metric_metadata.get("geometry_comparability") or "").strip().lower()
        body_side_full_geometry_advisory = _body_side_full_identity_geometry_advisory(metadata)
        if body_side_full_geometry_advisory:
            # Body side_full compares a full-body side silhouette against
            # close profile/front face references.  The 2-D facial geometry
            # ratio is therefore a poor hard identity signal even when the
            # objective identity embedding and shared reviewer agree.  Keep
            # the 0.82 commercial identity bar and require the objective
            # metric itself to clear it, but do not let non-comparable
            # close-crop geometry veto a valid full-body side reference.
            weights = (
                {"objective_metric": 0.65, "geometry": 0.0, "multimodal": 0.35}
                if metric_confidence >= 0.7
                else {"objective_metric": 0.45, "geometry": 0.0, "multimodal": 0.55}
            )
        elif viewpoint_relationship == "cross_view" and geometry_comparability == "not_comparable":
            # An extreme profile transition exposes a different subset and
            # projection of 2-D landmarks. Treating that geometry as negative
            # evidence penalizes the requested viewpoint rather than identity.
            # Preserve the 0.82 gate and require agreement between the two
            # pose-robust signals instead of lowering the acceptance standard.
            weights = (
                {"objective_metric": 0.63, "geometry": 0.0, "multimodal": 0.37}
                if metric_confidence >= 0.7
                else {"objective_metric": 0.42, "geometry": 0.0, "multimodal": 0.58}
            )
        elif viewpoint_relationship == "cross_view" and metric_confidence >= 0.7:
            # SFace similarity and the multimodal reviewer remain useful
            # across an intentional viewpoint change.  Raw 2-D landmark
            # ratios do not: perspective changes eye spacing, nose offset and
            # jaw projection even for the same person.  Keep geometry as a
            # small corroborating signal without lowering the 0.82 gate.
            weights = {"objective_metric": 0.60, "geometry": 0.05, "multimodal": 0.35}
        elif viewpoint_relationship == "cross_view":
            weights = {"objective_metric": 0.40, "geometry": 0.05, "multimodal": 0.55}
        elif metric_confidence >= 0.7:
            weights = {"objective_metric": 0.55, "geometry": 0.25, "multimodal": 0.20}
        else:
            weights = {"objective_metric": 0.35, "geometry": 0.20, "multimodal": 0.45}
        fused = (
            objective * weights["objective_metric"]
            + geometry * weights["geometry"]
            + llm_score * weights["multimodal"]
        )
        hard_gate_passed = fused >= 0.82
        if body_side_full_geometry_advisory:
            hard_gate_passed = hard_gate_passed and objective >= 0.82
        fusion = {
            "objective_metric_score": round(objective, 4),
            "multimodal_same_person_score": round(llm_score, 4),
            "geometry_relationship_score": round(geometry, 4),
            "fused_identity_score": round(fused, 4),
            "fusion_confidence": round(max(0.0, min(1.0, (metric_confidence + 0.75) / 2.0)), 4),
            "applied_weights": weights,
            "viewpoint_relationship": viewpoint_relationship,
            "geometry_comparability": geometry_comparability or "unknown",
            "geometry_evidence_mode": (
                "body_full_body_side_geometry_advisory"
                if body_side_full_geometry_advisory
                else
                "cross_view_not_comparable"
                if viewpoint_relationship == "cross_view" and geometry_comparability == "not_comparable"
                else "cross_view_advisory"
                if viewpoint_relationship == "cross_view"
                else "same_view_direct"
                if viewpoint_relationship == "same_view"
                else "unclassified"
            ),
            "hard_gate_passed": hard_gate_passed,
            "reason_codes": [] if hard_gate_passed else [
                "identity_metric_low" if fused < 0.72 else "identity_metric_below_commercial_target"
            ],
        }
        return payload, fusion

    def _metadata_report(
        self,
        resolution: GeneratedOutputResolution,
        metadata: dict[str, Any],
    ) -> VisualInspectionReport:
        """Return structural facts without representing them as visual approval.

        Metadata can prove that a record exists, but cannot prove reference
        fidelity, feedback compliance, or pixel-level quality.  Returning a
        passing review here previously let a delivery look verified even when
        no image inspection route had received the final pixels.
        """
        return self._manual_report(
            resolution,
            "metadata_only_non_certifying",
            metadata,
            mode="metadata_only",
            evidence_extra={
                "provenance": "metadata_only",
                "structural_facts": {
                    "resolution_status": resolution.status,
                    "file_path": resolution.file_path,
                },
                "not_verifiable": [
                    "visual_quality",
                    "reference_fidelity",
                    "near_duplicate_or_role_collapse",
                    "feedback_compliance",
                ],
            },
        )

    def _local_report(
        self,
        resolution: GeneratedOutputResolution,
        metadata: dict[str, Any],
    ) -> VisualInspectionReport:
        warnings = list(resolution.warnings)
        evidence: dict[str, Any] = {
            "resolution_status": resolution.status,
            "width": resolution.width,
            "height": resolution.height,
            "file_path": resolution.file_path,
        }
        if resolution.file_path and not Path(resolution.file_path).exists():
            return self._manual_report(resolution, "file_unreadable", metadata)
        opened_width = resolution.width
        opened_height = resolution.height
        local_image_issue_codes: list[str] = []
        local_image_evidence: dict[str, Any] = {}
        if resolution.file_path:
            try:
                from PIL import Image

                with Image.open(resolution.file_path) as image:
                    opened_width, opened_height = image.size
                    image.verify()
                if _truthy(metadata.get("enable_local_aesthetic_heuristics")):
                    with Image.open(resolution.file_path) as image:
                        local_image_issue_codes, local_image_evidence = _local_image_quality_issue_codes(
                            image,
                            opened_width,
                            opened_height,
                        )
            except Exception:
                return self._manual_report(resolution, "file_unreadable", metadata)
        issue_codes, local_evidence = self._local_file_issue_codes(resolution)
        issue_codes = _dedupe([*issue_codes, *local_image_issue_codes])
        local_evidence = {**local_evidence, **local_image_evidence}
        if issue_codes:
            retry_patch = _retry_patch_for_issues(issue_codes)
            detected_issues = [_issue_payload(code, 0.9) for code in issue_codes]
            return VisualInspectionReport(
                inspection_id=stable_id(
                    "visual_inspection",
                    resolution.job_id,
                    resolution.candidate_id,
                    resolution.output_id,
                    "local",
                    ",".join(issue_codes),
                ),
                project_id=resolution.project_id,
                job_id=resolution.job_id,
                candidate_id=resolution.candidate_id,
                asset_id=resolution.asset_id,
                output_id=resolution.output_id,
                mode="local_image_heuristic",
                status="fail_retryable",
                verification_state="locally_checked",
                confidence=0.9,
                score_card=_score_card("fail_retryable"),
                detected_issues=detected_issues,
                preserved_elements=["generated output file"],
                artifact_warnings=[
                    issue["message"]
                    for issue in detected_issues
                    if issue["code"] in _WATERMARK_OR_TEXT_ISSUES
                ],
                retryable=True,
                retry_patch=retry_patch,
                evidence={**evidence, **local_evidence},
                user_visible_summary=_summary_for_status("fail_retryable", issue_codes),
                metadata={"doc": "55", "warnings": warnings, **_public_metadata(metadata)},
            )
        evidence["width"] = opened_width
        evidence["height"] = opened_height
        score_card = {
            "file_readiness": 1.0,
            "artifact_safety": 0.86,
            "composition": 0.78,
            "commercial_finish": 0.78,
            "overall": 0.82,
        }
        summary = ["V3 checked the generated image file.", "No clear issue needs automatic retry."]
        return VisualInspectionReport(
            inspection_id=stable_id("visual_inspection", resolution.job_id, resolution.candidate_id, resolution.output_id, "local"),
            project_id=resolution.project_id,
            job_id=resolution.job_id,
            candidate_id=resolution.candidate_id,
            asset_id=resolution.asset_id,
            output_id=resolution.output_id,
            mode="local_image_heuristic",
            status="pass" if not warnings else "warning",
            verification_state="locally_checked",
            confidence=0.72,
            score_card=score_card,
            detected_issues=[],
            preserved_elements=["generated output file"],
            artifact_warnings=[],
            retryable=False,
            evidence=evidence,
            user_visible_summary=summary,
            metadata={"doc": "55", "warnings": warnings, **_public_metadata(metadata)},
        )

    def _local_file_issue_codes(
        self,
        resolution: GeneratedOutputResolution,
    ) -> tuple[list[str], dict[str, Any]]:
        if not resolution.file_path:
            return [], {}
        path = Path(resolution.file_path)
        if not path.exists() or not path.is_file():
            return [], {}
        try:
            data = path.read_bytes()
        except OSError:
            return [], {}
        lower = data.lower()
        has_openai_c2pa = b"cabx" in lower and b"openai" in lower and b"c2pa" in lower
        has_aigc_metadata = b'"aigc"' in lower or b"'aigc'" in lower or (b"aigc" in lower and b"tc260pg" in lower)
        expected_openai = _is_openai_gpt_image_output(resolution)
        issue_codes: list[str] = []
        if has_aigc_metadata:
            issue_codes.append("third_party_aigc_metadata")
            issue_codes.append("ai_generated_badge_trace")
        if expected_openai and has_aigc_metadata and not has_openai_c2pa:
            issue_codes.append("provider_provenance_mismatch")
        lower_right_mark, mark_evidence = _lower_right_mark_risk(path)
        if lower_right_mark:
            issue_codes.append("lower_right_mark_artifact")
            issue_codes.append("ai_generated_badge_trace")
        return _dedupe(issue_codes), {
            "provider": resolution.provider,
            "model": resolution.model,
            "expected_openai_gpt_image": expected_openai,
            "has_openai_c2pa_signal": has_openai_c2pa,
            "has_aigc_metadata": has_aigc_metadata,
            **mark_evidence,
        }

    def _fake_report(
        self,
        resolution: GeneratedOutputResolution,
        issue_codes: list[str],
        confidence: float,
        metadata: dict[str, Any],
    ) -> VisualInspectionReport:
        detected_issues = [_issue_payload(code, confidence) for code in issue_codes]
        if confidence < 0.65:
            status = "manual_review"
            retryable = False
            detected_issues.append(_issue_payload("low_confidence_review", confidence, retryable=False))
        elif any(code in MANUAL_REVIEW_ISSUE_CODES for code in issue_codes):
            status = "manual_review"
            retryable = False
        elif any(code in FINAL_ISSUE_CODES for code in issue_codes):
            status = "fail_final"
            retryable = False
        elif any(code in RETRYABLE_ISSUE_CODES for code in issue_codes):
            status = "fail_retryable"
            retryable = True
        else:
            status = "warning"
            retryable = False
        retry_patch = _retry_patch_for_issues(issue_codes) if retryable else {}
        return VisualInspectionReport(
            inspection_id=stable_id("visual_inspection", resolution.job_id, resolution.candidate_id, resolution.output_id, "fake", ",".join(issue_codes)),
            project_id=resolution.project_id,
            job_id=resolution.job_id,
            candidate_id=resolution.candidate_id,
            asset_id=resolution.asset_id,
            output_id=resolution.output_id,
            mode="fake_for_tests",
            status=status,
            verification_state="unverified",
            confidence=confidence,
            score_card=_score_card(status),
            detected_issues=detected_issues,
            artifact_warnings=[
                issue["message"]
                for issue in detected_issues
                if issue["code"] in _WATERMARK_OR_TEXT_ISSUES
            ],
            retryable=retryable,
            retry_patch=retry_patch,
            evidence={"fake_issue_codes": issue_codes, "resolution_status": resolution.status},
            user_visible_summary=_summary_for_status(status, issue_codes),
            metadata={"doc": "55", "fake_for_tests": True, **_public_metadata(metadata)},
        )

    def _manual_report(
        self,
        resolution: GeneratedOutputResolution,
        reason_code: str,
        metadata: dict[str, Any],
        *,
        mode: str = "metadata_only",
        evidence_extra: dict[str, Any] | None = None,
    ) -> VisualInspectionReport:
        dynamic_review_evidence_code = (
            reason_code.startswith("review_evidence_")
            or reason_code.startswith("legacy_reference_")
            or reason_code.startswith("public_review_")
        )
        issue_code = (
            reason_code
            if reason_code in MANUAL_REVIEW_ISSUE_CODES or dynamic_review_evidence_code
            else "file_missing"
        )
        issue_codes = [issue_code]
        # D13: Distinguish verification_state semantics
        # - verification_failed: attempted but failed (timeout, provider error)
        # - verification_skipped: not attempted (skipped, mock generation)
        # - unavailable: provider not available or file issues
        # - unverified: fallback for uncategorized cases
        if issue_code in {"provider_timeout", "provider_error", "provider_malformed_json"}:
            verification_state = "verification_failed"
        elif issue_code in {"hard_semantic_contract_unverified", "metadata_only_non_certifying"}:
            verification_state = "verification_skipped"
        elif issue_code in {"vision_provider_unavailable", "file_missing", "file_unreadable"}:
            verification_state = "unavailable"
        else:
            verification_state = "unverified"
        score_card = _score_card("manual_review")
        identity_metric, identity_fusion = self._identity_metric_fusion(
            resolution,
            metadata=metadata,
            multimodal_score=None,
        )
        if identity_fusion:
            fused_score = float(identity_fusion["fused_identity_score"])
            score_card["objective_identity_metric"] = float(identity_fusion["objective_metric_score"])
            score_card["identity_metric_geometry"] = float(identity_fusion["geometry_relationship_score"])
            score_card["same_person_readability"] = fused_score
            score_card["identity_consistency"] = fused_score
            if fused_score < 0.72:
                issue_codes.append("identity_metric_low")
            elif fused_score < 0.82:
                issue_codes.append("identity_metric_below_commercial_target")
        detected_issues = [_issue_payload(code, 0.4, retryable=False) for code in _dedupe(issue_codes)]
        return VisualInspectionReport(
            inspection_id=stable_id("visual_inspection", resolution.job_id, resolution.candidate_id, resolution.output_id, reason_code),
            project_id=resolution.project_id,
            job_id=resolution.job_id,
            candidate_id=resolution.candidate_id,
            asset_id=resolution.asset_id,
            output_id=resolution.output_id,
            mode=mode,
            status="manual_review",
            verification_state=verification_state,
            confidence=0.35,
            score_card=score_card,
            detected_issues=detected_issues,
            retryable=False,
            evidence={
                "resolution_status": resolution.status,
                "warnings": list(resolution.warnings),
                "identity_metric": identity_metric,
                "identity_review_fusion": identity_fusion,
                **_review_evidence_payload(metadata),
                **dict(evidence_extra or {}),
            },
            user_visible_summary=(
                ["Automatic visual review did not complete; the image was preserved for manual confirmation."]
                if issue_code in {"provider_timeout", "provider_error", "provider_malformed_json"}
                else ["This image needs manual confirmation before automatic retry."]
            ),
            metadata={"doc": "55", **_public_metadata(metadata)},
        )


def _local_image_quality_issue_codes(image: Any, width: int | None, height: int | None) -> tuple[list[str], dict[str, Any]]:
    issue_codes: list[str] = []
    evidence: dict[str, Any] = {
        "opened_width": width,
        "opened_height": height,
        "local_aesthetic_heuristic": "doc77_conservative_file_level",
    }
    if width and height and min(width, height) < 512:
        issue_codes.append("low_resolution_output")
    try:
        from PIL import ImageStat

        sample = image.convert("RGB")
        sample.thumbnail((256, 256))
        gray = sample.convert("L")
        stat = ImageStat.Stat(gray)
        mean_luma = float(stat.mean[0])
        contrast = float(stat.stddev[0])
        histogram = gray.histogram()
        total = float(sum(histogram) or 1.0)
        bright_ratio = sum(histogram[235:]) / total
        dark_ratio = sum(histogram[:25]) / total
        evidence.update(
            {
                "mean_luma": round(mean_luma, 2),
                "contrast_stddev": round(contrast, 2),
                "bright_pixel_ratio": round(bright_ratio, 4),
                "dark_pixel_ratio": round(dark_ratio, 4),
            }
        )
        if mean_luma > 230 and bright_ratio > 0.62 and contrast < 52:
            issue_codes.append("overexposed_washout")
        if mean_luma < 38 and dark_ratio > 0.55 and contrast < 50:
            issue_codes.append("underexposed_muddy_frame")
        if 70 < mean_luma < 210 and contrast < 11:
            issue_codes.append("flat_low_contrast_finish")
    except Exception as exc:  # pragma: no cover - defensive; file readability was already verified.
        evidence["local_quality_heuristic_error"] = str(exc)[:160]
    return _dedupe(issue_codes), evidence


def _required_content_finding(
    payload: dict[str, Any], metadata: dict[str, Any], output_id: str | None,
) -> dict[str, str]:
    """Accept a pixel finding for this output only when grounded in the current user's words."""
    raw = payload.get("required_content")
    goal = metadata.get("user_input") or metadata.get("original_user_input")
    if not output_id or not isinstance(goal, str) or not isinstance(raw, dict) or raw.get("status") != "missing":
        return {}
    direction = signed_output_direction(metadata)
    if direction and direction.get("output_id") != output_id:
        return {}
    fields = {}
    for key, maximum in (("expected_excerpt", 200), ("observed", 190)):
        value = raw.get(key)
        text = " ".join(value.split()) if isinstance(value, str) else ""
        if not text or len(text) > maximum or "\x00" in text:
            return {}
        fields[key] = text
    expected = fields["expected_excerpt"]
    if expected not in " ".join(goal.split()) or not any(char.isalnum() for char in expected):
        return {}
    if fields["observed"].casefold().rstrip(".。") == expected.casefold().rstrip(".。"):
        return {}
    return fields


def _grounded_lighting_finding(
    payload: dict[str, Any], metadata: dict[str, Any], output_id: str | None,
) -> dict[str, str]:
    direction = signed_output_direction(metadata)
    raw = payload.get("lighting_mismatch_evidence")
    if not output_id or direction.get("output_id") != output_id or not isinstance(raw, dict):
        return {}
    fields = {}
    for key, maximum in (("region", 100), ("expected_excerpt", 200), ("observed", 190)):
        value = raw.get(key)
        text = " ".join(value.split()) if isinstance(value, str) else ""
        if not text or len(text) > maximum:
            return {}
        fields[key] = text
    expected = fields["expected_excerpt"]
    if (
        len(expected) < 10
        or expected not in " ".join(direction["prompt"].split())
        or fields["observed"].casefold().strip(".") == expected.casefold().strip(".")
        or fields["region"].casefold() in {"image", "overall", "whole image", "scene", "画面", "整体", "整张图"}
    ):
        return {}
    return fields


def _issue_payload(code: str, confidence: float, retryable: bool | None = None) -> dict[str, Any]:
    is_retryable = code in RETRYABLE_ISSUE_CODES if retryable is None else retryable
    severity = "high" if code in FINAL_ISSUE_CODES else "medium" if is_retryable else "low"
    return {
        "code": code,
        "severity": severity,
        "retryable": is_retryable,
        "confidence": round(max(0.0, min(1.0, confidence)), 3),
        "message": _issue_message(code),
    }


def _issue_message(code: str) -> str:
    messages = {
        "visible_text_artifact": "Possible visible generated text was detected.",
        "watermark_or_signature": "Possible watermark or signature risk was detected.",
        "faint_corner_watermark": "A faint corner watermark or mark may be visible.",
        "ai_generated_badge_trace": "A possible AI-generated badge or label trace was detected.",
        "signature_like_artifact": "A signature-like artifact may be visible.",
        "lower_right_mark_artifact": "A lower-right corner mark may be visible.",
        "third_party_aigc_metadata": "Third-party AIGC provenance metadata was detected in the generated file.",
        "provider_provenance_mismatch": "The generated file provenance does not match the requested image provider.",
        "commercial_cleanliness_failure": "The image may not be clean enough for direct commercial use.",
        "collage_or_split_panel": "The image may look like a collage or split-panel layout.",
        "identity_drift": "The subject may have drifted from the selected reference.",
        "nonhuman_subject_identity_drift": "The referenced individual subject may have drifted.",
        "nonhuman_subject_marking_drift": "The referenced individual markings or pattern may have changed.",
        "nonhuman_subject_proportion_drift": "The referenced individual morphology or proportions may have changed.",
        "nonhuman_reference_used_as_style": "The reference habitat, lighting, or whole-image style may have been copied unexpectedly.",
        "hair_or_outfit_drift": "Hair or outfit direction may have drifted.",
        "composition_mismatch": "Composition may not match the intended direction.",
        "required_content_missing": "The image omits content explicitly required by the user.",
        "lighting_mismatch": "Lighting may not match the intended direction.",
        "review_evidence_lighting_unverified": "光线需人工复核。自动审核未指出与该图签核要求冲突的具体光影。",
        "unrelated_object": "An unrelated object may have appeared.",
        "unrelated_product": "An unrelated subject or object may have appeared.",
        "product_identity_drift": "A referenced subject or object may have drifted.",
        "product_silhouette_drift": "The supplied garment silhouette or proportion may have changed.",
        "product_pattern_registration_drift": "The supplied garment print, pattern placement, or scale may have changed.",
        "product_layer_topology_drift": "The supplied garment layer, mesh, or transparency structure may have changed.",
        "product_construction_detail_drift": "The supplied garment seam, hem, trim, fastening, or construction detail may have changed.",
        "product_material_response_drift": "The supplied garment material weight or surface response may have changed.",
        "product_drape_behavior_drift": "The supplied garment's gravity, fold tension, or drape behaviour may have changed.",
        "delivery_evidence_dimension_mismatch": "This output may not visibly demonstrate the template-owned evidence assigned to it.",
        "product_label_drift": "The visible product label or logo may have changed from the reference.",
        "product_label_unreadable": "The visible product label or logo may be too unclear for a product image.",
        "product_logo_or_label_obscured": "The product label or logo may be covered, cropped, darkened, or hidden.",
        "brand_asset_drift": "A referenced brand or visual asset may have drifted.",
        "deliverable_intent_mismatch": "The generated image may not match its requested delivery intent.",
        "delivery_set_role_mismatch": "The image set may not preserve the requested role differentiation.",
        "camera_distance_drift": "Camera distance may have drifted from the intended direction.",
        "bad_hands_or_body": "Body or hand details may need cleanup.",
        "face_artifact": "Face details may need cleanup.",
        "ai_face_render": "The face may look more generated than photographed.",
        "plastic_skin": "Skin may look too plastic or synthetic.",
        "over_smoothed_skin": "Skin texture may be over-smoothed.",
        "missing_skin_texture": "Natural pores and fine skin detail may be missing.",
        "over_retouching": "The image may look too retouched rather than naturally photographed.",
        "poreless_beauty_surface": "Skin may look too poreless or beauty-filtered.",
        "synthetic_fashion_face": "The face may look like a generic generated fashion portrait.",
        "weak_photographic_imperfection": "The photo may lack natural camera, skin, hair, fabric, or environment detail.",
        "synthetic_beauty_filter": "The face may look like a synthetic beauty filter.",
        "doll_like_face": "The face may look doll-like rather than photographed.",
        "template_smile": "The expression may feel template-like or repeated.",
        "over_perfect_symmetry": "The face may look unnaturally symmetrical.",
        "wax_skin_highlight": "Skin highlights may look waxy or unreal.",
        "uncanny_eye_expression": "The eyes or expression may feel uncanny.",
        "same_ai_face_repetition": "The set may repeat the same AI-beauty face too strongly.",
        "beauty_app_face": "The face may look like a beauty-app filter rather than a camera photo.",
        "idol_photocard_polish": "The portrait may look too much like a perfect photocard still.",
        "skin_blur_retouching": "Skin may look blurred by retouching instead of naturally textured.",
        "over_uniform_skin_tone": "Skin tone may look too uniform to feel photographed.",
        "over_sharp_ai_detail": "Details may look digitally over-sharpened or generated.",
        "perfect_smile_repetition": "The smile may feel too perfect or repeated across the set.",
        "face_slimming_filter": "The face may look reshaped by a beauty or slimming filter.",
        "beautified_facial_geometry": "Facial geometry may look overly beautified rather than naturally photographed.",
        "generic_ai_beauty_identity": "The person may look like a generic AI beauty identity instead of an individual.",
        "dull_complexion": "The complexion may look too dull for a fresh portrait.",
        "muddy_skin_tone": "Skin tone may look muddy or gray rather than clean and healthy.",
        "underexposed_face": "The face may be too dark or under-lit.",
        "harsh_facial_shadow": "Facial shadow may be too harsh or unflattering.",
        "overly_matte_documentary_look": "The portrait may look too matte or plain instead of fresh and flattering.",
        "tired_expression": "The expression may look too tired for the requested portrait.",
        "unflattering_color_cast": "The image may have an unflattering color cast on the skin.",
        "suppressed_fair_complexion": "The portrait may have suppressed the clean fair complexion expected by the brief.",
        "forced_tan_or_bronze_cast": "The skin may have been pushed toward an unrequested tan or bronze cast.",
        "gray_brown_skin_cast": "The skin may have a gray-brown cast instead of clean luminous color.",
        "head_body_proportion_distortion": "Head-to-body proportion may look distorted.",
        "oversized_head": "The head or face scale may look too large for the body.",
        "compressed_neck_shoulders": "The neck or shoulder line may look compressed by the crop.",
        "unflattering_face_drift": "The face may have drifted into a less flattering version of the intended person.",
        "doll_like_child_face": "A child or teen model face may look doll-like rather than photographed.",
        "adultified_child_model": "A child or teen model may look too adult-styled for the requested commercial image.",
        "synthetic_child_skin": "A child or teen model's skin may look synthetic or over-smoothed.",
        "pageant_polish_child_face": "A child or teen model may look overly pageant-polished instead of naturally photographed.",
        "frozen_child_smile": "A child or teen model smile may look frozen or template-like.",
        "unreal_child_eyes": "A child or teen model's eyes may look overly glossy or unreal.",
        "unreal_child_teeth": "A child or teen model's teeth may look unreal.",
        "child_face_ai_render": "A child or teen model face may look generated rather than photographed.",
        "same_expression_repetition": "The set may repeat the same expression too strongly.",
        "same_head_angle_repetition": "The set may repeat the same head angle too strongly.",
        "same_pose_repetition": "The set may repeat the same pose too strongly.",
        "studio_only_when_lifestyle_requested": "A lifestyle or context frame may still look like a studio packshot.",
        "role_collapse": "Different images in the set may be serving the same role.",
        "flat_catalog_lighting": "Lighting may feel too flat for the requested commercial scene.",
        "weak_lifestyle_context": "The image may need a more believable real-use context.",
        "repeated_concept_or_prop": "The set may repeat the same concept or prop too much.",
        "reference_guard_ignored": "The selected reference may not have been followed closely enough.",
        "low_commercial_finish": "The image may need a cleaner and more polished finish.",
        "identity_card_missing": "The project identity card may be missing from the generation guidance.",
        "identity_card_not_applied": "The selected identity card may not have been applied strongly enough.",
        "identity_feature_drift": "Identity-critical facial feature relationships may have drifted.",
        "eyebrow_shape_drift": "Eyebrow shape, thickness, or arc may have drifted into a less flattering design.",
        "eye_shape_or_spacing_drift": "Eye shape, spacing, or eyelid direction may have drifted.",
        "nose_mouth_relationship_drift": "The nose-mouth relationship may have drifted from the intended person.",
        "jaw_chin_direction_drift": "Jaw or chin direction may have drifted from the intended person.",
        "unflattering_feature_degradation": "Facial features may have become less attractive during realism tuning.",
        "beautiful_realism_balance_failure": "The image may not balance beauty and realistic photographed texture well enough.",
        "realism_made_subject_less_attractive": "Realism tuning may have made the face less attractive.",
        "pretty_but_too_ai_filtered": "The face may be pretty but too AI-filtered or poreless.",
        "real_but_unflattering": "The face may look real but not flattering enough for commercial use.",
        "skin_texture_beauty_balance_failure": "Skin texture and beauty may be out of balance.",
        "weak_aesthetic_finish": "The image may need a stronger direct-use visual finish.",
        "generic_stock_photo_finish": "The image may feel too generic rather than intentionally directed.",
        "flat_low_contrast_finish": "The image may look too flat or low-contrast.",
        "overexposed_washout": "The image may be too washed out or overexposed.",
        "underexposed_muddy_frame": "The image may be too dark, muddy, or underexposed.",
        "unbalanced_color_grade": "The image may have an unstable or unbalanced color grade.",
        "weak_subject_readability": "The main subject may not read clearly enough.",
        "weak_depth_and_material_separation": "Depth, texture, or material separation may be too weak.",
        "unstable_composition_balance": "The composition may feel unbalanced or accidental.",
        "overprocessed_hdr_finish": "The image may look overprocessed or HDR-heavy.",
        "uncanny_micro_detail": "Small details may look synthetic or overly generated.",
        "low_resolution_output": "The generated image may be too small for reliable direct use.",
        "file_missing": "Generated image file could not be found.",
        "file_unreadable": "Generated image file could not be read.",
        "vision_provider_unavailable": "Vision inspection provider is unavailable.",
        "provider_timeout": "Automatic visual review timed out; image quality was not judged.",
        "provider_error": "Automatic visual review was unavailable; image quality was not judged.",
        "provider_malformed_json": "Automatic visual review returned an invalid structured response; image quality was not judged.",
        "metadata_only_non_certifying": "Metadata-only review cannot certify visual quality.",
        "hard_semantic_contract_unverified": "This result needs real pixel review before its hard visual requirements can be certified.",
        "feedback_direction_not_resolved": "The image may still follow a direction you marked as unwanted.",
        "near_duplicate_risk": "The result may be too similar to the selected reference image.",
        "feedback_or_similarity_not_verifiable": "The review could not verify feedback compliance or image distinction.",
        "low_confidence_review": "Review confidence is too low for automatic retry.",
        "policy_or_safety_block": "The image may need safety review.",
    }
    return messages.get(code, code.replace("_", " "))


def _retry_patch_for_issues(
    issue_codes: list[str],
    *,
    preserve_portrait_identity: bool = False,
    suite_duplicate: bool = False,
) -> dict[str, Any]:
    prompt_additions: list[str] = []
    negative_additions: list[str] = []
    artifact_repair: list[str] = []
    composition_repair: list[str] = []
    identity_reinforcement: list[str] = []
    product_reinforcement: list[str] = []
    object_removal_instruction: list[str] = []
    for code in issue_codes:
        if code in _WATERMARK_OR_TEXT_ISSUES:
            negative_additions.extend(
                [
                    "visible text",
                    "watermark",
                    "signature",
                    "AI-generated mark",
                    "AIGC metadata mark",
                    "third-party AI badge",
                    "corner text",
                    "lower-right logo",
                    "semi-transparent mark",
                    "random letters",
                    "badge trace",
                ]
            )
            artifact_repair.append(
                "keep the image completely clean with no generated text, corner watermark, signature, badge, AI mark, lower-right logo, third-party AIGC label, or semi-transparent mark"
            )
        elif code == "collage_or_split_panel":
            negative_additions.extend(["collage", "split screen", "multi-panel layout"])
            composition_repair.append("generate one complete single-frame image")
        elif code == "identity_drift":
            identity_reinforcement.append(
                "preserve the exact uploaded portrait identity truth if present: face ratio, eye shape and spacing, eyebrow arc, nose-mouth relationship, jaw/chin direction, natural age impression, body identity direction, and skin-tone direction; use selected generated references only as continuation support when an uploaded truth source exists"
            )
        elif code == "hair_or_outfit_drift":
            identity_reinforcement.append(
                "repair hair or outfit continuity only when that exact channel is assigned by the resolved reference policy or explicitly requested by the user; otherwise follow the current prompt and do not expand portrait identity into wardrobe or hairstyle inheritance"
            )
        elif code == "camera_distance_drift":
            composition_repair.append(
                "restore the current prompt's requested camera distance and framing; inherit camera composition only when the resolved reference policy explicitly assigns that channel to a reference"
            )
        elif code == "reference_guard_ignored":
            identity_reinforcement.append("use uploaded portrait identity truth as the main source when present; do not let the written prompt or a selected generated frame replace the person's facial identity")
            identity_reinforcement.append("selected reference should remain the identity or product truth source instead of being treated as optional decoration")
            product_reinforcement.append("if a product or object reference exists, preserve its exact silhouette, proportions, material, label/logo placement, packaging surface, and visible text shapes from the uploaded product truth source")
            negative_additions.extend(["reference ignored", "changed reference subject", "changed reference object"])
        elif code in _DOC86_PORTRAIT_IDENTITY_ISSUES:
            prompt_additions.extend(
                [
                    "Doc86 same-person repair: regenerate as the same person from the portrait reference, not merely the same beauty type",
                    "preserve underlying bone structure and facial-feature relationships before applying styling",
                    "style changes may affect makeup, wardrobe, hair arrangement, lighting, pose, expression, and scene, but must not reshape face geometry",
                    "reduce generic beauty archetype pressure so target-style, delicate, or premium styling does not redesign the face",
                    "preserve the current prompt's intended color, lighting, scene, composition, and atmosphere while repairing identity",
                ]
            )
            identity_reinforcement.extend(
                [
                    "keep face width/length ratio, cheek volume, jawline slope, chin scale, eye spacing/base eye shape, eyebrow-eye relationship, nose-mouth relationship, lip contour, and age impression from the reference",
                    "same person under changed styling, not a similar-looking new model",
                ]
            )
            negative_additions.extend(
                [
                    "same type but different person",
                    "generic AI beauty replacement",
                    "face slimming",
                    "V-shaped jaw replacement",
                    "eye enlargement",
                    "eye spacing drift",
                    "nose reshaping",
                    "lip reshaping",
                    "jaw or chin remodeling",
                    "age impression drift",
                    "style changed face geometry",
                ]
            )
        elif code in _DOC93_REFERENCE_CHANNEL_ISSUES:
            channel_patch = reference_channel_retry_patch(
                [code],
                preserve_portrait_identity=preserve_portrait_identity,
            )
            prompt_additions.extend(channel_patch["prompt_additions"])
            negative_additions.extend(channel_patch["negative_additions"])
            identity_reinforcement.extend(channel_patch["identity_reinforcement"])
            composition_repair.extend(channel_patch["composition_repair"])
        elif code in _DOC87_REFERENCE_BOUNDARY_ISSUES:
            prompt_additions.extend(
                [
                    "Doc87 reference-boundary repair: preserve the same person's face geometry from the portrait reference, but follow the current prompt for image direction",
                    "use the reference for identity only unless the user explicitly marked it as style guidance",
                    "do not copy source lighting, source color temperature, source scene, source wardrobe, source camera mood, or the original shoot style",
                    "follow the current prompt's lighting, color grade, background, camera angle, mood, wardrobe, and art direction",
                ]
            )
            identity_reinforcement.extend(
                [
                    "preserve the same person's face geometry while changing prompt-owned style channels",
                    "artifact or watermark repair must not replace the face with a cleaner generic beauty face",
                ]
            )
            negative_additions.extend(
                [
                    "copied source lighting",
                    "copied source color temperature",
                    "copied source scene",
                    "copied source camera mood",
                    "copied source wardrobe",
                    "reference used as full style template",
                    "prompt style ignored",
                    "same type but different person after cleanup",
                ]
                )
        elif code in _DOC88_REFERENCE_BALANCE_ISSUES:
            prompt_additions.extend(
                [
                    "Doc88 balance repair: preserve the current prompt's requested mood, color, light, scene, camera, composition, and art direction while keeping uploaded portrait identity recognizable",
                    "use uploaded portrait references as identity truth, not as a whole-photo tone, lighting, or scene template",
                    "use user-approved generated outputs only as positive visual direction anchors when they do not conflict with the current prompt",
                ]
            )
            identity_reinforcement.extend(
                [
                    "same person inside the current prompt's atmosphere",
                    "identity, approved direction, and prompt mood must all survive the retry",
                ]
            )
            negative_additions.extend(
                [
                    "prompt mood regression",
                    "prompt color or lighting regression",
                    "identity repair that damages requested atmosphere",
                    "approved visual direction ignored",
                    "overloaded identity negative prompt",
                    "scenario-specific template face",
                ]
            )
        elif code in _DOC90_ADVANCED_REFERENCE_PRIORITY_ISSUES:
            if code in {
                "beauty_archetype_overrode_reference",
                "same_type_but_different_person",
                "prompt_face_description_replaced_reference_geometry",
                "generic_sweet_model_replaced_reference",
            }:
                prompt_additions.extend(
                    [
                        "Doc90 advanced reference priority repair: use the uploaded or selected person as the exact identity source",
                        "prompt face-archetype words may guide makeup, expression, mood, and styling only; they must not replace facial geometry",
                    ]
                )
                identity_reinforcement.extend(
                    [
                        "preserve face width/length relationship, eye spacing and eye-shape direction, nose-mouth relationship, cheek-jaw-chin direction, age direction, and recognizable same-person impression",
                        "same-person identity beats generic beauty type when the advanced person-preservation control is active",
                    ]
                )
                negative_additions.extend(
                    [
                        "beauty archetype overrode reference identity",
                        "same type but different person",
                        "prompt face description replaced uploaded face geometry",
                        "generic sweet model replacing the reference person",
                    ]
                )
            if code in {
                "product_silhouette_drift",
                "label_or_pattern_drift",
                "material_structure_drift",
                "generic_product_replacement",
            }:
                product_reinforcement.extend(
                    [
                        "Doc90 generic object/product repair: preserve the uploaded object's silhouette, proportions, material direction, pattern family, label area, and distinctive structure",
                        "prompt product-category wording must not replace the referenced object with a generic new item",
                    ]
                )
                negative_additions.extend(["generic product replacement", "changed product silhouette", "changed label or pattern"])
            if code in {"scene_identity_drift", "background_space_drift", "camera_mood_drift", "reference_scene_replaced"}:
                composition_repair.extend(
                    [
                        "Doc90 scene continuity repair: preserve the reference background, broad space, camera mood, and scene continuity",
                        "refine the same world instead of replacing the environment with an unrelated new background",
                    ]
                )
                negative_additions.extend(["reference scene replaced", "background space drift", "camera mood drift"])
        elif code in {"product_identity_drift", "brand_asset_drift"}:
            product_reinforcement.append("preserve the supplied product or brand asset truth source exactly: same instance, shape, colors, material, proportions, surface finish, packaging silhouette, and logo/label placement")
        elif code in set(APPAREL_CONSTRUCTION_REVIEW_ISSUES.values()):
            product_reinforcement.append(
                "repair only the supplied garment construction truth: preserve its silhouette, print placement and scale, layer topology, seam/hem/trim detail, material response, and gravity-consistent drape while allowing only the frozen fact's stated variation boundary"
            )
            negative_additions.extend(
                [
                    "changed garment silhouette",
                    "shifted print placement or scale",
                    "invented or removed mesh layer",
                    "changed garment construction detail",
                    "different fabric weight or surface response",
                ]
            )
        elif code in {"product_label_drift", "product_label_unreadable", "product_logo_or_label_obscured"}:
            product_reinforcement.append(
                "preserve the existing product label/logo exactly from the reference when visible; keep it readable, high-contrast, and unobscured"
            )
            artifact_repair.append("do not rewrite, translate, invent, blur, crop, darken, cover, or replace the visible product label/logo")
            negative_additions.extend(
                [
                    "invented product label",
                    "rewritten logo",
                    "unreadable product label",
                    "covered product logo",
                    "blurred label text",
                    "darkened product label",
                ]
            )
        elif code in {"composition_mismatch", "lighting_mismatch", "low_commercial_finish", "flat_catalog_lighting"}:
            prompt_additions.append("make the image cleaner, more polished, and closer to the project visual direction")
            if code == "flat_catalog_lighting":
                prompt_additions.append("add directional real-world light, material highlight behavior, natural shadow depth, and scene atmosphere")
                negative_additions.extend(["flat catalog lighting", "plain studio-only lighting"])
        elif code in _AESTHETIC_STABILITY_ISSUES:
            prompt_additions.extend(
                [
                    "raise the foundation aesthetic finish with intentional framing, clear subject readability, balanced exposure, stable color grade, natural contrast, and believable depth",
                    "make the result feel like a directed real-camera image rather than a generic stock render or accidental snapshot",
                    "preserve useful material, fabric, hair, surface, and environment readability with a polished photographer-directed finish",
                ]
            )
            composition_repair.extend(
                [
                    "recenter the visual hierarchy around one readable subject and remove accidental empty or cluttered balance",
                    "repair exposure and color so the image is neither washed out, muddy, overly flat, nor strangely color-shifted",
                ]
            )
            artifact_repair.append("repair contrast, color, subject readability, and material separation without a generic render finish")
            negative_additions.extend(
                [
                    "weak aesthetic finish",
                    "generic stock photo finish",
                    "flat low-contrast image",
                    "washed-out exposure",
                    "muddy underexposed frame",
                    "unstable color grade",
                    "unclear subject",
                    "weak depth separation",
                    "accidental composition",
                    "overprocessed " + "HDR finish",
                ]
            )
        elif code in {"weak_lifestyle_context", "studio_only_when_lifestyle_requested"}:
            prompt_additions.append("make the frame feel like a real-use lifestyle or context scene with believable environment depth, surface contact, and natural use cues")
            composition_repair.append("avoid another studio-only packshot when the role asks for lifestyle, context, or scenario coverage")
            negative_additions.extend(["studio-only repetition", "empty product packshot", "weak lifestyle context"])
        elif code == "role_collapse" and suite_duplicate:
            composition_repair.append(
                "Resolve the missed shot with visibly different unlocked camera geometry or action. "
                "Keep explicit locks, identity, wardrobe, setting, light and style. Do not merely reframe."
            )
        elif code in {"role_collapse", "repeated_concept_or_prop"}:
            prompt_additions.append("separate the image roles clearly and use a different scene duty, camera distance, surface, or prop language for this output")
            composition_repair.append("avoid repeating the same concept, prop, crop, or image duty across the whole set")
            negative_additions.extend(["repeated concept", "same prop repeated", "same image role repeated"])
        elif code in {"feedback_direction_not_resolved", "near_duplicate_risk"}:
            prompt_additions.append(
                "resolve the user's rejected visual direction through a visibly different exposure, composition, or scene treatment while preserving only the reference channels explicitly assigned by policy"
            )
            composition_repair.append(
                "do not repeat the selected reference frame's dominant lighting, crop, or composition when the user has rejected that direction"
            )
            negative_additions.extend(["rejected visual direction", "near-duplicate reference composition"])
        elif code in {"unrelated_object", "unrelated_product"}:
            object_removal_instruction.append("remove unrelated objects or props that were not requested")
            negative_additions.extend(["unrelated object", "unrequested prop"])
        elif code in {"bad_hands_or_body", "face_artifact"}:
            artifact_repair.append("prioritize natural anatomy, clean facial structure, and realistic body details")
            negative_additions.extend(["distorted hands", "face artifacts", "warped anatomy"])
        elif code in {
            "suppressed_fair_complexion",
            "forced_tan_or_bronze_cast",
            "gray_brown_skin_cast",
            "complexion_direction_drift",
            "unintended_skin_darkening",
            "unintended_skin_lightening",
            "unflattering_skin_color_cast",
            "age_identity_drift",
            "age_inappropriate_rendering",
            "head_body_proportion_distortion",
            "oversized_head",
            "compressed_neck_shoulders",
            "unflattering_face_drift",
        }:
            prompt_additions.extend(
                [
                    "restore the reference or explicitly requested complexion direction through prompt-consistent exposure and color balance without whitening, forced tanning, or demographic defaults",
                    "restore the requested or referenced age band through age-consistent facial and body relationships without adultification, infantilization, or doll-like morphology",
                    "keep the person attractive and realistic with harmonious natural facial features, awake eyes, relaxed facial muscles, and a flattering real-camera face angle",
                    "preserve natural head-to-body proportion, balanced neck and shoulder line, and flattering upper-body crop",
                ]
            )
            artifact_repair.append(
                "repair complexion toward reference or explicit prompt truth with real texture; avoid whitening masks, forced tanning, bleached beauty filters, or skin smoothing"
            )
            composition_repair.append(
                "repair the close crop so face scale, head-to-body ratio, neck, shoulders, and upper-body proportions look natural and flattering"
            )
            negative_additions.extend(
                [
                    "unintended complexion darkening or lightening",
                    "unrequested tan, bronze, gray, yellow, or green facial cast",
                    "fake whitening mask",
                    "bleached beauty-filter skin",
                    "oversized head",
                    "enlarged face scale",
                    "short compressed neck",
                    "compressed shoulders",
                    "warped upper body",
                    "pinched torso",
                    "bad head-to-body ratio",
                    "awkward shoulder crop",
                    "unflattering face drift",
                ]
            )
        elif code in _BEAUTIFUL_REALISM_ISSUES:
            prompt_additions.extend(
                [
                    "repair with identity-owned attractiveness: preserve the reference person's own facial design while realism remains the rendering method",
                    "preserve same-person facial feature relationships: reference eyebrow base shape and arc, eye shape and spacing, eyelid direction, nose-mouth relationship, jaw/chin direction, cheek volume, face ratio, and neck/shoulder balance",
                    "make realism come from photographed skin texture, soft natural light, hair strands, fabric detail, lens depth, natural facial tension, and small asymmetries",
                    "preserve the reference or explicitly requested complexion direction; do not force demographic lightness, tanning, muddy color, harsh unflattering shadow, or tired documentary ugliness",
                ]
            )
            identity_reinforcement.append(
                "use the selected image or project identity card as the truth source; vary pose, gaze, expression, scene, and camera angle without changing identity-critical face design"
            )
            artifact_repair.extend(
                [
                    "repair facial features before style: eyebrows, eyes, nose-mouth spacing, jaw/chin, cheek volume, and face ratio must remain reference-consistent and recognizable",
                    "if the face is pretty but too filtered, restore subtle pores, eyelid detail, hair flyaways, fabric texture, and real shadow transitions without reshaping the face",
                    "if the face is real but unflattering, recover soft flattering light, relaxed facial muscles, graceful eyebrow design, and a better camera angle while preserving identity",
                ]
            )
            negative_additions.extend(
                [
                    "ugly realism",
                    "realism made face less attractive",
                    "real but ugly face",
                    "harsh documentary ugliness",
                    "bad eyebrow design",
                    "ugly eyebrow shape",
                    "drooping eyebrows",
                    "mismatched brows",
                    "random eyebrow thickness drift",
                    "sleepy dull eyes",
                    "unflattering nose-mouth drift",
                    "jaw or chin direction drift",
                    "facial feature degradation",
                    "pretty but poreless AI filter",
                    "over-smoothed beauty face",
                    "flat facial attractiveness",
                    "dull complexion",
                    "muddy skin tone",
                ]
            )
        elif code in {
            "ai_face_render",
            "plastic_skin",
            "over_smoothed_skin",
            "missing_skin_texture",
            "over_retouching",
            "poreless_beauty_surface",
            "synthetic_fashion_face",
            "weak_photographic_imperfection",
            "synthetic_beauty_filter",
            "doll_like_face",
            "template_smile",
            "over_perfect_symmetry",
            "wax_skin_highlight",
            "uncanny_eye_expression",
            "same_ai_face_repetition",
            "beauty_app_face",
            "idol_photocard_polish",
            "skin_blur_retouching",
            "over_uniform_skin_tone",
            "over_sharp_ai_detail",
            "perfect_smile_repetition",
            "face_slimming_filter",
            "beautified_facial_geometry",
            "generic_ai_beauty_identity",
            "dull_complexion",
            "muddy_skin_tone",
            "underexposed_face",
            "harsh_facial_shadow",
            "overly_matte_documentary_look",
            "tired_expression",
            "unflattering_color_cast",
            "same_expression_repetition",
            "same_head_angle_repetition",
            "same_pose_repetition",
        }:
            prompt_additions.extend(
                [
                    "render the person as a real camera photograph with natural skin texture, subtle pores, and believable expression",
                    "preserve identity while varying expression, gaze, head angle, pose, and camera angle naturally",
                    "add natural camera, skin, hair, fabric, and environment imperfections while keeping a polished professional finish",
                    "reduce beauty-app polish with style-compatible real-camera capture, skin tone variation, eyelid/under-eye detail, loose hair, and candid mouth tension",
                    "preserve individual facial geometry without face-slimming, enlarged beauty eyes, perfect V-shaped chin, or generic AI-beauty proportions",
                    "restore attractive prompt-consistent facial exposure and color balance while preserving the reference or explicitly requested complexion direction and visible skin texture",
                ]
            )
            artifact_repair.append(
                "repair the face away from AI-beauty rendering toward real photographed skin, natural asymmetry, realistic eyes, and non-waxy highlights"
            )
            artifact_repair.append(
                "remove skin-blur retouching and idol photocard polish; keep the person attractive but visibly camera-captured"
            )
            artifact_repair.append(
                "remove beauty-filter facial reshaping; keep natural jaw contour, real eyelid folds, lip texture, and slight facial asymmetry"
            )
            artifact_repair.append(
                "repair facial exposure or color-cast drift within the prompt's intended lighting key while retaining visible skin texture and the reference or explicitly requested complexion direction"
            )
            identity_reinforcement.append(
                "keep broad face shape, age direction, body type, and recognizable identity cues while following the current prompt for hair unless that channel is explicitly locked"
            )
            negative_additions.extend(
                [
                    "plastic skin",
                    "over-smoothed skin",
                    "airbrushed face without texture",
                    "AI beauty filter",
                    "synthetic influencer face",
                    "doll-like face",
                    "porcelain mask skin",
                    "over-perfect facial symmetry",
                    "template smile",
                    "uncanny eyes",
                    "wax-like skin highlights",
                    "same exact AI face repeated",
                    "poreless beauty surface",
                    "over-retouched fashion face",
                    "synthetic fashion face",
                    "same exact expression repeated",
                    "same exact pose repeated",
                    "beauty-app face",
                    "idol photocard polish",
                    "skin-blur retouching",
                    "flawless porcelain mask",
                    "over-uniform skin tone",
                    "over-sharp AI detail",
                    "perfect smile repeated",
                    "face-slimming filter",
                    "beautified facial geometry",
                    "generic AI beauty identity",
                    "enlarged beauty-filter eyes",
                    "perfect V-shaped chin",
                    "liquified face proportions",
                    "dull complexion",
                    "muddy skin tone",
                    "underexposed face",
                    "harsh facial shadow",
                    "overly matte documentary look",
                    "tired expression",
                    "unflattering skin color cast",
                    "skin whitening filter",
                    "beauty-app glow",
                ]
            )
        elif code == "required_content_missing":
            prompt_additions.append("restore the missing content required for this output while preserving the approved elements")
        elif code in {"deliverable_intent_mismatch", "delivery_set_role_mismatch", "delivery_evidence_dimension_mismatch"}:
            prompt_additions.append("preserve this output's requested delivery intent and do not substitute a different image role")
            composition_repair.append("make the assigned evidence visibly distinct across the delivery set without substituting a static role recipe")
            negative_additions.extend(
                [
                    "wrong requested image role",
                    "requested delivery intent ignored",
                    "one role replaced by another",
                    "assigned evidence dimension missing",
                ]
            )
    return {
        "prompt_additions": _dedupe(prompt_additions),
        "negative_additions": _dedupe(negative_additions),
        "artifact_repair": _dedupe(artifact_repair),
        "composition_repair": _dedupe(composition_repair),
        "identity_reinforcement": _dedupe(identity_reinforcement),
        "product_reinforcement": _dedupe(product_reinforcement),
        "object_removal_instruction": _dedupe(object_removal_instruction),
    }


def _score_card(status: str) -> dict[str, float]:
    if status == "fail_retryable":
        return {"artifact_safety": 0.42, "composition": 0.64, "commercial_finish": 0.58, "overall": 0.55}
    if status == "fail_final":
        return {"artifact_safety": 0.2, "composition": 0.4, "commercial_finish": 0.35, "overall": 0.3}
    if status == "manual_review":
        return {"artifact_safety": 0.5, "composition": 0.5, "commercial_finish": 0.5, "overall": 0.5}
    if status == "warning":
        return {"artifact_safety": 0.74, "composition": 0.72, "commercial_finish": 0.7, "overall": 0.72}
    return {"artifact_safety": 0.9, "composition": 0.84, "commercial_finish": 0.84, "overall": 0.86}


def _is_openai_gpt_image_output(resolution: GeneratedOutputResolution) -> bool:
    provider = str(resolution.provider or "").strip().lower()
    model = str(resolution.model or "").strip().lower()
    if provider == "openai_gpt_image":
        return True
    return model in {"gpt-image-2", "gpt-image-1"} or model.startswith("gpt-image-")


def _summary_for_status(status: str, issue_codes: list[str]) -> list[str]:
    if status == "fail_retryable":
        return ["V3 found a fixable visual issue.", "A cleaner retry direction is ready."]
    if status == "fail_final":
        return ["This image is not recommended for direct use.", "The record is kept, but automatic retry is not used."]
    if status == "manual_review":
        return ["This image needs manual confirmation before automatic retry."]
    if status == "warning":
        return ["V3 found a minor risk, but the image can still be reviewed."]
    return ["V3 checked the image.", "No clear visual issue was found."]


def _public_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in metadata.items()
        if key
        in {
            "template_id",
            "scenario_id",
            "project_id",
            "quality_mode",
            "post_generation_fake_issue_codes",
            "post_generation_fake_confidence",
            "vision_inspection_mode",
            "enable_real_vision_inspection",
            "vision_model",
        }
    }


def _reference_evidence_unavailable(metadata: dict[str, Any]) -> bool:
    """Keep reference-truth review non-certifying without its admitted input."""

    if not _truthy(metadata.get("review_reference_evidence_required")):
        return False
    if not _truthy(metadata.get("review_reference_evidence_available")):
        return True
    return not inspection_reference_paths(metadata)


def _review_evidence_gate(
    metadata: dict[str, Any],
    resolution: GeneratedOutputResolution,
) -> tuple[str, dict[str, Any]] | None:
    """Apply Doc260 evidence state after exact plan binding and digest checks."""

    if "public_review_evidence_plan" in metadata:
        return (
            "public_review_evidence_plan_rejected",
            {
                "certification_state": "unverified",
                "not_verifiable": ["review_evidence_plan_authority"],
            },
        )

    raw_plan = metadata.get("review_evidence_plan")
    if raw_plan is not None:
        try:
            plan = ReviewEvidencePlan.model_validate(raw_plan)
        except Exception as exc:
            return (
                "review_evidence_plan_invalid",
                {
                    "certification_state": "unverified",
                    "review_evidence_plan_error": str(exc)[:200],
                },
            )
        if metadata.get("review_evidence_plan_authority") != "exact_review_evidence_resolver":
            return (
                "review_evidence_plan_authority_invalid",
                {
                    "certification_state": "unverified",
                    "not_verifiable": ["review_evidence_plan_authority"],
                },
            )
        if plan.job_id != str(resolution.job_id or "").strip() or plan.output_id != str(resolution.output_id or "").strip():
            return (
                "review_evidence_plan_binding_invalid",
                {
                    "certification_state": "unverified",
                    "not_verifiable": ["review_evidence_plan_binding"],
                },
            )
        if plan.review_plan_digest != review_plan_digest(plan.model_dump(mode="json")):
            return (
                "review_evidence_plan_digest_invalid",
                {
                    "certification_state": "unverified",
                    "not_verifiable": ["review_evidence_plan_integrity"],
                },
            )
        channels = {
            name: channel.model_dump(mode="json")
            for name, channel in plan.channels.items()
        }
        for name, channel in plan.channels.items():
            if (
                channel.applicability == "required"
                and channel.evidence_state in {"unavailable", "invalid"}
            ):
                return (
                    f"review_evidence_{name}_{channel.evidence_state}",
                    {
                        "certification_state": "unverified",
                        "review_evidence_channels": channels,
                        "review_evidence_plan_digest": plan.review_plan_digest,
                        "not_verifiable": [name],
                    },
                )
        return None

    # Legacy booleans cannot reconstruct a typed plan. Preserve the old
    # Doc121 missing-evidence hold for explicit false availability, while
    # treating true/true without exact paths as ambiguous rather than valid.
    if _truthy(metadata.get("review_reference_evidence_required")):
        if not _truthy(metadata.get("review_reference_evidence_available")):
            return (
                "reference_evidence_unavailable",
                {
                    "reference_evidence_required": True,
                    "reference_evidence_available": False,
                    "not_verifiable": ["reference_truth"],
                },
            )
        return (
            "legacy_reference_evidence_ambiguous",
            {
                "certification_state": "unverified",
                "reference_evidence_required": True,
                "reference_evidence_available": True,
                "not_verifiable": ["reference_truth"],
            },
        )
    return None


def _review_evidence_payload(metadata: dict[str, Any]) -> dict[str, Any]:
    raw_plan = metadata.get("review_evidence_plan")
    if not isinstance(raw_plan, dict):
        return {}
    try:
        plan = ReviewEvidencePlan.model_validate(raw_plan)
    except Exception:
        return {}
    return {
        "review_evidence_channels": {
            name: channel.model_dump(mode="json")
            for name, channel in plan.channels.items()
        },
        "review_evidence_plan_digest": plan.review_plan_digest,
    }


def _portrait_identity_metric_requested(metadata: dict[str, Any]) -> bool:
    package = metadata.get("resolved_reference_policy_package")
    if not isinstance(package, dict):
        context = metadata.get("project_context_snapshot")
        package = context.get("resolved_reference_policy_package") if isinstance(context, dict) else {}
    policies = package.get("policies") if isinstance(package, dict) else []
    for policy in policies if isinstance(policies, list) else []:
        if not isinstance(policy, dict):
            continue
        role = str(policy.get("source_role") or "").lower()
        strength = str(policy.get("identity_geometry") or "").lower()
        if strength in {"hard", "medium"} and any(term in role for term in ("portrait", "identity", "face", "person")):
            return True
    for key in ("uploaded_assets", "reference_assets"):
        values = metadata.get(key)
        for item in values if isinstance(values, list) else []:
            if not isinstance(item, dict):
                continue
            text = " ".join(str(item.get(name) or "") for name in ("role", "use_policy", "declared_role")).lower()
            if any(term in text for term in ("portrait", "identity", "face", "person")):
                return True
    return False


def _body_side_full_identity_geometry_advisory(metadata: dict[str, Any]) -> bool:
    """Scope 2-D geometry down to advisory for Body side full-body review only."""

    slot_candidates: list[Any] = [metadata.get("professional_character_card_slot")]
    planning = metadata.get("professional_planning_metadata")
    if isinstance(planning, dict):
        slot_candidates.append(planning.get("slot_key"))
    envelope = metadata.get("capability_execution_envelope")
    if isinstance(envelope, dict):
        plan = envelope.get("activation_plan")
        plan_metadata = plan.get("metadata") if isinstance(plan, dict) else None
        if isinstance(plan_metadata, dict):
            nested = plan_metadata.get("professional_planning_metadata")
            if isinstance(nested, dict):
                slot_candidates.append(nested.get("slot_key"))
    if not any(str(value or "").strip() == "body.side_full" for value in slot_candidates):
        return False
    try:
        contract = active_review_contract(metadata)
    except Exception:
        return False
    professional = contract.get("professional_identity_quality")
    body_review = professional.get("body_silhouette_review") if isinstance(professional, dict) else None
    return bool(isinstance(body_review, dict) and body_review.get("applies"))


def _hard_semantic_pixel_contract_requested(metadata: dict[str, Any]) -> bool:
    envelope = metadata.get("capability_execution_envelope")
    if not isinstance(envelope, dict):
        return False
    ledger = envelope.get("resolved_constraint_ledger")
    return isinstance(ledger, dict) and bool(ledger.get("hard_semantic_contract"))


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def _safe_float(value: Any, default: float) -> float:
    try:
        number = float(value)
        return max(0.0, min(1.0, number)) if math.isfinite(number) else default
    except (TypeError, ValueError, OverflowError):
        return default


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in values if item))


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _feedback_review_evidence(
    payload: dict[str, Any],
    contract: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Translate explicit pixel-review verdicts into bounded shared issues."""
    if not contract.get("applies"):
        return {"applies": False, "status": "not_requested"}, []

    feedback = payload.get("feedback_verdict")
    feedback = dict(feedback) if isinstance(feedback, dict) else {}
    feedback_status = str(feedback.get("status") or "").strip().lower()
    violated_directions = _string_list(feedback.get("violated_directions"))
    similarity = payload.get("similarity_verdict")
    similarity = dict(similarity) if isinstance(similarity, dict) else {}
    similarity_status = str(similarity.get("status") or "").strip().lower()
    compared_output_ids = _string_list(similarity.get("compared_reference_output_ids"))

    issue_codes: list[str] = []
    if feedback_status in {"violation", "violates", "failed", "fail"}:
        issue_codes.append("feedback_direction_not_resolved")
    elif feedback_status not in {"pass", "passes", "resolved", "compliant"}:
        issue_codes.append("feedback_or_similarity_not_verifiable")

    if contract.get("reference_comparison_required"):
        if similarity_status in {"near_duplicate", "duplicate", "too_similar"}:
            issue_codes.append("near_duplicate_risk")
        elif similarity_status not in {"distinct", "different"}:
            issue_codes.append("feedback_or_similarity_not_verifiable")

    return (
        {
            "applies": True,
            "rejected_directions": list(contract.get("rejected_directions") or []),
            "reference_comparison_required": bool(contract.get("reference_comparison_required")),
            "selected_reference_output_ids": list(contract.get("selected_reference_output_ids") or []),
            "feedback_verdict_status": feedback_status or "not_verifiable",
            "violated_directions": violated_directions,
            "similarity_verdict_status": similarity_status or (
                "not_verifiable" if contract.get("reference_comparison_required") else "not_requested"
            ),
            "compared_reference_output_ids": compared_output_ids,
        },
        _dedupe(issue_codes),
    )


def _provider_issue_codes(payload: dict[str, Any]) -> list[str]:
    raw = payload.get("issue_codes") or payload.get("detected_issue_codes") or payload.get("detected_issues")
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        return _dedupe([str(item.get("code") or "").strip() for item in raw])
    return _dedupe(_string_list(raw))


def _human_naturalness_attestation(
    payload: dict[str, Any],
    review_contract: dict[str, Any],
    *,
    observed_issue_codes: list[str],
) -> tuple[dict[str, Any], list[str]]:
    """Validate Doc143's minimal pixel attestation without inventing prose.

    A missing or malformed attestation is a certification failure, not a
    content judgement.  A retry recommendation may only use the five frozen
    generic Human Realism dimensions, which preserves shared retry ownership
    and prevents historical fine-grained keyword catalogues from returning.
    """

    if not review_contract.get("human_naturalness_verdict_required"):
        return {"required": False, "status": "not_required", "issue_codes": []}, []
    raw = payload.get("human_naturalness_verdict")
    if not isinstance(raw, dict):
        return {"required": True, "status": "missing", "issue_codes": []}, ["human_naturalness_unverified"]
    status = str(raw.get("status") or "").strip().lower()
    raw_codes = _dedupe(normalize_human_realism_issue_code(code) for code in _provider_issue_codes(raw))
    allowed = set(HUMAN_REALISM_REVIEW_DIMENSIONS)
    if status not in {"pass", "retry_recommended", "not_verifiable"} or any(code not in allowed for code in raw_codes):
        return {"required": True, "status": "invalid", "issue_codes": raw_codes}, ["human_naturalness_unverified"]
    if status == "pass":
        conflicting = [code for code in observed_issue_codes if code in allowed]
        if raw_codes or conflicting:
            return {
                "required": True,
                "status": "inconsistent",
                "issue_codes": _dedupe([*raw_codes, *conflicting]),
            }, ["human_naturalness_unverified"]
        return {"required": True, "status": "pass", "issue_codes": []}, []
    if status == "retry_recommended":
        if not raw_codes:
            return {"required": True, "status": "invalid", "issue_codes": []}, ["human_naturalness_unverified"]
        return {"required": True, "status": status, "issue_codes": raw_codes}, raw_codes
    return {"required": True, "status": "not_verifiable", "issue_codes": raw_codes}, ["human_naturalness_unverified"]


_DOC276_FACE_ATTESTATION_FIELDS = {
    "schema_version",
    "status",
    "reviewed_project_id",
    "reviewed_job_id",
    "reviewed_output_id",
    "review_evidence_plan_digest",
    "source_binding_digest",
    "reference_evidence_digest",
    "primary_face_scope",
    "issue_codes",
}
_DOC276_REFERENCE_COMPARISON_FIELDS = {
    "schema_version",
    "status",
    "reviewed_project_id",
    "reviewed_job_id",
    "reviewed_output_id",
    "review_evidence_plan_digest",
    "source_binding_digest",
    "reference_evidence_digest",
    "primary_face_scope",
}


def _face_integrity_evidence(
    payload: dict[str, Any],
    *,
    resolution: GeneratedOutputResolution,
    metadata: dict[str, Any],
    review_contract: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """Validate Doc276 provider claims against frozen server review evidence."""

    if metadata.get("doc276_face_integrity_review_required") is not True:
        return {}, {}, []

    expected = _doc276_expected_review_binding(resolution, metadata)
    if expected is None:
        return (
            _doc276_unverified_face_attestation(),
            _doc276_unverified_reference_comparison(),
            ["face_integrity_unverified"],
        )

    if payload.get("face_integrity_attestation") is None and payload.get("reference_comparison_certification") is None:
        return (
            _doc276_unverified_face_attestation(expected),
            {"status": "missing"} if expected["identity_required"] else {"status": "not_required"},
            [
                "face_integrity_unverified",
                *( ["face_reference_comparison_unverified"] if expected["identity_required"] else [] ),
            ],
        )

    face = _doc276_validate_face_attestation(payload.get("face_integrity_attestation"), expected)
    identity_required = bool(expected["identity_required"])
    comparison = _doc276_validate_reference_comparison(
        payload.get("reference_comparison_certification"),
        expected,
        required=identity_required,
    )
    valid_face = face.get("status") in {"pass", "retry_recommended"}
    valid_comparison = comparison.get("status") in {"pass", "not_required"}
    if not valid_face or not valid_comparison:
        # The two claims describe the same frozen review evidence. A malformed
        # peer claim cannot be retained as an independent certification.
        return (
            _doc276_unverified_face_attestation(expected),
            _doc276_unverified_reference_comparison(expected, required=identity_required),
            [
                "face_integrity_unverified",
                *( ["face_reference_comparison_unverified"] if identity_required else [] ),
            ],
        )

    if face["status"] == "retry_recommended":
        face = {
            **face,
            "retry_authority": "shared_brain_authored_bounded_quality_retry",
            "max_retry_attempts": 1,
        }
        return face, comparison, list(face["issue_codes"])
    return face, comparison, []


def _doc276_expected_review_binding(
    resolution: GeneratedOutputResolution,
    metadata: dict[str, Any],
) -> dict[str, Any] | None:
    raw_plan = metadata.get("review_evidence_plan")
    if (
        not isinstance(raw_plan, dict)
        or metadata.get("review_evidence_plan_authority") != "exact_review_evidence_resolver"
    ):
        return None
    try:
        plan = ReviewEvidencePlan.model_validate(raw_plan)
    except Exception:
        return None
    if (
        plan.job_id != str(resolution.job_id or "").strip()
        or plan.output_id != str(resolution.output_id or "").strip()
        or plan.review_plan_digest != review_plan_digest(plan.model_dump(mode="json"))
        or metadata.get("review_evidence_plan_digest") != plan.review_plan_digest
    ):
        return None
    identity = plan.channels["person_identity"]
    identity_required = identity.applicability == "required"
    reference_evidence_digest = stable_id(
        "review_reference_evidence",
        resolution.project_id,
        plan.job_id,
        plan.output_id,
        plan.source_binding_digest,
        ",".join(identity.evidence_ids),
    )
    return {
        "reviewed_project_id": str(resolution.project_id or "").strip(),
        "reviewed_job_id": plan.job_id,
        "reviewed_output_id": plan.output_id,
        "review_evidence_plan_digest": plan.review_plan_digest,
        "source_binding_digest": plan.source_binding_digest,
        "reference_evidence_digest": reference_evidence_digest,
        "identity_required": identity_required,
    }


def _doc276_validate_face_attestation(raw: Any, expected: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != _DOC276_FACE_ATTESTATION_FIELDS:
        return _doc276_unverified_face_attestation(expected)
    if (
        raw.get("schema_version") != "doc276_face_integrity_attestation_v1"
        or raw.get("primary_face_scope") != "visible_primary_face"
        or any(raw.get(key) != expected[key] for key in _doc276_binding_keys())
    ):
        return _doc276_unverified_face_attestation(expected)
    status = str(raw.get("status") or "").strip().lower()
    raw_codes = raw.get("issue_codes")
    if not isinstance(raw_codes, list) or any(not isinstance(code, str) for code in raw_codes):
        return _doc276_unverified_face_attestation(expected)
    issue_codes = _dedupe(normalize_human_realism_issue_code(code) for code in raw_codes)
    if any(code not in HUMAN_REALISM_REVIEW_DIMENSIONS for code in issue_codes):
        return _doc276_unverified_face_attestation(expected)
    if status == "pass" and issue_codes:
        return _doc276_unverified_face_attestation(expected)
    if status == "retry_recommended" and not issue_codes:
        return _doc276_unverified_face_attestation(expected)
    if status not in {"pass", "retry_recommended", "not_verifiable"}:
        return _doc276_unverified_face_attestation(expected)
    return {**raw, "status": status, "issue_codes": issue_codes}


def _doc276_validate_reference_comparison(
    raw: Any,
    expected: dict[str, Any],
    *,
    required: bool,
) -> dict[str, Any]:
    if not required:
        return {"status": "not_required"}
    if not isinstance(raw, dict) or set(raw) != _DOC276_REFERENCE_COMPARISON_FIELDS:
        return _doc276_unverified_reference_comparison(expected, required=True)
    if (
        raw.get("schema_version") != "doc276_reference_comparison_certification_v1"
        or raw.get("status") != "pass"
        or raw.get("primary_face_scope") != "visible_primary_face"
        or any(raw.get(key) != expected[key] for key in _doc276_binding_keys())
    ):
        return _doc276_unverified_reference_comparison(expected, required=True)
    return dict(raw)


def _doc276_unverified_face_attestation(expected: dict[str, Any] | None = None) -> dict[str, Any]:
    result = {"status": "not_verifiable", "primary_face_scope": "visible_primary_face", "issue_codes": []}
    if expected is not None:
        result.update({key: expected[key] for key in _doc276_binding_keys()})
    return result


def _doc276_unverified_reference_comparison(
    expected: dict[str, Any] | None = None,
    *,
    required: bool = True,
) -> dict[str, Any]:
    result = {"status": "not_verifiable" if required else "not_required"}
    if expected is not None:
        result.update({key: expected[key] for key in _doc276_binding_keys()})
    return result


def _doc276_binding_keys() -> tuple[str, ...]:
    return (
        "reviewed_project_id",
        "reviewed_job_id",
        "reviewed_output_id",
        "review_evidence_plan_digest",
        "source_binding_digest",
        "reference_evidence_digest",
    )


def _status_from_issues(issue_codes: list[str], provider_status: str) -> str:
    normalized = provider_status.strip().lower()
    if any(code in FINAL_ISSUE_CODES for code in issue_codes):
        return "fail_final"
    if normalized == "manual_review":
        return normalized
    # Preserve the composition-only advisory contract even for a reviewer
    # that rejects on framing alone. Terminal defects above always prevail.
    if issue_codes and set(issue_codes) == {"composition_mismatch"}:
        return "warning"
    if normalized == "fail_final":
        return "fail_final"
    if any(code in RETRYABLE_ISSUE_CODES and not advisory_review_issue(code, normalized)
           for code in issue_codes):
        return "fail_retryable"
    if "suite_comparison_unverified" in issue_codes or any(advisory_review_issue(code, normalized) for code in issue_codes):
        return "warning"
    if normalized in {"pass", "warning"}:
        return normalized
    if normalized == "fail_retryable" and not issue_codes:
        return "manual_review"
    if issue_codes:
        return "warning"
    return "pass"


def _provider_score_card(scores: Any, status: str) -> dict[str, float]:
    if not isinstance(scores, dict):
        return _score_card(status)
    result = _score_card(status)
    for key, value in scores.items():
        result[str(key)] = _safe_float(value, default=result.get(str(key), 0.5))
    return result


def _merge_retry_patches(*patches: Any) -> dict[str, Any]:
    merged: dict[str, list[str]] = {}
    for patch in patches:
        if not isinstance(patch, dict):
            continue
        for key, value in patch.items():
            values = _string_list(value)
            if values:
                merged.setdefault(str(key), []).extend(values)
    return {key: _dedupe(values) for key, values in merged.items() if _dedupe(values)}


def _lower_right_mark_risk(path: Path) -> tuple[bool, dict[str, Any]]:
    try:
        from PIL import Image, ImageFilter, ImageStat

        with Image.open(path) as image:
            gray = image.convert("L")
            width, height = gray.size
            if width < 180 or height < 180:
                return False, {"lower_right_mark_scan": "skipped_small_image"}
            strip = gray.crop((int(width * 0.72), int(height * 0.86), width, int(height * 0.98)))
            edges = strip.filter(ImageFilter.FIND_EDGES)
            pixel_count = max(1, strip.width * strip.height)
            edge_ratio = _threshold_ratio(edges, 35, pixel_count)
            strong_edge_ratio = _threshold_ratio(edges, 65, pixel_count)
            local_std = float(ImageStat.Stat(strip).stddev[0])
            horizontal_band_ratio = _horizontal_text_band_ratio(edges)
            compact_edge_density = edge_ratio <= 0.22
            risk = _lower_right_mark_decision(
                edge_ratio=edge_ratio,
                strong_edge_ratio=strong_edge_ratio,
                horizontal_band_ratio=horizontal_band_ratio,
                local_std=local_std,
                compact_edge_density=compact_edge_density,
            )
            confidence = "high" if risk else "low"
            return risk, {
                "lower_right_mark_scan": "done",
                "lower_right_edge_ratio": round(edge_ratio, 4),
                "lower_right_strong_edge_ratio": round(strong_edge_ratio, 4),
                "lower_right_horizontal_band_ratio": round(horizontal_band_ratio, 4),
                "lower_right_mark_confidence": confidence,
                "lower_right_mark_evidence_type": "compact_text_or_logo_like" if risk else "ambiguous_texture",
                "lower_right_compact_edge_density": compact_edge_density,
                "lower_right_luma_std": round(local_std, 2),
            }
    except Exception:
        return False, {"lower_right_mark_scan": "unavailable"}


def _lower_right_mark_decision(
    *,
    edge_ratio: float,
    strong_edge_ratio: float,
    horizontal_band_ratio: float,
    local_std: float,
    compact_edge_density: bool,
) -> bool:
    """Return whether lower-right edge evidence merits one bounded retry.

    Most generated badges are compact text or a small logo.  A low-opacity
    source watermark copied by an image model can be slightly weaker than
    conventional text, however, and its fine detail may prevent a horizontal
    text-band signal.  Treat that narrow compact signature as retryable while
    keeping dense scene detail (architecture, foliage, fabric) out of scope.
    """
    if not compact_edge_density or not 8.0 <= local_std <= 48.0:
        return False
    text_like_edge = edge_ratio >= 0.145 and strong_edge_ratio >= 0.12
    band_like_edge = strong_edge_ratio >= 0.095 and horizontal_band_ratio >= 0.17
    compact_mark_score = (strong_edge_ratio * 0.55) + (horizontal_band_ratio * 0.45)
    conventional_mark = (
        edge_ratio >= 0.145
        and strong_edge_ratio >= 0.095
        and (text_like_edge or band_like_edge)
        and (text_like_edge or compact_mark_score >= 0.125)
    )
    # Gate C regression: small, semi-transparent lower-right watermarks copied
    # from otherwise valid product references measured 0.2068 / 0.1050 / 0.02
    # and 0.1676 / 0.0852 / 0.0333 for edge / strong-edge / horizontal-band
    # density.  They are too weak for the conventional text path but are
    # neither sparse background nor dense scene detail.  This remains narrow
    # because a false positive costs one real generation attempt.
    subtle_compact_mark = (
        0.16 <= edge_ratio <= 0.22
        and 0.08 <= strong_edge_ratio < 0.12
        and horizontal_band_ratio <= 0.07
    )
    return conventional_mark or subtle_compact_mark


def _threshold_ratio(image: Any, threshold: int, pixel_count: int) -> float:
    mask = image.point(lambda value: 255 if value > threshold else 0)
    histogram = mask.histogram()
    return float(histogram[255]) / float(pixel_count)


def _horizontal_text_band_ratio(image: Any) -> float:
    width, height = image.size
    if width <= 0 or height <= 0:
        return 0.0
    rows = []
    pixels = image.load()
    for y in range(height):
        active = 0
        for x in range(width):
            if pixels[x, y] > 65:
                active += 1
        ratio = active / float(width)
        if 0.08 <= ratio <= 0.55:
            rows.append(1)
        else:
            rows.append(0)
    if not rows:
        return 0.0
    clustered = 0
    run = 0
    for value in rows:
        if value:
            run += 1
            continue
        if 2 <= run <= 12:
            clustered += run
        run = 0
    if 2 <= run <= 12:
        clustered += run
    return clustered / float(height)
