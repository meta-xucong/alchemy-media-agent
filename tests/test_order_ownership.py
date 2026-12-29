"""Sanitized, offline replays of the 2026-12-29 receipt audit. No task submissions."""
import base64
from types import SimpleNamespace as Obj
import pytest
from test_api_access_keys import native, headers
from app.repositories.memory import MemoryRepository
from app.schemas import Session, GenerationJob, GenerationOutput

K = "12345678-1234-4123-a123-1234567890ab"
KEY = "X-Alchemy-Order-Key"
URL = "/v1/order-ownership?parent_id=ses_A&task_id=job_A"


def auth(native, product, owner=101):
    return headers(native.store.create(owner, "test", [product])["secret"])


@pytest.fixture
def history(native, tmp_path, monkeypatch):
    repo = MemoryRepository(tmp_path / "old.sqlite3")
    monkeypatch.setattr(native.main, "repository", repo)
    def add(sid, job, key, owner=101):
        repo.sessions[sid] = Session(id=sid, project_id="legacy", created_at="date", veyra_user_id=owner)
        repo.jobs[job] = GenerationJob(id=job, session_id=sid, job_type="image", status="ready",
            outputs=[GenerationOutput(id="out_"+job, job_id=job, url="private")],
            idempotency_key=key, trace_id="trace", created_at="date", updated_at="date")
    native.add = add
    return native


def test_v1_rotation_and_ambiguous_keys(history):
    h = history
    original = " 订单/42 #? "
    h.add("ses_A", "job_A", original)
    h.add("ses_B", "job_B", original, 202)
    proof = {KEY: base64.urlsafe_b64encode(original.encode()).decode().rstrip("=")}
    a = h.store.create(101, "first", ["v1"])
    b = auth(h, "v1")
    for token in (headers(a["secret"]), b):
        r = h.client.get(URL, headers={**token, **proof})
        assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
        assert r.json() == dict(verified=True, product="v1", proof="key", task_id="job_A", parent_id="ses_A")
    h.store.revoke(a["key"]["id"], owner_id=101, actor_id=101)
    assert h.client.get(URL, headers={**headers(a["secret"]), **proof}).status_code == 401
    assert h.client.get(URL, headers={**b, **proof}).status_code == 200
    for other in (202, 999):
        denied = {**auth(h, "v1", other), **proof}
        for path in (URL, URL.replace("job_A", "job_missing")):
            r = h.client.get(path, headers=denied)
            assert r.status_code == 404 and "private" not in r.text
    assert h.client.get(URL, headers={**auth(h,"v2"), **proof}).status_code == 403
    assert h.client.get(URL, headers={**headers(), **proof}).status_code == 401
    for path in (URL+"&task_id=job_B", URL.replace("ses_A", "ses_B"), URL+"&owner=101"):
        assert h.client.get(path, headers={**b, **proof}).status_code >= 400
    assert h.client.get(URL+"&proof=history", headers=b).status_code == 404
    h.add("ses_A", "job_dup", original)
    assert h.client.get(URL, headers={**b, **proof}).status_code == 404


def test_unkeyed_v1_requires_owned_session_and_explicit_history(history):
    h = history
    key = auth(h,"v1")
    h.add("ses_A","job_A",None)
    assert h.client.get(URL, headers=key).status_code >= 400
    assert h.client.get(URL+"&proof=history", headers=key).status_code == 200
    h.add("ses_A","job_A",None, None)
    assert h.client.get(URL+"&proof=history", headers=key).status_code == 404


def test_lab_alias_with_two_child_jobs_and_missing_wrapper(history, monkeypatch):
    h = history
    key = auth(h, "lab")
    sid = "lab_old"
    wrap = "ses_" + sid
    children = ["job_1","job_2"]
    for jid in children:
        h.add(wrap, jid, "lab:"+sid+":"+jid)
    session = Obj(id=sid, veyra_user_id=101, variants=[Obj(session_id=sid,
        asset=dict(job_id=j,output_id="out_"+j),provider_metadata={}) for j in children])
    monkeypatch.setattr(h.main.lab_store, "get", lambda n: session if n==sid else None)
    path = "/api/lab/order-ownership?proof=history&task_id="
    for i in (sid,wrap):
        response = h.client.get(path+i,headers=key)
        assert response.status_code == 200 and response.json()["task_id"] == sid
        assert h.client.get(path+i,headers=auth(h,"lab",202)).status_code == 404
    assert h.client.get(URL.replace("ses_A",wrap).replace("job_A","job_1")+"&proof=history",headers=auth(h,"v1")).status_code == 404
    h.add(wrap,children[1],"key",None)
    assert h.client.get(path+sid,headers=key).status_code == 404
    h.add(wrap,children[1],"key")
    session.variants[-1].asset["output_id"] = "out_job_1"
    assert h.client.get(path+sid,headers=key).status_code == 404


def test_lab_keyed_cannot_omit_or_swap_key(history,monkeypatch):
    from app.services.alchemy_lab import _lab_submission_session_id
    h = history
    sid = _lab_submission_session_id(101,K)
    session = Obj(id=sid,veyra_user_id=101,variants=[])
    monkeypatch.setattr(h.main.lab_store,"get",lambda n: session if n==sid else None)
    path = "/api/lab/order-ownership?task_id="+sid
    a=auth(h,"lab")
    assert h.client.get(path,headers={**a,KEY:K}).status_code == 200
    assert h.client.get(path,headers={**a,KEY:K[:-1]+"c"}).status_code == 404
    assert h.client.get(path+"&proof=history",headers=a).status_code == 404


def test_gateway_preserves_only_one_order_key_and_scoped_v2_identity(native, monkeypatch):
    import httpx
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "offline")
    calls = []

    async def reply(self, method, url, **opts):
        sent = httpx.Headers(opts["headers"])
        assert method == "GET" and httpx.URL(url).raw_path == b"/api/v2/order-ownership?task_id=run1"
        assert sent["x-alchemy-order-key"] == K and sent["x-alchemy-access-user"] == "101"
        assert "authorization" not in sent and "cookie" not in sent and not opts["content"]
        calls.append(1)
        return httpx.Response(404, json={"detail": {"error_code": "order_not_verified"}})

    monkeypatch.setattr(httpx.AsyncClient, "request", reply)
    h = {**auth(native, "v2"), KEY: K, "X-Alchemy-Access-User": "202"}
    url = "/api/v2/order-ownership?task_id=run1"
    for language in ("en", "zh-CN"):
        r = native.client.get(url, headers={**h, "Accept-Language": language})
        assert r.status_code == 404 and "no-store" in r.headers["cache-control"]
        assert r.json()["diagnostic"]["code"] == "order_not_verified"
        assert K not in r.text and "run1" not in r.text
    assert native.client.get(url, headers=[*h.items(), (KEY, K)]).status_code >= 400
    assert native.client.post(url, headers=h).status_code == 403
    assert native.client.get(url, headers=auth(native, "lab")).status_code == 403
    assert len(calls) == 2


def test_v3_only_exact_completed_operation_not_latest(history, monkeypatch):
    h=history
    p=h.main.v3_route_handlers.project_service
    pid="project_old"
    job="job_retained"
    op=p._planning_operation_id(pid,K)
    meta={"project_id":pid,"veyra_user_id":101}
    record=Obj(job_id=job,request=Obj(metadata=meta),account_image_billing={"user_id":101})
    project=Obj(project_id=pid,job_ids=[job,"job_latest"],metadata={"veyra_user_id":101})
    monkeypatch.setattr(p.project_store,"get_project",lambda i: project if i==pid else None)
    monkeypatch.setattr(p.product_service,"get_job_record",lambda i: record if i==job else None)
    rows=[]
    for oid in (op,"op_other"):
        for kind in ("opened","completed"):
            row=dict(operation_id=oid,record_kind=kind,project_id=pid)
            if kind=="completed":row["job_id"]=job
            row["identity_digest"]=p._doc277_digest(row)
            rows.append(row)
    monkeypatch.setattr(p.project_store,"list_private_records",lambda *args:rows)
    a=auth(h,"v3")
    proof={**a,KEY:K}
    path=f"/api/v3/creative-agent/order-ownership?parent_id={pid}&task_id={job}"
    assert h.client.get(path,headers=proof).json()["operation_id"]==op
    # Some original .job files only recorded the operation before planning completed.
    legacy=f"/api/v3/creative-agent/order-ownership?parent_id={pid}&operation_id={op}"
    assert h.client.get(legacy,headers=proof).json() == h.client.get(path,headers=proof).json()
    assert h.client.get(legacy+"&proof=history",headers=a).status_code == 404
    assert h.client.get(legacy,headers={**a,KEY:K[:-1]+"c"}).status_code == 404
    assert h.client.get(legacy.split("&")[0],headers=proof).status_code == 404
    assert h.client.get(legacy+"&task_id=",headers=proof).status_code >= 400
    assert h.client.get(path+"&proof=history",headers=a).status_code >= 400
    assert h.client.get(path+"&operation_id=op_other",headers=proof).status_code == 404
    assert h.client.get(path.replace(job,"job_latest"),headers=proof).status_code == 404
    assert h.client.get(path,headers={**auth(h,"v3",202),KEY:K}).status_code == 404
    record.account_image_billing["user_id"]=202
    assert h.client.get(path,headers=proof).status_code == 404
    record.account_image_billing.clear()
    meta.pop("veyra_user_id")
    assert h.client.get(path,headers=proof).status_code == 404
    meta["veyra_user_id"]=101
    rows.append(rows[1])
    assert h.client.get(path,headers=proof).status_code == 404
