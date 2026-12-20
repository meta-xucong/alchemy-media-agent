"""Real V3 planning boundary, deterministic Brain and no renderer or wallet."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app import main as gateway
from alchemy_creative_agent_3_0.app.llm_brain.prompts import build_remote_payload
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.project_mode import InMemoryProjectStore
from alchemy_creative_agent_3_0.app.source_requirements import (
    defers_to_missing_source, has_bound_source, requests_existing_source,
)
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import (
    EcommerceRemoteBrainTestProvider, ecommerce_test_service,
)
from alchemy_creative_agent_3_0.tests.test_v3_general_canvas_authority import LAKE_PAIR

LAKE_ZH = "同一座湖的两张独立方形风景插画，一张是日出，另一张是蓝调时刻。"
ADAPT = "将方形海报做多尺寸适配。"


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("ALCHEMY_V3_OUTPUT_DIR", str(tmp_path / "outputs"))


def test_frozen_inputs_take_priority_over_suggestions_and_auto_anchor_eligibility():
    empty = {"project_mode": "standard", "has_direct_reference_inputs": False,
             "has_explicit_continuity_anchor": False, "anchor_auto_enabled": True}
    assert not has_bound_source(empty, legacy_inputs=True)
    for key in ("has_direct_reference_inputs", "has_explicit_continuity_anchor"):
        assert has_bound_source({**empty, key: True}, legacy_inputs=False)
    assert has_bound_source(None, legacy_inputs=True)
    assert has_bound_source({"logical_mode_input_count": 1}, legacy_inputs=False)
    assert not has_bound_source({"logical_mode_input_count": True}, legacy_inputs=False)


@pytest.mark.parametrize("text", [
    "请在原图上把英文换成中文", "把原图重新设计成横版", "将原海报裁剪为正方形",
    "按我上传的照片修改背景", "Please resize the attached image.", "Use my uploaded photo as the source.",
])
def test_plain_source_edits_require_input(text):
    assert requests_existing_source(text)


@pytest.mark.parametrize("text", [
    "从零设计一张海报，之后做三种尺寸", "生成一张图片，画面中有一张海报。",
    "标题写「请先上传原稿」", "用户未提供参考图，请独立设计一只猫。",
    "Use the design language of Scandinavian furniture.", "Use the image of a bird as a metaphor.",
    "The reference image was not provided. Create a new illustration from scratch.",
])
def test_new_or_quoted_content_does_not_require_input(text):
    assert not requests_existing_source(text)
    assert not defers_to_missing_source(text)


class Planner(EcommerceRemoteBrainTestProvider):
    signal = False
    deferred = ""

    def run(self, request):
        answer = super().run(request)
        if self.signal and request.stage == "plan":
            answer["visual_task_profile"]["unknown_requirements"] = ["source_image_required"]
        if self.deferred and request.stage == "provider_prompt_finalize":
            answer["canonical_provider_prompts"][-1]["prompt"] = self.deferred
        return answer


def setup_project(monkeypatch, text, *, count=2):
    brain = Planner()
    handlers = V3ProductRouteHandlers(service=ecommerce_test_service(brain_provider=brain),
                                      project_store=InMemoryProjectStore())
    monkeypatch.setattr(gateway, "v3_route_handlers", handlers)
    ps = handlers.project_service
    project = ps.create_project({"user_goal": text, "primary_template_id": "general_template"}).project
    payload = {"user_input": text, "metadata": {
        "variation_mode": "auto", "requested_image_count": count, "require_real_images": True,
        "real_image_generation": True,
    }}
    return brain, handlers, project.project_id, payload


def test_original_must_still_be_bound_even_when_history_contains_it(monkeypatch):
    from alchemy_creative_agent_3_0.tests.test_v3_doc322_project_workflow import create_source
    from alchemy_creative_agent_3_0.app.reference_input_plan import PLAN_KEY

    _, handlers, pid, _ = setup_project(monkeypatch, "A new scene.")
    ps = handlers.project_service
    source, output = create_source(handlers, {"project_id": pid})
    current = ps.get_continuity_anchor(pid)
    active = ps.bind_continuity_anchor(pid, {
        "output_id": output.output_id, "expected_job_id": source.job_id,
        "expected_version": current["version"], "confirm_binding": True,
    })
    data = {"user_input": "Crop the original image to 3:4.", "metadata": {"requested_image_count": 1}}
    bound = ps.create_project_job(pid, data)
    assert bound.status.value == "planned"
    frozen = handlers.service.get_job_record(bound.job_id).request.metadata[PLAN_KEY]
    assert frozen["continuity_anchor"]["output_id"] == output.output_id
    ps.unbind_continuity_anchor(pid, {"expected_version": active["version"], "confirm_unbind": True})
    unbound = ps.create_project_job(pid, data)
    assert unbound.status.value == "blocked"
    assert unbound.metadata["generation_lifecycle_failure"]["failure_code"] == "source_image_required"
    assert frozen["continuity_anchor"]["output_id"] == output.output_id


def test_replaying_generate_cannot_revive_a_terminal_plan_or_bill(monkeypatch):
    brain, handlers, pid, data = setup_project(monkeypatch, "保留视觉细节，输出三种尺寸。", count=3)
    brain.signal = True
    job = handlers.project_service.create_project_job(pid, data)
    assert job.status.value == "blocked"
    before = handlers.get_job(job.job_id)
    brain.signal = False  # A second plan would now pass. It must never run.
    def unexpected(*args, **kwargs):
        pytest.fail("A blocked planning receipt cannot acquire a worker, render, or enter billing")
    monkeypatch.setattr(handlers.service, "_prepare_account_image_billing", unexpected)
    monkeypatch.setattr(handlers.service.scenario_runtime, "generate_job", unexpected)
    monkeypatch.setattr(gateway, "_v3_generation_executor", SimpleNamespace(submit=unexpected))
    for name in ("jobs", "live_attempts", "watchdogs", "owner_by_job", "owner_active", "pending_by_owner"):
        monkeypatch.setattr(gateway, "_v3_background_generation_" + name, {})
    assert handlers.post_generate(job.job_id, {})["status"] == "blocked"
    started = gateway._start_v3_project_generation_background(pid, job.job_id, {})
    assert started is False
    projected = gateway._mark_v3_background_generation_response(handlers.get_job(job.job_id), started=started)
    assert not projected["metadata"].get("background_generation_pending")
    claimed = handlers.mark_project_job_generating(pid, job.job_id, background_attempt_id="late-worker")
    assert claimed["status"] == "blocked"
    monkeypatch.setattr(gateway, "_start_v3_project_generation_watchdog", unexpected)
    monkeypatch.setattr(handlers, "post_project_job_generate", unexpected)
    gateway._run_v3_project_generation_background(pid, job.job_id, {}, "late-worker")
    assert handlers.get_job(job.job_id) == before


@pytest.mark.parametrize("text", [
    ADAPT, "Adapt this square poster to multiple formats.", "把原图的背景换成白色。",
    "Crop the attached photograph to 3:4.", "将这张插画改成横版，原文案不变。",
])
def test_missing_source_stops_before_render_and_reopens_same_receipt(monkeypatch, text):
    brain, handlers, pid, payload = setup_project(monkeypatch, text, count=3)
    ps = handlers.project_service
    started = []
    monkeypatch.setattr(gateway, "_start_v3_project_generation_background", lambda *args: started.append(args))
    key = "2cb92f07-9cbc-4bfd-a557-6cf8d4102abe"
    operation = ps.begin_project_planning_operation(pid, payload, submission_id=key)
    gateway._run_v3_project_planning_background(pid, operation["operation_id"], payload, {"quality_mode": "standard"})
    assert not started
    for current in (ps.get_project_planning_operation(pid, operation["operation_id"]),
                    handlers.get_project(pid)["metadata"]["current_operation"],
                    ps.begin_project_planning_operation(pid, payload, submission_id=key)):
        assert current["state"] == "planning_failed" and current["terminal"]
        assert current["failure_code"] == "source_image_required"
    assert not brain.requests
    job_ids = ps._require_project(pid).job_ids
    assert len(job_ids) == 1
    blocked = handlers.get_job(job_ids[0])
    assert blocked["status"] == "blocked"
    assert blocked["metadata"]["generation_lifecycle_failure"]["provider_request_started"] is False
    assert not handlers.service.output_store.list_by_job(job_ids[0])


@pytest.mark.parametrize("text", [
    LAKE_PAIR, LAKE_ZH, "两张同款自行车的独立产品图，第一张正面，第二张背面。",
    "Design a new set of related illustrations from scratch in three formats.",
    "从零创作一张方形海报，然后把这张海报适配为多个尺寸。", "画一只猫，标题是「请上传原图」。",
])
def test_text_only_sets_are_self_contained(monkeypatch, text):
    brain, handlers, pid, payload = setup_project(monkeypatch, text)
    status = handlers.project_service.create_project_job(pid, payload)
    assert status.status.value == "planned"
    from alchemy_creative_agent_3_0.app.llm_brain.contracts import BrainRunRequest
    stages = {row["stage"]: json.loads(build_remote_payload(BrainRunRequest.model_validate(row)))
              for row in brain.requests}
    assert "source_image_required" in stages["plan"]["remote_response_contract"]
    assert "self-contained" in stages["provider_prompt_finalize"]["remote_response_contract"]
    assert all(row["user_input"] == text for row in stages.values())


@pytest.mark.parametrize("deferred", [
    "",
    "当前未提供原始方形海报，具体视觉内容须待原稿提供后确定，执行适配前须取得原稿。",
    "The original artwork was not provided. Wait for the source image before rendering.",
])
def test_missing_input_decision_blocks_the_entire_batch(monkeypatch, deferred):
    brain, handlers, pid, data = setup_project(monkeypatch, "保留视觉细节，输出三种尺寸。", count=3)
    brain.signal, brain.deferred = not deferred, deferred
    status = handlers.project_service.create_project_job(pid, data)
    assert status.status.value == "blocked"
    failure = status.metadata["generation_lifecycle_failure"]
    assert failure["failure_code"] == "source_image_required"
    assert failure["provider_request_started"] is False
    assert handlers.service.job_store.get(status.job_id).planning_result is None
    assert not handlers.service.output_store.list_by_job(status.job_id)
    if not deferred:
        assert not any(req["stage"] == "provider_prompt_finalize" for req in brain.requests)
