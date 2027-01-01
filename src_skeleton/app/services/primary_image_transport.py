"""V1/Lab adapter. Product state and billing stay outside the neutral ledger."""
from __future__ import annotations

import base64
import hashlib
import mimetypes
from pathlib import Path

from app.config import settings
from app.schemas import GenerationOutput, ImageGenerationRequest, JobStatus, ProviderError
from app.repositories import repository
from app.storage import media_store
from app.services.asset_planning import request_reference_paths

KEY = "primary_image_transport"


class PrimaryFinalizationInProgress(RuntimeError):
    """Cancellation must not hide pixels once an idempotent debit may commit."""



def primary_enabled(product):
    from render_bridge_primary import PrimarySettings
    return PrimarySettings.from_env(product=product).enabled


def transport_for(product):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    return PrimaryTransport(PrimarySettings.from_env(product=product))


def product_for(job):
    return "lab" if str(job.idempotency_key or "").startswith("lab:") else "v1"


def remember_submission(job, request):
    """Keep admitted work private until planning and balance preflight freeze it."""
    product = product_for(job)
    if (product == "lab" or request.prompt_plan.count > 1) and (
        request.provider_preference or settings.default_image_provider
    ) != "mock_image" and primary_enabled(product):
        job.raw_response_summary[KEY] = {"submission": request.model_dump(mode="json")}


def frozen_request(job):
    value = job.raw_response_summary.get(KEY, {}).get("request")
    return ImageGenerationRequest.model_validate(value) if value else None


def overdue_bridge_task_ids(job):
    """Return the frozen Bridge task IDs eligible for status-only reconciliation."""
    if (job.status not in {JobStatus.failed, JobStatus.generating}
            or getattr(job.error, "code", None) != "bridge_execution_reconciliation_overdue"):
        return {}
    primary = job.raw_response_summary.get(KEY)
    units = primary.get("units") if isinstance(primary, dict) else None
    if not isinstance(units, dict):
        return {}
    return {
        str(index): unit["task_id"]
        for index, unit in units.items()
        if isinstance(unit, dict)
        and unit.get("route") == "bridge"
        and unit.get("state") == "execution_unknown"
        and isinstance(unit.get("task_id"), str)
        and unit["task_id"].strip()
    }


def _legacy_primary_request(job, request, index, *, edit=False):
    from render_bridge_primary import PrimaryRequest, Reference
    from app.providers.openai_image import OpenAIGPTImageProvider
    plan = request.prompt_plan
    variables = plan.variables or {}
    paths = request_reference_paths(request, max_images=10000)
    refs = tuple(Reference(content=p.read_bytes(), mime_type=mimetypes.guess_type(str(p))[0] or "application/octet-stream",
                           reference_key=Path(p).stem) for p in paths)
    hard = {"output_format": plan.output_format}
    if plan.quality != "auto":
        hard["quality"] = plan.quality
    if plan.transparent_background or plan.background == "transparent":
        hard["transparent_background"] = True
    if plan.output_compression is not None:
        hard["output_compression"] = plan.output_compression
    if plan.moderation not in {None, "auto"}:
        hard["moderation"] = plan.moderation
    if variables.get("identity_repair_mask_path") or variables.get("mask"):
        hard["mask"] = True
    if variables.get("input_fidelity_required") or variables.get("input_fidelity"):
        hard["input_fidelity"] = variables.get("input_fidelity") or "high"
    if variables.get("seed") is not None:
        hard["seed"] = variables["seed"]
    if variables.get("exact_dimensions"):
        hard["exact_dimensions"] = True
    if edit or request.source_output_id:
        hard["edit_source"] = True
    if request.asset_plan:
        asset_plan = request.asset_plan
        assets = asset_plan.get("assets", []) if isinstance(asset_plan, dict) else []
        provider_plan = asset_plan.get("provider_input_plan", {}) if isinstance(asset_plan, dict) else {}
        plan_requirements = asset_plan.get("requirements", {}) if isinstance(asset_plan, dict) else {}
        has_reference_intent = bool(
            (isinstance(provider_plan, dict) and provider_plan.get("requires_image_reference"))
            or (isinstance(provider_plan, dict) and provider_plan.get("reference_image_count"))
            or any(item.get("provider_input_required") is True for item in assets if isinstance(item, dict))
        )
        expected_reference_count = (
            provider_plan.get("reference_image_count") if isinstance(provider_plan, dict) else None
        )
        has_declared_reference_count = type(expected_reference_count) is int and expected_reference_count >= 0
        if not has_declared_reference_count:
            expected_reference_count = sum(
                1 for item in assets if isinstance(item, dict)
                and item.get("provider_input_mode") == "reference_image"
                and item.get("provider_input_required") is True
            )
        if has_reference_intent and expected_reference_count < 1:
            expected_reference_count = 1
        has_reference_plan = has_reference_intent or has_declared_reference_count
        if has_reference_plan and len(refs) < expected_reference_count:
            hard["missing_reference"] = True
        elif has_reference_plan and len(refs) > expected_reference_count:
            hard["reference_plan_mismatch"] = True
        if any(item.get("provider_input_mode") == "mask_edit_source" for item in assets if isinstance(item, dict)):
            hard["mask"] = True
        if (
            (isinstance(provider_plan, dict) and provider_plan.get("requires_postprocess"))
            or (isinstance(plan_requirements, dict) and plan_requirements.get("needs_postprocess"))
            or any(
                isinstance(item, dict) and (
                    item.get("provider_input_mode") == "postprocess_only" or item.get("postprocess_steps")
                )
                for item in assets
            )
        ):
            hard["deterministic_postprocess"] = True
    if refs:
        hard["reference_semantics"] = "reference_images"
    width, height = 1024, 1024
    if plan.size:
        try:
            width, height = map(int, plan.size.lower().replace("×", "x").split("x"))
        except (ValueError, AttributeError):
            hard["size"] = plan.size
    return PrimaryRequest(
        product=product_for(job), owner_id=str(request.veyra_user_id or job.session_id or "anonymous"),
        unit_id=f"{job.id}:{index}", prompt=OpenAIGPTImageProvider()._render_prompt(plan),
        parameters={"width": width, "height": height, "image_options": {"schema_version": "1", "quality": "auto", "output_format": plan.output_format}},
        references=refs, hard_requirements=hard,
    )


def primary_request(job, request, index, *, edit=False):
    from dataclasses import replace
    from render_bridge_primary import PrimaryError, Reference
    from render_bridge_primary.codex_adapter import CODEX_ADAPTER_VERSION, codex_cli_adaptation

    version = job.raw_response_summary.get(KEY, {}).get("adapter_version")
    if version not in {None, CODEX_ADAPTER_VERSION}:
        raise PrimaryError("unsupported_frozen_adapter_version")
    unit = _legacy_primary_request(job, request, index, edit=edit)
    if version is None:
        return unit  # Existing durable identities retain their exact original digest.
    plan = request.prompt_plan
    variables = plan.variables or {}
    hard = dict(unit.hard_requirements)
    for key in ("quality", "output_format", "output_compression", "transparent_background",
                "size", "exact_dimensions", "seed", "input_fidelity", "input_fidelity_required",
                "moderation"):
        hard.pop(key, None)
    refs = unit.references
    if edit or request.source_output_id:
        source = media_store.find_output_file(request.source_output_id) if request.source_output_id else None
        if source is None:
            raise PrimaryError("primary_edit_source_unavailable")
        output = repository.get_output(request.source_output_id)
        source_job = repository.get_job(output.job_id) if output else None
        if (not output or not source_job or source_job.session_id != job.session_id
                or output.metadata.get("veyra_user_id") != request.veyra_user_id
                or source[2] != source_job.id or media_store.output_publication_blocked(output.id)):
            raise PrimaryError("primary_edit_source_not_accessible")
        path = source[0]
        source_ref = Reference(content=path.read_bytes(), mime_type=mimetypes.guess_type(str(path))[0] or "application/octet-stream",
                               reference_key=request.source_output_id or Path(path).stem)
        if source_ref not in refs:
            refs = (source_ref,) + refs
        hard.pop("edit_source", None)
    if refs:
        hard.pop("reference_semantics", None)
        hard["reference_fusion"] = True
    params = {key: getattr(plan, key) for key in (
        "quality", "size", "output_format", "output_compression", "background", "transparent_background", "count")}
    wire, _ = codex_cli_adaptation(params, len(refs))
    wire["codex_adapter"] = CODEX_ADAPTER_VERSION
    native = replace(unit, parameters=wire, hard_requirements=hard, references=refs)
    # Old frozen plans have no canvas_mode and retain their original digest.
    mode = variables.get("canvas_mode")
    if mode:
        from render_bridge_primary.canvas import Canvas, bind_canvas
        return bind_canvas(native, Canvas.parse(plan.size, exact=mode == "pixels"))
    return native


async def run_primary(job, request, *, edit=False, existing_task_ids=None):
    """Return False only for excluded legacy paths; otherwise mutate product job."""
    existing = job.raw_response_summary.get(KEY)
    if not existing and (request.provider_preference or settings.default_image_provider) == "mock_image":
        return False
    if not existing and not primary_enabled(product_for(job)):
        return False
    async with transport_for(product_for(job)) as transport:
        return await _run_owned(job, request, edit=edit, transport=transport, existing=existing,
                                existing_task_ids=existing_task_ids)


def _output_id(job_id, index):
    return "out_" + hashlib.sha256(f"{job_id}:primary:{index}".encode()).hexdigest()[:32]


def _checked_output(transport, unit, job, index, output):
    from render_bridge_primary import PrimaryError
    from render_bridge_primary.checkpoint import matches_execution, matches_original

    result = transport.cached_result(unit)
    if (output.id != _output_id(job.id, index) or output.job_id != job.id
            or output.format not in {"png", "jpeg", "webp"}
            or not matches_execution(result, output.metadata.get("primary_provenance"))):
        raise PrimaryError("bridge_checkpoint_binding_mismatch")
    path = media_store.output_path(job_id=job.id, output_id=output.id, output_format=output.format)
    versions = job.raw_response_summary[KEY].get("original_versions")
    version = versions.get(output.id, "") if versions is not None else None
    # API providers can echo the requested canvas instead of decoded dimensions.
    if (path.parent.resolve() != media_store.generated_root.resolve() / job.id
            or not matches_original(result, path, mime_type="image/" + output.format, version=version,
                                    width=output.width if result.route == "bridge" else None,
                                    height=output.height if result.route == "bridge" else None)):
        raise PrimaryError("bridge_checkpoint_original_unavailable")
    return result.route


async def _run_owned(job, request, *, edit, transport, existing, existing_task_ids=None):
    from app.services import image_service
    from app.providers.base import claimed_image_execution
    from app.providers.registry import registry
    from render_bridge_primary import PrimaryError
    from render_bridge_primary.api_outcome import api_failure_outcome, close_proven_failure, stored_failure
    from render_bridge_primary.core import can_request_withdrawal, confirmed_pre_tool_failure

    existing_task_indices = None
    if existing_task_ids is not None:
        existing_task_indices = {}
        for raw_index, task_id in existing_task_ids.items():
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                raise PrimaryError("bridge_task_identity_mismatch") from None
            if (str(index) != str(raw_index) or index < 0 or index >= request.prompt_plan.count
                    or not isinstance(task_id, str) or not task_id.strip()):
                raise PrimaryError("bridge_task_identity_mismatch")
            existing_task_indices[index] = task_id
    if existing and "submission" not in existing:
        request = frozen_request(job)
        edit = bool(existing.get("edit"))
    else:
        from render_bridge_primary.codex_adapter import CODEX_ADAPTER_VERSION
        job.raw_response_summary[KEY] = {"adapter_version": CODEX_ADAPTER_VERSION,
                                         "request": request.model_dump(mode="json"), "edit": edit,
                                         "original_versions": {}, "units": {}}
        repository.save_job(job)
    state = job.raw_response_summary[KEY]
    outputs = list(job.outputs) or [GenerationOutput.model_validate(value) for value in state.get("outputs", [])]
    job.outputs = []
    if len(outputs) > request.prompt_plan.count or (state.get("debit") and len(outputs) != request.prompt_plan.count):
        raise PrimaryError("bridge_checkpoint_binding_mismatch")
    for index in range(request.prompt_plan.count):
        unit = primary_request(job, request, index, edit=edit)
        output_id = _output_id(job.id, index)
        if index < len(outputs):
            _checked_output(transport, unit, job, index, outputs[index])
            continue
        if state["units"].get(str(index)) and not transport.has_binding(unit):
            raise PrimaryError("bridge_checkpoint_binding_missing")
        expected_task_id = existing_task_indices.get(index) if existing_task_indices is not None else None
        if (existing_task_indices is not None and expected_task_id is None
                and any(saved_index >= index for saved_index in existing_task_indices)):
            raise PrimaryError("bridge_task_binding_missing")
        result = await transport.resolve(
            unit,
            existing_only=expected_task_id is not None,
            expected_task_id=expected_task_id,
        )
        current = repository.get_job(job.id)
        if current and current.status == JobStatus.canceled:
            job.status = JobStatus.canceled
            return True
        # Overdue terminal jobs are authorized for status reconciliation only.
        if existing_task_ids is None and can_request_withdrawal(result):
            result = await transport.withdraw_stalled(unit, result)
            current = repository.get_job(job.id)
            if current and current.status == JobStatus.canceled:
                job.status = JobStatus.canceled
                return True
        if existing_task_ids is None and confirmed_pre_tool_failure(result):
            result = transport.release_unstarted_image(unit, result)
        state["units"][str(index)] = dict(result.provenance)
        repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
        if result.route == "bridge":
            job.provider = result.provenance.get("actual_provider") or "render_bridge"
            job.model = result.provenance.get("actual_model") or "unknown"
            if result.image is None:
                from render_bridge_primary.canvas import CANVAS_ERRORS
                if result.reason in CANVAS_ERRORS:
                    job.status = JobStatus.failed
                    job.error = ProviderError(code=result.reason, message=CANVAS_ERRORS[result.reason], retryable=False)
                    return True
                attention_code = result.provenance.get("attention_code")
                terminal_attention = attention_code in {
                    "codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue",
                }
                job.status = (JobStatus.canceled if result.state == "canceled" else
                              JobStatus.failed if result.state in {"failed", "expired"} or terminal_attention else
                              JobStatus.generating)
                from app.integrations.render_bridge.attention import MESSAGES as BRIDGE_ATTENTION_MESSAGES
                if attention_code in BRIDGE_ATTENTION_MESSAGES:
                    job.error = ProviderError(
                        code=f"bridge_{attention_code}",
                        message=BRIDGE_ATTENTION_MESSAGES[attention_code],
                        retryable=False,
                    )
                    return True
                if result.reason == "bridge_store_busy":
                    message = "Render Bridge input storage stayed busy; no remote image task was created."
                elif result.state == "failed":
                    message = (
                        "Render Bridge confirmed this image task failed. No image was returned. "
                        "Start a new image request to try again."
                    )
                elif result.state == "expired":
                    message = (
                        "Render Bridge marked this image task expired. No image was returned. "
                        "Review the task status before submitting another request."
                    )
                elif result.state == "canceled":
                    message = "This Render Bridge image task was canceled. No image was returned."
                else:
                    message = "Render Bridge owns this image; resume the same task."
                job.error = ProviderError(code=f"bridge_{result.state}", message=message, retryable=False)
                return True
            image = result.image
            resized = bool(result.provenance.get("canvas", {}).get("resized"))
            item = {"b64_json": base64.b64encode(image.content).decode(), "format": image.mime_type.split("/")[-1], "width": image.width, "height": image.height,
                    "primary_output_id": output_id, "bridge_original": not resized,
                    "original_size": result.provenance.get("canvas", {}).get("native_bytes", len(image.content)),
                    "primary_provenance": dict(result.provenance)}
            outputs.extend(image_service._store_outputs(job, [item], request=request))
        else:
            previous = stored_failure(result)
            if previous:
                _stop_api(job, previous[1])
                return True
            if result.state != "api_ready":
                _stop_api(job, {"request_state": "accepted_unknown"})
                return True
            provider = await registry.select_image(request.provider_preference)
            single = request.model_copy(update={"prompt_plan": request.prompt_plan.model_copy(update={"count": 1})})
            job.provider = provider.name
            if single.asset_plan:
                image_service.validate_asset_plan_with_provider(single.asset_plan, await provider.capabilities())
            job.cost_estimate = await provider.estimate_cost(single)
            if not transport.claim_api(unit):
                _stop_api(job, {"request_state": "accepted_unknown"})
                return True
            try:
                with claimed_image_execution(result.execution_key):
                    generated = await provider.edit(single) if edit else await provider.generate(single)
            except Exception as exc:
                _, outcome = api_failure_outcome(exc)
                close_proven_failure(transport, unit, outcome)
                state["units"][str(index)] = dict(transport.cached_result(unit).provenance)
                _stop_api(job, outcome)
                return True
            current = repository.get_job(job.id)
            if current and current.status == JobStatus.canceled:
                job.status = JobStatus.canceled
                return True
            if len(generated.outputs) != 1:
                job.status = JobStatus.failed
                job.error = ProviderError(code="primary_output_count_mismatch", message="Provider returned an unexpected output count.", retryable=False)
                return True
            job.provider, job.model = generated.provider, generated.model
            # In a partially completed batch, disabling Bridge can create the
            # API binding only at claim time. Read that binding for this output.
            provenance = result.provenance or transport.cached_result(unit).provenance
            state["units"][str(index)] = dict(provenance)
            item = {**generated.outputs[0], "primary_output_id": output_id, "primary_provenance": dict(provenance)}
            outputs.extend(image_service._store_outputs(job, [item], request=request))
        if "original_versions" in state:
            from render_bridge_primary.checkpoint import file_version
            path = media_store.output_path(job_id=job.id, output_id=output_id, output_format=outputs[index].format)
            state["original_versions"][output_id] = file_version(path)
        # Job.outputs is publication authority. Keep partial/before-billing
        # materializations only in the private recovery checkpoint.
        state["outputs"] = [output.model_dump(mode="json") for output in outputs]
        job.outputs = []
        repository.save_job(job, primary_reconciliation_task_ids=existing_task_ids)
        _checked_output(transport, unit, job, index, outputs[index])
    # An earlier file can disappear during a later provider call. Verify the
    # prefix again before exposing the batch to the existing debit boundary.
    for index, output in enumerate(outputs[:-1]):
        unit = primary_request(job, request, index, edit=edit)
        _checked_output(transport, unit, job, index, output)
    job.outputs = outputs
    job.status, job.error = JobStatus.ready, None
    return True


def _stop_api(job, outcome):
    if outcome["request_state"] == "terminal_failed":
        job.status = JobStatus.failed
        code, message = "api_rejected", f"The image API rejected this request (HTTP {outcome['status_code']})."
    elif outcome["request_state"] == "not_submitted":
        job.status = JobStatus.failed
        code, message = "api_not_submitted", "The image API request could not be sent."
    else:
        job.status = JobStatus.generating
        code, message = "api_execution_unknown", "The API may have accepted this request. Automatic retry is disabled."
    job.error = ProviderError(code=code, message=message, retryable=False)


async def finish_primary(job, request):
    from render_bridge_primary.http import BridgeError
    state = job.raw_response_summary.get(KEY)
    if not state:
        return
    async with transport_for(product_for(job)) as transport:
        durable = repository.get_job(job.id)
        if (durable is None or durable.status != JobStatus.ready
                or len(durable.outputs) != request.prompt_plan.count):
            return
        state = durable.raw_response_summary[KEY]
        units, routes = [], []
        for index, output in enumerate(durable.outputs):
            unit = primary_request(durable, request, index, edit=bool(state.get("edit")))
            if repository.get_output_delete_claim(output.id) or not repository.get_output(output.id):
                return
            routes.append(_checked_output(transport, unit, durable, index, output))
            units.append(unit)
        if state.get("delivery_pending"):
            from app.services.image_service import _persist_history_records
            _persist_history_records(durable)
        # Confirm the entire batch before completing a claim or releasing any original.
        for unit, route in zip(units, routes, strict=True):
            if route == "api":
                transport.complete_api(unit)
        transport.request_retirement(units)
        first_error = None
        for index, (unit, route) in enumerate(zip(units, routes, strict=True)):
            if route == "bridge":
                try:
                    await transport.acknowledge(unit, registration_ref=f"{job.id}:{index}")
                except BridgeError as exc:
                    # Record every unit's ACK intent even when an earlier reply
                    # is lost. Never turn a ready batch into fresh generation.
                    if first_error is None:
                        first_error = exc
        if first_error is not None:
            raise first_error
        if state.get("delivery_pending"):
            repository.complete_primary_delivery(job.id, [o.id for o in durable.outputs])


async def resume_primary_job(job_id, *, settlement_owner=None):
    from app.services.image_service import _run_image_request
    job = repository.get_job(job_id)
    if not job or not frozen_request(job):
        return job
    if job.status == JobStatus.ready:
        if job.raw_response_summary[KEY].get("delivery_pending"):
            try:
                await finish_primary(job, frozen_request(job))
            except Exception:
                from app.services.image_recovery import watch_delivery
                watch_delivery(job.id)
        return job
    overdue_tasks = overdue_bridge_task_ids(job)
    if overdue_tasks:
        # A reconciliation-overdue failure is a user-visible stop, but it is
        # not proof that the Bridge task stopped. Query each exact frozen task
        # identity first. Once a task returns its image, the original batch may
        # continue with later, never-submitted units under normal routing rules.
        return await _run_image_request(
            job,
            frozen_request(job),
            edit=bool(job.raw_response_summary[KEY].get("edit")),
            allow_terminal_bridge_reconciliation=True,
        )
    if job.status in {JobStatus.failed, JobStatus.canceled, JobStatus.rejected}:
        return job
    return await _run_image_request(job, frozen_request(job), edit=bool(job.raw_response_summary[KEY].get("edit")),
                                    settlement_owner=settlement_owner)


async def cancel_primary_job(job_id):
    job = repository.get_job(job_id)
    if not job or not job.raw_response_summary.get(KEY) or job.status in {JobStatus.ready, JobStatus.failed, JobStatus.rejected}:
        return job
    job.status = JobStatus.canceled
    saved = repository.save_job(job)  # Atomically refuses cancellation after billing entry.
    if saved.status != JobStatus.canceled:
        raise PrimaryFinalizationInProgress("Image billing finalization is already in progress.")
    request = frozen_request(job)
    if request is None:
        return saved  # Canceled between admission and the first provider binding.
    async with transport_for(product_for(job)) as transport:
        owner = str(request.veyra_user_id or job.session_id or "anonymous")
        for unit_id in transport.bindings_for(product_for(job), owner, f"{job.id}:"):
            try:
                await transport.cancel_binding(product_for(job), owner, unit_id)
            except Exception:
                pass  # Never resubmit or invoke API after uncertain cancellation.
    return repository.get_job(job.id)


def public_image_job(job):
    """Project safe route evidence without changing the durable recovery record."""
    if job is not None and getattr(job, "submission_digest", None):
        job = job.model_copy(update={"submission_digest": None})
    if job is None or not job.raw_response_summary.get(KEY):
        return job
    state = job.raw_response_summary[KEY]
    allowed = {
        "policy_version", "product", "profile", "route", "state", "reason", "origin_key", "canvas", "api_http_status",
        "execution_key", "task_id", "receipt_id", "attempt_id", "execution_profile_id",
        "execution_profile_revision", "actual_provider", "provider_evidence", "actual_model",
        "model_evidence", "queue_count", "queue_limit", "queue_observed_at", "queue_snapshot_diagnostic",
    }
    units = {}
    for index, provenance in state.get("units", {}).items():
        safe = {key: value for key, value in provenance.items() if key in allowed}
        if isinstance(provenance.get("image"), dict):
            safe["image"] = {key: value for key, value in provenance["image"].items()
                             if key in {"mime_type", "width", "height", "size"}}
        units[index] = safe
    summary = {**job.raw_response_summary, KEY: {"units": units, "billing_finalizing": bool(state.get("billing_finalizing"))}}
    return job.model_copy(update={"raw_response_summary": summary}, deep=True)
