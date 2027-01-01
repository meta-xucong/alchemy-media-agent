"""Output-scoped inspection selection. No image generation or provider calls."""

import base64
import hashlib
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import (
    GeneratedOutputResolution,
)
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.review_evidence import (
    ExactReviewEvidenceResolver,
    review_plan_digest,
)
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector import (
    VisionOutputInspector,
)
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_provider import (
    OpenAIVisionInspectionProvider,
    VisionInspectionProviderUnavailable,
    _inspection_image_data_url,
    inspection_reference_paths,
)


def fixture_files(tmp_path, roles):
    files = {}
    for index, key in enumerate([*roles, "unrelated", "result"], 1):
        path = tmp_path / f"{key}.png"
        Image.new("RGB", (64, 72), (index * 35, 55, 10)).save(path)
        files[key] = path
    return files


def resolve(files, roles, *, inputs=None, admitted=None, project=None, job_id="job_test",
            output_id="out_test", metadata=None, user_input="Edit the original, taking cues from the examples."):
    """Replay the original task's separate admitted, requested and project orders."""
    inputs = list(roles) if inputs is None else inputs
    admitted = inputs if admitted is None else admitted
    uploads = {
        key: SimpleNamespace(
            asset_id=key, role=role, file_path=str(files[key]), mime_type="image/png",
            content_sha256=hashlib.sha256(files[key].read_bytes()).hexdigest(), status="ready",
        )
        for key, role in roles.items()
    }
    project = list(reversed(roles)) if project is None else project
    snapshot = {
        "uploaded_reference_assets": [
            dict(asset_id=key, source_type="uploaded", role="general", file_path=str(files[key]))
            for key in project
        ],
        "selected_visual_references": [
            dict(asset_id=key, source_type="uploaded", role=roles[key], file_path=str(files[key]))
            for key in inputs
        ],
    }
    context = dict(metadata or {}, project_context_snapshot=snapshot, user_input=user_input)
    req = SimpleNamespace(uploaded_asset_ids=inputs, metadata=context)
    record = SimpleNamespace(job_id=job_id, request=req)
    candidate = {
        "reference_truth_source_ids": admitted,
        "reference_input_execution": {
            "admission_outcome": "admitted", "operation_outcome": "pixels_received",
            "reference_count": len(admitted),
        },
    } if admitted else {}
    resolution = GeneratedOutputResolution(
        resolution_id="resolution_test", project_id="project_test", job_id=job_id,
        output_id=output_id, candidate_id="candidate_test", asset_id="asset_test",
        file_path=str(files["result"]), mime_type="image/png", status="ready",
        metadata={"candidate_metadata": candidate,
                  "content_sha256": hashlib.sha256(files["result"].read_bytes()).hexdigest()},
    )
    resolver = ExactReviewEvidenceResolver(
        asset_store=SimpleNamespace(get_upload=uploads.get),
        output_store=SimpleNamespace(get_output=lambda _: None),
    )
    exact = resolver.resolve(record=record, resolution=resolution, server_metadata=context)
    return resolution, {**context, **exact}


def capture_transport(monkeypatch):
    requests = []
    provider = OpenAIVisionInspectionProvider()
    monkeypatch.setattr(provider, "_api_key", lambda: "test")
    monkeypatch.setattr(provider, "_base_url", lambda: "https://offline.invalid")

    async def capture(**kwargs):
        requests.append(kwargs)
        return json.dumps({"status": "manual_review", "confidence": 0.91,
                           "detected_issues": [], "summary": ["offline inspection"]})

    monkeypatch.setattr(provider, "_inspect_with_chat_completions", capture)
    monkeypatch.setattr(provider, "_inspect_with_anthropic_messages", capture)
    return provider, requests


def test_edit_reviewer_sends_original_and_records_only_actual_inputs(tmp_path, monkeypatch):
    roles = {"original": "product_reference", "look": "style_reference", "light": "style_reference"}
    files = fixture_files(tmp_path, roles)
    out, md = resolve(files, roles, project=["look", "light", "original"])
    provider, requests = capture_transport(monkeypatch)
    payload = provider.inspect(out, metadata=md)
    expected = [files["original"], files["look"]]
    assert len(requests) == 1
    assert requests[0]["reference_data_urls"] == [_inspection_image_data_url(p) for p in expected]
    assert inspection_reference_paths(md) == expected
    plan = md["review_evidence_plan"]
    assert plan["channels"]["product_truth"]["evidence_ids"] == ["original", "look"]
    assert plan["review_plan_digest"] == review_plan_digest(plan)
    receipt = payload["_vision_route_receipt"]
    assert receipt["reference_ids"] == ["original", "look"]
    assert receipt["omitted_reference_ids"] == ["light"]
    assert str(tmp_path) not in json.dumps(receipt)
    assert "Image 2" in requests[0]["prompt"] and "product_reference" in requests[0]["prompt"]


@pytest.mark.parametrize("role", ["product_reference", "face_reference", "nonhuman_identity_reference"])
def test_subject_survives_trailing_position_and_unrelated_project_files(tmp_path, role):
    roles = {"look": "style_reference", "palette": "color_reference", "subject": role}
    files = fixture_files(tmp_path, roles)
    _, md = resolve(files, roles, project=["unrelated", "look", "palette", "subject"])
    assert inspection_reference_paths(md) == [files["subject"], files["look"]]
    assert inspection_reference_paths(md, identity_only=True) == (
        [] if role == "product_reference" else [files["subject"]]
    )


def test_empty_or_missing_authoritative_sources_never_fall_back_to_project(tmp_path, monkeypatch):
    roles = {"base": "product_reference"}
    files = fixture_files(tmp_path, roles)
    _, empty = resolve(files, roles, inputs=[], project=["unrelated"])
    assert inspection_reference_paths(empty) == []
    out, md = resolve(files, roles, project=["unrelated"])
    files["base"].unlink()
    provider, requests = capture_transport(monkeypatch)
    with pytest.raises(VisionInspectionProviderUnavailable, match="unavailable"):
        provider.inspect(out, metadata=md)
    result = VisionOutputInspector(vision_provider=provider).inspect(
        out, metadata={**md, "vision_inspection_mode": "vision_model"})
    assert not requests and result.status == "manual_review"
    assert not result.retryable


def test_per_output_evidence_and_history_are_separate(tmp_path, monkeypatch):
    roles = {"blue": "product_reference", "red": "product_reference", "face": "face_reference"}
    files = fixture_files(tmp_path, roles)
    provider, requests = capture_transport(monkeypatch)
    history = base64.b64encode(files["unrelated"].read_bytes()).decode()
    for variant in ["blue", "red"]:
        out, md = resolve(files, roles, admitted=[variant, "face"], output_id=variant + "_out")
        assert inspection_reference_paths(md, identity_only=True) == [files["face"]]
        payload = provider.inspect(out, metadata={**md, "_suite_images": [history]})
        receipt = payload["_vision_route_receipt"]
        assert set(receipt["reference_ids"]) == {variant, "face"}
        assert receipt["suite_comparison_count"] == 1
        assert requests[-1]["reference_data_urls"] == [
            *[_inspection_image_data_url(files[key]) for key in receipt["reference_ids"]],
            "data:image/jpeg;base64," + history,
        ]


def test_mixed_truth_channels_keep_one_of_each_before_second_product(tmp_path):
    roles = {"item": "product_reference", "detail": "product_reference", "face": "face_reference"}
    files = fixture_files(tmp_path, roles)
    _, md = resolve(files, roles)
    assert set(inspection_reference_paths(md)) == {files["item"], files["face"]}
    assert md["review_evidence_plan"]["channels"]["product_truth"]["evidence_ids"] == ["item"]
    assert md["review_evidence_plan"]["channels"]["person_identity"]["evidence_ids"] == ["face"]


def test_current_input_order_wins_among_equivalent_subjects(tmp_path):
    roles = {"old": "product_reference", "other": "product_reference", "current": "product_reference"}
    files = fixture_files(tmp_path, roles)
    _, md = resolve(files, roles, inputs=["current", "old", "other"], admitted=list(roles), project=list(roles))
    assert inspection_reference_paths(md) == [files["current"], files["old"]]


def test_bound_edit_source_overrides_upload_age_and_project_paths(tmp_path):
    roles = {"old": "product_reference", "other": "product_reference", "current": "unknown_reference"}
    files = fixture_files(tmp_path, roles)
    current = {"asset_id": "current", "provider_input_mode": "mask_edit_source",
               "file_path": str(files["unrelated"])}
    _, md = resolve(files, roles, metadata={"reference_assets": [current]})
    assert inspection_reference_paths(md) == [files["current"], files["old"]]


def test_changed_original_never_replaced_by_an_example_or_sent(tmp_path, monkeypatch):
    roles = {"original": "product_reference", "example": "style_reference"}
    files = fixture_files(tmp_path, roles)
    out, md = resolve(files, roles)
    files["original"].write_bytes(files["example"].read_bytes())
    provider, requests = capture_transport(monkeypatch)
    with pytest.raises(VisionInspectionProviderUnavailable, match="changed"):
        provider.inspect(out, metadata=md)
    result = VisionOutputInspector(vision_provider=provider).inspect(
        out, metadata={**md, "vision_inspection_mode": "vision_model"})
    assert not requests and not result.retryable and result.status == "manual_review"
    assert "vision_route_receipt" not in result.evidence


def test_legacy_signed_plan_matches_only_declared_ids_and_never_project_history(tmp_path):
    roles = {"base": "product_reference", "unselected": "style_reference"}
    files = fixture_files(tmp_path, roles)
    _, md = resolve(files, roles, admitted=["base"], project=["unrelated"])
    md.pop("_review_reference_inputs")
    md["uploaded_assets"].insert(0, {"asset_id": "unselected", "file_path": str(files["unselected"])})
    assert inspection_reference_paths(md) == [files["base"]]
    md.pop("uploaded_assets")
    assert inspection_reference_paths(md) == []


def test_comparison_receipt_keeps_only_readable_history_ids_in_order(tmp_path, monkeypatch):
    from alchemy_creative_agent_3_0.app.suite_evidence import comparison_inputs
    import alchemy_creative_agent_3_0.app.suite_evidence as suite

    files = fixture_files(tmp_path, {"base": "product_reference"})
    rows = [dict(job_id="prior", output_id=key) for key in ("one", "missing", "foreign", "two")]
    monkeypatch.setattr(suite, "comparison_rows", lambda *_, **kw: rows)
    monkeypatch.setattr(suite, "general_shot_source", lambda *_: True)

    def read(key):
        return SimpleNamespace(
            job_id="prior", output_id=key,
            metadata={"project_id": "project", "veyra_user_id": 2 if key == "foreign" else 1},
            thumbnail_path=files["result"] if key != "missing" else tmp_path / "missing.png",
        )

    pairs = comparison_inputs(SimpleNamespace(get_output=read), {"project_id": "project", "veyra_user_id": 1})
    assert [key for key, _ in pairs] == ["one", "two"]
    out, md = resolve(files, {"base": "product_reference"})
    provider, requests = capture_transport(monkeypatch)
    md.update(_suite_images=tuple(frame for _, frame in pairs), _suite_output_ids=tuple(key for key, _ in pairs))
    receipt = provider.inspect(out, metadata=md)["_vision_route_receipt"]
    assert receipt["suite_output_ids"] == ["one", "two"]
    assert receipt["reference_ids"] == ["base"]
    assert len(requests[0]["reference_data_urls"]) == 3


def test_inspector_policy_receipt_and_pixels_share_one_selection(tmp_path, monkeypatch):
    roles = {"lighting_example": "style_reference", "unused_example": "style_reference",
             "current_original": "unknown_reference"}
    files = fixture_files(tmp_path, roles)
    policy = {
        "applies": True,
        "policies": [{"source_asset_id": key} for key in ["unrelated_source", *roles]],
        "effective_channel_owners": {
            "lighting_color": "reference:lighting_example:soft",
            "camera_composition": "reference:unused_example:soft",
            "scene_background": "current_prompt",
        },
    }
    out, md = resolve(files, roles, metadata={
        "vision_inspection_mode": "vision_model",
        "reference_input_plan": {"direct_references": [
            {"asset_id": "current_original", "provider_input_mode": "mask_edit_source"},
        ]},
        "resolved_reference_policy_package": policy,
    })
    provider, requests = capture_transport(monkeypatch)
    result = VisionOutputInspector(vision_provider=provider).inspect(out, metadata=md)
    assert len(requests) == 1
    prompt = requests[0]["prompt"]
    assert "unused_example" not in prompt and "unrelated_source" not in prompt
    assert "reference:lighting_example:soft" in prompt and "current_prompt" in prompt
    assert "Image 2: edit original" in prompt
    receipt = result.evidence["vision_route_receipt"]
    selected = ["current_original", "lighting_example"]
    assert result.evidence["review_evidence_channels"]["product_truth"]["evidence_ids"] == selected
    assert receipt["reviewed_output_id"] == out.output_id and receipt["reference_ids"] == selected
    assert receipt["omitted_reference_ids"] == ["unused_example"]
    assert requests[0]["reference_data_urls"] == [_inspection_image_data_url(files[key]) for key in selected]
    assert len(policy["policies"]) == 4 and "camera_composition" in policy["effective_channel_owners"]
    assert not result.retryable
