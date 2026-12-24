"""General suite continuation: plans are not observations."""
import json
from types import SimpleNamespace as NS

import pytest
from PIL import Image

from alchemy_creative_agent_3_0.app.llm_brain.adapter import V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.llm_brain.contracts import BrainRunRequest
from alchemy_creative_agent_3_0.app.llm_brain.prompts import (
    _first_suite_anchor_shot_instruction, build_remote_payload, build_anthropic_structured_output,
)
from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainPromptContractInvalid
from alchemy_creative_agent_3_0.app.scenario_runtime.contracts import ScenarioRuntimeRequest
from alchemy_creative_agent_3_0.app.scenario_runtime.runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.mode_role_director import ModeAwareRoleDirector
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import GeneratedOutputResolution
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector import VisionOutputInspector
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.quality_review import OutputQualityReviewMerger
from alchemy_creative_agent_3_0.app.variation_history import validate_variation_elements
from alchemy_creative_agent_3_0.app.project_mode.service import V3ProjectModeService
from alchemy_creative_agent_3_0.app.suite_evidence import (
    brain_content, comparison_images, comparison_window, read_comparison, suite_scope, verified_shots,
)

MODE = "delivery_suite"
OBSERVED = {"viewpoint": "front", "pose": "straight_arm", "framing": "medium"}
KEYS = {"project_id": "project", "veyra_user_id": 7, "effective_variation_mode": MODE,
        "template_id": "general_template"}


@pytest.mark.parametrize("brief", [
    "只露右半张脸，直视镜头，保持极近特写和原服装。",
    "Keep the product label legible, original packaging and same studio.",
    "固定海岸线和画幅，继续拍同一场风暴。",
])
def test_bound_suite_separates_continuity_from_inherited_composition(tmp_path, brief, monkeypatch):
    from alchemy_creative_agent_3_0.tests.test_v3_doc322_project_workflow import _general_project, create_source

    handlers, project, _, _ = _general_project(tmp_path)
    first, original = create_source(handlers, project)
    service = handlers.project_service
    pid = project["project_id"]
    service._maybe_claim_continuity_anchor(pid, first.job_id)

    def create(mode):
        created = handlers.post_project_job(pid, {
            "user_input": brief, "metadata": {"variation_mode": mode, "variation_mode_override": mode,
                                               "variation_mode_source": "manual", "requested_image_count": 2},
        })
        return handlers.service.get_job_record(created["job_id"]).request

    req = create(MODE)
    assert req.user_input == brief
    plan = req.metadata["reference_input_plan"]
    assert plan["selection_policy"] == "suite_camera_ownership_v2"
    assert plan["continuity_anchor"]["output_id"] == original.output_id
    assert plan["physical_provider_reference_count"] == 1
    ctx = req.metadata["project_context_snapshot"]
    assert ctx["general_suite_role_plan"]["metadata"]["retained_variation_history"]["delivered_shots"]
    for ref in [*ctx["selected_visual_references"], *ctx["strong_reference_bindings"],
                ctx["strong_reference_continuation_plan"]]:
        assert "style" in ref["lock_targets"] and "composition" not in ref["lock_targets"]
    for item in [*ctx["identity_lock_profiles"], *ctx["project_identity_anchors"],
                 ctx["strong_reference_continuation_plan"]]:
        assert "style, composition, palette" not in json.dumps(item)
    other = create("selection_candidates").metadata["project_context_snapshot"]
    assert "composition" in other["selected_visual_references"][0]["lock_targets"]

    resolve = service.reference_channel_policy_module.resolve

    def locked_camera(**kwargs):
        policy = resolve(**kwargs)
        policy.effective_channel_owners["camera_composition"] = f"reference:{original.output_id}:hard"
        return policy

    monkeypatch.setattr(service.reference_channel_policy_module, "resolve", locked_camera)
    fixed = create(MODE).metadata["project_context_snapshot"]
    assert "composition" in fixed["strong_reference_continuation_plan"]["lock_targets"]


def history(records, inspections, *, final_ids=None, return_plan=False, count=2):
    svc = V3ProjectModeService.__new__(V3ProjectModeService)
    ids = [r.output_id for r in records]
    status = NS(status="generated", metadata={
        "final_delivery": {"delivery_gate_applies": True, "automatic_delivery_available": True},
        "post_generation_review": {"recommended_output_ids": ids if final_ids is None else final_ids},
    })
    result = NS(metadata={"post_generation_review_package": {"inspections": inspections}})
    svc.product_service = NS(
        output_store=NS(list_by_job=lambda j: records), get_job=lambda j: status,
        get_job_read_snapshot=lambda j: (status, NS(generation_result=result)),
    )
    plan = svc._project_general_suite_role_plan(
        project=NS(project_id="project", metadata={"veyra_user_id": 7}, job_ids=["j"],
                   selected_output_refs=[], selected_output_states=[]),
        template_id="general_template", continuation_instruction="Same subject",
        metadata={"variation_mode": MODE, "variation_mode_source": "manual", "requested_image_count": count},
        include_creative_history=True,
    )
    return plan if return_plan else plan["metadata"]["retained_variation_history"]


@pytest.mark.parametrize("source_mode,brief", [
    ("selection_candidates", "保持单眼入画和原来的近景构图，目光看向镜头。"),
    ("creative_exploration", "Keep the same package design and backdrop, with the label readable."),
    ("format_layout_adaptation", "固定机位和地平线，继续拍摄同一片海岸。"),
])
def test_general_suite_resumes_visible_deliveries_across_modes(tmp_path, source_mode, brief):
    def frame(name, slot, created, **extra):
        md = {**KEYS, "effective_variation_mode": source_mode, "output_index": created,
              "mode_role_recipe": {"index": slot, "role_key": "other_role", "metadata": {"mode": source_mode}},
              **extra}
        path = tmp_path / (name + ".png")
        Image.new("RGB", (6, 6), (30 * created, 5, 20)).save(path)
        return NS(output_id=name, job_id="j", created_at=str(created), preview_url="/images/" + name,
                  thumbnail_path=str(path), metadata=md)

    # The retry that won slot one was written last. Neither the rejected
    # original nor another template's result is a frame of this suite.
    records = [frame("loser", 1, 1), frame("second", 2, 2), frame("winner", 1, 3),
               frame("foreign", 3, 4, template_id="ecommerce_template"),
               frame("owner", 4, 5, veyra_user_id=8), frame("project", 5, 6, project_id="other"),
               frame("unknown", 6, 7, effective_variation_mode="unrelated")]
    plan = history(records, [], final_ids=[r.output_id for r in records[1:]], return_plan=True)
    assert plan["metadata"]["completed_role_keys"] == []
    past = plan["metadata"]["retained_variation_history"]
    assert [r["output_id"] for r in past["delivered_shots"]] == ["winner", "second"]
    md = bind_suite(plan, brief).metadata
    assert md["variation_execution_contract"]["outputs"][0]["output_purpose"] != "primary_presentation"
    store = NS(get_output={r.output_id: r for r in records}.get)
    with suite_scope(store, md):
        for stage in ("plan", "provider_prompt_finalize"):
            req = NS(stage=stage, scenario_id="general_creative", template_id="general_template")
            parts = brain_content(req, "{}", "responses")
            assert len(parts) == 3
            assert "prior deliveries" in json.loads(parts[0]["text"])["suite_comparison_only"]
            if stage == "plan":
                assert "Output 1 is the next unused shot" in parts[0]["text"]
    assert not comparison_images(store, dict(md, veyra_user_id=8))


@pytest.mark.parametrize("mode", ["manual_review", "failed_after_retry", "retry_recommended"])
def test_review_only_batch_is_seen_without_giving_delivery_credit(tmp_path, mode):
    def frame(key, index, **extra):
        path = tmp_path / (key + ".png")
        Image.new("RGB", (8, 8), (index, 0, 0)).save(path)
        return NS(output_id=key, job_id="j", created_at=str(index), preview_url="/images/" + key,
                  thumbnail_path=str(path), metadata={**KEYS, "review_status": mode, "mode_role_recipe": {
                      "role_key": "alternate_angle", "index": index}, **extra})

    records = [frame("first", 1), frame("second", 2), frame("foreign", 3, veyra_user_id=8),
               frame("unrelated", 4, template_id="ecommerce_template"), frame("other", 5, project_id="other")]
    plan = history(records, [], final_ids=[], return_plan=True)
    meta = plan["metadata"]
    past = meta["retained_variation_history"]
    assert plan["roles"][0]["label"] != "cover_hero"
    assert not past.get("delivered_shots") and not past["used"] and not meta["completed_role_keys"]
    assert [s["output_id"] for s in past["comparison_shots"]] == ["first", "second"]
    assert "comparison_shots" not in json.dumps(V3ProjectModeService._public_safe_projection(plan))
    md = bind_suite(plan).metadata
    assert md["variation_execution_contract"]["outputs"][0]["output_purpose"] != "primary_presentation"
    store = NS(get_output={r.output_id: r for r in records}.get)
    assert not comparison_images(store, md)
    with suite_scope(store, md):
        for stage in ("plan", "provider_prompt_finalize"):
            req = NS(stage=stage, scenario_id="general_creative", template_id="general_template")
            parts = brain_content(req, "{}", "responses")
            assert len(parts) == 3 and "comparison only" in parts[0]["text"]
            assert "not approvals" in parts[0]["text"]


def test_mixed_review_history_is_private_and_never_counts_as_delivery(tmp_path):
    path = tmp_path / "image.png"
    Image.new("RGB", (8, 8)).save(path)
    def output(key, slot, **fields):
        return NS(output_id=key, job_id="j", created_at=key, preview_url="/images/" + key,
                  thumbnail_path=str(path), metadata={**KEYS, **fields, "mode_role_recipe": {
                      "role_key": key, "index": slot}})
    records = [output("attempt", 1, delivery_preferred_output=False), output("chosen", 1),
               output("manual", 2), output("unreviewed", 3)]
    review = dict(job_id="j", output_id="manual", status="manual_review", verification_state="unverified")
    meta = history(records, [review], final_ids=["chosen"], return_plan=True)["metadata"]
    assert meta["completed_role_keys"] == ["chosen"]
    past = meta["retained_variation_history"]
    assert [s["output_id"] for s in past["delivered_shots"]] == ["chosen"]
    assert [s["output_id"] for s in past["comparison_shots"]] == ["chosen", "attempt", "manual"]
    assert not past["used"]
    past_request = BrainRunRequest(user_input="Repeat only the product, with a different shot.",
        stage="provider_prompt_finalize", scenario_id="general_creative", template_id="general_template",
        requested_image_count=1, metadata={"canonical_prompt_context": {"retained_variation_history": {
            "mode": MODE, "comparison_shots": [{"output_id": "private-key"}]}}})
    payload = build_remote_payload(past_request)
    assert "private-key" not in payload and "Output 1 is the next unused shot" in payload


def test_recent_rejected_attempts_and_previous_openers_share_the_bounded_window():
    rows = [{"output_id": f"{j}-{i}", "job_id": j, "comparison_only": j >= 3,
             "alternate": i >= 2} for j in range(5) for i in range(4)]
    chosen = comparison_window(rows, "1-1")
    assert len(chosen) == 6
    assert {"0-0", "1-1", "3-0", "4-0", "4-1"}.issubset({r["output_id"] for r in chosen})


def test_recent_batches_keep_siblings_and_attempt_positions_on_all_planning_wires(tmp_path):
    import base64
    from io import BytesIO

    # Two successive pairs share the same physical setup. The older opener
    # and an unselected first attempt must not displace the penultimate pair.
    records, rows = {}, []
    for i, (batch, slot) in enumerate([(1, 1), (1, 2), (2, 1), (2, 2), (3, 1),
                                       (4, 1), (4, 1), (4, 2), (5, 1), (5, 2)]):
        key = f"private-image-{i}"
        path = tmp_path / (key + ".png")
        Image.new("L", (42, 76), 12 + i * 23).save(path)
        job = f"private-job-{batch}"
        meta = {**KEYS, "mode_role_recipe": {"index": slot, "role_key": "private-role"},
                "final_provider_prompt": "private-plan"}
        if i == 7:
            meta.pop("mode_role_recipe")
            meta["output_index"] = slot
        if i == 1:
            meta["asset_metadata"] = {"mode_role_recipe": meta.pop("mode_role_recipe")}
            meta["output_index"] = 3  # Storage order after a replacement, not the original slot.
        records[key] = NS(output_id=key, job_id=job, metadata=meta, thumbnail_path=str(path))
        rows.append({"job_id": job, "output_id": key, "observed": {**OBSERVED, "note": "private-note"},
                     "comparison_only": i == 6, "alternate": i == 6})
    plan = {"metadata": {"retained_variation_history": {"mode": MODE, "comparison_shots": rows}}}
    md = {**KEYS, "reference_input_plan": {"continuity_anchor": {"output_id": rows[0]["output_id"]}},
          "project_context_snapshot": {"general_suite_role_plan": plan}}
    with suite_scope(NS(get_output=records.get), md):
        for stage in ("plan", "provider_prompt_finalize"):
            req = NS(stage=stage, scenario_id="general_creative", template_id="general_template")
            for wire in ("responses", "chat", "anthropic"):
                parts = brain_content(req, "{}", wire)
                body = json.loads(parts[0]["text"])
                groups = body["suite_batches"]
                assert len(parts) == 7 and len(groups) == 5 and "private-" not in parts[0]["text"]
                assert [[item["slot"] for item in group] for group in groups] == [
                    [1, 2], [1, 2], [1], [1, 1, 2], [1, 2]]
                assert [s["frame"] for group in groups[-2:] for s in group] == [2, 6, 3, 4, 5]
                assert groups[-2][1] == {"frame": 6, "tile": 5, "slot": 1, "undelivered": True}
                assert groups[0][1] == {"frame": 6, "tile": 1, "slot": 2, "observed": OBSERVED}
                assert groups[-2][0]["observed"] == groups[-1][0]["observed"] == OBSERVED
                assert "Frame 1 shows" in body["suite_comparison_only"]
                # Check frame numbers against the actual payload, not the input order.
                for frame, index in enumerate((0, 5, 7, 8, 9), 1):
                    part = parts[frame]
                    data = (part["source"]["data"] if wire == "anthropic" else
                            (part["image_url"] if wire == "responses" else part["image_url"]["url"]).split(",")[1])
                    with Image.open(BytesIO(base64.b64decode(data))) as im:
                        assert abs(im.convert("L").getpixel((0, 0)) - (12 + index * 23)) <= 2
        req.stage = "provider_prompt_human_naturalness_resign"
        assert "suite_batches" not in brain_content(req, "{}", "responses")[0]["text"]
    assert brain_content(req, "{}", "responses") == "{}"


@pytest.mark.parametrize("brief", [
    "右半张脸极近特写，只露一只眼，保持直视与同一造型。",
    "Keep the camera fixed, the same vessel, its logo and the studio.",
    "同一海岸，锁定地平线、视角和画幅，继续记录风暴。",
    "Repeat this exact view and pose. Edit only the date.",
])
def test_plan_resolves_remaining_freedom_from_visible_history_without_new_response_fields(tmp_path, brief):
    path = tmp_path / "image.png"
    Image.new("RGB", (64, 96)).save(path)
    row = {"job_id": "private-job", "output_id": "private-output"}
    store = NS(get_output=lambda k: NS(**row, metadata=KEYS, thumbnail_path=str(path)))
    history = {"mode": MODE, "delivered_shots": [row]}
    plan = {"metadata": {"retained_variation_history": history}}
    md = {**KEYS, "project_context_snapshot": {"general_suite_role_plan": plan}}
    req = BrainRunRequest(user_input=brief, stage="plan", scenario_id="general_creative",
                          template_id="general_template", requested_image_count=1, metadata={"require_real_images": True})
    schema = json.loads(build_remote_payload(req))["return_schema"]
    with suite_scope(store, md):
        data = json.loads(brain_content(req, build_remote_payload(req), "responses")[0]["text"])
        assert data["user_input"] == brief and data["return_schema"] == schema
        assert data["suite_batches"] == [[{"frame": 1}]]  # No guessed slot or pose on legacy images.
        instruction = data["suite_comparison_only"]
        assert "camera height" in instruction and "primary subject" in instruction
        assert "same sequence" in instruction and "fixed crop" in instruction
        assert "fully locked" in instruction and "composition_rules" in instruction
        assert "private-" not in json.dumps(data)
        req.template_id = "ecommerce_template"
        assert brain_content(req, "{}", "responses") == "{}"


def test_planner_can_only_localize_the_admitted_automatic_anchor(tmp_path):
    from alchemy_creative_agent_3_0.app.llm_brain.contracts import BrainImageSetPlan
    from alchemy_creative_agent_3_0.app.llm_brain.prompt_policy import build_brain_source_projection
    from alchemy_creative_agent_3_0.app.reference_input_plan import SUITE_CAMERA_POLICY

    img = tmp_path / "thumb.png"
    Image.new("RGB", (100, 150)).save(img)
    store = NS(get_output=lambda key: NS(output_id=key, job_id="j", metadata=KEYS, thumbnail_path=str(img)))
    anchor = {"job_id": "j", "output_id": "authorized"}
    history = {"mode": MODE, "comparison_shots": [
        {"job_id": "j", "output_id": "rejected", "comparison_only": True}, anchor]}
    md = {**KEYS, "reference_input_plan": {"continuity_anchor": anchor, "selection_policy": SUITE_CAMERA_POLICY},
          "project_context_snapshot": {"general_suite_role_plan": {"metadata": {"retained_variation_history": history}}}}
    req = BrainRunRequest(user_input="Keep the face and outfit, change the viewpoint.", stage="plan",
                          template_id="general_template", scenario_id="general_creative",
                          metadata={"require_real_images": True})
    with suite_scope(store, md):
        content = build_remote_payload(req)
        assert "continuity_regions" in json.loads(content)["return_schema"]["image_set_plan"]
        schema = build_anthropic_structured_output(req)[1]["schema"]["properties"]["image_set_plan"]
        assert schema["properties"]["continuity_regions"]["items"]["items"]["type"] == "integer"
        assert "continuity_regions" not in schema["required"]
        for wire in ("anthropic", "chat", "responses"):
            msg = brain_content(req, content, wire)[0]["text"]
            assert "use only frame 2" in msg and "not approvals" in msg
        assert "continuity_regions" not in build_remote_payload(req.model_copy(update={"template_id":"ecommerce_template"}))
    assert "continuity_regions" not in build_remote_payload(req)
    for target in (dict(anchor, output_id="rejected"), dict(anchor, output_id="missing")):
        md["reference_input_plan"]["continuity_anchor"] = target
        with suite_scope(store, md):
            assert "continuity_regions" not in build_remote_payload(req)

    coords = [[0, 150, 520, 720], [40, 250, 420, 410]]
    result = BrainImageSetPlan(set_goal="continue", continuity_regions=coords, shot_plan=["first", "second"])
    raw = result.model_dump(mode="json")
    assert raw["continuity_regions"] == coords
    assert "continuity_regions" not in json.dumps(V3ProjectModeService._public_safe_projection(raw))
    projection = build_brain_source_projection(prompt_guidance={}, image_set_plan=raw, requested_image_count=2)
    assert "continuity_regions" not in json.dumps(projection)
    assert raw["continuity_regions"] == coords


def test_long_project_protects_opener_active_anchor_and_recent_shots_within_budget(tmp_path):
    from alchemy_creative_agent_3_0.app.suite_evidence import PLANNING_WINDOW

    rows = [{"output_id": f"{j}-{i}", "job_id": str(j), "comparison_only": i == 2 or j % 3 == 1,
             "alternate": i == 2} for j in range(40) for i in range(3)]
    chosen = comparison_window(rows, "11-1", limit=PLANNING_WINDOW, planning=True)
    assert len(chosen) == PLANNING_WINDOW >= 24
    assert {"0-0", "11-1", "38-0", "38-1", "39-0", "39-1"}.issubset({r["output_id"] for r in chosen})
    path = tmp_path / "preview.png"
    Image.new("RGB", (48, 80)).save(path)
    store = NS(get_output=lambda key: NS(output_id=key, job_id=key.split("-")[0],
                                         metadata=KEYS, thumbnail_path=str(path)))
    plan = {"metadata": {"retained_variation_history": {"mode": MODE, "comparison_shots": chosen}}}
    md = {**KEYS, "reference_input_plan": {"continuity_anchor": {"output_id": "11-1"}},
          "project_context_snapshot": {"general_suite_role_plan": plan}}
    with suite_scope(store, md):
        req = NS(stage="provider_prompt_finalize", scenario_id="general_creative", template_id="general_template")
        parts = brain_content(req, "{}", "responses")
    assert len(parts) == 7 and f"{PLANNING_WINDOW-5} separate" in parts[0]["text"] and "Frame 2 shows" in parts[0]["text"]


@pytest.mark.parametrize("count", [15, 24])
def test_overflow_compares_review_attempts_without_adding_renderer_inputs(tmp_path, count):
    import base64
    from io import BytesIO

    records = {}
    for i in range(count):
        key = f"private-attempt-{i:02d}"
        path = tmp_path / (key + ".png")
        Image.new("RGB", (64, 100), (5 + 10 * i,) * 3).save(path)
        records[key] = NS(output_id=key, job_id="j", created_at=key, preview_url="/images/" + key,
                          thumbnail_path=str(path), metadata={**KEYS, "output_index": i + 1,
                                                              "delivery_preferred_output": i < 12})
    opener = next(iter(records))
    plan = history(list(records.values()), [], final_ids=[opener], return_plan=True)
    store = NS(get_output=records.get)
    raw = plan["metadata"]["retained_variation_history"]
    assert len(raw["comparison_shots"]) == count
    assert len(raw["delivered_shots"]) == 1
    md = {**KEYS, "reference_input_plan": {"continuity_anchor": {"output_id": opener}},
          "project_context_snapshot": {"general_suite_role_plan": plan}}
    assert len(comparison_images(store, md)) == 1
    request = NS(stage="plan", scenario_id="general_creative", template_id="general_template")
    with suite_scope(store, md):
        parts = brain_content(request, "{}", "responses")
    assert len(parts) == 7
    guidance = parts[0]["text"]
    assert "Frame 1" in guidance and f"{count - 5} separate" in guidance and "private-attempt" not in guidance
    # Each source has a unique grey value. Check the actual transmitted pixels.
    colors = set()
    for part in parts[1:]:
        with Image.open(BytesIO(base64.b64decode(part["image_url"].split(",", 1)[1]))) as image:
            assert max(image.size) <= 768
            colors.update(c for c, n in enumerate(image.convert("L").histogram()) if n >= 256)
    assert all(any(abs(c - (5 + 10 * i)) <= 2 for c in colors) for i in range(count))
    records[f"private-attempt-{count - 1}"].metadata["veyra_user_id"] = 9
    with suite_scope(store, md):
        remaining = brain_content(request, "{}", "responses")
    assert f"{count - 6} separate" in remaining[0]["text"]
    assert all(r["output_id"] == opener for r in raw["delivered_shots"])


def test_single_addition_has_no_cover_instruction_in_project_brief():
    prior = NS(output_id="old", job_id="j", created_at="1", preview_url="/images/old", metadata=KEYS)
    fresh = history([], [], count=1, return_plan=True)
    assert fresh["roles"][0]["label"] == "cover_hero"
    plan = history([prior], [], count=1, return_plan=True)
    assert plan["roles"][0]["label"] != "cover_hero"
    assert "cover" not in plan["prompt_additions"][0].lower()
    assert bind_suite(plan, count=1).metadata["effective_variation_mode"] == MODE


@pytest.mark.parametrize("subject", ["generic", "character", "product"])
def test_repeated_expansion_does_not_reissue_opener_when_catalog_wraps(subject):
    director = ModeAwareRoleDirector()
    args = dict(project_id="p", job_id="j", user_input="Continue", mode=MODE,
                scenario_id="general_creative", template_id="general_template", subject_type=subject)
    opening = director.build(**args, requested_image_count=2).role_recipes[0].role_key
    done = []
    for count in (3, 2, 4, 6, 16):
        plan = director.build(**args, requested_image_count=count, compare_deliveries=True,
                              completed_role_keys=done)
        keys = [row.role_key for row in plan.role_recipes]
        assert len(keys) == count and not set(keys).intersection(done)
        assert all(key.split("_variant_")[0] != opening for key in keys)
        for row in plan.role_recipes:
            assert not (row.shot_family or row.camera_distance or row.angle_rule or row.crop_rule or row.scene_rule)
            assert not any(key.endswith("_lane") for key in row.metadata)
            assert "user" in row.prompt_pressure and not row.negative_pressure
        contract = director.build_variation_execution_contract(
            role_plan=plan, scenario_id="general_creative", template_id="general_template")
        assert contract is not None and len(contract.outputs) == count
        done.extend(keys)


def test_previous_plan_does_not_certify_a_view_that_was_not_delivered():
    records = [NS(output_id=oid, job_id="j", created_at=oid, preview_url=f"/images/{oid}", metadata={
        **KEYS, "mode_role_recipe": {"role_key": "alternate_angle", "metadata": {"mode": MODE}},
        "retained_variation_elements": [{"axis": "viewpoint", "value": "opposite_side"}],
    }) for oid in ("a", "b")]
    inspection = dict(output_id="a", job_id="j", verification_state="verified", mode="hybrid",
                      evidence={"provider_pixel_result_certified": True, "observed_shot": OBSERVED})
    past = history(records, [inspection, dict(inspection, output_id="b", verification_state="unverified")])
    assert past["used"] == {k: [v] for k, v in OBSERVED.items()}
    assert past["delivered_shots"][1]["observed"] == {}
    assert not _first_suite_anchor_shot_instruction(
        {"delivery_suite_generated_anchor": True, "retained_variation_history": past}, ("viewpoint",)
    )
    uncertain = dict(inspection, status="manual_review")
    assert history(records, [uncertain])["used"] == {}


def test_recent_comparisons_retain_an_older_selected_anchor_only_if_delivered():
    rows = [{"output_id": str(i)} for i in range(12)]
    assert comparison_window(rows, "0") == [rows[0], *rows[-5:]]
    assert comparison_window(rows, "removed") == [rows[0], *rows[-5:]]
    assert comparison_window(rows, "11") == [rows[0], *rows[-5:]]
    assert comparison_window(rows, "2") == [rows[0], rows[2], *rows[-4:]]
    for i, row in enumerate(rows):
        row["job_id"] = "latest" if i >= 4 else "first"
    assert comparison_window(rows, "2") == [rows[0], rows[2], rows[4], *rows[-3:]]


@pytest.mark.parametrize("wire", ["chat", "responses", "anthropic"])
def test_plan_identifies_the_bound_frame_after_unavailable_images_are_skipped(tmp_path, wire):
    Image.new("RGB", (8, 8)).save(tmp_path / "thumb.png")
    store = NS(get_output=lambda key: NS(output_id=key, job_id="job", metadata=KEYS,
                                         thumbnail_path=str(tmp_path / ("missing" if key == "lost" else "thumb.png"))))
    shots = [{"output_id": key, "job_id": "job"} for key in ("past", "lost", "private-anchor")]
    history = {"mode": MODE, "delivered_shots": shots}
    md = {**KEYS, "reference_input_plan": {"continuity_anchor": {"output_id": "private-anchor"}},
          "project_context_snapshot": {"general_suite_role_plan": {"metadata": {"retained_variation_history": history}}}}
    with suite_scope(store, md):
        for stage in ("plan", "provider_prompt_finalize"):
            req = NS(stage=stage, scenario_id="general_creative", template_id="general_template")
            parts = brain_content(req, "{}", wire)
            assert len(parts) == 3
            assert "Frame 2" in parts[0]["text"] and "private-anchor" not in parts[0]["text"]
            assert json.loads(parts[0]["text"])["suite_batches"] == [[{"frame": 1}, {"frame": 2}]]
    with suite_scope(store, {**md, "reference_input_plan": {}}):
        assert "Frame 2" not in brain_content(req, "{}", wire)[0]["text"]


@pytest.mark.parametrize("wire", ["chat", "responses", "anthropic"])
def test_pixels_private_bounded_and_only_for_general_suite(tmp_path, wire):
    Image.new("RGB", (4, 4)).save(tmp_path / "thumbnail.png")
    out = NS(output_id="a", job_id="j", metadata=KEYS, thumbnail_path=str(tmp_path / "thumbnail.png"))
    store = NS(get_output=lambda key: out)
    context = {"general_suite_role_plan": {"metadata": {"retained_variation_history": {
        "mode": MODE, "delivered_shots": [{"job_id": "j", "output_id": "a", "observed": {}}]}}}}
    metadata = {**KEYS, "project_context_snapshot": context}
    req = NS(stage="plan", scenario_id="general_creative", template_id="general_template")
    assert not comparison_images(store, dict(metadata, veyra_user_id=8))
    assert not comparison_images(store, dict(metadata, project_id="another"))
    assert not comparison_images(store, dict(metadata, effective_variation_mode="selection_candidates"))
    with suite_scope(store, metadata):
        assert len(brain_content(req, "{}", wire)) == 2
        req.stage = "provider_prompt_finalize"
        assert len(brain_content(req, "{}", wire)) == 2
        req.template_id = "ecommerce_template"
        assert brain_content(req, "{}", wire) == "{}"
    req.template_id = "general_template"
    assert brain_content(req, "{}", wire) == "{}"


def test_cross_batch_duplicate_needs_real_comparison_and_respects_locks():
    payload = {"observed_shot": OBSERVED, "suite_comparison": {
        "closest": 1, "result": "duplicate", "shared": "same front view and support",
        "difference": "minor crop only", "unmet": "new action and viewpoint",
    }}
    assert read_comparison(payload, 1)["result"] == "duplicate"
    assert not read_comparison(payload, 0)
    payload["suite_comparison"]["closest"] = 2
    assert not read_comparison(payload, 1)
    payload["suite_comparison"].update(closest=1, result="fixed")
    assert read_comparison(payload, 1)["result"] == "fixed"


@pytest.mark.parametrize("result,expected", [
    ("duplicate", "fail_retryable"), ("distinct", "pass"), ("fixed", "pass"),
    ("uncertain", "warning"), ("missing", "warning"),
])
def test_review_package_uses_pixels_not_distinct_role_labels(result, expected):
    res = GeneratedOutputResolution(resolution_id="r", output_id="o", asset_id="a", candidate_id="c",
                                    project_id="project", job_id="j", status="ready")
    payload = {"status": "pass", "confidence": .93, "observed_shot": OBSERVED,
               "suite_comparison": {"closest": 1, "result": result, "shared": "front view",
                                    "difference": "new visible side" if result == "distinct" else "tilt",
                                    "unmet": "new viewpoint" if result == "duplicate" else ""}}
    report = VisionOutputInspector()._from_provider_payload(
        res, payload, mode="hybrid", provider_name="fixture", metadata={"_suite_images": ("pixel",)})
    assert report.status == expected
    merger = OutputQualityReviewMerger()
    decisions = merger._auto_retry_decisions("j", "project", [report], max_attempts=1)
    assert decisions[0].should_retry == (result == "duplicate")
    assert report.evidence["observed_shot"] == OBSERVED
    if result == "duplicate":
        signal = merger._real_review_signal_package(job_id="j", project_id="project", inspections=[report])
        assert signal.mode_quality_status == "retryable_issue"
        assert decisions[0].reason_codes == ["role_collapse"]


def test_legacy_claim_with_missing_view_keeps_pixels_but_does_not_close_role():
    evidence = {"provider_pixel_result_certified": True, "observed_shot": OBSERVED,
                "suite_comparison": {"closest": 3, "result": "distinct", "unmet": "missing side view"}}
    inspection = dict(job_id="j", output_id="o", verification_state="verified", mode="hybrid", evidence=evidence)
    record = NS(generation_result=NS(metadata={"post_generation_review_package": {"inspections": [inspection]}}))
    assert verified_shots(record, "j")["o"] == (OBSERVED, True)
    evidence["suite_comparison"]["result"] = "fixed"
    assert verified_shots(record, "j")["o"] == (OBSERVED, False)


@pytest.mark.parametrize("finding,delta,missed,expected", [
    ("distinct", "Tighter crop and steeper table edge", "three-quarter view absent", "uncertain"),
    ("reframe_only", "Tighter crop and steeper table edge", "three-quarter view absent", "duplicate"),
    ("reframe_only", "Prop fills more of frame", "", "uncertain"),
    ("fixed", "Same requested pose", "", "fixed"),
    ("new_geometry", "Rear label and reverse overlap now visible", "", "distinct"),
    ("new_action", "Hand now releasing the tool", "", "distinct"),
    ("new_detail", "Previously hidden joint now visible", "", "distinct"),
    ("new_geometry", "Steeper foreground", "new perspective missing", "uncertain"),
])
def test_closest_delivery_controls_retry_even_with_advisory_composition(finding, delta, missed, expected):
    payload = {"status": "warning", "confidence": .91, "issue_codes": ["composition_mismatch"],
               "observed_shot": OBSERVED,
               "suite_comparison": {"closest": 3, "result": finding, "shared": "same view and contact",
                                    "difference": delta, "unmet": missed}}
    res = GeneratedOutputResolution(resolution_id="r", output_id="o", status="ready", job_id="j")
    report = VisionOutputInspector()._from_provider_payload(
        res, payload, mode="hybrid", provider_name="fixture", metadata={"_suite_images": ("a", "b", "c", "d")})
    assert report.evidence["suite_comparison"]["result"] == expected
    assert report.retryable == (expected == "duplicate")
    if report.retryable:
        assert [i["code"] for i in report.detected_issues if i["retryable"]] == ["role_collapse"]
        partial = VisionOutputInspector()._from_provider_payload(
            res, payload, mode="hybrid", provider_name="fixture",
            metadata={"_suite_images": ("a", "b", "d"), "_suite_missing": True})
        assert not partial.retryable


def bind_suite(plan, user_input="Continue the set", count=2):
    return ScenarioRuntime()._bind_initial_general_variation_contract(
        ScenarioRuntimeRequest(user_input=user_input, metadata={
            **KEYS, "requested_image_count": count, "variation_mode": MODE,
            "variation_mode_source": "manual", "resolved_scenario_id": "general_creative",
            "resolved_template_id": "general_template",
            "project_context_snapshot": {"template_id": "general_template", "general_suite_role_plan": plan},
        }),
        NS(manifest=NS(scenario_id="general_creative"), selected_mode_id=None, selected_preset_id=None),
        NS(effective_image_count=count))


@pytest.mark.parametrize("count", [2, 4, 6, 16])
def test_continuation_authorizes_real_alternatives_without_requiring_crop_or_camera_change(count):
    past = {"mode": MODE, "used": {"pose": ["standing"]}, "delivered_shots": [{"output_id": "old"}]}
    plan = {"variation_mode": MODE, "metadata": {"completed_role_keys": ["hero_subject", "detail_focus"],
            "has_generated_reference_anchor": True, "retained_variation_history": past}}
    md = bind_suite(plan, count=count).metadata
    outputs = md["variation_execution_contract"]["outputs"]
    assert len(outputs) == count
    assert all({"viewpoint", "pose"} <= set(o["variation_axes"]) for o in outputs)
    assert md["project_context_snapshot"]["general_suite_role_plan"]["metadata"]["retained_variation_history"] == past
    for axis, value in [("pose", "turning"), ("viewpoint", "profile"), ("gesture", "reaching")]:
        validate_variation_elements([{"retained_variation_elements": [{"axis": axis, "value": value}]}],
                                    past, required_axes=[set(outputs[0]["variation_axes"])])
    with pytest.raises(ValueError, match="beyond framing"):
        validate_variation_elements([{"retained_variation_elements": [{"axis": "framing", "value": "tight"}]}],
                                    past, required_axes=[{"pose", "framing"}])


@pytest.mark.parametrize("brief,axis,changes", [
    ("Keep the camera fixed. Continue photographing the dancer in the same outfit.", "pose", ("leap", "bow")),
    ("产品角度和摆放不变，继续拍摄同一套茶具。", "viewpoint", ("overhead", "side")),
    ("Keep the stage, action and lighting fixed.", "viewpoint", ("rear", "low_side")),
    ("锁定所有照片中的机位、构图和动作。", None, ("fixed arrangement", "fixed arrangement")),
])
def test_real_finalizer_routes_locks_and_unused_directions(brief, axis, changes):
    past = {"mode": MODE, "used": {"viewpoint": ["front"], "pose": ["standing"]},
            "delivered_shots": [{"output_id": "old"}]}
    plan = {"variation_mode": MODE, "metadata": {"completed_role_keys": ["hero_subject", "detail_focus"],
            "has_generated_reference_anchor": True, "retained_variation_history": past}}
    contract = bind_suite(plan, brief).metadata["variation_execution_contract"]
    req = BrainRunRequest(user_input=brief, stage="provider_prompt_finalize", scenario_id="general_creative",
                          template_id="general_template", requested_image_count=2, metadata={
        "canonical_prompt_context": {"delivery_suite_continuation": True, "delivery_suite_generated_anchor": True,
                                     "retained_variation_history": past, "variation_execution_contract": contract}})
    assert "first_continuation_shot" not in build_anthropic_structured_output(req)[1]["schema"]["required"]
    instruction = json.loads(build_remote_payload(req))["remote_response_contract"]
    assert "actual prior frames" in instruction and "Output 1 is the next unused shot" in instruction
    assert "new capture" in instruction and "in-place edit" in instruction
    assert "primary subject" in instruction and "incidental" in instruction
    assert "permutation" in instruction and "unchanged viewpoint" in instruction
    assert "local details" in instruction
    assert "do not reproduce the evidence layout or duplicate the subject unless the user explicitly requests it" in instruction.lower()
    assert "camera placement" in instruction and "occlusion" in instruction
    assert "translation" in instruction and "absolute" in instruction
    assert "brain_draft_directions" in instruction and "same output index" in instruction
    no_anchor = req.model_copy(deep=True)
    no_anchor.metadata["canonical_prompt_context"].pop("delivery_suite_generated_anchor")
    unbound = json.loads(build_remote_payload(no_anchor))["remote_response_contract"]
    assert "Output 1 is the next unused shot" in unbound and "in-place edit" not in unbound
    adapter = V3LLMBrainAdapter(provider=NS(provider="test", model="offline"))
    rows = [{"output_index": i, "review_status": "approved", "prompt": f"Use {value}. {brief}",
             "retained_variation_elements": [{"axis": axis, "value": value}] if axis else [],
             "variation_execution_receipt": {"contract_version": contract["contract_version"],
                "contract_digest": contract["contract_digest"], "output_index": i,
                "status": "approved", "owner": "remote_v3_llm_brain"}}
            for i, value in enumerate(changes, 1)]
    data = {"canonical_provider_prompts": rows,
            "first_continuation_shot": {"baseline": "front" if axis else brief, "direction": f"Use {changes[0]}."}}
    signed, _ = adapter._validate_finalizer_response(req, data, {}, 1)
    assert [p.prompt for p in signed] == [row["prompt"] for row in rows]
    if axis:
        rows[0]["retained_variation_elements"][0]["value"] = past["used"][axis][0]
    else:
        data["first_continuation_shot"]["baseline"] = "invented lock"
    # A stale shot label cannot invalidate a usable prompt or become pixel evidence.
    signed, _ = adapter._validate_finalizer_response(req, data, {}, 1)
    assert [p.prompt for p in signed] == [row["prompt"] for row in rows]


def test_locked_first_batch_needs_prompts_not_duplicated_creative_checklists():
    brief = "Keep the sign in front, the panel at 25-30%, and the same upper-thigh crop in both images."
    history = {"mode": MODE, "used": {}}
    plan = {"variation_mode": MODE, "metadata": {"retained_variation_history": history}}
    contract = bind_suite(plan, brief).metadata["variation_execution_contract"]
    context = {"variation_execution_contract": contract, "retained_variation_history": history,
               "variation_execution_semantic_evidence_required": True}
    req = BrainRunRequest(user_input=brief, stage="provider_prompt_finalize", scenario_id="general_creative",
                          template_id="general_template", requested_image_count=2, metadata={
        "require_lossless_user_direction": True, "canonical_prompt_context": context})
    adapter = V3LLMBrainAdapter(provider=NS(provider="test", model="offline"))
    rows = [{"output_index": i, "review_status": "approved", "prompt": f"{brief} {action}.",
             "variation_execution_receipt": {"contract_version": contract["contract_version"],
                "contract_digest": contract["contract_digest"], "output_index": i,
                "status": "approved", "owner": "remote_v3_llm_brain"}}
            for i, action in enumerate(("Smiling", "Waving"), 1)]
    data = {"canonical_provider_prompts": rows}
    signed, audit = adapter._validate_finalizer_response(req, data, {}, 1)
    assert not audit["variation_execution_semantic_evidence_required"]
    assert all(brief in p.prompt for p in signed)
    rows[0]["retained_variation_elements"] = "malformed"
    rows[1]["variation_execution_receipt"]["semantic_variation_axes"] = ["pose", "detail"]
    adapter._validate_finalizer_response(req, data, {}, 1)
    payload = json.loads(build_remote_payload(req))
    schema = payload["return_schema"]["canonical_provider_prompts"][0]
    assert "user_direction_integrity" not in schema and "retained_variation_elements" not in schema
    assert "semantic_variation_axes" not in schema["variation_execution_receipt"]
    assert "explicit" in payload["remote_response_contract"]
    short = "  月光下的海面，前景一艘白帆船。  "
    rows[0].update(prompt=short, prompt_status="complete", semantic_coverage="complete")
    signed, _ = adapter._validate_finalizer_response(req, data, {}, 1)
    assert signed[0].prompt == short
    for bad in (rows[:1], rows[::-1], [rows[0], dict(rows[1], prompt="")]):
        with pytest.raises(BrainPromptContractInvalid) as caught:
            adapter._validate_finalizer_response(req, {"canonical_provider_prompts": bad}, {}, 1)
        assert caught.value.validation_issue in {"output_count", "output_index", "prompt"}
    recovery = req.model_copy(deep=True)
    recovery.metadata["canonical_prompt_signoff_recovery"] = {
        "validation_issue": "prompt", "output_index": 2, "attempt": 1, "same_frozen_context": True,
    }
    assert "Correct prompt for output 2" in json.loads(build_remote_payload(recovery))["remote_response_contract"]
    rows[0]["variation_execution_receipt"]["contract_digest"] = "0" * 64
    with pytest.raises(BrainPromptContractInvalid):
        adapter._validate_finalizer_response(req, data, {}, 1)


@pytest.mark.parametrize("confidence,missing,expected", [(.3, False, "manual_review"), (.99, True, "warning")])
def test_uncertain_or_unavailable_comparison_cannot_order_retry(confidence, missing, expected):
    res = GeneratedOutputResolution(resolution_id="r", output_id="o", status="ready")
    report = VisionOutputInspector()._from_provider_payload(
        res, {"status": "pass", "confidence": confidence, "observed_shot": OBSERVED,
              "suite_comparison": {"closest": 1, "result": "duplicate", "shared": "front",
                                   "difference": "tilt", "unmet": "new side"}},
        mode="hybrid", provider_name="fixture",
        metadata={"_suite_images": () if missing else ("pixel",), "_suite_missing": missing})
    assert report.status == expected and not report.retryable
