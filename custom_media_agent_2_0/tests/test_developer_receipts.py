"""Account and receipt boundary. No worker is started in this suite."""
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import main
from app.repositories.memory import InMemoryV2Repository
from app.schemas import CreateCreativeRunRequest
from app.services import task_queue
from test_compact_run_view import saved_run, URL


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, veyra_auth_enabled=True))
    monkeypatch.setattr(task_queue, "settings", replace(task_queue.settings, task_queue_db_path=tmp_path/"jobs.sqlite3"))
    monkeypatch.setattr(main, "repository", InMemoryV2Repository(tmp_path/"repo.sqlite3"))
    monkeypatch.setattr(main, "verify_session_token", lambda token: int(token))
    return TestClient(main.app, headers={"authorization": "Bearer 25"})


@pytest.mark.parametrize("view", ["full", "compact"])
def test_run_and_output_must_agree_with_owner(api, view):
    run = saved_run()
    run.generation_jobs[0].outputs[0].metadata["veyra_user_id"] = 25
    main.repository.save_creative_run(run)
    url = URL+"?view="+view
    assert api.get(url).status_code == 200
    assert api.get(url, headers={"Authorization": "Bearer 26"}).status_code == 404
    run.generation_jobs[0].outputs[0].metadata["veyra_user_id"] = 26
    main.repository.save_creative_run(run)
    assert api.get(url).status_code == 404


def test_unattributed_legacy_run_and_owned_direct_run(api):
    run = saved_run()
    run.generation_jobs.clear()
    main.repository.save_creative_run(run)
    assert api.get(URL).status_code == 404
    run = main.creative_manager.build_queued_run(CreateCreativeRunRequest(user_prompt="x", veyra_user_id=25))
    main.repository.save_creative_run(run)
    url = "/api/v2/creative/runs/" + run.run_id
    assert api.get(url).status_code == 200
    assert "veyra_user_id" not in api.get(url).json()
    assert api.get(url, headers={"Authorization": "Bearer 26"}).status_code == 404


def test_lost_receipt_is_an_owner_only_read_even_before_planning(api):
    key = str(uuid4())
    path = "/api/v2/creative/submissions/" + key
    assert api.get(path).status_code == 404
    assert api.get(path+"x").status_code == 422
    assert not task_queue.settings.task_queue_db_path.exists()
    body = {"user_prompt": "private source", "veyra_user_id": 26}
    original = api.post("/api/v2/creative/runs/async", headers={"Idempotency-Key": key}, json=body)
    assert original.status_code == 202
    run_id = original.json()["run_id"]
    url = "/api/v2/creative/runs/" + run_id
    assert api.get(url).status_code == 200
    for route in (path, url, url+"?view=compact"):
        assert api.get(route, headers={"Authorization":"Bearer 26"}).status_code == 404
    for _ in range(2):
        receipt = api.get(path)
        assert receipt.json() == {"run_id": run_id}
        assert "no-store" in receipt.headers["cache-control"]
    conflict = api.post("/api/v2/creative/runs/async", headers={"Idempotency-Key":key}, json={"user_prompt":"changed"})
    assert conflict.status_code == 409
    with task_queue._connect() as db:
        assert [tuple(r) for r in db.execute("select run_id,attempts from v2_tasks")] == [(run_id,0)]
