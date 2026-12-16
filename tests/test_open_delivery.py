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
