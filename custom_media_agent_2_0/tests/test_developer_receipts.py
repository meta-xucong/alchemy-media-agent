"""Account and receipt boundary. No worker is started in this suite."""
from dataclasses import replace
from types import SimpleNamespace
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


@pytest.fixture
def delegate(api, monkeypatch):
    monkeypatch.setattr(main, "verify_access_headers", lambda *args, **kwargs: {"user_id": 25, "surfaces": ["v2"]})
    api.headers["x-alchemy-access-user"] = "25"
    records = {
        "a": SimpleNamespace(asset_id="a", veyra_user_id=25, status="ready"),
        "b": SimpleNamespace(asset_id="b", veyra_user_id=26, status="ready"),
        "c": SimpleNamespace(asset_id="c", veyra_user_id=None, status="ready"),
        "d": SimpleNamespace(asset_id="d", veyra_user_id=25, status="stored"),
    }
    monkeypatch.setattr(main, "get_uploaded_asset", records.get)
    return api, records


@pytest.mark.parametrize("route", ["creative/runs/async", "creative/runs", "image/jobs"])
@pytest.mark.parametrize("asset,status", [("b", 403), ("c", 403), ("d", 422), ("unknown", 404)])
def test_delegated_reference_before_generation(delegate, monkeypatch, route, asset, status):
    client, _ = delegate
    async def unexpected(*args, **kwargs):
        pytest.fail("Should reject before capacity, queue or provider")
    monkeypatch.setattr(main, "run_with_generation_capacity", unexpected)
    monkeypatch.setattr(main, "_enqueue_creative_run", unexpected)
    items = [{"asset_id": name, "role": "subject_reference"} for name in ["a", asset]]
    field = "input_images" if route == "image/jobs" else "assets"
    body = {"prompt_plan": {"plan_id": "p", "mode": "smart_enhance", "prompt": "x"}} if field == "input_images" else {"user_prompt": "x"}
    res = client.post("/api/v2/" + route, json={**body, field: items})
    assert res.status_code == status
    assert res.json()["detail"]["fields"][0]["loc"] == ["body", field, 1, "asset_id"]


def test_receipt_wins_after_original_upload_removed(delegate):
    client, records = delegate
    url = "/api/v2/creative/runs/async"
    headers = {"Idempotency-Key": str(uuid4())}
    body = {"user_prompt": "x", "assets": [{"asset_id": "a"}]}
    assert client.get("/api/v2/uploads/c").status_code == 403
    first = client.post(url, headers=headers, json=body)
    assert first.status_code == 202
    records.clear()
    assert client.post(url, headers=headers, json=body).json()["run_id"] == first.json()["run_id"]
    with task_queue._connect() as db:
        assert [tuple(r) for r in db.execute("select run_id,attempts from v2_tasks")] == [(first.json()["run_id"], 0)]


def test_delegated_low_level_input_uses_owned_upload_only(delegate, monkeypatch):
    client, _ = delegate
    calls = []

    async def capture(job, *, job_id):
        assert job_id.startswith("job_")
        calls.append(job)
        return SimpleNamespace(status="completed", job_id=job_id)

    async def offline(handler):
        return await handler()

    monkeypatch.setattr(main, "create_image_job", capture)
    monkeypatch.setattr(main, "run_with_generation_capacity", offline)
    res = client.post("/api/v2/image/jobs", json={
        "prompt_plan": {"plan_id": "p", "mode": "smart_enhance", "prompt": "x"},
        "input_images": [{"asset_id": "a", "role": "subject_reference", "source_url": "https://invalid.test/"}],
    })
    assert res.status_code == 202
    assert len(calls) == 1 and calls[0].veyra_user_id == 25
    assert calls[0].input_images[0].asset_id == "a" and calls[0].input_images[0].source_url is None
