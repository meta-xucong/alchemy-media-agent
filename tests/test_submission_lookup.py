"""In-process delegated calls. No remote planner, renderer, runner, or payment."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from test_api_access_keys import native, headers

V3 = "/api/v3/creative-agent"
KEY = "12345678-1234-4123-a123-1234567890ab"
JOB_KEY = "12345678-1234-4123-a123-1234567890cd"


@pytest.fixture
def scope(native, monkeypatch, tmp_path):
    from app.repositories.memory import MemoryRepository
    from app.services import session_service, image_service
    from alchemy_creative_agent_3_0.app.project_mode.store import PersistentProjectStore
    from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
    from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService

    def reopen():
        repo = MemoryRepository(tmp_path/"v1.sqlite3")
        for module in (native.main, image_service, session_service):
            monkeypatch.setattr(module, "repository", repo)
        handlers = V3ProductRouteHandlers(service=V3ProductApiService(),project_store=PersistentProjectStore(tmp_path/"v3"))
        monkeypatch.setattr(native.main,"v3_route_handlers", handlers)
    reopen()
    native.reopen = reopen
    native.scheduled = []
    native.owner = headers(native.store.create(101,"client",["v1","v3"])["secret"])
    native.other = headers(native.store.create(202,"client2",["v1","v3"])["secret"])
    monkeypatch.setattr(image_service, "_emit_image_events", lambda *_:None)
    async def fake(job_id,*args,**kw):
        native.scheduled.append(job_id)
    monkeypatch.setattr(native.main,"run_submitted_image_job",fake)
    monkeypatch.setattr(native.main,"_start_v3_project_planning_background",lambda pid,oid,*a:not native.scheduled.append(oid))
    return native


def deny(*args,**kw):
    raise HTTPException(404,"removed asset")


@pytest.mark.parametrize("v3",[False,True])
def test_lookup_replay_after_restart_with_expired_inputs(scope, monkeypatch, v3):
    s=scope
    first = V3+"/projects" if v3 else "/v1/sessions"
    lookup = V3+"/project-submissions/" if v3 else "/v1/session-submissions/"
    validator = "_require_v3_uploaded_assets_visible" if v3 else "_require_job_assets_visible"
    check = Mock()
    monkeypatch.setattr(s.main, validator, check)
    body = {"user_goal":"Poster","uploaded_asset_ids":["asset_a"]} if v3 else {"project_id":"external"}
    start = {**s.owner, "Idempotency-Key":KEY}
    key = {**s.owner, "Idempotency-Key":JOB_KEY} if v3 else s.owner
    missing = s.client.get(lookup+KEY,headers=s.owner)
    assert missing.status_code == 404
    response = s.client.post(first,json=body,headers=start)
    assert response.status_code == 200, response.text[:400]
    root_id = response.json()["project"]["project_id"] if v3 else response.json()["id"]
    assert "creation_digest" not in response.text
    order = first+"/"+root_id+"/jobs" if v3 else "/v1/image/jobs"
    data = ({"user_input":"Poster","uploaded_asset_ids":["asset_a"],"auto_generate":{"count":1}} if v3
            else {"session_id":root_id,"prompt":"Poster","idempotency_key":JOB_KEY})
    result = s.client.post(order,headers=key,json=data)
    assert result.status_code==200, result.text[:300]
    original = result.json()["metadata"]["current_operation"]["operation_id"] if v3 else result.json()["id"]
    if v3:
        # Keyed clients deployed before the fix reject empty-string identifiers.
        assert result.json()["status"] == "planning" and "job_id" not in result.json()
        replay = s.client.post(order, headers=key, json=data).json()
        assert "job_id" not in replay and replay["metadata"]["current_operation"]["operation_id"] == original
    assert s.scheduled == [original]
    s.reopen()
    monkeypatch.setattr(s.main,validator,deny)
    parent = {"project_id" if v3 else "session_id":root_id}
    child = {**parent, "operation_id" if v3 else "job_id":original}
    sub = first+"/"+root_id+("/job-submissions/" if v3 else "/image-submissions/")+JOB_KEY
    for path, expected in [(lookup+KEY.upper(),parent),(sub,child)]:
        recovered = s.client.get(path,headers=s.owner)
        assert recovered.status_code==200 and recovered.json()==expected
        assert "no-store" in recovered.headers["cache-control"]
        assert s.client.get(path,headers=s.other).status_code==404
    assert s.client.post(first,headers=start,json=body).status_code==200
    assert s.client.post(order,headers=key,json=data).status_code==200
    assert s.client.post(first,headers=start,json={**body,"title":"different"}).status_code==409
    changed = {**data, "user_input" if v3 else "prompt":"changed"}
    assert s.client.post(order,headers=key,json=changed).status_code==409
    if v3:
        assert s.client.post(first,headers={**start,"Idempotency-Key":str(uuid4())},json=body).status_code==404
        key={**key,"Idempotency-Key":str(uuid4())}
    else:
        data={**data,"idempotency_key":str(uuid4())}
    assert s.client.post(order,headers=key,json=data).status_code==404
    assert s.scheduled == [original]


@pytest.mark.parametrize("v3",[False,True])
def test_conflicting_concurrent_creation_has_one_owner(scope, v3):
    s = scope
    url = V3+"/projects" if v3 else "/v1/sessions"
    def submit(value):
        return s.client.post(url,json={"user_goal" if v3 else "project_id":value},
                             headers={**s.owner,"Idempotency-Key":KEY})
    with ThreadPoolExecutor(max_workers=2) as workers:
        responses=list(workers.map(submit, ["blue","green"]))
    assert sorted(r.status_code for r in responses)==[200,409]
    assert not s.scheduled


def test_read_only_job_poll_cannot_start_a_lost_handoff_or_expire_work(scope, monkeypatch):
    service = scope.main.v3_route_handlers.service
    record = Mock(status="planned")
    record.request.metadata = {"veyra_user_id": 101}
    status = {"job_id": "held", "status": "planned", "metadata": {"project_id": "project1"}}
    projection = Mock()
    projection.model_dump.return_value = status
    watchdog = Mock()
    handoff = Mock(return_value=status)
    monkeypatch.setattr(service.job_store, "get", lambda job_id: record)
    monkeypatch.setattr(service, "_expire_background_generation_if_due", watchdog)
    monkeypatch.setattr(service, "_partial_output_recovery_status", lambda _: projection)
    monkeypatch.setattr(scope.main, "_recover_v3_planned_auto_generation", handoff)
    url = V3 + "/jobs/held"
    assert scope.client.get(url + "?read_only=true", headers=scope.other).status_code == 404
    assert scope.client.get(url + "?read_only=true", headers=scope.owner).json()["status"] == "planned"
    watchdog.assert_not_called()
    handoff.assert_not_called()
    assert scope.client.get(url, headers=scope.owner).status_code == 200
    watchdog.assert_called_once()
    handoff.assert_called_once()


def test_historical_project_without_creation_digest_is_read_only(scope):
    s = scope
    payload = {"user_goal": "Original"}
    headers = {**s.owner, "Idempotency-Key": KEY}
    result = s.client.post(V3+"/projects", headers=headers, json=payload)
    pid = result.json()["project"]["project_id"]
    store = s.main.v3_route_handlers.project_service.project_store
    project = store.get_project(pid)
    project.metadata.pop("doc277_creation_digest")
    store.save_project(project)
    s.reopen()
    assert s.client.get(V3+"/project-submissions/"+KEY, headers=s.owner).json() == {"project_id":pid}
    assert s.client.post(V3+"/projects", headers=headers, json=payload).status_code == 409
    assert not s.scheduled
