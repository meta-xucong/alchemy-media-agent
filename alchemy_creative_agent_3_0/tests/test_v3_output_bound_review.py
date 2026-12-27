"""Output-specific review authority and advisory aesthetic findings."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from alchemy_creative_agent_3_0.app.product_api import V3ProductApiService
from alchemy_creative_agent_3_0.app.product_api.assets import V3UploadedAssetStore
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import VisionOutputInspector
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.quality_review import OutputQualityReviewMerger
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import vision_provider
from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import (
    _ready_resolution, _ready_uploaded_reference, _StaticVisionProvider, _png_base64,
)
from alchemy_creative_agent_3_0.tests.test_v3_prompt_validation_recovery import BRIEF


# The summary and observed defect come from the second delivered image.
# The evidence field simulates the updated single-pass visual review contract.
VIEWS = "左右正面的三视图"
OBSERVED = "左右侧面视图均朝向画面左侧，没有清楚呈现相反方向的右侧面视图"


def missing(excerpt=VIEWS, observed=OBSERVED):
    return {"status": "missing", "expected_excerpt": excerpt, "observed": observed}


@pytest.mark.parametrize("code", [
    "nonhuman_subject_proportion_drift", "background_space_drift", "camera_mood_drift",
])
def test_degree_finding_follows_pixel_verdict_without_hiding_a_real_defect(tmp_path, code):
    for verdict, expected in (("warning", "warning"), ("pass", "warning"), ("fail_retryable", "fail_retryable")):
        report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
            "status": verdict, "confidence": 0.95, "issue_codes": [code],
        })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
        assert report.status == expected
        signal = OutputQualityReviewMerger()._candidate_signal(report)
        assert signal.retryable_issue_codes == ([code] if verdict == "fail_retryable" else [])
        if verdict != "fail_retryable":
            assert not report.retryable and not report.retry_patch
            assert signal.recommended_action == "keep_with_warning"

    mixed = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": .98, "issue_codes": [code],
        "required_content": missing(),
    })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model", "user_input": BRIEF})
    assert OutputQualityReviewMerger()._candidate_signal(mixed).retryable_issue_codes == ["required_content_missing"]
    service = object.__new__(V3ProductApiService)
    _, passed, reasons = service._review_inspection_delivery_score(mixed.model_dump(mode="json"))
    assert not passed and reasons == ["required_content_missing"]


@pytest.mark.parametrize("brief,excerpt,observed", [
    (BRIEF, VIEWS, OBSERVED),
    ("Place a ruler and two blue pens on the desk.", "two blue pens", "One pen is visible beside the ruler."),
    ("海报下方必须写营业时间和地址", "营业时间和地址", "底部只写了营业时间，地址没有出现。"),
    ("Panel 2 must show water entering the cup.", "water entering the cup", "Panel 2 only shows a sealed cup."),
])
def test_visible_omission_overrides_generic_composition_warning(tmp_path, brief, excerpt, observed):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.94, "issue_codes": ["composition_mismatch"],
        "summary": ["Minor extra margins."], "required_content": missing(excerpt, observed),
    })).inspect(_ready_resolution(tmp_path), metadata={"user_input": brief, "vision_inspection_mode": "vision_model"})
    assert report.status == "fail_retryable" and report.retryable
    issues = {issue["code"]: issue for issue in report.detected_issues}
    assert issues["required_content_missing"]["severity"] == "high"
    assert not issues["composition_mismatch"]["retryable"]
    assert any(observed in line for line in report.user_visible_summary)
    signal = OutputQualityReviewMerger()._candidate_signal(report)
    assert signal.retryable_issue_codes == ["required_content_missing"]
    assert signal.recommended_action == "retry"
    assert any(excerpt in line for line in signal.observed_review_evidence)
    assert any(observed in line for line in signal.observed_review_evidence)


@pytest.mark.parametrize("finding", [
    None, {}, "missing", {**missing(), "status": "uncertain"}, {**missing(), "status": "satisfied"},
    missing("not requested"), missing(""), missing(observed=" "), missing(observed=VIEWS),
    missing(observed="x" * 512), missing(observed=["untrusted"]),
])
def test_no_image_retry_for_unsubstantiated_content_code(tmp_path, finding):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.97, "issue_codes": ["composition_mismatch", "required_content_missing"],
        "required_content": finding, "summary": ["The image has a little more whitespace."],
    })).inspect(_ready_resolution(tmp_path), metadata={"user_input": BRIEF, "vision_inspection_mode": "vision_model"})
    assert report.status == "warning" and not report.retryable
    assert not OutputQualityReviewMerger()._candidate_signal(report).retryable_issue_codes


def test_missing_content_never_widens_to_batch_or_retries_without_evidence(tmp_path):
    service = object.__new__(V3ProductApiService)
    assert service._visual_retry_target_asset_ids(SimpleNamespace(metadata={}), ["required_content_missing"]) == []
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "fail_retryable", "confidence": 0.94, "required_content": missing(),
    })).inspect(_ready_resolution(tmp_path), metadata={"user_input": BRIEF, "vision_inspection_mode": "vision_model"})
    report.evidence["required_content"] = {"observed": OBSERVED}
    signal = OutputQualityReviewMerger()._candidate_signal(report)
    assert not signal.retryable_issue_codes and signal.recommended_action != "retry"


@pytest.mark.parametrize("code", ["product_label_unreadable", "role_collapse", "required_content_missing"])
def test_pixel_retry_cannot_fall_back_to_a_batch_or_a_stale_target(code):
    service = object.__new__(V3ProductApiService)
    active = SimpleNamespace(metadata={}, creative_job=SimpleNamespace(job_id="job"),
                             series_plan=SimpleNamespace(assets=[SimpleNamespace(asset_id=a) for a in ("a", "b")]))
    row = {"job_id": "job", "output_id": "img_b", "candidate_id": "cand_b", "asset_id": "b"}
    inspection = {**row, "status": "fail_retryable", "mode": "vision_model", "verification_state": "verified",
                  "evidence": {"provider_pixel_result_certified": True}, "retryable": True,
                  "detected_issues": [{"code": "unrelated_object", "retryable": True}]}
    signals = []
    active.metadata["post_generation_review_package"] = {
        "resolutions": [{**row, "status": "ready"}], "inspections": [inspection],
        "real_review_signal_package": {"candidate_signals": signals},
    }
    assert service._visual_retry_target_asset_ids(active, [code]) == []
    signals.append({**row, "recommended_action": "retry", "retryable_issue_codes": [code]})
    assert service._visual_retry_target_asset_ids(active, [code]) == []
    inspection["detected_issues"][0]["code"] = code
    if code == "required_content_missing":
        assert service._visual_retry_target_asset_ids(active, [code]) == []
        inspection["evidence"]["required_content"] = missing()
    assert service._visual_retry_target_asset_ids(active, [code]) == ["b"]
    inspection["job_id"] = "another"
    assert service._visual_retry_target_asset_ids(active, [code]) == []


def test_requirement_from_a_different_output_cannot_trigger_retry(tmp_path):
    metadata = {"user_input": BRIEF, "vision_inspection_mode": "vision_model",
                "reviewed_output_direction": {"source": "persisted_output_record", "output_id": "other",
                                              "prompt": "A different assignment."}}
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.94, "issue_codes": ["required_content_missing"],
        "required_content": missing(),
    })).inspect(_ready_resolution(tmp_path), metadata=metadata)
    assert not report.retryable


@pytest.mark.parametrize("mirror", ["current", "absent", "stale"])
def test_signed_retry_carries_the_user_requirement_and_observation_only_to_affected_slot(tmp_path, monkeypatch, mirror):
    from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import _service
    from alchemy_creative_agent_3_0.tests.test_v3_prompt_validation_recovery import plan

    service = _service(tmp_path)
    model, planned = plan(monkeypatch)
    result = planned.planning_result
    assert service._uses_brain_signed_provider_prompts(result)
    assert service._activation_plan_from_result(result)["activation_mode"] == "enforced"
    first, second = sorted(result.series_plan.assets, key=lambda item: item.priority)
    resolution = _ready_resolution(tmp_path).model_copy(update={
        "asset_id": second.asset_id, "job_id": result.creative_job.job_id,
    })
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.94, "issue_codes": ["composition_mismatch"],
        "required_content": missing(),
    })).inspect(resolution, metadata={"user_input": BRIEF, "vision_inspection_mode": "vision_model",
        "reviewed_output_direction": {"source": "persisted_output_record", "output_id": resolution.output_id,
                                      "prompt": model.responses[-1][1]["prompt"]}})
    signals = OutputQualityReviewMerger()._real_review_signal_package(
        job_id=report.job_id, project_id=report.project_id, inspections=[report],
    ).model_dump(mode="json")
    package = {"real_review_signal_package": signals, "resolutions": [resolution.model_dump(mode="json")],
               "inspections": [report.model_dump(mode="json")]}
    result.metadata["post_generation_review_package"] = package
    cluster = result.metadata["shared_capabilities"]["visual_cluster"]
    if mirror == "absent":
        cluster.clear()
    else:
        cluster["real_review_signal_package"] = deepcopy(signals)
        if mirror == "stale":
            cluster["real_review_signal_package"]["candidate_signals"][0]["observed_review_evidence"] = [
                "Obsolete feedback from another attempt.",
            ]
    codes, patch, source = service._visual_retry_signal(result, {})
    assert (codes, patch, source) == (["required_content_missing"], {}, "real_review_signal_package")
    targets = service._visual_retry_target_asset_ids(result, codes)
    assert targets == [second.asset_id]
    retry = service._resolved_retry_metadata(result, patch, targets)
    assert "resolved_retry_patch" not in retry
    observations = retry["resolved_retry_provenance"]["observed_review_evidence"]
    assert all(line.startswith(f"Output {second.priority}: ") for line in observations)
    assert any(VIEWS in line for line in observations) and any(OBSERVED in line for line in observations)
    assert not service._brain_retry_review_observations(result, [first.asset_id])


def test_retry_observations_do_not_mix_candidates_or_revive_an_empty_current_review():
    service = object.__new__(V3ProductApiService)
    stale = {"output_id": "out", "candidate_id": "old", "recommended_action": "retry",
             "observed_review_evidence": ["stale"]}
    current = {**stale, "candidate_id": "new", "observed_review_evidence": ["current"]}
    review = {"inspections": [{"output_id": "out", "candidate_id": "new", "asset_id": "asset"}],
              "real_review_signal_package": {"candidate_signals": [stale, current]}}
    result = SimpleNamespace(
        metadata={"post_generation_review_package": review, "visual_cluster": deepcopy(review)},
        series_plan=SimpleNamespace(assets=[SimpleNamespace(asset_id="asset", priority=2)]),
    )
    assert service._brain_retry_review_observations(result, ["asset"]) == ["Output 2: current"]
    review["real_review_signal_package"] = {}
    assert service._brain_retry_review_observations(result, ["asset"]) == []
    result.metadata.pop("post_generation_review_package")
    assert service._brain_retry_review_observations(result, ["asset"]) == []


@pytest.mark.parametrize("status,confidence", [
    ("fail_final", 0.95), ("manual_review", 0.99), ("warning", 0.2), ("warning", float("nan")),
])
def test_required_content_respects_terminal_and_uncertain_inspection(tmp_path, status, confidence):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": status, "confidence": confidence, "issue_codes": [], "required_content": missing(),
    })).inspect(_ready_resolution(tmp_path), metadata={"user_input": BRIEF, "vision_inspection_mode": "vision_model"})
    assert report.status == (status if confidence >= 0.65 else "manual_review")
    assert not report.retryable


@pytest.mark.parametrize("enforced", [True, False])
def test_review_asks_for_output_specific_user_evidence_without_scene_recipes(monkeypatch, enforced):
    contract = vision_provider.active_review_contract({})
    assert "required_content_missing" in contract["issue_codes"]
    contract["enforced"] = enforced
    monkeypatch.setattr(vision_provider, "active_review_contract", lambda _: contract)
    prompt = vision_provider._inspection_prompt({"user_input": "Show a window on the second page."})
    assert '"required_content"' in prompt and "required_content_missing" in prompt
    for line in prompt.splitlines():
        if line.startswith("Allowed issue_codes:"):
            assert "required_content_missing" in line
    assert "expected_excerpt" in prompt and "this output" in prompt
    assert "三视图" not in prompt and "kitten" not in prompt.lower()


@pytest.mark.parametrize("codes", [
    ["same_pose_repetition", "composition_mismatch"],
    ["prompt_owned_channel_ignored"],
    ["camera_distance_drift", "unstable_composition_balance"],
    ["weak_depth_and_material_separation", "flat_low_contrast_finish"],
])
def test_warnings_are_advisory_in_inspection_retry_and_ranking(tmp_path, codes):
    inspector = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.95, "issue_codes": codes,
    }))
    report = inspector.inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
    assert report.status == "warning" and not report.retryable
    assert {item["code"] for item in report.detected_issues} == set(codes)
    assert all(not item["retryable"] for item in report.detected_issues)
    assert not report.retry_patch
    service = object.__new__(V3ProductApiService)
    _, eligible, failures = service._review_inspection_delivery_score(report.model_dump(mode="json"))
    assert eligible and not failures
    assert OutputQualityReviewMerger()._candidate_signal(report).recommended_action == "keep_with_warning"


@pytest.mark.parametrize("defect", ["product_identity_drift", "identity_drift", "bad_hands_or_body",
                                     "delivery_set_role_mismatch", "watermark_or_signature"])
def test_concrete_defect_only_drives_repair(tmp_path, defect):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": "warning", "confidence": 0.95,
        "issue_codes": ["prompt_owned_channel_ignored", defect],
    })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
    assert report.status == "fail_retryable" and report.retryable
    signal = OutputQualityReviewMerger()._candidate_signal(report)
    assert signal.recommended_action == "retry"
    expected = "human_anatomy_or_proportion" if defect == "bad_hands_or_body" else defect
    assert signal.retryable_issue_codes == [expected]


@pytest.mark.parametrize("status", ["manual_review", "fail_final"])
def test_advice_does_not_override_non_delivery_verdict(tmp_path, status):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": status, "confidence": 0.95, "issue_codes": ["same_pose_repetition"],
    })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
    assert report.status == status and not report.retryable


@pytest.mark.parametrize("provider_status", ["pass", "warning"])
@pytest.mark.parametrize("scene", ["portrait", "product", "landscape"])
def test_usable_aesthetic_advice_does_not_trigger_generation(tmp_path, provider_status, scene):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": provider_status, "confidence": 0.9,
        "issue_codes": ["composition_mismatch", "weak_aesthetic_finish"],
        "summary": [f"The {scene} is polished and usable, with a minor framing suggestion."],
    })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
    assert report.status == "warning"
    assert not report.retryable
    signal = OutputQualityReviewMerger()._real_review_signal_package(
        job_id=report.job_id, project_id=report.project_id, inspections=[report],
    )
    assert signal.candidate_signals[0].recommended_action == "keep_with_warning"
    service = V3ProductApiService.__new__(V3ProductApiService)
    assert service._visual_retry_signal_from_real_review(signal.model_dump(mode="json")) == ([], {})


@pytest.mark.parametrize("status,extra", [
    ("fail_retryable", []),
    ("warning", ["visible_watermark"]),
    ("warning", ["identity_drift"]),
    ("warning", ["delivery_evidence_dimension_mismatch"]),
])
def test_aesthetic_advice_preserves_explicit_and_hard_failure(tmp_path, status, extra):
    report = VisionOutputInspector(vision_provider=_StaticVisionProvider({
        "status": status, "confidence": 0.95,
        "issue_codes": ["composition_mismatch", "weak_aesthetic_finish", *extra],
    })).inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})
    assert report.status in {"fail_retryable", "fail_final"}


@pytest.mark.parametrize("enforced", [False, True])
def test_service_review_uses_each_durable_output_direction_including_retry(tmp_path, monkeypatch, enforced):
    base = _ready_resolution(tmp_path)
    directions = ["A wide full-body view with both hands visible.",
                  "An approved shoulder-up close-up with only one hand visible.",
                  "The repaired close-up retains one hand and improves the material finish."]
    resolutions = []
    for index, direction in enumerate(directions):
        output_id = f"output_{index}"
        asset_id = "asset_a" if index == 0 else "asset_b"
        resolutions.append(base.model_copy(update={
            "output_id": output_id, "asset_id": asset_id,
            "metadata": {"output_record": {
                "output_id": output_id, "asset_id": asset_id, "job_id": base.job_id,
                "metadata": {"final_provider_prompt": direction},
            }},
        }))
    contract = vision_provider.active_review_contract({})
    contract["enforced"] = enforced
    monkeypatch.setattr(vision_provider, "active_review_contract", lambda metadata: deepcopy(contract))

    class CaptureInspector:
        def inspect(self, resolution, *, metadata):
            return vision_provider._inspection_prompt(metadata)

    prompts = V3ProductApiService._inspect_outputs_in_order(
        CaptureInspector(), [(resolution, {}, None) for resolution in resolutions],
        base_metadata={
            "user_input": "Create complementary views while preserving the same subject and no text.",
            "reviewed_output_direction": {"prompt": "Client supplied fake direction."},
        },
    )
    for index, prompt in enumerate(prompts):
        assert directions[index] in prompt
        assert all(direction not in prompt for j, direction in enumerate(directions) if j != index)
        assert "Client supplied fake direction" not in prompt
        assert "global hard requirements" in prompt
        assert "rendering style" in prompt


def test_missing_durable_direction_does_not_use_request_override(tmp_path):
    class CaptureInspector:
        def inspect(self, resolution, *, metadata):
            return metadata.get("reviewed_output_direction")
    assert V3ProductApiService._inspect_outputs_in_order(
        CaptureInspector(), [(_ready_resolution(tmp_path), {}, None)],
        base_metadata={"reviewed_output_direction": {"prompt": "untrusted"}},
    ) == [None]


@pytest.mark.parametrize("case", [
    "advisory", "reject", "historical", "defect_repaired", "still_failed", "lost_receipt", "render_error",
    "missing_view", "missing_view_again", "missing_view_lost_receipt", "missing_view_render_error",
    "proportion_warning", "worse_retry", "worse_retry_lost_receipt",
])
def test_two_output_review_runs_only_required_generation_and_delivers_complete_set(tmp_path, monkeypatch, case):
    from alchemy_creative_agent_3_0.app.generation_router import GenerationRouter
    from alchemy_creative_agent_3_0.app.generation_router.providers import MockGenerationProvider
    from alchemy_creative_agent_3_0.app.product_api.outputs import V3GeneratedOutputStore
    from alchemy_creative_agent_3_0.app.product_api.output_resolver import GeneratedOutputResolver
    from alchemy_creative_agent_3_0.app.product_api.contracts import GenerateContinuation
    from alchemy_creative_agent_3_0.app.product_api.service import PersistentProductJobStore
    from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import _service
    from alchemy_creative_agent_3_0.tests.test_v3_account_image_billing import Wallet, USER_ID, PRICE

    advisory = case in {"advisory", "historical", "proportion_warning"}
    worse = case.startswith("worse_retry")
    content_case = case.startswith("missing_view") or case == "proportion_warning" or worse
    if case == "proportion_warning":
        # The generic test planner omits the animal capability. Exercise
        # the actual active code rather than filtering it out of review.
        from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import vision_inspector
        original_contract = vision_inspector.active_review_contract

        def with_proportion_contract(metadata):
            contract = original_contract(metadata)
            return {**contract, "issue_codes": [*contract["issue_codes"], "nonhuman_subject_proportion_drift"]}

        monkeypatch.setattr(vision_inspector, "active_review_contract", with_proportion_contract)
    render_error = case in {"render_error", "missing_view_render_error"}
    unresolved = case in {"missing_view_again", "missing_view_render_error"}
    lost_receipt = case.endswith("lost_receipt")
    wallet = Wallet(response_lost=lost_receipt)
    phases = []

    def observe():
        job = service.get_job(created.job_id, read_only=True)
        phases.append(job.metadata.get("review_stage"))
        assert not wallet.transactions

    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG", str(tmp_path / "absent-control.json"))
    store = V3GeneratedOutputStore(tmp_path / "outputs")

    class PersistedFixtureProvider(MockGenerationProvider):
        def __init__(self):
            self.requests = []

        def generate(self, request):
            if len(self.requests) >= 2:
                observe()
            self.requests.append(request)
            if render_error and len(self.requests) == 3:
                raise RuntimeError("offline retry had no pixels")
            response = super().generate(request)
            candidate = response.candidates[0]
            output_metadata = {"output_index": request.metadata["output_index"]}
            if content_case:
                output_metadata.update(reference_asset_ids=references, reference_input_execution={
                    "admission_outcome": "admitted", "operation_outcome": "pixels_received", "reference_count": 1,
                })
            saved = store.save_base64_output(
                job_id=request.metadata["job_id"], candidate_id=candidate.candidate_id,
                asset_id=candidate.asset_id, provider=self.provider_name, model="offline",
                encoded_image=_png_base64(), include_content_hash=False,
                metadata=output_metadata,
            )
            response.candidates = [candidate.model_copy(update={
                "file_path": saved.file_path,
                "metadata": {**candidate.metadata, "output_id": saved.output_id, **output_metadata},
            })]
            return response

    class PerOutputInspector(_StaticVisionProvider):
        def inspect(self, resolution, *, metadata=None):
            observe()
            self.calls.append(resolution)
            second = resolution.metadata["output_record"]["metadata"]["output_index"] == 1
            retry = metadata.get("visual_auto_retry_active", False)
            failing = second and not retry
            payload = {
                "status": "warning" if advisory or not failing else "fail_retryable",
                "confidence": 0.95,
                "issue_codes": ["composition_mismatch", "weak_aesthetic_finish"] if failing else [],
                "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
                "scores": {"overall": 0.6 if failing and not advisory else 0.95},
            }
            # Redacted provider observations for the two outputs and the historical
            # replacement. Replay them before any local issue-code promotion.
            if content_case:
                payload.update(status="pass", issue_codes=[])
                if case == "proportion_warning":
                    if not second:
                        payload.update(status="warning", issue_codes=["nonhuman_subject_proportion_drift"],
                                       summary=["三视图完整，左右侧面方向正确。躯干相对修长，当前设定板仍可使用。"])
                elif worse:
                    # The first slot alone needed a repair. The replacement is
                    # polished but lost an explicit requirement.
                    if not second and not retry:
                        payload.update(status="fail_retryable", issue_codes=["visible_text_artifact"],
                                       scores={"overall": .48})
                    elif retry:
                        payload.update(status="fail_retryable", scores={"overall": .99},
                                       required_content=missing(observed="第三个视图为背面，缺少右侧面。"))
                elif second and (not retry or case == "missing_view_again"):
                    payload.update(
                        status="warning", confidence=0.94, issue_codes=["composition_mismatch"],
                        summary=["三只猫均清晰可见且完成度较好，但右侧位置仍是朝左的侧面视图；缺少要求的反向侧面角度，三视图内容不完整。"],
                        drift_warnings=[OBSERVED, "画面留白较多，角色整体占比偏小"],
                        required_content=missing(),
                    )
            elif case not in {"advisory", "reject"}:
                if not second:
                    payload.update(status="warning", confidence=0.94,
                                   issue_codes=["composition_mismatch", "same_pose_repetition"])
                elif case == "historical":
                    payload.update(status="fail_retryable", confidence=0.94,
                                   issue_codes=["composition_mismatch", "prompt_owned_channel_ignored"])
                elif retry and case in {"defect_repaired", "lost_receipt"}:
                    payload.update(status="warning", issue_codes=["prompt_owned_channel_ignored"])
                else:
                    payload.update(status="fail_retryable", issue_codes=["visible_text_artifact"])
            return payload

    renderer = PersistedFixtureProvider()
    vision = PerOutputInspector({})
    service = _service(tmp_path, output_store=store, output_resolver=GeneratedOutputResolver(store),
                       asset_store=V3UploadedAssetStore(tmp_path / "uploads"),
                       job_store=PersistentProductJobStore(tmp_path / "jobs"),
                       account_image_billing=wallet,
                       vision_inspector=VisionOutputInspector(vision_provider=vision))
    service.scenario_runtime.generation_router = GenerationRouter(provider=renderer)
    mode_counts = []
    mode_review = service._mode_differentiation_review_for_result
    def capture_mode_review(**kwargs):
        mode_counts.append(len(kwargs["generation_result"].asset_pack.assets))
        return mode_review(**kwargs)
    monkeypatch.setattr(service, "_mode_differentiation_review_for_result", capture_mode_review)
    references = [_ready_uploaded_reference(service)] if content_case else []
    created = service.create_job({
        "user_input": BRIEF if content_case else "Create two complementary landscape views of the same mountain range.",
        "uploaded_asset_ids": references,
        "scenario_selection": {"scenario_id": "general_creative", "parameters": {"requested_image_count": 2}},
        "metadata": {"requested_image_count": 2},
    })
    # Model the existing server-issued Bridge identity binding, never a public
    # request override or a file checksum added by this regression.
    record = service.job_store.get(created.job_id)
    record.request.metadata["render_bridge_primary_no_image_sha"] = True
    record.request.metadata["veyra_user_id"] = USER_ID
    service.job_store.save(record)
    original = service.scenario_runtime.generate_job

    def observe_runtime(*args, **kwargs):
        if renderer.requests:
            observe()
        return original(*args, **kwargs)

    monkeypatch.setattr(service.scenario_runtime, "generate_job", observe_runtime)
    service.generate_job_with_continuation(created.job_id, {"quality_mode": "standard"},
        continuation=GenerateContinuation(job_id=created.job_id, vision_inspection_mode="vision_model",
                                          max_visual_retry_attempts=1))
    result = service.job_store.get(created.job_id).generation_result
    assert result is not None
    assert vision.calls, [(row["status"], row["detected_issues"], row.get("evidence")) for row in result.metadata["post_generation_review_package"]["inspections"]]
    expected = [0, 1] if advisory else [0, 1, 0 if worse else 1]
    assert [request.metadata["output_index"] for request in renderer.requests] == expected
    reviewed = 2 if advisory or render_error else 3
    assert len(vision.calls) == reviewed
    assert len(result.asset_pack.assets) == reviewed
    assert mode_counts and set(mode_counts) == {2}
    delivery, output_ids, _ = service._public_final_delivery_projection(result)
    assert delivery["final_delivery_status"] == "ready"
    assert len(output_ids) == (1 if unresolved else 2)
    expected_phases = ["reviewing", "reviewing"]
    if not advisory:
        expected_phases.extend(["replanning", "regenerating"])
        if not render_error:
            expected_phases.append("reviewing")
    assert phases == expected_phases
    assert not service._review_stages
    assert not service.get_job(created.job_id, read_only=True).metadata.get("review_stage")
    assert set(service.job_store.get(created.job_id).account_image_billing.output_ids) == output_ids
    assert wallet.debit_calls == [(USER_ID, PRICE * len(output_ids), created.job_id)]
    if lost_receipt:
        restarted = _service(tmp_path, job_store=PersistentProductJobStore(tmp_path / "jobs"),
                             output_store=V3GeneratedOutputStore(tmp_path / "outputs"), account_image_billing=wallet)
        pending = restarted.job_store.get(created.job_id)
        assert pending.account_image_billing.code == "wallet_unavailable"
        pending.account_image_billing.retry_after = 0
        restarted.job_store.save(pending)
        monkeypatch.setattr(restarted.scenario_runtime, "generate_job", lambda *_a, **_kw: pytest.fail("duplicate render"))
        for _ in range(2):
            settled = restarted.generate_asset_series(created.job_id)
            assert settled.metadata["image_billing"]["status"] == "charged"
        assert len(wallet.debit_calls) == 2 and wallet.debit_calls[0] == wallet.debit_calls[1]
        assert set(restarted.job_store.get(created.job_id).account_image_billing.output_ids) == output_ids
    assert wallet.transactions == {created.job_id: (USER_ID, PRICE * len(output_ids))}
    # Inspections may run concurrently. Identify each slot by the persisted
    # output index and compare only the original/replacement within that slot.
    def inspected_ids(index):
        return [r.output_id for r in vision.calls if r.metadata["output_record"]["metadata"]["output_index"] == index]

    first, second = inspected_ids(0), inspected_ids(1)
    assert len(first) == (2 if worse else 1) and first[0] in output_ids
    assert set(second) & output_ids == (set() if unresolved else {second[-1]})
    package = result.metadata["post_generation_review_package"]
    if case == "proportion_warning":
        row = next(r for r in package["inspections"] if r["output_id"] == first[0])
        assert row["status"] == "warning" and not row["retryable"]
        assert "nonhuman_subject_proportion_drift" in {i["code"] for i in row["detected_issues"]}
    # General retains the bound winner with a visible-text advisory after
    # retry exhaustion. Missing required content cannot use this exception.
    retained = {second[-1]} if case in {"still_failed", "render_error"} else set()
    if worse:
        retained = {first[0]}
        ranks = {row["output_id"]: row for row in package["reviewed_delivery_preference"]["ranked_outputs"]}
        assert ranks[first[0]]["delivery_eligible"]
        assert not ranks[first[1]]["hard_gate_passed"]
        assert ranks[first[0]]["score"] < ranks[first[1]]["score"]
        assert set(package["review_evidence_plans"]) == output_ids == {first[0], second[0]}
    assert set(package.get("quality_advisory_output_ids") or []) == retained
    if not advisory:
        assert package["review_evidence_receipt_status"] == "complete"
