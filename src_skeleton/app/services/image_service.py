from __future__ import annotations

import hashlib
import json
import asyncio
import threading
from weakref import WeakValueDictionary
import logging
import re
from dataclasses import dataclass
from collections.abc import Callable
from decimal import Decimal

import document_copy as dc
from app.providers.base import ProviderRuntimeError
from app.config import settings
from app.providers.registry import registry
from app.repositories import repository
from app.repositories.memory import matching_submission
from app.schemas import (
    AssetIntent,
    CostEstimate,
    GenerationJob,
    GenerationOutput,
    ImageGenerationRequest,
    ImagePromptPlan,
    JobStatus,
    ProviderError,
    ReviseImageRequest,
)
from app.services.asset_planning import (
    AssetPlanError,
    apply_asset_plan_to_prompt_plan,
    asset_context_for_prompt_planner,
    build_advanced_asset_plan,
    document_sources,
    logo_overlay_specs,
    request_reference_paths,
    validate_asset_plan_with_provider,
)
from app.services.evaluation import score_image_output
from app.services.prompting import apply_patch_to_plan, build_prompt_plan, build_revision_patch
from app.services.safety import check_generation_prompt
from app.services.utils import make_id, now_iso
from app.services.visual_review import review_image_output
from app.services.veyra_auth import (
    VeyraAuthError,
    VeyraInsufficientBalance,
    debit_balance,
    ensure_sufficient_balance,
    load_billing_rule,
)
from app.services.veyra_usage import VeyraUsageRecord, record_veyra_usage
from app.services.work_intensity import apply_work_intensity
from app.storage import media_store


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PreparedImageJob:
    job: GenerationJob
    request: ImageGenerationRequest | None = None
    edit: bool = False


TERMINAL_IMAGE_STATUSES = {
    JobStatus.ready,
    JobStatus.failed,
    JobStatus.provider_not_configured,
    JobStatus.rejected,
    JobStatus.canceled,
}


async def submit_image_job(
    *,
    session_id: str,
    prompt: str,
    asset_mode: str = "basic",
    asset_ids: list[str] | None = None,
    asset_intents: list[AssetIntent] | None = None,
    count: int = 1,
    size: str | None = None,
    size_mode: str = "pixels",
    quality: str = "auto",
    output_format: str = "png",
    background: str | None = None,
    moderation: str | None = None,
    output_compression: int | None = None,
    work_intensity: str | None = None,
    provider_preference: str | None = None,
    idempotency_key: str | None = None,
    veyra_user_id: int | None = None,
    external_asset_plan: dict | None = None,
    canvas_prompt: str | None = None,
    validate_new: Callable[[], None] | None = None,
) -> PreparedImageJob:
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("请先填写生图提示词。")
    asset_mode = asset_mode or "basic"
    asset_intents = asset_intents or []
    asset_ids = asset_ids or []
    submission = dict(
        session_id=session_id, owner=veyra_user_id, prompt=prompt,
        asset_mode=asset_mode, asset_ids=asset_ids, asset_intents=asset_intents,
        external_asset_plan=external_asset_plan, count=count, size=size, quality=quality,
        output_format=output_format, background=background, moderation=moderation,
        output_compression=output_compression, work_intensity=work_intensity,
        provider_preference=provider_preference,
    )
    digest = _submission_digest(
        "create", **submission,
        **({"size_mode": size_mode} if size and size_mode != "pixels" else {}),
        **({"canvas_prompt": canvas_prompt} if canvas_prompt is not None else {}),
    )
    key = idempotency_key or digest
    existing = repository.get_job_by_idempotency_key(key, session_id=session_id, owner_id=veyra_user_id)
    if existing:
        if canvas_prompt is not None and existing.submission_digest != digest:
            # A Lab worker can resume an old attempt after an upgrade. Accept
            # only the exact old fingerprint, with all original inputs intact.
            digest = _submission_digest("create", **submission)
        return PreparedImageJob(matching_submission(existing, digest))
    if validate_new:
        validate_new()
    advanced_asset_plan = None
    asset_error = None
    if asset_mode == "advanced":
        if asset_ids:
            asset_error = AssetPlanError("asset_mode_conflict", "基础版素材和高级版素材用途不能混用。")
        else:
            try:
                advanced_asset_plan = build_advanced_asset_plan(asset_intents, user_prompt=prompt)
                asset_ids = [str(item["asset_id"]) for item in advanced_asset_plan.get("assets", [])]
            except AssetPlanError as exc:
                asset_error = exc
    elif asset_mode == "lab_reference":
        advanced_asset_plan = external_asset_plan
        asset_ids = [str(item.get("asset_id")) for item in (advanced_asset_plan or {}).get("assets", []) if item.get("asset_id")]
    elif asset_intents:
        asset_error = AssetPlanError("asset_mode_conflict", "基础版请求不能携带高级版素材用途。")
    elif external_asset_plan:
        asset_error = AssetPlanError("asset_mode_conflict", "参考图计划只能用于 Alchemy Lab 传图模式。")

    work_intensity = work_intensity or settings.image_work_intensity
    prompt_planning_passthrough = work_intensity in {"passthrough", "lab_quality"}
    prompt_plan = build_prompt_plan(
        prompt=prompt,
        canvas_prompt=canvas_prompt,
        size_mode=size_mode,
        count=count,
        size=size,
        quality=quality,
        output_format=output_format,
        background=background,
        moderation=moderation,
        output_compression=output_compression,
        asset_ids=asset_ids,
    )
    variables = {
        **prompt_plan.variables,
        "original_prompt": prompt,
        "generation_prompt": prompt,
    }
    if prompt_planning_passthrough:
        variables.update(
            {
                "work_intensity": "lab_quality",
                "work_intensity_label": "Lab增强",
                "planner": "alchemy_lab_quality",
                "prompt_planning_pending": False,
            }
        )
    else:
        variables.update(
            {
                "pending_work_intensity": work_intensity,
                "prompt_planning_pending": True,
            }
        )
    prompt_plan = prompt_plan.model_copy(
        update={
            "variables": variables,
        }
    )
    trace_id = make_id("trace")
    created_at = now_iso()
    job = GenerationJob(
        id=make_id("job"),
        session_id=session_id,
        job_type="image",
        status=JobStatus.created,
        asset_mode=asset_mode,
        asset_plan=advanced_asset_plan,
        prompt_plan=prompt_plan,
        idempotency_key=key,
        submission_digest=digest,
        trace_id=trace_id,
        created_at=created_at,
        updated_at=created_at,
    )
    if asset_error:
        job.status = JobStatus.failed
        job.error = ProviderError(
            code=asset_error.code,
            message=str(asset_error),
            detail=asset_error.detail,
        )
        job.updated_at = now_iso()
        return PreparedImageJob(repository.save_job(job))

    safety_error = check_generation_prompt(prompt)
    if safety_error:
        job.status = JobStatus.rejected
        job.error = safety_error
        job.updated_at = now_iso()
        return PreparedImageJob(repository.save_job(job))

    job.status = JobStatus.generating
    job.provenance = {
        "asset_mode": asset_mode,
        "original_prompt": prompt,
    }
    job.raw_response_summary = {
        "prompt_planning": (
            {"status": "skipped", "work_intensity": "lab_quality", "planner": "alchemy_lab_quality"}
            if prompt_planning_passthrough
            else {"status": "pending", "work_intensity": work_intensity}
        ),
        "asset_mode": asset_mode,
        "asset_plan": advanced_asset_plan,
        "provider_input_plan": advanced_asset_plan.get("provider_input_plan") if advanced_asset_plan else None,
        "async_submission": True,
    }
    job.updated_at = now_iso()
    request = ImageGenerationRequest(
        prompt_plan=prompt_plan,
        asset_ids=asset_ids,
        asset_mode=asset_mode,
        asset_intents=asset_intents,
        asset_plan=advanced_asset_plan,
        provider_preference=provider_preference,
        idempotency_key=key,
        trace_id=trace_id,
        veyra_user_id=veyra_user_id,
    )
    from app.services.primary_image_transport import remember_submission
    remember_submission(job, request)
    saved = repository.save_job(job)
    if saved.id != job.id:
        return PreparedImageJob(saved)
    _emit_image_events(saved)
    return PreparedImageJob(saved, request, edit=False)


async def create_image_job(
    *,
    session_id: str,
    prompt: str,
    asset_mode: str = "basic",
    asset_ids: list[str] | None = None,
    asset_intents: list[AssetIntent] | None = None,
    count: int = 1,
    size: str | None = None,
    size_mode: str = "pixels",
    quality: str = "auto",
    output_format: str = "png",
    background: str | None = None,
    moderation: str | None = None,
    output_compression: int | None = None,
    work_intensity: str | None = None,
    provider_preference: str | None = None,
    idempotency_key: str | None = None,
    veyra_user_id: int | None = None,
    external_asset_plan: dict | None = None,
) -> GenerationJob:
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("请先填写生图提示词。")
    asset_mode = asset_mode or "basic"
    asset_intents = asset_intents or []
    asset_ids = asset_ids or []
    digest = _submission_digest(
        "create", session_id=session_id, owner=veyra_user_id, prompt=prompt,
        asset_mode=asset_mode, asset_ids=asset_ids, asset_intents=asset_intents,
        external_asset_plan=external_asset_plan, count=count, size=size, quality=quality,
        **({"size_mode": size_mode} if size and size_mode != "pixels" else {}),
        output_format=output_format, background=background, moderation=moderation,
        output_compression=output_compression, work_intensity=work_intensity,
        provider_preference=provider_preference,
    )
    key = idempotency_key or digest
    existing = repository.get_job_by_idempotency_key(key, session_id=session_id, owner_id=veyra_user_id)
    if existing:
        return matching_submission(existing, digest)
    advanced_asset_plan = None
    asset_error = None
    if asset_mode == "advanced":
        if asset_ids:
            asset_error = AssetPlanError("asset_mode_conflict", "基础版素材和高级版素材用途不能混用。")
        else:
            try:
                advanced_asset_plan = build_advanced_asset_plan(asset_intents, user_prompt=prompt)
                asset_ids = [str(item["asset_id"]) for item in advanced_asset_plan.get("assets", [])]
            except AssetPlanError as exc:
                asset_error = exc
    elif asset_mode == "lab_reference":
        advanced_asset_plan = external_asset_plan
        asset_ids = [str(item.get("asset_id")) for item in (advanced_asset_plan or {}).get("assets", []) if item.get("asset_id")]
    elif asset_intents:
        asset_error = AssetPlanError("asset_mode_conflict", "基础版请求不能携带高级版素材用途。")
    elif external_asset_plan:
        asset_error = AssetPlanError("asset_mode_conflict", "参考图计划只能用于 Alchemy Lab 传图模式。")

    work_intensity = work_intensity or settings.image_work_intensity
    prompt_plan = build_prompt_plan(
        prompt=prompt,
        size_mode=size_mode,
        count=count,
        size=size,
        quality=quality,
        output_format=output_format,
        background=background,
        moderation=moderation,
        output_compression=output_compression,
        asset_ids=asset_ids,
    )
    trace_id = make_id("trace")
    created_at = now_iso()
    job = GenerationJob(
        id=make_id("job"),
        session_id=session_id,
        job_type="image",
        status=JobStatus.created,
        asset_mode=asset_mode,
        asset_plan=advanced_asset_plan,
        prompt_plan=prompt_plan,
        idempotency_key=key,
        submission_digest=digest,
        trace_id=trace_id,
        created_at=created_at,
        updated_at=created_at,
    )
    if asset_error:
        job.status = JobStatus.failed
        job.error = ProviderError(
            code=asset_error.code,
            message=str(asset_error),
            detail=asset_error.detail,
        )
        job.updated_at = now_iso()
        return repository.save_job(job)

    safety_error = check_generation_prompt(prompt)
    if safety_error:
        job.status = JobStatus.rejected
        job.error = safety_error
        job.updated_at = now_iso()
        return repository.save_job(job)

    try:
        prompt_plan, planning_summary = await _plan_image(
            ImageGenerationRequest(prompt_plan=prompt_plan, asset_ids=asset_ids, asset_plan=advanced_asset_plan,
                                   asset_mode=asset_mode, asset_intents=asset_intents, provider_preference=provider_preference),
            prompt, work_intensity,
        )
    except dc.DocumentUnavailable as exc:
        return _document_failure(job, exc)
    job.prompt_plan = prompt_plan
    job.asset_plan = advanced_asset_plan
    job.provenance = {
        "asset_mode": asset_mode,
        "original_prompt": prompt,
        "final_prompt": _history_prompt(job),
    }
    job.raw_response_summary = {
        "prompt_planning": planning_summary,
        "asset_mode": asset_mode,
        "asset_plan": advanced_asset_plan,
        "provider_input_plan": advanced_asset_plan.get("provider_input_plan") if advanced_asset_plan else None,
        "prompt_plan": prompt_plan.variables.get("advanced_prompt_plan") if prompt_plan.variables else None,
    }

    request = ImageGenerationRequest(
        prompt_plan=prompt_plan,
        asset_ids=asset_ids,
        asset_mode=asset_mode,
        asset_intents=asset_intents,
        asset_plan=advanced_asset_plan,
        provider_preference=provider_preference,
        idempotency_key=key,
        trace_id=trace_id,
        veyra_user_id=veyra_user_id,
    )
    saved = repository.save_job(job)
    if saved.id != job.id:
        return saved
    return await _run_image_request(saved, request, edit=False)


async def revise_image_job(job_id: str, request: ReviseImageRequest, *, veyra_user_id: int | None = None) -> GenerationJob | None:
    prepared = await submit_revise_image_job(job_id, request, veyra_user_id=veyra_user_id)
    if prepared is None:
        return None
    if prepared.request is None:
        return prepared.job
    return await _run_image_request(prepared.job, prepared.request, edit=True)


async def submit_revise_image_job(
    job_id: str,
    request: ReviseImageRequest,
    *,
    veyra_user_id: int | None = None,
    resolved_source: tuple[GenerationJob | None, GenerationOutput | None] | None = None,
) -> PreparedImageJob | None:
    source_job, source_output = resolved_source or resolve_revision_source(job_id, request.output_id)
    if not source_job or not source_output or not source_job.prompt_plan or source_output.job_id != source_job.id:
        return None

    digest = _submission_digest(
        "revise", session_id=source_job.session_id, owner=veyra_user_id, source_job=job_id,
        **request.model_dump(mode="json", exclude={"idempotency_key"}),
    )
    if request.idempotency_key:
        existing = repository.get_job_by_idempotency_key(
            request.idempotency_key, session_id=source_job.session_id, owner_id=veyra_user_id,
        )
        if existing:
            return PreparedImageJob(matching_submission(existing, digest))
    _persist_restored_revision_source(source_job)

    patch = build_revision_patch(output_id=request.output_id, feedback=request.feedback, preserve=request.preserve)
    prompt_plan = apply_patch_to_plan(source_job.prompt_plan, patch)
    trace_id = make_id("trace")
    created_at = now_iso()
    revision = GenerationJob(
        id=make_id("job"),
        session_id=source_job.session_id,
        job_type="image",
        status=JobStatus.generating,
        prompt_plan=prompt_plan,
        provider=source_job.provider,
        model=source_job.model,
        trace_id=trace_id,
        version_parent_id=request.output_id,
        idempotency_key=request.idempotency_key,
        submission_digest=digest if request.idempotency_key else None,
        raw_response_summary={"prompt_patch": patch.model_dump(), "async_submission": True},
        created_at=created_at,
        updated_at=created_at,
    )
    image_request = ImageGenerationRequest(
        prompt_plan=prompt_plan,
        asset_ids=prompt_plan.variables.get("asset_ids", []),
        provider_preference=request.provider_preference or source_job.provider,
        trace_id=trace_id,
        source_output_id=request.output_id,
        idempotency_key=request.idempotency_key,
        veyra_user_id=veyra_user_id,
    )
    saved = repository.save_job(revision)
    if saved.id != revision.id:
        return PreparedImageJob(saved)
    _emit_image_events(saved)
    return PreparedImageJob(saved, image_request, edit=True)


def resolve_revision_source(job_id: str, output_id: str) -> tuple[GenerationJob | None, GenerationOutput | None]:
    source_job = repository.get_job(job_id)
    source_output = repository.get_output(output_id)
    if source_job and source_output:
        return source_job, source_output
    return _restore_revision_source_from_history(job_id, output_id)


def _persist_restored_revision_source(source_job: GenerationJob) -> None:
    if (source_job.raw_response_summary or {}).get("restored_from_history") is True:
        repository.save_job(source_job)


def _restore_revision_source_from_history(job_id: str, output_id: str) -> tuple[GenerationJob | None, GenerationOutput | None]:
    record = _history_record_for_output(output_id)
    if not record:
        return None, None
    record_job_id = str(record.get("job_id") or "")
    if record_job_id != job_id:
        return None, None
    found = media_store.find_output_file(output_id)
    if not found:
        return None, None
    _, output_format, _ = found
    prompt = _history_record_prompt(record, output_id)
    created_at = str(record.get("created_at") or record.get("updated_at") or now_iso())
    updated_at = str(record.get("updated_at") or record.get("created_at") or created_at)
    prompt_plan = _prompt_plan_from_history_record(record, prompt, output_format)
    source_job = GenerationJob(
        id=record_job_id,
        session_id=record.get("session_id"),
        job_type="image",
        status=JobStatus.ready,
        provider=record.get("provider"),
        model=record.get("model"),
        asset_mode=record.get("asset_mode") or "basic",
        asset_plan=record.get("asset_plan"),
        prompt_plan=prompt_plan,
        outputs=[],
        trace_id=str(record.get("trace_id") or make_id("trace")),
        raw_response_summary={
            "restored_from_history": True,
            "history_source": record.get("source"),
            "requested_image_provider": record.get("requested_provider") or record.get("provider"),
            "requested_image_model": record.get("requested_model") or record.get("model"),
        },
        provenance={"original_prompt": str(record.get("original_prompt") or prompt)},
        created_at=created_at,
        updated_at=updated_at,
    )
    source_output = GenerationOutput(
        id=output_id,
        job_id=record_job_id,
        url=str(record.get("url") or f"/v1/outputs/{output_id}/download"),
        thumbnail_url=str(record.get("thumbnail_url") or media_store.thumbnail_url(output_id)),
        preview_url=str(record.get("preview_url") or media_store.preview_url(output_id)),
        format=output_format,
        width=_int_or_none(record.get("width")),
        height=_int_or_none(record.get("height")),
        version_parent_id=record.get("version_parent_id"),
        metadata={
            "restored_from_history": True,
            "source": record.get("source"),
            "veyra_user_id": _int_or_none(record.get("veyra_user_id")),
        },
    )
    source_job.outputs = [source_output]
    return source_job, source_output


def _history_record_for_output(output_id: str) -> dict | None:
    record = media_store.get_history_record(output_id)
    if record is not None:
        return record
    from app.repositories.history_index import read_history_page

    records, _ = read_history_page(media_store, surface="v1", all_owners=True, output_id=output_id, limit=1)
    return records[0] if records else None


def _prompt_plan_from_history_record(record: dict, prompt: str, output_format: str) -> ImagePromptPlan:
    plan_payload = record.get("prompt_plan")
    plan = None
    if isinstance(plan_payload, dict):
        try:
            plan = ImagePromptPlan.model_validate(plan_payload)
        except Exception:
            pass
    if plan is None:
        # A historical size may just be a preset. Only the original user
        # text can establish pixel intent when the frozen plan is absent.
        plan = build_prompt_plan(prompt=prompt, count=1, size=record.get("size"), size_mode="aspect",
                                 canvas_prompt=record.get("original_prompt") or "", output_format=output_format)
    variables = {
        **(plan.variables or {}),
        "original_prompt": record.get("original_prompt") or prompt,
        "generation_prompt": record.get("final_prompt") or record.get("prompt") or prompt,
        "restored_revision_source": True,
        "source_history_output_id": record.get("id"),
    }
    if record.get("work_intensity"):
        variables["work_intensity"] = record.get("work_intensity")
    if record.get("work_intensity_label"):
        variables["work_intensity_label"] = record.get("work_intensity_label")
    return plan.model_copy(update={"count": 1, "output_format": output_format, "variables": variables})


def _history_record_prompt(record: dict, output_id: str) -> str:
    for key in ("final_prompt", "prompt", "original_prompt"):
        value = str(record.get(key) or "").strip()
        if value:
            return value
    return (
        f"基于星标历史图片 {output_id} 继续修改。"
        "必须以输入图片为视觉锚点，保持主体、构图、光影、色彩、空间关系和整体风格一致。"
    )


def _int_or_none(value) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed


async def run_submitted_image_job(job_id: str, request: ImageGenerationRequest, *, edit: bool = False) -> GenerationJob | None:
    job = repository.get_job(job_id)
    if not job:
        return None
    if job.status in TERMINAL_IMAGE_STATUSES:
        return job
    try:
        if not edit:
            job, request = await _prepare_submitted_image_run(job, request)
        result = await _run_image_request(job, request, edit=edit)
        from app.services.image_recovery import watch_image
        watch_image(result)
        return result
    except dc.DocumentUnavailable as exc:
        return _document_failure(job, exc)
    except Exception as exc:
        logger.exception("V1 image background job failed: %s", job_id)
        failed = repository.get_job(job_id) or job
        failed.status = JobStatus.failed
        failed.error = ProviderError(
            code="background_job_failed",
            message="V1 image background job failed.",
            retryable=True,
            detail={
                "error_type": type(exc).__name__,
                "message": str(exc)[:1000],
            },
        )
        failed.updated_at = now_iso()
        saved = repository.save_job(failed)
        _emit_image_events(saved)
        return saved


def _document_failure(job: GenerationJob, exc: dc.DocumentUnavailable) -> GenerationJob:
    job.status = JobStatus.failed
    job.error = ProviderError(code="source_document_unreadable", message=str(exc), retryable=False)
    job.updated_at = now_iso()
    saved = repository.save_job(job)
    _emit_image_events(saved)
    return saved


def _document_context(request: ImageGenerationRequest, prompt: str) -> dict | None:
    context = asset_context_for_prompt_planner(request.asset_plan)
    if request.asset_plan:
        sources = document_sources(request.asset_plan, prompt)
    elif request.asset_ids and dc.reflow(prompt):
        sources = list(enumerate(request_reference_paths(request, max_images=len(request.asset_ids)), 1))
    else:
        return context
    if not sources:
        return context
    return {**(context or {}), "document_rule": dc.GUIDANCE, "documents": dc.collect(sources)}


async def _plan_image(request: ImageGenerationRequest, original_prompt: str, work_intensity: str):
    context = await asyncio.to_thread(_document_context, request, original_prompt)
    plan, summary = await apply_work_intensity(
        request.prompt_plan, original_prompt=original_prompt, work_intensity=work_intensity,
        provider_preference=request.provider_preference, asset_context=context,
    )
    documents = (context or {}).get("documents")
    if documents:
        draft = str(plan.variables.get("generation_prompt") or "")
        if dc.contradicts(draft):
            draft = ""
        text = "\n".join(part for part in (
            draft, original_prompt if original_prompt not in draft else "", dc.instruction(documents)
        ) if part)
        plan = plan.model_copy(update={"variables": {**plan.variables, "generation_prompt": text, "documents": documents}})
    if request.asset_plan:
        plan = apply_asset_plan_to_prompt_plan(plan, original_prompt=original_prompt, asset_plan=request.asset_plan)
    return plan, summary


async def _prepare_submitted_image_run(job: GenerationJob, request: ImageGenerationRequest) -> tuple[GenerationJob, ImageGenerationRequest]:
    if not job.prompt_plan:
        return job, request
    variables = job.prompt_plan.variables or {}
    if not variables.get("prompt_planning_pending"):
        return job, request

    original_prompt = str(variables.get("original_prompt") or job.provenance.get("original_prompt") or job.prompt_plan.main_subject)
    work_intensity = str(variables.get("pending_work_intensity") or settings.image_work_intensity)
    prompt_plan, planning_summary = await _plan_image(request, original_prompt, work_intensity)

    prompt_plan = prompt_plan.model_copy(
        update={
            "variables": {
                **prompt_plan.variables,
                "prompt_planning_pending": False,
            }
        }
    )
    job.prompt_plan = prompt_plan
    job.asset_plan = request.asset_plan
    job.provenance = {
        **job.provenance,
        "asset_mode": request.asset_mode,
        "original_prompt": original_prompt,
        "final_prompt": _history_prompt(job),
    }
    job.raw_response_summary = {
        **job.raw_response_summary,
        "prompt_planning": planning_summary,
        "asset_mode": request.asset_mode,
        "asset_plan": request.asset_plan,
        "provider_input_plan": request.asset_plan.get("provider_input_plan") if request.asset_plan else None,
        "prompt_plan": prompt_plan.variables.get("advanced_prompt_plan") if prompt_plan.variables else None,
    }
    job.updated_at = now_iso()
    request = request.model_copy(update={"prompt_plan": prompt_plan, "asset_plan": request.asset_plan})
    pending = job.raw_response_summary.get("primary_image_transport", {})
    if "submission" in pending:
        pending["submission"] = request.model_dump(mode="json")
    repository.save_job(job)
    return job, request


_primary_job_locks = WeakValueDictionary()
_primary_job_locks_guard = threading.Lock()


async def _run_image_request(
    job: GenerationJob,
    request: ImageGenerationRequest,
    *,
    edit: bool,
    allow_terminal_bridge_reconciliation: bool = False,
    settlement_owner: int | None = None,
) -> GenerationJob:
    # Serialise product checkpoint/billing/ACK, including simultaneous GET polls.
    with _primary_job_locks_guard:
        lock = _primary_job_locks.setdefault(job.id, threading.Lock())
    acquired = False
    while not acquired:
        acquired = lock.acquire(blocking=False)
        if not acquired:
            await asyncio.sleep(0.05)
    try:
        from app.services.image_recovery import settlement_paused
        current = repository.get_job(job.id)
        if current and settlement_paused(current):
            debit = current.raw_response_summary["primary_image_transport"]["debit"]
            if not settlement_owner or settlement_owner != debit.get("user_id"):
                return current
        elif settlement_owner is not None:
            return current or job
        reconciliation_task_ids = {}
        if allow_terminal_bridge_reconciliation and current:
            from app.services.primary_image_transport import overdue_bridge_task_ids
            reconciliation_task_ids = overdue_bridge_task_ids(current)
        terminal_bridge_reconciliation = bool(reconciliation_task_ids)
        original_terminal_error = current.error if terminal_bridge_reconciliation else None
        if (current and current.status in TERMINAL_IMAGE_STATUSES
                and not terminal_bridge_reconciliation):
            return current
        try:
            return await _run_image_request_owned(
                current or job,
                request,
                edit=edit,
                existing_task_ids=reconciliation_task_ids or None,
            )
        except Exception:
            interrupted = repository.get_job(job.id)
            if not interrupted or not interrupted.raw_response_summary.get("primary_image_transport"):
                raise
            if interrupted.status in TERMINAL_IMAGE_STATUSES:
                return interrupted
            if terminal_bridge_reconciliation:
                # A failed status-only read must leave the original terminal
                # state visible; it must not turn into a new generation run.
                interrupted.status = JobStatus.failed
                interrupted.error = original_terminal_error
                interrupted.updated_at = now_iso()
                return repository.save_job(interrupted)
            # A crash after pixels or debit is a checkpoint recovery, not a new execution.
            interrupted.status = JobStatus.generating
            interrupted.error = ProviderError(code="primary_reconciliation_required", message="Resume the original image task.", retryable=False)
            return repository.save_job(interrupted)
    finally:
        lock.release()


async def _run_image_request_owned(
    job: GenerationJob,
    request: ImageGenerationRequest,
    *,
    edit: bool,
    existing_task_ids: dict[str, str] | None = None,
) -> GenerationJob:
    job.status = JobStatus.generating
    job.updated_at = now_iso()
    requested_provider = request.provider_preference or settings.default_image_provider
    job.raw_response_summary = {
        **job.raw_response_summary,
        "requested_image_provider": requested_provider,
        "requested_image_model": _requested_image_model(requested_provider),
    }
    billing_result = None
    billing_rule = None
    billing_required = False
    primary = job.raw_response_summary.get("primary_image_transport", {})
    frozen_debit = primary.get("debit")
    try:
        billing_required = bool(frozen_debit) or _should_check_veyra_billing(request)
        if billing_required and not frozen_debit:
            billing_rule = await load_billing_rule(settings.veyra_billing_rule_key_v1)
            billing_required = _should_bill_veyra(request, billing_rule)
        if billing_required and billing_rule and not primary.get("request"):
            await ensure_sufficient_balance(
                user_id=int(request.veyra_user_id or 0),
                amount=float(Decimal(str(billing_rule.charge_amount)) * request.prompt_plan.count),
            )
    except (VeyraInsufficientBalance, VeyraAuthError) as exc:
        # Existing ownership, especially an uncertain debit, must remain resumable.
        job.status = JobStatus.generating if primary.get("request") else JobStatus.failed
        job.error = _billing_provider_error(exc)
        job.updated_at = now_iso()
        saved = repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
        _emit_image_events(saved)
        return saved

    current = repository.get_job(job.id)
    if current and current.status == JobStatus.canceled:
        return current
    from app.services.primary_image_transport import run_primary, finish_primary
    try:
        primary_handled = await run_primary(
            job,
            request,
            edit=edit,
            existing_task_ids=existing_task_ids,
        )
    except Exception:
        if not job.raw_response_summary.get("primary_image_transport"):
            raise
        latest = repository.get_job(job.id)
        if latest and latest.status in TERMINAL_IMAGE_STATUSES:
            return latest
        if existing_task_ids is not None:
            # A failed exact-task read stays failed; it cannot enter normal
            # execution or API fallback on a later poll.
            job.status = JobStatus.failed
            job.updated_at = now_iso()
            return repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
        # Uncertain transport or checkpoint failures never enter API fallback.
        logger.exception("Primary image transport needs reconciliation: %s", job.id)
        job.status = JobStatus.generating
        job.error = ProviderError(code="primary_reconciliation_required", message="Resume the original image task.", retryable=False)
        primary_handled = True
    if not primary_handled:
        try:
            provider = await registry.select_image(request.provider_preference)
            result = await _try_image_provider(job, request, provider, edit=edit)
            job.raw_response_summary = {**job.raw_response_summary, **result.raw_response_summary}
            job.status = JobStatus.ready
        except ProviderRuntimeError as exc:
            fallback_error = await _try_image_fallback(job, request, edit=edit, primary_error=exc)
            if fallback_error is None:
                job.status = JobStatus.ready
            else:
                job.provider = fallback_error.provider or job.provider
                job.status = JobStatus.provider_not_configured if fallback_error.code == "provider_not_configured" else JobStatus.failed
                job.error = ProviderError(
                    code=fallback_error.code,
                    message=_redact_provider_error_text(str(fallback_error)),
                    provider=fallback_error.provider,
                    retryable=fallback_error.retryable,
                    detail=_redact_provider_error_detail(fallback_error.detail),
                )
                if not job.cost_estimate:
                    job.cost_estimate = CostEstimate(provider=fallback_error.provider or "unknown", model="unknown")

    current = repository.get_job(job.id) if primary_handled else None
    if current and current.status in TERMINAL_IMAGE_STATUSES:
        return current
    if job.status == JobStatus.ready and job.outputs and billing_required and (billing_rule or frozen_debit):
        debit_parameters = dict(frozen_debit) if frozen_debit else {
            "user_id": int(request.veyra_user_id or 0),
            "amount": float(Decimal(str(billing_rule.charge_amount)) * len(job.outputs)),
            "idempotency_key": f"{billing_rule.key}:image:{job.id}",
            "source": billing_rule.source,
            "reference_id": job.id,
        }
        if primary_handled:
            debit_parameters = repository.begin_primary_finalization(job.id, debit_parameters)
            if debit_parameters is None:
                return repository.get_job(job.id) or job
            job.raw_response_summary["primary_image_transport"]["billing_finalizing"] = True
            job.raw_response_summary["primary_image_transport"]["debit"] = debit_parameters
        try:
            billing_result = await debit_balance(**debit_parameters)
            job.raw_response_summary = {
                **job.raw_response_summary,
                "veyra_billing": _billing_metadata(billing_result),
            }
            _attach_billing_metadata(job, billing_result)
        except (VeyraInsufficientBalance, VeyraAuthError) as exc:
            if not primary_handled:
                _discard_job_outputs(job)
            job.status = JobStatus.generating if primary_handled else JobStatus.failed
            if primary_handled:
                job.outputs = []
            job.error = _billing_provider_error(exc)
            if primary_handled:
                from render_bridge_primary.recovery import retry_wallet_error
                job.error.retryable = retry_wallet_error(exc, resuming=bool(frozen_debit))
                if not job.error.retryable:
                    job.error.detail = {**(job.error.detail or {}), "state": "billing_finalization_paused"}
                    job.error.message = "图片已保留，请在原任务上继续结算。"
            job.updated_at = now_iso()
            saved = repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
            _emit_image_events(saved)
            return saved
    if primary_handled and job.status == JobStatus.ready:
        job.raw_response_summary["primary_image_transport"]["delivery_pending"] = True
    job.updated_at = now_iso()
    saved = repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
    if saved.status == JobStatus.ready:
        if billing_result:
            record_veyra_usage(
                VeyraUsageRecord(
                    user_id=billing_result.user_id,
                    amount=billing_result.amount,
                    balance_after=billing_result.balance_after,
                    idempotency_key=billing_result.idempotency_key,
                    reference_id=job.id,
                    source=billing_result.source,
                    replayed=billing_result.replayed,
                )
            )
        if not primary_handled:
            _persist_history_records(saved)
        else:
            try:
                await finish_primary(saved, request)
            except Exception:
                from app.services.image_recovery import watch_delivery
                watch_delivery(saved.id)
                logger.exception("Primary image delivery pending: %s", job.id)
    _emit_image_events(saved)
    return saved


async def _try_image_provider(job: GenerationJob, request: ImageGenerationRequest, provider, *, edit: bool) -> object:
    job.provider = provider.name
    asset_plan = request.asset_plan or job.asset_plan
    if asset_plan:
        validate_asset_plan_with_provider(asset_plan, await provider.capabilities())
    job.cost_estimate = await provider.estimate_cost(request)
    result = await provider.edit(request) if edit else await provider.generate(request)
    job.provider = result.provider
    job.model = result.model
    job.outputs = _store_outputs(job, result.outputs, request=request)
    return result


async def _try_image_fallback(
    job: GenerationJob,
    request: ImageGenerationRequest,
    *,
    edit: bool,
    primary_error: ProviderRuntimeError,
) -> ProviderRuntimeError | None:
    fallback_name = registry.alternate_image_name(primary_error.provider)
    if edit or not fallback_name:
        return primary_error
    try:
        fallback_provider = await registry.select_image(fallback_name)
        result = await _try_image_provider(job, request, fallback_provider, edit=edit)
        fallback_info = {
            "from": primary_error.provider,
            "to": fallback_provider.name,
            "reason": primary_error.code,
            "primary_error": {
                "message": str(primary_error),
                "detail": primary_error.detail,
            },
        }
        for output in job.outputs:
            output.metadata = {
                **output.metadata,
                "requested_provider": primary_error.provider,
                "actual_provider": fallback_provider.name,
                "provider_fallback": fallback_info,
            }
        job.raw_response_summary = {
            **job.raw_response_summary,
            **result.raw_response_summary,
            "image_provider_fallback": fallback_info,
        }
        return None
    except ProviderRuntimeError as fallback_error:
        fallback_error.detail = {
            **fallback_error.detail,
            "primary_provider": primary_error.provider,
            "primary_error_code": primary_error.code,
            "primary_error_message": str(primary_error),
            "primary_error_detail": primary_error.detail,
            "fallback_provider": fallback_error.provider,
            "fallback_error_code": fallback_error.code,
            "fallback_error_message": str(fallback_error),
        }
        return fallback_error


def _store_outputs(job: GenerationJob, provider_outputs: list[dict], *, request: ImageGenerationRequest) -> list[GenerationOutput]:
    stored: list[GenerationOutput] = []
    for item in provider_outputs:
        output_id = item.get("primary_output_id") or make_id("out")
        output_format = item.get("format") or (job.prompt_plan.output_format if job.prompt_plan else "png")
        bridge_receipt = (item.get("primary_provenance") or {}).get("receipt_id")
        url = media_store.save_base64_output(
            job_id=job.id,
            output_id=output_id,
            b64_json=item["b64_json"],
            output_format=output_format,
            owner_id=request.veyra_user_id,
            replay_identity=bridge_receipt,
        )
        width = item.get("width")
        height = item.get("height")
        stored.append(
            GenerationOutput(
                id=output_id,
                job_id=job.id,
                url=url,
                thumbnail_url=media_store.thumbnail_url(output_id),
                preview_url=media_store.preview_url(output_id),
                format=output_format,
                width=width,
                height=height,
                version_parent_id=job.version_parent_id,
                metadata={
                    **{key: value for key, value in item.items() if key not in {"b64_json"}},
                    "actual_provider": job.provider,
                    "actual_model": job.model,
                    "requested_provider": _requested_history_provider(job),
                    "requested_model": _requested_history_model(job),
                    "veyra_user_id": request.veyra_user_id,
                    "veyra_billing": job.raw_response_summary.get("veyra_billing"),
                },
            )
        )
        output = stored[-1]
        if job.prompt_plan:
            try:
                output.score = score_image_output(job.prompt_plan, output_format, width, height)
            except Exception as exc:
                logger.warning("Optional scoring unavailable output=%s type=%s", output_id, type(exc).__name__)
        if not bridge_receipt:
            _apply_advanced_postprocess(job, output)
        try:
            review = review_image_output(job, output)
            if review:
                output.metadata["visual_review"] = review.model_dump()
                output.visual_review = review
        except Exception as exc:
            logger.warning("Optional review unavailable output=%s type=%s", output_id, type(exc).__name__)
    return stored


def _redact_provider_error_detail(detail: dict | None) -> dict:
    if not detail:
        return {}
    return {str(key): _redact_provider_error_value(value) for key, value in detail.items()}


def _redact_provider_error_value(value):
    if isinstance(value, str):
        return _redact_provider_error_text(value)
    if isinstance(value, dict):
        return {str(key): _redact_provider_error_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_provider_error_value(item) for item in value]
    return value


def _redact_provider_error_text(text: str) -> str:
    return re.sub(r"sk-[A-Za-z0-9_\-*]{8,}", "sk-***", str(text or ""))


def _persist_history_records(job: GenerationJob) -> None:
    session = repository.get_session(job.session_id) if job.session_id else None
    for output in job.outputs:
        if output.format not in {"png", "jpeg", "webp"}:
            continue
        media_store.save_history_record(
            {
                "id": output.id,
                "job_id": job.id,
                "session_id": job.session_id,
                "url": output.url,
                "thumbnail_url": output.thumbnail_url or output.url,
                "preview_url": output.preview_url or media_store.preview_url(output.id),
                "format": output.format,
                "width": output.width,
                "height": output.height,
                "provider": job.provider,
                "model": job.model,
                "requested_provider": _requested_history_provider(job),
                "requested_model": _requested_history_model(job),
                "provider_fallback": job.raw_response_summary.get("image_provider_fallback"),
                "asset_mode": job.asset_mode,
                "asset_intents": _history_asset_intents(job),
                "asset_plan": job.asset_plan,
                "asset_vision_profiles": _history_asset_vision_profiles(job),
                "provider_input_plan": _history_provider_input_plan(job),
                "visual_review": output.visual_review.model_dump() if output.visual_review else None,
                "prompt_plan": job.prompt_plan.variables.get("advanced_prompt_plan") if job.prompt_plan and job.prompt_plan.variables else None,
                "original_prompt": job.provenance.get("original_prompt") or (job.prompt_plan.variables.get("original_prompt") if job.prompt_plan and job.prompt_plan.variables else None),
                "final_prompt": _history_prompt(job),
                "source_app": session.project_id if session else None,
                "idempotency_key": job.idempotency_key,
                "work_intensity": _history_work_intensity(job),
                "work_intensity_label": _history_work_intensity_label(job),
                "prompt": _history_prompt(job),
                "size": job.prompt_plan.size if job.prompt_plan else None,
                "version_parent_id": output.version_parent_id,
                "veyra_user_id": output.metadata.get("veyra_user_id"),
                "created_at": job.created_at,
                "updated_at": job.updated_at,
            },
            only_missing=bool(job.raw_response_summary.get("primary_image_transport")),
        )


def _history_work_intensity(job: GenerationJob) -> str | None:
    if not job.prompt_plan or not job.prompt_plan.variables:
        return None
    value = job.prompt_plan.variables.get("work_intensity")
    return str(value) if value else None


def _history_work_intensity_label(job: GenerationJob) -> str | None:
    if not job.prompt_plan or not job.prompt_plan.variables:
        return None
    value = job.prompt_plan.variables.get("work_intensity_label")
    return str(value) if value else None


def _history_prompt(job: GenerationJob) -> str | None:
    if not job.prompt_plan:
        return None
    generation_prompt = job.prompt_plan.variables.get("generation_prompt") if job.prompt_plan.variables else None
    if generation_prompt:
        return str(generation_prompt)
    parts = [
        job.prompt_plan.main_subject,
        job.prompt_plan.scene,
        job.prompt_plan.style,
        job.prompt_plan.composition,
    ]
    return "，".join(part for part in parts if part)


def _history_asset_intents(job: GenerationJob) -> list[dict]:
    if not job.asset_plan:
        return []
    return [
        {
            "asset_id": item.get("asset_id"),
            "role": item.get("role"),
            "role_label": item.get("role_label"),
            "priority": item.get("priority"),
            "preservation": item.get("preservation"),
            "strength": item.get("strength"),
        }
        for item in job.asset_plan.get("assets", [])
    ]


def _history_asset_vision_profiles(job: GenerationJob) -> list[dict]:
    if not job.asset_plan:
        return []
    profiles = []
    for item in job.asset_plan.get("assets", []):
        profile = item.get("vision_profile")
        if profile:
            profiles.append(profile)
    return profiles


def _history_provider_input_plan(job: GenerationJob) -> dict | None:
    if not job.asset_plan:
        return None
    value = job.asset_plan.get("provider_input_plan")
    return dict(value) if isinstance(value, dict) else None


def _requested_history_provider(job: GenerationJob) -> str | None:
    value = job.raw_response_summary.get("requested_image_provider") if job.raw_response_summary else None
    return str(value) if value else None


def _requested_history_model(job: GenerationJob) -> str | None:
    value = job.raw_response_summary.get("requested_image_model") if job.raw_response_summary else None
    return str(value) if value else None


def _requested_image_model(provider: str | None) -> str | None:
    if provider == "gemini_image" and settings.gemini_image_generation_enabled:
        return settings.gemini_image_model
    if provider == "doubao_image":
        return settings.doubao_image_model
    if provider == "openai_gpt_image":
        return settings.openai_image_model
    return settings.default_image_model


def _should_bill_veyra(request: ImageGenerationRequest, billing_rule) -> bool:
    return bool(settings.veyra_auth_enabled and billing_rule.enabled and request.veyra_user_id and billing_rule.charge_amount > 0)


def _should_check_veyra_billing(request: ImageGenerationRequest) -> bool:
    return bool(settings.veyra_auth_enabled and request.veyra_user_id)


def _billing_metadata(result) -> dict | None:
    if not result:
        return None
    return {
        "amount": result.amount,
        "balance_after": result.balance_after,
        "idempotency_key": result.idempotency_key,
        "source": result.source,
        "replayed": result.replayed,
    }


def _attach_billing_metadata(job: GenerationJob, billing_result) -> None:
    metadata = _billing_metadata(billing_result)
    if not metadata:
        return
    for output in job.outputs:
        output.metadata = {
            **output.metadata,
            "veyra_billing": metadata,
        }


def _discard_job_outputs(job: GenerationJob) -> None:
    for output in list(job.outputs):
        media_store.delete_output_file(output_id=output.id, job_id=job.id, output_format=output.format)
        media_store.delete_history_record(output.id)
        repository.delete_output(output.id)
    job.outputs = []


def _billing_provider_error(error: Exception) -> ProviderError:
    if isinstance(error, VeyraInsufficientBalance):
        return ProviderError(
            code="veyra_insufficient_balance",
            message="账户余额不足，请先充值后再生成。",
            provider="veyra_billing",
            retryable=False,
            detail={"reason": "user_balance_insufficient"},
        )
    return ProviderError(
        code=getattr(error, "code", "veyra_billing_error"),
        message="Veyra billing failed.",
        provider="veyra_billing",
        retryable=True,
        detail={},
    )


def _submission_digest(action: str, **fields) -> str:
    """Fingerprint user inputs before planning. Preserve array order and every asset intent."""
    payload = json.dumps(
        {"action": action, **fields}, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        # Explicitly declining a right differs from inheriting an upload grant.
        default=lambda model: model.model_dump(mode="json", exclude_unset=True),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _apply_advanced_postprocess(job: GenerationJob, output: GenerationOutput) -> None:
    if not job.asset_plan:
        return
    for spec in logo_overlay_specs(job.asset_plan):
        step = _apply_logo_overlay(job, output, spec)
        output.metadata.setdefault("postprocess_steps", []).append(step)
        job.postprocess_steps.append(step)


def _apply_logo_overlay(job: GenerationJob, output: GenerationOutput, spec: dict) -> dict[str, object]:
    step = {
        "type": "logo_overlay",
        "asset_id": spec.get("asset_id"),
        "status": "failed",
    }
    try:
        from PIL import Image, ImageOps

        output_path = media_store.output_path(job_id=job.id, output_id=output.id, output_format=output.format)
        logo_path = spec["path"]
        placement = spec.get("placement") or {}
        with Image.open(output_path) as base_image, Image.open(logo_path) as logo_image:
            base = ImageOps.exif_transpose(base_image).convert("RGBA")
            logo = ImageOps.exif_transpose(logo_image).convert("RGBA")
            width_ratio = float(placement.get("width_ratio") or 0.18)
            max_width = max(1, int(base.width * max(0.01, min(width_ratio, 1.0))))
            logo.thumbnail((max_width, max_width), Image.Resampling.LANCZOS)
            x, y = _logo_position(base.size, logo.size, placement)
            opacity = float(placement.get("opacity") if placement.get("opacity") is not None else 1.0)
            if opacity < 1:
                alpha = logo.getchannel("A").point(lambda value: int(value * max(0, min(opacity, 1))))
                logo.putalpha(alpha)
            base.alpha_composite(logo, (x, y))
            if output.format == "jpeg":
                canvas = Image.new("RGB", base.size, (255, 255, 255))
                canvas.paste(base, mask=base.getchannel("A"))
                canvas.save(output_path, "JPEG", quality=94, optimize=True)
            elif output.format == "webp":
                base.save(output_path, "WEBP", quality=94, method=6)
            else:
                base.save(output_path, "PNG", optimize=True)
            output.thumbnail_url = media_store.thumbnail_url(output.id)
            output.preview_url = media_store.preview_url(output.id)
            media_store.ensure_thumbnail(output_id=output.id, source_path=output_path)
            media_store.ensure_preview(output_id=output.id, source_path=output_path)
        step.update({"status": "succeeded", "anchor": placement.get("anchor") or "bottom_right"})
        return step
    except Exception as exc:
        step["message"] = str(exc)[:300]
        return step


def _logo_position(base_size: tuple[int, int], logo_size: tuple[int, int], placement: dict) -> tuple[int, int]:
    base_width, base_height = base_size
    logo_width, logo_height = logo_size
    margin = int(min(base_width, base_height) * float(placement.get("margin_ratio") or 0.06))
    anchor = placement.get("anchor") or "bottom_right"
    if anchor == "custom" and placement.get("x_ratio") is not None and placement.get("y_ratio") is not None:
        return (
            _clamp(int(base_width * float(placement["x_ratio"]) - logo_width / 2), margin, base_width - logo_width - margin),
            _clamp(int(base_height * float(placement["y_ratio"]) - logo_height / 2), margin, base_height - logo_height - margin),
        )
    x_map = {
        "top_left": margin,
        "center_left": margin,
        "bottom_left": margin,
        "top_center": (base_width - logo_width) // 2,
        "center": (base_width - logo_width) // 2,
        "bottom_center": (base_width - logo_width) // 2,
        "top_right": base_width - logo_width - margin,
        "center_right": base_width - logo_width - margin,
        "bottom_right": base_width - logo_width - margin,
    }
    y_map = {
        "top_left": margin,
        "top_center": margin,
        "top_right": margin,
        "center_left": (base_height - logo_height) // 2,
        "center": (base_height - logo_height) // 2,
        "center_right": (base_height - logo_height) // 2,
        "bottom_left": base_height - logo_height - margin,
        "bottom_center": base_height - logo_height - margin,
        "bottom_right": base_height - logo_height - margin,
    }
    return (
        _clamp(x_map.get(anchor, x_map["bottom_right"]), margin, base_width - logo_width - margin),
        _clamp(y_map.get(anchor, y_map["bottom_right"]), margin, base_height - logo_height - margin),
    )


def _clamp(value: int, low: int, high: int) -> int:
    if high < low:
        return max(0, value)
    return max(low, min(value, high))


def _emit_image_events(job: GenerationJob) -> None:
    repository.append_event(
        job.session_id,
        "job.status",
        {"job_id": job.id, "job_type": job.job_type, "status": job.status.value, "trace_id": job.trace_id},
    )
    for output in job.outputs:
        repository.append_event(
            job.session_id,
            "generation.output",
            {"job_id": job.id, "output_id": output.id, "url": output.url, "format": output.format},
        )
