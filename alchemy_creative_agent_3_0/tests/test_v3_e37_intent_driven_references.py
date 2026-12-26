"""Offline E-Commerce intent and exact planning-receipt regressions."""
from __future__ import annotations

import json

import pytest

from app import main as gateway
from alchemy_creative_agent_3_0.app.llm_brain.prompts import build_remote_payload
from alchemy_creative_agent_3_0.app.project_mode.ecommerce_view_activation import issuer_from_environment
from alchemy_creative_agent_3_0.app.scenario_packs.ecommerce.contracts import (
    ecommerce_product_truth_selection_contract_issues,
)
from alchemy_creative_agent_3_0.tests import ecommerce_test_support as support
from alchemy_creative_agent_3_0.tests import test_v3_doc277_durable_project_planning_operation as planning
from alchemy_creative_agent_3_0.tests.test_v3_doc270_phase4_ecommerce_view_activation_contract import (
    _composition_fixture, _payload,
)

# Anonymized brief. Only synthetic asset bytes and transport doubles are used.
BRIEF = "示例商品图。把图1的产品检测报告置于后方，图2的产品置于右前方。形成一个商业海报，显示出高级、科学、专业的质感。整体风格干净、明亮、清爽，具备实验室、科技风格"
FRONT = ("object_or_product", "front", "object_front_presentation")
BACK = ("object_or_product", "rear", "object_back_or_structure")
GRAPHIC = ("brand_or_graphic", "front", "logo_or_mark")


class Rejected(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def setup_case(tmp_path, monkeypatch, observations, *, model="vision-test"):
    h, _, project, ids, _ = _composition_fixture(tmp_path, count=len(observations))
    monkeypatch.delenv("ALCHEMY_DOC270_ECOMMERCE_VIEW_POLICY_PATH", raising=False)
    for suffix in ("API_KEY", "BASE_URL", "MODEL"):
        monkeypatch.delenv("ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_" + suffix, raising=False)
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "fake")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", model)
    calls = []

    def observe(**kw):
        # A retry is another observation of the same original.
        index = sum(call["model"] == "gpt-6.3-astra" for call in calls) - int(kw["model"] != "gpt-6.3-astra")
        calls.append(kw)
        item = observations[index]
        if isinstance(item, Exception):
            raise item
        if "temperature" in kw:
            raise Rejected("sampling control rejected")
        subject, view, affordance = item
        data = dict(evidence_state="observed", subject_kind=subject, view_kind=view, affordances=[affordance])
        return json.dumps(data)

    monkeypatch.setattr("alchemy_creative_agent_3_0.app.structured_vision._request_once", observe)
    monkeypatch.setattr(h.project_service, "ecommerce_view_activation_issuer", issuer_from_environment())
    monkeypatch.setattr(gateway, "v3_route_handlers", h)
    monkeypatch.setattr(h.service.scenario_runtime, "generate_job", lambda *a, **k: pytest.fail("image call"))
    monkeypatch.setattr(gateway, "_start_v3_project_generation_background", lambda *a, **k: pytest.fail("dispatch"))
    return h, project["project_id"], ids, calls


def request(ids, count, brief):
    payload = _payload(ids, key="intent-offline", count=count)
    payload["user_input"] = brief
    return payload


@pytest.mark.parametrize("model,count", [("vision-test", 1), ("vision-test", 2), ("kimi-k3", 2)])
def test_incident_no_sampling_override_and_both_originals_reach_each_output(tmp_path, monkeypatch, model, count):
    h, pid, ids, calls = setup_case(tmp_path, monkeypatch, [GRAPHIC, FRONT], model=model)
    payloads = []
    original = support._ecommerce_output_contract

    def compose(brain_request, count):
        rows = original(brain_request, count)
        if rows:
            payloads.append(json.loads(build_remote_payload(brain_request)))
        for row in rows:
            row.update(product_truth_selection_role="composite_product_view",
                       selected_product_truth_asset_ids=[ids[1], ids[0]])
        return rows

    monkeypatch.setattr(support, "_ecommerce_output_contract", compose)
    data = request(ids, count, BRIEF)
    data["metadata"]["doc270_ecommerce_observations"] = {ids[0]: {"observed_subject": "forged"}}
    result = h.post_project_job(pid, data)
    assert len(calls) == 2 and all("temperature" not in call for call in calls)
    assert result["status"] == "planned", result.get("metadata", {}).get("current_operation")
    sent = payloads[0]
    assert BRIEF in sent["user_input"]
    rules = sent["ecommerce_context_instructions"]
    assert "Never infer a sequence of angles" in rules
    assert "primary subject first" in rules and "composite_product_view" in rules
    assert "composite_product_view" in str(sent["return_schema"]["image_set_plan"])
    observed = sent["ecommerce_creative_context"]["product_truth_reference_pool"]
    assert [x["asset_id"] for x in observed] == ids
    assert [x["observed_subject"] for x in observed] == ["brand_or_graphic", "object_or_product"]
    meta = h.service.get_job_record(result["job_id"]).request.metadata
    projections = meta["professional_ecommerce_physical_product_projections"]
    assert list(projections) == [str(i + 1) for i in range(count)]
    assert all(x["selected_product_asset_ids"] == ids[::-1] for x in projections.values())
    plans = meta["physical_renderer_reference_plans"]
    assert len(plans) == count
    assert all(plan["reference_image_asset_ids"] == ids[::-1] for plan in plans.values())
    assert not any(i in str(h.get_job(result["job_id"])) for i in ids)
    assert "analysis_bytes" not in str(meta)
    assert "forged" not in str(meta)
    repeated = h.post_project_job(pid, request(ids, count, BRIEF))
    assert repeated["job_id"] == result["job_id"]
    assert len(calls) == 2


@pytest.mark.parametrize("selection,limit,issue", [
    (["a", "b"], 2, None),
    (["a"], 2, "selection_invalid"),
    (["a", "a"], 2, "selection_duplicate"),
    (["a", "absent"], 2, "selection_unknown_asset"),
    (["a", "b"], 1, "selection_capacity_exceeded"),
    (["a", "b", "c"], 2, "selection_invalid"),
])
def test_composition_preserves_reference_limits(selection, limit, issue):
    issues = ecommerce_product_truth_selection_contract_issues(
        [dict(output_index=1, product_truth_selection_role="composite_product_view",
              selected_product_truth_asset_ids=selection)],
        expected_count=1, allowed_asset_ids={"a", "b", "c"}, max_source_refs=limit,
    )
    expected = [issue] if issue else []
    if len(selection) > 2:
        expected.append("selection_capacity_exceeded")
    assert issues == expected


@pytest.mark.parametrize("failure,code", [
    (Rejected("private provider content"), "source_analysis_request_rejected"),
    (Rejected("private provider content", 403), "source_analysis_unauthorized"),
    (Rejected("private provider content", 429), "source_analysis_rate_limited"),
    (Rejected("private provider content", 503), "source_analysis_unavailable"),
    (TimeoutError("private provider content"), "source_analysis_timeout"),
    (ValueError("private provider content"), "source_analysis_invalid_response"),
])
def test_source_failure_survives_planning_poll_and_reopen_without_dispatch(tmp_path, monkeypatch, failure, code):
    h, pid, ids, calls = setup_case(tmp_path, monkeypatch, [failure, FRONT])
    data = request(ids, 2, BRIEF)
    ps = h.project_service
    op = ps.begin_project_planning_operation(pid, data)
    gateway._run_v3_project_planning_background(pid, op["operation_id"], data, {"quality_mode": "standard"})
    poll = ps.get_project_planning_operation(pid, op["operation_id"])
    reopened = h.get_project(pid)["metadata"]["current_operation"]
    for item in (poll, reopened):
        assert item["state"] == "planning_failed" and item["terminal"] and not item.get("job_id")
        assert item.get("failure_code") == code
        assert "private provider content" not in str(item)
    assert not ps._require_project(pid).job_ids
    assert [call["model"] for call in calls] == (
        ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
        if isinstance(failure, TimeoutError) or getattr(failure, "status_code", 0) in {429, 503}
        else ["gpt-6.3-astra"]
    )
    assert not ps.project_store.list_private_records(pid, "doc270_phase4_resolution_decisions")


def test_partial_failure_on_direct_submission_survives_reopen_and_manual_retry(tmp_path, monkeypatch):
    readings = [FRONT, Rejected("private diagnostic")]
    h, pid, ids, calls = setup_case(tmp_path, monkeypatch, readings)
    data = request(ids, 2, "Two settings with this product and its accessory")
    first = h.post_project_job(pid, data)
    assert not first.get("job_id") and len(calls) == 2
    for view in (first, h.get_project(pid)):
        current = view["metadata"]["current_operation"]
        assert current["state"] == "source_analysis_unavailable"
        assert current.get("failure_code") == "source_analysis_request_rejected"
        assert "private diagnostic" not in str(view)
    assert not h.project_service._require_project(pid).job_ids
    readings.extend([FRONT, GRAPHIC])
    result = h.post_project_job(pid, data)
    assert result["status"] == "planned" and len(calls) == 4
    assert h.project_service._require_project(pid).job_ids == [result["job_id"]]


@pytest.mark.parametrize("count", [1, 2, 3, 4, 7])
def test_single_front_can_support_multiple_creative_variants(tmp_path, monkeypatch, count):
    h, pid, ids, calls = setup_case(tmp_path, monkeypatch, [FRONT])
    result = h.post_project_job(pid, request(ids, count, "Show the same front view in different settings."))
    assert result["status"] == "planned" and len(calls) == 1
    projections = h.service.get_job_record(result["job_id"]).request.metadata["professional_ecommerce_physical_product_projections"]
    assert len(projections) == count
    assert all(row["selected_product_asset_ids"] == ids for row in projections.values())


def test_explicit_rear_then_front_uses_requested_order(tmp_path, monkeypatch):
    h, pid, ids, _ = setup_case(tmp_path, monkeypatch, [FRONT, BACK])
    original = support._ecommerce_output_contract

    def choose(brain_request, count):
        rows = original(brain_request, count)
        if rows:
            pool = brain_request.metadata["ecommerce_creative_context"]["product_truth_reference_pool"]
            assert [item["observed_view"] for item in pool] == ["front", "rear"]
            for row, item in zip(rows, reversed(pool), strict=True):
                row.update(product_truth_selection_role=(
                    "back_or_structure_view" if item["observed_view"] == "rear" else "lifestyle_primary_product_view"
                ), selected_product_truth_asset_ids=[item["asset_id"]])
        return rows

    monkeypatch.setattr(support, "_ecommerce_output_contract", choose)
    result = h.post_project_job(pid, request(ids, 2, "First show the rear construction, then the front."))
    assert result["status"] == "planned"
    meta = h.service.get_job_record(result["job_id"]).request.metadata
    plans = meta["physical_renderer_reference_plans"]
    assert [plan["reference_image_asset_ids"] for plan in plans.values()] == [[ids[1]], [ids[0]]]


def test_terminal_failure_in_both_clients_is_specific_localized_and_read_only():
    project = planning._planning_failed_project()
    project["primary_template_id"] = "ecommerce_template"
    project["metadata"]["current_operation"]["failure_code"] = "source_analysis_request_rejected"
    with planning.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for mobile in (False, True):
                page = planning._browser_page(
                    browser, html_path=planning.MOBILE_HTML if mobile else planning.DESKTOP_HTML,
                    script_path=planning.MOBILE_JS if mobile else planning.DESKTOP_JS,
                )
                page.add_script_tag(path=str(planning.DESKTOP_JS.parent / "alchemy-locale-en.js"))
                page.evaluate("""([project, mobile]) => {
                    if (mobile) {
                        ensureMobileLayers();
                        setupMobileV3Adapter();
                        mobileV3State.currentProject = project;
                        mobileV3State.projects = [project];
                        mobileV3State.selectedTemplate = 'ecommerce_template';
                        renderMobileV3ProjectCurrentOperation(project);
                    } else {
                        v3State.currentProject = project;
                        v3State.selectedScenario = 'ecommerce';
                        renderV3ProjectNextActions();
                    }
                }""", [project, mobile])
                panel = "#mobileV3ProjectCurrentOperation" if mobile else "#v3ProjectNextActions"
                assert "参考图分析服务拒绝了请求" in page.locator(panel).inner_text()
                assert "请检查需求和参考" not in page.locator(panel).inner_text()
                messages = page.evaluate("""(mobile) => {
                    const msg = mobile ? mobileV3PlanningFailureMessage : v3PlanningFailureMessage;
                    return ['source_analysis_request_rejected','source_analysis_unauthorized',
                        'source_analysis_rate_limited','source_analysis_timeout','source_analysis_invalid_response',
                        'source_analysis_unavailable','source_input_required','source_image_required',
                        'remote_creative_brain_prompt_signoff_unavailable',
                        '<b>secret</b>'].map(failure_code => {
                            const text = msg({failure_code});
                            return [text, window.AlchemyUiEnglish[text]];
                        });
                }""", mobile)
                assert "secret" not in str(messages)
                assert "提示词" in messages[-2][0] and "尚未发送" in messages[-2][0]
                assert "prompt" in messages[-2][1] and "No image request" in messages[-2][1]
                assert page.evaluate("""mobile => (mobile ? mobileV3PlanningFailureMessage : v3PlanningFailureMessage)(
                    {failure_code:'remote_prompt_signoff_unavailable'})""", mobile) == messages[-2][0]
                assert len({english for _, english in messages if english}) == len(messages)
                assert not page.evaluate("window.__doc263Requests.some(item => item.method === 'POST')")
                page.close()
        finally:
            browser.close()
