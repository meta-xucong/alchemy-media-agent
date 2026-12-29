"""In-process delegated calls. No remote planner, renderer, runner, or payment."""
import base64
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


@pytest.mark.parametrize("old_key", ["order:2026.001", " Order A  ", "x"*129, "订单/三?#%", "A"*400])
def test_legacy_image_key_preserves_exact_bytes_without_expanding_path_permissions(scope, old_key):
    s = scope
    sid = s.client.post("/v1/sessions", headers=s.owner, json={"project_id":"legacy"}).json()["id"]
    body = {"prompt":"original", "session_id":sid, "idempotency_key":old_key}
    job = s.client.post("/v1/image/jobs", headers=s.owner, json=body).json()["id"]
    s.reopen()
    route = f"/v1/sessions/{sid}/image-submissions"
    key = base64.urlsafe_b64encode(old_key.encode()).decode().rstrip("=")
    header = "X-Alchemy-Image-Key"
    response = s.client.get(route, headers={**s.owner, header:key})
    assert response.status_code == 200 and response.json() == {"job_id":job, "session_id":sid}
    assert s.client.get(route, headers={**s.other, header:key}).status_code in (403,404)
    wrong = base64.urlsafe_b64encode((old_key+" ").encode()).decode().rstrip("=")
    assert s.client.get(route, headers={**s.owner, header:wrong}).status_code == 404
    for value in ("", "a", "/*", "abc=", "_w", "QR"):
        assert s.client.get(route, headers={**s.owner, header:value}).status_code == 422
    assert s.client.get(route, headers=[*s.owner.items(), (header,key), (header,key)]).status_code == 422
    assert s.client.post("/v1/image/jobs", headers=s.owner, json=body).json()["id"] == job
    assert s.client.post("/v1/image/jobs", headers=s.owner, json={**body,"prompt":"new"}).status_code == 409
    assert s.scheduled == [job]


@pytest.fixture
def message_session(scope, monkeypatch):
    from app.services import session_service

    # A message must never invoke the old synchronous generation path.
    async def forbid(*args, **kwargs):
        pytest.fail("Message dispatched a provider outside normal submission")

    monkeypatch.setattr(session_service, "create_image_job", forbid, raising=False)
    sid = scope.client.post("/v1/sessions", headers=scope.owner, json={"project_id": "example"}).json()["id"]
    return sid, f"/v1/sessions/{sid}/messages"


def test_message_never_infers_a_paid_action_from_text(scope, message_session):
    sid, url = message_session
    for text, target in [
        ("不要生成图片，只讲解海报排版", None), ("生成 1 张电商主图", "auto"),
        ("Generate a poster", "auto"), ("图片", "revise"), ("海报", "batch"),
    ]:
        payload = {"text": text, "preferences": {"target": "image", "count": 4}}
        if target:
            payload["target"] = target
        response = scope.client.post(url, json=payload, headers=scope.owner)
        assert response.status_code == 200
        assert response.json()["job_ids"] == [] and response.json()["assistant_text"]
    assert not scope.scheduled and not scope.main.repository.list_jobs(session_id=sid)


def test_message_image_validates_before_admission(scope, message_session):
    sid, url = message_session
    for name, value in [("count", 0), ("count", 11), ("count", "many"),
                        ("output_format", "bmp"), ("quality", "unknown"), ("output_compression", 101)]:
        invalid = {"target": "image", "text": "Poster", "preferences": {name: value}}
        response = scope.client.post(url, json=invalid, headers=scope.owner)
        assert response.status_code == 422
        assert response.json()["diagnostic"]["fields"][0]["path"] == "body.preferences." + name
    response = scope.client.post(url, json={"target": "image", "text": " "}, headers=scope.owner)
    assert response.status_code == 422
    assert response.json()["diagnostic"]["fields"][0]["path"] == "body.text"
    assert not scope.scheduled and not scope.main.repository.list_jobs(session_id=sid)


@pytest.mark.parametrize("key", [JOB_KEY, None])
def test_message_image_shares_original_job_and_replay_after_restart(scope, message_session, monkeypatch, key):
    sid, path = message_session
    fields = {"count": 2, "quality": "high", "output_format": "webp"}
    shared = {"asset_ids": ["asset_a"]}
    if key:
        shared["idempotency_key"] = key
    body = {**shared, "text": "Poster", "target": "image", "preferences": fields}
    standard = {**shared, **fields, "session_id": sid, "prompt": "Poster"}
    check = Mock()
    monkeypatch.setattr(scope.main, "_require_job_assets_visible", check)
    assert scope.client.post(path, headers=scope.other, json=body).status_code == 404
    assert not check.called
    first = scope.client.post(path, headers=scope.owner, json=body)
    assert first.status_code == 200 and len(first.json()["job_ids"]) == 1
    job_id = first.json()["job_ids"][0]
    assert check.call_count == 1 and scope.scheduled == [job_id]
    scope.reopen()
    monkeypatch.setattr(scope.main, "_require_job_assets_visible", deny)
    replay = scope.client.post(path, headers=scope.owner, json=body)
    assert replay.json()["job_ids"] == [job_id]
    same = scope.client.post("/v1/image/jobs", headers=scope.owner, json=standard)
    assert same.json()["id"] == job_id
    if key:
        assert scope.client.get(f"/v1/sessions/{sid}/image-submissions/{key}", headers=scope.owner).json()["job_id"] == job_id
        assert scope.client.post(path, headers=scope.owner, json={**body, "text": "other"}).status_code == 409
    assert scope.client.post(path, headers=scope.owner, json={**body, "idempotency_key": KEY}).status_code == 404
    assert scope.scheduled == [job_id] and len(scope.main.repository.list_jobs(session_id=sid)) == 1


def test_concurrent_message_and_image_job_only_schedule_once(scope, message_session):
    sid, path = message_session
    message = {"text": "Poster", "target": "image", "idempotency_key": JOB_KEY}
    direct = {"prompt": "Poster", "session_id": sid, "idempotency_key": JOB_KEY}
    with ThreadPoolExecutor(max_workers=2) as workers:
        a = workers.submit(scope.client.post, path, headers=scope.owner, json=message)
        b = workers.submit(scope.client.post, "/v1/image/jobs", headers=scope.owner, json=direct)
        assert a.result().json()["job_ids"] == [b.result().json()["id"]] == scope.scheduled
    assert len(scope.main.repository.list_jobs(session_id=sid)) == 1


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
    record = Mock(job_id="held", status="planned", account_image_billing=None)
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
