"""Only synthetic HTTP responses. No provider, production store or wallet."""
from http.client import IncompleteRead
from io import BytesIO
import json
from urllib.error import HTTPError, URLError

import pytest

from services.alchemy_codex_local_adapter.product_tools import ProductTools, ProductToolError
from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools, VersionedToolError


class Sequence:
    def __init__(self, *replies):
        self.calls = []
        self.replies = iter(replies)

    def open(self, req, timeout):
        self.calls.append((req.method, req.full_url, timeout))
        value = next(self.replies)
        if isinstance(value, Exception):
            raise value
        return value if hasattr(value, "read") else BytesIO(json.dumps(value).encode())


def gateway(status, headers=None):
    return HTTPError("https://example.invalid", status, "private", headers or {}, BytesIO(b"gateway"))


def cut():
    raw = BytesIO(b'{"job_id":"j","status":"planned"}')
    raw.headers = {"Content-Length":"4096"}
    return raw


JOB = {"job_id":"j", "status":"finalizing", "metadata":{"project_id":"p"}}
KEY = "7acf0a6e-1f23-4efc-8db0-e88f65090f02"


@pytest.mark.parametrize("interruption", [TimeoutError(), URLError(ConnectionResetError()), IncompleteRead(b""),
                                         cut(), gateway(502), gateway(503), gateway(504)])
def test_passive_retry_stays_on_original_v3_job(interruption):
    seq = Sequence(interruption, JOB)
    result = ProductTools("https://example.invalid", "private", opener=seq).call("alchemy_get_generation", {"job_id":"j"})
    assert result == JOB and len(seq.calls) == 2
    assert seq.calls[0][:2] == seq.calls[1][:2]
    assert seq.calls[1][0] == "GET" and seq.calls[1][1].endswith("/jobs/j?read_only=true&view=compact")
    assert all(0 < timeout <= 30 for _, _, timeout in seq.calls)


@pytest.mark.parametrize("reply", [gateway(401), gateway(403), gateway(429), gateway(503, {"Retry-After":"9"}),
                                   gateway(404), gateway(302), BytesIO(b"broken json"), {"job_id":"other"}, {}])
def test_final_errors_and_unbound_responses_are_not_retried(reply):
    seq = Sequence(reply)
    with pytest.raises(ProductToolError) as error:
        ProductTools("https://example.invalid", "private", opener=seq).call("alchemy_get_generation", {"job_id":"j"})
    assert len(seq.calls)==1 and "private" not in str(error.value.as_dict())


def test_read_error_keeps_receipt_identity_without_claiming_job_failure():
    seq = Sequence(TimeoutError("private"), ConnectionResetError("private"))
    with pytest.raises(ProductToolError) as caught:
        ProductTools("https://example.invalid","private",opener=seq).call("alchemy_get_generation",
            {"project_id":"project_1","selection_id":KEY})
    info = caught.value.as_dict()
    assert info["project_id"]=="project_1" and info["selection_id"]==KEY
    assert info["read_attempts"]==2 and info["read_failure"]=="connection_interrupted"
    assert not info["automatic_retry"] and "outcome_unknown" not in info
    assert "alchemy_get_generation" in info["instruction"] and "private" not in str(info)
    assert len(seq.calls)==2 and seq.calls[0][:2]==seq.calls[1][:2]


@pytest.mark.parametrize("method,path", [("GET","/jobs/j"),("GET","/projects/p"),("POST","/jobs/j/resume"),
                                         ("POST","/uploads"),("PUT","/uploads/i/content"),("POST","/projects/p/jobs")])
def test_ordinary_get_and_writes_never_replayed(method,path):
    seq = Sequence(TimeoutError())
    with pytest.raises(ProductToolError) as caught:
        ProductTools("https://example.invalid","private",opener=seq)._request(method,path)
    assert len(seq.calls)==1 and caught.value.outcome_unknown==(method!="GET")


def test_restart_from_operation_does_not_replay_planning_on_job_disconnect():
    seq = Sequence({"operation_id":"op","job_id":"j"}, IncompleteRead(b"x"), JOB)
    info = VersionedTools("https://example.invalid","private",opener=seq).call(
        "alchemy_get_workbench_run", {"product":"v3","project_id":"p","run_id":"op"})
    assert info["job_id"]=="j" and not info["terminal"]
    assert len(seq.calls)==3 and seq.calls[1][:2]==seq.calls[2][:2] and all(x[0]=="GET" for x in seq.calls)


def test_failed_workbench_reads_preserve_exact_operation():
    seq = Sequence({"operation_id":"op","job_id":"j"},TimeoutError(),TimeoutError())
    with pytest.raises(VersionedToolError) as exc:
        VersionedTools("https://example.invalid","private",opener=seq).call(
            "alchemy_get_workbench_run", {"product":"v3","project_id":"p","run_id":"op"})
    d = exc.value.as_dict()
    assert (d["project_id"],d["run_id"],d["job_id"])==("p","op","j")
    assert "alchemy_get_workbench_run" in d["instruction"] and d["read_failure"]=="timeout"
    assert len(seq.calls)==3


def test_pending_billing_never_reads_export_or_resumes():
    seq = Sequence({"operation_id":"op","job_id":"j"}, {
        "job_id":"j", "status":"generated", "metadata":{"project_id":"p",
        "image_billing":{"status":"pending","resume_required":True}}})
    result = VersionedTools("https://example.invalid","private",opener=seq).call(
        "alchemy_get_workbench_run", {"product":"v3","project_id":"p","run_id":"op"})
    assert result["polling_paused"] and result["settlement"]["target_id"]=="j"
    assert not result["terminal"] and len(seq.calls)==2 and not result["outputs"]


def test_lost_export_only_repeats_this_jobs_read():
    seq = Sequence({"operation_id":"op","job_id":"j"}, {"job_id":"j","status":"generated"},
                   TimeoutError(), {"manifest":{"job_id":"j","generated_assets":[
                       {"output_id":"o","download_url":"/api/v3/creative-agent/outputs/o/download"}]}})
    result = VersionedTools("https://example.invalid","private",opener=seq).call(
        "alchemy_get_workbench_run", {"product":"v3","project_id":"p","run_id":"op"})
    assert result["outputs"][0]["output_id"]=="o"
    assert len(seq.calls)==4 and seq.calls[-1][:2]==seq.calls[-2][:2] and all(x[0]=="GET" for x in seq.calls)


def test_read_timeout_budget_is_shared(monkeypatch):
    from services.alchemy_codex_local_adapter import mcp_http
    clock = iter([0, 18, 18.2])
    monkeypatch.setattr(mcp_http, "time", type("Clock", (), {"monotonic": lambda: next(clock), "sleep": lambda t: None}))
    seq = Sequence(TimeoutError(), JOB)
    ProductTools("https://example.invalid","private",opener=seq).call("alchemy_get_generation", {"job_id":"j"})
    assert seq.calls[-1][2] == pytest.approx(11.8)


def test_second_interruption_records_safe_receive_facts_only():
    response = cut()
    received = len(response.getvalue())
    response.headers.update({"X-Request-ID": "a"*32, "Cookie":"private"})
    seq = Sequence(TimeoutError("private"), response)
    with pytest.raises(ProductToolError) as exc:
        ProductTools("https://example.invalid","private",opener=seq).call("alchemy_get_generation", {"job_id":"j"})
    d = exc.value.as_dict()
    assert (d["read_stage"],d["read_failure"],d["read_attempts"])==("body","incomplete_response",2)
    assert d["received_bytes"] == received
    assert d["expected_bytes"]==4096 and d["request_id"]=="a"*32
    assert "private" not in str(d) and "planned" not in str(d)


def test_passive_read_preserves_pacing_without_echoing_unknown_headers():
    seq = Sequence(gateway(503, {"Retry-After":"8","X-Request-ID":"Bearer private"}))
    with pytest.raises(ProductToolError) as exc:
        ProductTools("https://example.invalid","private",opener=seq).call("alchemy_get_generation", {"job_id":"j"})
    d = exc.value.as_dict()
    assert d["read_attempts"]==1 and len(seq.calls)==1 and d["retry_after_seconds"]==8
    assert "private" not in str(d) and "request_id" not in d
    assert "alchemy_get_generation" in d["instruction"]
