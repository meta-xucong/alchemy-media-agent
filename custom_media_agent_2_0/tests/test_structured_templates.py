from __future__ import annotations

import json
from pathlib import Path

from app import main as main_module
from app.services import queue_worker
from app.services.case_intelligence import get_prompt_case
from app.services.prompting import compose_prompt_plan
from app.services.structured_templates import structured_template_catalog
from test_v2_api import fresh_client


def test_catalog_sources_are_unique_and_original_layouts_are_selectable():
    manifest = Path(__file__).resolve().parents[1] / "provider_data" / "structured_templates.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    catalog = structured_template_catalog()
    assert len(data["groups"]) == len(catalog["groups"]) == 22
    assert len({group["id"] for group in catalog["groups"]}) == 22
    cards = [card for group in catalog["groups"] for card in group["cases"]]
    assert all(group["cases"] for group in catalog["groups"])
    assert len(cards) == len({card["case_id"] for card in cards}) == catalog["total"] == 66
    assert len({card["source_url"] for card in cards}) == len(cards)
    assert get_prompt_case("case_structured_0") is None

    for card in cards:
        case = get_prompt_case(card["case_id"])
        assert case.license_policy.commercial_use_status == "alchemy_original_layout"
        assert case.license_policy.template_reuse_allowed
        assert case.preview_url is None and case.is_active
        assert f"/blob/{data['source_revision']}/docs/gallery-part-" in card["source_url"]
        assert case.source_url not in case.raw_prompt and "https://" not in case.raw_prompt
        occupied = set()
        for region in card["regions"]:
            x, y, width, height = region["box"]
            assert min(x, y, width, height) > 0 and max(x + width, y + height) <= 13
            area = {(col, row) for col in range(x, x + width) for row in range(y, y + height)}
            assert not occupied.intersection(area)
            occupied.update(area)
        assert len(case.visual_features["template_layout_regions"]) == len(card["regions"])


def test_new_catalog_and_old_page_have_separate_counts_and_unchanged_case_lookup():
    client = fresh_client()
    before = client.get("/api/v2/templates/page?limit=2")
    assert before.status_code == 200 and before.json()["total"] > 0
    response = client.get("/api/v2/structured-templates")
    assert response.status_code == 200 and response.json()["total"] == 66
    assert response.json()["reference_total"] == 453
    assert client.get("/api/v2/structured-templates", headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    assert client.get("/api/v2/templates/page?limit=2").json() == before.json()
    old_id = before.json()["items"][0]["case_id"]
    assert client.get(f"/api/v2/prompt-cases/{old_id}").json()["case_id"] == old_id
    assert old_id.startswith("case_") and not old_id.startswith("case_structured_")
    assert client.get("/api/v2/prompt-cases/case_structured_532").json()["case_id"] == "case_structured_532"
    assert client.get("/api/v2/prompt-cases/case_structured_0").status_code == 404


def test_all_reference_entries_are_browsable_and_only_adapted_layouts_can_be_submitted():
    client = fresh_client()
    catalog = structured_template_catalog()
    response = client.get("/api/v2/structured-templates/references")
    assert response.status_code == 200
    references = response.json()["cases"]
    assert len(references) == response.json()["total"] == catalog["reference_total"] == 453
    references_by_id = {row["source_id"]: row for row in references}
    assert len(references_by_id) == len({row["source_url"] for row in references}) == 453
    for duplicate in ((318, 317), (226, 44), (82, 81)):
        assert len(references_by_id.keys() & set(duplicate)) == 1
    for row in references:
        assert set(row) <= {"source_id", "title", "category", "attribution", "source_url"}
        assert row["source_url"].startswith("https://github.com/freestylefly/awesome-gpt-image-2/blob/")
    cards = [card for group in catalog["groups"] for card in group["cases"]]
    assert all(card["source_url"] == references_by_id[card["source_id"]]["source_url"] for card in cards)
    native = {card["source_id"] for card in cards}
    assert len(references_by_id.keys() - native) == 387
    raw_only = next(row["source_id"] for row in references if row["source_id"] not in native)
    assert client.get(f"/api/v2/prompt-cases/case_structured_{raw_only}").status_code == 404
    unavailable = client.post("/api/v2/creative/runs/async", json={
        "user_prompt": "An original illustration.",
        "template_case_id": f"case_structured_{raw_only}",
    })
    assert unavailable.status_code == 404
    assert unavailable.json()["detail"]["error_code"] == "template_case_unavailable"
    assert client.get(
        "/api/v2/structured-templates/references", headers={"If-None-Match": response.headers["etag"]},
    ).status_code == 304


def test_structured_case_uses_existing_v2_queue_and_retains_all_regions(monkeypatch):
    client = fresh_client()
    case_id = "case_structured_532"
    source_case = get_prompt_case(case_id)

    def unexpected_legacy_search(*args, **kwargs):
        raise AssertionError("A locked structured template must not retrieve old-library candidates.")

    monkeypatch.setattr(main_module.creative_manager, "_search_cases", unexpected_legacy_search)
    created = client.post("/api/v2/creative/runs/async", json={
        "user_prompt": "An herbal soda campaign with our own packaging and short Spanish copy.",
        "template_case_id": case_id,
        "output": {"count": 1},
    })
    assert created.status_code == 202
    assert queue_worker.process_next_task_once(main_module.creative_manager, "structured-template-test-worker")
    run = client.get(f"/api/v2/creative/runs/{created.json()['run_id']}").json()
    assert run["status"] == "completed"
    assert [case["case_id"] for case in run["selected_cases"]] == [case_id]
    plan = run["generation_jobs"][0]["prompt_plan"]
    regions = plan["user_variables"]["visual_grammar_contract"]["template_layout_regions"]
    assert regions == source_case.visual_features["template_layout_regions"]
    assert all(region["position"] in plan["prompt"] for region in regions)
    assert source_case.source_url not in plan["prompt"]
    assert case_id not in plan["prompt"]


def test_dense_structured_cases_keep_each_panel_in_the_compiled_prompt():
    case = get_prompt_case("case_structured_347")
    plan = compose_prompt_plan(
        mode="template_customize",
        user_prompt="Show sixteen stages of the same paper puppet opening a box.",
        cases=[case],
        output={"count": 1},
        asset_context={"template_lock_contract": {"locked_case_id": case.case_id}},
    )
    regions = case.visual_features["template_layout_regions"]
    assert len(regions) == 16
    assert all(region["position"] in plan.prompt for region in regions)
