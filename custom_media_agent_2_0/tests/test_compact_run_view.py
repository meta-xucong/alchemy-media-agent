"""Read-only HTTP contract tests. No provider, worker or account calls."""
import json
from dataclasses import replace

import pytest
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from app import main
from app.schemas import CreativeRun


URL = "/api/v2/creative/runs/run_existing"
STAMP = "2026-12-15T05:55:11Z"


def saved_run(count=1):
    return CreativeRun.model_validate({
        "run_id": "run_existing", "status": "completed", "mode": "template_customize",
        "intent_summary": "private input", "trace_id": "trace_A", "created_at": STAMP, "updated_at": STAMP,
        "selected_cases": [{"case_id": "case_1", "title": "Editorial", "category": "Poster",
                            "why_selected": "private planning"}],
        "progress_summary": {"stage": "generation_decision", "stage_label": "Generation", "status": "success",
                             "finished_stage_count": 3, "elapsed_ms": 430, "model": "private-model"},
        "progress_events": [{"provider": "private-provider", "raw": "private trace"}],
        "generation_jobs": [{
            "job_id": "job_A", "run_id": "run_existing", "status": "completed", "created_at": STAMP,
            "updated_at": STAMP, "veyra_user_id": 25, "provider_id": "private-provider", "model": "private-model",
            "prompt_plan": {"plan_id": "plan_1", "mode": "template_customize", "prompt": "private input",
                            "user_variables": {"raw": "x" * 170000}},
            "outputs": [{
                "output_id": f"out_{i}", "job_id": "job_A", "url": f"/api/v2/outputs/out_{i}/download",
                "metadata": {"width": 1086, "height": 1448, "mime_type": "image/png",
                             "preview_url": f"/preview/{i}", "thumbnail_url": f"/thumb/{i}",
                             "storage_path": "/private/original", "veyra_billing": {"raw": "private"}},
                "review": {"review_id": f"rev_{i}", "output_id": f"out_{i}", "decision": "needs_review",
                           "analysis_mode": "vision_model", "created_at": STAMP, "model_attempts": [{"raw": "private"}]},
                "created_at": STAMP,
            } for i in range(count)],
        }],
    })


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, veyra_auth_enabled=False))
    return TestClient(main.app)


@pytest.mark.parametrize("history,count", [(False, 1), (True, 8)])
def test_compact_projection_does_not_change_original(client, monkeypatch, history, count):
    run = saved_run(count)
    original = jsonable_encoder(run)
    monkeypatch.setattr(main, "get_run_snapshot", lambda rid: None if history else run)
    monkeypatch.setattr(main.repository, "get_creative_run", lambda rid: run if history else pytest.fail("wrong store"))
    res = client.get(URL + "?view=compact")
    assert res.status_code == 200
    assert "no-store" in res.headers["cache-control"]
    assert "private" not in res.text and "veyra_user_id" not in res.text
    if count == 1:
        assert len(res.content) < 5 * 1024
    compact = res.json()
    assert compact["run_id"] == run.run_id and compact["status"] == "completed"
    assert compact["selected_cases"][0]["case_id"] == "case_1"
    assert compact["progress_summary"]["finished_stage_count"] == 3
    job, = compact["generation_jobs"]
    assert job["job_id"] == "job_A" and job["error"] is None
    assert [o["output_id"] for o in job["outputs"]] == [f"out_{i}" for i in range(count)]
    for i, output in enumerate(job["outputs"]):
        assert output["url"] == f"/api/v2/outputs/out_{i}/download"
        assert output["metadata"]["preview_url"] == f"/preview/{i}"
        assert output["metadata"]["width"] == 1086
        assert output["review"]["decision"] == "needs_review"
    assert jsonable_encoder(run) == original
    for path in (URL, URL + "?view=full"):
        assert client.get(path).json() == original


@pytest.mark.parametrize("view", ["full", "compact"])
@pytest.mark.parametrize("condition,expected", [("missing", "failed"), ("review", "reviewing")])
def test_completed_snapshot_requires_delivered_children(client, monkeypatch, view, condition, expected):
    run = saved_run()
    if condition == "missing":
        run.generation_jobs = []
    else:
        run.generation_jobs[0].outputs[0].review.analysis_mode = "vision_pending"
    monkeypatch.setattr(main, "get_run_snapshot", lambda rid: run)
    data = client.get(URL + "?view=" + view).json()
    assert data["status"] == data["progress_summary"]["status"] == expected
    assert run.status == "completed"


@pytest.mark.parametrize("status", ["created", "planning", "reviewing", "generating", "waiting_for_user",
                                    "failed", "cancelled", "blocked_by_policy"])
def test_status_and_errors_are_not_reinterpreted(client, monkeypatch, status):
    run = saved_run(0)
    run.status = status
    if status == "failed":
        run.generation_jobs[0].status = "failed"
        run.generation_jobs[0].error = {
            "error_code": "bridge_terminal", "message": "Resume the same job", "retryable": False,
            "detail": {"state": "billing_finalization_paused", "attention_code": "attention", "raw": "private"},
        }
    elif status == "reviewing":
        run.generation_jobs = saved_run().generation_jobs
        run.generation_jobs[0].outputs[0].review.analysis_mode = "vision_pending"
    else:
        run.generation_jobs = []
        run.next_actions = ["Check status"]
    monkeypatch.setattr(main, "get_run_snapshot", lambda rid: run)
    payload = client.get(URL + "?view=compact").json()
    assert payload["status"] == status
    assert "private" not in json.dumps(payload)
    if status == "failed":
        assert payload["generation_jobs"][0]["error"] == {
            "error_code": "bridge_terminal", "message": "Resume the same job", "retryable": False,
            "detail": {"state": "billing_finalization_paused", "attention_code": "attention"},
        }
    elif status == "reviewing":
        assert payload["generation_jobs"][0]["outputs"][0]["review"]["analysis_mode"] == "vision_pending"
    else:
        assert payload["generation_jobs"] == [] and payload["next_actions"] == run.next_actions


@pytest.mark.parametrize("view", ["compact", "full"])
@pytest.mark.parametrize("history", [False, True])
def test_terminal_canvas_failure_is_visible_on_original_run(client, monkeypatch, history, view):
    run = saved_run(0)
    run.status = "failed"
    job, = run.generation_jobs
    job.status = "failed"
    job.error = {"error_code": "bridge_terminal", "retryable": False, "message": "Wrong aspect ratio.",
                 "detail": {"state": "bridge_canvas_mismatch", "raw": "private diagnostic"}}
    monkeypatch.setattr(main, "get_run_snapshot", lambda rid: None if history else run)
    monkeypatch.setattr(main.repository, "get_creative_run", lambda rid: run if history else pytest.fail("wrong store"))
    for _ in range(2):
        payload = client.get(URL + "?view=" + view).json()
        assert payload["status"] == "failed" and payload["failure_code"] == "bridge_canvas_mismatch"
        error = payload["generation_jobs"][0]["error"]
        assert error["error_code"] == "bridge_terminal" and error["retryable"] is False
        assert error["detail"]["state"] == "bridge_canvas_mismatch"
        assert view == "full" or "private" not in json.dumps(payload)
    assert run.failure_code is None
    run.failure_code = "previous_failure"
    assert client.get(URL).json()["failure_code"] == "previous_failure"
    run.failure_code = None
    job.run_id = "different"
    assert client.get(URL).json()["failure_code"] is None


def test_invalid_view_and_missing_run(client, monkeypatch):
    monkeypatch.setattr(main, "get_run_snapshot", lambda rid: None)
    monkeypatch.setattr(main.repository, "get_creative_run", lambda rid: None)
    for query in ("?view=", "?view=unknown", "?view=compact&view=full"):
        assert client.get(URL + query).status_code == 422
    missing = client.get(URL + "?view=compact")
    assert missing.status_code == 404 and missing.json()["detail"]["error_code"] == "run_not_found"
