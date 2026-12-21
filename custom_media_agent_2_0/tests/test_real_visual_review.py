from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.repositories.memory import utc_now
from app.schemas import ImageJob, ImageOutput, ImagePromptPlan
from app.services import visual_review_agent as vision
from app.services.output_review import review_image_job


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, 'settings', replace(settings, output_review_agent_enabled=True,
        llm_gateway_api_key='offline-key', llm_gateway_base_url='https://vision.invalid/v1',
        output_review_agent_model=None, claude_orchestrator_multimodal_model='gpt-test-vision',
        claude_orchestrator_model='gpt-test-vision', claude_orchestrator_fallback_models=(),
        claude_orchestrator_fallback_model=None, storage_dir=tmp_path))
    path = tmp_path / 'output.png'
    Image.new('RGB', (80, 120), 'blue').save(path)
    now = utc_now()
    output = ImageOutput(output_id='out_review', job_id='job_review', url='/api/v2/outputs/out_review/download',
                         metadata={'live': True, 'storage_path': str(path)}, created_at=now)
    return ImageJob(job_id='job_review', run_id='run_review', status='completed', provider_id='render_bridge',
                    model='image', prompt_plan=ImagePromptPlan(plan_id='plan', mode='smart_enhance',
                    prompt='A blue product photograph', negative_prompt='watermark'), outputs=[output],
                    created_at=now, updated_at=now)


@pytest.mark.parametrize("stage", ["baseline", "vision"])
def test_optional_review_outage_preserves_published_job(job, monkeypatch, stage):
    from app.services import generation
    pending = review_image_job(job)
    saved = []
    monkeypatch.setattr(generation.repository, "get_image_job", lambda key: pending)
    monkeypatch.setattr(generation.repository, "save_image_job", lambda value: saved.append(value) or value)
    monkeypatch.setattr(generation, "persist_image_job_history", lambda value: None)
    monkeypatch.setattr(generation.task_queue, "persist_claimed_operation", lambda op, **kwargs: op())
    def fail(*args):
        raise RuntimeError("offline reviewer unavailable")
    if stage == "baseline":
        monkeypatch.setattr(generation, "review_image_job", fail)
        result = generation._save_job_unfenced(job)
    else:
        async def fail_vision(*args):
            fail()
        monkeypatch.setattr(vision, "review_generated_job", fail_vision)
        result = asyncio.run(generation.finish_image_review(pending))
    assert saved == [result] and result.status == "completed"
    assert result.outputs[0].output_id == job.outputs[0].output_id
    assert result.outputs[0].review.analysis_mode == "vision_unavailable"
    assert result.outputs[0].review.decision != "pass"
    assert asyncio.run(generation.finish_image_review(result)) is result
    assert len(saved) == 1


def install_response(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(vision, '_http_client', lambda timeout: original(transport=httpx.MockTransport(handler), timeout=timeout))


def reply(verdict=None):
    data = json.dumps(verdict or {'decision': 'pass', 'references_match': True,
                                 'notes': ['Visible result meets the request.'], 'issues': []})
    return httpx.Response(200, json={'status': 'completed', 'output': [{'type': 'message', 'content': [
                                    {'type': 'output_text', 'text': data}]}],
                                    'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': data}],
                                    'choices': [{'finish_reason': 'stop', 'message': {'content': data}}]})


@pytest.mark.parametrize(("profile", "typography_verdict", "expected_risk"), [
    ("image_led", False, "typography_design_mismatch"),
    ("image_led", None, "typography_design_unverified"),
    ("type_led", True, None),
    (None, None, None),
])
def test_designed_copy_needs_a_separate_pixel_verdict(job, monkeypatch, profile, typography_verdict, expected_risk):
    if profile:
        job.prompt_plan.user_variables = {"typography_design_profile": profile}

    def handler(request):
        parts = json.loads(request.content)["input"][0]["content"]
        assert ('"typography_design_matches"' in parts[0]["text"]) == bool(profile)
        if profile:
            assert '"typography_design_matches":null' in parts[0]["text"]
        if profile == "type_led":
            assert "Honor the requested dominant lettering" in parts[0]["text"]
        verdict = {"decision": "pass", "references_match": True, "notes": ["Copy is spelled correctly."], "issues": []}
        if typography_verdict is not None:
            verdict["typography_design_matches"] = typography_verdict
        return reply(verdict)

    install_response(monkeypatch, handler)
    reviewed = asyncio.run(vision.review_generated_job(review_image_job(job)))
    result, = reviewed.outputs
    assert result.url == job.outputs[0].url
    assert reviewed.status == "completed"
    assert result.review.decision == ("needs_review" if expected_risk else "pass")
    if expected_risk:
        assert expected_risk in result.review.detected_risks
        assert any("文字排版" in line for line in result.review.revision_directives)


def test_text_only_poster_checks_layout_and_retains_reviewed_image(job, monkeypatch):
    from app.services.reference_delivery import build_reference_delivery_contract

    brief = 'Poster for a dessert course. Show the headline and price exactly, use a two-column list, and reserve a blank white QR code area.'
    contract = build_reference_delivery_contract({'user_prompt': brief, 'uploaded_assets': []})
    assert contract['information_dense']
    assert contract['acceptance']['requires_source_text_evidence'] is False
    job.prompt_plan.user_variables = {'user_prompt': brief, 'reference_delivery': contract}
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        return reply({'decision': 'needs_review', 'references_match': True, 'notes': [],
                      'issues': ['The reserved QR area is missing.']})

    install_response(monkeypatch, handler)
    reviewed = asyncio.run(vision.review_generated_job(review_image_job(job)))
    parts = requests[0]['input'][0]['content']
    assert parts[1]['image_url'].startswith('data:image/png;base64,')
    review_prompt = parts[0]['text']
    assert brief in review_prompt
    assert all(requirement in review_prompt for requirement in ('information hierarchy', 'whitespace', 'QR area'))
    assert reviewed.status == 'completed'
    assert reviewed.outputs[0].url == job.outputs[0].url
    assert reviewed.outputs[0].review.analysis_mode == 'vision_model'
    assert reviewed.outputs[0].review.decision == 'needs_review'
    assert 'source_text_evidence_missing' not in reviewed.outputs[0].review.detected_risks
    assert 'The reserved QR area is missing.' in reviewed.outputs[0].review.revision_directives


def test_review_follows_brain_queue_astra_first_and_reuses_valid_needs_review(job, monkeypatch):
    from app.services.model_routing import visual_review_models
    monkeypatch.setattr(vision, 'settings', replace(vision.settings,
        default_agent_model='gpt-old-default', output_review_agent_model='gpt-old-override',
        claude_orchestrator_model='claude-test', claude_orchestrator_multimodal_model='claude-test',
        claude_orchestrator_fallback_models=('gpt-last', 'kimi-test', 'claude-test'),
        claude_orchestrator_fallback_model='gpt-last'))
    assert visual_review_models(vision.settings) == ['gpt-6.3-astra', 'claude-test', 'kimi-k3']
    calls = []
    def handler(request):
        data = json.loads(request.content)
        calls.append(data)
        if data['model'] == 'gpt-6.3-astra':
            return httpx.Response(503)
        return reply({'decision': 'needs_review', 'references_match': True, 'notes': [], 'issues': ['Visible crop differs.']})
    install_response(monkeypatch, handler)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    review = result.outputs[0].review
    assert [item['model'] for item in calls] == ['gpt-6.3-astra', 'claude-test']
    assert calls[0]['input'][0]['content'][1]['type'] == 'input_image'
    assert calls[1]['messages'][0]['content'][1]['type'] == 'image'
    assert review.decision == 'needs_review' and review.model == 'claude-test'
    assert [item['outcome'] for item in review.model_attempts] == ['failed', 'accepted']
    assert asyncio.run(vision.review_generated_job(result)) == result
    assert len(calls) == 2


def test_astra_and_claude_completion_reasons_are_safe_and_kimi_remains_last(job, monkeypatch):
    monkeypatch.setattr(vision, 'settings', replace(vision.settings,
        claude_orchestrator_model='claude-test', claude_orchestrator_multimodal_model='claude-test',
        claude_orchestrator_fallback_models=('kimi-test', 'gpt-last')))
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        model = payload['model']
        calls.append(model)
        if request.url.path.endswith('/messages'):
            assert payload['max_tokens'] == 2048
            return httpx.Response(200, json={'stop_reason': 'max_tokens',
                'usage': {'input_tokens': 1200, 'output_tokens': 1024,
                    'output_tokens_details': {'thinking_tokens': 900}},
                'content': [{'type': 'text', 'text': 'PRIVATE_RESPONSE_TEXT'}]})
        if model == 'gpt-6.3-astra':
            assert payload['max_output_tokens'] == 2048
            return httpx.Response(200, json={'status': 'incomplete',
                'usage': {'input_tokens': 1200, 'output_tokens': 1024,
                          'output_tokens_details': {'reasoning_tokens': 900}},
                'output_text': 'PRIVATE_RESPONSE_TEXT'})
        assert payload['max_tokens'] == 1024
        return reply()

    install_response(monkeypatch, handler)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    review = result.outputs[0].review
    assert calls == ['gpt-6.3-astra', 'claude-test', 'kimi-k3']
    assert review.analysis_mode == 'vision_model' and review.model == 'kimi-k3'
    assert review.model_attempts[:2] and all('failure_code' in attempt for attempt in review.model_attempts[:2])
    assert [attempt['failure_code'] for attempt in review.model_attempts[:2]] == [
        'review_incomplete', 'review_incomplete',
    ]
    assert [attempt['provider_reason'] for attempt in review.model_attempts[:2]] == ['incomplete', 'max_tokens']
    assert review.model_attempts[1]['provider_usage'] == {
        'input_tokens': 1200, 'output_tokens': 1024, 'thinking_tokens': 900,
    }
    assert review.model_attempts[0]['provider_usage'] == {
        'input_tokens': 1200, 'output_tokens': 1024, 'reasoning_tokens': 900,
    }
    assert 'PRIVATE_RESPONSE_TEXT' not in json.dumps(review.model_attempts)


def test_visual_review_uses_persisted_worker_queue_as_single_authority(tmp_path, monkeypatch):
    from app.services import runtime_model_settings
    from app.services.model_routing import AISELF_WOKEY_CLAUDE_MODEL, visual_review_models

    worker_settings = replace(runtime_model_settings.settings, data_dir=tmp_path,
        llm_gateway_base_url='https://aiself.vip/v1',
        claude_orchestrator_model='claude-sonnet-5-5',
        claude_orchestrator_multimodal_model='claude-sonnet-5-5',
        claude_orchestrator_fallback_models=('environment-only-model', 'gpt-6.1-sol'))
    monkeypatch.setattr(runtime_model_settings, 'settings', worker_settings)
    runtime_model_settings.runtime_model_settings_path().write_text(json.dumps({
        'claude_orchestrator_fallback_models': ['kimi-k3', 'gpt-6.1-sol'],
    }), encoding='utf-8')

    runtime_model_settings.apply_persisted_runtime_model_settings()

    assert visual_review_models(worker_settings) == [
        'gpt-6.3-astra', AISELF_WOKEY_CLAUDE_MODEL, 'kimi-k3',
    ]


@pytest.mark.parametrize('status', [401, 403])
def test_review_authorization_failure_does_not_rotate_models(job, monkeypatch, status):
    monkeypatch.setattr(vision, 'settings', replace(vision.settings, claude_orchestrator_fallback_models=('gpt-last',)))
    calls = []
    install_response(monkeypatch, lambda request: calls.append(request) or httpx.Response(status))
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert len(calls) == 1
    assert result.outputs[0].review.analysis_mode == 'vision_unavailable'
    assert result.outputs[0].url == job.outputs[0].url


@pytest.mark.parametrize('spent', [100.0, 300.0])
def test_review_candidates_share_one_budget(job, monkeypatch, spent):
    monkeypatch.setattr(vision, 'settings', replace(vision.settings, claude_orchestrator_fallback_models=('gpt-last',)))
    now = [100.0]
    monkeypatch.setattr(vision.time, 'perf_counter', lambda: now[0])
    calls = []
    async def request(content, model, *, timeout, field_count=0):
        calls.append((model, timeout))
        if len(calls) == 1:
            now[0] += spent
            raise httpx.ConnectError('offline upstream')
        return vision.VisionVerdict(decision='pass', references_match=True, notes=[], issues=[])
    monkeypatch.setattr(vision, '_request_verdict', request)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert [timeout for _, timeout in calls] == ([100.0, 100.0] if spent == 100 else [100.0])
    assert result.outputs[0].review.elapsed_ms == spent * 1000
    assert len(result.outputs[0].review.model_attempts) == len(calls)


def test_total_deadline_records_inflight_model_without_calling_next(job, monkeypatch):
    monkeypatch.setattr(vision, 'settings', replace(vision.settings, claude_orchestrator_fallback_models=('gpt-last',)))
    original_timeout = asyncio.timeout
    monkeypatch.setattr(vision.asyncio, 'timeout', lambda seconds: original_timeout(0.01))
    calls = []
    async def request(content, model, *, timeout, field_count=0):
        calls.append(model)
        await asyncio.sleep(2)
    monkeypatch.setattr(vision, '_request_verdict', request)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert calls == ['gpt-6.3-astra']
    review = result.outputs[0].review
    assert review.failure_code == 'review_timeout'
    assert review.model_attempts[0]['model'] == 'gpt-6.3-astra'
    assert review.model_attempts[0]['failure_class'] == 'TimeoutError'


def test_user_acceptance_and_actual_reference_contract_are_explicit(job):
    job.prompt_plan.user_variables.update(user_prompt='An adult portrait with only the left shoulder visible',
        generation_prompt='Provider context containing an automatically retrieved illustrative case',
        primary_case_id='automatically-retrieved-case', template_lock_enabled=False, template_lock_contract=None)
    content = vision._review_content(job.outputs[0], job)
    instruction, request = content[0]['text'].split('\n', 1)
    data = json.loads(request)
    assert data['user_request'] == job.prompt_plan.user_variables['user_prompt']
    assert data['generation_context'] == job.prompt_plan.user_variables['generation_prompt']
    assert data['explicit_template_lock'] is False and data['reference_image_count'] == 0
    assert 'Do not flag an absent case image' in instruction
    assert 'not exact measurements' in instruction
    job.prompt_plan.user_variables.update(template_lock_enabled=True, template_lock_contract={'locked_case_id': 'selected-case'})
    data = json.loads(vision._review_content(job.outputs[0], job)[0]['text'].split('\n', 1)[1])
    assert data['explicit_template_lock'] is True


def test_history_reads_current_canonical_review_without_rewriting_history(job, tmp_path, monkeypatch):
    from app.repositories.memory import InMemoryV2Repository
    from app.services import image_history as history
    repo = InMemoryV2Repository(database_path=tmp_path / 'canonical.sqlite3')
    monkeypatch.setattr(history, 'repository', repo)
    monkeypatch.setattr(history, 'settings', replace(settings, image_history_path=tmp_path / 'history.jsonl',
        persist_image_history=True, veyra_auth_enabled=False))
    monkeypatch.setattr(history, 'list_favorite_ids', lambda **kwargs: set())
    pending = review_image_job(job)
    repo.save_image_job(pending)
    history.persist_image_job_history(pending)
    original_history = history.settings.image_history_path.read_bytes()
    review = pending.outputs[0].review.model_copy(update={'analysis_mode': 'vision_model', 'decision': 'needs_review',
        'model': 'claude-test', 'revision_directives': ['Visible shoulder differs from the request.']})
    completed = pending.model_copy(update={'outputs': [pending.outputs[0].model_copy(update={'review': review})]})
    repo.save_image_job(completed)
    page = history.list_image_history(limit=1, include_all=True)
    assert page.items[0].review == review
    assert page.items[0].url == job.outputs[0].url
    assert history.get_prepared_image_history_item(job.outputs[0].output_id).review == review
    assert history.settings.image_history_path.read_bytes() == original_history
    foreign = completed.outputs[0].model_copy(update={'metadata': {**completed.outputs[0].metadata, 'veyra_user_id': 9}})
    repo.save_image_job(completed.model_copy(update={'outputs': [foreign]}))
    assert history.list_image_history(limit=1, include_all=True).items[0].review is None


def test_real_pixels_one_request_reused_and_bytes_unchanged(job, monkeypatch):
    original = Path(job.outputs[0].metadata['storage_path']).read_bytes()
    job.prompt_plan.user_variables['generation_prompt'] = 'Final compiled blue product with preserved label'
    requests = []
    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        content = payload['input'][0]['content']
        assert content[1]['image_url'].startswith('data:image/png;base64,')
        assert payload['model'] == 'gpt-6.3-astra'
        assert 'watermark' in content[0]['text']
        assert job.prompt_plan.user_variables['generation_prompt'] in content[0]['text']
        return reply()
    install_response(monkeypatch, handler)
    pending = review_image_job(job)
    assert pending.outputs[0].review.analysis_mode == 'vision_pending'
    reviewed = asyncio.run(vision.review_generated_job(pending))
    assert reviewed.outputs[0].review.analysis_mode == 'vision_model'
    assert reviewed.outputs[0].review.decision == 'pass'
    assert reviewed.outputs[0].review.model == 'gpt-6.3-astra'
    assert reviewed.outputs[0].review.elapsed_ms >= 0
    assert asyncio.run(vision.review_generated_job(reviewed)) == reviewed
    assert review_image_job(reviewed).outputs[0].review == reviewed.outputs[0].review
    assert len(requests) == 1
    assert reviewed.outputs[0].url == job.outputs[0].url
    assert Path(job.outputs[0].metadata['storage_path']).read_bytes() == original


@pytest.mark.parametrize('failure', ['timeout', 'invalid_json', 'invalid_shape', 'refusal'])
def test_unavailable_never_hides_output_or_retries(job, monkeypatch, failure):
    calls = []
    def handler(request):
        calls.append(request)
        if failure == 'timeout':
            raise httpx.ReadTimeout('offline timeout', request=request)
        if failure == 'refusal':
            return httpx.Response(200, json={'output': [{'type': 'refusal'}], 'stop_reason': 'refusal', 'choices': [{'message': {'refusal': 'no'}, 'finish_reason': 'stop'}]})
        if failure == 'invalid_shape':
            return httpx.Response(200, json={'choices': [None]})
        return httpx.Response(200, json={'choices': [{'message': {'content': '{}'}, 'finish_reason': 'stop'}]})
    install_response(monkeypatch, handler)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert result.status == 'completed'
    assert result.outputs[0].url == job.outputs[0].url
    assert result.outputs[0].review.analysis_mode == 'vision_unavailable'
    assert result.outputs[0].review.decision == 'needs_review'
    assert [json.loads(call.content)['model'] for call in calls] == (
        ['gpt-6.3-astra'] if failure == 'refusal' else ['gpt-6.3-astra', 'claude-sonnet-5-5', 'kimi-k3']
    )


def test_missing_reference_cannot_be_reported_visually_verified(job, monkeypatch):
    job.prompt_plan.user_variables['provider_input_plan'] = {'requires_image_reference': True, 'reference_image_count': 1}
    install_response(monkeypatch, lambda request: pytest.fail('missing required image must not produce a partial review'))
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert result.outputs[0].review.decision == 'retry_recommended'
    assert result.outputs[0].review.analysis_mode == 'vision_unavailable'
    assert 'reference_adherence_unverified' in result.outputs[0].review.detected_risks


def test_reference_pixels_and_ownership(job, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from app.services import uploaded_assets
    path = tmp_path / 'reference.png'
    Image.new('RGB', (1400, 900), 'green').save(path)
    job.prompt_plan.user_variables['provider_input_plan'] = {'requires_image_reference': True, 'reference_image_count': 1}
    job.outputs[0].metadata['input_images'] = [{'asset_id': 'asset_ref', 'role': 'product', 'reference_mode': 'preserve'}]
    monkeypatch.setattr(uploaded_assets, 'get_uploaded_asset', lambda identity: SimpleNamespace(asset_id=identity, veyra_user_id=job.veyra_user_id))
    monkeypatch.setattr(uploaded_assets, 'uploaded_asset_path', lambda identity: path)
    def handler(request):
        content = json.loads(request.content)['input'][0]['content']
        assert len([x for x in content if x['type'] == 'input_image']) == 2
        assert content[-1]['image_url'].startswith('data:image/jpeg;base64,')
        return reply()
    install_response(monkeypatch, handler)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert result.outputs[0].review.decision == 'pass'
    assert 'reference_adherence_unverified' not in result.outputs[0].review.detected_risks
    monkeypatch.setattr(uploaded_assets, 'get_uploaded_asset', lambda identity: SimpleNamespace(asset_id=identity, veyra_user_id=999))
    denied = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert denied.outputs[0].review.analysis_mode == 'vision_unavailable'


def test_source_evidence_guard_survives_model_pass(job, monkeypatch):
    job.prompt_plan.user_variables['reference_delivery'] = {'acceptance': {
        'requires_pixel_review': True, 'requires_source_text_evidence': True, 'source_text_evidence_ready': False}}
    install_response(monkeypatch, lambda request: reply())
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert result.outputs[0].review.analysis_mode == 'vision_model'
    assert result.outputs[0].review.decision == 'needs_review'
    assert 'source_text_evidence_missing' in result.outputs[0].review.detected_risks


@pytest.mark.parametrize('verified,ready,expected', [(['price','date'],True,'pass'), (['price'],True,'needs_review'),
    (['price','invented'],True,'needs_review'), (['price','date'],False,'needs_review')])
def test_only_complete_explicit_source_evidence_clears_text_guard(job, monkeypatch, verified, ready, expected):
    job.prompt_plan.user_variables['reference_delivery'] = {'acceptance': {
        'requires_pixel_review': True, 'requires_source_text_evidence': True, 'source_text_evidence_ready': ready,
        'required_field_ids': ['price', 'date']}, 'source_evidence': [
        {'field_id':'price','value':'12','required':True}, {'field_id':'date','value':'Monday','required':True}]}
    install_response(monkeypatch, lambda request: reply({'decision':'pass','references_match':True,'notes':[], 'issues':[],
                                                       'verified_source_fields':verified}))
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert result.outputs[0].review.decision == expected
    assert 'invented' not in result.outputs[0].review.verified_source_fields


@pytest.mark.parametrize('lose_claim', [False, True])
def test_pending_projection_lock_free_review_and_checkpoint_recovery(job, monkeypatch, tmp_path, lose_claim):
    from app.repositories import repository
    from app.schemas import CreativeRun
    from app.services import generation, task_queue, image_history
    monkeypatch.setattr(image_history, 'settings', replace(settings, image_history_path=tmp_path / 'history/image_history.jsonl'))
    monkeypatch.setattr(task_queue, 'settings', replace(settings, task_queue_db_path=tmp_path / 'queue.sqlite3'))
    task_queue.initialize_task_queue()
    repository.reset()
    pending = review_image_job(job)
    running = job.model_copy(update={'status': 'running', 'outputs': []})
    run = CreativeRun(run_id=job.run_id, status='generating', mode='smart_enhance', intent_summary='test',
                      trace_id='trace', generation_jobs=[running], created_at=utc_now(), updated_at=utc_now())
    task_queue.enqueue_creative_task(kind='creative_run', request_payload={'user_prompt': 'test'}, queued_run=run)
    claim = task_queue.claim_next_task('review-worker')
    calls = []
    def handler(request):
        calls.append(request)
        # This write would fail if the HTTP callback still held BEGIN IMMEDIATE.
        with task_queue._connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.rollback()
        snapshot = task_queue.get_run_snapshot(job.run_id)
        assert snapshot.status == 'reviewing'
        assert snapshot.generation_jobs[0].outputs[0].url == job.outputs[0].url
        if lose_claim:
            with task_queue._connect() as connection:
                connection.execute("UPDATE v2_tasks SET claim_token = 'replacement' WHERE run_id = ?", (job.run_id,))
        return reply()
    install_response(monkeypatch, handler)
    with task_queue.claimed_task(claim):
        task_queue.persist_claimed_operation(lambda: repository.save_image_job(pending), on_persisted=task_queue.checkpoint_completed_generation)
        checkpoint = task_queue.get_success_checkpoint()
        restored = task_queue.restore_success_checkpoint(checkpoint)
        if lose_claim:
            with pytest.raises(task_queue.StaleTaskClaim):
                asyncio.run(generation.finish_run_reviews(restored))
            assert repository.get_image_job(job.job_id).outputs[0].review.analysis_mode == 'vision_pending'
            assert len(calls) == 1
            return
        finished = asyncio.run(generation.finish_run_reviews(restored))
        assert finished.generation_jobs[0].outputs[0].review.analysis_mode == 'vision_model'
        checkpoint = task_queue.get_success_checkpoint()
        assert checkpoint.generation_jobs[0].outputs[0].review.analysis_mode == 'vision_model'
        again = asyncio.run(generation.finish_run_reviews(task_queue.restore_success_checkpoint(checkpoint)))
        assert again.generation_jobs[0].outputs[0].review == finished.generation_jobs[0].outputs[0].review
        assert task_queue.get_run_snapshot(job.run_id).status == 'completed'
    assert len(calls) == 1


def test_batch_reviews_overlap_with_limit_two_and_preserve_order(job, monkeypatch):
    job = job.model_copy(update={'outputs': [job.outputs[0].model_copy(update={'output_id': f'out_{n}'}) for n in range(3)]})
    active = peak = calls = 0
    async def handler(request):
        nonlocal active, peak, calls
        active += 1
        calls += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return reply()
    install_response(monkeypatch, handler)
    result = asyncio.run(vision.review_generated_job(review_image_job(job)))
    assert peak == 2 and calls == 3
    assert [x.output_id for x in result.outputs] == ['out_0', 'out_1', 'out_2']
    assert all(x.review.analysis_mode == 'vision_model' for x in result.outputs)


def test_anthropic_route_sends_actual_images_once(job, monkeypatch):
    monkeypatch.setattr(vision, 'settings', replace(vision.settings, claude_orchestrator_multimodal_model='claude-test'))
    def handler(request):
        if request.url.path == '/v1/responses':
            return httpx.Response(429)
        assert request.url.path == '/v1/messages'
        payload = json.loads(request.content)
        assert payload['max_tokens'] == 2048
        content = payload['messages'][0]['content']
        assert content[1]['source']['media_type'] == 'image/png'
        return httpx.Response(200, json={'stop_reason':'end_turn','content':[{'type':'text','text':json.dumps({
            'decision':'pass','references_match':True,'notes':[],'issues':[]})}]})
    install_response(monkeypatch, handler)
    assert asyncio.run(vision.review_generated_job(review_image_job(job))).outputs[0].review.analysis_mode == 'vision_model'
