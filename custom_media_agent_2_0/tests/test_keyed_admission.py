"""Real HTTP/admission boundaries and private SQLite files. No external provider or wallet."""
import asyncio
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.repositories.memory import InMemoryV2Repository, utc_now
from app.schemas import CreateCreativeRunRequest, ImageJob, ImageOutput, ImagePromptPlan
from app.services import generation, queue_worker, task_queue as queue

ROOT = "/api/v2"
RUN = ROOT + "/creative/runs"
REV = ROOT + "/outputs/out_x/revisions"
IMAGE = ROOT + "/image/jobs"
PLAN = {"prompt_plan": {"plan_id": "p", "mode": "smart_enhance", "prompt": "card"}}
REQUEST = {"user_prompt": "blue", "output": {"count": 1}}


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, veyra_auth_enabled=True))
    monkeypatch.setattr(queue, "settings", replace(queue.settings, task_queue_db_path=tmp_path / "tasks.db"))
    monkeypatch.setattr(main, "verify_session_token", lambda token: int(token))
    repo = InMemoryV2Repository(tmp_path / "repo.db")
    monkeypatch.setattr(main, "repository", repo)
    calls, debits, sources = [], [], []

    def bill(identifier):
        calls.append(identifier)
        debits.append(generation._billing_idempotency_key(SimpleNamespace(key="fixture"), identifier))

    def delivered(run):
        bill(run.run_id)
        now = utc_now()
        job_id = "job_" + run.run_id
        output = ImageOutput(output_id="out_" + job_id, job_id=job_id, url="/fixture.png", created_at=now)
        job = ImageJob(job_id=job_id, run_id=run.run_id, status="completed", veyra_user_id=25,
                       prompt_plan=ImagePromptPlan(**PLAN["prompt_plan"]), provider_id="offline",
                       model="fixture", outputs=[output], created_at=now, updated_at=now)
        return run.model_copy(update={"generation_jobs": [job], "status": "completed"})

    async def direct(body, *, run_id=None):
        run = main.creative_manager.build_queued_run(body)
        run.run_id = run_id or run.run_id
        return repo.save_creative_run(delivered(run))

    async def queued(body, run_id):
        return delivered(queue.get_run_snapshot(run_id))

    async def image(body, *, job_id=None):
        identifier = job_id or str(uuid4())
        bill(identifier)
        return repo.save_image_job(ImageJob(
            job_id=identifier, status="completed", veyra_user_id=body.veyra_user_id,
            prompt_plan=body.prompt_plan, model="fixture", provider_id="offline",
            created_at=utc_now(), updated_at=utc_now(),
        ))

    async def visible(*args, **kwargs):
        return {"user_id": 25}

    def revision(source, body, **kwargs):
        sources.append(source)
        return CreateCreativeRunRequest(user_prompt=body.feedback or "revision", mode_hint="revision",
                                        edit_source_asset_id=str(uuid4()))

    monkeypatch.setattr(main, "_require_output_visible", visible)
    monkeypatch.setattr(main, "build_revision_request", revision)
    monkeypatch.setattr(main.creative_manager, "run", direct)
    monkeypatch.setattr(main, "create_image_job", image)
    monkeypatch.setattr(queue_worker, "_preflight_veyra_balance", lambda *a: _no_preflight())
    key = str(uuid4())
    return SimpleNamespace(client=TestClient(main.app, headers={"Authorization": "Bearer 25"}),
                           calls=calls, debits=debits, sources=sources, worker=SimpleNamespace(complete_queued_run=queued),
                           key=key, headers={"Idempotency-Key": key}, lookup=ROOT+"/creative/submissions/"+key)


async def _no_preflight():
    return None


def test_legacy_inline_result_or_bounded_handoff_without_reusing_unkeyed_requests(isolated, monkeypatch):
    f = isolated
    assert f.client.post(RUN, json=REQUEST).json()["generation_jobs"][0]["outputs"]
    original = main.creative_manager.run
    release = asyncio.Event()

    async def slow(body, *, run_id):
        await release.wait()
        return await original(body, run_id=run_id)

    monkeypatch.setattr(main.creative_manager, "run", slow)
    monkeypatch.setattr(main, "_LEGACY_DIRECT_INLINE_SECONDS", 0.01)

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://offline",
                                     headers={"Authorization": "Bearer 25"}) as client:
            try:
                response = await asyncio.wait_for(client.post(RUN, json=REQUEST), 2)
                assert response.status_code == 202 and response.json()["status"] == "queued"
                assert response.json()["run_id"] not in f.calls
            finally:
                release.set()
                await asyncio.gather(*tuple(main._direct_executions))
            assert (await client.get(response.headers["Location"])).json()["status"] == "completed"
            assert len(set(f.calls)) == len(set(f.debits)) == 2

    asyncio.run(scenario())


@pytest.mark.parametrize("route,body", [(RUN, REQUEST), (REV, {"feedback": "blue"}), (IMAGE, PLAN)])
def test_slow_direct_receipt_survives_client_exit_and_keeps_capacity(isolated, monkeypatch, route, body):
    """Replay the 120 s proxy / 401 s delivery ordering without sleeping for either."""
    f = isolated
    monkeypatch.setattr(queue, "settings", replace(queue.settings, max_concurrent_image_generations=1))
    target, name = (main, "create_image_job") if route == IMAGE else (main.creative_manager, "run")
    original = getattr(target, name)
    started, release, delivered = asyncio.Event(), asyncio.Event(), asyncio.Event()
    executions = []

    async def blocked(request, **ids):
        executions.append(ids)
        started.set()
        await release.wait()
        result = await original(request, **ids)
        delivered.set()
        return result

    monkeypatch.setattr(target, name, blocked)

    def client():
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),
                                 base_url="http://offline", headers={"Authorization": "Bearer 25"})

    async def scenario():
        try:
            async with client() as first:
                submit = asyncio.create_task(first.post(route, json=body, headers=f.headers))
                await asyncio.wait_for(started.wait(), 4)
                assert (await asyncio.wait([submit], timeout=1.5))[0], "POST still waits for completion"
                response = submit.result()
                assert response.status_code == 202 and response.json()["status"] == "queued"
                assert response.headers["Retry-After"] and "no-store" in response.headers["Cache-Control"]
            # Discard the HTTP connection and recover solely from the saved key.
            async with client() as reader:
                ids = (await reader.get(f.lookup)).json()
                assert executions == [ids]
                url = (IMAGE if route == IMAGE else RUN) + "/" + next(iter(ids.values()))
                assert response.headers["Location"] == url
                assert (await reader.get(url)).json() == {**ids, "status": "queued"}
                assert (await reader.get(url, headers={"Authorization": "Bearer 29"})).status_code == 404
                assert (await reader.post(route, json=body, headers=f.headers)).json() == {**ids, "status": "queued"}
                other = str(uuid4())
                assert (await reader.post(RUN, json=REQUEST, headers={"Idempotency-Key": other})).status_code == 429
                assert (await reader.get(ROOT + "/creative/submissions/" + other)).status_code == 404
                assert not f.debits and not queue_worker.process_next_task_once(f.worker, "queue")
                release.set()
                await asyncio.wait_for(delivered.wait(), 4)
                assert (await reader.get(url)).json()["status"] == "completed"
                assert executions == [ids] and len(f.calls) == len(f.debits) == 1
        finally:
            release.set()
            await asyncio.gather(submit, return_exceptions=True)
            await asyncio.gather(*list(getattr(main, "_direct_executions", ())), return_exceptions=True)

    asyncio.run(asyncio.wait_for(scenario(), 12))


@pytest.mark.parametrize("route,body", [(RUN, REQUEST), (REV, {"feedback": "blue"})])
@pytest.mark.parametrize("async_first", [True, False])
def test_dropped_reply_switch_transport_has_one_receipt_and_one_debit(isolated, route, body, async_first):
    f = isolated
    first, second = ([route+"/async", route] if async_first else [route, route+"/async"])
    accepted = f.client.post(first, headers=f.headers, json=body)
    assert accepted.status_code == 202
    run_id = accepted.json()["run_id"]
    # Lost response, next process, same account, different transport.
    fresh = TestClient(main.app, headers={"Authorization": "Bearer 25"})
    replay = fresh.post(second, headers={"Idempotency-Key": f.key.upper()}, json=body)
    assert replay.status_code == 202 and replay.json()["run_id"] == run_id
    assert fresh.get(f.lookup).json() == {"run_id": run_id}
    assert fresh.get(f.lookup, headers={"Authorization": "Bearer 27"}).status_code == 404
    assert queue_worker.process_next_task_once(f.worker, "fixture") is async_first
    assert not queue_worker.process_next_task_once(f.worker, "again")
    assert fresh.post(first, headers=f.headers, json=body).json()["run_id"] == run_id
    assert fresh.get(RUN+"/"+run_id).json()["status"] == "completed"
    changed = {"feedback": "red"} if route == REV else {"user_prompt": "red"}
    assert fresh.post(second, headers=f.headers, json=changed).status_code == 409
    if route == REV:
        assert fresh.post(REV.replace("out_x", "out_y"), headers=f.headers, json=body).status_code == 409
        assert f.sources == ["out_x"]
    assert fresh.post(IMAGE, headers=f.headers, json=PLAN).status_code == 409
    assert f.calls == [run_id] and len(f.debits) == 1


def test_job_replay_is_scoped_to_account_and_preserves_original(isolated):
    f = isolated
    first = f.client.post(IMAGE, headers=f.headers, json=PLAN)
    job = first.json()["job_id"]
    assert f.client.get(f.lookup).json() == {"job_id": job}
    assert f.client.post(IMAGE, headers=f.headers, json=PLAN).json()["job_id"] == job
    assert f.client.post(IMAGE, headers=f.headers, json={**PLAN, "provider_hint": "other"}).status_code == 409
    assert f.client.post(RUN+"/async", headers=f.headers, json=REQUEST).status_code == 409
    assert len(f.calls) == len(f.debits) == 1
    other = f.client.post(IMAGE, headers={**f.headers, "Authorization": "Bearer 26"}, json=PLAN)
    assert other.json()["job_id"] != job
    assert len(set(f.debits)) == 2


@pytest.mark.parametrize("route,body", [(RUN, REQUEST),(RUN+"/async", REQUEST),(IMAGE, PLAN),
                                         (REV, {}),(REV+"/async", {})])
def test_legacy_without_key_is_not_collapsed_and_invalid_key_rejected(isolated, route, body):
    f = isolated
    for value in ["order-id", str(uuid4()).replace("-", "")]:
        assert f.client.post(route, json=body, headers={"Idempotency-Key":value}).status_code == 422
    assert not f.calls and not f.sources
    ids = [f.client.post(route, json=body).json()["job_id" if route == IMAGE else "run_id"] for _ in range(2)]
    assert ids[0] != ids[1]


@pytest.mark.parametrize("routes,data", [([RUN, RUN+"/async"], REQUEST), ([IMAGE, IMAGE], PLAN)])
def test_two_clients_race_across_sqlite_connections(isolated, routes, data, monkeypatch):
    f = isolated
    async def capacity(handler):
        return await handler()
    monkeypatch.setattr(main, "run_with_generation_capacity", capacity)
    def post(path):
        return f.client.post(path, headers=f.headers, json=data)
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(post, routes * 2))
    # Two DB workers are deliberately bounded. Under backpressure a caller
    # must retry the identical key, never replace it to work around a 503.
    assert any(r.status_code == 202 for r in replies)
    for index, reply in enumerate(replies):
        if reply.status_code == 503:
            assert reply.json()["detail"]["error_code"] == "storage_busy"
            assert reply.headers["Retry-After"]
            replies[index] = post((routes * 2)[index])
    assert all(x.status_code == 202 for x in replies)
    field = "job_id" if routes[0] == IMAGE else "run_id"
    assert len({x.json()[field] for x in replies}) == 1
    queue_worker.process_next_task_once(f.worker, "one")
    assert len(f.calls) == len(f.debits) == 1


def test_pre_index_queue_and_replay_after_capacity_rejection(isolated, monkeypatch):
    f = isolated
    original = queue.settings
    monkeypatch.setattr(queue, "settings", replace(original, task_queue_max_pending=0))
    assert f.client.post(RUN+"/async", headers=f.headers, json=REQUEST).status_code == 429
    assert f.client.get(f.lookup).status_code == 404
    monkeypatch.setattr(queue, "settings", original)
    accepted = f.client.post(RUN+"/async", headers=f.headers, json=REQUEST).json()
    # Simulate the old on-disk state in the test's fresh private DB.
    with queue._connect() as db:
        db.execute("DROP TABLE v2_submissions")
    monkeypatch.setattr(queue, "settings", replace(original, task_queue_max_pending=0))
    assert f.client.get(f.lookup).json() == {"run_id": accepted["run_id"]}
    assert f.client.post(RUN, headers=f.headers, json=REQUEST).json()["run_id"] == accepted["run_id"]
    assert f.client.post(RUN, headers=f.headers, json={"user_prompt": "other"}).status_code == 409
    assert queue_worker.process_next_task_once(f.worker, "one")
    assert not queue_worker.process_next_task_once(f.worker, "two")
    assert f.calls == [accepted["run_id"]] and len(f.debits) == 1


def test_caller_disconnect_during_direct_operation(isolated, monkeypatch):
    f = isolated

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()
        submission = queue.Submission.from_request(main._submission_task_id(f.key, 25), 25, "image_job", {})
        body = main.CreateImageJobRequest(**PLAN, veyra_user_id=25)
        original = main.create_image_job
        async def operation(request, *, job_id):
            started.set()
            await release.wait()
            return await original(request, job_id=job_id)

        monkeypatch.setattr(main, "create_image_job", operation)
        caller = asyncio.create_task(main._run_direct(submission, body=body))
        await asyncio.wait_for(started.wait(), timeout=4)
        caller.cancel()
        try:
            receipt = await main._run_direct(submission, body=body)
            assert receipt.status_code == 202
            assert await main._recover_direct_submission(submission.task_id)
            assert not f.calls
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert (await main._replay(submission)).job_id == f.calls[0]

    asyncio.run(asyncio.wait_for(scenario(), timeout=8))
    assert f.calls == [f.client.get(f.lookup).json()["job_id"]] and len(f.debits) == 1


@pytest.mark.parametrize("route,body", [(RUN, REQUEST), (REV, {"feedback": "blue"}), (IMAGE, PLAN)])
def test_reboot_before_first_snapshot_resumes_exact_admission_once(isolated, monkeypatch, route, body):
    f = isolated
    task_id = main._submission_task_id(f.key, 25)
    target, name = (main, "create_image_job") if route == IMAGE else (main.creative_manager, "run")
    original = getattr(target, name)
    captured = []

    async def interrupt(request, **kwargs):
        captured.append((request, kwargs))
        raise RuntimeError("simulated exit before first write")

    monkeypatch.setattr(target, name, interrupt)
    with pytest.raises(RuntimeError, match="simulated exit"):
        f.client.post(route, headers=f.headers, json=body)
    ids = f.client.get(f.lookup).json()
    identifier = next(iter(ids.values()))
    assert captured[0][1] == ids
    resource = (IMAGE if route == IMAGE else RUN) + "/" + identifier
    assert f.client.get(resource).status_code == 202
    assert f.client.get(resource, headers={"Authorization": "Bearer 26"}).status_code == 404
    assert f.client.post(route, headers=f.headers, json=body).status_code == 202
    assert len(captured) == 1 and not f.calls

    async def resume(request, **kwargs):
        assert (request, kwargs) == captured[0]
        await asyncio.sleep(.04)
        return await original(request, **kwargs)

    monkeypatch.setattr(target, name, resume)
    assert queue.pending_direct_ids() == [task_id]

    async def restarted():
        await asyncio.gather(*(main._recover_direct_submission(task_id) for _ in range(2)))
        assert not await main._recover_direct_submission(task_id)
    asyncio.run(restarted())
    assert queue.pending_direct_ids() == []
    assert f.client.get(resource).json()["status"] == "completed"
    replay = f.client.post(route if route == IMAGE else route+"/async", headers=f.headers, json=body)
    assert replay.json()["status"] == "completed"
    assert f.calls == [identifier] and len(f.debits) == 1
    assert f.sources == (["out_x"] if route == REV else [])


def test_interruption_after_handoff_and_old_receipts_never_redispatch(isolated, monkeypatch):
    f = isolated
    original = main.create_image_job

    async def handed_off(request, **kwargs):
        job = await original(request, **kwargs)
        queue.persist_claimed_operation(lambda: main.repository.save_image_job(job))
        raise RuntimeError("lost result")

    monkeypatch.setattr(main, "create_image_job", handed_off)
    with pytest.raises(RuntimeError, match="lost result"):
        f.client.post(IMAGE, headers=f.headers, json=PLAN)
    assert not queue.pending_direct_ids()
    assert not asyncio.run(main._recover_direct_submission(main._submission_task_id(f.key, 25)))
    assert f.client.post(IMAGE, headers=f.headers, json=PLAN).json()["status"] == "completed"
    legacy = queue.Submission.from_request("legacy", 25, "image_job", {})
    queue.admit_direct(legacy, "job_legacy")
    assert f.client.get(IMAGE + "/job_legacy").json()["status"] == "pending_confirmation"
    assert not asyncio.run(main._recover_direct_submission("legacy"))
    assert len(f.calls) == len(f.debits) == 1


@pytest.mark.parametrize("binding", ["original", "legacy", "other_user", "other_run", "other_output"])
def test_direct_interruption_after_child_commit_only_exposes_bound_delivery(isolated, monkeypatch, binding):
    from app.services import render_bridge_primary

    f = isolated
    monkeypatch.setattr(render_bridge_primary, "load_frozen", lambda *a: None)

    async def interrupted(body, *, run_id):
        job = ImageJob(job_id="original", run_id=run_id, status="running", veyra_user_id=25,
                       prompt_plan=ImagePromptPlan(**PLAN["prompt_plan"]), model="fixture", provider_id="api",
                       created_at=utc_now(), updated_at=utc_now())
        queue.persist_claimed_operation(lambda: main.repository.save_image_job(job))
        run = main.creative_manager.build_queued_run(body).model_copy(update={
            "run_id": run_id, "status": "completed" if binding == "legacy" else "generating",
            "generation_jobs": [job]})
        main.repository.save_creative_run(run)
        f.calls.append(job.job_id)
        f.debits.append(job.job_id)
        output = ImageOutput(output_id="paid", job_id="other" if binding == "other_output" else job.job_id,
                             url="/paid.png", created_at=utc_now())
        main.repository.save_image_job(job.model_copy(update={
            "status": "completed", "outputs": [output], "veyra_user_id": 26 if binding == "other_user" else 25,
            "run_id": "other" if binding == "other_run" else run_id}))
        raise RuntimeError("lost parent write")

    monkeypatch.setattr(main.creative_manager, "run", interrupted)
    with pytest.raises(RuntimeError, match="lost parent write"):
        f.client.post(RUN, headers=f.headers, json=REQUEST)
    rid = f.client.get(f.lookup).json()["run_id"]
    for response in (f.client.get(RUN + "/" + rid), f.client.get(RUN + "/" + rid + "?view=compact"),
                     f.client.post(RUN + "/async", headers=f.headers, json=REQUEST)):
        data = response.json()
        assert data["run_id"] == rid
        if binding in {"original", "legacy"}:
            assert data["status"] == "completed"
            assert data["generation_jobs"][0]["outputs"][0]["output_id"] == "paid"
        else:
            assert data["status"] == "pending_confirmation" and "paid.png" not in response.text
    assert main.repository.get_creative_run(rid).generation_jobs[0].status == "running"
    assert f.calls == f.debits == ["original"] and not queue.pending_direct_ids()


def test_orphaned_running_api_is_not_a_receipt_for_resubmission(isolated, monkeypatch):
    f = isolated
    from app.services import render_bridge_primary
    monkeypatch.setattr(render_bridge_primary, "load_frozen", lambda *a: None)

    async def lost_after_dispatch(request, *, job_id):
        job = ImageJob(job_id=job_id, status="running", veyra_user_id=request.veyra_user_id,
                       prompt_plan=request.prompt_plan, model="fixture", provider_id="api",
                       created_at=utc_now(), updated_at=utc_now())
        queue.persist_claimed_operation(lambda: main.repository.save_image_job(job))
        assert main._submission_result(queue.Receipt("image_job", job_id, False), 25).status == "running"
        f.calls.append(job_id)
        raise TimeoutError("uncertain dispatch")

    monkeypatch.setattr(main, "create_image_job", lost_after_dispatch)
    with pytest.raises(TimeoutError):
        f.client.post(IMAGE, headers=f.headers, json=PLAN)
    job_id = f.client.get(f.lookup).json()["job_id"]
    assert not queue.pending_direct_ids()
    assert not asyncio.run(main._recover_direct_submission(main._submission_task_id(f.key, 25)))
    for response in [f.client.get(IMAGE+"/"+job_id), f.client.post(IMAGE, headers=f.headers, json=PLAN)]:
        assert response.status_code == 202
        assert response.json()["status"] == "pending_confirmation"
        assert response.json()["error"]["retryable"] is False
    assert f.calls == [job_id] and not f.debits


def test_direct_expired_owner_cannot_write_after_takeover(isolated):
    sub = queue.Submission.from_request("task", 25, "image_job", PLAN)
    queue.admit_direct(sub, "job", {**PLAN, "veyra_user_id": 25}, "abandoned")
    async def take_over():
        queue.claim_direct_start(sub.task_id, queue.current_lease_token.get())
    asyncio.run(queue.run_with_generation_capacity(take_over))
    with queue.direct_start(queue.DirectStart("task", "abandoned")), pytest.raises(queue.StaleTaskClaim):
        queue.persist_claimed_operation(lambda: isolated.calls.append("stale"))
    assert not isolated.calls


def test_restart_after_process_exit_without_any_client_or_http_retry(isolated):
    task_id = main._submission_task_id(isolated.key, 25)
    # Abrupt exit leaves both the SQLite admission and a live-looking lease.
    subprocess.run([sys.executable, "-B", "-c", """
from dataclasses import replace
from pathlib import Path
import asyncio, os, sys
from app.services import task_queue as queue
from app.schemas import CreateCreativeRunRequest
queue.settings = replace(queue.settings, task_queue_db_path=Path(sys.argv[1]))
async def stop():
    payload = CreateCreativeRunRequest(user_prompt="fixture", veyra_user_id=25).model_dump(mode="json")
    sub = queue.Submission.from_request(sys.argv[2], 25, "creative_run", payload)
    queue.admit_direct(sub, "run_reboot", payload, queue.current_lease_token.get())
    os._exit(0)
asyncio.run(queue.run_with_generation_capacity(stop))
""", str(queue.settings.task_queue_db_path), task_id], check=True, timeout=25)
    queue.initialize_task_queue()
    with queue._connect() as conn:
        conn.execute("UPDATE resource_leases SET lease_until=0")  # portable clock advance
    for pending in queue.pending_direct_ids():
        assert not asyncio.run(main._recover_direct_submission(pending))
    assert isolated.calls == ["run_reboot"] and len(isolated.debits) == 1
    assert not queue.pending_direct_ids()
