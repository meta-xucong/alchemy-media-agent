"""Offline tests through product entrypoints and the real durable primary ledger."""
import asyncio
import base64
import io
import json
import sqlite3
from threading import BoundedSemaphore
from types import SimpleNamespace

import pytest
from PIL import Image

from app.providers.mock_image import MockImageProvider
from app.repositories import repository
from app.schemas import GenerationJob, GenerationOutput, ImageGenerationResult, JobStatus
from app.services import image_service as images, primary_image_transport as primary, alchemy_lab as lab
from app.storage import media_store
from render_bridge_primary import PrimarySettings, PrimaryTransport
from render_bridge_primary.http import BridgeError


class Bridge:
    def __init__(self):
        stream = io.BytesIO()
        Image.new('RGB', (7, 11), (20, 60, 80)).save(stream, format='PNG')
        self.content = stream.getvalue()
        self.tasks = {}; self.creates = 0; self.origin_reads = 0; self.origin_task_id_override = None
        self.capabilities_calls = 0; self.acks = []; self.cancels = []; self.inputs = []
        self.state = 'artifacts_ready'; self.error = None; self.healthy = True; self.native = True
        self.attention_code = None

    async def capabilities(self):
        self.capabilities_calls += 1
        return {'admission': {'accepting_new_tasks': True},
            'limits': {'max_input_bytes': 16 * 1024 * 1024, 'max_input_image_pixels': 16_777_216},
            'routing_availability_v1': {'profiles': [
            {'profile_id': 'codex-image', 'health': 'available' if self.healthy else 'unavailable', 'valid_until': '2099-01-01T00:00:00Z'}]},
            'profiles': [{'execution_profile_id': 'codex-image', 'execution_profile_revision': '1',
            'parameter_contract': {'accepted_parameters': ['width', 'height', 'seed', 'image_options'], 'dimension_semantics': 'original_dimensions_recorded',
                **({'codex_adapter': {'values': ['codex_cli_imagegen_v1'], 'image_options_contract': {
                    'transparent_background': {'values': [True, False]}, 'references': {'max_count': 5}}}} if self.native else {})},
            'image_options_contract': {'quality': {'values': ['auto']}, 'output_format': {'values': ['png', 'jpeg']}, 'references': {'max_count': 8}}}]}

    async def create_input(self, payload):
        return {"input_id": payload["input_key"]}

    async def upload_input(self, input_id, content, mime_type):
        self.inputs.append((input_id, content, mime_type))

    async def create_task(self, payload):
        self.creates += 1
        task = {'remote_task_id': 'task_'+str(self.creates), 'origin_key': payload['origin_key'], 'request': payload, 'state': self.state, 'attempt_id': 'attempt_'+str(self.creates)}
        task['receipt_id'] = 'receipt_'+str(self.creates) if self.state == 'artifacts_ready' else None
        task['action_required_detail'] = ({'code': self.attention_code, 'message': 'untrusted detail'}
                                          if self.attention_code else None)
        self.tasks[payload['origin_key']] = task
        if self.error:
            raise self.error
        return task

    async def by_origin(self, origin):
        self.origin_reads += 1
        task = dict(self.tasks[origin], state=self.state)
        if self.origin_task_id_override:
            task['remote_task_id'] = self.origin_task_id_override
        task['receipt_id'] = 'receipt_'+task['remote_task_id'].split('_')[-1] if self.state == 'artifacts_ready' else None
        task['action_required_detail'] = ({'code': self.attention_code, 'message': 'untrusted detail'}
                                          if self.attention_code else None)
        self.tasks[origin] = task
        return task

    async def receipt(self, receipt_id):
        with Image.open(io.BytesIO(self.content)) as im:
            width, height = im.size
        return {'receipt_id': receipt_id, 'task_id': 'task_'+receipt_id.split('_')[-1], 'artifact_id': 'artifact',
                'attempt_id': 'attempt_'+receipt_id.split('_')[-1], 'execution_profile_id': 'codex-image', 'execution_profile_revision': '1', 'slot_id': 'primary',
                'size': len(self.content), 'mime_type': 'image/png', 'dimensions': {'width': width, 'height': height}}

    async def artifact(self, artifact_id, limit):
        return self.content, {}

    async def accept_registered_receipt(self, receipt_id, **kw):
        # ACK must observe the committed host output, not merely downloaded pixels.
        assert any(j.status == JobStatus.ready and j.outputs for j in repository.list_jobs())
        self.acks.append(receipt_id)

    async def cancel(self, task_id):
        self.cancels.append(task_id)

    async def close(self):
        pass


class Api(MockImageProvider):
    name = 'fixture_api'
    def __init__(self): self.calls = 0; self.requests = []; self.fail = False
    async def generate(self, request):
        self.calls += 1; self.requests.append(request)
        if self.fail: raise TimeoutError('uncertain response')
        result = await super().generate(request)
        return result.model_copy(update={'provider': self.name})


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(media_store, 'root', tmp_path/'media')
    monkeypatch.setattr(images.settings, 'default_image_provider', 'fixture_api')
    monkeypatch.setattr(images.settings, 'llm_prompt_planning_enabled', False)
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: False)
    monkeypatch.setattr(images, 'review_image_output', lambda *args: None)
    bridge = Bridge(); api = Api()
    monkeypatch.setitem(images.registry.image_providers, 'fixture_api', api)
    monkeypatch.setattr(primary, 'primary_enabled', lambda product: True)
    monkeypatch.setattr(primary, 'transport_for', lambda product: PrimaryTransport(
        PrimarySettings(enabled=True, base_url='http://bridge.invalid', token='fixture-only', state_dir=tmp_path/product), client=bridge))
    monkeypatch.setattr(lab, 'lab_store', lab.AlchemyLabStore(database_path=tmp_path/'lab.sqlite3'))
    async def no_enhance(session): pass
    monkeypatch.setattr(lab, '_ensure_session_prompts_enhanced', no_enhance)
    return bridge, api


async def submit(count=1, **kwargs):
    prepared = await images.submit_image_job(session_id='session', prompt='A quiet landscape', count=count,
        work_intensity='passthrough', provider_preference='fixture_api', **kwargs)
    return await images.run_submitted_image_job(prepared.job.id, prepared.request)


@pytest.mark.parametrize("entry", ["v1", "lab"])
@pytest.mark.parametrize("stage", ["score_image_output", "review_image_output"])
def test_optional_review_fault_never_replays_stored_output(runtime, monkeypatch, entry, stage):
    bridge, api = runtime
    calls = []
    def broken(*args):
        calls.append(stage)
        raise RuntimeError("offline reviewer unavailable")
    monkeypatch.setattr(images, stage, broken)
    if entry == "lab":
        session = make_lab_session()
        for _ in range(2):
            result = asyncio.run(lab.run_exploration_session(session.id))
            assert result.status == "completed" and result.variants[0].status == "succeeded"
    else:
        job = asyncio.run(submit())
        assert job.status == JobStatus.ready and len(job.outputs) == 1
    assert calls == [stage]
    assert bridge.creates == len(bridge.acks) == 1 and api.calls == 0


def test_v1_real_entry_original_bytes_and_concurrent_resume(runtime, monkeypatch):
    bridge, api = runtime
    def forbidden(*args): raise AssertionError('Original Bridge bytes must not be postprocessed')
    monkeypatch.setattr(images, '_apply_advanced_postprocess', forbidden)
    job = asyncio.run(submit(count=2))
    assert job.status == JobStatus.ready
    assert len(job.outputs) == bridge.creates == len(bridge.acks) == 2
    assert api.calls == 0
    for output in job.outputs:
        assert (output.width, output.height) == (7, 11)
        assert 'sha256' not in output.metadata
        assert output.metadata['primary_provenance']['receipt_id']
        assert output.metadata['original_size'] == len(bridge.content)
        assert media_store.find_output_file(output.id)[0].read_bytes() == bridge.content
    async def polls(): return await asyncio.gather(primary.resume_primary_job(job.id), primary.resume_primary_job(job.id))
    assert all(len(j.outputs) == 2 for j in asyncio.run(polls()))
    assert bridge.creates == 2 and len(bridge.acks) == 2


@pytest.mark.parametrize('state', ['queued', 'running', 'execution_unknown', 'bridge_submission_unknown'])
def test_v1_pending_restart_same_origin_no_api(runtime, state):
    bridge, api = runtime
    bridge.state = state
    if state == 'bridge_submission_unknown': bridge.error = BridgeError('bridge_unreachable')
    job = asyncio.run(submit())
    assert job.status == JobStatus.generating and api.calls == 0
    assert job.error and 'resume the same task' in job.error.message
    assert repository.recover_interrupted_jobs(batch_size=1) == 0
    resumed = asyncio.run(primary.resume_primary_job(job.id))
    assert resumed.status == JobStatus.generating and bridge.creates == 1 and api.calls == 0
    bridge.state = 'artifacts_ready'
    resumed = asyncio.run(primary.resume_primary_job(job.id))
    assert resumed.status == JobStatus.ready and len(resumed.outputs) == 1
    assert bridge.creates == 1 and api.calls == 0


@pytest.mark.parametrize('state,expected_status,expected_message', [
    ('failed', JobStatus.failed, 'confirmed this image task failed'),
    ('expired', JobStatus.failed, 'marked this image task expired'),
    ('canceled', JobStatus.canceled, 'image task was canceled'),
])
def test_v1_terminal_bridge_states_do_not_claim_same_task_can_resume(
        runtime, state, expected_status, expected_message):
    bridge, api = runtime
    bridge.state = state
    job = asyncio.run(submit())

    assert job.status == expected_status
    assert job.error.code == f'bridge_{state}'
    assert expected_message in job.error.message
    assert 'resume the same task' not in job.error.message
    assert bridge.creates == 1 and api.calls == 0


@pytest.mark.parametrize("attention_code", ["codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue"])
def test_v1_timeout_projects_terminal_curated_error_but_keeps_unknown_task(runtime, attention_code):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = attention_code
    job = asyncio.run(submit())
    assert job.status == JobStatus.failed
    assert job.error.code == f'bridge_{attention_code}'
    assert ('600 秒' if 'codex_turn_timeout' in attention_code or attention_code == 'codex_turn_timed_out' else '租约已过期') in job.error.message
    if attention_code == 'codex_turn_timed_out':
        assert '已释放执行名额' in job.error.message
        assert '可能产生重复结果' in job.error.message
        assert '不会自动切换 API' in job.error.message
    if attention_code == 'codex_turn_timeout_unconfirmed':
        assert '名额仍被占用' in job.error.message
        assert '不会自动切换 API' in job.error.message
    assert bridge.creates == 1 and api.calls == 0


@pytest.mark.parametrize(
    'remote_state,expected_error',
    [
        ('execution_unknown', 'bridge_execution_reconciliation_overdue'),
        ('failed', 'bridge_failed'),
    ],
)
def test_v1_overdue_terminal_job_reconciles_same_bridge_task(runtime, monkeypatch, tmp_path, remote_state, expected_error):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = 'execution_reconciliation_overdue'
    job = asyncio.run(submit())

    assert job.status == JobStatus.failed
    assert job.error.code == 'bridge_execution_reconciliation_overdue'
    assert bridge.creates == 1 and bridge.origin_reads == 0
    # The owner status endpoint may resume only this overdue identity. It must
    # query the same origin and persist its status without creating another task.
    bridge.state = remote_state
    if remote_state == 'failed':
        bridge.attention_code = None
    from app import main
    async def owner(*args, **kwargs):
        return 41
    monkeypatch.setattr(main, "_require_v1_session_access", owner)
    asyncio.run(main.get_image_job(job.id, None, ""))
    resumed = repository.get_job(job.id)

    assert resumed.status == JobStatus.failed
    assert resumed.error.code == expected_error
    if remote_state == 'failed':
        assert 'confirmed this image task failed' in resumed.error.message
    assert not resumed.outputs
    assert bridge.creates == 1 and bridge.origin_reads == 1 and api.calls == 0

    with sqlite3.connect(tmp_path / 'v1' / 'primary.sqlite3') as db:
        states = [row[0] for row in db.execute('SELECT state FROM units')]
    assert states == [remote_state]


def test_v1_overdue_reconciliation_continues_original_batch_after_exact_task_succeeds(runtime):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = 'execution_reconciliation_overdue'
    job = asyncio.run(submit(count=2))

    assert job.status == JobStatus.failed
    assert bridge.creates == 1 and not job.outputs

    bridge.state = 'artifacts_ready'
    bridge.attention_code = None
    resumed = asyncio.run(primary.resume_primary_job(job.id))

    assert resumed.status == JobStatus.ready
    assert len(resumed.outputs) == 2
    assert len({output.id for output in resumed.outputs}) == 2
    assert bridge.creates == 2 and bridge.origin_reads == 1 and api.calls == 0
    assert len(bridge.acks) == 2


@pytest.mark.parametrize('ledger_change', ['missing', 'different_task', 'preflight_state'])
def test_v1_overdue_reconciliation_never_admits_a_replacement_task(runtime, tmp_path, ledger_change):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = 'execution_reconciliation_overdue'
    job = asyncio.run(submit())
    capabilities_before_resume = bridge.capabilities_calls
    ledger = tmp_path / 'v1' / 'primary.sqlite3'
    with sqlite3.connect(ledger) as db:
        if ledger_change == 'missing':
            db.execute('DELETE FROM units')
        else:
            key, raw = db.execute('SELECT key, data FROM units').fetchone()
            data = json.loads(raw)
            if ledger_change == 'different_task':
                data['task_id'] = 'task_different'
                db.execute('UPDATE units SET data=? WHERE key=?', (json.dumps(data), key))
            else:
                data['state'] = 'preflight'
                db.execute('UPDATE units SET state=?, data=? WHERE key=?',
                           ('preflight', json.dumps(data), key))

    bridge.state = 'failed'
    bridge.attention_code = None
    resumed = asyncio.run(primary.resume_primary_job(job.id))

    assert resumed.status == JobStatus.failed
    assert resumed.error.code == 'bridge_execution_reconciliation_overdue'
    assert (bridge.creates == 1 and bridge.origin_reads == 0
            and bridge.capabilities_calls == capabilities_before_resume and api.calls == 0)


def test_v1_overdue_reconciliation_rejects_different_remote_task_id(runtime, tmp_path):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = 'execution_reconciliation_overdue'
    job = asyncio.run(submit())
    capabilities_before_resume = bridge.capabilities_calls
    bridge.state = 'failed'
    bridge.attention_code = None
    bridge.origin_task_id_override = 'task_unrelated'

    resumed = asyncio.run(primary.resume_primary_job(job.id))

    assert resumed.status == JobStatus.failed
    assert resumed.error.code == 'bridge_execution_reconciliation_overdue'
    assert not resumed.outputs
    assert (bridge.creates == 1 and bridge.origin_reads == 1
            and bridge.capabilities_calls == capabilities_before_resume and api.calls == 0)
    with sqlite3.connect(tmp_path / 'v1' / 'primary.sqlite3') as db:
        row = db.execute('SELECT state, data FROM units').fetchone()
    assert row[0] == 'execution_unknown'
    assert json.loads(row[1])['task_id'] == 'task_1'


@pytest.mark.parametrize('reason', ['queue', 'capability'])
def test_v1_proven_nonadmission_uses_exact_api_request_once(runtime, reason):
    bridge, api = runtime
    kwargs = {}
    if reason == 'queue': bridge.error = BridgeError('queue_capacity', status=429)
    if reason == 'capability': bridge.native = False; kwargs = {'background': 'transparent', 'output_compression': 0, 'quality': 'high'}
    job = asyncio.run(submit(size="1024x1536", **kwargs))
    assert job.status == JobStatus.ready and api.calls == 1
    assert api.requests[0].prompt_plan.size == "1024x1536"
    assert "Output canvas:" not in str(api.requests[0].prompt_plan)
    if reason == 'capability':
        assert api.requests[0].prompt_plan.background == 'transparent'
        assert api.requests[0].prompt_plan.output_compression == 0
        assert api.requests[0].prompt_plan.quality == 'high'
        assert bridge.creates == 0
    asyncio.run(primary.resume_primary_job(job.id))
    assert api.calls == 1


@pytest.mark.parametrize('product', ['v1', 'lab'])
def test_preparation_stall_is_withdrawn_only_by_live_owner(runtime, monkeypatch, product):
    import hashlib
    bridge, api = runtime
    bridge.state = "queued"
    if product == "lab":
        session = make_lab_session()
        initial = asyncio.run(lab.run_exploration_session(session.id))
        job_id = initial.variants[0].provider_metadata["job_id"]
    else:
        job_id = asyncio.run(submit()).id
    assert not api.calls
    original = bridge.by_origin
    proofs = []

    async def stalled(origin):
        value = await original(origin)
        encoded = json.dumps(value["request"], ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return {**value, "delivery_ack": "pending", "task_digest": hashlib.sha256(encoded.encode()).hexdigest(),
                "preparation": {"idle_seconds": 705, "received_bytes": 0, "stalled": True}}

    async def withdraw(task_id, payload):
        assert not api.calls and payload["require_stalled"]
        proofs.append(payload)
        return dict(payload, task_id=task_id, withdrawal_ref="proof_1", status="withdrawn_before_start")

    monkeypatch.setattr(bridge, "by_origin", stalled)
    monkeypatch.setattr(bridge, "withdraw_before_start", withdraw, raising=False)
    if product == "lab":
        assert asyncio.run(lab.run_exploration_session(session.id)).status == "completed"
    else:
        assert asyncio.run(primary.resume_primary_job(job_id)).status == JobStatus.ready
    job = asyncio.run(primary.resume_primary_job(job_id))
    assert job.status == JobStatus.ready and len(job.outputs) == 1
    assert len(proofs) == api.calls == bridge.creates == 1 and not bridge.acks
    assert job.outputs[0].metadata["primary_provenance"]["reason"] == "bridge_preparation_stalled"


@pytest.mark.parametrize('product', ['v1', 'lab'])
@pytest.mark.parametrize('code', ['codex_workspace_routing_failed', 'codex_image_tool_arguments_rejected'])
def test_proven_pre_tool_failure_resumes_frozen_unit_once(runtime, monkeypatch, product, code):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    if product == 'lab':
        session = make_lab_session()
        initial = asyncio.run(lab.run_exploration_session(session.id))
        job_id = initial.variants[0].provider_metadata['job_id']
    else:
        job_id = asyncio.run(submit()).id
    assert not api.calls
    original = bridge.by_origin
    bridge.state = 'failed'
    bridge.attention_code = code
    async def confirmed(origin):
        return {**await original(origin), 'delivery_ack': 'pending'}
    monkeypatch.setattr(bridge, 'by_origin', confirmed)
    if product == 'lab':
        assert asyncio.run(lab.run_exploration_session(session.id)).status == 'completed'
    else:
        assert asyncio.run(primary.resume_primary_job(job_id)).status == JobStatus.ready
    job = asyncio.run(primary.resume_primary_job(job_id))
    assert job.status == JobStatus.ready and len(job.outputs) == 1
    assert api.calls == bridge.creates == 1 and not bridge.acks
    assert job.outputs[0].metadata['primary_provenance']['reason'] == bridge.attention_code
    with primary.transport_for(product)._db() as db:
        assert db.execute('SELECT state FROM units').fetchone()[0] == 'api_completed'


@pytest.mark.parametrize('code', ['codex_workspace_routing_failed', 'codex_image_tool_arguments_rejected'])
def test_terminal_reconciliation_cannot_dispatch_api_on_late_pre_tool_failure(runtime, monkeypatch, code):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    bridge.attention_code = 'execution_reconciliation_overdue'
    failed = asyncio.run(submit())
    assert failed.status == JobStatus.failed
    original = bridge.by_origin
    bridge.state = 'failed'
    bridge.attention_code = code
    async def confirmed(origin):
        return {**await original(origin), 'delivery_ack': 'pending'}
    monkeypatch.setattr(bridge, 'by_origin', confirmed)
    result = asyncio.run(primary.resume_primary_job(failed.id))
    assert result.status == JobStatus.failed and not result.outputs
    assert api.calls == 0 and bridge.creates == 1


def test_v1_unavailable_profile_health_keeps_bridge_primary(runtime):
    bridge, api = runtime
    bridge.healthy = False
    job = asyncio.run(submit())
    assert job.status == JobStatus.ready
    assert bridge.creates == 1 and api.calls == 0


@pytest.mark.parametrize("product", ["v1", "lab"])
@pytest.mark.parametrize("state,status,code", [
    ("terminal_failed", 422, "api_rejected"),
    ("not_started", None, "api_not_submitted"),
])
def test_positive_api_failure_is_not_left_generating(runtime, monkeypatch, product, state, status, code):
    from app.providers.base import ProviderRuntimeError
    bridge, api = runtime
    bridge.error = BridgeError("queue_capacity", status=429)
    keys = []
    async def reject(request):
        from app.providers.base import current_image_execution
        keys.append(current_image_execution())
        api.calls += 1
        raise ProviderRuntimeError("private upstream text", detail={
            "transport_outcome": {"request_state": state, "status_code": status},
        })
    monkeypatch.setattr(api, "generate", reject)
    if product == "v1":
        job = asyncio.run(submit())
    else:
        session = make_lab_session()
        asyncio.run(lab.run_exploration_session(session.id))
        job, = repository.list_jobs()
    assert job.status == JobStatus.failed and not job.outputs and job.error.code == code
    assert "private" not in job.error.message
    assert asyncio.run(primary.resume_primary_job(job.id)).error.code == code
    assert api.calls == 1 and bridge.creates == 1
    with primary.transport_for(product)._db() as db:
        row = db.execute("SELECT state,data FROM units").fetchone()
        assert row["state"] == "failed"
        assert keys == [json.loads(row["data"])["execution_key"]]


def test_api_response_loss_never_reinvokes_provider(runtime):
    bridge, api = runtime
    bridge.error = BridgeError('queue_capacity', status=429); api.fail = True
    job = asyncio.run(submit())
    assert job.error.code == 'api_execution_unknown'
    api.fail = False
    job = asyncio.run(primary.resume_primary_job(job.id))
    assert job.status == JobStatus.generating and api.calls == 1 and not job.outputs


def test_cancellation_never_falls_back_or_publishes_late_receipt(runtime):
    bridge, api = runtime
    bridge.state = 'queued'
    job = asyncio.run(submit())
    canceled = asyncio.run(primary.cancel_primary_job(job.id))
    assert canceled.status == JobStatus.canceled and bridge.cancels
    bridge.state = 'artifacts_ready'
    resumed = asyncio.run(primary.resume_primary_job(job.id))
    assert resumed.status == JobStatus.canceled and not resumed.outputs
    assert bridge.creates == 1 and not api.calls and not bridge.acks


def make_lab_session(*, veyra_user_id=None):
    sid = 'lab_test'
    style = lab.FALLBACK_STYLE_PRESETS[0]
    session = lab.ExplorationSession(id=sid, status='queued', created_at='2026-10-24T00:00:00Z', updated_at='2026-10-24T00:00:00Z',
        veyra_user_id=veyra_user_id,
        request=lab.ExplorationRequest(idea='A quiet landscape', provider_preference='fixture_api', generation_interval_seconds=0), style_presets=[style],
        prompts=[lab.ComposedPrompt(id='prompt', session_id=sid, style_preset_id=style.id, style_preset_version='1', idea='A quiet landscape', final_prompt='A quiet landscape')],
        variants=[lab.GenerationVariant(id='variant', session_id=sid, prompt_id='prompt', style_preset_id=style.id, index_within_style=1, status='queued', created_at='2026-10-24T00:00:00Z')])
    lab.lab_store.save(session)
    return session


def _fixture_image(bridge, size):
    buf = io.BytesIO()
    Image.new("RGB", size, "blue").save(buf, format="PNG")
    bridge.content = buf.getvalue()


@pytest.mark.parametrize("ratio,size,actual", [
    ("1:1", "1024x1024", (1254, 1254)),
    ("4:5", "1280x1600", (1122, 1402)),
    ("3:4", "1152x1536", (1086, 1448)),
])
def test_lab_reference_summary_cannot_override_selected_canvas(runtime, ratio, size, actual):
    bridge, api = runtime
    _fixture_image(bridge, actual)
    session = make_lab_session()
    session.request.idea = "Desk lamp"
    session.request.aspect_ratio = ratio
    session.prompts[0].final_prompt = "Desk lamp\n参考图约束：构图参考，512x512，用于稀有风格探索中的可选视觉约束。"
    lab.lab_store.save(session)
    result = asyncio.run(lab.run_exploration_session(session.id))
    job = repository.list_jobs()[0]
    assert job.prompt_plan.size == size
    assert result.status == 'completed' and not api.calls
    assert job.outputs[0].width == actual[0]
    payload = next(iter(bridge.tasks.values()))['request']
    assert payload['parameters']['width'] == int(size.split("x")[0]) and ratio in payload['prompt']


@pytest.mark.parametrize("prompt,mode,expected", [
    ("Desk lamp", "aspect", 1254),
    ("Desk lamp, output 1:1", "pixels", 1254),
    ("Desk lamp, output 1024x1024", "aspect", 1024),
    ("Desk lamp", "pixels", 1024),
])
def test_canvas_origin_controls_delivery_and_resume(runtime, prompt, mode, expected):
    bridge, api = runtime
    _fixture_image(bridge, (1254, 1254))
    prepared = asyncio.run(images.submit_image_job(
        session_id="session", prompt=prompt, size="1024x1024", size_mode=mode,
        work_intensity="balanced", provider_preference="fixture_api"))
    job = asyncio.run(images.run_submitted_image_job(prepared.job.id, prepared.request))
    assert job.status == JobStatus.ready
    output, = job.outputs
    path = media_store.find_output_file(output.id)[0]
    with Image.open(path) as im:
        assert im.size == (output.width, output.height) == (expected, expected)
    assert (path.read_bytes() == bridge.content) == (expected == 1254)
    assert output.metadata["primary_provenance"]["canvas"]["native_width"] == 1254
    assert asyncio.run(primary.resume_primary_job(job.id)).outputs[0].id == output.id
    assert bridge.creates == len(bridge.acks) == 1 and not api.calls
    with primary.transport_for("v1")._db() as db:
        assert tuple(db.execute("SELECT state,image FROM units").fetchone()) == ("acked", None)


def test_wrong_canvas_is_terminal_not_a_retry_or_charge(runtime):
    bridge, api = runtime
    job = asyncio.run(submit(size='1024x1024'))
    assert job.status == JobStatus.failed and not job.outputs
    assert job.error.code == 'bridge_canvas_mismatch' and not job.error.retryable
    assert not job.raw_response_summary.get('veyra_billing')
    assert not bridge.acks and not api.calls and bridge.creates == 1
    assert asyncio.run(primary.resume_primary_job(job.id)).status == JobStatus.failed
    with primary.transport_for('v1')._db() as db:
        assert db.execute('SELECT state FROM units').fetchone()[0] == 'failed'


def test_lab_real_entry_high_quality_uses_versioned_native_defaults(runtime):
    bridge, api = runtime
    session = make_lab_session()
    result = asyncio.run(lab.run_exploration_session(session.id))
    assert result.status == 'completed' and result.variants[0].status == 'succeeded'
    assert api.calls == 0 and bridge.creates == 1
    job = repository.list_jobs()[0]
    assert job.raw_response_summary[primary.KEY]['request']['prompt_plan']['quality'] == 'high'
    assert next(iter(bridge.tasks.values()))['request']['parameters'] == {'codex_adapter': 'codex_cli_imagegen_v1'}
    with primary.transport_for('lab')._db() as db:
        row = db.execute('SELECT state,image FROM units').fetchone()
    assert row['state'] == 'acked' and row['image'] is None
    asyncio.run(lab.run_exploration_session(session.id))
    assert api.calls == 0 and bridge.creates == 1


def test_lab_keyed_ack_loss_restart_and_replay_have_one_execution_and_debit(runtime, monkeypatch):
    from app import main
    from starlette.requests import Request
    bridge, api = runtime
    scheduled, plans, debits = [], [], []
    key = '0f241ba0-26bd-495d-812e-8871fad9e521'
    req = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    req.state.alchemy_api_user_id = 41
    body = lab.ExplorationRequest(idea='A quiet landscape', selected_style_ids=['M002'], target_count=1,
                                  provider_preference='fixture_api', generation_interval_seconds=0)
    async def plan(**kw):
        plans.append(kw['request'].idea)
        return None
    async def rule(key): return SimpleNamespace(enabled=True, charge_amount=2, key='test', source='test')
    async def balance(**kw): pass
    async def debit(**kw):
        debits.append(kw['idempotency_key'])
        return SimpleNamespace(**kw, balance_after=5, replayed=False)
    monkeypatch.setattr(lab, 'plan_lab_intent', plan)
    monkeypatch.setattr(lab, '_schedule_exploration_session', lambda sid, **kw: scheduled.append(sid))
    monkeypatch.setattr(lab, '_LAB_SESSION_CAPACITY', BoundedSemaphore(2))
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: True)
    monkeypatch.setattr(images, '_should_bill_veyra', lambda *args: True)
    monkeypatch.setattr(images, 'load_billing_rule', rule)
    monkeypatch.setattr(images, 'ensure_sufficient_balance', balance)
    monkeypatch.setattr(images, 'debit_balance', debit)
    monkeypatch.setattr(images, 'record_veyra_usage', lambda record: None)
    async def run():
        receipt = await main.create_rare_style_explorer_session(body, req, '', key)
        _assert_lab_response_schema(receipt)
        assert receipt['async'] and not plans and not debits
        sid = receipt['session']['id']
        assert scheduled == [sid]
        recovered = await main.get_rare_style_submission(key, req, '')
        assert recovered['session']['id'] == sid
        assert not plans and not bridge.creates
        # A process died before the scheduled worker got CPU. Race the recovery
        # runner with a late original runner and a replay of the same request.
        a, b, replay = await asyncio.gather(lab.run_exploration_session(sid), lab.run_exploration_session(sid),
                                           main.create_rare_style_explorer_session(body, req, '', key))
        assert a.status == b.status == 'completed'
        assert replay['session']['id'] == sid and a.variants[0].asset == b.variants[0].asset
        final = await main.get_rare_style_submission(key, req, '')
        _assert_lab_response_schema(final)
        assert final['session']['status'] == 'completed'
        req.state.alchemy_api_user_id = 42
        with pytest.raises(main.HTTPException) as exc:
            await main.get_rare_style_submission(key, req, '')
        assert exc.value.status_code == 404
        assert len(debits) == len(plans) == len(scheduled) == len(repository.list_jobs()) == bridge.creates == 1
        assert not api.calls
    asyncio.run(run())


def test_lab_real_entry_pending_restart_keeps_variant_job(runtime, monkeypatch):
    bridge, api = runtime
    bridge.state = 'execution_unknown'
    session = make_lab_session()
    first = asyncio.run(lab.run_exploration_session(session.id))
    assert first.status == 'running' and first.variants[0].status == 'running'
    job_id = first.variants[0].provider_metadata['job_id']
    assert lab.lab_store.recover_interrupted_sessions(batch_size=1) == 0
    assert repository.recover_interrupted_jobs(batch_size=1) == 0
    second = asyncio.run(lab.run_exploration_session(session.id))
    assert second.variants[0].provider_metadata['job_id'] == job_id
    assert bridge.creates == 1 and api.calls == 0
    bridge.state = 'artifacts_ready'
    final = asyncio.run(lab.run_exploration_session(session.id))
    assert final.status == 'completed' and final.variants[0].asset['job_id'] == job_id
    assert len(repository.list_jobs()) == 1 and bridge.creates == 1 and not api.calls


def test_existing_lab_attempt_keeps_pre_canvas_submission_digest(runtime):
    bridge, api = runtime
    session = make_lab_session()
    key = f"lab:{session.id}:variant:attempt:0"
    args = dict(session_id=lab._lab_media_session(session.id, title="fixture").id,
                prompt=session.prompts[0].final_prompt, size="1024x1024",
                quality="high", work_intensity="lab_quality", provider_preference="fixture_api",
                idempotency_key=key)
    first = asyncio.run(images.submit_image_job(**args))
    resumed = asyncio.run(images.submit_image_job(**args, canvas_prompt=session.request.idea, size_mode="aspect"))
    assert resumed.job.id == first.job.id and resumed.request is None
    from app.repositories.memory import ImageSubmissionConflict
    with pytest.raises(ImageSubmissionConflict):
        asyncio.run(images.submit_image_job(**{**args, "prompt": "different"},
                                           canvas_prompt=session.request.idea, size_mode="aspect"))
    assert not bridge.creates and not api.calls


def test_lab_owner_resume_reuses_existing_primary_job(runtime, monkeypatch):
    _, api = runtime
    session = make_lab_session(veyra_user_id=41)
    resumed_job_ids = []

    async def submit_existing_job(**kwargs):
        media_session = repository.get_session(kwargs['session_id'])
        assert media_session.veyra_user_id == kwargs['veyra_user_id'] == 41
        existing = repository.get_job_by_idempotency_key(
            kwargs['idempotency_key'],
            session_id=kwargs['session_id'],
            owner_id=kwargs['veyra_user_id'],
        )
        if existing:
            return images.PreparedImageJob(existing)
        job = GenerationJob(
            id='job_lab_owner_fixture',
            session_id=kwargs['session_id'],
            job_type='image',
            status=JobStatus.generating,
            idempotency_key=kwargs['idempotency_key'],
            trace_id='trace_lab_owner_fixture',
            raw_response_summary={primary.KEY: {'units': {}}},
            created_at='2026-10-24T00:00:00Z',
            updated_at='2026-10-24T00:00:00Z',
        )
        return images.PreparedImageJob(repository.save_job(job))

    async def resume_existing_job(job_id):
        resumed_job_ids.append(job_id)
        job = repository.get_job(job_id)
        if len(resumed_job_ids) == 1:
            return job
        ready = job.model_copy(update={
            'status': JobStatus.ready,
            'provider': 'render_bridge',
            'outputs': [GenerationOutput(id='out_lab_owner_fixture', job_id=job_id, url='/fixture.png')],
        })
        return repository.save_job(ready)

    monkeypatch.setattr(lab, 'submit_image_job', submit_existing_job)
    monkeypatch.setattr(primary, 'resume_primary_job', resume_existing_job)

    first = asyncio.run(lab.run_exploration_session(session.id))
    assert first.status == 'running'
    job_id = first.variants[0].provider_metadata['job_id']
    assert len(repository.list_jobs(session_id=f'ses_{session.id}')) == 1

    resumed = asyncio.run(lab.run_exploration_session(session.id))

    assert resumed.status == 'completed'
    assert resumed.variants[0].asset['job_id'] == job_id
    assert len(repository.list_jobs(session_id=f'ses_{session.id}')) == 1
    assert resumed_job_ids == [job_id, job_id]
    assert api.calls == 0


def test_lab_public_projection_exposes_bridge_wait_state_without_mutating_session(monkeypatch):
    session = make_lab_session()
    session.primary_transport = True
    session.status = 'running'
    session.variants[0].status = 'running'
    session.variants[0].provider_metadata = {'job_id': 'job_fixture', 'primary_transport': True}
    session.progress = {'message': '正在生成第 1/1 张。'}
    stored_message = session.progress['message']
    job_error = SimpleNamespace(code='bridge_execution_unknown')
    monkeypatch.setattr(lab.repository, 'get_job', lambda job_id: SimpleNamespace(
        error=job_error if job_id == 'job_fixture' else None,
    ))

    async def read_direct(function, *args, **kwargs):
        return function(*args, **kwargs)

    monkeypatch.setattr(lab, '_run_lab_sqlite_call', read_direct)
    public = asyncio.run(lab.public_exploration_session_with_bridge_status(session))
    assert public['progress']['message'] == 'Bridge 尚未确认原任务的执行结果，系统正在继续对账。'
    assert session.progress['message'] == stored_message
    job_error.code = 'bridge_codex_turn_timed_out'
    timed_out = asyncio.run(lab.public_exploration_session_with_bridge_status(session))
    assert '600 秒' in timed_out['progress']['message']


@pytest.mark.parametrize("entry", ["direct", "message"])
def test_billing_response_loss_reuses_outputs_and_debit_key_before_ack(runtime, monkeypatch, entry):
    bridge, api = runtime
    debit_keys = []; charged = set(); preflights = []; account = {"balance": 2}
    rule = SimpleNamespace(enabled=True, charge_amount=2, key='fixture_rule', source='fixture')
    async def load_rule(key): return rule
    async def balance(**kwargs):
        preflights.append(kwargs)
        if account["balance"] < kwargs["amount"]:
            raise images.VeyraInsufficientBalance("No balance remains after the first debit")
    async def debit(**kwargs):
        key = kwargs['idempotency_key']; replayed = key in charged
        if not replayed:
            account["balance"] -= kwargs["amount"]
        debit_keys.append(key); charged.add(key)
        if len(debit_keys) == 1:
            raise RuntimeError('simulated loss after idempotent debit')
        return SimpleNamespace(user_id=41, amount=2, balance_after=account['balance'], idempotency_key=key, source='fixture', replayed=replayed)
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: True)
    monkeypatch.setattr(images, '_should_bill_veyra', lambda *args: True)
    monkeypatch.setattr(images, 'load_billing_rule', load_rule)
    monkeypatch.setattr(images, 'ensure_sufficient_balance', balance)
    monkeypatch.setattr(images, 'debit_balance', debit)
    monkeypatch.setattr(images, 'record_veyra_usage', lambda record: None)
    if entry == "message":
        from fastapi.testclient import TestClient
        from app import main

        async def owner(*args, **kwargs):
            return 41

        monkeypatch.setattr(main, "_require_v1_session_access", owner)
        monkeypatch.setattr(main, "_veyra_user_id_from_request", lambda *_: 41)
        sid = main.create_session(main.CreateSessionRequest(project_id="message"), veyra_user_id=41).id
        client = TestClient(main.app)
        path = f"/v1/sessions/{sid}/messages"
        message = {"text": "Landscape", "target": "image", "idempotency_key": "same_order",
                   "preferences": {"provider_preference": "fixture_api"}}
        assert client.post(path, json={**message, "target": "auto"}).json()["job_ids"] == []
        assert not debit_keys and bridge.creates == 0
        job_id, = client.post(path, json=message).json()["job_ids"]
        first = repository.get_job(job_id)
        assert client.post(path, json=message).json()["job_ids"] == [job_id]
        direct = {"session_id": sid, "prompt": message["text"], "idempotency_key": "same_order",
                  **message["preferences"]}
        assert client.post("/v1/image/jobs", json=direct).json()["id"] == job_id
        assert len(debit_keys) == bridge.creates == 1
    else:
        first = asyncio.run(submit(veyra_user_id=41))
    assert first.status == JobStatus.generating and not first.outputs and not bridge.acks
    output_id = first.raw_response_summary[primary.KEY]['outputs'][0]['id']
    assert media_store.output_publication_blocked(output_id)
    with pytest.raises(primary.PrimaryFinalizationInProgress):
        asyncio.run(primary.cancel_primary_job(first.id))
    async def unavailable_rule(key): raise images.VeyraAuthError("temporary billing metadata outage")
    monkeypatch.setattr(images, "load_billing_rule", unavailable_rule)
    resumed = asyncio.run(primary.resume_primary_job(first.id))
    assert resumed.status == JobStatus.ready and resumed.outputs[0].id == output_id
    assert account["balance"] == 0
    assert len(charged) == 1 and len(set(debit_keys)) == 1 and len(debit_keys) == 2
    assert len(preflights) == 1 and bridge.creates == 1 and api.calls == 0 and len(bridge.acks) == 1
    assert not media_store.output_publication_blocked(output_id)


def test_batch_keeps_first_completed_unit_while_second_is_pending(runtime):
    bridge, api = runtime
    original = bridge.create_task
    async def create(payload):
        if bridge.creates == 1: bridge.state = 'queued'
        return await original(payload)
    bridge.create_task = create
    first = asyncio.run(submit(count=2))
    assert first.status == JobStatus.generating and not first.outputs
    first_id = first.raw_response_summary[primary.KEY]['outputs'][0]['id']
    assert media_store.output_publication_blocked(first_id) and not bridge.acks
    bridge.state = 'artifacts_ready'
    done = asyncio.run(primary.resume_primary_job(first.id))
    assert done.status == JobStatus.ready and len(done.outputs) == 2
    assert done.outputs[0].id == first_id and bridge.creates == 2 and not api.calls


@pytest.mark.parametrize("product", ["v1", "lab", "lab_multi"])
@pytest.mark.parametrize("declined", [True, False])
def test_wallet_hold_survives_ticks_and_owner_can_resume(runtime, monkeypatch, product, declined):
    multi = product == "lab_multi"
    if multi:
        product = "lab"
    from app import main
    from app.services import image_recovery as recovery

    calls = []
    funded = False

    async def rule(key):
        return SimpleNamespace(enabled=True, charge_amount=1, key="test", source="test")

    async def preflight(**kwargs):
        pass

    async def debit(**params):
        calls.append(params)
        if not funded:
            if declined:
                raise images.VeyraInsufficientBalance("balance changed")
            raise images.VeyraAuthError("wallet temporarily unavailable")
        return SimpleNamespace(**params, balance_after=0, replayed=False)

    async def owner(*args, **kwargs):
        return 41

    async def context(*args, **kwargs):
        return {"user_id": 41, "is_admin": False}

    monkeypatch.setattr(images, "_should_check_veyra_billing", lambda *a: True)
    monkeypatch.setattr(images, "_should_bill_veyra", lambda *a: True)
    monkeypatch.setattr(images, "load_billing_rule", rule)
    monkeypatch.setattr(images, "ensure_sufficient_balance", preflight)
    monkeypatch.setattr(images, "debit_balance", debit)
    monkeypatch.setattr(images, "record_veyra_usage", lambda record: None)
    monkeypatch.setattr(main, "_require_v1_session_access", owner)
    monkeypatch.setattr(main, "_veyra_history_context", context)

    async def simulate():
        nonlocal funded
        if product == "lab":
            session = make_lab_session(veyra_user_id=41)
            if multi:
                session.variants.append(session.variants[0].model_copy(update={"id": "next", "index_within_style": 2}))
                lab.lab_store.save(session)
            target = await lab.run_exploration_session(session.id)
            tick = recovery._resume_lab
        else:
            target = await submit(count=2, veyra_user_id=41)
            tick = recovery._resume_image
        for _ in range(3):
            await tick(target.id)
        # Simulate a stale continuation that read 'generating' before the pause.
        if product == "lab":
            await lab.run_exploration_session(target.id)
        else:
            await primary.resume_primary_job(target.id)
        assert len(calls) == (1 if declined else 2)
        funded = True
        if product == "lab":
            payload = await main.get_rare_style_explorer_session(target.id, None, "")
            assert payload["session"]["variants"][0]["error"]["detail"]["state"] == "billing_finalization_paused"
        else:
            held = await main.get_image_job(target.id, None, "")
            assert held.error.detail["state"] == "billing_finalization_paused"
        assert len(calls) == (1 if declined else 2)
        if product == "lab":
            with monkeypatch.context() as guard:
                async def refuse(*args, **kwargs):
                    pytest.fail("Confirming payment must not dispatch the session generator")
                guard.setattr(lab, "run_exploration_session", refuse)
                with pytest.raises(main.HTTPException) as wrong:
                    await main.resume_lab_settlement(target.id, None, "", job_id="wrong_job")
                assert wrong.value.status_code == 409
                bound = payload["session"]["variants"][0]["provider_metadata"]["job_id"]
                # A cached media session ID must bind to the same paused child.
                identifier = f"ses_{target.id}" if declined else target.id
                await main.resume_lab_settlement(identifier, None, "", job_id=bound if multi else None)
            saved = lab.lab_store.get(target.id)
            assert not saved.errors
            if multi:
                assert saved.status == "running" and saved.progress["pending"] == 1
                assert [v.status for v in saved.variants] == ["succeeded", "queued"]
                assert runtime[0].creates == 1 and all(p == calls[0] for p in calls)
                with pytest.raises(main.HTTPException) as stale:
                    await main.resume_lab_settlement(target.id, None, "", job_id=bound)
                assert stale.value.status_code == 409
                if declined:
                    # A has settled. Hold B too, then deliver delayed confirmations for A.
                    funded = False
                    await tick(target.id)
                    held = lab.lab_store.get(target.id)
                    assert [v.status for v in held.variants] == ["succeeded", "running"]
                    second = held.variants[1].provider_metadata["job_id"]
                    assert second != bound and len(calls) == 3
                    funded = True
                    for wrong_id in (bound, "", None):
                        with pytest.raises(main.HTTPException) as wrong:
                            await main.resume_lab_settlement(target.id, None, "", job_id=wrong_id)
                        assert wrong.value.status_code == 409
                    from starlette.requests import Request
                    duplicate = Request({"type": "http", "query_string": f"job_id={bound}&job_id={second}".encode()})
                    with pytest.raises(main.HTTPException) as ambiguous:
                        await main.resume_lab_settlement(target.id, duplicate, "", job_id=second)
                    assert ambiguous.value.status_code == 409 and len(calls) == 3
                    # Concurrent confirmations may only settle the original frozen debit once.
                    results = await asyncio.gather(*(
                        main.resume_lab_settlement(target.id, None, "", job_id=second) for _ in range(2)
                    ), return_exceptions=True)
                    assert any(isinstance(result, dict) for result in results)
                    assert all(isinstance(result, dict) or (isinstance(result, main.HTTPException)
                               and result.status_code == 409) for result in results)
                    assert len(calls) == 4 and calls[2] == calls[3]
                    assert [row["reference_id"] for row in calls] == [bound, bound, second, second]
                    assert calls[0]["idempotency_key"] != calls[2]["idempotency_key"]
                    assert not await tick(target.id)
                    assert lab.lab_store.get(target.id).status == "completed" and runtime[0].creates == 2
                    return
                assert not await tick(target.id)
                assert lab.lab_store.get(target.id).status == "completed"
                assert runtime[0].creates == 2 and len(calls) == (3 if declined else 4)
                assert calls[-1] != calls[0]
                return
            assert saved.status == "completed"
        else:
            await main.resume_image_settlement(target.id, None, "")
            assert repository.get_job(target.id).status == JobStatus.ready
        repeat = main.resume_lab_settlement if product == "lab" else main.resume_image_settlement
        with pytest.raises(main.HTTPException) as stale:
            await repeat(target.id, None, "")
        assert stale.value.status_code == 409
        assert not await tick(target.id)
        assert len(calls) == (2 if declined else 3) and all(p == calls[0] for p in calls)
        assert runtime[0].creates == (1 if product == "lab" else 2)
    asyncio.run(simulate())


def test_authenticated_job_poll_is_read_only_and_background_resumes(runtime, monkeypatch):
    from app import main
    from fastapi import HTTPException
    from starlette.requests import Request
    bridge, api = runtime
    bridge.state = 'queued'
    first = asyncio.run(submit())
    bridge.state = 'artifacts_ready'
    req = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    async def deny(*args, **kwargs): raise HTTPException(404)
    monkeypatch.setattr(main, '_require_v1_session_access', deny)
    with pytest.raises(HTTPException): asyncio.run(main.get_image_job(first.id, req, 'fixture'))
    assert repository.get_job(first.id).status == JobStatus.generating and not bridge.acks
    async def allow(*args, **kwargs): return 41
    monkeypatch.setattr(main, '_require_v1_session_access', allow)
    result = asyncio.run(main.get_image_job(first.id, req, 'fixture'))
    assert result.status == JobStatus.generating and not bridge.acks
    from app.services import image_recovery
    assert not asyncio.run(image_recovery._resume_image(first.id))
    result = asyncio.run(main.get_image_job(first.id, req, 'fixture'))
    assert result.status == JobStatus.ready and bridge.creates == 1 and not api.calls


def test_disabled_mode_recovers_owned_task_but_new_mock_stays_legacy(runtime, monkeypatch):
    bridge, api = runtime
    bridge.state = 'queued'
    first = asyncio.run(submit())
    monkeypatch.setattr(primary, 'primary_enabled', lambda product: False)
    bridge.state = 'artifacts_ready'
    assert asyncio.run(primary.resume_primary_job(first.id)).status == JobStatus.ready
    monkeypatch.setitem(images.registry.image_providers, 'mock_image', MockImageProvider())
    mock = asyncio.run(images.create_image_job(session_id='mock', prompt='offline fixture', provider_preference='mock_image', work_intensity='passthrough'))
    assert mock.provider == 'mock_image' and primary.KEY not in mock.raw_response_summary
    assert bridge.creates == 1


def test_bridge_original_write_crash_reuses_reserved_id_and_cached_pixels(runtime, monkeypatch):
    bridge, api = runtime
    original = media_store.ensure_thumbnail
    calls = 0
    def crash_after_original(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1: raise RuntimeError('simulated interruption after original write')
        return original(**kwargs)
    monkeypatch.setattr(media_store, 'ensure_thumbnail', crash_after_original)
    pending = asyncio.run(submit())
    assert pending.status == JobStatus.generating and not pending.outputs
    files = list((media_store.generated_root/pending.id).glob('*.png'))
    assert len(files) == 1 and files[0].read_bytes() == bridge.content
    assert media_store.output_publication_blocked(files[0].stem)
    done = asyncio.run(primary.resume_primary_job(pending.id))
    assert done.status == JobStatus.ready and done.outputs[0].id == files[0].stem
    assert bridge.creates == 1 and not api.calls and len(bridge.acks) == 1


def test_reservation_replay_requires_exact_owner_job_and_bridge_receipt(runtime):
    from app.repositories.output_publication import reserve_output
    args = dict(output_id='out_unpublished_primary', job_id='job_primary', owner_id=41,
                replay_identity='receipt_primary')
    reserve_output(repository.database_path, **args)
    reserve_output(repository.database_path, **args)
    for change in ({'owner_id': 42}, {'job_id': 'other'},
                   {'replay_identity': 'receipt_other'}, {'replay_identity': None}):
        with pytest.raises(ValueError): reserve_output(repository.database_path, **{**args, **change})
    from app.repositories.sqlite_json import connect
    connection = connect(repository.database_path)
    try:
        payload = connection.execute(
            "SELECT payload FROM v1_records WHERE namespace='output_publications' AND record_key=?",
            (args['output_id'],),
        ).fetchone()[0]
    finally:
        connection.close()
    assert 'original_sha256' not in payload and 'replay_identity' in payload


def test_legacy_reservation_without_receipt_identity_cannot_be_replayed(runtime):
    from app.repositories.output_publication import reserve_output
    database_path = repository.database_path
    reserve_output(database_path, output_id='out_legacy_reservation',
                   job_id='job_primary', owner_id=41)
    with pytest.raises(ValueError):
        reserve_output(database_path, output_id='out_legacy_reservation',
                       job_id='job_primary', owner_id=41,
                       replay_identity='receipt_primary')


def test_lab_authenticated_poll_is_read_only_and_background_restores_session(runtime, monkeypatch):
    from app import main
    from starlette.requests import Request
    bridge, api = runtime
    monkeypatch.setattr(PrimaryTransport, '_supported', staticmethod(lambda *args: True))
    bridge.state = 'queued'
    session = make_lab_session()
    first = asyncio.run(lab.run_exploration_session(session.id))
    assert first.status == 'running'
    bridge.state = 'artifacts_ready'
    async def context(*args, **kwargs): return {'user_id': None, 'is_admin': False}
    monkeypatch.setattr(main, '_veyra_history_context', context)
    req = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    bridge.state = 'queued'
    pending = asyncio.run(main.get_rare_style_explorer_session(session.id, req, 'fixture'))
    _assert_lab_response_schema(pending)
    assert pending['session']['status'] == 'running'
    assert 'primary_transport' not in pending['session']['variants'][0]['provider_metadata']
    assert lab.lab_store.get(session.id).variants[0].provider_metadata['primary_transport'] is True
    bridge.state = 'artifacts_ready'
    result = asyncio.run(main.get_rare_style_explorer_session(session.id, req, 'fixture'))
    _assert_lab_response_schema(result)
    assert result["session"]["status"] == "running" and not bridge.acks
    from app.services import image_recovery
    assert not asyncio.run(image_recovery._resume_lab(session.id))
    result = asyncio.run(main.get_rare_style_explorer_session(session.id, req, 'fixture'))
    assert result['session']['status'] == 'completed'
    assert bridge.creates == 1 and api.calls == 0


def test_primary_checkpoints_merge_and_terminal_state_cannot_regress(runtime):
    bridge, _ = runtime
    bridge.state = 'queued'
    job = asyncio.run(submit())
    stale = job.model_copy(deep=True)
    current = job.model_copy(deep=True)
    current.raw_response_summary[primary.KEY]['outputs'] = [{'id': 'private_a', 'job_id': job.id, 'url': '/private'}]
    repository.save_job(current)
    repository.save_job(stale)
    assert repository.get_job(job.id).raw_response_summary[primary.KEY]['outputs'][0]['id'] == 'private_a'
    current.status = JobStatus.canceled
    repository.save_job(current)
    assert repository.save_job(stale).status == JobStatus.canceled
    assert repository.get_job(job.id).status == JobStatus.canceled


def test_lab_owner_cancel_endpoint_latches_session_and_job(runtime, monkeypatch):
    from app import main
    from fastapi import HTTPException
    from starlette.requests import Request
    bridge, api = runtime
    monkeypatch.setattr(PrimaryTransport, '_supported', staticmethod(lambda *args: True))
    monkeypatch.setattr(main.settings, 'veyra_auth_enabled', True)
    bridge.state = 'queued'
    session = make_lab_session(); session.veyra_user_id = 41
    lab.lab_store.save(session)
    running = asyncio.run(lab.run_exploration_session(session.id))
    req = Request({'type': 'http', 'method': 'POST', 'path': '/', 'headers': [], 'query_string': b''})
    async def context(_request, authorization=''): return {'user_id': int(authorization), 'is_admin': False}
    monkeypatch.setattr(main, '_veyra_history_context', context)
    with pytest.raises(HTTPException): asyncio.run(main.cancel_primary_lab_session(session.id, req, '77'))
    assert not bridge.cancels
    response = asyncio.run(main.cancel_primary_lab_session(session.id, req, '41'))
    assert response['session']['status'] == 'failed'
    assert 'primary_transport' not in response['session']
    assert 'board' in response
    _assert_lab_response_schema(response)
    assert bridge.cancels and bridge.creates == 1 and not api.calls
    job = repository.list_jobs()[0]
    assert job.status == JobStatus.canceled
    # Even a stale runner finishing later cannot overwrite owner cancellation.
    running.status = 'completed'
    assert lab.lab_store.save_runner_state(running).status == 'failed'
    bridge.state = 'artifacts_ready'
    assert asyncio.run(lab.run_exploration_session(session.id)).status == 'failed'
    assert not bridge.acks


def test_disabled_mid_batch_resumes_owned_bridge_then_claims_new_api_unit(runtime, monkeypatch, tmp_path):
    bridge, api = runtime
    bridge.state = 'queued'
    pending = asyncio.run(submit(count=2))
    assert bridge.creates == 1 and not api.calls
    bridge.state = 'artifacts_ready'
    monkeypatch.setattr(primary, 'primary_enabled', lambda product: False)
    monkeypatch.setattr(primary, 'transport_for', lambda product: PrimaryTransport(
        PrimarySettings(enabled=False, base_url='http://bridge.invalid', token='fixture-only', state_dir=tmp_path/product), client=bridge))
    done = asyncio.run(primary.resume_primary_job(pending.id))
    assert done.status == JobStatus.ready and len(done.outputs) == 2
    assert bridge.creates == 1 and api.calls == 1 and len(bridge.acks) == 1
    asyncio.run(primary.resume_primary_job(pending.id))
    assert api.calls == 1


def test_lab_cancel_during_cooldown_never_submits_second_variant(runtime, monkeypatch):
    bridge, api = runtime
    monkeypatch.setattr(PrimaryTransport, '_supported', staticmethod(lambda *args: True))
    session = make_lab_session()
    second = session.variants[0].model_copy(update={'id': 'variant_second', 'index_within_style': 2})
    session.variants.append(second)
    session.request.generation_interval_seconds = 1
    lab.lab_store.save(session)
    monkeypatch.setattr(lab, '_cooldown_after_variant', lambda *args, **kwargs: 1)
    original_sleep = asyncio.sleep
    async def cancel_at_cooldown(seconds):
        if seconds == 1:
            saved = lab.lab_store.get(session.id)
            assert saved.variants[0].status == 'succeeded'
            await lab.cancel_primary_exploration_session(session.id)
        else:
            await original_sleep(seconds)
    monkeypatch.setattr(lab.asyncio, 'sleep', cancel_at_cooldown)
    result = asyncio.run(lab.run_exploration_session(session.id))
    assert result.status == 'partial_success'
    assert result.variants[0].status == 'succeeded'
    assert result.variants[1].error.code == 'user_canceled'
    assert len(repository.list_jobs()) == 1 and bridge.creates == 1 and not api.calls


def test_lab_cancel_during_billing_preflight_prevents_first_transport(runtime, monkeypatch):
    bridge, api = runtime
    session = make_lab_session(); session.veyra_user_id = 41
    lab.lab_store.save(session)
    async def load_rule(key): return SimpleNamespace(enabled=True, charge_amount=2, key='fixture', source='fixture')
    async def cancel_before_admission(**kwargs): await lab.cancel_primary_exploration_session(session.id)
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: True)
    monkeypatch.setattr(images, '_should_bill_veyra', lambda *args: True)
    monkeypatch.setattr(images, 'load_billing_rule', load_rule)
    monkeypatch.setattr(images, 'ensure_sufficient_balance', cancel_before_admission)
    result = asyncio.run(lab.run_exploration_session(session.id))
    assert result.status == 'failed' and result.errors[-1].code == 'user_canceled'
    assert bridge.creates == 0 and api.calls == 0
    assert repository.list_jobs()[0].status == JobStatus.canceled


@pytest.mark.parametrize('product', ['v1', 'lab', 'lab_shared_db'])
def test_owner_cancel_cannot_hide_pixels_after_debit_commit_boundary(runtime, monkeypatch, product):
    from app import main
    from fastapi import HTTPException
    from starlette.requests import Request
    bridge, api = runtime
    monkeypatch.setattr(PrimaryTransport, '_supported', staticmethod(lambda *args: True))
    charged = []; entered = asyncio.Event(); release = asyncio.Event()
    async def rule(key): return SimpleNamespace(enabled=True, charge_amount=2, key='fixture', source='fixture')
    async def balance(**kwargs): pass
    async def debit(**kwargs):
        charged.append(kwargs['idempotency_key'])
        entered.set()
        await release.wait()
        return SimpleNamespace(user_id=41, amount=2, balance_after=0, idempotency_key=charged[0], source='fixture', replayed=False)
    async def access(*args, **kwargs): return 41
    async def context(*args, **kwargs): return {'user_id': 41, 'is_admin': False}
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: True)
    monkeypatch.setattr(images, '_should_bill_veyra', lambda *args: True)
    monkeypatch.setattr(images, 'load_billing_rule', rule)
    monkeypatch.setattr(images, 'ensure_sufficient_balance', balance)
    monkeypatch.setattr(images, 'debit_balance', debit)
    monkeypatch.setattr(images, 'record_veyra_usage', lambda record: None)
    monkeypatch.setattr(main, '_require_v1_session_access', access)
    monkeypatch.setattr(main, '_veyra_history_context', context)
    req = Request({'type': 'http', 'method': 'POST', 'path': '/', 'headers': [], 'query_string': b''})
    async def run():
        if product == 'lab_shared_db':
            monkeypatch.setattr(lab, 'lab_store', lab.AlchemyLabStore(database_path=repository.database_path))
        if product.startswith('lab'):
            session = make_lab_session(); session.veyra_user_id = 41; lab.lab_store.save(session)
            task = asyncio.create_task(lab.run_exploration_session(session.id))
        else:
            task = asyncio.create_task(submit(veyra_user_id=41))
        await asyncio.wait_for(entered.wait(), 5)
        job = repository.list_jobs()[0]
        try:
            with pytest.raises(HTTPException) as conflict:
                if product.startswith('lab'): await main.cancel_primary_lab_session(session.id, req, 'fixture')
                else: await main.cancel_primary_image_job(job.id, req, 'fixture')
            assert conflict.value.status_code == 409
        finally:
            release.set()
            await task
        published = repository.get_job(job.id)
        assert published.status == JobStatus.ready and len(published.outputs) == 1
        assert not media_store.output_publication_blocked(published.outputs[0].id)
        if product.startswith('lab'): assert lab.lab_store.get(session.id).status == 'completed'
        assert len(charged) == 1 and bridge.creates == 1 and len(bridge.acks) == 1 and not api.calls
    asyncio.run(run())


def test_public_job_poll_hides_frozen_request_and_private_checkpoints(runtime, monkeypatch):
    from app import main
    from starlette.requests import Request
    job = asyncio.run(submit())
    stored = repository.get_job(job.id)
    state = stored.raw_response_summary[primary.KEY]
    state['request']['prompt_plan']['variables']['internal_local_path'] = '/synthetic/private/source.png'
    state['outputs'][0]['metadata']['private_checkpoint_path'] = '/synthetic/private/checkpoint'
    state['units']['0']['unexpected_private_path'] = '/synthetic/private/route'
    repository.save_job(stored)
    async def allow(*args, **kwargs): return 41
    monkeypatch.setattr(main, '_require_v1_session_access', allow)
    req = Request({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [], 'query_string': b''})
    public = asyncio.run(main.get_image_job(job.id, req, 'fixture'))
    projection = public.raw_response_summary[primary.KEY]
    assert 'request' not in projection and 'outputs' not in projection
    assert 'unexpected_private_path' not in projection['units']['0']
    assert projection['units']['0']['route'] == 'bridge'
    assert '/synthetic/private/' not in public.model_dump_json()
    durable = repository.get_job(job.id).raw_response_summary[primary.KEY]
    assert durable['request']['prompt_plan']['variables']['internal_local_path'] == '/synthetic/private/source.png'
    assert durable['outputs'][0]['metadata']['private_checkpoint_path'] == '/synthetic/private/checkpoint'


def test_lost_debit_response_freezes_all_arguments_across_billing_rule_change(runtime, monkeypatch):
    bridge, api = runtime
    rule = SimpleNamespace(enabled=True, charge_amount=2, key='original_rule', source='original_source')
    calls = []; charged = set(); lookups = []
    async def load(key): lookups.append(key); return rule
    async def balance(**kwargs): pass
    async def debit(**kwargs):
        calls.append(dict(kwargs)); charged.add(kwargs['idempotency_key'])
        if len(calls) == 1: raise RuntimeError('response lost after original charge')
        return SimpleNamespace(user_id=kwargs['user_id'], amount=kwargs['amount'], balance_after=0,
                               idempotency_key=kwargs['idempotency_key'], source=kwargs['source'], replayed=True)
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: True)
    monkeypatch.setattr(images, '_should_bill_veyra', lambda *args: True)
    monkeypatch.setattr(images, 'load_billing_rule', load)
    monkeypatch.setattr(images, 'ensure_sufficient_balance', balance)
    monkeypatch.setattr(images, 'debit_balance', debit)
    monkeypatch.setattr(images, 'record_veyra_usage', lambda record: None)
    pending = asyncio.run(submit(veyra_user_id=41))
    assert pending.status == JobStatus.generating
    frozen = pending.raw_response_summary[primary.KEY]['debit']
    assert frozen == calls[0]
    rule = SimpleNamespace(enabled=False, charge_amount=999, key='new_rule', source='new_source')
    monkeypatch.setattr(images, '_should_check_veyra_billing', lambda request: False)
    done = asyncio.run(primary.resume_primary_job(pending.id))
    assert done.status == JobStatus.ready
    assert calls == [frozen, frozen] and len(charged) == 1 and len(lookups) == 1
    assert frozen == {'user_id': 41, 'amount': 2, 'idempotency_key': f'original_rule:image:{pending.id}',
                      'source': 'original_source', 'reference_id': pending.id}
    assert bridge.creates == 1 and not api.calls and len(bridge.acks) == 1
    assert 'debit' not in primary.public_image_job(done).raw_response_summary[primary.KEY]


def _assert_lab_response_schema(response):
    import json
    from pathlib import Path
    from fastapi.encoders import jsonable_encoder
    jsonschema = pytest.importorskip('jsonschema')
    schema = json.loads(Path('specs/alchemy_lab/rare_style_explorer.schema.json').read_text(encoding='utf-8'))
    jsonschema.Draft202012Validator(schema).validate(jsonable_encoder(response))


@pytest.mark.parametrize('state', ['queued', 'running', 'completed', 'failed', 'partial_success'])
def test_lab_public_projection_preserves_strict_schema_and_private_recovery_flag(runtime, state):
    import json
    from pathlib import Path
    jsonschema = pytest.importorskip('jsonschema')
    session = make_lab_session()
    session.primary_transport = True
    session.status = state
    if state in {'failed', 'partial_success'}:
        session.errors = [lab.ExplorationError(code='user_canceled', message='Canceled by owner', retryable=False)]
        session.variants[0].status = 'failed'
        session.variants[0].error = session.errors[0]
    lab.lab_store.save(session)
    public = lab.public_exploration_session(session)
    assert 'primary_transport' not in public and 'veyra_user_id' not in public
    schema = json.loads(Path('specs/alchemy_lab/rare_style_explorer.schema.json').read_text(encoding='utf-8'))
    jsonschema.Draft202012Validator(schema).validate({'session': public, 'board': lab.comparison_board(session).model_dump(mode='json')})
    assert lab.lab_store.get(session.id).primary_transport is True


def test_v1_native_defaults_preserve_prompt_and_original_request(runtime):
    from app.providers.openai_image import OpenAIGPTImageProvider
    bridge, api = runtime
    _fixture_image(bridge, (1536, 1024))
    job = asyncio.run(submit(quality='high', size='1536x1024', output_format='webp',
                             output_compression=17, background='transparent'))
    assert job.status == JobStatus.ready and not api.calls and bridge.creates == 1
    frozen = primary.frozen_request(job)
    payload = next(iter(bridge.tasks.values()))['request']
    assert payload['prompt'].startswith(OpenAIGPTImageProvider()._render_prompt(frozen.prompt_plan))
    assert "3:2 landscape" in payload['prompt']
    assert payload['parameters'] == {'codex_adapter': 'codex_cli_imagegen_v1',
        'width': 1536, 'height': 1024,
        'image_options': {'schema_version': '1', 'transparent_background': True}}
    assert frozen.prompt_plan.quality == 'high' and frozen.prompt_plan.output_format == 'webp'
    assert frozen.prompt_plan.output_compression == 17 and frozen.prompt_plan.size == '1536x1024'


def test_v1_moderation_uses_codex_native_default(runtime):
    bridge, api = runtime
    job = asyncio.run(submit(moderation='low'))
    assert job.status == JobStatus.ready and bridge.creates == 1 and api.calls == 0
    assert next(iter(bridge.tasks.values()))['request']['parameters'] == {
        'codex_adapter': 'codex_cli_imagegen_v1',
    }
    assert primary.frozen_request(job).prompt_plan.moderation == 'low'


def test_v1_input_fidelity_hint_uses_codex_model_default(runtime):
    bridge, api = runtime

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Keep image fidelity',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.prompt_plan.variables['input_fidelity_required'] = True
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 1 and api.calls == 0
    assert next(iter(bridge.tasks.values()))['request']['parameters'] == {
        'codex_adapter': 'codex_cli_imagegen_v1',
    }


def test_v1_reference_only_asset_plan_reaches_bridge_unchanged(runtime, tmp_path):
    bridge, api = runtime
    path = tmp_path / 'reference.png'
    path.write_bytes(bridge.content)

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use this reference',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.asset_plan = {
            'assets': [{'asset_id': 'ref-1', 'provider_input_mode': 'reference_image',
                        'storage_path': str(path)}],
            'provider_input_plan': {'operation': 'reference_fusion', 'reference_image_count': 1,
                                    'requires_postprocess': False},
        }
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 1 and api.calls == 0
    assert len(bridge.inputs) == 1 and bridge.inputs[0][1] == path.read_bytes()


def test_v1_partial_required_reference_set_uses_api_without_submitting_partial_bridge_inputs(runtime, tmp_path):
    bridge, api = runtime
    present = tmp_path / 'present.png'
    present.write_bytes(bridge.content)
    plan = {
        'assets': [
            {'asset_id': 'present', 'provider_input_mode': 'reference_image',
             'provider_input_required': True, 'storage_path': str(present)},
            {'asset_id': 'missing', 'provider_input_mode': 'reference_image',
             'provider_input_required': True, 'storage_path': str(tmp_path / 'missing.png')},
        ],
        'provider_input_plan': {'operation': 'reference_fusion', 'reference_image_count': 2,
                                'requires_image_reference': True},
    }

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use both required references',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.asset_plan = plan
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 0 and api.calls == 1
    assert not bridge.inputs


def test_v1_reference_plan_count_mismatch_never_submits_extra_bridge_inputs(runtime, tmp_path):
    bridge, api = runtime
    paths = [tmp_path / 'one.png', tmp_path / 'two.png']
    for path in paths:
        path.write_bytes(bridge.content)
    plan = {
        'assets': [
            {'asset_id': str(index), 'provider_input_mode': 'reference_image',
             'provider_input_required': True, 'storage_path': str(path)}
            for index, path in enumerate(paths)
        ],
        'provider_input_plan': {'operation': 'reference_fusion', 'reference_image_count': 1,
                                'requires_image_reference': True},
    }

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use planned references',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.asset_plan = plan
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 0 and api.calls == 1
    assert not bridge.inputs


def test_v1_zero_reference_plan_does_not_admit_unplanned_asset_reference(runtime, tmp_path):
    bridge, api = runtime
    path = tmp_path / 'unplanned.png'
    path.write_bytes(bridge.content)
    plan = {
        'assets': [{'asset_id': 'soft-reference', 'provider_input_mode': 'reference_image',
                    'storage_path': str(path)}],
        'provider_input_plan': {'operation': 'prompt_only', 'reference_image_count': 0,
                                'requires_image_reference': False},
    }

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use the plan exactly',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.asset_plan = plan
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 0 and api.calls == 1
    assert not bridge.inputs


@pytest.mark.parametrize('asset_plan', [
    {'assets': [{'provider_input_mode': 'postprocess_only'}],
     'provider_input_plan': {'requires_postprocess': True}},
    {'assets': [{'provider_input_mode': 'mask_edit_source'}]},
    {'assets': [{'provider_input_mode': 'reference_image', 'provider_input_required': True}],
     'provider_input_plan': {'requires_image_reference': True, 'reference_image_count': 1}},
])
def test_v1_asset_plan_operations_and_missing_refs_remain_gated(runtime, asset_plan):
    bridge, api = runtime

    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use required image inputs',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.asset_plan = asset_plan
        return await images.run_submitted_image_job(prepared.job.id, request)

    job = asyncio.run(run())
    assert job.status == JobStatus.ready and bridge.creates == 0 and api.calls == 1
    assert api.requests[0].asset_plan == asset_plan


def test_unmarked_legacy_ledger_recovers_without_digest_change(runtime):
    bridge, api = runtime
    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Legacy landscape',
            work_intensity='passthrough', provider_preference='fixture_api')
        job, request = prepared.job, prepared.request
        job.raw_response_summary[primary.KEY] = {'request': request.model_dump(mode='json'), 'edit': False, 'units': {}}
        repository.save_job(job)
        unit = primary.primary_request(job, request, 0)
        bridge.state = 'queued'
        async with primary.transport_for('v1') as transport:
            await transport.resolve(unit)
        original_payload = next(iter(bridge.tasks.values()))['request']
        assert 'codex_adapter' not in original_payload['parameters']
        bridge.state = 'artifacts_ready'
        done = await primary.resume_primary_job(job.id)
        assert done.status == JobStatus.ready and bridge.creates == 1 and not api.calls
        assert primary.primary_request(done, primary.frozen_request(done), 0).digest == unit.digest
        assert 'adapter_version' not in done.raw_response_summary[primary.KEY]
    asyncio.run(run())


def test_v1_revision_entry_bridges_exact_source_bytes(runtime):
    from app.schemas import ReviseImageRequest
    bridge, api = runtime
    source = asyncio.run(submit())
    source_bytes = media_store.find_output_file(source.outputs[0].id)[0].read_bytes()
    prepared = asyncio.run(images.submit_revise_image_job(source.id, ReviseImageRequest(
        output_id=source.outputs[0].id, feedback='Make the sky blue', provider_preference='fixture_api')))
    done = asyncio.run(images.run_submitted_image_job(prepared.job.id, prepared.request, edit=True))
    assert done.status == JobStatus.ready and bridge.creates == 2 and not api.calls
    assert len(bridge.inputs) == 1 and bridge.inputs[0][1] == source_bytes
    assert bridge.inputs[0][2] == 'image/png'


@pytest.mark.parametrize('count', [5, 6])
def test_v1_references_preserve_order_and_never_truncate(runtime, tmp_path, monkeypatch, count):
    bridge, api = runtime
    paths = []
    for index in range(count):
        path = tmp_path / f'reference_{index}.png'
        path.write_bytes(bridge.content + bytes([index]))
        paths.append(path)
    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Use all references',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(update={'asset_ids': [str(i) for i in range(count)]})
        monkeypatch.setattr(media_store, 'find_asset_file', lambda asset_id: paths[int(asset_id)])
        done = await images.run_submitted_image_job(prepared.job.id, request)
        assert done.status == JobStatus.ready
        if count == 5:
            assert bridge.creates == 1 and not api.calls
            assert [item[1] for item in bridge.inputs] == [path.read_bytes() for path in paths]
        else:
            assert bridge.creates == 0 and api.calls == 1 and not bridge.inputs
            assert api.requests[0].asset_ids == request.asset_ids
        unit = primary.primary_request(done, primary.frozen_request(done), 0)
        assert len(unit.references) == count
    asyncio.run(run())


def test_mask_operation_remains_a_hard_bridge_gate(runtime):
    bridge, api = runtime
    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Required operation',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        request.prompt_plan.variables['mask'] = True
        done = await images.run_submitted_image_job(prepared.job.id, request)
        assert done.status == JobStatus.ready and not bridge.creates and api.calls == 1
        assert api.requests[0].prompt_plan.variables['mask'] is True
    asyncio.run(run())


@pytest.mark.parametrize("problem", ["foreign", "missing"])
def test_revision_missing_or_foreign_source_never_admits(runtime, problem):
    from app.schemas import ReviseImageRequest
    bridge, api = runtime
    source = asyncio.run(submit())
    prepared = asyncio.run(images.submit_revise_image_job(source.id, ReviseImageRequest(
        output_id=source.outputs[0].id, feedback='Blue sky', provider_preference='fixture_api')))
    if problem == "foreign":
        prepared.request.veyra_user_id = 99
    else:
        media_store.find_output_file(source.outputs[0].id)[0].unlink()
    done = asyncio.run(images.run_submitted_image_job(prepared.job.id, prepared.request, edit=True))
    assert done.status == JobStatus.generating and done.error.code == 'primary_reconciliation_required'
    assert bridge.creates == 1 and not api.calls and not bridge.inputs


def test_optional_variable_controls_use_defaults_but_frozen_request_is_untouched(runtime):
    bridge, api = runtime
    async def run():
        prepared = await images.submit_image_job(session_id='session', prompt='Native controls',
            work_intensity='passthrough', provider_preference='fixture_api')
        request = prepared.request.model_copy(deep=True)
        controls = {'seed': 123, 'input_fidelity': 'high', 'exact_dimensions': True, 'aspect_ratio': '16:9'}
        request.prompt_plan.variables.update(controls)
        done = await images.run_submitted_image_job(prepared.job.id, request)
        assert done.status == JobStatus.ready and bridge.creates == 1 and not api.calls
        assert next(iter(bridge.tasks.values()))['request']['parameters'] == {'codex_adapter': 'codex_cli_imagegen_v1'}
        assert all(primary.frozen_request(done).prompt_plan.variables[key] == value for key, value in controls.items())
    asyncio.run(run())


def test_unknown_checkpoint_version_never_resubmits_or_falls_back(runtime):
    bridge, api = runtime
    bridge.state = 'queued'
    job = asyncio.run(submit())
    job.raw_response_summary[primary.KEY]['adapter_version'] = 'future_adapter'
    repository.save_job(job)
    done = asyncio.run(primary.resume_primary_job(job.id))
    assert done.status == JobStatus.generating and done.error.code == 'primary_reconciliation_required'
    assert bridge.creates == 1 and not api.calls and not bridge.acks


def test_lab_old_bridge_capabilities_keep_original_high_quality_api(runtime):
    bridge, api = runtime
    bridge.native = False
    session = make_lab_session()
    done = asyncio.run(lab.run_exploration_session(session.id))
    assert done.status == 'completed' and bridge.creates == 0 and api.calls == 1
    assert api.requests[0].prompt_plan.quality == 'high'


def test_revision_does_not_duplicate_source_already_in_references(runtime, monkeypatch):
    from app.schemas import ReviseImageRequest
    bridge, api = runtime
    source = asyncio.run(submit())
    path = media_store.find_output_file(source.outputs[0].id)[0]
    prepared = asyncio.run(images.submit_revise_image_job(source.id, ReviseImageRequest(
        output_id=source.outputs[0].id, feedback='Blue sky', provider_preference='fixture_api')))
    prepared.request.asset_ids = ['existing_source']
    monkeypatch.setattr(media_store, 'find_asset_file', lambda asset_id: path)
    done = asyncio.run(images.run_submitted_image_job(prepared.job.id, prepared.request, edit=True))
    assert done.status == JobStatus.ready and len(bridge.inputs) == 1 and bridge.creates == 2 and not api.calls


@pytest.mark.parametrize("via_api", [False, True])
@pytest.mark.parametrize("damage", ["none", "missing", "wrong_unit", "extra_slot", "ledger_missing", "replaced"])
def test_batch_resume_validates_saved_prefix_before_next_unit(runtime, monkeypatch, tmp_path, via_api, damage):
    bridge, api = runtime
    if via_api:
        bridge.error = BridgeError("queue_capacity", status=429)
    resolve = PrimaryTransport.resolve
    async def interrupt_second(transport, unit, **kwargs):
        if bridge.creates == 1:
            raise OSError("interrupted before the next admission")
        return await resolve(transport, unit, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(PrimaryTransport, "resolve", interrupt_second)
        pending = asyncio.run(submit(count=2))
    assert not pending.outputs and pending.status == JobStatus.generating
    saved = pending.raw_response_summary[primary.KEY]["outputs"]
    assert len(saved) == 1
    original_id = saved[0]["id"]
    if damage == "missing":
        media_store.find_output_file(original_id)[0].unlink()
    if damage == "replaced":
        path = media_store.find_output_file(original_id)[0]
        with Image.open(path) as image:
            size = image.size
        Image.new("RGB", size, "magenta").save(path, format="PNG")
    if damage == "wrong_unit":
        saved[0]["metadata"]["primary_provenance"]["execution_key"] = "another-unit"
        repository.save_job(pending)
    if damage == "extra_slot":
        saved.append(dict(saved[0], id="out_foreign"))
        repository.save_job(pending)
    if damage == "ledger_missing":
        monkeypatch.setattr(primary, "transport_for", lambda product: PrimaryTransport(
            PrimarySettings(enabled=True, base_url="http://bridge.invalid", token="fixture-only",
                            state_dir=tmp_path / "empty"), client=bridge))
    resumed = asyncio.run(primary.resume_primary_job(pending.id))
    if damage == "none":
        assert resumed.status == JobStatus.ready and len(resumed.outputs) == 2
        assert resumed.outputs[0].id == original_id
        assert bridge.creates == 2 and api.calls == (2 if via_api else 0)
    else:
        assert resumed.status != JobStatus.ready and not resumed.outputs
        assert not bridge.acks and bridge.creates == 1 and api.calls == int(via_api)
        assert media_store.output_publication_blocked(original_id)


def test_missing_earlier_image_during_last_unit_stops_before_debit(runtime, monkeypatch):
    bridge, api = runtime
    rule = SimpleNamespace(enabled=True, charge_amount=2, key="rule", source="fixture")
    async def load(*args):
        return rule
    async def balance(**kwargs):
        pass
    async def forbidden(**kwargs):
        pytest.fail("a partial image batch cannot be billed")
    monkeypatch.setattr(images, "_should_check_veyra_billing", lambda request: True)
    monkeypatch.setattr(images, "_should_bill_veyra", lambda *args: True)
    monkeypatch.setattr(images, "load_billing_rule", load)
    monkeypatch.setattr(images, "ensure_sufficient_balance", balance)
    monkeypatch.setattr(images, "debit_balance", forbidden)
    resolve = PrimaryTransport.resolve
    async def remove_first(transport, unit, **kwargs):
        if bridge.creates == 1:
            first, = media_store.generated_root.glob("*/*.png")
            first.unlink()
        return await resolve(transport, unit, **kwargs)
    monkeypatch.setattr(PrimaryTransport, "resolve", remove_first)
    pending = asyncio.run(submit(count=2, veyra_user_id=41))
    assert bridge.creates == 2 and not api.calls and not bridge.acks
    assert pending.status != JobStatus.ready and not pending.outputs
    assert len(pending.raw_response_summary[primary.KEY]["outputs"]) == 2


def test_finish_uses_existing_rows_and_requires_every_native_output(runtime, monkeypatch):
    bridge, api = runtime
    async def pause(*args):
        return None
    with monkeypatch.context() as patch:
        patch.setattr(primary, "finish_primary", pause)
        job = asyncio.run(submit(count=2))
    assert job.status == JobStatus.ready and not bridge.acks
    media_store.find_output_file(job.outputs[1].id)[0].unlink()
    calls = []
    original = PrimaryTransport.resolve
    async def observe(*args, **kwargs):
        calls.append(True)
        return await original(*args, **kwargs)
    monkeypatch.setattr(PrimaryTransport, "resolve", observe)
    asyncio.run(primary.resume_primary_job(job.id))
    assert not calls and not bridge.acks and not api.calls
    with primary.transport_for("v1")._db() as db:
        assert db.execute("SELECT count(*) FROM units WHERE image IS NOT NULL").fetchone()[0] == 2


def test_completed_native_outputs_retire_only_duplicate_bytes(runtime):
    import json
    bridge, api = runtime
    job = asyncio.run(submit(count=2))
    transport = primary.transport_for('v1')
    with transport._db() as db:
        rows = db.execute('SELECT state,data,image FROM units').fetchall()
    assert len(rows) == 2
    assert all(row['state'] == 'acked' and row['image'] is None and json.loads(row['data'])['cache_retired'] for row in rows)
    for output in job.outputs:
        native = media_store.find_output_file(output.id)[0]
        assert native.read_bytes() == bridge.content
    asyncio.run(primary.resume_primary_job(job.id))
    assert bridge.creates == 2 and api.calls == 0
    # Deleting native media never revives the already completed execution.
    media_store.find_output_file(job.outputs[0].id)[0].unlink()
    asyncio.run(primary.resume_primary_job(job.id))
    assert bridge.creates == 2 and api.calls == 0


@pytest.mark.parametrize("product", ["v1", "lab"])
@pytest.mark.parametrize("boundary", ["ready", "history", "ack"])
def test_published_batch_restart_without_poll(runtime, monkeypatch, product, boundary):
    from app.services import image_recovery

    bridge, api = runtime
    count = 1 if product == "lab" else 2
    calls = []

    def cut(*args, **kwargs):
        raise asyncio.CancelledError

    def interrupted_history(job):
        if boundary != "ready":
            persist(job)
        cut()

    persist = images._persist_history_records
    async def run():
        with monkeypatch.context() as patch:
            if boundary == "ack":
                patch.setattr(repository, "complete_primary_delivery", cut)
            else:
                patch.setattr(images, "_persist_history_records", interrupted_history)
            with pytest.raises(asyncio.CancelledError):
                if product == "lab":
                    await lab.run_exploration_session(make_lab_session().id)
                else:
                    await submit(count=count)
        job, = repository.list_jobs()
        assert job.status == JobStatus.ready and len(job.outputs) == count
        assert len(bridge.acks) == (count if boundary == "ack" else 0)
        assert len(media_store.list_history_records()) == (0 if boundary == "ready" else count)
        monkeypatch.setattr(images, "debit_balance", lambda **kw: calls.append(kw))
        for _ in range(2):
            repository.recover_interrupted_jobs()
            await image_recovery.start()
            try:
                await asyncio.gather(*list(image_recovery.tasks.tasks.values()))
            finally:
                await image_recovery.tasks.close()
            assert len(bridge.acks) == bridge.creates == count and api.calls == 0 and not calls
            assert not repository.get_job(job.id).raw_response_summary[primary.KEY].get("delivery_pending")
            records = media_store.list_history_records()
            assert {row["id"] for row in records} == {item.id for item in job.outputs}
            if product == "lab":
                assert records[0].get("alchemy_lab")
                assert lab.lab_store.get("lab_test").status == "completed"
        if product == "v1":
            assert len(media_store.history_file.read_text(encoding="utf-8").splitlines()) == count

    asyncio.run(asyncio.wait_for(run(), 15))


def test_failed_ack_keeps_duplicate_until_native_resume(runtime, monkeypatch):
    bridge, api = runtime
    original = bridge.accept_registered_receipt
    async def lost(*args, **kwargs):
        raise BridgeError('bridge_unreachable')
    monkeypatch.setattr(bridge, 'accept_registered_receipt', lost)
    job = asyncio.run(submit())
    assert job.status == JobStatus.ready
    transport = primary.transport_for('v1')
    with transport._db() as db:
        assert db.execute('SELECT image FROM units').fetchone()[0] is not None
    monkeypatch.setattr(bridge, 'accept_registered_receipt', original)
    asyncio.run(primary.resume_primary_job(job.id))
    with transport._db() as db:
        assert db.execute('SELECT image FROM units').fetchone()[0] is None
    assert bridge.creates == 1 and api.calls == 0


def test_native_batch_ack_maintenance_retires_without_product_resume(runtime, monkeypatch):
    import json
    bridge, api = runtime
    original = bridge.accept_registered_receipt
    async def lost(*args, **kwargs):
        raise BridgeError('bridge_unreachable')
    monkeypatch.setattr(bridge, 'accept_registered_receipt', lost)
    job = asyncio.run(submit(count=2))
    assert job.status == JobStatus.ready
    transport = primary.transport_for('v1')
    with transport._db() as db:
        rows = db.execute('SELECT data,image FROM units').fetchall()
    assert len(rows) == 2 and all(row['image'] is not None for row in rows)
    assert all(json.loads(row['data']).get('registration_ref') for row in rows)
    monkeypatch.setattr(bridge, 'accept_registered_receipt', original)
    asyncio.run(transport.reconcile_pending())
    with transport._db() as db:
        rows = db.execute('SELECT state,image FROM units').fetchall()
    assert all(row['state'] == 'acked' and row['image'] is None for row in rows)
    assert bridge.creates == 2 and api.calls == 0
    assert all(media_store.find_output_file(output.id)[0].read_bytes() == bridge.content for output in job.outputs)


@pytest.mark.parametrize("product", ["v1", "lab"])
def test_startup_finishes_batch_without_browser_poll(runtime, monkeypatch, product):
    from app import main
    monkeypatch.setattr(main, "_v3_browse_compute", None)
    monkeypatch.setattr(main, "_write_v3_local_runtime_descriptor", lambda: None)
    monkeypatch.setattr(main, "_recover_v3_interrupted_project_planning_operations", lambda: 0)
    monkeypatch.setattr(main, "_recover_v3_interrupted_background_generations", lambda: 0)
    bridge, api = runtime
    bridge.error = BridgeError("queue_capacity", status=429)
    resolve = PrimaryTransport.resolve

    async def stop_before_second(transport, unit, **kwargs):
        if api.calls:
            raise asyncio.CancelledError
        return await resolve(transport, unit, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(PrimaryTransport, "resolve", stop_before_second)
        with pytest.raises(asyncio.CancelledError):
            if product == "lab":
                session = make_lab_session()
                session.variants.append(session.variants[0].model_copy(update={"id": "second", "index_within_style": 2}))
                lab.lab_store.save(session)
                asyncio.run(lab.run_exploration_session(session.id))
            else:
                asyncio.run(submit(count=2))
    assert api.calls == 1
    first = next(j for j in repository.list_jobs() if j.raw_response_summary[primary.KEY].get("outputs"))
    original = first.raw_response_summary[primary.KEY]["outputs"][0]["id"]
    original_bytes = media_store.find_output_file(original)[0].read_bytes()

    async def boot():
        async with main.app.router.lifespan_context(main.app):
            for _ in range(100):
                if product == "lab":
                    if lab.lab_store.get(session.id).status == "completed":
                        break
                elif repository.get_job(first.id).status == JobStatus.ready:
                    break
                await asyncio.sleep(0.02)
            else:
                pytest.fail("startup did not complete the original batch")
    asyncio.run(boot())
    asyncio.run(boot())
    assert api.calls == 2
    assert repository.get_job(first.id).outputs[0].id == original
    assert media_store.find_output_file(original)[0].read_bytes() == original_bytes
    assert sum(len(job.outputs) for job in repository.list_jobs()) == 2


@pytest.mark.parametrize("cancel", [True, False])
def test_restart_between_multi_image_admission_and_first_worker(runtime, cancel):
    from app.services import image_recovery

    bridge, api = runtime
    prepared = asyncio.run(images.submit_image_job(session_id="offline", prompt="two views", count=2,
        provider_preference="fixture_api", work_intensity="passthrough"))
    job = prepared.job
    assert "submission" not in primary.public_image_job(job).raw_response_summary[primary.KEY]
    if cancel:
        asyncio.run(primary.cancel_primary_job(job.id))
    assert asyncio.run(image_recovery._resume_image(job.id)) is False
    final = repository.get_job(job.id)
    assert final.status == (JobStatus.canceled if cancel else JobStatus.ready)
    assert bridge.creates == (0 if cancel else 2) and not api.calls


def test_lost_api_reply_has_no_automatic_retry(runtime):
    from app.services import image_recovery

    bridge, api = runtime
    bridge.error = BridgeError("queue_capacity", status=429)
    api.fail = True
    job = asyncio.run(submit(count=2))
    assert job.error.code == "api_execution_unknown"
    api.fail = False
    assert asyncio.run(image_recovery._resume_image(job.id)) is False
    assert api.calls == 1 and not repository.get_job(job.id).outputs
