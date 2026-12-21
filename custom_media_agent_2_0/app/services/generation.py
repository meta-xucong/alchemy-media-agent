from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.config import settings
from app.providers.images import (
    V2ImageProviderError,
    V2ImageProviderNotConfiguredError,
    V2ImageProviderRequest,
    get_v2_image_provider,
)
from app.repositories import repository

from app.repositories.memory import utc_now
from app.schemas import CreateImageJobRequest, ImageJob, ImageOutput, ImageReviewDecision, normalize_run_output
from app.services.ids import new_id
from app.services.image_history import persist_image_job_history
from app.services.intent_integrity import preflight_prompt_integrity
from app.services.output_review import review_image_job
from app.services.output_storage import save_provider_output
from app.services.prompt_transform.transformer import fallback_prompt_plan, transform_prompt_plan
from app.services.reference_delivery import reference_delivery_audit
from app.services import task_queue
from app.services import render_bridge_primary as bridge_primary
from app.services.veyra_auth import VeyraAuthError, VeyraInsufficientBalance, VeyraSub2APIClient
from app.services.veyra_billing_settings import get_billing_rule, image_charge_total
from app.services.veyra_usage import VeyraUsageRecord, record_veyra_usage


class V2IntentIntegrityProviderError(V2ImageProviderError):
    def __init__(self, *, code: str, detail: dict):
        super().__init__(
            "V2 intent integrity preflight blocked the provider request.",
            provider="v2_intent_preflight",
            detail=detail,
        )
        self.code = code
        self.retryable = False


async def create_running_image_job(request: CreateImageJobRequest) -> ImageJob:
    request = _with_prompt_transform(request)
    request, preflight = _with_prompt_integrity_preflight(request)
    now = utc_now()
    if preflight.get("status") == "failed":
        return _save_job(
            _failed_job(
                request,
                provider_id="v2_intent_preflight",
                error=V2IntentIntegrityProviderError(
                    code=str(preflight.get("code") or "intent_preflight_failed"),
                    detail={"preflight": preflight},
                ),
                job_id=new_id("job"),
                created_at=now,
            )
        )
    if bridge_primary.enabled() and _requested_provider(request.provider_hint) != "mock_image":
        provider_name = "render_bridge_primary"
    else:
        try:
            provider = await get_v2_image_provider(request.provider_hint)
        except V2ImageProviderError as exc:
            return _save_job(
                _failed_job(
                    request,
                    provider_id=exc.provider or "v2_provider_selection",
                    error=exc,
                    job_id=new_id("job"),
                    created_at=now,
                )
            )
        provider_name = provider.name
    job = ImageJob(
        veyra_user_id=request.veyra_user_id,
        job_id=new_id("job"),
        run_id=request.run_id,
        status="running",
        provider_id=provider_name,
        model=_requested_model(request.provider_hint) or "unknown",
        prompt_plan=request.prompt_plan,
        outputs=[],
        created_at=now,
        updated_at=now,
    )
    return task_queue.persist_claimed_operation(lambda: repository.save_image_job(job))


async def create_image_job(
    request: CreateImageJobRequest,
    *,
    job_id: str | None = None,
    created_at: datetime | None = None,
    _qr_preservation_enabled: bool = False,
    _resume_only: bool = False,
) -> ImageJob:
    task_queue.ensure_current_claim()
    frozen = bridge_primary.load_frozen() if task_queue.current_claim() else bridge_primary.load_frozen(job_id) if job_id else None
    if _resume_only and (
        not frozen or frozen.get("job_id") != job_id or frozen.get("queue_task_id") is not None
        or bridge_primary.frozen_request(frozen) != request
    ):
        raise ValueError("bridge_checkpoint_binding_mismatch")
    if frozen:
        request = bridge_primary.frozen_request(frozen)
        job_id = frozen["job_id"]
        created_at = datetime.fromisoformat(frozen["created_at"])
        _qr_preservation_enabled = frozen["qr"]
        previous = repository.get_image_job(job_id)
        if previous and previous.status == "cancelled":
            return previous
        if previous and previous.status == "completed":
            await bridge_primary.acknowledge(frozen, repair_history=True)
            return await finish_image_review(previous)
        if previous and previous.status == "failed":
            detail = (previous.error or {}).get("detail") or {}
            if isinstance(detail, dict) and detail.get("state") in {"api_rejected", "api_not_submitted", "api_execution_unknown"}:
                return previous
    if frozen:
        preflight = {"status": "passed"}
    else:
        request = _with_prompt_transform(request)
        request, preflight = _with_prompt_integrity_preflight(request)
    job_id = job_id or new_id("job")
    created_at = created_at or utc_now()
    if preflight.get("status") == "failed":
        error = V2IntentIntegrityProviderError(
            code=str(preflight.get("code") or "intent_preflight_failed"),
            detail={"preflight": preflight},
        )
        return _save_job(
            _failed_job(
                request,
                provider_id="v2_intent_preflight",
                error=error,
                job_id=job_id,
                created_at=created_at,
            )
        )
    use_bridge = frozen is not None or (bridge_primary.enabled() and _requested_provider(request.provider_hint) != "mock_image")
    provider = None
    provider_name = "render_bridge_primary"
    if not use_bridge:
        try:
            provider = await get_v2_image_provider(request.provider_hint)
        except V2ImageProviderError as exc:
            return _save_job(
                _failed_job(
                    request,
                    provider_id=exc.provider or "v2_provider_selection",
                    error=exc,
                    job_id=job_id,
                    created_at=created_at,
                )
            )
        provider_name = provider.name
    if not repository.get_image_job(job_id):
        task_queue.persist_claimed_operation(
            lambda: repository.save_image_job(
                ImageJob(
                    veyra_user_id=request.veyra_user_id,
                    job_id=job_id,
                    run_id=request.run_id,
                    status="running",
                    provider_id=provider_name,
                    model=_requested_model(request.provider_hint) or "unknown",
                    prompt_plan=request.prompt_plan,
                    outputs=[],
                    created_at=created_at,
                    updated_at=utc_now(),
                )
            )
        )
    billing_result = None
    billing_rule = get_billing_rule("alchemy:v2")
    billing_required = _should_bill_veyra(request, billing_rule=billing_rule)
    if billing_required and frozen is None:
        try:
            requested_count = normalize_run_output(request.prompt_plan.provider_parameters)["count"]
            await _ensure_veyra_balance(
                user_id=int(request.veyra_user_id or 0),
                amount=image_charge_total(billing_rule.charge_amount, requested_count),
            )
        except (VeyraInsufficientBalance, VeyraAuthError) as exc:
            return _save_job(_failed_job(request, provider_id=provider_name, error=_billing_provider_error(exc), job_id=job_id, created_at=created_at))

    fallback_error = None
    if use_bridge:
        frozen = frozen or bridge_primary.freeze(request, job_id, created_at, _qr_preservation_enabled)
        try:
            result = await bridge_primary.generate(frozen, get_v2_image_provider)
        except bridge_primary.BridgeWait as exc:
            detail = {"state": exc.state}
            if exc.api_request_id:
                detail.update(route="api", api_request_id=exc.api_request_id)
            if exc.api_http_status is not None:
                detail["api_http_status"] = exc.api_http_status
            if exc.poll_failed:
                detail["poll_failed"] = True
            BRIDGE_ATTENTION_MESSAGES = bridge_primary.ATTENTION_MESSAGES
            from render_bridge_primary.canvas import CANVAS_ERRORS
            if exc.attention_code:
                if exc.attention_code in BRIDGE_ATTENTION_MESSAGES:
                    detail["attention_code"] = exc.attention_code
            deadline = exc.deadline
            if isinstance(deadline, str) and deadline:
                detail["reconciliation_deadline"] = deadline
            deadline_elapsed = _bridge_reconciliation_deadline_elapsed(deadline)
            deadline_invalid = not exc.terminal and not _bridge_reconciliation_deadline_valid(deadline)
            needs_reconciliation = not exc.terminal and (deadline_elapsed or deadline_invalid)
            if needs_reconciliation:
                detail["queue_reconciliation_required"] = True
                detail["state"] = ("bridge_reconciliation_deadline_elapsed" if deadline_elapsed
                                   else "bridge_reconciliation_deadline_missing_or_invalid")
            message = (
                _api_rejection_message(exc.api_http_status)
                if exc.state == "api_rejected"
                else CANVAS_ERRORS[exc.state]
                if exc.state in CANVAS_ERRORS
                else "Bridge input storage stayed busy; no remote image task was created and no API fallback was started."
                if exc.state == "bridge_store_busy"
                else BRIDGE_ATTENTION_MESSAGES[exc.attention_code]
                if exc.attention_code in BRIDGE_ATTENTION_MESSAGES
                else BRIDGE_ATTENTION_MESSAGES[exc.state]
                if exc.state in BRIDGE_ATTENTION_MESSAGES
                else "The same image task is retained for recovery."
            )
            error = V2ImageProviderError(message,
                provider="render_bridge", detail=detail)
            error.code = "bridge_terminal" if exc.terminal else "bridge_wait"
            error.retryable = not exc.terminal and not needs_reconciliation
            waiting = _failed_job(request, provider_id="render_bridge", error=error, job_id=job_id, created_at=created_at)
            if not exc.terminal and not needs_reconciliation and task_queue.current_claim() is None:
                waiting = waiting.model_copy(update={"status": "queued"})
            return _save_job(waiting)
        except V2ImageProviderError as exc:
            # This is an API fallback unit; never re-enter mock/another provider.
            return _save_job(_failed_job(request, provider_id=exc.provider or provider_name, error=exc, job_id=job_id, created_at=created_at))
    else:
        fallback_error = None
        try:
            _ensure_claim_before_provider_request(job_id)
            result = await provider.generate(
                V2ImageProviderRequest(
                    run_id=request.run_id,
                    prompt_plan=request.prompt_plan,
                    input_images=request.input_images,
                )
            )
        except V2ImageProviderNotConfiguredError as exc:
            if _can_fallback_to_mock(request.provider_hint):
                fallback_provider = await get_v2_image_provider("mock_image")
                _ensure_claim_before_provider_request(job_id)
                result = await fallback_provider.generate(
                    V2ImageProviderRequest(
                        run_id=request.run_id,
                        prompt_plan=request.prompt_plan,
                        input_images=request.input_images,
                    )
                )
                fallback_error = exc
            else:
                return _save_job(_failed_job(request, provider_id=exc.provider or provider.name, error=exc, job_id=job_id, created_at=created_at))


        except V2ImageProviderError as exc:
            if _can_fallback_to_mock(request.provider_hint):
                fallback_provider = await get_v2_image_provider("mock_image")
                _ensure_claim_before_provider_request(job_id)
                result = await fallback_provider.generate(
                    V2ImageProviderRequest(
                        run_id=request.run_id,
                        prompt_plan=request.prompt_plan,
                        input_images=request.input_images,
                    )
                )
                fallback_error = exc
            else:
                return _save_job(_failed_job(request, provider_id=exc.provider or provider.name, error=exc, job_id=job_id, created_at=created_at))
    try:
        task_queue.ensure_current_claim()
    except task_queue.StaleTaskClaim:
        _discard_uncommitted_running_job(job_id)
        raise
    if frozen:
        current = repository.get_image_job(job_id)
        if current is not None and current.status == "cancelled":
            return current
    if not result.outputs:
        # An empty provider response proves neither delivery nor safe replay.
        error = V2ImageProviderError("Image provider returned no outputs. Check the original task.",
                                     provider=result.provider)
        error.code = "provider_empty_output"
        return _save_job(_failed_job(request, provider_id=result.provider, error=error,
                                     job_id=job_id, created_at=created_at))
    debit_arguments = {
        "user_id": int(request.veyra_user_id or 0),
        "amount": image_charge_total(billing_rule.charge_amount, len(result.outputs)),
        "idempotency_key": _billing_idempotency_key(billing_rule, job_id),
        "source": billing_rule.source, "reference_id": _billing_reference_id(job_id),
    } if billing_required else None
    if frozen:
        finalization = task_queue.begin_bridge_finalization(job_id, debit_arguments)
        if finalization is None:
            return repository.get_image_job(job_id)
        debit_arguments = finalization["billing"]
    if debit_arguments is not None:
        try:
            billing_result = await VeyraSub2APIClient().debit(**debit_arguments)
        except (VeyraInsufficientBalance, VeyraAuthError) as exc:
            error = _billing_provider_error(exc, settlement=bool(frozen))
            if frozen:
                from render_bridge_primary.recovery import retry_wallet_error
                error.retryable = retry_wallet_error(exc, resuming=bool(finalization.get("resuming")))
                if error.retryable:
                    error.code = "bridge_finalization_wait"
                state = "billing_finalization_pending" if error.retryable else "billing_finalization_paused"
                error.detail = {**error.detail, "state": state}
            waiting = _failed_job(request, provider_id=result.provider, error=error, job_id=job_id, created_at=created_at)
            if frozen and error.retryable and task_queue.current_claim() is None:
                waiting = waiting.model_copy(update={"status": "queued"})
            return _save_job(waiting)

    def persist_result() -> ImageJob:
        current = repository.get_image_job(job_id)
        if frozen and current is not None and current.status == "cancelled":
            return current
        if frozen:
            # Publish the recovery intent first. The consumer requires a complete,
            # verified native job and cannot advance a still-running generation.
            bridge_primary.request_cache_cleanup(job_id)
        saved = _save_job_unfenced(
            _job_from_result(
                request,
                result,
                fallback_error=fallback_error,
                job_id=job_id,
                created_at=created_at,
                billing_result=billing_result,
                _qr_preservation_enabled=_qr_preservation_enabled is True,
            )
        )
        if billing_result:
            record_veyra_usage(
                VeyraUsageRecord(
                    user_id=billing_result.user_id,
                    amount=billing_result.amount,
                    balance_after=billing_result.balance_after,
                    idempotency_key=billing_result.idempotency_key,
                    reference_id=job_id,
                    source=debit_arguments["source"],
                    replayed=billing_result.replayed,
                )
            )
        return saved

    try:
        # Decoding, thumbnails and history are synchronous. Keep the claim,
        # native save and success checkpoint together in the same thread.
        saved = await asyncio.to_thread(
            task_queue.persist_claimed_operation, persist_result,
            on_persisted=task_queue.checkpoint_completed_generation,
        )
        if frozen and saved.status == "completed":
            await bridge_primary.acknowledge(frozen)
        return await finish_image_review(saved)
    except task_queue.StaleTaskClaim:
        _discard_uncommitted_running_job(job_id)
        raise


def _review_unavailable(job: ImageJob, error: Exception) -> ImageJob:
    """Close only missing or pending annotations. Never change pixels or retry generation."""
    logging.getLogger(__name__).warning("Optional review unavailable job=%s type=%s", job.job_id, type(error).__name__)
    outputs = []
    for output in job.outputs:
        review = output.review
        if review and review.analysis_mode != "vision_pending":
            outputs.append(output)
            continue
        if review is None:
            review = ImageReviewDecision(review_id=new_id("review"), output_id=output.output_id,
                                         decision="needs_review", created_at=utc_now())
        unavailable = review.model_copy(update={
            "analysis_mode": "vision_unavailable", "score": None, "failure_code": "review_unavailable",
            "decision": "needs_review" if review.decision == "pass" else review.decision,
        })
        outputs.append(output.model_copy(update={"review": unavailable}))
    return job.model_copy(update={"outputs": outputs})


async def finish_image_review(job: ImageJob) -> ImageJob:
    """Review already published pixels outside the claim-fenced write lock."""
    if job.status != "completed" or not any(output.review and output.review.analysis_mode == "vision_pending" for output in job.outputs):
        return job
    from app.services.visual_review_agent import review_generated_job

    task_queue.ensure_current_claim()
    try:
        reviewed = await review_generated_job(job)
    except task_queue.StaleTaskClaim:
        raise
    except Exception as exc:
        task_queue.ensure_current_claim()
        reviewed = _review_unavailable(job, exc)

    def persist_review():
        current = repository.get_image_job(job.job_id)
        if current is None or current.status != "completed":
            raise task_queue.StaleTaskClaim("The completed output is no longer available for review persistence.")
        if [item.output_id for item in current.outputs] != [item.output_id for item in reviewed.outputs]:
            raise task_queue.StaleTaskClaim("The reviewed output identities changed.")
        return _save_job_unfenced(reviewed)

    return await asyncio.to_thread(task_queue.persist_claimed_operation, persist_review,
                                   on_persisted=task_queue.checkpoint_completed_generation)


async def finish_run_reviews(run):
    """Success-checkpoint recovery only continues unfinished review, never generation."""
    jobs = [await finish_image_review(job) for job in run.generation_jobs]
    updated = run.model_copy(update={"generation_jobs": jobs, "updated_at": utc_now()})
    return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(updated))


def _api_rejection_message(status: int | None) -> str:
    if status == 402:
        return "生图 API 上游报告余额或额度不足（HTTP 402），本次请求已结束。"
    if status == 429:
        return "生图 API 上游拒绝了本次请求（HTTP 429，限流）。"
    if status is not None:
        return f"生图 API 上游拒绝了本次请求（HTTP {status}）。"
    return "生图 API 上游拒绝了本次请求。"


def _bridge_reconciliation_deadline_valid(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        deadline = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return deadline.tzinfo is not None and deadline.utcoffset() is not None


def _bridge_reconciliation_deadline_elapsed(value: object, *, now=None) -> bool:
    """Stop polling only at the exact deadline frozen into the Bridge request."""
    if not _bridge_reconciliation_deadline_valid(value):
        return False
    deadline = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    current = now or utc_now()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current >= deadline


def _job_from_result(
    request: CreateImageJobRequest,
    result,
    *,
    job_id: str,
    created_at: datetime,
    fallback_error: V2ImageProviderError | None = None,
    billing_result=None,
    _qr_preservation_enabled: bool = False,
) -> ImageJob:
    now = utc_now()
    outputs: list[ImageOutput] = []
    for index, item in enumerate(result.outputs):
        output = ImageOutput(
            output_id=f"out_{job_id}_{index}" if item.metadata.get("render_bridge_primary") else new_id("out"),
            job_id=job_id,
            url="",
            metadata={
                **item.metadata,
                "native_v2": True,
                "qr_preservation_enabled": _qr_preservation_enabled is True,
                "orchestrator_task_intent": request.prompt_plan.user_variables.get("orchestrator_task_intent"),
                "live": not bool(item.metadata.get("mock")),
                "requested_provider": _requested_provider(request.provider_hint),
                "actual_provider": result.provider,
                "requested_model": _requested_model(request.provider_hint),
                "actual_model": result.model,
                "provider_fallback": _fallback_payload(fallback_error),
                "user_prompt": request.prompt_plan.user_variables.get("user_prompt"),
                "input_images": [image.model_dump(mode="json") for image in request.input_images],
                "generation_prompt": request.prompt_plan.user_variables.get("generation_prompt"),
                "prompt_transform": request.prompt_plan.user_variables.get("prompt_transform"),
                "prompt_integrity": request.prompt_plan.user_variables.get("prompt_integrity"),
                "provider_input_plan": request.prompt_plan.user_variables.get("provider_input_plan"),
                "reference_delivery_audit": reference_delivery_audit(
                    request.prompt_plan.user_variables.get("reference_delivery")
                    if isinstance(request.prompt_plan.user_variables.get("reference_delivery"), dict)
                    else None
                ),
                "_reference_delivery_private": request.prompt_plan.user_variables.get("reference_delivery"),
                "visual_grammar_contract": request.prompt_plan.user_variables.get("visual_grammar_contract"),
                "information_integrity_lock_enabled": request.prompt_plan.user_variables.get(
                    "information_integrity_lock_enabled"
                ),
                "information_integrity_contract": request.prompt_plan.user_variables.get(
                    "information_integrity_contract"
                ),
                "raw_response_summary": result.raw_response_summary,
                "veyra_user_id": request.veyra_user_id,
                "veyra_billing": _billing_metadata(billing_result),
            },
            score=_default_score(item.metadata, fallback_error=fallback_error),
            created_at=now,
        )
        outputs.append(
            save_provider_output(
                job_id=job_id,
                output=output,
                encoded=item.b64_json,
                output_format=item.format,
                mime_type=item.mime_type,
                _qr_preservation_enabled=_qr_preservation_enabled is True,
            )
        )
    return ImageJob(
        veyra_user_id=request.veyra_user_id,
        job_id=job_id,
        run_id=request.run_id,
        status="completed",
        provider_id=result.provider,
        model=result.model,
        prompt_plan=request.prompt_plan,
        outputs=outputs,
        error=_provider_error_payload(fallback_error) if fallback_error else None,
        created_at=created_at,
        updated_at=now,
    )


def _failed_job(
    request: CreateImageJobRequest,
    *,
    provider_id: str,
    error: V2ImageProviderError,
    job_id: str,
    created_at: datetime,
) -> ImageJob:
    now = utc_now()
    return ImageJob(
        veyra_user_id=request.veyra_user_id,
        job_id=job_id,
        run_id=request.run_id,
        status="failed",
        provider_id=provider_id,
        model=_requested_model(request.provider_hint) or "unknown",
        prompt_plan=request.prompt_plan,
        outputs=[],
        error=_provider_error_payload(error),
        created_at=created_at,
        updated_at=now,
    )


def _with_prompt_transform(request: CreateImageJobRequest) -> CreateImageJobRequest:
    try:
        prompt_plan = transform_prompt_plan(request.prompt_plan)
    except Exception as exc:
        prompt_plan = fallback_prompt_plan(request.prompt_plan, exc)
    if prompt_plan is request.prompt_plan:
        return request
    return request.model_copy(update={"prompt_plan": prompt_plan})


def _with_prompt_integrity_preflight(request: CreateImageJobRequest) -> tuple[CreateImageJobRequest, dict]:
    variables = dict(request.prompt_plan.user_variables or {})
    effective_prompt = str(variables.get("generation_prompt") or request.prompt_plan.prompt)
    trace = variables.get("prompt_integrity") if isinstance(variables.get("prompt_integrity"), dict) else None
    provider_plan = variables.get("provider_input_plan") if isinstance(variables.get("provider_input_plan"), dict) else {}
    reference_delivery = variables.get("reference_delivery") if isinstance(variables.get("reference_delivery"), dict) else {}
    enriched_trace = preflight_prompt_integrity(
        trace=trace,
        effective_prompt=effective_prompt,
        input_images=request.input_images,
        provider_input_plan=provider_plan,
        reference_delivery=reference_delivery,
    )
    variables["prompt_integrity"] = enriched_trace
    prompt_plan = request.prompt_plan.model_copy(update={"user_variables": variables})
    return request.model_copy(update={"prompt_plan": prompt_plan}), dict(enriched_trace.get("preflight") or {})


def _can_fallback_to_mock(provider_hint: str | None) -> bool:
    requested = _requested_provider(provider_hint)
    return settings.allow_mock_fallback and requested in {"", "auto", None}


def _requested_provider(provider_hint: str | None) -> str:
    requested = provider_hint
    if requested in {None, "", "auto"}:
        requested = settings.image_generation_provider or "auto"
    if requested == "gemini_image" and not settings.gemini_image_generation_enabled:
        return "auto"
    return requested if requested != "" else "auto"


def _requested_model(provider_hint: str | None) -> str | None:
    provider = _requested_provider(provider_hint)
    if provider == "openai_gpt_image":
        return settings.openai_image_model
    if provider == "doubao_image":
        return settings.doubao_image_model
    if provider == "gemini_image" and settings.gemini_image_generation_enabled:
        return settings.gemini_image_model
    if provider == "mock_image":
        return "mock-image-v2-native"
    if provider == "auto":
        if settings.openai_api_key:
            return settings.openai_image_model
        if settings.doubao_image_api_key:
            return settings.doubao_image_model
        if settings.gemini_api_key and settings.gemini_image_generation_enabled:
            return settings.gemini_image_model
        return "mock-image-v2-native"
    return None


def _fallback_payload(error: V2ImageProviderError | None) -> dict | None:
    if not error:
        return None
    return {
        "from_provider": error.provider,
        "error_code": error.code,
        "message": str(error),
        "detail": error.detail,
    }


def _provider_error_payload(error: V2ImageProviderError | None) -> dict | None:
    if not error:
        return None
    return {
        "error_code": error.code,
        "message": str(error),
        "detail": error.detail,
        "provider": error.provider,
        "retryable": bool(getattr(error, "retryable", False)),
        "native_v2": True,
    }


def _default_score(metadata: dict, *, fallback_error: V2ImageProviderError | None = None) -> dict:
    if metadata.get("mock"):
        return {
            "goal_match": 0.78,
            "composition": 0.82,
            "lighting": 0.8,
            "brand_safety": 0.86,
        }
    score = {
        "prompt_adherence": 0.85,
        "asset_consistency": 0.85,
        "text_quality": 0.85,
        "composition": 0.85,
        "subject_integrity": 0.85,
        "safety": 1.0,
        "technical": 1.0,
    }
    if fallback_error:
        score["asset_consistency"] = 0.7
    return score


def _save_job(job: ImageJob) -> ImageJob:
    try:
        return task_queue.persist_claimed_operation(lambda: _save_job_unfenced(job))
    except task_queue.StaleTaskClaim:
        _discard_uncommitted_running_job(job.job_id)
        raise


def _save_job_unfenced(job: ImageJob) -> ImageJob:
    current = repository.get_image_job(job.job_id)
    if current is not None and current.status == "cancelled":
        return current
    try:
        reviewed = review_image_job(job)
    except task_queue.StaleTaskClaim:
        raise
    except Exception as exc:
        if job.status != "completed" or not job.outputs:
            raise
        reviewed = _review_unavailable(job, exc)
    saved = repository.save_image_job(reviewed)
    persist_image_job_history(saved)
    return saved


def _discard_uncommitted_running_job(job_id: str) -> None:
    job = repository.get_image_job(job_id)
    if job is not None and job.status == "running" and not job.outputs:
        repository.delete_image_job(job_id)


def _ensure_claim_before_provider_request(job_id: str) -> None:
    try:
        task_queue.ensure_current_claim()
    except task_queue.StaleTaskClaim:
        _discard_uncommitted_running_job(job_id)
        raise


def _billing_idempotency_key(billing_rule, job_id: str) -> str:
    claim = task_queue.current_claim()
    if claim is not None:
        return f"{billing_rule.key}:task:{claim.task_id}"
    return f"{billing_rule.key}:image:{job_id}"


def _billing_reference_id(job_id: str) -> str:
    claim = task_queue.current_claim()
    return claim.task_id if claim is not None else job_id


def _should_bill_veyra(request: CreateImageJobRequest, *, billing_rule=None) -> bool:
    billing_rule = billing_rule or get_billing_rule("alchemy:v2")
    return bool(
        settings.veyra_auth_enabled
        and billing_rule.enabled
        and request.veyra_user_id
        and billing_rule.charge_amount > 0
    )


async def _ensure_veyra_balance(*, user_id: int, amount: float) -> None:
    account = await VeyraSub2APIClient().account(user_id)
    if float(account.balance) + 1e-9 < float(amount):
        raise VeyraInsufficientBalance("Insufficient sub2api balance.")


def _billing_metadata(result) -> dict | None:
    if not result:
        return None
    return {
        "amount": result.amount,
        "balance_after": result.balance_after,
        "idempotency_key": result.idempotency_key,
        "replayed": result.replayed,
    }


def _billing_provider_error(error: Exception, *, settlement: bool = False) -> V2ImageProviderError:
    if isinstance(error, VeyraInsufficientBalance):
        return VeyraBillingProviderError(
            "图片已保留，请补足积分后在原任务上继续结算。" if settlement else "账户余额不足，请先充值后再生成。",
            provider="veyra_billing",
            code="veyra_insufficient_balance",
            retryable=False,
            detail={"reason": "user_balance_insufficient"},
        )
    return VeyraBillingProviderError(
        "图片已保留，等待确认原任务的结算结果。" if settlement else "Veyra billing failed.",
        provider="veyra_billing",
        code=getattr(error, "code", "veyra_billing_error"),
        retryable=True,
        detail={},
    )


class VeyraBillingProviderError(V2ImageProviderError):
    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        code: str = "veyra_billing_error",
        retryable: bool = False,
        detail: dict | None = None,
    ):
        super().__init__(message, provider=provider, detail=detail)
        self.code = code
        self.retryable = retryable
