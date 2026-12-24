"""One authorized source, complementary appearance cues, no re-use of staging."""
from copy import deepcopy
import hashlib
from pathlib import Path

from PIL import Image, ImageChops
import pytest

from alchemy_creative_agent_3_0.app.generation_router import ProductionImageGenerationProvider, McpMaterializationProvider
from alchemy_creative_agent_3_0.app.reference_input_plan import ReferenceInputPlan
from alchemy_creative_agent_3_0.tests.test_v3_doc322_reference_plan import request_for


def setup_request(tmp_path, monkeypatch, *, size=(320, 480), mode="auto_first_formal",
                  bridge=False, enabled=True, image=None):
    from app.config import settings
    monkeypatch.setattr(settings, "media_storage_root", tmp_path)
    path = tmp_path / "original.png"
    if image is None:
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
def test_already_frozen_v1_keeps_the_same_bytes_on_resume(tmp_path, monkeypatch, size, bridge):
    from alchemy_creative_agent_3_0.app.reference_input_plan import digest

    req, path = setup_request(tmp_path, monkeypatch, size=size, bridge=bridge)
    plan = req.metadata["reference_input_plan"]
    plan.pop("plan_digest")
    plan["selection_policy"] = "suite_camera_ownership_v1"
    plan["plan_digest"] = digest(plan)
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


@pytest.mark.parametrize("channel,size,boxes", [
    ("identity_geometry", (300, 500), [[540, 90, 1000, 750], [620, 180, 1000, 420]]),
    ("product_identity", (500, 300), [[0, 200, 530, 940], [40, 300, 310, 620]]),
    ("style_finish", (400, 400), [[100, 100, 450, 600], [650, 480, 960, 900]]),
])
@pytest.mark.parametrize("bridge", [True, False])
def test_local_evidence_keeps_authorized_details_without_stage(tmp_path, monkeypatch, channel, size, boxes, bridge):
    from io import BytesIO
    from alchemy_creative_agent_3_0.app.generation_router.suite_reference import appearance_views

    # The border is the old stage. It is outside the requested local windows.
    im = Image.new("RGB", size, "magenta")
    colors = ("red", "blue")

    def rect(row):
        return tuple(round(x * size[i % 2] / 1000) for i, x in enumerate(row))

    for box, color in zip(boxes, colors):
        im.paste(color, rect(box))
    live, _ = setup_request(tmp_path, monkeypatch, image=im, bridge=bridge)
    frozen = live.metadata["reference_input_plan"]
    md = live.generation_plan.metadata
    brain = md["llm_brain"]
    brain["visual_task_profile"]["reference_channel_ownership_intent"]["reference_owned_channels"] = [channel]
    brain["image_set_plan"] = {"continuity_regions": boxes}
    for cls in (ProductionImageGenerationProvider, McpMaterializationProvider):
        asset, receipt = materialize(live, cls, monkeypatch)
        assert receipt["physical_provider_reference_count"] == 1
        rep, = receipt["representations"]
        assert rep["source_asset_id"] == "origin" and rep["selected_representation"] == "suite_local_details_v2"
        assert ("content_sha256" in rep) != bridge
        content = Path(asset["file_path"]).read_bytes()
        assert content == appearance_views(frozen, regions=boxes, read_only=True)
        with Image.open(BytesIO(content)) as out:
            values = {v for _, v in out.getcolors()}
            assert (255, 0, 255) not in values
            assert {(255, 0, 0), (0, 0, 255)} <= values
    brain["image_set_plan"] = {"continuity_regions": list(reversed(boxes))}
    changed, _ = materialize(live, ProductionImageGenerationProvider, monkeypatch)
    assert changed["file_path"] != asset["file_path"]
    assert Path(asset["file_path"]).read_bytes() == content


def test_absent_or_unusable_regions_do_not_restore_the_old_frame_or_block_work(tmp_path, monkeypatch):
    from alchemy_creative_agent_3_0.app.llm_brain.contracts import BrainImageSetPlan
    req, path = setup_request(tmp_path, monkeypatch, size=(320, 480))
    brain = req.generation_plan.metadata["llm_brain"]
    outputs = set()
    for raw in (None, [], "path", [None], [[0, 0, 1000, 1000]]*2, [[0, 8, 6, 4]]*2,
                [[0, 0, 120, True], [120, 80, 260, 300]], [[-10, 0, 300, 300]]*2):
        parsed = BrainImageSetPlan(set_goal="continue", continuity_regions=raw)
        assert "continuity_regions" not in parsed.model_dump()
        brain["image_set_plan"] = {"continuity_regions": raw}
        file, receipt = materialize(req, ProductionImageGenerationProvider, monkeypatch)
        assert receipt["representations"][0]["selected_representation"] == "suite_local_details_v2"
        outputs.add(file["file_path"])
    assert len(outputs) == 1 and str(path) not in outputs
    with Image.open(outputs.pop()) as image:
        assert image.getchannel("R").getextrema() == (0, 255)


@pytest.mark.parametrize("hints", [[], [[100, 100, 400, 400], [101, 101, 401, 401]]])
def test_fallback_preserves_geometry_across_seams_without_the_old_layout(tmp_path, monkeypatch, hints):
    # Four landmarks straddle the seams. The second example has two normalized
    # windows that collapse to the very same crop on this source.
    src = Image.new("RGB", (200, 200), "white")
    for x in (65, 135):
        for y in (65, 135):
            src.putpixel((x, y), (0, 0, 0))
    req, _ = setup_request(tmp_path, monkeypatch, image=src)
    req.generation_plan.metadata["llm_brain"]["image_set_plan"] = {"continuity_regions": hints}
    file, receipt = materialize(req, ProductionImageGenerationProvider, monkeypatch)
    assert receipt["physical_provider_reference_count"] == 1
    with Image.open(file["file_path"]) as sheet:
        dark = {(x, y) for y in range(sheet.height) for x in range(sheet.width)
                if sheet.getpixel((x, y)) == (0, 0, 0)}
        assert any({(x + 70, y), (x, y + 70), (x + 70, y + 70)} <= dark for x, y in dark)
        assert sheet.size != src.size and sheet.getpixel((0, 0)) == (128, 128, 128)
