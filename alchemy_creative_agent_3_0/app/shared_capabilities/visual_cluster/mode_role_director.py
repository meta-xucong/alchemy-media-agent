"""Doc59 mode-aware role director for V3 visual suites."""

from __future__ import annotations

from math import ceil
from typing import Any

from ...creative_core.rules import stable_id
from ...general_canvas import batch_canvases, canvas_for, prompt_canvas
from ...suite_evidence import CONTINUATION_BRIEF
from ...variation_modes import canonical_general_variation_mode
from .contracts import (
    ModeDifferentiationReview,
    ModeExecutionPolicy,
    ModeRoleRecipe,
    RoleSpecificGenerationPlan,
    VariationAxis,
    VariationAvoid,
    VariationExecutionContract,
    VariationExecutionContractResolutionError,
    VariationExecutionOutput,
    VariationKeep,
    VariationPurpose,
    GENERAL_VARIATION_MAX_OUTPUTS,
    resolve_general_format_layout_render_spec,
)


ALLOWED_MODES = {
    "selection_candidates",
    "delivery_suite",
    "creative_exploration",
    "format_layout_adaptation",
}

_NEUTRAL_VARIATION_AXIS_MAP: dict[str, VariationAxis] = {
    "best frame": "presentation",
    "micro crop": "framing",
    "expression": "expression",
    "gaze": "attention",
    "pose": "pose",
    "hand placement": "gesture",
    "crop": "framing",
    "negative space": "layout",
    "camera distance": "framing",
    "subject scale": "scale",
    "cover-safe negative space": "layout",
    "hair or styling detail": "styling",
    "head angle": "viewpoint",
    "body turn": "pose",
    "gaze direction": "attention",
    "shoulder line": "pose",
    "scene depth": "depth",
    "body scale": "scale",
    "environment interaction": "context",
    "scale": "scale",
    "placement": "placement",
    "scene": "context",
    "surface": "material",
    "props": "context",
    "texture": "material",
    "material": "material",
    "detail": "detail",
    "angle": "viewpoint",
    "mood": "mood",
    "palette": "palette",
    "styling": "styling",
    "art direction": "concept",
    "light": "mood",
    "depth": "depth",
    "shape": "composition",
    "vertical crop": "format_vertical",
    "top/bottom space": "layout",
    "square crop": "format_square",
    "balanced subject": "composition",
    "wide crop": "format_horizontal",
    "side negative space": "placement",
    "tight crop": "format_tight",
}

_NEUTRAL_MUST_KEEP_MAP = {
    "same recognizable person direction": "subject_identity",
    "same body identity direction": "subject_identity",
    "prompt-directed hair, wardrobe, and lighting unless those channels are explicitly locked": "user_intent",
    "same product shape, material, color, proportions, and label position": "subject_identity",
    "same product identity": "subject_identity",
    "same lighting language": "style_direction",
    "same core subject direction": "subject_identity",
    "same style language": "style_direction",
    "same lighting and palette family": "style_direction",
}

_NEUTRAL_AVOID_DRIFT_MAP = {
    "do not create a collage": "collage_layout",
    "do not duplicate the exact same still": "duplicate_still",
}

_NEUTRAL_PURPOSE_MAP: dict[str, VariationPurpose] = {
    "candidate_best_frame": "primary_presentation",
    "cover_hero": "primary_presentation",
    "hero_subject": "primary_presentation",
    "candidate_expression_shift": "alternate_view",
    "candidate_pose_shift": "alternate_view",
    "subject_focus": "detail_focus",
    "detail_focus": "detail_focus",
    "detail_or_material_closeup": "detail_focus",
    "candidate_crop_shift": "format_adaptation",
    "alternate_angle": "alternate_view",
    "side_or_three_quarter_angle": "alternate_view",
    "wide_context": "context_expansion",
    "wide_scene_or_context": "context_expansion",
    "context_scene": "context_expansion",
    "concept_clean_bright": "creative_direction",
    "concept_editorial": "creative_direction",
    "concept_cinematic": "creative_direction",
    "concept_minimal_or_graphic": "creative_direction",
    "vertical_cover": "format_adaptation",
    "square_feed": "format_adaptation",
    "horizontal_banner": "format_adaptation",
    "tight_crop_or_detail": "format_adaptation",
    "layout_safe_cover": "format_adaptation",
}

_GENERAL_VARIATION_EXTENSION_AXES = (
    "angle",
    "body turn",
    "gaze direction",
    "scene depth",
    "placement",
    "detail",
    "material",
    "styling",
    "mood",
    "palette",
    "art direction",
    "shape",
    "gesture",
    "negative space",
    "camera distance",
    "subject scale",
)
_CREATIVE_EXPLORATION_EXTENSION_AXES = ("scene", "light", "palette", "art direction", "shape")

# A delivery suite needs at least one semantic lane that can change the shot
# itself.  Detail/framing/scale alone can still produce the same camera setup
# with a tighter crop, which is the regression captured by Doc318.  These are
# neutral General axes; they do not authorize local prompt wording.
_DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES: frozenset[VariationAxis] = frozenset(
    {"viewpoint", "pose", "gesture", "context"}
)


class ModeAwareRoleDirector:
    """Build executable per-image role contracts for the four General modes."""

    def build(
        self,
        *,
        project_id: str | None,
        job_id: str | None,
        user_input: str,
        mode: str | None,
        requested_image_count: int,
        subject_type: str = "generic",
        scenario_id: str | None = None,
        template_id: str | None = None,
        has_identity_anchor: bool = False,
        has_generated_reference_anchor: bool = False,
        completed_role_keys: list[str] | None = None,
        selected_size: str | None = None,
        frozen_contract: VariationExecutionContract | None = None,
        compare_deliveries: bool = False,
    ) -> RoleSpecificGenerationPlan:
        normalized_mode = normalize_mode(mode)
        normalized_subject = _normalize_subject_type(subject_type)
        count = max(1, min(GENERAL_VARIATION_MAX_OUTPUTS, int(requested_image_count or 1)))
        policy = self._policy(normalized_mode, has_identity_anchor=has_identity_anchor)
        completed_keys = list(dict.fromkeys(str(key).strip() for key in completed_role_keys or [] if str(key).strip()))
        continuing = (compare_deliveries and normalized_mode == "delivery_suite" and frozen_contract is None
                      and scenario_id == "general_creative" and template_id == "general_template")
        catalog = self._recipe_dicts(mode=normalized_mode, subject_type=normalized_subject, scenario_id=scenario_id)
        candidate_count = count + len(completed_keys)
        if continuing:
            # Preserve historical variant numbering. Each cycle has one opening
            # role that is no longer available, even under a different subject type.
            candidate_count += ceil(candidate_count / (len(catalog) - 1))
        for key in completed_keys:
            suffix = key.rsplit("_variant_", 1)
            if len(suffix) == 2 and suffix[1].isdigit():
                candidate_count = max(candidate_count, int(suffix[1]) + count)
        raw_recipes = _expanded_recipe_dicts(
            catalog,
            candidate_count,
            preferred_axes=(
                _CREATIVE_EXPLORATION_EXTENSION_AXES if normalized_mode == "creative_exploration"
                else ()
            ),
        )
        completed_key_set = set(completed_keys)
        raw_recipes = [recipe for recipe in raw_recipes if recipe.get("role_key") not in completed_key_set]
        if continuing:
            opener = catalog[0]["role_key"]
            raw_recipes = [r for r in raw_recipes if r["role_key"] != opener
                           and (r.get("metadata") or {}).get("variation_base_role_key") != opener]
        raw_recipes = raw_recipes[:count]
        if continuing:
            # Keep the catalog's stable progress keys and contract signatures.
            # Its stock camera, pose and subject instructions must not compete
            # with the Brain's reading of the actual frames and the user's locks.
            raw_recipes = [
                {
                    "role_key": row["role_key"],
                    "label": f"Continuation {index}",
                    "purpose": "Continue the set",
                    "prompt_pressure": CONTINUATION_BRIEF,
                    "variation_axes": row["variation_axes"],
                    "must_keep_rules": row["must_keep_rules"],
                    "must_not_rules": ["do not duplicate the exact same still"],
                    "review_checks": ["preserve the user request and vary only unlocked features"],
                    "metadata": {k: v for k, v in (row.get("metadata") or {}).items()
                                 if k == "variation_base_role_key"},
                }
                for index, row in enumerate(raw_recipes, 1)
            ]
        bound = ()
        if normalized_mode == "format_layout_adaptation" and scenario_id == "general_creative" and template_id == "general_template":
            if frozen_contract is not None:
                # Reconstruction must not re-interpret a historic request.
                values = [row.format_canvas for row in frozen_contract.outputs]
                if any(values):
                    bound = tuple(canvas_for(value, pixels=True) for value in values)
                    if len(bound) != count or not all(bound):
                        raise ValueError("invalid frozen format canvas sequence")
            elif count == 1:
                target = prompt_canvas(user_input) or canvas_for(selected_size)
                bound = (target,) if target else ()
            else:
                frames = batch_canvases(user_input, count, preferred=selected_size)
                bound = (frames.shared,) * count if frames.shared else frames.ordered
            if bound:
                # Match each explicit frame to its neutral role, including
                # reordered or repeated orientations, before binding the digest.
                roles = {"vertical": "vertical_cover", "square": "square_feed", "horizontal": "horizontal_banner"}
                catalog = {item["role_key"]: item for item in _format_layout_recipes(normalized_subject)}
                choices = {
                    key: iter([
                        row for row in _expanded_recipe_dicts([catalog[key]], count + len(completed_keys), preferred_axes=())
                        if row["role_key"] not in completed_keys
                    ])
                    for key in roles.values()
                }
                raw_recipes = [next(choices[roles[item.orientation]]) for item in bound]
        # Doc128: the General mode director owns only neutral role structure.
        # Historical casebook overlays remain readable in old records but must
        # not add static camera/light/prompt atoms to a new job.
        recipes = [
            self._recipe_model(
                project_id=project_id,
                job_id=job_id,
                mode=normalized_mode,
                subject_type=normalized_subject,
                recipe=recipe,
                index=index,
            )
            for index, recipe in enumerate(raw_recipes, 1)
        ]
        has_route_continuation = bool(continuing or completed_keys or has_generated_reference_anchor)
        if normalized_mode == "delivery_suite" and has_route_continuation and recipes:
            first = recipes[0]
            axes = list(first.variation_axes)
            if not _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(axes):
                for axis in ("viewpoint", "pose"):
                    if axis not in axes and len(axes) < 6:
                        axes.append(axis)
            if _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(axes):
                recipes[0] = first.model_copy(update={"variation_axes": axes})
        prompt_additions = [
            (f"Output {recipe.index}: {recipe.prompt_pressure}" if continuing else
             f"Output {recipe.index} must serve the role '{recipe.label}': {recipe.prompt_pressure}")
            for recipe in recipes
        ]
        negative_additions = _dedupe(
            rule
            for recipe in recipes
            for rule in recipe.negative_pressure
        )
        return RoleSpecificGenerationPlan(
            plan_id=stable_id(
                "role_specific_generation_plan",
                project_id,
                job_id,
                normalized_mode,
                normalized_subject,
                count,
                user_input,
            ),
            project_id=project_id,
            job_id=job_id,
            mode=normalized_mode,
            subject_type=normalized_subject,
            requested_image_count=count,
            policy=policy,
            role_recipes=recipes,
            prompt_additions=prompt_additions,
            negative_additions=negative_additions,
            user_visible_summary=[
                _mode_user_summary(normalized_mode),
                f"{count} output role(s) planned.",
            ],
            metadata={
                "doc": "59",
                "scenario_id": scenario_id,
                "template_id": template_id,
                "has_identity_anchor": has_identity_anchor,
                "has_generated_reference_anchor": has_generated_reference_anchor,
                "completed_role_keys": completed_keys,
                "mode_role_director": True,
                **({"compare_deliveries": True} if continuing else {}),
                **({"format_canvases": [item.target for item in bound]} if bound else {}),
            },
        )

    def build_variation_execution_contract(
        self,
        *,
        role_plan: RoleSpecificGenerationPlan,
        scenario_id: str | None,
        template_id: str | None,
    ) -> VariationExecutionContract | None:
        """Project only neutral variation semantics for a General Brain run.

        The source plan remains useful for local history and compatibility, but
        its role recipe, camera, crop, and prompt fields must not cross the
        Brain boundary.  This projection intentionally runs before later
        compatibility layers add local prompt guidance to the role plan.
        """

        if str(scenario_id or "").strip() != "general_creative":
            return None
        if str(template_id or "").strip() != "general_template":
            return None
        requested_count = max(
            1,
            min(GENERAL_VARIATION_MAX_OUTPUTS, int(role_plan.requested_image_count or 1)),
        )
        # A single row is meaningful only for explicit format execution.  The
        # other General modes remain single-image Core paths and must not gain
        # an unrelated suite contract merely because this bridge can represent
        # one row.
        if (
            requested_count <= 1
            and role_plan.mode != "format_layout_adaptation"
        ) or len(role_plan.role_recipes) < requested_count:
            return None

        canvases = role_plan.metadata.get("format_canvases") or []
        outputs: list[VariationExecutionOutput] = []
        for recipe in role_plan.role_recipes[:requested_count]:
            axes = _neutral_variation_axes(recipe.variation_axes)
            purpose = _variation_purpose(recipe.role_key, recipe.metadata, axes)
            must_keep = _neutral_semantic_rules(recipe.must_keep_rules, mapping=_NEUTRAL_MUST_KEEP_MAP, limit=6)
            avoid_drift = _neutral_semantic_rules(recipe.must_not_rules, mapping=_NEUTRAL_AVOID_DRIFT_MAP, limit=8)
            if not (purpose or axes or must_keep or avoid_drift):
                return None
            outputs.append(
                VariationExecutionOutput(
                    output_index=recipe.index,
                    output_purpose=purpose,
                    format_canvas=canvases[recipe.index - 1] if len(canvases) == requested_count else None,
                    variation_axes=axes,
                    must_keep=must_keep,
                    avoid_drift=avoid_drift,
                )
            )
        outputs = _ensure_delivery_suite_minimum_diversity(
            mode=role_plan.mode,
            outputs=outputs,
            is_continuation=bool(
                role_plan.metadata.get("completed_role_keys")
                or role_plan.metadata.get("has_generated_reference_anchor")
                or role_plan.metadata.get("compare_deliveries")
            ),
        )
        if outputs is None:
            return None
        if role_plan.mode == "delivery_suite" and role_plan.metadata.get("compare_deliveries"):
            # Give every duty a physical alternative when a user locks one axis.
            # Preserve unique signatures and leave previously frozen plans alone.
            signatures = {(row.output_purpose, row.variation_axes) for row in outputs}
            for i, row in enumerate(outputs):
                axes = row.variation_axes
                for axis in ("viewpoint", "pose", "gesture"):
                    if axis in axes or len(axes) >= 6 or (row.output_purpose, (*axes, axis)) in signatures:
                        continue
                    signatures.remove((row.output_purpose, axes))
                    axes = (*axes, axis)
                    signatures.add((row.output_purpose, axes))
                outputs[i] = row.model_copy(update={"variation_axes": axes})
        try:
            contract = VariationExecutionContract(
                contract_version="v3_general_variation_execution_v1",
                mode=role_plan.mode,
                requested_image_count=requested_count,
                preserve_subject=True,
                preserve_style=role_plan.mode != "creative_exploration",
                outputs=outputs,
            )
            return contract.bind_digest()
        except ValueError:
            return None

    def review(
        self,
        *,
        project_id: str | None,
        job_id: str | None,
        role_plan: RoleSpecificGenerationPlan,
        generated_candidates: list[dict[str, Any]] | None = None,
        variation_execution_contract: dict[str, Any] | VariationExecutionContract | None = None,
        variation_execution_contract_binding: dict[str, Any] | None = None,
        validate_rendered_canvas: bool = False,
    ) -> ModeDifferentiationReview:
        candidates = [dict(item) for item in generated_candidates or [] if isinstance(item, dict)]
        issue_codes: list[str] = []
        format_canvas_audit: list[dict[str, Any]] = []
        role_checks = [
            f"{recipe.index}. {recipe.label}: {recipe.purpose}"
            for recipe in role_plan.role_recipes
        ]
        if len(role_plan.role_recipes) < role_plan.requested_image_count:
            issue_codes.append("mode_role_gap")
        if candidates:
            role_keys = [
                _candidate_role_key(candidate)
                for candidate in candidates
            ]
            role_keys = [key for key in role_keys if key]
            if not role_keys:
                issue_codes.append("mode_role_metadata_missing")
            elif len(set(role_keys)) < min(len(role_keys), len(role_plan.role_recipes)):
                issue_codes.append("mode_role_duplication")
            if role_plan.mode == "delivery_suite" and len(set(role_keys)) <= 1 and len(role_keys) > 1:
                issue_codes.append("delivery_suite_role_collapse")
            if role_plan.mode == "format_layout_adaptation":
                expected_layout_roles = {
                    str(recipe.role_key).strip()
                    for recipe in role_plan.role_recipes
                    if str(recipe.role_key).strip()
                }
                if any(key not in expected_layout_roles for key in role_keys):
                    issue_codes.append("format_layout_role_mismatch")
                layouts = [
                    str(candidate.get("requested_image_size") or candidate.get("aspect_ratio") or "").strip()
                    for candidate in candidates
                ]
                if len([item for item in layouts if item]) > 1 and len(set(layouts)) <= 1:
                    issue_codes.append("format_layout_collapse")
                if validate_rendered_canvas:
                    canvas_issues, format_canvas_audit = self._review_rendered_format_canvas(
                        candidates,
                        variation_execution_contract=variation_execution_contract,
                        variation_execution_contract_binding=variation_execution_contract_binding,
                    )
                    issue_codes.extend(canvas_issues)
            if role_plan.mode == "selection_candidates":
                expected_role_keys = {
                    str(recipe.role_key).strip()
                    for recipe in role_plan.role_recipes
                    if str(recipe.role_key).strip()
                }
                # A selection batch must stay inside the near-neighbor role
                # catalog.  The old predicate compared mutually exclusive
                # cardinalities and could never fire, allowing a wide/context
                # or concept role to masquerade as a close candidate.
                if any(key not in expected_role_keys for key in role_keys):
                    issue_codes.append("selection_candidate_distance_risk")
        status = "retry_recommended" if issue_codes else ("pass" if candidates else "planned")
        coverage = "collapsed" if any("collapse" in code or "duplication" in code for code in issue_codes) else (
            "partial" if issue_codes else ("covered" if candidates else "planned")
        )
        retry_patch = self._retry_patch(role_plan, issue_codes)
        return ModeDifferentiationReview(
            review_id=stable_id(
                "mode_differentiation_review",
                project_id,
                job_id,
                role_plan.mode,
                ",".join(issue_codes),
            ),
            project_id=project_id,
            job_id=job_id,
            mode=role_plan.mode,
            status=status,
            role_coverage_status=coverage,
            issue_codes=_dedupe(issue_codes),
            role_checks=role_checks,
            retry_patch=retry_patch,
            user_visible_summary=_review_summary(role_plan.mode, status),
            metadata={
                "doc": "59",
                "candidate_count": len(candidates),
                "role_count": len(role_plan.role_recipes),
                "append_only": True,
                "format_canvas_review": format_canvas_audit,
            },
        )

    @staticmethod
    def _review_rendered_format_canvas(
        candidates: list[dict[str, Any]],
        *,
        variation_execution_contract: dict[str, Any] | VariationExecutionContract | None,
        variation_execution_contract_binding: dict[str, Any] | None,
    ) -> tuple[list[str], list[dict[str, Any]]]:
        """Verify the persisted provider canvas against the same contract row."""

        issue_codes: list[str] = []
        evidence: list[dict[str, Any]] = []
        if variation_execution_contract is None:
            return ["format_layout_contract_invalid"], evidence
        try:
            parsed_contract = (
                variation_execution_contract
                if isinstance(variation_execution_contract, VariationExecutionContract)
                else VariationExecutionContract.model_validate(variation_execution_contract)
            )
            first_target = resolve_general_format_layout_render_spec(
                parsed_contract,
                1,
                contract_binding=variation_execution_contract_binding,
                require_binding=True,
                require_format_mode=True,
            )
        except Exception:
            return ["format_layout_contract_invalid"], evidence
        if first_target is None:
            # A pre-Doc307 format contract has no physical target axes. Keep
            # it readable and do not retrofit a new review failure onto old
            # jobs whose renderer intentionally used one frozen canvas.
            evidence.append(
                {
                    "status": "historical_compatibility",
                    "contract_version": parsed_contract.contract_version,
                    "requested_image_count": parsed_contract.requested_image_count,
                }
            )
            return [], evidence
        if len(candidates) != parsed_contract.requested_image_count:
            issue_codes.append("format_layout_output_count_mismatch")
        seen_indices: set[int] = set()
        for candidate in candidates:
            candidate_issue_codes: list[str] = []
            metadata = candidate.get("metadata") if isinstance(candidate.get("metadata"), dict) else {}
            raw_index = candidate.get("output_index")
            if type(raw_index) is not int:
                raw_index = metadata.get("output_index")
            if type(raw_index) is not int or raw_index < 1:
                candidate_issue_codes.append("format_layout_output_index_missing")
                issue_codes.extend(candidate_issue_codes)
                continue
            if raw_index in seen_indices:
                candidate_issue_codes.append("format_layout_output_index_duplicate")
            seen_indices.add(raw_index)
            try:
                expected = resolve_general_format_layout_render_spec(
                    variation_execution_contract,
                    raw_index,
                    contract_binding=variation_execution_contract_binding,
                    require_binding=True,
                    require_format_mode=True,
                )
            except VariationExecutionContractResolutionError:
                candidate_issue_codes.append("format_layout_contract_invalid")
                issue_codes.extend(candidate_issue_codes)
                continue
            if not expected:
                candidate_issue_codes.append("format_layout_physical_target_missing")
                issue_codes.extend(candidate_issue_codes)
                continue
            raw_audit = candidate.get("general_format_layout")
            if not isinstance(raw_audit, dict):
                raw_audit = metadata.get("general_format_layout")
            if not isinstance(raw_audit, dict):
                candidate_issue_codes.append("format_layout_render_audit_missing")
                issue_codes.extend(candidate_issue_codes)
                continue
            target_ok = (
                str(raw_audit.get("target") or "").strip() == str(expected.get("target") or "").strip()
                and str(raw_audit.get("aspect_ratio") or "").strip()
                == str(expected.get("aspect_ratio") or "").strip()
            )
            if not target_ok:
                candidate_issue_codes.append("format_layout_target_mismatch")

            requested_size = str(
                raw_audit.get("requested_size")
                or candidate.get("requested_image_size")
                or metadata.get("requested_image_size")
                or ""
            ).strip()
            size_source = str(raw_audit.get("size_source") or "").strip()
            expected_size = (
                requested_size
                if size_source == "explicit_provider_option"
                else str(expected.get("size") or raw_audit.get("frozen_job_size") or "").strip()
            )
            declared_size = str(raw_audit.get("size") or "").strip()
            if size_source != "explicit_provider_option" and declared_size != str(expected.get("size") or "").strip():
                candidate_issue_codes.append("format_layout_canvas_metadata_mismatch")
            if size_source != "explicit_provider_option" and requested_size and requested_size != expected_size:
                candidate_issue_codes.append("format_layout_canvas_metadata_mismatch")
            if not expected_size:
                candidate_issue_codes.append("format_layout_canvas_metadata_mismatch")

            raw_width = candidate.get("width")
            raw_height = candidate.get("height")
            if raw_width is None:
                raw_width = metadata.get("width")
            if raw_height is None:
                raw_height = metadata.get("height")
            if type(raw_width) is not int or type(raw_height) is not int or raw_width < 1 or raw_height < 1:
                candidate_issue_codes.append("format_layout_pixel_dimensions_missing")
                actual_dimensions = None
            else:
                actual_dimensions = (raw_width, raw_height)
            if actual_dimensions is not None and expected_size:
                from render_bridge_primary.canvas import Canvas

                # A representative API resolution is not a delivery constraint.
                exact_size = expected.get("pixels") or raw_audit.get("exact_pixels")
                canvas = Canvas.parse(exact_size or expected_size)
                if not canvas or not canvas.matches(*actual_dimensions) or (
                    exact_size and actual_dimensions != (canvas.width, canvas.height)
                ):
                    candidate_issue_codes.append("format_layout_pixel_dimensions_mismatch")
            evidence.append(
                {
                    "output_index": raw_index,
                    "expected": dict(expected),
                    "declared": dict(raw_audit),
                    "expected_size": expected_size,
                    "actual_dimensions": list(actual_dimensions) if actual_dimensions else None,
                    "status": "pass" if not candidate_issue_codes else "review",
                    "issue_codes": list(dict.fromkeys(candidate_issue_codes)),
                }
            )
            issue_codes.extend(candidate_issue_codes)
        return _dedupe(issue_codes), evidence

    def _policy(self, mode: str, *, has_identity_anchor: bool) -> ModeExecutionPolicy:
        data = {
            "selection_candidates": {
                "mode_meaning": "close options for choosing the best frame",
                "visual_distance_budget": "micro",
                "anchor_strength": "strongest_available_anchor",
                "scene_change_allowed": False,
                "role_strategy": "near_neighbor_candidates",
                "role_difference_requirement": "one or two small visible axes per output",
                "review_priority": "same identity or product, not exact cloned stills",
                "user_visible_label": "Close options",
            },
            "delivery_suite": {
                "mode_meaning": "a useful set under one approved direction",
                "visual_distance_budget": "moderate",
                "anchor_strength": "strong",
                "scene_change_allowed": True,
                "role_strategy": "purposeful_delivery_roles",
                "role_difference_requirement": "different shot family or different image duty",
                "review_priority": "role coverage and project consistency",
                "user_visible_label": "Make a set",
            },
            "creative_exploration": {
                "mode_meaning": "several distinct visual directions before locking one",
                "visual_distance_budget": "broad",
                "anchor_strength": "medium_unless_locked",
                "scene_change_allowed": True,
                "role_strategy": "concept_lanes",
                "role_difference_requirement": "different visual concept, scene story, lighting or palette, or visual hierarchy",
                "review_priority": "keep core subject while avoiding near-identical ideas",
                "user_visible_label": "Explore ideas",
            },
            "format_layout_adaptation": {
                "mode_meaning": "same idea adapted to different crops or layouts",
                "visual_distance_budget": "layout_only",
                "anchor_strength": "strongest_available_anchor",
                "scene_change_allowed": False,
                "role_strategy": "format_roles",
                "role_difference_requirement": "aspect ratio, crop, negative space, or placement changes",
                "review_priority": "format fit and identity/style preservation",
                "user_visible_label": "Adapt size/layout",
            },
        }[mode]
        return ModeExecutionPolicy(
            policy_id=stable_id("mode_execution_policy", mode, has_identity_anchor),
            mode=mode,
            user_visible_summary=[_mode_user_summary(mode)],
            metadata={"doc": "59", "has_identity_anchor": has_identity_anchor},
            **data,
        )

    def _recipe_dicts(
        self,
        *,
        mode: str,
        subject_type: str,
        scenario_id: str | None,
    ) -> list[dict[str, Any]]:
        if mode == "selection_candidates":
            return _selection_candidate_recipes(subject_type)
        if mode == "creative_exploration":
            return _creative_exploration_recipes(subject_type)
        if mode == "format_layout_adaptation":
            return _format_layout_recipes(subject_type)
        if subject_type == "product":
            return _product_delivery_recipes()
        if subject_type == "character":
            return _human_delivery_recipes()
        return _generic_delivery_recipes()

    def _recipe_model(
        self,
        *,
        project_id: str | None,
        job_id: str | None,
        mode: str,
        subject_type: str,
        recipe: dict[str, Any],
        index: int,
    ) -> ModeRoleRecipe:
        role_key = str(recipe["role_key"])
        recipe_metadata = dict(recipe.get("metadata") or {})
        return ModeRoleRecipe(
            role_id=stable_id("mode_role_recipe", project_id, job_id, mode, index, role_key),
            index=index,
            role_key=role_key,
            label=str(recipe["label"]),
            purpose=str(recipe["purpose"]),
            shot_family=str(recipe.get("shot_family") or ""),
            camera_distance=str(recipe.get("camera_distance") or ""),
            angle_rule=str(recipe.get("angle_rule") or ""),
            crop_rule=str(recipe.get("crop_rule") or ""),
            scene_rule=str(recipe.get("scene_rule") or ""),
            variation_axes=_string_list(recipe.get("variation_axes")),
            must_keep_rules=_string_list(recipe.get("must_keep_rules")),
            must_not_rules=_string_list(recipe.get("must_not_rules")),
            prompt_pressure=str(recipe.get("prompt_pressure") or ""),
            negative_pressure=_string_list(recipe.get("negative_pressure")),
            review_checks=_string_list(recipe.get("review_checks")),
            user_visible_summary=_string_list(recipe.get("user_visible_summary")),
            metadata={
                **recipe_metadata,
                "doc": str(recipe_metadata.get("doc") or recipe.get("doc") or "59"),
                "subject_type": subject_type,
                "mode": mode,
            },
        )

    def _retry_patch(self, role_plan: RoleSpecificGenerationPlan, issue_codes: list[str]) -> dict[str, Any]:
        if not issue_codes:
            return {}
        return {
            "prompt_additions": [
                "generate each output with its own role-specific camera distance, crop, angle, scene duty, or layout duty",
                *role_plan.prompt_additions[:4],
            ],
            "negative_additions": _dedupe(
                [
                    "same crop and camera distance for every output",
                    "duplicated pose across the whole batch",
                    "same image duty repeated for all outputs",
                    *role_plan.negative_additions[:6],
                ]
            ),
            "reason_codes": _dedupe(issue_codes),
        }


def _variation_purpose(
    role_key: str,
    metadata: dict[str, Any] | None,
    axes: list[VariationAxis],
) -> VariationPurpose:
    purpose = _NEUTRAL_PURPOSE_MAP.get(role_key)
    if purpose is None and isinstance(metadata, dict):
        purpose = _NEUTRAL_PURPOSE_MAP.get(str(metadata.get("variation_base_role_key") or ""))
    if purpose is None:
        purpose = "format_adaptation" if "layout" in axes else "alternate_view"
    return purpose


def _variation_signature(recipe: dict[str, Any]) -> tuple[VariationPurpose, tuple[VariationAxis, ...]]:
    axes = _neutral_variation_axes(recipe.get("variation_axes"))
    return _variation_purpose(
        str(recipe.get("role_key") or ""),
        recipe.get("metadata") if isinstance(recipe.get("metadata"), dict) else None,
        axes,
    ), tuple(axes)


def _ensure_delivery_suite_minimum_diversity(
    *,
    mode: str,
    outputs: list[VariationExecutionOutput],
    is_continuation: bool = False,
) -> list[VariationExecutionOutput] | None:
    """Keep the old suite minimum while preserving the Brain-owned prompt path.

    This is intentionally a contract normalization, not a renderer patch.  A
    role catalog may describe a close/detail duty first, but a delivery suite
    with multiple outputs still needs one non-primary shot lane that can change
    viewpoint, pose, gesture, or context.  Historical records are unaffected
    because this only runs while building a new frozen contract.
    """

    if mode != "delivery_suite" or len(outputs) < 2:
        return outputs
    normalized = list(outputs)
    if is_continuation and not _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(normalized[0].variation_axes):
        axes = list(normalized[0].variation_axes)
        for axis in ("viewpoint", "pose"):
            if axis not in axes and len(axes) < 6:
                axes.append(axis)
        if not _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(axes):
            return None
        normalized[0] = normalized[0].model_copy(update={"variation_axes": tuple(axes)})
    if any(
        _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(output.variation_axes)
        for output in normalized[1:]
    ):
        return normalized

    target_index = 1
    target = normalized[target_index]
    axes = list(target.variation_axes)
    for axis in ("viewpoint", "pose"):
        if axis not in axes and len(axes) < 6:
            axes.append(axis)
    if not _DELIVERY_SUITE_MINIMUM_DIVERSITY_AXES.intersection(axes):
        # Do not silently produce a weak suite if a future role catalog fills
        # all six slots with detail/layout semantics.
        return None
    normalized[target_index] = target.model_copy(update={"variation_axes": tuple(axes)})
    return normalized


def _expanded_recipe_dicts(
    recipes: list[dict[str, Any]],
    requested_count: int,
    *,
    preferred_axes: tuple[str, ...],
) -> list[dict[str, Any]]:
    """Extend the neutral role catalog without adding scenario-specific rules.

    The historical catalog has four canonical duties.  Larger batches keep
    those duties as a repeating base while adding only orthogonal neutral
    variation axes, so the Brain still owns the actual camera, pose, scene,
    and rendering decisions.
    """

    if requested_count <= 0 or not recipes:
        return []
    base = [dict(recipe) for recipe in recipes]
    expanded = [dict(recipe) for recipe in base[:requested_count]]
    if len(expanded) >= requested_count:
        return expanded
    extension_axes = tuple(dict.fromkeys((*preferred_axes, *_GENERAL_VARIATION_EXTENSION_AXES)))
    extension_pairs = [
        (first_axis, second_axis)
        for first_axis in extension_axes
        for second_axis in (None, *extension_axes)
    ]
    if preferred_axes:
        extension_pairs.sort(key=lambda pair: pair[0] not in preferred_axes or pair[1] not in (None, *preferred_axes))
    signatures = {_variation_signature(recipe) for recipe in expanded}
    for index in range(len(expanded) + 1, requested_count + 1):
        source = dict(base[(index - 1) % len(base)])
        source_role_key = str(source.get("role_key") or "variation")
        base_axes = _string_list(source.get("variation_axes"))
        chosen: dict[str, Any] | None = None
        for first_axis, second_axis in extension_pairs:
            additions = [first_axis] if second_axis is None else [first_axis, second_axis]
            candidate = dict(source)
            candidate["role_key"] = f"{source_role_key}_variant_{index}"
            candidate["label"] = f"{source.get('label') or 'Image'} variation {index}"
            # Put the new neutral axes first.  Some canonical recipes
            # already occupy the six-axis contract limit, so appending
            # extensions would be truncated during normalization and
            # could leave batches above four outputs without distinct
            # frozen variation signatures.
            candidate["variation_axes"] = list(dict.fromkeys([*additions, *base_axes]))
            candidate["metadata"] = {
                **(dict(source.get("metadata") or {})),
                "variation_base_role_key": source_role_key,
            }
            signature = _variation_signature(candidate)
            if signature not in signatures and signature[1]:
                chosen = candidate
                signatures.add(signature)
                break
        if chosen is None:
            raise ValueError("general variation role catalog cannot cover requested image count")
        expanded.append(chosen)
    return expanded


def normalize_mode(mode: str | None) -> str:
    value = canonical_general_variation_mode(mode, allow_auto=False)
    return value if value in ALLOWED_MODES else "delivery_suite"


def _normalize_subject_type(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if text in {"character", "human", "person", "portrait"}:
        return "character"
    if text in {"product", "object", "sku"}:
        return "product"
    return "generic"


def _base_keep(subject_type: str) -> list[str]:
    if subject_type == "character":
        return [
            "same recognizable person direction",
            "same body identity direction",
            "prompt-directed hair, wardrobe, and lighting unless those channels are explicitly locked",
        ]
    if subject_type == "product":
        return [
            "same product shape, material, color, proportions, and label position",
            "same product identity",
            "same lighting language",
        ]
    return ["same core subject direction", "same style language", "same lighting and palette family"]


def _common_negative() -> list[str]:
    return [
        "collage",
        "split screen",
        "visible text",
        "watermark",
        "signature",
        "same exact still repeated",
    ]


def _selection_candidate_recipes(subject_type: str) -> list[dict[str, Any]]:
    keep = _base_keep(subject_type)
    return [
        _recipe("candidate_best_frame", "Best frame", "Closest approved direction", "same shot family", "same or very close", "front or slight angle", "minor framing shift", "same scene", ["best frame", "micro crop"], keep, "Stay very close to the approved direction; vary only one small presentation detail."),
        _recipe("candidate_expression_shift", "Expression option", "Compare expression or gaze", "same shot family", "same", "same camera angle", "same crop family", "same scene", ["expression", "gaze"], keep, "Keep everything comparable; change expression, gaze, or tiny head angle only."),
        _recipe("candidate_pose_shift", "Pose option", "Compare pose or hand placement", "same shot family", "same", "same or slight body angle", "same crop family", "same scene", ["pose", "hand placement"], keep, "Keep the same visual setup; change pose or hand placement slightly."),
        _recipe("candidate_crop_shift", "Crop option", "Compare framing", "same shot family", "slightly different", "same", "slight crop or negative-space change", "same scene", ["crop", "negative space"], keep, "Keep the same subject and style; only adjust crop or camera distance subtly."),
    ]


def _human_delivery_recipes() -> list[dict[str, Any]]:
    keep = _base_keep("character")
    return [
        _recipe(
            "cover_hero",
            "Cover hero",
            "Strong first impression",
            "hero portrait",
            "medium portrait",
            "front or slight three-quarter",
            "square or vertical cover-safe crop",
            "primary scene",
            ["camera distance", "subject scale", "cover-safe negative space"],
            keep,
            "Create the main cover frame: direct or near-camera gaze, open shoulders, clean hero posture, natural head/body scale, square or vertical cover-safe portrait framing, a quiet neutral expression or imperfect half-smile with slight asymmetry, and cover-safe rhythm.",
            metadata=_portrait_role_lanes(
                expression="quiet neutral expression or imperfect half-smile with slight asymmetry, not a sweet template smile",
                gaze="direct or near-camera gaze",
                pose="open shoulders with clean hero posture",
                gesture="minimal hands or relaxed hand line; keep the cover uncluttered",
                subject_scale="medium portrait or medium-close cover scale",
                scene_depth="simple primary background with clean negative space",
                clone_avoidance="do not reuse the same tight crop, side profile, wide lifestyle distance, horizontal banner crop, or letterboxed framing as other roles",
            ),
            negative_pressure=[
                *_common_negative(),
                "same tight face crop as the subject-focus role",
                "same side profile as the angle role",
                "same wide environmental distance as the scene role",
                "horizontal banner crop",
                "letterboxed portrait",
                "wide panorama cover",
                "oversized head",
                "compressed shoulders",
            ],
        ),
        _recipe(
            "subject_focus",
            "Subject focus",
            "Closer identity/detail frame",
            "portrait detail",
            "closer portrait",
            "natural angle",
            "face and upper body focus",
            "same shoot",
            ["expression", "crop", "hair or styling detail", "head angle", "body turn"],
            keep,
            "Create a closer identity/detail frame: softer expression or slight off-camera gaze, shallow depth, hair texture, real skin light, balanced face scale, natural neck/shoulder line, and upper-body detail without copying the cover still.",
            metadata=_portrait_role_lanes(
                expression="softer, more intimate expression than the cover hero",
                gaze="slightly off-camera or gentle near-camera gaze",
                pose="closer upper-body pose with subtle head tilt",
                gesture="one natural styling detail such as hair movement or hand near hair if it feels realistic",
                subject_scale="closer face and upper-body crop",
                scene_depth="shallow depth with background kept simple",
                clone_avoidance="do not repeat the cover posture, wide context crop, or identical front-facing smile",
            ),
            negative_pressure=[
                *_common_negative(),
                "same cover posture",
                "same wide context crop",
                "same front-facing smile as every other image",
                "oversized head",
                "compressed neck",
                "awkward shoulder crop",
            ],
        ),
        _recipe(
            "side_or_three_quarter_angle",
            "Angle variation",
            "Side or three-quarter view",
            "angle portrait",
            "medium",
            "side or three-quarter",
            "different framing",
            "same shoot",
            ["head angle", "body turn", "gaze direction", "shoulder line"],
            keep,
            "Create a real side or three-quarter angle: visible body turn, different head angle, gaze toward the scene, natural hair movement, and a different shoulder line while preserving identity.",
            metadata=_portrait_role_lanes(
                expression="calm candid expression, clearly different from the cover smile",
                gaze="away from camera or toward the scene",
                pose="visible body turn with side or three-quarter head angle",
                gesture="natural shoulder line or hair movement that supports the angle change",
                subject_scale="medium portrait with a different face plane",
                scene_depth="same shoot world with enough background to show the angle",
                clone_avoidance="do not make another front-facing duplicate; avoid changing identity through an extreme profile",
            ),
            negative_pressure=[
                *_common_negative(),
                "front-facing duplicate",
                "same smile and head angle as the anchor",
                "extreme profile that causes identity drift",
            ],
        ),
        _recipe(
            "wide_scene_or_context",
            "Scene context",
            "Wider story frame",
            "wide environmental portrait",
            "wider",
            "natural scene angle",
            "more surrounding space",
            "expanded same-world scene",
            ["scene depth", "camera distance", "body scale", "environment interaction"],
            keep,
            "Create a wider lifestyle/context frame: more environment, three-quarter or full-body scale when possible, walking, seated, leaning, or interacting with the seaside scene while staying the same person.",
            metadata=_portrait_role_lanes(
                expression="relaxed lifestyle expression, not a repeated headshot smile",
                gaze="toward the scene, horizon, or camera depending on natural composition",
                pose="walking, seated, leaning, or three-quarter body pose",
                gesture="natural arm or hand placement connected to the environment",
                subject_scale="wider three-quarter or full-body scale when possible",
                scene_depth="clear seaside or lifestyle depth with the person integrated into the environment",
                clone_avoidance="do not create another close headshot or studio-like crop",
            ),
            negative_pressure=[
                *_common_negative(),
                "another close headshot",
                "same studio-like crop",
                "unrelated props or product objects",
            ],
        ),
    ]


def _product_delivery_recipes() -> list[dict[str, Any]]:
    keep = _base_keep("product")
    return [
        _recipe("hero_object", "Hero object", "Main object image", "object hero", "medium", "front or three-quarter", "balanced main crop", "clean primary setup", ["scale", "placement"], keep, "Create a product/object-first hero image with clear silhouette and premium finish."),
        _recipe("context_scene", "Context scene", "Object in use or in scene", "context image", "medium-wide", "natural scene angle", "more environment", "realistic contextual setup", ["scene", "surface", "props", "angle"], keep, "Create a realistic context image that shows the object naturally in its scene."),
        _recipe("detail_or_material_closeup", "Detail closeup", "Material/detail proof", "detail closeup", "close", "detail angle", "tight crop", "same product setup", ["texture", "material", "detail"], keep, "Create a closer detail or material image that proves finish and texture."),
        _recipe("layout_safe_cover", "Layout cover", "Cover-safe version", "layout cover", "medium", "clean angle", "broader contextual crop", "clean layout-safe setup", ["negative space", "crop"], keep, "Create a cover version with a broader, naturally balanced contextual composition."),
    ]


def _generic_delivery_recipes() -> list[dict[str, Any]]:
    keep = _base_keep("generic")
    return [
        _recipe("hero_subject", "Hero image", "Main visual", "hero image", "medium", "front or natural angle", "balanced crop", "primary scene", ["subject scale"], keep, "Create the strongest main image under the approved direction."),
        _recipe("detail_focus", "Detail focus", "Closer subject detail", "detail image", "close", "natural detail angle", "closer crop", "same visual world", ["detail", "crop", "angle", "pose"], keep, "Create a closer detail or subject-focus image."),
        _recipe("alternate_angle", "Alternate angle", "Different angle", "alternate shot", "medium", "different angle", "different framing", "same visual world", ["angle", "pose"], keep, "Create an alternate angle that feels like part of the same set."),
        _recipe("wide_context", "Context image", "Wider context", "wide image", "wide", "context angle", "wider crop", "expanded same-world scene", ["scene", "camera distance"], keep, "Create a wider context image that expands the visual story."),
    ]


def _creative_exploration_recipes(subject_type: str) -> list[dict[str, Any]]:
    keep = [rule for rule in _base_keep(subject_type) if _NEUTRAL_MUST_KEEP_MAP.get(rule) == "subject_identity"]
    return [
        _recipe("concept_clean_bright", "Clean bright idea", "Clear approachable direction", "clean concept", "medium", "simple clear angle", "balanced crop", "bright simple scene", ["palette"], keep, "Explore a clean, bright, high-clarity direction."),
        _recipe("concept_editorial", "Editorial idea", "More styled direction", "editorial concept", "medium", "styled magazine angle", "designed crop", "styled set", ["art direction"], keep, "Explore a more editorial, magazine-like direction."),
        _recipe("concept_cinematic", "Cinematic idea", "Atmospheric direction", "cinematic concept", "medium-wide", "dramatic lens angle", "deeper crop", "atmospheric scene", ["light", "scene"], keep, "Explore a more cinematic direction with stronger depth and atmosphere."),
        _recipe("concept_minimal_or_graphic", "Minimal idea", "Shape/layout direction", "minimal concept", "medium", "graphic angle", "layout-forward crop", "minimal scene", ["shape", "art direction"], keep, "Explore a simpler, more graphic composition with stronger shape and spacing."),
    ]


def _format_layout_recipes(subject_type: str) -> list[dict[str, Any]]:
    keep = _base_keep(subject_type)
    return [
        _recipe("vertical_cover", "Vertical cover", "Tall cover adaptation", "format adaptation", "medium", "same approved angle", "vertical crop with safe margins", "same idea", ["vertical crop", "top/bottom space"], keep, "Keep the approved idea and adapt it to a vertical cover crop."),
        _recipe("square_feed", "Square feed", "Square feed adaptation", "format adaptation", "medium", "same approved angle", "square balanced crop", "same idea", ["square crop", "balanced subject"], keep, "Keep the approved idea and adapt it to a square feed layout."),
        _recipe("horizontal_banner", "Horizontal banner", "Wide banner adaptation", "format adaptation", "medium-wide", "same approved angle", "horizontal crop with side space", "same idea", ["wide crop", "side negative space"], keep, "Keep the approved idea and adapt it to a horizontal banner layout."),
        _recipe("tight_crop_or_detail", "Tight crop", "Close crop adaptation", "format adaptation", "close", "same approved angle", "tight crop or detail-safe crop", "same idea", ["tight crop", "detail"], keep, "Keep the approved idea and adapt it to a tighter crop or detail-safe version."),
    ]


def _recipe(
    role_key: str,
    label: str,
    purpose: str,
    shot_family: str,
    camera_distance: str,
    angle_rule: str,
    crop_rule: str,
    scene_rule: str,
    variation_axes: list[str],
    must_keep_rules: list[str],
    prompt_pressure: str,
    *,
    must_not_rules: list[str] | None = None,
    negative_pressure: list[str] | None = None,
    review_checks: list[str] | None = None,
    user_visible_summary: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "role_key": role_key,
        "label": label,
        "purpose": purpose,
        "shot_family": shot_family,
        "camera_distance": camera_distance,
        "angle_rule": angle_rule,
        "crop_rule": crop_rule,
        "scene_rule": scene_rule,
        "variation_axes": variation_axes,
        "must_keep_rules": must_keep_rules,
        "must_not_rules": must_not_rules
        or ["do not create a collage", "do not add visible text", "do not duplicate the exact same still"],
        "prompt_pressure": prompt_pressure,
        "negative_pressure": negative_pressure or _common_negative(),
        "review_checks": review_checks
        or [
            f"role is visibly {label}",
            "output follows one complete image frame",
            "output does not repeat another role as the same shot",
        ],
        "user_visible_summary": user_visible_summary or [label, purpose],
        "metadata": metadata or {},
    }


def _portrait_role_lanes(
    *,
    expression: str,
    gaze: str,
    pose: str,
    gesture: str,
    subject_scale: str,
    scene_depth: str,
    clone_avoidance: str,
) -> dict[str, Any]:
    return {
        "doc": "62",
        "extends": "59",
        "portrait_suite_director": True,
        "expression_lane": expression,
        "gaze_lane": gaze,
        "pose_lane": pose,
        "gesture_lane": gesture,
        "subject_scale_lane": subject_scale,
        "scene_depth_lane": scene_depth,
        "clone_avoidance_rule": clone_avoidance,
    }


def _candidate_role_key(candidate: dict[str, Any]) -> str:
    metadata = candidate.get("metadata") if isinstance(candidate.get("metadata"), dict) else {}
    recipe = candidate.get("mode_role_recipe") or metadata.get("mode_role_recipe")
    if isinstance(recipe, dict):
        return str(recipe.get("role_key") or recipe.get("label") or "").strip()
    for key in ("mode_role_key", "suite_role", "role"):
        value = candidate.get(key) or metadata.get(key)
        if value:
            return str(value).strip()
    return ""


def _mode_user_summary(mode: str) -> str:
    return {
        "selection_candidates": "Prepared close options for picking the best image.",
        "delivery_suite": "Prepared a purposeful set with different image jobs.",
        "creative_exploration": "Prepared different creative directions.",
        "format_layout_adaptation": "Prepared crop and layout adaptations.",
    }.get(mode, "Prepared a coherent image set.")


def _review_summary(mode: str, status: str) -> list[str]:
    if status == "retry_recommended":
        return ["Some images repeated the same job.", "A role-specific retry can separate the set better."]
    if status == "pass":
        return ["The set keeps the chosen mode and separates image jobs."]
    return [_mode_user_summary(mode)]


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _dedupe(values: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        text = str(value or "").strip()
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _neutral_semantic_rules(
    values: Any,
    *,
    mapping: dict[str, str],
    limit: int,
) -> list[VariationKeep | VariationAvoid]:
    """Map legacy evidence to closed neutral semantics without copying it."""

    projected = [mapping.get(" ".join(value.lower().split()), "") for value in _string_list(values)]
    return _dedupe(projected)[:limit]


def _neutral_variation_axes(values: Any) -> list[VariationAxis]:
    axes: list[VariationAxis] = []
    for value in _string_list(values):
        axis = _NEUTRAL_VARIATION_AXIS_MAP.get(" ".join(value.lower().split()))
        if axis and axis not in axes:
            axes.append(axis)
    return axes[:6]
