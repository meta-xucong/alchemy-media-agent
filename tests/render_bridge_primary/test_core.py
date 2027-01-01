import asyncio
import hashlib
import io
import json
import struct
from dataclasses import replace
import zlib

import httpx
import pytest
from PIL import Image

from render_bridge_primary import PrimaryRequest, PrimarySettings, PrimaryTransport, PrimaryError, Reference
from render_bridge_primary.http import BridgeClient, BridgeError


def request(**kw):
    return PrimaryRequest(product='v2', owner_id='u', unit_id='job:0', prompt='image', parameters={}, **kw)


class Client:
    calls = 0
    outcome = None
    state = 'queued'
    action_required_detail = None
    async def capabilities(self):
        return {'admission': {'accepting_new_tasks': True},
            'limits': {'max_input_bytes':16*1024*1024,'max_input_image_pixels':16*1024*1024},
            'routing_availability_v1': {'profiles':[{'profile_id':'codex-image','health':'available','valid_until':'2099-01-01T00:00:00+00:00'}]}, 'profiles': [{
            'execution_profile_id': 'codex-image', 'execution_profile_revision': '1',
            'parameter_contract': {'accepted_parameters': ['width','height','seed','image_options'], 'dimension_semantics':'original_dimensions_recorded'},
            'image_options_contract': {'quality':{'values':['auto']}, 'output_format':{'values':['png','jpeg']}, 'references':{'max_count':8}},
            'limits': {'max_input_bytes':16*1024*1024,'max_input_image_pixels':16*1024*1024,
                       'max_output_bytes':16777216}}]}
    async def create_input(self, payload):
        self.created_input = payload
        return {'input_id':payload['input_key']}
    async def upload_input(self, input_id, content, mime_type):
        self.uploaded=(input_id,content,mime_type)
    async def create_task(self, payload):
        self.calls += 1
        self.payload = payload
        if self.outcome: raise self.outcome
        return {'remote_task_id':'task_1','origin_key':payload['origin_key'],'request':payload,'state':self.state,'receipt_id':None,'attempt_id':'attempt_1',
                'action_required_detail':self.action_required_detail}
    async def by_origin(self, origin):
        raise BridgeError('not_found', status=404)
    async def close(self): pass


def settings(tmp_path):
    return PrimarySettings(enabled=True,base_url='http://127.0.0.1:9999',token='fixture',state_dir=tmp_path)


@pytest.mark.parametrize("outcome", ["accepted", "reserve_rejected", "upload_reply_lost", "task_rejected", "task_reply_lost"])
def test_v2_reference_handoff_diagnostics_preserve_routing(tmp_path, outcome):
    content = _small_png()
    request_with_reference = replace(request(), references=(Reference(content, "image/png"),))
    calls = []

    async def handle(call):
        path = call.url.path.removeprefix("/bridge/v1/")
        calls.append((call.method, path))
        if path == "capabilities":
            return httpx.Response(200, json=await Client().capabilities())
        if path == "inputs":
            if outcome == "reserve_rejected":
                return httpx.Response(429, json={"error": {"code": "input_capacity"}})
            return httpx.Response(201, json={"input_id": "in_1", "state": "pending"})
        if path == "inputs/in_1/content":
            assert call.content == content
            if outcome == "upload_reply_lost":
                raise httpx.ReadTimeout("private transport detail", request=call)
            return httpx.Response(200, json={"input_id": "in_1", "state": "ready"})
        if path == "tasks":
            payload = json.loads(call.content)
            assert payload["references"] == [{"input_ref": "in_1", "role": "reference"}]
            if outcome == "task_rejected":
                return httpx.Response(503, json={"error": {"code": "node_unavailable"}})
            if outcome == "task_reply_lost":
                raise httpx.ReadTimeout("private transport detail", request=call)
            return httpx.Response(202, json={
                "remote_task_id": "task_1", "origin_key": payload["origin_key"],
                "request": payload, "state": "queued", "attempt_id": "attempt_1",
            })
        assert path.startswith("tasks/by-origin/")
        return httpx.Response(404, json={"error": {"code": "not_found"}})

    async def run():
        client = BridgeClient("http://127.0.0.1:9999", "fixture", transport=httpx.MockTransport(handle))
        try:
            transport = PrimaryTransport(settings(tmp_path), client=client)
            await transport.resolve(request_with_reference)
            if outcome != "accepted":
                await transport.resolve(request_with_reference)
            if outcome in {"reserve_rejected", "upload_reply_lost", "task_rejected"}:
                assert transport.claim_api(request_with_reference)
                transport.complete_api(request_with_reference)
                assert transport.retire_units((request_with_reference,))
            return transport.cached_result(request_with_reference)
        finally:
            await client.close()

    result = asyncio.run(run())
    expected_route = "bridge" if outcome in {"accepted", "task_reply_lost"} else "api"
    assert result.route == expected_route
    if outcome == "reserve_rejected":
        assert result.provenance["bridge_failure_stage"] == "reference_reservation"
        assert result.provenance["bridge_http_status"] == 429
        assert result.provenance["bridge_error_code"] == "input_capacity"
        assert "bridge_reference_uploads" not in result.provenance
    else:
        expected = {"input_id": "in_1", "reservation_http_status": 201, "upload_state": "not_confirmed"}
        if outcome != "upload_reply_lost":
            expected.update(upload_http_status=200, upload_state="ready")
        assert result.provenance["bridge_reference_uploads"] == [expected]
    if outcome == "accepted":
        assert result.task_id == "task_1"
        assert result.provenance["bridge_admission_http_status"] == 202
    if outcome == "task_rejected":
        assert result.provenance["bridge_failure_stage"] == "task_submission"
        assert result.provenance["bridge_http_status"] == 503
        assert result.provenance["bridge_error_code"] == "node_unavailable"
    if outcome in {"upload_reply_lost", "task_reply_lost"}:
        stage = "reference_upload" if outcome == "upload_reply_lost" else "task_submission"
        assert result.provenance["bridge_failure_stage"] == stage
        assert result.provenance["bridge_transport_error_class"] == "ReadTimeout"
        assert "bridge_http_status" not in result.provenance
        assert "private transport detail" not in json.dumps(result.provenance)
    if outcome == "task_reply_lost":
        assert result.state == "bridge_submission_unknown"
        assert any(path.startswith("tasks/by-origin/") for _, path in calls)
    assert calls.count(("POST", "tasks")) == int(outcome not in {"reserve_rejected", "upload_reply_lost"})


def test_loss_restart_404_never_fallback(tmp_path):
    c=Client(); c.outcome=BridgeError('bridge_unreachable')
    first=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    second=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert first.route == second.route == 'bridge'
    assert second.state == 'bridge_submission_unknown'
    assert c.calls == 1


def test_capabilities_retries_one_transient_get_then_uses_bridge(tmp_path):
    class FlakyCapabilities(Client):
        capability_attempts = 0

        async def capabilities(self):
            self.capability_attempts += 1
            if self.capability_attempts == 1:
                raise BridgeError("bridge_unreachable", status=None, transport_error_class="ConnectError")
            return await super().capabilities()

    client = FlakyCapabilities()
    result = asyncio.run(PrimaryTransport(settings(tmp_path), client=client).resolve(request()))

    assert result.route == "bridge"
    assert result.state == "queued"
    assert client.capability_attempts == 2
    assert client.calls == 1


def test_capabilities_snapshot_is_consumed_between_distinct_units(tmp_path):
    class CountingCapabilities(Client):
        capability_attempts = 0

        async def capabilities(self):
            self.capability_attempts += 1
            return await super().capabilities()

    client = CountingCapabilities()
    transport = PrimaryTransport(settings(tmp_path), client=client)
    first = asyncio.run(transport.resolve(request()))
    second = asyncio.run(transport.resolve(replace(request(), unit_id="job:1")))

    assert first.route == second.route == "bridge"
    assert client.capability_attempts == 2
    assert client.calls == 2


def test_capabilities_retry_exhaustion_preserves_transport_diagnostics_and_api_fallback(tmp_path):
    class OfflineCapabilities(Client):
        capability_attempts = 0

        async def capabilities(self):
            self.capability_attempts += 1
            raise BridgeError("bridge_unreachable", status=None, transport_error_class="ConnectError")

    client = OfflineCapabilities()
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = replace(request(), product="v3")

    async def probe_then_resolve():
        with pytest.raises(BridgeError):
            await transport.capabilities()
        return await transport.resolve(unit)

    result = asyncio.run(probe_then_resolve())

    assert result.route == "api" and result.reason == "bridge_capabilities_unavailable"
    assert result.provenance["bridge_failure_stage"] == "capabilities"
    assert result.provenance["bridge_error_code"] == "bridge_unreachable"
    assert result.provenance["bridge_transport_error_class"] == "ConnectError"
    assert "bridge_http_status" not in result.provenance
    assert client.capability_attempts == 2
    assert client.calls == 0


def test_invalid_capabilities_fall_back_without_synthetic_http_status(tmp_path):
    class InvalidCapabilities(Client):
        capability_attempts = 0

        async def capabilities(self):
            self.capability_attempts += 1
            raise BridgeError("invalid_bridge_response", retryable=False)

    client = InvalidCapabilities()
    result = asyncio.run(PrimaryTransport(settings(tmp_path), client=client).resolve(
        replace(request(), product="v3")))

    assert result.route == "api" and result.reason == "bridge_capabilities_unavailable"
    assert result.provenance["bridge_error_code"] == "invalid_bridge_response"
    assert "bridge_http_status" not in result.provenance
    assert client.capability_attempts == 1
    assert client.calls == 0


def test_capabilities_respects_unexpired_retry_after_without_waiting(tmp_path):
    import time

    class BusyCapabilities(Client):
        capability_attempts = 0

        async def capabilities(self):
            self.capability_attempts += 1
            raise BridgeError("bridge_busy", status=503, retry_not_before=time.time() + 30)

    client = BusyCapabilities()
    result = asyncio.run(PrimaryTransport(settings(tmp_path), client=client).resolve(
        replace(request(), product="v3")))

    assert result.route == "api"
    assert result.provenance["bridge_http_status"] == 503
    assert client.capability_attempts == 1
    assert client.calls == 0


@pytest.mark.parametrize('product', ['v1', 'v2', 'v3'])
def test_failed_status_poll_is_transient_and_preserves_task_authority(tmp_path, product):
    class PollClient(Client):
        state = 'running'
        fail_poll = False

        async def by_origin(self, origin):
            if self.fail_poll:
                raise BridgeError('bridge_unreachable', status=503)
            return {'remote_task_id': 'task_1', 'origin_key': origin,
                    'request': self.payload, 'state': self.state,
                    'receipt_id': None, 'attempt_id': 'attempt_1'}

    client = PollClient()
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = replace(request(), product=product)
    first = asyncio.run(transport.resolve(unit))
    assert first.poll_failed is False
    before = dict(transport._read(unit))
    client.fail_poll = True
    failed = asyncio.run(transport.resolve(unit))
    assert failed.poll_failed is True
    assert failed.state == first.state == 'running'
    assert failed.route == first.route == 'bridge'
    assert failed.task_id == first.task_id
    assert failed.provenance == first.provenance
    assert dict(transport._read(unit)) == before
    client.fail_poll = False
    recovered = asyncio.run(transport.resolve(unit))
    assert recovered.poll_failed is False
    assert recovered.task_id == first.task_id and recovered.image is None
    assert client.calls == 1


def test_timeout_attention_code_is_projected_without_executor_message(tmp_path):
    c = Client()
    c.state = 'execution_unknown'
    c.action_required_detail = {
        'code': 'codex_turn_timed_out',
        'message': 'untrusted server text must not be projected',
    }
    result = asyncio.run(PrimaryTransport(settings(tmp_path), client=c).resolve(request()))
    assert result.state == 'execution_unknown'
    assert result.provenance['attention_code'] == 'codex_turn_timed_out'
    assert 'untrusted server text' not in repr(result.provenance)


def test_unknown_create_then_node_unavailable_recovery_never_claims_api(tmp_path):
    class OfflineOrigin(Client):
        def __init__(self):
            self.origin_calls = 0
        async def create_task(self, payload):
            self.calls += 1
            self.payload = payload
            raise BridgeError('bridge_unreachable', status=503)
        async def by_origin(self, origin):
            self.origin_calls += 1
            raise BridgeError('node_unavailable', status=503)

    c = OfflineOrigin()
    transport = PrimaryTransport(settings(tmp_path), client=c)
    first = asyncio.run(transport.resolve(request()))
    recovered = asyncio.run(transport.resolve(request()))
    assert first.state == recovered.state == 'bridge_submission_unknown'
    assert first.route == recovered.route == 'bridge'
    assert c.calls == 1 and c.origin_calls == 1
    with pytest.raises(PrimaryError, match='bridge_owns_execution'):
        transport.claim_api(request())


@pytest.mark.parametrize('code,status,route',[('queue_capacity',429,'api'),('bridge_draining',503,'api'),('node_unavailable',503,'api'),('bridge_request_failed',503,'bridge')])
def test_nonadmission(tmp_path,code,status,route):
    c=Client(); c.outcome=BridgeError(code,status=status)
    transport = PrimaryTransport(settings(tmp_path),client=c)
    assert asyncio.run(transport.resolve(request())).route==route
    if code == 'node_unavailable':
        assert asyncio.run(transport.resolve(request())).route == 'api'
        assert c.calls == 1
        assert transport.claim_api(request()) is True
        assert transport.claim_api(request()) is False


def test_semantics_cannot_change_same_unit(tmp_path):
    t=PrimaryTransport(settings(tmp_path),client=Client())
    asyncio.run(t.resolve(request()))
    with pytest.raises(PrimaryError,match='request_semantics_changed'):
        asyncio.run(t.resolve(replace(request(),prompt='different')))


@pytest.mark.parametrize("product", ["v1", "lab", "v2", "v3"])
@pytest.mark.parametrize("code", ["codex_workspace_routing_failed", "codex_image_tool_arguments_rejected"])
def test_confirmed_pre_tool_failure_requires_one_live_handoff(tmp_path, product, code):
    from concurrent.futures import ThreadPoolExecutor
    client = Client()
    unit = replace(request(), product=product)
    cfg = settings(tmp_path)
    first = PrimaryTransport(cfg, client)
    pending = asyncio.run(first.resolve(unit))
    assert pending.route == "bridge" and pending.state == "queued"
    async def by_origin(origin):
        return {"remote_task_id": pending.task_id, "origin_key": origin, "request": client.payload,
                "state": "failed", "delivery_ack": "pending", "attempt_id": "attempt_1", "receipt_id": None,
                "action_required_detail": {"code": code}}
    client.by_origin = by_origin
    failed = asyncio.run(first.resolve(unit, existing_only=True, expected_task_id=pending.task_id))
    assert failed.route == "bridge" and failed.state == "failed"
    assert first.cached_result(unit).route == "bridge"
    def resume(_):
        worker = PrimaryTransport(cfg, client)
        decision = worker.release_unstarted_image(unit, failed)
        assert decision.route == "api" and decision.execution_key == pending.execution_key
        return worker.claim_api(unit)
    with ThreadPoolExecutor(max_workers=4) as workers:
        assert sum(workers.map(resume, range(4))) == 1
    assert first.cached_result(unit).state == "api_execution_unknown"
    first.complete_api(unit)
    assert first.cached_result(unit).state == "api_completed"
    assert client.calls == 1


@pytest.mark.parametrize("code", ["codex_workspace_routing_failed", "codex_image_tool_arguments_rejected"])
@pytest.mark.parametrize("case", ["canceled", "wrong_attempt", "stale_read", "wrong_digest", "legacy", "wrong_code"])
def test_pre_tool_failure_never_transfers_without_current_proof(tmp_path, case, code):
    unit = request()
    client = Client()
    client.state = "failed"
    client.action_required_detail = {"code": code}
    create = client.create_task
    async def fail(payload):
        return {**await create(payload), "delivery_ack": "pending"}
    client.create_task = fail
    owner = PrimaryTransport(settings(tmp_path), client)
    failed = asyncio.run(owner.resolve(unit))
    assert failed.state == "failed"
    if case == "canceled":
        asyncio.run(owner.cancel_binding(unit.product, unit.owner_id, unit.unit_id))
    if case == "stale_read":
        failed = replace(failed, poll_failed=True)
    if case == "wrong_attempt":
        failed = replace(failed, provenance={**failed.provenance, "attempt_id": "different"})
    if case == "wrong_code":
        other = ("codex_workspace_routing_failed" if code == "codex_image_tool_arguments_rejected"
                 else "codex_image_tool_arguments_rejected")
        failed = replace(failed, provenance={**failed.provenance, "attention_code": other})
    if case == "legacy":
        with owner._db() as db:
            db.execute("UPDATE units SET data=json_remove(data, '$.identity_version')")
    if case == "wrong_digest":
        with pytest.raises(PrimaryError):
            owner.release_unstarted_image(replace(unit, prompt="changed"), failed)
    else:
        assert owner.release_unstarted_image(unit, failed).route == "bridge"
    assert owner.cached_result(unit).route == "bridge"


def test_api_claim_is_one_way(tmp_path):
    c=Client(); c.outcome=BridgeError('queue_capacity',status=429)
    t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    assert t.claim_api(request()) is True
    assert t.claim_api(request()) is False
    assert asyncio.run(t.resolve(request())).state=='api_execution_unknown'


def test_api_rejection_closes_the_same_claim(tmp_path):
    client = Client()
    client.outcome = BridgeError('queue_capacity', status=429)
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = request()
    decision = asyncio.run(transport.resolve(unit))
    assert transport.claim_api(unit)
    transport.reject_api(unit, 402)

    reopened = PrimaryTransport(settings(tmp_path), client=client)
    rejected = asyncio.run(reopened.resolve(unit))
    assert rejected.execution_key == decision.execution_key
    assert rejected.route == 'api'
    assert rejected.state == 'failed'
    assert rejected.provenance['api_http_status'] == 402
    assert not reopened.claim_api(unit)
    assert client.calls == 1


@pytest.mark.parametrize("state,status,expected", [
    ("terminal_failed", 422, "terminal_failed"),
    ("not_started", None, "not_submitted"),
    ("terminal_failed", 503, "accepted_unknown"),
    ("accepted_unknown", 422, "accepted_unknown"),
    ("pixels_received", 400, "accepted_unknown"),
    ("terminal_failed", None, "accepted_unknown"),
    ("not_started", 504, "accepted_unknown"),
])
def test_claim_failure_requires_proof(state, status, expected):
    from render_bridge_primary.api_outcome import api_failure_outcome
    failure = RuntimeError("private upstream response")
    failure.detail = {"transport_outcome": {"request_state": state, "status_code": status}}
    _, details = api_failure_outcome(failure)
    assert details["request_state"] == expected
    assert "private" not in str(details)
    failure.detail["transport_attempts"] = [
        {"request_state": "accepted_unknown", "fresh_upstream_request": True},
        failure.detail["transport_outcome"],
    ]
    assert api_failure_outcome(failure)[1]["request_state"] == "accepted_unknown"


def test_server_failure_is_not_a_rejection_and_late_completion_cannot_undo_rejection(tmp_path):
    client = Client()
    client.outcome = BridgeError("queue_capacity", status=429)
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    assert transport.claim_api(unit)
    with pytest.raises(PrimaryError):
        transport.reject_api(unit, 503)
    stale = json.loads(transport._read(unit)["data"])
    assert stale["state"] == "api_execution_unknown"
    transport.reject_api(unit, 422)
    transport._save(unit, stale, state="api_completed")
    assert transport.cached_result(unit).state == "failed"
    assert not transport.claim_api(unit)


def test_cancel_wins_over_a_late_api_failure(tmp_path):
    client = Client()
    client.outcome = BridgeError("queue_capacity", status=429)
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    assert transport.claim_api(unit)
    asyncio.run(transport.cancel(unit))
    transport.reject_api(unit, 422)
    assert transport.cached_result(unit).state == "cancel_requested"
    assert not transport.claim_api(unit)


def test_hard_controls_reject_before_create(tmp_path):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    results={}
    for product in ('v2','v3'):
        req=PrimaryRequest(product=product, owner_id='u', unit_id='job:0', prompt='image',
                           parameters={}, hard_requirements={'mask':True})
        results[product]=asyncio.run(t.resolve(req))
    assert all(r.reason=='bridge_capability_unsupported' and r.route=='api' for r in results.values())
    assert c.calls==0
    assert all(r.provenance['capability_rejection'] == {
        'code':'hard_requirement_not_advertised','field':'mask'} for r in results.values())


def test_v3_capability_rejection_records_safe_input_reason(tmp_path):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    oversized=Reference(b'x' * (16 * 1024 * 1024 + 1), 'image/png')
    r=asyncio.run(t.resolve(PrimaryRequest(
        product='v3', owner_id='u', unit_id='job:0', prompt='image', parameters={},
        references=(oversized,),
    )))
    assert r.route=='api' and r.reason=='bridge_capability_unsupported' and c.calls==0
    assert r.provenance['capability_rejection']=={'code':'reference_input_over_byte_limit'}
    assert str(len(oversized.content)) not in repr(r.provenance)


def _padded_png(size, target_bytes):
    stream=io.BytesIO()
    Image.new('RGB',size,'blue').save(stream,format='PNG')
    content=stream.getvalue()
    chunk_data=b'Comment\0'+b'x'*(target_bytes-len(content)-12)
    chunk=(struct.pack('>I',len(chunk_data))+b'tEXt'+chunk_data+
           struct.pack('>I',zlib.crc32(b'tEXt'+chunk_data)&0xffffffff))
    return content[:-12]+chunk+content[-12:]


def _png_header_with_dimensions(width, height):
    stream = io.BytesIO()
    Image.new('RGB', (1, 1), 'blue').save(stream, format='PNG')
    content = bytearray(stream.getvalue())
    content[16:20] = struct.pack('>I', width)
    content[20:24] = struct.pack('>I', height)
    content[29:33] = struct.pack('>I', zlib.crc32(b'IHDR' + content[16:29]) & 0xffffffff)
    return bytes(content)


def test_v3_capability_preflight_requires_explicit_input_limits():
    req = PrimaryRequest(product='v3', owner_id='u', unit_id='job:0', prompt='image', parameters={})
    caps = {'profiles': [{
        'execution_profile_id': 'codex-image', 'execution_profile_revision': '1',
        'parameter_contract': {}, 'image_options_contract': {'references': {'max_count': 8}},
        'limits': {'max_dimension': 40000, 'max_image_pixels': 40000000},
    }]}
    assert PrimaryTransport._support_rejection(req, caps, 'codex-image') == {
        'code': 'reference_input_limits_not_advertised'}
    caps['limits'] = {'max_input_bytes': 16 * 1024 * 1024,
                      'max_input_image_pixels': 16 * 1024 * 1024}
    assert PrimaryTransport._support_rejection(req, caps, 'codex-image') is None


def test_2986403_byte_reference_is_sent_to_bridge_unchanged(tmp_path):
    original=_padded_png((1024,1536),2_976_403)
    client=Client()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=client).resolve(
        PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',prompt='image',parameters={},
                       references=(Reference(original,'image/png'),))))
    assert result.route=='bridge'
    input_id='rb_'+PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',prompt='image',parameters={}).key+'_0'
    assert client.uploaded==(input_id,original,'image/png')
    assert client.payload['references']==[{'input_ref':input_id,'role':'reference'}]
    assert client.created_input == {'input_key': input_id, 'size': len(original), 'mime_type': 'image/png'}


def test_12_mib_reference_is_sent_to_bridge_unchanged(tmp_path):
    original=_padded_png((1024,1536),12 * 1024 * 1024)
    client=Client()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=client).resolve(
        PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',prompt='image',parameters={},
                       references=(Reference(original,'image/png'),))))
    assert result.route=='bridge'
    input_id='rb_'+PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',prompt='image',parameters={}).key+'_0'
    assert client.uploaded==(input_id,original,'image/png')
    assert client.payload['references'][0]['input_ref']==input_id
    assert client.payload['references'][0]['role']=='reference'


def test_bridge_missing_input_pixel_limit_uses_existing_api_fallback(tmp_path):
    class Legacy(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['limits'].pop('max_input_image_pixels')
            return caps
    c=Legacy(); t=PrimaryTransport(settings(tmp_path),client=c)
    too_many_pixels=Reference(_png_header_with_dimensions(4097,4097),'image/png')
    result=asyncio.run(t.resolve(PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',
        prompt='image',parameters={},references=(too_many_pixels,))))
    assert result.route=='api' and result.reason=='bridge_capability_unsupported'
    assert result.provenance['capability_rejection']=={'code':'reference_input_limits_not_advertised'}
    assert c.calls==0


def test_bridge_missing_input_byte_limit_uses_existing_api_fallback(tmp_path):
    class Legacy(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['limits'].pop('max_input_bytes')
            return caps
    c=Legacy(); t=PrimaryTransport(settings(tmp_path),client=c)
    oversized=Reference(b'x' * (16 * 1024 * 1024 + 1), 'image/png')
    result=asyncio.run(t.resolve(PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',
        prompt='image',parameters={},references=(oversized,))))
    assert result.route=='api' and result.reason=='bridge_capability_unsupported'
    assert result.provenance['capability_rejection']=={'code':'reference_input_limits_not_advertised'}
    assert c.calls==0


def test_new_bridge_rejects_input_pixels_above_advertised_bound_before_upload(tmp_path):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    too_many_pixels=Reference(_png_header_with_dimensions(4097,4097),'image/png')
    result=asyncio.run(t.resolve(PrimaryRequest(product='v3',owner_id='u',unit_id='job:0',
        prompt='image',parameters={},references=(too_many_pixels,))))
    assert result.route=='api' and result.reason=='bridge_capability_unsupported'
    assert result.provenance['capability_rejection']=={'code':'reference_input_over_pixel_limit'}
    assert not hasattr(c,'uploaded') and c.calls==0


@pytest.mark.parametrize('content,mime', [
    pytest.param(b'not an image', 'image/png', id='invalid-image'),
    pytest.param(_png_header_with_dimensions(9500, 9500), 'image/png', id='decompression-bomb'),
    pytest.param(_png_header_with_dimensions(1, 1), 'image/jpeg', id='mime-mismatch'),
])
def test_invalid_or_decompression_bomb_reference_never_uploads(tmp_path, content, mime):
    client = Client()
    result = asyncio.run(PrimaryTransport(settings(tmp_path), client=client).resolve(
        PrimaryRequest(product='v3', owner_id='u', unit_id='job:0', prompt='image',
                       parameters={}, references=(Reference(content, mime),))))
    assert result.route == 'api' and result.reason == 'bridge_capability_unsupported'
    assert result.provenance['capability_rejection']['code'] in {
        'reference_input_format', 'reference_input_invalid', 'reference_input_over_pixel_limit',
    }
    assert not hasattr(client, 'uploaded') and client.calls == 0


def test_disabled_no_state_and_owned_work_sticky(tmp_path):
    disabled=replace(settings(tmp_path),enabled=False)
    t=PrimaryTransport(disabled,client=Client())
    assert asyncio.run(t.resolve(request())).reason=='bridge_disabled'
    assert not (tmp_path/'primary.sqlite3').exists()
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    assert asyncio.run(PrimaryTransport(disabled,client=c).resolve(request())).route=='bridge'
    assert c.calls==1


def test_concurrent_first_create_single_permit(tmp_path):
    class Slow(Client):
        async def capabilities(self):
            await asyncio.sleep(.01)
            return await super().capabilities()
    async def run():
        c=Slow()
        a=PrimaryTransport(settings(tmp_path),client=c)
        b=PrimaryTransport(settings(tmp_path),client=c)
        results=await asyncio.gather(a.resolve(request()),b.resolve(request()))
        assert all(x.route=='bridge' for x in results)
        assert c.calls==1
    asyncio.run(run())


class StalledClient(Client):
    proof = None
    posts = 0
    lose_replies = False
    stale = True
    async def by_origin(self, origin):
        digest = hashlib.sha256(json.dumps(self.payload, sort_keys=True, separators=(",", ":"),
                                          ensure_ascii=False).encode()).hexdigest()
        return dict(remote_task_id="task_1", origin_key=origin, task_digest=digest,
                    request=self.payload, state="canceled" if self.proof else self.state,
                    delivery_ack="pending", attempt_id="attempt_1", receipt_id=None,
                    preparation=dict(stalled=self.stale, received_bytes=0, idle_seconds=705))

    async def withdraw_before_start(self, task_id, payload):
        self.posts += 1
        assert payload["require_stalled"] is True
        if not self.stale:
            raise BridgeError("preparation_active", status=409)
        self.proof = {**payload, "task_id": task_id, "status": "withdrawn_before_start",
                      "withdrawal_ref": "withdrawal_abc"}
        if self.lose_replies:
            raise BridgeError("bridge_timeout")
        return self.proof

    async def withdrawal(self, task_id, key):
        if self.lose_replies:
            raise BridgeError("bridge_timeout")
        if not self.proof:
            raise BridgeError("not_found", status=404)
        assert self.proof["withdrawal_key"] == key and self.proof["task_id"] == task_id
        return self.proof


@pytest.mark.parametrize("product", ["v1", "lab", "v2", "v3"])
def test_stalled_three_reference_revision_recovers_same_execution_once(tmp_path, product):
    from concurrent.futures import ThreadPoolExecutor
    client = StalledClient()
    unit = replace(request(), product=product,
                   references=tuple(Reference(_small_png(), "image/png", f"source-{n}") for n in range(3)))
    cfg = settings(tmp_path)
    owner = PrimaryTransport(cfg, client)
    pending = asyncio.run(owner.resolve(unit))
    # A read-only poll of a past job must never issue a withdrawal or a handoff.
    assert len(client.payload["references"]) == 3
    poll = asyncio.run(owner.resolve(unit, existing_only=True, expected_task_id=pending.task_id))
    assert poll.route == "bridge" and not client.posts
    client.lose_replies = True
    waiting = asyncio.run(owner.withdraw_stalled(unit, poll))
    assert waiting.state == "queued" and waiting.route == "bridge"
    assert client.proof and client.posts == 1
    client.lose_replies = False
    restarted = PrimaryTransport(cfg, client)
    recovered = asyncio.run(restarted.withdraw_stalled(unit, asyncio.run(restarted.resolve(unit))))
    assert recovered.route == "api" and recovered.state == "api_ready"
    assert client.posts == client.calls == 1
    assert recovered.execution_key == pending.execution_key
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: PrimaryTransport(cfg, client).claim_api(unit), range(6))) == 1
    assert not owner.claim_api(unit)
    assert asyncio.run(owner.resolve(unit)).state == "api_execution_unknown"

def test_stalled_cancellation_during_lost_reply_wins_and_finishes_reconciliation(tmp_path):
    client = StalledClient()
    transport = PrimaryTransport(settings(tmp_path), client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    client.lose_replies = True
    observed = asyncio.run(transport.resolve(unit))
    asyncio.run(transport.withdraw_stalled(unit, observed))
    assert client.proof
    async def cancel(task_id):
        assert task_id == "task_1"
    client.cancel = cancel
    asyncio.run(transport.cancel(unit))
    client.lose_replies = False
    assert asyncio.run(transport.reconcile_pending())["canceled"] == 1
    assert asyncio.run(transport.reconcile_pending())["checked"] == 0
    assert transport.cached_result(unit).state == "canceled"
    assert asyncio.run(transport.withdraw_stalled(unit, observed)).route == "bridge"


@pytest.mark.parametrize("field", ["origin_key", "task_id", "attempt_id", "task_digest",
                                   "withdrawal_key", "withdrawal_ref", "status"])
def test_stalled_bad_withdrawal_proof_never_permits_api(tmp_path, field):
    client = StalledClient()
    transport = PrimaryTransport(settings(tmp_path), client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    observed = asyncio.run(transport.resolve(unit))
    real = client.withdraw_before_start
    async def bad(task_id, payload):
        value = await real(task_id, payload)
        return {**value, field: ""}
    client.withdraw_before_start = bad
    with pytest.raises(PrimaryError, match="bridge_withdrawal_proof_mismatch"):
        asyncio.run(transport.withdraw_stalled(unit, observed))
    assert transport.cached_result(unit).route == "bridge"
    with pytest.raises(PrimaryError, match="bridge_owns_execution"):
        transport.claim_api(unit)


@pytest.mark.parametrize("change", [
    {"state": "running"}, {"state": "execution_unknown"}, {"state": "expired"},
    {"preparation": {}}, {"preparation": {"stalled": False}}, {"preparation": {"stalled": 1}},
    {"delivery_ack": "accepted"}, {"task_digest": "0" * 64}, {"attempt_id": None},
])
def test_stalled_incomplete_or_nonqueued_snapshot_never_requests_withdrawal(tmp_path, change):
    client = StalledClient()
    transport = PrimaryTransport(settings(tmp_path), client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    original = client.by_origin
    async def status(origin):
        return {**await original(origin), **change}
    client.by_origin = status
    observed = asyncio.run(transport.resolve(unit))
    result = asyncio.run(transport.withdraw_stalled(unit, observed))
    assert not client.posts and result.route == "bridge"


def test_stalled_late_snapshot_cannot_replace_live_start(tmp_path):
    client = StalledClient()
    transport = PrimaryTransport(settings(tmp_path), client)
    unit = request()
    asyncio.run(transport.resolve(unit))
    stale = asyncio.run(transport.resolve(unit))
    client.state = "running"
    asyncio.run(transport.resolve(unit))
    assert asyncio.run(transport.withdraw_stalled(unit, stale)).state == "running"
    assert client.posts == 0

class ReceiptClient(Client):
    def __init__(self):
        stream=io.BytesIO(); Image.new('RGB',(7,11),(10,30,20)).save(stream,format='PNG')
        self.content=stream.getvalue(); self.acks=[]; self.cancels=[]
    async def create_task(self,payload):
        result=await super().create_task(payload)
        return {**result,'state':'artifacts_ready','receipt_id':'receipt_1','attempt_id':'attempt_1'}
    async def receipt(self,receipt_id):
        return {'receipt_id':receipt_id,'task_id':'task_1','artifact_id':'artifact_1','attempt_id':'attempt_1','execution_profile_id':'codex-image','execution_profile_revision':'1','slot_id':'primary',
                'size':len(self.content),'mime_type':'image/png','dimensions':{'width':7,'height':11}}
    async def artifact(self,artifact_id,limit): return self.content,{}
    async def accept_registered_receipt(self,*args,**kwargs): self.acks.append((args,kwargs))
    async def cancel(self,task_id): self.cancels.append(task_id)


def test_original_bytes_durable_and_ack_deferred(tmp_path):
    c=ReceiptClient(); t=PrimaryTransport(settings(tmp_path),client=c)
    result=asyncio.run(t.resolve(request()))
    assert result.image.content==c.content
    assert (result.image.width,result.image.height)==(7,11)
    assert not c.acks
    restarted=PrimaryTransport(settings(tmp_path),client=c)
    assert asyncio.run(restarted.resolve(request())).image.content==c.content
    asyncio.run(restarted.acknowledge(request(),'product:job:output'))
    assert len(c.acks)==1 and c.calls==1
    asyncio.run(restarted.acknowledge(request(),'product:job:output'))
    assert len(c.acks)==1


def test_receipt_metadata_mismatch_fails_closed(tmp_path):
    class Bad(ReceiptClient):
        async def receipt(self,rid):
            return {**await super().receipt(rid),'dimensions':{'width':2,'height':2}}
    with pytest.raises(PrimaryError,match='bridge_artifact_metadata_mismatch'):
        asyncio.run(PrimaryTransport(settings(tmp_path),client=Bad()).resolve(request()))


def test_expired_profile_health_does_not_silently_select_api(tmp_path):
    class Stale(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['routing_availability_v1']['profiles'][0]['valid_until']='2000-01-01T00:00:00Z'
            return caps
    c=Stale()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1


def test_unknown_profile_health_does_not_silently_select_api(tmp_path):
    class Unverified(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['routing_availability_v1']['profiles'][0].update(
                health='unknown', reason_code='unverified', valid_until=None)
            return caps
    c=Unverified()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1


def test_explicitly_unavailable_profile_health_keeps_bridge_primary(tmp_path):
    class Unavailable(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['routing_availability_v1']['profiles'][0].update(
                health='unavailable', reason_code='auth_unavailable')
            return caps
    c=Unavailable()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1


def _small_png():
    stream=io.BytesIO()
    Image.new('RGB',(7,11),'blue').save(stream,format='PNG')
    return stream.getvalue()


def test_store_busy_input_upload_retries_once_after_retry_after(tmp_path, monkeypatch):
    import time

    class BusyOnce(Client):
        def __init__(self):
            self.input_keys=[]
            self.uploads=[]
        async def create_input(self, payload):
            self.input_keys.append(dict(payload))
            return {'input_id':payload['input_key']}
        async def upload_input(self, input_id, content, mime_type):
            self.uploads.append((input_id,content,mime_type))
            if len(self.uploads)==1:
                raise BridgeError('store_busy',status=503,retry_not_before=time.time()+60)

    delays=[]
    async def no_wait(delay): delays.append(delay)
    monkeypatch.setattr(asyncio,'sleep',no_wait)
    content=_small_png(); c=BusyOnce(); req=replace(request(),references=(Reference(content,'image/png'),))
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(req))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1
    assert delays and delays[0]>=59
    assert len(c.input_keys)==1 and c.input_keys[0]['input_key']==f'{result.origin_key}_0'
    assert c.uploads==[(c.input_keys[0]['input_key'],content,'image/png')]*2


def test_store_busy_input_upload_stays_preflight_and_recovers_same_origin(tmp_path, monkeypatch):
    import time

    class BusyThenReady(Client):
        def __init__(self):
            self.input_keys=[]
            self.uploads=[]
            self.busy=True
        async def create_input(self, payload):
            self.input_keys.append(dict(payload))
            return {'input_id':payload['input_key']}
        async def upload_input(self, input_id, content, mime_type):
            self.uploads.append((input_id,content,mime_type))
            if self.busy:
                raise BridgeError('store_busy',status=503,retry_not_before=time.time()+60)

    async def no_wait(_delay): pass
    monkeypatch.setattr(asyncio,'sleep',no_wait)
    content=_small_png(); c=BusyThenReady(); req=replace(request(),references=(Reference(content,'image/png'),))
    transport=PrimaryTransport(settings(tmp_path),client=c)
    first=asyncio.run(transport.resolve(req))
    stored=transport._read(req)
    import json
    assert first.route=='bridge' and first.state=='failed' and first.reason=='bridge_store_busy'
    assert first.provenance['state']=='failed' and first.provenance['reason']=='bridge_store_busy'
    assert json.loads(stored['data'])['state']=='preflight'
    assert len(c.uploads)==2 and c.calls==0

    c.busy=False
    recovered=asyncio.run(transport.resolve(req))
    assert recovered.route=='bridge' and recovered.state=='queued'
    assert recovered.origin_key==first.origin_key
    assert [item['input_key'] for item in c.input_keys]==[f'{first.origin_key}_0']*2
    assert c.uploads[-1]==(f'{first.origin_key}_0',content,'image/png')
    assert c.calls==1


def test_store_busy_input_creation_retries_same_input_key_once(tmp_path, monkeypatch):
    import time

    class BusyCreateOnce(Client):
        def __init__(self): self.input_payloads=[]
        async def create_input(self, payload):
            self.input_payloads.append(dict(payload))
            if len(self.input_payloads)==1:
                raise BridgeError('store_busy',status=503,retry_not_before=time.time()+60)
            return {'input_id':payload['input_key']}
        async def upload_input(self, input_id, content, mime_type):
            self.uploaded=(input_id,content,mime_type)

    async def no_wait(_delay): pass
    monkeypatch.setattr(asyncio,'sleep',no_wait)
    content=_small_png(); c=BusyCreateOnce(); req=replace(request(),references=(Reference(content,'image/png'),))
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(req))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1
    assert len(c.input_payloads)==2 and c.input_payloads[0]==c.input_payloads[1]
    assert c.uploaded==(c.input_payloads[0]['input_key'],content,'image/png')


def test_malformed_available_health_does_not_silently_select_api(tmp_path):
    class Malformed(Client):
        async def capabilities(self):
            caps=await super().capabilities()
            caps['routing_availability_v1']['profiles'][0]['valid_until']=123
            return caps
    c=Malformed()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert result.route=='bridge' and result.state=='queued' and c.calls==1


def test_cancel_unknown_does_not_create_again(tmp_path):
    c=Client(); c.outcome=BridgeError('bridge_unreachable')
    t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    assert asyncio.run(t.cancel(request())).route=='bridge'
    assert c.calls==1


def test_scope_changes_fail_closed(tmp_path):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    with pytest.raises(PrimaryError,match='bridge_scope_changed'):
        asyncio.run(PrimaryTransport(replace(settings(tmp_path),base_url='http://localhost:111'),client=c).resolve(request()))


def test_pending_count_api_unknown(tmp_path):
    from render_bridge_primary import pending_count
    c=Client(); c.outcome=BridgeError('queue_capacity',status=429)
    t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    assert pending_count(tmp_path)==0
    t.claim_api(request()); assert pending_count(tmp_path)==1
    t.complete_api(request()); assert pending_count(tmp_path)==0


@pytest.mark.parametrize('patch',[{'schema_version':'2'},{'profiles':'codex-image'},{'profiles':['unknown']},{'mode':'yes'},{'base_url':'http://example.com'},{'base_url':'https://user:pass@example.com'},{'base_url':'https://example.com/path'}])
def test_invalid_control_fails_closed(tmp_path,monkeypatch,patch):
    import json
    path=tmp_path/'control.json'
    path.write_text(json.dumps({'schema_version':'1','mode':'enabled','profiles':['codex-image'],'base_url':'https://bridge.example','workspace':'test',**patch}))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG',str(path))
    with pytest.raises(PrimaryError): PrimarySettings.from_env('v2')


def test_loopback_requires_explicit_environment_opt_in(tmp_path,monkeypatch):
    import json
    path=tmp_path/'control.json'
    path.write_text(json.dumps({'schema_version':'1','mode':'enabled','profiles':['codex-image'],'base_url':'http://127.0.0.1:9999','workspace':'test'}))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG',str(path))
    monkeypatch.delenv('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK',raising=False)
    with pytest.raises(PrimaryError): PrimarySettings.from_env('v2')
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK','true')
    assert PrimarySettings.from_env('v2').enabled


def test_docker_desktop_host_relay_rejects_malformed_port(tmp_path,monkeypatch):
    import json
    path=tmp_path/'control.json'
    path.write_text(json.dumps({'schema_version':'1','mode':'enabled','profiles':['codex-image'],'base_url':'http://host.docker.internal:bad','workspace':'test'}))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG',str(path))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_URL','http://host.docker.internal:bad')
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_WORKSPACE','test')
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK','true')
    with pytest.raises(PrimaryError): PrimarySettings.from_env('v2')


def test_docker_desktop_host_relay_requires_explicit_environment_opt_in(tmp_path,monkeypatch):
    import json
    path=tmp_path/'control.json'
    path.write_text(json.dumps({'schema_version':'1','mode':'enabled','profiles':['codex-image'],'base_url':'http://host.docker.internal:8798','workspace':'test'}))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG',str(path))
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_URL','http://host.docker.internal:8798')
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_WORKSPACE','test')
    monkeypatch.delenv('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK',raising=False)
    with pytest.raises(PrimaryError): PrimarySettings.from_env('v2')
    monkeypatch.setenv('ALCHEMY_RENDER_BRIDGE_ALLOW_HTTP_LOOPBACK','true')
    assert PrimarySettings.from_env('v2').enabled


def test_cancel_binding_latches_and_suppresses_late_pixels(tmp_path):
    class Late(ReceiptClient):
        async def by_origin(self,origin):
            return {'remote_task_id':'task_1','origin_key':origin,'request':self.payload,'state':'artifacts_ready','receipt_id':'receipt_1','attempt_id':'attempt_1'}
    c=Late(); t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    result=asyncio.run(t.cancel_binding('v2','u','job:0'))
    assert result.state=='cancel_requested' and result.image is None and c.calls==1
    assert asyncio.run(t.resolve(request())).image is None
    with pytest.raises(PrimaryError,match='bridge_cancel_requested'):
        asyncio.run(t.acknowledge(request(),'product:late'))


def test_cancel_binding_unknown_unit_never_creates(tmp_path):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    with pytest.raises(PrimaryError,match='route_not_resolved'):
        asyncio.run(t.cancel_binding('v2','u','missing'))
    assert c.calls==0


def test_cancel_listing_scopes_product_owner_and_prefix(tmp_path):
    t=PrimaryTransport(settings(tmp_path),client=Client())
    asyncio.run(t.resolve(request()))
    assert t.bindings_for('v2','u','job:')==['job:0']
    assert t.bindings_for('v2','other','job:')==[]
    assert t.bindings_for('v3','u','job:')==[]
    assert t.bindings_for('v2','u','else:')==[]


def test_stale_queued_observation_cannot_erase_artifact_or_ack(tmp_path):
    import json
    c=ReceiptClient(); t=PrimaryTransport(settings(tmp_path),client=c)
    result=asyncio.run(t.resolve(request()))
    data=json.loads(t._read(request())['data'])
    stale={k:v for k,v in data.items() if k not in {'image','receipt_id'}}
    stale['state']='queued'
    t._save(request(),stale)
    replay=asyncio.run(t.resolve(request()))
    assert replay.image.content==c.content and replay.state=='artifacts_ready'
    asyncio.run(t.acknowledge(request(),'product:registered'))
    t._save(request(),stale)
    assert asyncio.run(t.resolve(request())).state=='acked'


@pytest.mark.parametrize('field,value',[('attempt_id','wrong'),('execution_profile_id','fake-image'),('execution_profile_revision','2'),('slot_id','other')])
def test_receipt_execution_identity_bound(tmp_path,field,value):
    class Wrong(ReceiptClient):
        async def receipt(self,rid): return {**await super().receipt(rid),field:value}
    with pytest.raises(PrimaryError,match='bridge_receipt_identity_mismatch'):
        asyncio.run(PrimaryTransport(settings(tmp_path),client=Wrong()).resolve(request()))


def test_cancel_racing_first_nonadmission_does_not_select_api(tmp_path):
    class CancelFirst(Client):
        async def create_task(self,payload):
            self.payload=payload; self.calls+=1
            await t.cancel_binding('v2','u','job:0')
            raise BridgeError('queue_capacity',status=429)
    c=CancelFirst(); t=PrimaryTransport(settings(tmp_path),client=c)
    result=asyncio.run(t.resolve(request()))
    assert result.route=='bridge' and result.state=='cancel_requested'


@pytest.mark.parametrize('parameters',[{'width':50000},{'width':10000,'height':10000},{'seed':2**32},{'width':True}])
def test_known_parameter_limits_fallback_before_post(tmp_path,parameters):
    c=Client(); t=PrimaryTransport(settings(tmp_path),client=c)
    result=asyncio.run(t.resolve(replace(request(),parameters=parameters)))
    assert result.reason=='bridge_capability_unsupported' and c.calls==0


def test_explicit_disabled_api_claim_for_owned_batch_is_durable(tmp_path):
    t=PrimaryTransport(replace(settings(tmp_path),enabled=False),client=Client())
    assert asyncio.run(t.resolve(request())).reason=='bridge_disabled'
    assert t.claim_api(request()) is True
    assert t.claim_api(request()) is False
    assert asyncio.run(t.resolve(request())).state=='api_execution_unknown'


def test_safe_provenance_captures_diagnostic_queue_without_claiming_model(tmp_path):
    class Snapshot(Client):
        async def capabilities(self):
            return {**await super().capabilities(),'queue':{'active_tasks':9,'max_queued_tasks':10}}
    c=Snapshot(); t=PrimaryTransport(settings(tmp_path),client=c)
    result=asyncio.run(t.resolve(request()))
    p=result.provenance
    assert p['product']=='v2' and p['execution_profile_id']=='codex-image'
    assert p['queue_active_count']==9 and p['queue_limit']==10
    assert p['queue_snapshot_diagnostic'] is True
    assert p['actual_provider']=='render_bridge' and p['provider_evidence']=='transport_only'
    assert p['actual_model'] is None and p['model_evidence']=='not_reported'
    replay=asyncio.run(t.resolve(request()))
    assert replay.provenance['queue_observed_at']==p['queue_observed_at']
    assert c.calls==1


def test_queue_snapshot_is_not_admission_authority(tmp_path):
    class FullSnapshot(Client):
        async def capabilities(self):
            return {**await super().capabilities(),'queue':{'active_tasks':10,'max_queued_tasks':10}}
    c=FullSnapshot()
    result=asyncio.run(PrimaryTransport(settings(tmp_path),client=c).resolve(request()))
    assert result.route=='bridge' and c.calls==1


def test_ack_intent_survives_lost_response_and_terminal_product_restart(tmp_path):
    class LostAck(ReceiptClient):
        async def accept_registered_receipt(self,*args,**kwargs):
            await super().accept_registered_receipt(*args,**kwargs)
            if len(self.acks)==1: raise BridgeError('bridge_unreachable')
    c=LostAck(); t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    with pytest.raises(BridgeError): asyncio.run(t.acknowledge(request(),'product:verified-output'))
    with pytest.raises(PrimaryError,match='native_registration_mismatch'):
        asyncio.run(t.acknowledge(request(),'different-output'))
    # Native registration/ACK intent precedes and therefore wins over a later cancel.
    asyncio.run(t.cancel(request()))
    restarted=PrimaryTransport(replace(settings(tmp_path),enabled=False),client=c)
    result=asyncio.run(restarted.reconcile_pending())
    assert result['acked']==1 and c.acks[0]==c.acks[1]
    assert asyncio.run(restarted.resolve(request())).state=='acked'
    assert asyncio.run(restarted.reconcile_pending())['checked']==0
    assert c.calls==1 and not c.cancels


def test_cancel_inflight_origin_absent_then_maintenance_recovers_same_task(tmp_path):
    class Delayed(Client):
        def __init__(self):
            self.entered=asyncio.Event(); self.release=asyncio.Event(); self.remote=None; self.cancels=[]
        async def create_task(self,payload):
            self.calls+=1; self.payload=payload; self.entered.set(); await self.release.wait()
            self.remote={'remote_task_id':'task_1','origin_key':payload['origin_key'],'request':payload,'state':'queued','receipt_id':None,'attempt_id':'attempt_1'}
            raise BridgeError('bridge_unreachable')
        async def by_origin(self,origin):
            if self.remote is None: raise BridgeError('not_found',status=404)
            return dict(self.remote)
        async def cancel(self,task_id):
            self.cancels.append(task_id); self.remote['state']='canceled'
    async def run():
        c=Delayed(); t=PrimaryTransport(settings(tmp_path),client=c)
        creating=asyncio.create_task(t.resolve(request())); await c.entered.wait()
        assert (await t.cancel(request())).state=='cancel_requested'
        c.release.set(); assert (await creating).state=='cancel_requested'
        restarted=PrimaryTransport(settings(tmp_path),client=c)
        assert (await restarted.reconcile_pending())['pending']==1
        assert (await restarted.reconcile_pending())['canceled']==1
        assert (await restarted.reconcile_pending())['checked']==0
        assert c.calls==1 and c.cancels==['task_1']
        assert (await restarted.resolve(request())).state=='canceled'
    asyncio.run(run())


def test_maintenance_scope_guard_and_no_intent_no_http(tmp_path):
    c=ReceiptClient(); t=PrimaryTransport(settings(tmp_path),client=c)
    assert asyncio.run(t.reconcile_pending())['checked']==0
    asyncio.run(t.resolve(request()))
    assert asyncio.run(t.reconcile_pending())['checked']==0
    async def fail(*args,**kwargs): raise BridgeError('bridge_unreachable')
    c.accept_registered_receipt=fail
    with pytest.raises(BridgeError): asyncio.run(t.acknowledge(request(),'native-output'))
    wrong=PrimaryTransport(replace(settings(tmp_path),workspace='changed'),client=c)
    assert asyncio.run(wrong.reconcile_pending())['errors']==1
    assert asyncio.run(t.resolve(request())).state=='artifacts_ready'


def test_bindings_active_only_omits_registered_output_and_terminal_units(tmp_path):
    c=ReceiptClient(); t=PrimaryTransport(settings(tmp_path),client=c)
    asyncio.run(t.resolve(request()))
    assert t.bindings_for('v2','u','job:',route='bridge')==['job:0']
    assert t.bindings_for('v2','u','job:',route='bridge',active_only=True)==['job:0']
    asyncio.run(t.acknowledge(request(),'native-output'))
    assert t.bindings_for('v2','u','job:',route='bridge',active_only=True)==[]
    pending=replace(request(),unit_id='job:1'); c.state='queued'
    c.create_task=Client.create_task.__get__(c,ReceiptClient)
    asyncio.run(t.resolve(pending))
    assert t.bindings_for('v2','u','job:',route='bridge',active_only=True)==['job:1']

@pytest.mark.parametrize('advertised', [False, True])
def test_codex_adapter_requires_explicit_capability_before_submission(tmp_path, advertised):
    class VersionedClient(Client):
        async def capabilities(self):
            caps = await super().capabilities()
            if advertised:
                caps['profiles'][0]['parameter_contract']['codex_adapter'] = {'values': ['codex_cli_imagegen_v1'],
                    'image_options_contract': caps['profiles'][0]['image_options_contract']}
            return caps
    client = VersionedClient()
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = replace(request(), parameters={'codex_adapter': 'codex_cli_imagegen_v1'})
    result = asyncio.run(transport.resolve(unit))
    assert result.route == ('bridge' if advertised else 'api')
    assert client.calls == (1 if advertised else 0)
    if advertised:
        assert client.payload['parameters'] == unit.parameters
    else:
        assert result.reason == 'bridge_capability_unsupported'


def test_codex_unsupported_optional_image_options_use_native_defaults(tmp_path):
    class DefaultsClient(Client):
        async def capabilities(self):
            caps = await super().capabilities()
            caps['profiles'][0]['parameter_contract']['codex_adapter'] = {
                'values': ['codex_cli_imagegen_v1'],
                'image_options_contract': {'references': {'max_count': 5}},
            }
            return caps

    client = DefaultsClient()
    transport = PrimaryTransport(settings(tmp_path), client=client)
    unit = replace(request(), parameters={
        'codex_adapter': 'codex_cli_imagegen_v1',
        'image_options': {'schema_version': '1', 'quality': 'high',
                          'output_format': 'webp', 'transparent_background': True},
    })
    result = asyncio.run(transport.resolve(unit))
    assert result.route == 'bridge'
    assert client.calls == 1
    assert client.payload['parameters'] == {'codex_adapter': 'codex_cli_imagegen_v1'}
    assert unit.parameters['image_options']['transparent_background'] is True
    assert transport._read(unit)['key'] == unit.key


def test_candidate_match_is_exact_read_only_and_preserves_semantic_guard(tmp_path):
    transport = PrimaryTransport(settings(tmp_path), client=Client())
    old = replace(request(), parameters={'width': 1024, 'height': 1024})
    assert transport.match_existing_request((old, request())) is None
    assert not transport.path.exists()
    transport._start(old)
    before = transport._read(old)
    assert transport.match_existing_request((request(), old)) == old
    after = transport._read(old)
    assert dict(before) == dict(after)
    with pytest.raises(PrimaryError, match='request_semantics_changed'):
        transport.match_existing_request((request(),))
    with pytest.raises(PrimaryError, match='request_semantics_changed'):
        asyncio.run(transport.resolve(request()))


def test_native_and_legacy_options_use_distinct_advertised_contracts(tmp_path):
    caps = asyncio.run(Client().capabilities())
    profile = caps['profiles'][0]
    profile['parameter_contract']['codex_adapter'] = {'values': ['codex_cli_imagegen_v1'],
        'image_options_contract': {'references': {'max_count': 5},
                                   'transparent_background': {'values': [True]}}}
    legacy = replace(request(), parameters={'image_options': {
        'schema_version': '1', 'quality': 'auto', 'output_format': 'jpeg'}})
    native = replace(request(), parameters={'codex_adapter': 'codex_cli_imagegen_v1'})
    assert PrimaryTransport._supported(legacy, caps, 'codex-image')
    assert PrimaryTransport._supported(native, caps, 'codex-image')
    assert not PrimaryTransport._supported(replace(legacy, parameters={**legacy.parameters,
        'codex_adapter': 'codex_cli_imagegen_v1'}), caps, 'codex-image')
    profile['parameter_contract']['codex_adapter'].pop('image_options_contract')
    assert not PrimaryTransport._supported(native, caps, 'codex-image')


@pytest.mark.parametrize('directory', ['state#1', 'state?1'])
def test_candidate_match_uri_escapes_state_directory_without_writes(tmp_path, directory):
    import os
    if '?' in directory and os.name == 'nt':
        pytest.skip('Windows filenames cannot contain question marks')
    transport = PrimaryTransport(settings(tmp_path / directory), client=Client())
    unit = request()
    transport._start(unit)
    before_files = {path.relative_to(tmp_path): path.read_bytes()
                    for path in tmp_path.rglob('*') if path.is_file()}
    before_stat = transport.path.stat()
    assert transport.match_existing_request((unit,)) == unit
    after_files = {path.relative_to(tmp_path): path.read_bytes()
                   for path in tmp_path.rglob('*') if path.is_file()}
    assert after_files == before_files
    assert transport.path.stat().st_mtime_ns == before_stat.st_mtime_ns


def test_retirement_intent_preserved_until_confirmed_ack_then_reconciled(tmp_path):
    import json
    c = ReceiptClient(); t = PrimaryTransport(settings(tmp_path), client=c)
    result = asyncio.run(t.resolve(request()))
    stale = json.loads(t._read(request())['data'])
    assert t.request_retirement([request()])
    assert t.cached_result(request()).image.content == c.content
    # An older poll cannot overwrite the product's durable retirement intent.
    t._save(request(), stale)
    assert json.loads(t._read(request())['data'])['cache_retirement_requested']
    original_ack = c.accept_registered_receipt
    async def lose(*args, **kwargs): raise BridgeError('bridge_unreachable')
    c.accept_registered_receipt = lose
    with pytest.raises(BridgeError):
        asyncio.run(t.acknowledge(request(), 'native:verified'))
    assert t._read(request())['image'] == c.content
    assert 'payload' in json.loads(t._read(request())['data'])
    c.accept_registered_receipt = original_ack
    restarted = PrimaryTransport(settings(tmp_path), client=c)
    assert asyncio.run(restarted.reconcile_pending())['acked'] == 1
    row = restarted._read(request()); data = json.loads(row['data'])
    assert row['image'] is None and data['cache_retired']
    assert 'payload' not in data and data['image'] == {
        'mime_type': 'image/png', 'width': 7, 'height': 11, 'size': len(c.content)}
    assert restarted.cached_result(request()).state == 'acked'
    t._save(request(), stale, image=c.content)
    assert t._read(request())['image'] is None
    assert c.calls == 1


def test_retirement_intent_batch_rejects_pending_and_wrong_digest_atomically(tmp_path):
    import json
    c = ReceiptClient(); t = PrimaryTransport(settings(tmp_path), client=c)
    asyncio.run(t.resolve(request()))
    pending = replace(request(), unit_id='job:second')
    t._start(pending)
    assert not t.request_retirement([request(), pending])
    assert not json.loads(t._read(request())['data']).get('cache_retirement_requested')
    with pytest.raises(PrimaryError, match='request_semantics_changed'):
        t.request_retirement([replace(request(), prompt='other')])
    assert t._read(request())['image'] == c.content


def test_retirement_intent_after_ack_retires_immediately(tmp_path):
    c = ReceiptClient(); t = PrimaryTransport(settings(tmp_path), client=c)
    asyncio.run(t.resolve(request()))
    asyncio.run(t.acknowledge(request(), 'native:verified'))
    assert t.request_retirement([request()])
    assert t._read(request())['image'] is None
    asyncio.run(t.acknowledge(request(), 'native:verified'))
    assert len(c.acks) == 1


def test_cached_result_absent_does_not_create_ledger(tmp_path):
    t = PrimaryTransport(settings(tmp_path), client=Client())
    assert t.cached_result(request()) is None
    assert not t.path.exists()



@pytest.mark.parametrize('outcome', ['healthy', 'offline', 'lost', 'old_primary'])
def test_v3_exact_profile_routing_freezes_transport_and_fallback(tmp_path, outcome):
    from render_bridge_primary.canvas import Canvas
    profile = 'alchemy-exact-image'
    unit = PrimaryRequest('v3', 'owner', 'job:0', 'fixture',
                          {'codex_adapter': 'codex_cli_imagegen_v1', 'width': 1152, 'height': 2048},
                          canvas=Canvas.parse('1152x2048'))
    certificate = {'mode': 'primary', 'size': '864x1536', 'model': 'gpt-image-2',
                   'mime_type': 'image/png', 'profile': 'openai_standard', 'operation': 'generate'}

    class ExactClient(Client):
        async def capabilities(self):
            value = await super().capabilities()
            contract = value['profiles'][0]
            contract['execution_profile_id'] = profile
            contract['parameter_contract'].update(
                native_sizes=['864x1536'], dimension_semantics='exact_output_match',
                executor_kind='openai_images_api')
            value['routing_availability_v1']['profiles'] = [{
                'profile_id': profile, 'profile_revision': '1',
                'health': 'unknown' if outcome == 'offline' else 'available'}]
            return value

    c = ExactClient()
    if outcome == 'lost':
        c.outcome = BridgeError('bridge_unreachable')
    t = PrimaryTransport(settings(tmp_path), client=c)
    t.prepare_v3_canvas(unit, certificate, prefer_exact_bridge=outcome != 'old_primary')
    result = asyncio.run(t.resolve(unit))
    if outcome in ('offline', 'old_primary'):
        assert result.route == 'api' and result.state == 'api_ready'
        assert result.provenance['v3_canvas_route'] == certificate
        assert c.calls == 0
    else:
        assert result.route == 'bridge'
        assert c.payload['execution_profile_id'] == profile
        assert c.payload['parameters'] == {'width': 864, 'height': 1536, 'image_options': {
            'schema_version': '1', 'quality': 'auto', 'output_format': 'png'}}
        again = asyncio.run(PrimaryTransport(settings(tmp_path), client=c).resolve(unit))
        assert again.route == 'bridge' and c.calls == 1
        if outcome == 'lost':
            assert again.state == 'bridge_submission_unknown'
