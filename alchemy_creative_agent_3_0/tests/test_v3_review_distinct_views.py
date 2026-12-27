"""One-output content evidence must survive a mistaken overall pass."""
import hashlib
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageOps

from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import VisionOutputInspector
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.quality_review import OutputQualityReviewMerger
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_provider import _inspection_prompt
from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import (
    _ready_resolution, _StaticVisionProvider,
)


def _sheet(tmp_path, shape, *, count=3, mirror=False, vertical=False):
    # Asymmetric, separate regions with foreground detail. No provider or external assets.
    panel = Image.new("RGB", (120, 120), "white")
    draw = ImageDraw.Draw(panel)
    if shape == "boot":
        draw.polygon([(12, 85), (62, 60), (62, 12), (96, 12), (96, 105), (12, 105)], "#723512")
    elif shape == "arrow":
        draw.polygon([(8, 60), (60, 8), (60, 40), (110, 40), (110, 80), (60, 80), (60, 112)], "#135678")
    else:
        draw.ellipse((60, 35, 109, 107), "#996640")
        draw.polygon([(75, 20), (20, 48), (84, 68)], "#673112")
    draw.rectangle((67, 50, 85, 58), "#eeb569")
    draw.rectangle((77, 61, 84, 76), "#321357")
    sheet = Image.new("RGB", (count * 120, 120), "white")
    sheet.paste(panel)
    if count == 3:
        ImageDraw.Draw(sheet).ellipse((150, 20, 209, 106), "#553344")
    sheet.paste(ImageOps.mirror(panel) if mirror else panel, ((count - 1) * 120, 0))
    if vertical:
        # Stack panels without turning a horizontal arrow into a left-right symmetric one.
        stacked = Image.new("RGB", (120, count * 120), "white")
        for i in range(count):
            stacked.paste(sheet.crop((i * 120, 0, (i + 1) * 120, 120)), (0, i * 120))
        sheet = stacked
    resolution = _ready_resolution(tmp_path)
    path = Path(resolution.file_path)
    sheet.save(path)
    resolution.metadata["content_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    resolution.width, resolution.height = sheet.size
    return resolution


def _inspect(resolution, goal, *, signed=None, confidence=.94, status="warning", **binding):
    provider = _StaticVisionProvider({
        "status": status, "confidence": confidence, "issue_codes": ["background_space_drift"],
        "summary": ["All views are present."], "required_content": {"status": "satisfied"},
    })
    report = VisionOutputInspector(vision_provider=provider).inspect(resolution, metadata={
        "vision_inspection_mode": "vision_model", "user_input": goal,
        "reviewed_output_direction": {"source": "persisted_output_record", "asset_id": resolution.asset_id,
                                      "output_id": resolution.output_id, "prompt": signed or goal, **binding},
    })
    assert len(provider.calls) == 1
    return report


@pytest.mark.parametrize("shape,goal,count", [
    ("boot", "做成左右正面的三视图形式，不要文字。", 3),
    ("arrow", "A single sheet showing two distinct views of the marker.", 2),
    ("bird", "Make a three-view turnaround on one page without text.", 3),
])
def test_duplicate_is_not_a_distinct_view_despite_a_positive_summary(tmp_path, shape, goal, count):
    output = _sheet(tmp_path, shape, count=count, vertical=shape == "arrow")
    report = _inspect(output, goal)
    assert report.status == "fail_retryable"
    assert [i["code"] for i in report.detected_issues if i["retryable"]] == ["required_content_missing"]
    assert report.evidence["provider_status"] == "warning"
    assert report.evidence["required_content"]["expected_excerpt"] in goal
    assert report.evidence["distinct_view_evidence"]["positions"] == [1, count]
    signal = OutputQualityReviewMerger()._candidate_signal(report)
    assert signal.recommended_action == "retry"
    assert report.evidence["required_content"]["observed"] in " ".join(signal.observed_review_evidence)
    assert "All views are present." not in report.user_visible_summary


@pytest.mark.parametrize("goal,options", [
    ("同一个角度重复三次，只改配色。", {}),
    ("不要三视图，保留同一视角。", {}),
    ("不要用三视图。", {}),
    ("No three-view sheet.", {}),
    ("Make a poster from the three-view reference.", {}),
    ("参考这张三视图，画一个新角度。", {}),
    ("Do not make a three-view sheet.", {}),
    ("三视图仅作参考，允许重复。", {}),
    ("做一张图，三视图仅作参考。", {}),
    ("做两张图，每张一个不同角度。", {}),
    ("Generate three photos from this angle.", {}),
    ("Three views in separate images.", {}),
    ("Three-view sheet.", {"signed": "Show only the first profile."}),
    ("三视图", {"output_id": "stale"}),
    ("三视图", {"asset_id": "other"}),
    ("三视图", {"source": "user"}),
    ("四视图", {}),
])
def test_no_repair_without_an_explicit_matching_single_output(tmp_path, goal, options):
    report = _inspect(_sheet(tmp_path, "boot"), goal, **options)
    assert not report.retryable and "required_content" not in report.evidence


def test_opposite_profiles_are_not_duplicates_and_untrusted_pixels_do_not_trigger_retry(tmp_path):
    report = _inspect(_sheet(tmp_path, "boot", mirror=True), "三视图")
    assert report.status == "warning" and not report.retryable
    output = _sheet(tmp_path, "boot")
    assert not _inspect(output, "三视图", confidence=.2).retryable
    assert not _inspect(output, "三视图", status="manual_review").retryable
    output.metadata["content_sha256"] = "0" * 64
    assert not _inspect(output, "三视图").retryable


def test_symmetry_does_not_prove_missing_orientation(tmp_path):
    output = _sheet(tmp_path, "arrow", count=2)
    path = Path(output.file_path)
    with Image.open(path) as image:
        rotated = image.transpose(Image.Transpose.ROTATE_90)
    rotated.save(path)
    output.metadata["content_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert not _inspect(output, "One sheet, two distinct views.").retryable


def test_review_requests_positive_pixel_evidence_before_the_overall_verdict():
    prompt = _inspection_prompt({"user_input": "Put a separate action in each panel."})
    schema = prompt.split("Return keys: ")[1]
    assert schema.index('"required_content"') < schema.index('"status":"pass|warning')
    assert "one-to-one" in prompt and "uncertain" in prompt
