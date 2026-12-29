"""Local gateway, downloaded kit and MCP delivery regressions with no live calls."""
import json
from unittest.mock import Mock

import pytest
from starlette.datastructures import Headers

from test_developer_kit import run_kit
from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools

LAB = "/api/lab/rare-style-explorer/sessions/lab1"


def project(data, product="lab", path=LAB):
    from app.developer_api import _project

    result = _project(json.dumps(data), 200, Headers(), {"path":path, "method":"GET"}, product, "a" * 32)
    return json.loads(result.body) if result else data


def workbench(product, *responses):
    client = VersionedTools("https://offline.invalid", "fixture", opener=Mock())
    client._request = Mock(side_effect=responses)
    args = {"product":product, "run_id":{"v1":"j1","v2":"r1","v3":"op1","lab":"lab1"}[product]}
    if product == "v3":
        args["project_id"] = "p1"
    return client.call("alchemy_get_workbench_run", args), client._request.call_args_list


@pytest.mark.parametrize("status", ["running", "partial_success"])
def test_lab_session_owns_terminality(status):
    error = {"code":"provider_timeout", "message":"private-prompt", "detail":{"trace":"private-prompt"}}
    data = {"session":{"id":"lab1", "status":status, "variants":[
        {"id":"one","status":"failed","error":error},
        {"id":"two","status":"succeeded","asset":{"output_id":"good"}},
    ]}, "board":{"status":"failed", "session_id":"lab1","groups":[{"cards":[
        {"variant_id":"one","status":"failed","error":error}
    ]}]}}
    output = project(data)
    if status == "running":
        assert "diagnostic" not in output
    else:
        assert output["diagnostic"]["code"] == "task_partial"
    assert "private-prompt" not in str(output)
    result, calls = workbench("lab", output)
    assert result["status"] == status and result["terminal"] == (status == "partial_success")
    assert [o["output_id"] for o in result["outputs"]] == ["good"]
    assert result["item_errors"] == [{"variant_id":"one","code":"provider_timeout"}]
    assert all(c.args[0] == "GET" for c in calls)


@pytest.mark.parametrize("scenario", ["lab-partial", "lab-late", "lab-direct"])
def test_lab_partial_keeps_receipt_and_downloads_only_delivered(tmp_path, run_kit, scenario):
    args = ["run.mjs", "lab"]
    output, calls = run_kit(*args, "--generate", "order", "--prompt", "fixture", "--style", "ink_1", scenario=scenario)
    assert sum(c.startswith("POST ") for c in calls) == 1
    if scenario != "lab-direct":
        assert "timeout" in output
        output, calls = run_kit(*args, "--resume", "order", scenario=scenario)
        assert all(c.startswith("GET ") for c in calls)
    assert (tmp_path/"order/image-1.png").exists(), output
    assert calls.count("GET /api/lab/outputs/good/download") == 1
    assert "one" in output and "provider_timeout" in output and "private-prompt" not in output
    assert json.loads((tmp_path/"order/receipt.json").read_text(encoding="utf-8"))["id"] == "lab1"
    _, calls = run_kit(*args, "--resume", "order", scenario="lab-partial")
    assert all(c.startswith("GET ") and "/submissions/" not in c for c in calls)
    assert len(list((tmp_path/"order").glob("*.png"))) == 1


HELD = {"detail": {"state": "billing_finalization_paused"}}
V3 = "/api/v3/creative-agent"
V2 = "/api/v2/creative/runs/r1"


@pytest.mark.parametrize("product,path,payload,confirm", [
    ("v1", "/v1/image/jobs/j1", {"id":"j1","status":"generating","error":HELD}, "/v1/image/jobs/j1/resume"),
    ("v2", V2, {"run_id":"r1","status":"failed","generation_jobs":[
        {"job_id":"j1","status":"failed","error":HELD}]}, "/api/v2/image/jobs/j1/resume?settlement_only=true"),
    ("lab", LAB, {"session":{"id":"lab1","status":"running","variants":[
        {"status":"succeeded","asset":{"output_id":"delivered"}},
        {"status":"running","error":HELD,"provider_metadata":{"job_id":"j1"}}]}}, LAB + "/resume?job_id=j1"),
    ("v3", V3 + "/jobs/j1", {"job_id":"j1","status":"generated","metadata":{
        "image_billing":{"status":"pending","resume_required":True}}}, V3 + "/jobs/j1/resume"),
])
def test_paused_projects_same_action_with_or_without_gateway(product, path, payload, confirm):
    small = project(payload, product, path)
    assert small["diagnostic"]["action"] == "check_settlement"
    action = small["settlement"]
    assert action["requires_confirmation"] and action["resume_path"] == confirm
    assert action["status_path"].startswith(path) and action["automatic_retry"] is False
    prefix = [{"operation_id":"op1","job_id":"j1","terminal":True}] if product == "v3" else []
    for source in (small, dict(payload, padding="x" * 1_100_000)):
        result, calls = workbench(product, *prefix, source)
        assert result["polling_paused"] and not result["terminal"]
        assert result["settlement"] == action and "confirm" in result["follow_up"]
        assert all(c.args[0] == "GET" for c in calls)
        if product == "lab":
            assert result["outputs"][0]["output_id"] == "delivered"


@pytest.mark.parametrize("product", ["v1", "v2", "lab", "v3"])
def test_kit_stops_on_native_hold_and_reopens_read_only(tmp_path, run_kit, product):
    args = ["run.mjs", product]
    extra = {"lab":["--style","ink_1"], "v2":["--case","coffee_1"]}.get(product, [])
    for mode in (["--generate","order","--prompt","fixture",*extra], ["--resume","order"]):
        output, calls = run_kit(*args, *mode, scenario="held")
        assert "billing_finalization_paused" in output and "/resume" in output
        assert "POST " in output and "GET " in output
        assert all("/resume" not in c and "/export" not in c for c in calls)
        if mode[0] == "--resume":
            assert all(c.startswith("GET ") for c in calls)
            if product == "v1":
                parent, = [c for c in calls if c.startswith("GET /v1/session-submissions/")]
                assert calls.index(parent) < calls.index("GET /v1/image/jobs/job1")
                receipt = tmp_path/"order/receipt.json"
                before = receipt.read_bytes()
                error, denied = run_kit(*args, *mode, scenario="held-wrong-parent")
                assert "order_not_verified" in error
                assert denied == calls[:calls.index(parent) + 1]
                assert receipt.read_bytes() == before
        if product == "lab":
            assert len(list((tmp_path/"order").glob("*.png"))) == 1
        if product != "v3":
            assert (tmp_path/"order/receipt.json").exists()


def test_independent_zip_has_no_server_imports(tmp_path):
    from pathlib import Path
    import subprocess
    import sys
    from zipfile import ZipFile
    archive = Path(__file__).parents[1] / "src_skeleton/app/static/downloads/alchemy-api-mcp-v1.zip"
    with ZipFile(archive) as package:
        package.extractall(tmp_path)
    subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, ".")
from alchemy_api_mcp import server, versioned_tools
task = {"id":"j", "status":"generating", "error":{"detail":{"state":"billing_finalization_paused"}}}
assert versioned_tools.VersionedTools._workbench_run("v1", task)["polling_paused"]
"""], check=True, cwd=tmp_path)


def test_settlement_never_offers_a_different_job_or_requeued_charge():
    row = {"job_id":"j1","status":"failed","run_id":"other","error":HELD}
    for jobs in ([row], [dict(row, run_id="r1"),dict(row, run_id="r1", job_id="j2")]):
        payload = {"run_id":"r1","generation_jobs":jobs,"status":"failed"}
        result, _ = workbench("v2",payload)
        assert result["polling_paused"] and "settlement" not in result
        assert "settlement" not in project(payload,"v2",V2)
    active = {"run_id":"r1","status":"queued","generation_jobs":[dict(row, run_id="r1", status="queued")]}
    assert "diagnostic" not in project(active,"v2",V2)
    assert "polling_paused" not in workbench("v2", active)[0]
