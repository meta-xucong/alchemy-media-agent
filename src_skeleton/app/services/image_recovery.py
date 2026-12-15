"""Continue only persisted primary jobs. Lab alone owns its child sequence."""
from __future__ import annotations

import asyncio
from contextlib import closing

from app.repositories import repository
from app.repositories.sqlite_json import connect
from app.schemas import ImageGenerationRequest, JobStatus
from app.services import alchemy_lab as lab, primary_image_transport as primary
from render_bridge_primary.recovery import RecoveryTasks

tasks = RecoveryTasks()


def _active_ids():
    # Read just keys once at boot, across the entire store, not the history page.
    with closing(connect(repository.database_path)) as db:
        jobs = [row[0] for row in db.execute("""
            SELECT record_key FROM v1_records WHERE namespace='jobs'
            AND json_extract(payload, '$.status')='generating'
            AND json_type(payload, '$.raw_response_summary.primary_image_transport')='object'
            AND COALESCE(json_extract(payload, '$.idempotency_key'),'') NOT LIKE 'lab:%'
            ORDER BY rowid""")]
        deliveries = [row[0] for row in db.execute("""
            SELECT record_key FROM v1_records WHERE namespace='jobs'
            AND json_extract(payload, '$.status')='ready'
            AND json_extract(payload, '$.raw_response_summary.primary_image_transport.delivery_pending')=1""")]
    with closing(connect(lab.lab_store.database_path)) as db:
        sessions = [row[0] for row in db.execute("""
            SELECT record_key FROM v1_records WHERE namespace='lab_sessions'
            AND json_extract(payload, '$.status') IN ('queued','running')
            AND json_extract(payload, '$.primary_transport')=1 ORDER BY rowid""")]
    return jobs, sessions, deliveries


async def start():
    jobs, sessions, deliveries = await asyncio.to_thread(_active_ids)
    tasks.start(2)
    for job_id in jobs:
        tasks.watch("v1", job_id, _resume_image, immediate=True)
    for session_id in sessions:
        tasks.watch("lab", session_id, _resume_lab, immediate=True)
    for job_id in deliveries:
        watch_delivery(job_id, immediate=True)


def watch_delivery(job_id, *, immediate=False):
    tasks.watch("delivery", job_id, _resume_delivery, immediate=immediate)


async def _resume_delivery(job_id):
    """Reconcile publication only. Never dispatch, review or settle from a ready row."""
    from render_bridge_primary.http import BridgeError

    job = await asyncio.to_thread(repository.get_job, job_id)
    if (not job or job.status != JobStatus.ready
            or not (job.raw_response_summary.get(primary.KEY) or {}).get("delivery_pending")):
        return False
    request = primary.frozen_request(job)
    if request:
        try:
            await primary.finish_primary(job, request)
        except (BridgeError, OSError):
            return True
    return False


def settlement_paused(job):
    return bool(job and job.status == JobStatus.generating
                and (job.raw_response_summary.get(primary.KEY) or {}).get("debit")
                and job.error and job.error.provider == "veyra_billing" and not job.error.retryable)


def _pending_image(job):
    return bool(job and job.status == JobStatus.generating
                and job.raw_response_summary.get(primary.KEY) and not settlement_paused(job)
                and getattr(job.error, "code", None) != "api_execution_unknown")


def watch_image(job):
    if _pending_image(job) and primary.product_for(job) == "v1":
        tasks.watch("v1", job.id, _resume_image)


async def _resume_image(job_id):
    from app.services.image_service import run_submitted_image_job

    job = await asyncio.to_thread(repository.get_job, job_id)
    if not _pending_image(job) or primary.product_for(job) != "v1":
        return False
    state = job.raw_response_summary[primary.KEY]
    if "submission" in state:
        request = ImageGenerationRequest.model_validate(state["submission"])
        if (state.get("request") or state.get("units") or state.get("outputs") or job.outputs
                or request.idempotency_key != job.idempotency_key or request.trace_id != job.trace_id):
            return False
        result = await run_submitted_image_job(job_id, request)
    elif state.get("request"):
        result = await primary.resume_primary_job(job_id)
    else:
        return False
    return _pending_image(result) and getattr(result.error, "code", None) != "primary_reconciliation_required"


def _active_lab(session):
    return bool(session and session.primary_transport and session.status in {"queued", "running"})


def watch_lab(session):
    if _active_lab(session):
        tasks.watch("lab", session.id, _resume_lab)


async def _resume_lab(session_id):
    session = await lab._run_lab_checkpoint_call(lab.lab_store.get, session_id)
    if not _active_lab(session):
        return False
    if not lab._LAB_SESSION_CAPACITY.acquire(blocking=False):
        return True
    try:
        for variant in session.variants:
            if variant.status == "succeeded":
                asset = variant.asset or {}
                job = await lab._run_lab_checkpoint_call(repository.get_job, asset.get("job_id"))
                if (not job or job.status != JobStatus.ready or len(job.outputs) != 1
                        or job.outputs[0].id != asset.get("output_id") or job.session_id != f"ses_{session_id}"
                        or not str(job.idempotency_key).startswith(f"lab:{session_id}:{variant.id}:attempt:")):
                    return False
                request = primary.frozen_request(job)
                if not request or request.veyra_user_id != session.veyra_user_id:
                    return False
                async with primary.transport_for("lab") as transport:
                    unit = primary.primary_request(job, request, 0)
                    primary._checked_output(transport, unit, job, 0, job.outputs[0])
            elif variant.status == "running":
                job_id = (variant.provider_metadata or {}).get("job_id")
                if job_id:
                    job = await lab._run_lab_checkpoint_call(repository.get_job, job_id)
                    if (not job or settlement_paused(job)
                            or getattr(job.error, "code", None) in {"api_execution_unknown", "primary_reconciliation_required"}):
                        return False
        result = await lab.run_exploration_session(session_id)
        return _active_lab(result)
    finally:
        lab._LAB_SESSION_CAPACITY.release()
