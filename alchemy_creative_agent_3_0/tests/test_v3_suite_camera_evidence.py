"""One authorized source, complementary appearance cues, no re-use of staging."""
from copy import deepcopy
import hashlib
from pathlib import Path

from PIL import Image, ImageChops
import pytest

from alchemy_creative_agent_3_0.app.generation_router import ProductionImageGenerationProvider, McpMaterializationProvider
from alchemy_creative_agent_3_0.app.reference_input_plan import ReferenceInputPlan
from alchemy_creative_agent_3_0.tests.test_v3_doc322_reference_plan import request_for


def setup_request(tmp_path, monkeypatch, *, size=(320, 480), mode="auto_first_formal", bridge=False, enabled=True):
    from app.config import settings
    monkeypatch.setattr(settings, "media_storage_root", tmp_path)
    path = tmp_path / "original.png"
    image = Image.linear_gradient("L").resize(size).convert("RGB")
    image.save(path)
    ref = dict(asset_id="origin", output_id="o", source_type="continuity_anchor",
               file_path=str(path), mime_type="image/png", role="continuity_reference")
    anchor = dict(binding_id="bound", binding_mode=mode, reference=ref, output_id="o")
    plan = ReferenceInputPlan.freeze(
        job_id="job_test", project_id="project_test", mode="standard", inputs=[],
        anchor_snapshot={"state": "active", "version": 1, "active_continuity_anchor": anchor},
        no_image_sha=bridge, suite_continuation=enabled)
    req = request_for(plan)
    req.generation_plan.metadata.update({
        "template_id": "general_template", "scenario_id": "general_creative",
        "variation_mode_binding": {"effective_mode": "delivery_suite"},
        "visual_cluster": {"resolved_reference_policy_package": {
            "applies": True, "effective_channel_owners": {"camera_composition": "current_prompt"}}},
        "llm_brain": {"visual_task_profile": {"reference_channel_ownership_intent": {
            "applicability": "applicable", "decision_owner": "remote_brain",
            "reference_owned_channels": ["identity_geometry"],
            "current_request_owned_channels": ["camera_composition"]}}},
    })
    return req, path


def materialize(req, cls, monkeypatch):
    provider = cls.__new__(cls)
    monkeypatch.setattr(provider, "_reference_technical_admission", lambda path: (True, "accepted"))
    monkeypatch.setattr(provider, "_reference_capacity_limit", lambda request, refs: 1)
    monkeypatch.setattr(provider, "_reference_truth_package", lambda *a, **k: {})
    assets = provider._asset_plan(req, provider._reference_assets(req))
    provider._bind_reference_materialization_receipt(req, assets)
    files = provider._materialized_provider_reference_assets(assets)
    assert len(files) == 1
    return files[0], assets["reference_input_plan_receipt"]


@pytest.mark.parametrize("bridge", [True, False])
@pytest.mark.parametrize("size", [(320, 480), (512, 256), (301, 301)])
def test_one_lossless_appearance_source_without_the_original_camera_frame(tmp_path, monkeypatch, size, bridge):
    req, path = setup_request(tmp_path, monkeypatch, size=size, bridge=bridge)
    original = path.read_bytes()
    frozen = deepcopy(req.metadata["reference_input_plan"])
    seen = []
    for cls in (ProductionImageGenerationProvider, McpMaterializationProvider):
        file, receipt = materialize(req, cls, monkeypatch)
        assert receipt["physical_provider_reference_count"] == receipt["derived_evidence_count"] == 1
        assert file["source_asset_id"] == "origin" and file["provider_reference_derivative"]
        out = Path(file["file_path"])
        assert out != path and seen in ([], [out])
        seen.append(out)
        rep, = receipt["representations"]
        assert rep["selected_representation"] == "suite_appearance_views_v1"
        if bridge:
            assert "content_sha256" not in rep
        else:
            assert rep["content_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
        with Image.open(path) as src, Image.open(out) as evidence:
            w, h = src.size
            assert evidence.size != size
            # Every source pixel is retained, including edge content and the shared centre.
            if h >= w:
                d = evidence.height
                assert h / 2 < d < h
                regions = [(0, 0, w, d), (0, h-d, w, h)]
            else:
                d = evidence.width
                assert w / 2 < d < w
                regions = [(0, 0, d, h), (w-d, 0, w, h)]
            for i, rect in enumerate(regions):
                piece = src.crop(rect)
                x, y = (0, 0) if not i else (evidence.width-piece.width, evidence.height-piece.height)
                assert not ImageChops.difference(piece, evidence.crop((x,y,x+piece.width,y+piece.height))).getbbox()
    assert path.read_bytes() == original and req.metadata["reference_input_plan"] == frozen


@pytest.mark.parametrize("case", [
    "locked", "explicit_lock", "conflict", "invalid", "manual", "legacy",
    "unknown", "ambiguous", "other_mode", "other_template",
])
def test_never_restage_a_locked_or_unresolved_source(tmp_path, monkeypatch, case):
    req, path = setup_request(tmp_path, monkeypatch, mode="manual" if case == "manual" else "auto_first_formal",
                              enabled=case != "legacy")
    md = req.generation_plan.metadata
    if case == "locked":
        md["visual_cluster"]["resolved_reference_policy_package"]["effective_channel_owners"]["camera_composition"] = "reference:origin:hard"
    if case == "explicit_lock":
        md["visual_cluster"]["resolved_reference_policy_package"]["policies"] = [{"explicit_user_locks": ["camera_composition"]}]
    if case == "conflict":
        md["llm_brain"]["visual_task_profile"]["reference_channel_ownership_intent"]["reference_owned_channels"].append("camera_composition")
    if case == "invalid":
        md["llm_brain"]["visual_task_profile"] = "unknown"
    if case == "unknown":
        md.pop("llm_brain")
    if case == "ambiguous":
        md["llm_brain"]["visual_task_profile"]["reference_channel_ownership_intent"]["applicability"] = "ambiguous"
    if case == "other_mode":
        md["variation_mode_binding"]["effective_mode"] = "selection_candidates"
    if case == "other_template":
        md["template_id"] = "ecommerce_template"
    file, receipt = materialize(req, ProductionImageGenerationProvider, monkeypatch)
    assert file["file_path"] == str(path) and not receipt["derived_evidence_count"]


def test_direct_sources_do_not_authorize_automatic_reframing(tmp_path, monkeypatch):
    req, _ = setup_request(tmp_path, monkeypatch)
    previous = req.metadata["reference_input_plan"]
    upload = tmp_path / "user.png"
    Image.new("RGB", (320, 480), "red").save(upload)
    plan = ReferenceInputPlan.freeze(
        job_id="job_test", project_id="project_test", mode="standard", suite_continuation=True,
        inputs=[dict(asset_id="upload", file_path=str(upload), role="style_reference", mime_type="image/png")],
        anchor_snapshot=dict(state="active", version=1, active_continuity_anchor=previous["continuity_anchor"]))
    assert plan.as_dict()["selection_policy"] == "mode_scoped_inputs_plus_single_continuity_anchor"
    assert len(plan.references()) == 2


def test_unavailable_cache_keeps_required_source_and_invalid_cache_is_rebuilt(tmp_path, monkeypatch):
    req, path = setup_request(tmp_path, monkeypatch)
    file, _ = materialize(req, ProductionImageGenerationProvider, monkeypatch)
    cache = Path(file["file_path"])
    assert cache != path
    content = cache.read_bytes()
    cache.write_bytes(b"partial")
    rebuilt, _ = materialize(req, ProductionImageGenerationProvider, monkeypatch)
    assert Path(rebuilt["file_path"]).read_bytes() == content
    from app.config import settings
    monkeypatch.setattr(settings, "media_storage_root", path)
    original, receipt = materialize(req, ProductionImageGenerationProvider, monkeypatch)
    assert original["file_path"] == str(path) and receipt["derived_evidence_count"] == 0
