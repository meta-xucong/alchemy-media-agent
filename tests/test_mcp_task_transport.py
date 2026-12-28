"""No real provider, accounts, or external connections. Simulate interrupted status bodies."""
import gzip
from http.client import IncompleteRead
from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from services.alchemy_codex_local_adapter import mcp_http
from services.alchemy_codex_local_adapter.versioned_tools import VersionedTools, VersionedToolError
from test_mcp_catalog_transport import origin
from test_v3_mcp_passive_reads import Sequence, gateway


def stream(raw, encoding="gzip", **headers):
    reply = BytesIO(raw)
    reply.headers = {"Content-Encoding": encoding, "Content-Length": str(len(raw)), **headers}
    return reply


@pytest.mark.parametrize("tool,params,endpoint,result,size", [
    ("alchemy_v1_get_image_job", {"job_id":"j"}, "/v1/image/jobs/j?read_only=true",
     {"id":"j", "status":"ready", "outputs":[{"id":"out1"}]}, 150478),
    ("alchemy_v2_get_creative_run", {"run_id":"r"}, "/api/v2/creative/runs/r?view=full",
     {"run_id":"r", "status":"completed", "generation_jobs":[{"job_id":"j","outputs":[{"output_id":"out2"}]}]}, 166917),
    ("alchemy_lab_get_session", {"session_id":"lab_1"}, "/api/lab/rare-style-explorer/sessions/lab_1",
     {"session":{"id":"lab_1","status":"completed","variants":[]}, "board":{"session_id":"lab_1"}}, 56896),
])
@pytest.mark.parametrize("fault", ["timeout", "half", "cut_gzip"])
def test_legacy_sizes_recover_only_the_interrupted_get(tool, params, endpoint, result, size, fault):
    data = {**result, "details": ""}
    data["details"] = "a" * (size - len(json.dumps(data)))
    body = json.dumps(data).encode()
    compressed = gzip.compress(body)
    first = {"timeout": TimeoutError(), "half":stream(body[:2048], "identity", **{"Content-Length":str(size)}),
             "cut_gzip":stream(compressed[:-4])}[fault]
    seq = Sequence(first, stream(compressed))
    client = VersionedTools("https://test.invalid","private",opener=seq)
    assert client.call(tool,params) == data
    assert [(m,p) for m,p,_ in seq.calls] == [("GET","https://test.invalid"+endpoint)]*2


def test_balance_disconnect_only_retries_the_same_read():
    url = "https://test.invalid/api/access/balance"
    for second in ({"balance": 0}, TimeoutError()):
        opener = Sequence(IncompleteRead(b"partial"), second)
        client = VersionedTools("https://test.invalid", "private", opener=opener)
        if isinstance(second, dict):
            assert client.call("alchemy_get_balance", {}) == second
        else:
            with pytest.raises(VersionedToolError) as err:
                client.call("alchemy_get_balance", {})
            info = err.value.as_dict()
            assert info["read_attempts"] == 2 and "alchemy_get_balance" in info["instruction"]
        assert [(m, u) for m, u, _ in opener.calls] == [("GET", url)] * 2


@pytest.mark.parametrize("path", [
    "/v1/session-submissions/key", "/v1/sessions/s/image-submissions/key",
    "/api/v2/creative/submissions/key", "/api/v2/image/jobs/j", "/api/v2/creative/runs/r",
    "/api/v2/creative/runs/r?view=compact", "/api/lab/rare-style-explorer/submissions/key",
    "/v1/image/history?limit=20&offset=0", "/api/v2/image/history?", "/api/lab/history?limit=50",
])
def test_safe_receipt_and_history_gets_retry_once_with_legacy_identity(path):
    opener = Sequence(IncompleteRead(b"partial"), {"id":"a"})
    client = VersionedTools("https://test.invalid","private",opener=opener)
    assert client._request("GET",path) == {"id":"a"}
    assert len(opener.calls) == 2 and opener.calls[0][:2] == opener.calls[1][:2]


@pytest.mark.parametrize("method,path", [
    ("GET","/v1/image/jobs/j"), ("GET","/v1/image/jobs/j?read_only=false"),
    ("GET","/v1/image/jobs/j?read_only=true&read_only=false"),
    ("GET","/api/v2/creative/runs/r?view=full&view=compact"),
    ("GET","/api/v2/creative/runs/r/extra"), ("GET","/api/lab/history?submit=true"),
    ("GET","/api/lab/rare-style-explorer/sessions/lab_1/resume"),
    ("POST","/api/lab/rare-style-explorer/sessions"), ("POST","/v1/image/jobs"),
    ("POST","/api/v2/creative/runs/async"), ("POST","/api/v2/image/jobs/j/resume"),
])
def test_never_replays_a_write_or_ambiguous_get(method,path):
    opener = Sequence(TimeoutError())
    with pytest.raises(VersionedToolError):
        VersionedTools("https://test.invalid","private",opener=opener)._request(method,path)
    assert len(opener.calls)==1


def test_read_disconnect_uses_fresh_connection(monkeypatch):
    monkeypatch.setattr(mcp_http, "_FIRST_TASK_IDLE_SECONDS", .2)
    with origin("stuck-body", "ok") as (url,calls):
        assert VersionedTools(url,"private")._request("GET","/api/v2/creative/runs/r?view=full",timeout=2)=={"items":[]}
        assert len(calls)==2 and calls[0][0]!=calls[1][0]


def test_idle_guard_covers_the_first_header_wait_but_keeps_the_recovery_budget(monkeypatch):
    waits = []
    getresponse = mcp_http.HTTPConnection.getresponse

    def record_timeout(conn):
        waits.append(conn.sock.gettimeout())
        return getresponse(conn)

    monkeypatch.setattr(mcp_http, "_FIRST_TASK_IDLE_SECONDS", .2)
    monkeypatch.setattr(mcp_http.HTTPConnection, "getresponse", record_timeout)
    with origin("stall", "ok") as (url, calls):
        client = VersionedTools(url, "private")
        assert client._request("GET", "/api/v2/creative/runs/r?view=compact", timeout=6) == {"items": []}
        assert len(calls) == 2 and calls[0][0] != calls[1][0]
        assert waits[0] == pytest.approx(.2) and .2 < waits[1] < 6


def test_pool_reuses_only_same_credential_and_supports_running_status():
    with origin(202, "ok", "ok") as (url, calls):
        for key in ("first", "first", "second"):
            assert VersionedTools(url, key)._request("GET", "/api/v2/creative/runs/r") == {"items": []}
        assert len(calls) == 3 and calls[0][0] == calls[1][0] != calls[2][0]


@pytest.mark.parametrize("tool,params,wrong", [
    ("alchemy_v2_get_creative_run", {"run_id": "r"}, {"run_id": "other"}),
    ("alchemy_v2_get_image_job", {"job_id": "j"}, {"job_id": "other"}),
])
def test_reconnected_lookup_rejects_a_different_task(tool, params, wrong):
    seq = Sequence(TimeoutError(), wrong)
    with pytest.raises(VersionedToolError, match="workbench_run_id_mismatch"):
        VersionedTools("https://test.invalid", "private", opener=seq).call(tool, params)
    assert len(seq.calls) == 2 and seq.calls[0][:2] == seq.calls[1][:2]


def test_compressed_business_error_is_not_a_transient_gateway_outage():
    body = gzip.compress(b'{"detail":{"code":"lookup_paused"}}')
    seq = Sequence(HTTPError("https://test.invalid", 503, "test", {"Content-Encoding":"gzip"}, BytesIO(body)))
    with pytest.raises(VersionedToolError, match="lookup_paused"):
        VersionedTools("https://test.invalid", "private", opener=seq).call("alchemy_v1_get_image_job", {"job_id":"j"})
    assert len(seq.calls) == 1


def test_two_interruptions_keep_safe_task_identity_and_pacing():
    seq = Sequence(TimeoutError(),stream(b"abc", "identity", **{"Content-Length":"500", "X-Request-ID":"b"*32}))
    with pytest.raises(VersionedToolError) as caught:
        VersionedTools("https://test.invalid","private",opener=seq).call("alchemy_v2_get_creative_run",{"run_id":"r"})
    d = caught.value.as_dict()
    assert d["read_attempts"]==len(seq.calls)==2 and d["read_stage"]=="body"
    assert d["read_failure"]=="incomplete_response" and d["run_id"]=="r"
    assert d["expected_bytes"]==500 and d["received_bytes"]==3 and d["request_id"]=="b"*32
    assert "alchemy_v2_get_creative_run" in d["instruction"] and "private" not in str(d)
    seq = Sequence(gateway(503, {"Retry-After":"5"}))
    with pytest.raises(VersionedToolError) as caught:
        VersionedTools("https://test.invalid","private",opener=seq).call("alchemy_lab_get_session",{"session_id":"lab_a"})
    d = caught.value.as_dict()
    assert len(seq.calls)==1 and d["retry_after_seconds"]==5 and d["session_id"]=="lab_a"
    assert "alchemy_lab_get_session" in d["instruction"]


@pytest.mark.parametrize("status",[401,403,404,409,422,429])
def test_do_not_mask_application_errors(status):
    seq = Sequence(gateway(status))
    with pytest.raises(VersionedToolError) as caught:
        VersionedTools("https://test.invalid","private",opener=seq).call("alchemy_v1_get_image_job",{"job_id":"j"})
    assert caught.value.http_status==status and len(seq.calls)==1


@pytest.mark.parametrize("payload,codec",[
    (gzip.compress(b'{"description":"'+b'a'*50000+b'"}'),"gzip"),
    (gzip.compress(b'{}')+gzip.compress(b'{}'),"gzip"),
    (b"{}", "unknown"), (b"{}", "gzip"), (b"{}", "gzip, gzip"),
])
def test_reject_oversized_or_invalid_encoding_before_json(payload,codec):
    req = Request("https://test.invalid/v1/image/jobs/j?read_only=true", method="GET")
    seq = Sequence(stream(payload,codec))
    with pytest.raises(VersionedToolError) as caught:
        mcp_http.request_json(seq,req,timeout=10,limit=256,error_type=VersionedToolError,
                              token="private",invalid_code="bad")
    assert req.get_header("Accept-encoding")=="gzip"
    assert len(seq.calls)==1 and caught.value.context["read_failure"]=="invalid_response"


def test_workbench_normalizes_only_known_lab_aliases():
    seq = Sequence({"session":{"id":"lab_a","status":"completed"},"board":{"session_id":"lab_a"}})
    args = {"product":"lab","run_id":"ses_lab_a"}
    run = VersionedTools("https://test.invalid","private",opener=seq).call("alchemy_get_workbench_run",args)
    assert seq.calls[0][1].endswith("/sessions/lab_a") and run["run_id"]=="lab_a"
    assert args["run_id"]=="ses_lab_a"
    for tool,params in (("alchemy_lab_get_session", {"session_id":"ses_lab_a"}),
                        ("alchemy_get_workbench_run",args)):
        seq = Sequence({"session":{"id":"lab_b","status":"completed"},"board":{"session_id":"lab_b"}})
        with pytest.raises(VersionedToolError,match="workbench_run_id_mismatch"):
            VersionedTools("https://test.invalid","private",opener=seq).call(tool,params)
