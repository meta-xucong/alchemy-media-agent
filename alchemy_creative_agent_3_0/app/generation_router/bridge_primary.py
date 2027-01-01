"""V3's canonical-request adapter, not a planning/router/native-gateway replacement."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import mimetypes
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from threading import Lock
from dataclasses import replace
from pathlib import Path

from app.providers.base import ProviderRuntimeError, claimed_image_execution
from app.schemas import ImageGenerationResult
from app.services.asset_planning import reference_image_paths
from render_bridge_primary.api_outcome import api_failure_outcome as _api_failure_outcome, close_proven_failure, stored_failure
from render_bridge_primary.canvas import CANVAS_ERRORS, Canvas, bind_canvas
from render_bridge_primary.checkpoint import matches_execution, matches_original

CONTEXT = "v3_bridge_primary_context"
PROVENANCE = "render_bridge_primary"
POLL_SECONDS = 1.0
# Default for direct adapter callers that do not supply a provider budget.
POLL_BUDGET_SECONDS = 285.0
FINAL_STATUS_CHECK_SECONDS = 15.0
_BRIDGE_WAIT_STATES = {
    "queued", "running", "bridge_submission_unknown", "execution_unknown", "awaiting_user", "artifacts_ready",
}
_BRIDGE_STOP_ATTENTION = {
    "codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue",
}


def bridge_wait_enabled():
    from render_bridge_primary import PrimaryError, PrimarySettings, pending_count

    try:
        config = PrimarySettings.from_env(product="v3")
        return config.enabled or pending_count(config.state_dir) > 0
    except (PrimaryError, OSError, ValueError, sqlite3.Error):
        return False


def bridge_provider_timeout_seconds(client_timeout, *, gateway_managed):
    margin = 5.0 if gateway_managed else 15.0
    return max(720.0, client_timeout + margin) + FINAL_STATUS_CHECK_SECONDS


def _bridge_waiting(result):
    return (
        result.route == "bridge"
        and result.image is None
        and result.state in _BRIDGE_WAIT_STATES
        and result.provenance.get("attention_code") not in _BRIDGE_STOP_ATTENTION
    )



class BatchAdmissionGate:
    """Per-job durable cancellation, serialized with the next unit admission.

    The database is separate from the neutral unit journal. Holding this tiny
    per-job transaction through initial resolve prevents a cancellation from
    missing a concurrently admitted next unit. Other jobs do not share a lock.
    """
    def __init__(self, settings, owner_id, job_id):
        key = hashlib.sha256((str(owner_id) + "\0" + str(job_id)).encode()).hexdigest()
        self.path = settings.state_dir / "v3_batches" / (key + ".sqlite3")

    async def __aenter__(self):
        def acquire():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=120, check_same_thread=False)
            try:
                db.execute("CREATE TABLE IF NOT EXISTS batch (id INTEGER PRIMARY KEY, canceled INTEGER NOT NULL)")
                db.execute("INSERT OR IGNORE INTO batch VALUES (1, 0)")
                db.commit()
                db.execute("BEGIN IMMEDIATE")
                return db
            except BaseException:
                db.close()
                raise
        acquisition = asyncio.create_task(asyncio.to_thread(acquire))
        try:
            self.db = await asyncio.shield(acquisition)
        except asyncio.CancelledError:
            # Repeated cancellation must not detach a thread holding a SQLite writer lock.
            while not acquisition.done():
                try:
                    await asyncio.shield(acquisition)
                except asyncio.CancelledError:
                    continue
            if not acquisition.cancelled():
                acquisition.result().close()
            raise
        return self

    @property
    def canceled(self):
        return bool(self.db.execute("SELECT canceled FROM batch WHERE id=1").fetchone()[0])

    def cancel(self):
        self.db.execute("UPDATE batch SET canceled=1 WHERE id=1")

    def assert_current(self):
        if self.canceled:
            raise _error("bridge_batch_cancel_requested")

    async def __aexit__(self, *_):
        try:
            self.db.commit()
        finally:
            self.db.close()


def _gate_for(settings, app_request):
    context = dict(app_request.prompt_plan.variables.get(CONTEXT) or {})
    return BatchAdmissionGate(settings, context.get("owner_id"), context.get("job_id"))


def _error(code, provenance=None, *, provider="render_bridge", message=None, api_error_type=None,
           api_transport_outcome=None):
    code = str(code)
    if provider == "render_bridge" and not code.startswith("bridge_"):
        code = "bridge_" + code
    not_submitted = isinstance(provenance, dict) and provenance.get("reason") == "bridge_store_busy"
    if message is None:
        message = (
            "Render Bridge input storage stayed busy; no remote image task was created. Retry the request later."
            if not_submitted else
            "The existing image execution must be recovered; no API fallback was called."
        )
    outcome = (
        {"request_state": "not_submitted", "retryability": "safe_to_retry"}
        if not_submitted else
        {"request_state": "accepted_unknown", "retryability": "status_required"}
    )
    if provider == "render_bridge" and code in CANVAS_ERRORS:
        outcome = {"request_state": "terminal_failed", "retryability": "never"}
    if provider == "api" and isinstance(api_transport_outcome, dict):
        outcome = {
            "request_state": api_transport_outcome["request_state"],
            "retryability": api_transport_outcome["retryability"],
        }
    return ProviderRuntimeError(
        message,
        provider=provider, detail={
            "failure_code": code, "transport_retry_terminal": True,
            "transport_retry_owner": "render_bridge_primary",
            "transport_outcome": outcome,
            PROVENANCE: dict(provenance or {}),
            **({"api_error_type": api_error_type} if api_error_type else {}),
            **({"api_transport_outcome": api_transport_outcome} if api_transport_outcome else {}),
        },
    )


def _source_request(app_request, *, native_defaults=False):
    from render_bridge_primary import PrimaryRequest, Reference

    plan = app_request.prompt_plan
    variables = dict(plan.variables or {})
    context = dict(variables.get(CONTEXT) or {})
    if not context.get("unit_id") or not context.get("owner_id") or not context.get("job_id"):
        raise _error("bridge_unit_identity_missing")
    asset_plan = app_request.asset_plan or variables.get("asset_plan") or {}
    assets = asset_plan.get("assets", [])
    paths = reference_image_paths(asset_plan, max_images=max(1, len(assets) + 1))
    canvas = variables.get("identity_repair_canvas_path")
    if canvas:
        paths = [Path(str(canvas)), *paths]
    references = tuple(Reference(Path(path).read_bytes(), mimetypes.guess_type(str(path))[0] or "application/octet-stream",
                                 reference_key=Path(path).stem) for path in paths)
    # Do not let a missing materialized file silently become text-only generation.
    if any(item.get("provider_input_mode") == "reference_image" and not reference_image_paths({"assets": [item]}, max_images=1)
           for item in assets):
        raise _error("bridge_reference_materialization_missing")
    size = str("1024x1024" if native_defaults else plan.size or "1024x1024").split("x")
    if len(size) != 2 or not all(part.isdigit() for part in size):
        raise _error("bridge_invalid_frozen_dimensions")
    input_plan = asset_plan.get("provider_input_plan") or {}
    truth_layers = input_plan.get("reference_truth_layers") or []
    strong_identity = context.get("strong_identity") or any(
        isinstance(item, dict) and "identity" in str(item.get("truth_layer", ""))
        for item in truth_layers
    )
    hard = {
        "output_format": plan.output_format,
        "transparent_background": bool(plan.transparent_background or plan.background == "transparent"),
        "background": plan.background if plan.background not in (None, "auto") else None,
        "output_compression": plan.output_compression,
        "mask": bool(variables.get("identity_repair_mask_path") or variables.get("mask")),
        "input_fidelity": variables.get("input_fidelity"),
        "input_fidelity_required": bool(variables.get("input_fidelity_required")),
        "strong_identity": bool(strong_identity),
        "reference_fusion": bool(context.get("reference_fusion") or len(references) > 1),
        "required_reference_conditioning": any(
            item.get("provider_input_required") is True or item.get("strength") == "hard"
            for item in assets if item.get("provider_input_mode") == "reference_image"
        ),
        "moderation": plan.moderation if plan.moderation not in (None, "auto") else None,
    }
    # Preserve every explicitly requested typed option, including future hard
    # options that this adapter cannot faithfully translate. They must reject
    # admission, not disappear from a hint-only prompt.
    for key, value in dict(variables.get("provider_image_options") or {}).items():
        if key not in {"schema_version", "quality", "output_format", "size"}:
            hard["option_" + key] = value
    return PrimaryRequest(
        product="v3", owner_id=context["owner_id"], unit_id=context["unit_id"],
        prompt=str(variables.get("generation_prompt") or ""),
        parameters={"width": int(size[0]), "height": int(size[1]),
                    "image_options": {"schema_version": "1", "quality": plan.quality, "output_format": plan.output_format}},
        references=references, hard_requirements=hard,
    )


def _codex_transparency_supported(capabilities, profile):
    if not isinstance(capabilities, dict):
        return False
    profiles = capabilities.get("profiles")
    if not isinstance(profiles, list):
        return False
    selected = next((item for item in profiles
                     if isinstance(item, dict) and item.get("execution_profile_id") == profile
                     and item.get("execution_profile_revision") == "1"), None)
    if not selected:
        return False
    parameter_contract = selected.get("parameter_contract")
    if not isinstance(parameter_contract, dict):
        return False
    adapter = parameter_contract.get("codex_adapter")
    if not isinstance(adapter, dict):
        return False
    options = adapter.get("image_options_contract")
    if not isinstance(options, dict):
        return False
    transparency = options.get("transparent_background")
    if not isinstance(transparency, dict):
        return False
    values = transparency.get("values")
    return isinstance(values, list) and any(type(value) is bool and value is True for value in values)


def request_for(app_request, transport=None, capabilities=None):
    """New units opt in; durable legacy digests remain authoritative on replay.

    Unsupported rendering, fidelity, and identity hints use Codex native
    defaults as best-effort semantics. Masks, postprocessing, and unknown
    operations are not equivalent to prompt/reference hints and stay gated.
    """
    from render_bridge_primary.codex_adapter import CODEX_ADAPTER_VERSION, codex_cli_adaptation

    source = _source_request(app_request, native_defaults=True)
    plan = app_request.prompt_plan
    options = dict(plan.variables.get("provider_image_options") or {})
    background = plan.background if plan.background not in (None, "auto") else options.get("background")
    params = {**options, "background": background,
              "transparent_background": bool(plan.transparent_background or
                  options.get("transparent_background") is True or
                  options.get("background") == "transparent" or
                  plan.background == "transparent")}
    wire, _ = codex_cli_adaptation(params, len(source.references))
    wire["codex_adapter"] = CODEX_ADAPTER_VERSION
    requested_wire = dict(wire)
    requested_transparency = params["transparent_background"]
    profile = transport.settings.profile if transport is not None else "codex-image"
    if requested_transparency and not _codex_transparency_supported(capabilities, profile):
        image_options = dict(wire.get("image_options") or {})
        image_options.pop("transparent_background", None)
        if set(image_options) <= {"schema_version"}:
            wire.pop("image_options", None)
        else:
            wire["image_options"] = image_options
    prior_optional = {"quality", "size", "width", "height", "aspect_ratio", "output_format",
                      "output_compression", "seed", "input_fidelity", "background",
                      "transparent_background"}
    optional = prior_optional | {
        "moderation", "count", "provider_hint", "strong_identity",
        "input_fidelity_required", "required_reference_conditioning",
    }
    # These are guarantees/options, not separate image operations. Keep every
    # materialized reference and let Codex ImageGen apply its native defaults.
    native_default_requirements = {
        "strong_identity", "input_fidelity_required", "required_reference_conditioning",
    }
    requirements = {key: value for key, value in source.hard_requirements.items()
                    if key not in optional and key not in native_default_requirements
                    and not (key.startswith("option_") and key[7:] in optional)}
    asset_plan = app_request.asset_plan or plan.variables.get("asset_plan") or {}
    assets = asset_plan.get("assets", [])
    if ((asset_plan.get("requirements") or {}).get("needs_postprocess") or
            (asset_plan.get("provider_input_plan") or {}).get("requires_postprocess") or
            any(item.get("provider_input_mode") == "postprocess_only" or item.get("postprocess_steps")
                for item in assets)):
        requirements["deterministic_postprocess"] = True
    if any(item.get("provider_input_mode") == "mask_edit_source" for item in assets):
        requirements["mask_edit"] = True
    native = replace(source, parameters=wire, hard_requirements=requirements)
    context = plan.variables.get(CONTEXT) or {}
    canvas = Canvas.parse(context.get("canvas"), exact=context.get("exact_pixels"))
    framed = bind_canvas(native, canvas)
    if transport is not None:
        # Invalid legacy dimensions had no admissible legacy request. Still
        # allow exact recovery of a previously normalized native unit.
        try:
            legacy = _source_request(app_request)
        except ProviderRuntimeError as exc:
            if exc.detail.get("failure_code") != "bridge_invalid_frozen_dimensions":
                raise
            candidates = (native,)
        else:
            # Preserve exact recovery for pre-defaulting V3 journals. Historical
            # tasks keep their original capability contract and payload.
            prior_requirements = {
                key: value for key, value in source.hard_requirements.items()
                if key not in prior_optional and not (key.startswith("option_") and key[7:] in prior_optional)
            }
            prior_params = {**options, "background": plan.background,
                            "transparent_background": bool(plan.transparent_background or
                                options.get("transparent_background") is True or
                                plan.background == "transparent")}
            prior_wire = codex_cli_adaptation(prior_params, len(source.references))[0]
            prior_native = replace(source, parameters={**prior_wire, "codex_adapter": CODEX_ADAPTER_VERSION},
                                  hard_requirements=prior_requirements)
            supported_native = replace(source, parameters=requested_wire,
                                       hard_requirements=requirements)
            candidates = (legacy, prior_native, supported_native, native)
        # The transparent variant may have been admitted with a different
        # capability snapshot. Never change a pre-existing unit's digest.
        candidates += (framed, bind_canvas(replace(native, parameters=requested_wire), canvas))
        matched = transport.match_existing_request(candidates)
        if matched is not None:
            return matched
    return framed


def output_id(provenance):
    key = str(provenance.get("execution_key") or provenance.get("origin_key") or "")
    if not key:
        raise _error("bridge_checkpoint_identity_missing")
    return "v3_output_" + hashlib.sha256(key.encode()).hexdigest()[:20]


def _projection(result):
    projection = {"route": result.route, "state": result.state, "reason": result.reason,
                  "origin_key": result.origin_key, "execution_key": result.execution_key,
                  "task_id": result.task_id, "receipt_id": result.receipt_id}
    if result.provenance.get("v3_canvas_route", {}).get("mode") == "recovery":
        projection["canvas_recovered"] = True
    if result.route == 'bridge' and result.provenance.get('execution_profile_id') == 'alchemy-exact-image':
        projection.update(execution_profile_id='alchemy-exact-image', executor_kind='openai_images_api')
    if result.provenance.get("canvas"):
        projection["canvas"] = result.provenance["canvas"]
    rejection = result.provenance.get("capability_rejection")
    if isinstance(rejection, dict):
        projection["capability_rejection"] = rejection
    failure_stage = result.provenance.get("bridge_failure_stage")
    if isinstance(failure_stage, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", failure_stage):
        projection["bridge_failure_stage"] = failure_stage
    bridge_error_code = result.provenance.get("bridge_error_code")
    if isinstance(bridge_error_code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", bridge_error_code):
        projection["bridge_error_code"] = bridge_error_code
    bridge_http_status = result.provenance.get("bridge_http_status")
    if type(bridge_http_status) is int and 100 <= bridge_http_status <= 599:
        projection["bridge_http_status"] = bridge_http_status
    from render_bridge_primary.http import SAFE_TRANSPORT_ERROR_CLASSES
    transport_error_class = result.provenance.get("bridge_transport_error_class")
    if transport_error_class in SAFE_TRANSPORT_ERROR_CLASSES:
        projection["bridge_transport_error_class"] = transport_error_class
    attention_code = result.provenance.get("attention_code")
    if isinstance(attention_code, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", attention_code):
        projection["attention_code"] = attention_code
    return projection


def _cached_result(record, provenance):
    return ImageGenerationResult(provider=record.provider, model=record.model or "",
        outputs=[{"b64_json": base64.b64encode(Path(record.file_path).read_bytes()).decode(),
                  "mime_type": record.mime_type, "format": record.output_format,
                  "width": record.width, "height": record.height, PROVENANCE: provenance}])


def _bound_original(record, result, job_id):
    if (not job_id or record.job_id != job_id
            or not matches_execution(result, (record.metadata or {}).get(PROVENANCE))
            or record.output_id != output_id(_projection(result))):
        return False
    return matches_original(result, Path(record.file_path), mime_type=record.mime_type,
                            version=record.metadata.get("local_file_version"), width=record.width, height=record.height)


def _durable_original(record, result, job_id, *, allow_pending_ack=False):
    allowed_states = {"acked"} if result.route == "bridge" else {"api_completed"}
    if allow_pending_ack and result.route == "bridge":
        allowed_states.add("artifacts_ready")
    return (result.state in allowed_states
            and (record.metadata or {}).get("render_bridge_primary_checkpoint_complete") is True
            and _bound_original(record, result, job_id))


def _existing_without_binding(output_store, unit):
    return output_store.get_output(output_id({"execution_key": unit.execution_key})) is not None


def resumable_project_batch(record, output_store):
    """Only re-enter the original series with an unbroken, proven prefix."""
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    from render_bridge_primary.core import confirmed_pre_tool_failure

    settings = PrimarySettings.from_env(product="v3")
    if not settings.enabled:
        return False
    md = record.request.metadata
    owner = str(md.get("veyra_user_id") or md.get("owner_user_id") or "server") + ":" + md["project_id"]
    job = record.job_id
    priorities = {asset.asset_id: asset.priority for asset in record.planning_result.series_plan.assets}
    expected = [f"{job}:{plan.asset_id}:{priorities[plan.asset_id]}:0:0"
                for plan in record.planning_result.generation_plans]
    units = PrimaryTransport.read_batch(settings, "v3", owner, job + ":")
    for key in tuple(units):
        if not key.endswith(":canvas"):
            continue
        child = units.pop(key)
        parent_key = key.removesuffix(":canvas")
        parent = units.get(parent_key)
        if (parent is None or parent.route != "bridge" or parent.reason != "bridge_canvas_mismatch"
                or child.route != "api" or child.provenance.get("v3_canvas_route", {}).get("mode") != "recovery"):
            return False
        units[parent_key] = child
    if len(set(expected)) != len(expected) or set(units) != set(expected[:len(units)]):
        return False
    outputs = {item.output_id: item for item in output_store.list_by_job(job)}
    if record.generation_result is not None and len(outputs) != len(expected):
        return False
    if not units:
        # An executor-queued batch has never crossed the per-job admission gate.
        return not outputs and not BatchAdmissionGate(settings, owner, job).path.exists()
    for index, key in enumerate(expected[:len(units)]):
        result = units[key]
        original = outputs.pop(output_id(_projection(result)), None)
        if original is not None:
            if (result.state not in {"acked", "artifacts_ready", "api_completed", "api_execution_unknown"}
                    or not _bound_original(original, result, job)):
                return False
        elif index != len(units) - 1 or not (
            (result.route == "api" and (result.state == "api_ready" or
                (result.state == "api_execution_unknown" and result.image is not None
                 and result.provenance.get("v3_canvas_route"))))
            or (result.route == "bridge" and (
                result.state == "preflight" or _bridge_waiting(result)
                or (result.state == "artifacts_ready" and result.image is not None)
                or confirmed_pre_tool_failure(result)
            ))
        ):
            return False
    return not outputs


async def retire_checkpoint(app_request, record):
    """Best-effort duplicate cleanup, never a new execution or native deletion."""
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    if not (record.metadata or {}).get(PROVENANCE):
        return False
    transport = PrimaryTransport(PrimarySettings.from_env(product="v3"))
    try:
        request = _checkpoint_unit(request_for(app_request, transport), record.metadata[PROVENANCE])
        # No resolve/network here: cleanup must not admit an unbound task.
        result = transport.cached_result(request)
        if result is None:
            return False
        job_id = app_request.prompt_plan.variables[CONTEXT]["job_id"]
        return _durable_original(record, result, job_id, allow_pending_ack=True) and transport.request_retirement([request])
    finally:
        await transport.close()


_canvas_active = set()
_canvas_active_lock = Lock()


@contextmanager
def _canvas_activity(owner_id, job_id, unit_id, active):
    """A claimed request is only called 'generating' while this process is sending it."""
    key = (owner_id, job_id, unit_id)
    if active:
        with _canvas_active_lock:
            _canvas_active.add(key)
    try:
        yield
    finally:
        if active:
            with _canvas_active_lock:
                _canvas_active.discard(key)


def canvas_recovery_active(owner_id, job_id):
    with _canvas_active_lock:
        return any(owner == owner_id and job == job_id for owner, job, _ in _canvas_active)


def _canvas_child(request):
    return replace(request, unit_id=request.unit_id + ":canvas")


def _checkpoint_unit(request, provenance):
    if provenance.get("canvas_recovered"):
        return _canvas_child(request)
    return request


def _canvas_result(result):
    image = result.image
    provenance = _projection(result)
    return ImageGenerationResult(
        provider="openai_gpt_image", model=result.provenance["v3_canvas_route"]["model"],
        outputs=[{"b64_json": base64.b64encode(image.content).decode("ascii"),
                  "mime_type": image.mime_type, "format": image.mime_type.split("/")[-1],
                  "width": image.width, "height": image.height, PROVENANCE: provenance}],
        raw_response_summary={PROVENANCE: provenance},
    )


async def generate(app_request, legacy_generate, output_store, *, poll_budget_seconds=None,
                   canvas_provider_factory=None):
    from render_bridge_primary import PrimarySettings, PrimaryTransport, PrimaryError
    from render_bridge_primary.http import BridgeError
    from render_bridge_primary.core import can_request_withdrawal, confirmed_pre_tool_failure

    poll_budget = POLL_BUDGET_SECONDS if poll_budget_seconds is None else max(0.0, float(poll_budget_seconds))
    deadline = time.monotonic() + poll_budget
    settings = PrimarySettings.from_env(product="v3")
    # Preserve disabled legacy behavior, but never hide an existing durable unit.
    if not settings.enabled and not (settings.state_dir / "primary.sqlite3").exists():
        context = (app_request.prompt_plan.variables or {}).get(CONTEXT) or {}
        if context.get("owner_id") and context.get("unit_id"):
            from render_bridge_primary import PrimaryRequest
            unit = PrimaryRequest("v3", context["owner_id"], context["unit_id"], "", {})
            if _existing_without_binding(output_store, unit):
                raise _error("bridge_checkpoint_binding_missing")
        return await legacy_generate(app_request)
    transport = PrimaryTransport(settings)
    try:
        capabilities = None
        plan = app_request.prompt_plan
        options = dict(plan.variables.get("provider_image_options") or {})
        transparency_requested = bool(plan.transparent_background or
            options.get("transparent_background") is True or
            options.get("background") == "transparent" or plan.background == "transparent")
        if transparency_requested:
            try:
                capabilities = await transport.capabilities()
            except BridgeError:
                # Capability uncertainty means use the CLI's native default;
                # the normal resolve call remains authoritative for availability.
                capabilities = None
        request = request_for(app_request, transport, capabilities=capabilities)
        context = dict(app_request.prompt_plan.variables.get(CONTEXT) or {})
        certified = None
        needs_native_canvas = False
        prefer_exact_bridge = False
        if settings.enabled and canvas_provider_factory and os.environ.get("ALCHEMY_V3_CERTIFIED_CANVAS"):
            from .certified_canvas import canvas_policy, certified_request, requires_native_canvas

            policy = canvas_policy()
            needs_native_canvas = requires_native_canvas(request, policy)
            certified = certified_request(app_request, request, canvas_provider_factory(), policy)
            prefer_exact_bridge = bool(certified and needs_native_canvas
                and policy.get('bridge_exact_profile') == 'alchemy-exact-image'
                and certified[0]['size'] == '864x1536' and certified[0]['mime_type'] == 'image/png'
                and certified[0]['model'] == 'gpt-image-2' and not transparency_requested)
        async with _gate_for(settings, app_request) as gate:
            gate.assert_current()
            owned_batch = transport.bindings_for("v3", request.owner_id, context["job_id"] + ":")
            bound = transport.has_unit(request)
            if not bound and _existing_without_binding(output_store, request):
                raise _error("bridge_checkpoint_binding_missing")
            use_legacy = not settings.enabled and not bound and not owned_batch
            if not bound and not use_legacy:
                if needs_native_canvas and not certified:
                    raise _error("v3_canvas_route_not_certified", provider="api",
                                 message="No certified renderer is available for this canvas and reference mode. No image was requested.",
                                 api_transport_outcome={"request_state": "not_submitted", "retryability": "never"})
                if certified:
                    transport.prepare_v3_canvas(request, certified[0], prefer_exact_bridge=prefer_exact_bridge)
            result = None if use_legacy else await transport.resolve(request)
        if use_legacy:
            return await legacy_generate(app_request)
        while _bridge_waiting(result):
            if can_request_withdrawal(result):
                async with _gate_for(settings, app_request) as gate:
                    gate.assert_current()
                    result = await transport.withdraw_stalled(request, result)
                if not _bridge_waiting(result):
                    break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            await asyncio.sleep(min(POLL_SECONDS, remaining))
            try:
                async with asyncio.timeout(deadline - time.monotonic()):
                    result = await transport.resolve(
                        request, existing_only=bool(result.task_id), expected_task_id=result.task_id,
                    )
            except TimeoutError:
                break
        if _bridge_waiting(result) and result.task_id:
            # Spend the reserved window on the original task and receipt only.
            try:
                async with asyncio.timeout(FINAL_STATUS_CHECK_SECONDS):
                    result = await transport.resolve(request, existing_only=True, expected_task_id=result.task_id)
            except TimeoutError:
                pass
        if can_request_withdrawal(result):
            async with _gate_for(settings, app_request) as gate:
                gate.assert_current()
                result = await transport.withdraw_stalled(request, result)
        if result.route == "bridge" and result.reason == "bridge_canvas_mismatch":
            child = _canvas_child(request)
            async with _gate_for(settings, app_request) as gate:
                gate.assert_current()
                recovery = transport.cached_result(child)
                if (recovery is None and certified and certified[0]["mode"] == "recovery"
                        and output_store.get_output(output_id(_projection(result))) is None):
                    recovery = transport.prepare_v3_canvas(child, certified[0], recovery_parent=request)
                if recovery is not None:
                    request, result = child, recovery
        provenance = _projection(result)
        if result.reason in CANVAS_ERRORS:
            raise _error(result.reason, provenance, provider="api" if result.route == "api" else "render_bridge",
                         message=CANVAS_ERRORS[result.reason],
                         api_transport_outcome={"request_state": "terminal_failed", "retryability": "never"})
        if result.route == "api" and result.reason == "v3_canvas_invalid_output":
            raise _error(result.reason, provenance, provider="api",
                         message="The image bytes could not be verified. The request was not repeated.",
                         api_transport_outcome={"request_state": "terminal_failed", "retryability": "never"})
        if result.route == "bridge" and provenance.get("attention_code") in _BRIDGE_STOP_ATTENTION:
            from app.integrations.render_bridge.attention import MESSAGES

            attention_code = provenance["attention_code"]
            raise _error(attention_code, provenance, message=MESSAGES[attention_code])
        existing = output_store.get_output(output_id(provenance))
        if existing is not None:
            if not _bound_original(existing, result, context["job_id"]):
                raise _error("bridge_checkpoint_binding_mismatch", provenance)
            if (result.route == "bridge" and result.image is None
                    and (existing.metadata or {}).get("render_bridge_primary_checkpoint_complete") is not True):
                raise _error("bridge_checkpoint_original_unavailable", provenance)
            return _cached_result(existing, provenance)
        if confirmed_pre_tool_failure(result):
            async with _gate_for(settings, app_request) as gate:
                gate.assert_current()
                result = transport.release_unstarted_image(request, result)
                provenance = _projection(result)
        if result.route == "bridge" and result.image is None:
            if result.state in _BRIDGE_WAIT_STATES:
                raise _error("bridge_wait_budget_exhausted", provenance)
            raise _error(result.state, provenance)
        if result.route == "api":
            canvas_route = result.provenance.get("v3_canvas_route")
            if canvas_route and result.image is not None:
                return _canvas_result(result)
            if canvas_route and result.state == "api_ready" and (not certified or canvas_route != certified[0]):
                raise _error("v3_canvas_route_not_certified", provenance, provider="api",
                             message="The certified canvas route is no longer enabled. No image was requested.",
                             api_transport_outcome={"request_state": "not_submitted", "retryability": "never"})
            previous = stored_failure(result)
            if previous:
                code, outcome = previous
                raise _error(code, provenance, provider="api", api_transport_outcome=outcome,
                             message="The original API execution ended without an image. It was not repeated.")
            async with _gate_for(settings, app_request) as gate:
                gate.assert_current()
                if not transport.claim_api(request):
                    raise _error(
                        "api_execution_unknown", provenance, provider="api",
                        message="The API may already have accepted this request, so automatic retry is disabled.",
                    )
            try:
                with claimed_image_execution(result.execution_key), _canvas_activity(
                    request.owner_id, context["job_id"], request.unit_id,
                    bool(canvas_route and canvas_route["mode"] == "recovery"),
                ):
                    response = await legacy_generate(certified[1] if canvas_route else app_request)
            except asyncio.CancelledError as exc:
                failure_code, api_outcome = _api_failure_outcome(exc)
                raise _error(
                    failure_code, provenance, provider="api",
                    message="The API request was interrupted and its result is unknown, so automatic retry is disabled.",
                    api_error_type=exc.__class__.__name__,
                    api_transport_outcome=api_outcome,
                ) from None
            except Exception as exc:
                failure_code, api_outcome = _api_failure_outcome(exc)
                close_proven_failure(transport, request, api_outcome)
                messages = {
                    "not_submitted": "The API request was not sent.",
                    "terminal_failed": "The API rejected this image request.",
                    "accepted_unknown": "The API result is unknown and automatic retry is disabled.",
                }
                raise _error(
                    failure_code, provenance, provider="api",
                    message=messages[api_outcome["request_state"]],
                    api_error_type=exc.__class__.__name__,
                    api_transport_outcome=api_outcome,
                ) from None
            if canvas_route:
                from .certified_canvas import checked_output
                from render_bridge_primary.core import OriginalImage

                checked, canvas = checked_output(
                    response.outputs[0] if len(response.outputs) == 1 else {},
                    request.canvas, canvas_route["size"], canvas_route["mime_type"],
                )
                async with _gate_for(settings, app_request) as gate:
                    gate.assert_current()
                    if checked is None:
                        failure = "bridge_canvas_mismatch" if canvas else "v3_canvas_invalid_output"
                        result = transport.finish_v3_canvas_api(request, canvas, failure=failure)
                        raise _error(failure, _projection(result), provider="api",
                                     message=CANVAS_ERRORS.get(failure, "The image bytes could not be verified."),
                                     api_transport_outcome={"request_state": "terminal_failed", "retryability": "never"})
                    image = OriginalImage(base64.b64decode(checked["b64_json"]), checked["mime_type"],
                                          checked["width"], checked["height"])
                    result = transport.finish_v3_canvas_api(request, canvas, image=image)
                return _canvas_result(result)
            if len(response.outputs) != 1 or not response.outputs[0].get("b64_json"):
                raise _error(
                    "api_output_contract_invalid", provenance, provider="api",
                    message="The API fallback returned an unusable image response; its execution outcome must be checked before retrying.",
                )
            for output in response.outputs:
                output[PROVENANCE] = provenance
            return response
        if result.image is None:
            raise _error(result.state, provenance)
        image = result.image
        return ImageGenerationResult(provider="render_bridge",
            model=provenance.get("execution_profile_id", settings.profile),
            outputs=[{"b64_json": base64.b64encode(image.content).decode(), "mime_type": image.mime_type,
                      "format": image.mime_type.split("/")[-1], "width": image.width, "height": image.height,
                  PROVENANCE: provenance}],
            raw_response_summary={PROVENANCE: provenance})
    except PrimaryError as exc:
        raise _error(exc.code) from None
    finally:
        await transport.close()


async def checkpoint(app_request, record):
    """ACK only after the normal V3 candidate output checkpoint exists."""
    from render_bridge_primary import PrimarySettings, PrimaryTransport

    provenance = (record.metadata or {}).get(PROVENANCE)
    if not provenance:
        return
    transport = PrimaryTransport(PrimarySettings.from_env(product="v3"))
    try:
        request = _checkpoint_unit(request_for(app_request, transport), provenance)
        result = transport.cached_result(request)
        if not _bound_original(record, result, app_request.prompt_plan.variables[CONTEXT]["job_id"]):
            raise _error("bridge_checkpoint_not_current")
        if provenance["route"] == "api":
            transport.complete_api(request)
        else:
            # ACK failures do not discard durable pixels or force regeneration.
            try:
                await transport.acknowledge(request, record.output_id)
            except Exception:
                pass
    finally:
        await transport.close()


async def assert_bridge_checkpoint_current(app_request, output_store=None, *, provenance=None):
    """Reconcile the durable cancellation latch without submitting a new unit."""
    from render_bridge_primary import PrimarySettings, PrimaryTransport, PrimaryError

    settings = PrimarySettings.from_env(product="v3")
    transport = PrimaryTransport(settings)
    try:
        request = _checkpoint_unit(request_for(app_request, transport), provenance or {})
        async with _gate_for(settings, app_request) as gate:
            gate.assert_current()
        if not transport.has_unit(request):
            raise _error("bridge_checkpoint_binding_missing")
        result = (transport.cached_result(request) if (provenance or {}).get("reason") == "v3_certified_canvas"
                  else await transport.resolve(request))
        if result is None:
            raise _error("bridge_checkpoint_binding_missing")
        if result.route == "api" and result.provenance.get("v3_canvas_route"):
            if result.state in {"api_execution_unknown", "api_completed"} and result.image is not None:
                return
            native = output_store.get_output(output_id(_projection(result))) if output_store is not None else None
            if native is not None and _durable_original(native, result, app_request.prompt_plan.variables[CONTEXT]["job_id"]):
                return
            raise _error("bridge_checkpoint_not_current", _projection(result))
        if result.route != "bridge":
            raise _error("bridge_checkpoint_not_current", _projection(result))
        if result.image is None:
            native = output_store.get_output(output_id(_projection(result))) if output_store is not None else None
            if native is None or not _durable_original(native, result, app_request.prompt_plan.variables[CONTEXT]["job_id"]):
                raise _error("bridge_checkpoint_not_current", _projection(result))
    except PrimaryError as exc:
        raise _error(exc.code) from None
    finally:
        await transport.close()
