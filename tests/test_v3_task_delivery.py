"""V3 delivery stays on the accepted operation, including old and concurrent jobs."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.alchemy_codex_local_adapter.versioned_tools import VersionedToolError
from test_api_access_keys import native, create, headers
from test_developer_kit import run_kit
from test_open_delivery import V3, workbench

OP = {"project_id":"p1","operation_id":"op1","job_id":"j1","state":"completed","terminal":True}
JOB = {"job_id":"j1","metadata":{"project_id":"p1"},"status":"generated"}


def asset(output):
    return {"output_id":output,"download_url":f"{V3}/outputs/{output}/download"}


def package():
    return {"manifest":{"job_id":"j1","project_id":"p1","generated_assets":[asset("old")],
                        "review_items":[{**asset("review1"),"review_reason":"manual_review"}]}}


def test_history_beyond_sixty_uses_the_exact_job_including_review():
    history = [{"job_id":f"new{i}", "output_id":f"concurrent{i}"} for i in range(60)]
    history.append({"job_id":"j1","output_id":"old"})
    reply = dict(package(), items=history[:60])
    result, calls = workbench("v3", OP, JOB, reply)
    assert [o["output_id"] for o in result["outputs"]] == ["old","review1"]
    assert [o["needs_review"] for o in result["outputs"]] == [False,True]
    assert result["outputs"][1]["review"]["reason"] == "manual_review"
    assert [c.args for c in calls] == [
        ("GET", V3+"/projects/p1/planning-operations/op1"),
        ("GET", V3+"/jobs/j1?read_only=true&view=compact"),
        ("GET", V3+"/jobs/j1/export?include_review=true"),
    ]


@pytest.mark.parametrize("case", ["project","operation","missing_op","job","job_project","job_operation",
                                  "export","item_job","output","duplicate","empty","missing_path"])
def test_mcp_rejects_broken_delivery_chain(case):
    op, job, reply = dict(OP), dict(JOB), package()
    manifest = reply["manifest"]
    item = manifest["generated_assets"][0]
    if case == "project":
        op["project_id"] = "other"
    if case == "operation":
        op["operation_id"] = "other"
    if case == "missing_op":
        op.pop("operation_id")
    if case == "job":
        job["job_id"] = "other"
    if case == "job_project":
        job["metadata"] = {"project_id":"other"}
    if case == "job_operation":
        job["operation_id"] = "other"
    if case == "export":
        manifest["job_id"] = "other"
    if case == "item_job":
        item["job_id"] = "other"
    if case == "output":
        item["output_id"] = "other"
    if case == "duplicate":
        manifest["review_items"].append(item)
    if case == "empty":
        manifest.update(generated_assets=[], review_items=[])
    if case == "missing_path":
        item.pop("download_url")
    with pytest.raises(VersionedToolError, match="workbench_(run_id_mismatch|delivery_unavailable)"):
        workbench("v3", op, job, reply)


def test_mcp_old_scoped_export_and_separate_processing_states():
    op = {"operation_id":"op1","job_id":"j1"}
    job = {"job_id":"j1","status":"generated"}
    legacy = {"manifest":{"generated_assets":[{"download_url":asset("old")["download_url"]}]}}
    result, _ = workbench("v3", op, job, legacy)
    assert result["outputs"][0]["output_id"] == "old"
    for metadata in ({"delivery_settling":True}, {"image_billing":{"status":"pending"}}):
        active, calls = workbench("v3", op, dict(job,metadata=metadata))
        assert len(calls) == 2 and not active["terminal"] and not active.get("polling_paused")
    result, calls = workbench("v3", op, dict(job,status="failed"))
    assert len(calls) == 2 and result["terminal"] and not result["outputs"]


def test_scoped_export_keeps_review_separate_without_loading_siblings(native, monkeypatch):
    routes = native.main.v3_route_handlers
    key = headers(create(native)["secret"])
    p = SimpleNamespace(project_id="p1", job_ids=["j1"] + [f"other{i}" for i in range(70)],
                        metadata={"veyra_user_id": 101})
    p.model_copy = lambda update: SimpleNamespace(project_id="p1", **update)
    record = SimpleNamespace(job_id="j1",request=SimpleNamespace(metadata={"veyra_user_id":101,"project_id":"p1"}))
    monkeypatch.setattr(routes.service, "get_job_record", lambda job:record)
    monkeypatch.setattr(routes.service, "_billing_owns_finalization", lambda rec:False)
    monkeypatch.setattr(routes.project_service.project_store, "get_project", lambda pid:p)
    status = Mock(return_value=SimpleNamespace(job_id="j1",status="generated",metadata={}))
    monkeypatch.setattr(routes.service, "get_job", status)
    def records(job):
        assert job == "j1"
        return [SimpleNamespace(output_id=o,job_id=job) for o in ("old","review1")]
    monkeypatch.setattr(routes.service.output_store, "list_by_job", records)
    def reviews(project, **kw):
        assert project.job_ids == ["j1"] and kw["owner_user_id"] == 101
        assert set(kw["output_records_by_job"]) == {"j1"}
        return [{"job_id":"j1","output_id":"review1","review_reason":"manual_review","metadata":{"secret":"private"}}]
    monkeypatch.setattr(routes.project_service, "_project_review_output_items", reviews)
    payload = {"job_id":"j1","manifest":{"job_id":"j1","generated_assets":[dict(asset("old"),file_path="private")]}}
    monkeypatch.setattr(routes, "get_job_export", lambda job:payload)
    path = V3+"/jobs/j1/export?include_review=true"
    response = native.client.get(path, headers=key)
    assert response.status_code == 200
    assert "private" not in response.text
    manifest = response.json()["manifest"]
    assert manifest["project_id"] == "p1"
    assert [a["output_id"] for a in manifest["generated_assets"]] == ["old"]
    assert manifest["review_items"] == [dict(asset("review1"),review_reason="manual_review")]
    status.assert_called_once_with("j1",read_only=True)
    payload["manifest"]["job_id"] = "different"
    assert native.client.get(path, headers=key).status_code == 409


@pytest.mark.parametrize("case", ["wrong-op","missing-op","wrong-project","wrong-job","foreign-export",
                                  "wrong-item","wrong-output","empty","duplicate","ok","legacy"])
def test_downloaded_kit_checks_whole_manifest_before_first_download(case, run_kit, tmp_path):
    success = case in {"ok","legacy"}
    args = ["run.mjs","v3"]
    _, calls = run_kit(*args,"--generate","order","--prompt","test",scenario="chain-"+case,success=success)
    assert len([c for c in calls if c.startswith("POST")]) == 2
    assert sum("/download" in c for c in calls) == (2 if success else 0)
    assert len(list((tmp_path/"order").glob("*.png"))) == (2 if success else 0)
    if not success:
        _, resumed = run_kit(*args,"--resume","order",scenario="chain-ok",success=True)
        assert all(c.startswith("GET ") for c in resumed)
        assert sum("/download" in c for c in resumed) == 2
