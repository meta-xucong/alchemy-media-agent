"""V2-native adapter; imports only the product-neutral Bridge transport."""
from __future__ import annotations

import base64
import json
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from app.config import settings
from app.repositories import repository
from app.providers.images.base import V2ImageProviderError, V2ImageProviderOutput, V2ImageProviderResult
from app.schemas import CreateImageJobRequest
from app.services import task_queue
from app.services.uploaded_assets import uploaded_asset_path

ATTENTION_MESSAGES = {
    "api_not_submitted": "生图请求未发往 API，请检查生图服务配置。",
    "codex_image_tool_arguments_rejected": "Codex 图片工具拒绝了不支持的参数，生图请求未发送。",
    "api_execution_unknown": "API 执行结果未知（请求可能已到达上游）；系统不会自动重试，以免重复生成或扣费。本次未收到可展示的图片。",
    "codex_turn_timed_out": "Codex 生图超过 600 秒；本机进程已停止，Bridge 确认后已释放执行名额，但上游可能仍完成。重新生成可能产生重复结果；本任务不会自动切换 API。",
    "codex_turn_timeout_unconfirmed": "Codex 生图超过 600 秒，但 Bridge 未能确认本机进程已退出；名额仍被占用并等待对账。本任务不会自动切换 API。",
    "execution_reconciliation_overdue": "执行租约已过期，但没有证据证明上游执行已停止。任务仍保留在 Bridge 中，请核对同一任务。",
}

def transport(job_id: str | None = None):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    config = PrimarySettings.from_env(product="v2")
    client = PrimaryTransport(config)
    async def fence_request(_request):
        task_queue.ensure_current_claim()
        if job_id is not None:
            ensure_not_cancelled(job_id)
    client.client.http.event_hooks["request"].append(fence_request)
    return client


def enabled() -> bool:
    # Do not initialize a transport ledger merely to inspect configuration.
    from render_bridge_primary import PrimarySettings
    return PrimarySettings.from_env(product="v2").enabled


_LEGACY_FROZEN_PATHS: dict[str, Path] = {}


def _path(key: str) -> Path:
    legacy = _LEGACY_FROZEN_PATHS.get(key)
    if legacy is not None and legacy.is_file():
        return legacy
    name = base64.urlsafe_b64encode(key.encode("utf-8")).decode("ascii").rstrip("=")
    return settings.data_dir / "render_bridge_primary" / "requests" / ("v2_" + name + ".json")


def _legacy_frozen_record(key: str) -> dict | None:
    kind, _, identity = key.partition(":")
    field = {"job": "job_id", "task": "queue_task_id"}.get(kind)
    if field is None or not identity:
        return None
    root = settings.data_dir / "render_bridge_primary" / "requests"
    marker = (json.dumps(field) + ": " + json.dumps(identity)).encode("utf-8")
    for candidate in (sorted(root.glob("*.json")) if root.exists() else ()):
        stem = candidate.stem
        if len(stem) != 64 or any(char not in "0123456789abcdef" for char in stem):
            continue
        matched = False
        try:
            with candidate.open("rb") as handle:
                overlap = b""
                while chunk := handle.read(65536):
                    sample = overlap + chunk
                    if marker in sample:
                        matched = True
                        break
                    overlap = sample[-len(marker):]
            if not matched:
                continue
            record = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if isinstance(record, dict) and record.get(field) == identity:
            _LEGACY_FROZEN_PATHS[key] = candidate
            return record
    return None


def load_frozen(job_id: str | None = None) -> dict | None:
    claim = task_queue.current_claim()
    key = f"task:{claim.task_id}" if claim is not None and job_id is None else f"job:{job_id}"
    path = _path(key)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return _legacy_frozen_record(key)


def frozen_request(record: dict) -> CreateImageJobRequest:
    return CreateImageJobRequest.model_validate(record["request"])


def _delivery_canvas(plan):
    from render_bridge_primary.canvas import Canvas
    from app.services.canvas_intent import resolve_canvas_intent

    variables = plan.user_variables
    lock = variables.get("aspect_lock")
    lock = lock if isinstance(lock, dict) else {}
    params = plan.provider_parameters
    # A manual ratio preset also looks like "1024x1536". Keep the lock's
    # source rather than guessing pixel intent from the spelling of the value.
    raw_prompt = variables.get("user_prompt")
    if raw_prompt is None and "aspect_lock" not in variables:
        raw_prompt = plan.prompt
    explicit, exact = resolve_canvas_intent(raw_prompt or "")
    if explicit:
        return Canvas.parse(explicit, exact=exact)
    if lock.get("locked"):
        return Canvas.parse(lock.get("value"), exact=lock.get("source") == "output.size")
    if "aspect_lock" not in variables:
        # Direct /image/jobs calls have no orchestrated lock.
        pixels = Canvas.parse(params.get("size"), exact=variables.get("size_mode") != "aspect")
        if pixels:
            return pixels
        if params.get("width") and params.get("height"):
            return Canvas.parse(f"{params['width']}x{params['height']}", exact=True)
    return Canvas.parse(params.get("aspect_ratio")) or Canvas.parse(params.get("size"))


def freeze(request: CreateImageJobRequest, job_id: str, created_at: datetime, qr: bool) -> dict:
    existing = load_frozen() if task_queue.current_claim() else load_frozen(job_id)
    if existing is not None:
        return existing
    references = []
    requirements = {}
    for image in request.input_images:
        if not image.provider_input_required:
            continue
        path = uploaded_asset_path(image.asset_id)
        if path is None or not path.is_file():
            requirements["missing_reference"] = True
            continue
        references.append({"content": base64.b64encode(path.read_bytes()).decode(),
                           "mime_type": image.mime_type or "image/png", "reference_key": image.asset_id})
        if image.constraint_strength in {"strong", "required"}:
            requirements["reference_fusion"] = True
            requirements["input_fidelity"] = "high"
    variables = request.prompt_plan.user_variables
    delivery = variables.get("reference_delivery") or {}
    if qr or (isinstance(delivery, dict) and (delivery.get("deterministic_text_overlay") or {}).get("items")):
        requirements["deterministic_postprocess"] = True
    record = {"adapter_version": "codex_cli_imagegen_v1", "versioned_cache": True,
              "request": request.model_dump(mode="json"), "job_id": job_id,
              "created_at": created_at.isoformat(), "qr": qr, "references": references,
              "requirements": requirements, "queue_task_id": task_queue.current_claim().task_id if task_queue.current_claim() else None}
    canvas = _delivery_canvas(request.prompt_plan)
    if canvas:
        record["canvas"] = asdict(canvas)
    def persist():
        keys = [f"job:{job_id}"]
        claim = task_queue.current_claim()
        if claim is not None:
            keys.append(f"task:{claim.task_id}")
        for key in keys:
            target = _path(key)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(f".{os.getpid()}.tmp")
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
    task_queue.persist_claimed_operation(persist)
    return record


def primary_request(record: dict):
    from render_bridge_primary import PrimaryRequest, Reference
    request = frozen_request(record)
    params = dict(request.prompt_plan.provider_parameters)
    requirements = dict(record["requirements"])
    prompt = str(request.prompt_plan.user_variables.get("generation_prompt") or request.prompt_plan.prompt)
    if request.prompt_plan.negative_prompt:
        prompt += "\nNegative constraints:\n" + request.prompt_plan.negative_prompt
    return PrimaryRequest(product="v2", owner_id=str(request.veyra_user_id or "local"),
        unit_id=record["job_id"], prompt=prompt, parameters=params,
        references=tuple(Reference(content=base64.b64decode(ref["content"]), mime_type=ref["mime_type"],
                                   reference_key=ref.get("reference_key") or str(index))
                         for index, ref in enumerate(record["references"])),
        hard_requirements=requirements)


def provider_result(result, *, parameter_adaptation: dict | None = None) -> V2ImageProviderResult:
    image = result.image
    provenance = {key: getattr(result, key, None) for key in ("route", "state", "reason", "origin_key", "task_id", "receipt_id", "execution_key")}
    transport_provenance = getattr(result, "provenance", {})
    if isinstance(transport_provenance, dict):
        for key in ("attempt_id", "deadline", "canvas"):
            value = transport_provenance.get(key)
            if value is not None:
                provenance[key] = value
    if parameter_adaptation:
        if provenance.get("canvas"):
            for key in ("size", "aspect_ratio", "width", "height"):
                parameter_adaptation["defaults_applied"].pop(key, None)
        provenance["parameter_adaptation"] = parameter_adaptation
    return V2ImageProviderResult(provider="render_bridge", model="render-bridge-primary",
        outputs=[V2ImageProviderOutput(b64_json=base64.b64encode(image.content).decode(),
            mime_type=image.mime_type, format=image.mime_type.split("/")[-1], width=image.width, height=image.height,
            metadata={"render_bridge_primary": provenance,
                      "width": image.width, "height": image.height, "original_size_bytes": len(image.content),
                      "preserve_original_bytes": True})],
        raw_response_summary={"render_bridge_primary": provenance})


class BridgeWait(Exception):
    def __init__(self, state: str, *, terminal: bool = False, deadline: str | None = None,
                 attention_code: str | None = None, poll_failed: bool = False,
                 api_http_status: int | None = None, api_request_id: str | None = None):
        self.state, self.terminal, self.deadline = state, terminal, deadline
        self.attention_code = attention_code
        self.poll_failed = poll_failed
        self.api_http_status = api_http_status
        self.api_request_id = api_request_id
        super().__init__(state)


def ensure_not_cancelled(job_id: str):
    job = repository.get_image_job(job_id)
    if job is not None and job.status == "cancelled":
        raise BridgeWait("canceled", terminal=True)


def _codex_cli_adaptation(params: dict, reference_count: int) -> tuple[dict, dict]:
    from render_bridge_primary.codex_adapter import codex_cli_adaptation
    return codex_cli_adaptation(params, reference_count)

def _legacy_unit_request(record: dict, index: int):
    request = primary_request(record)
    params = dict(request.parameters)
    requirements = dict(request.hard_requirements)
    width, height = params.get("width", 1024), params.get("height", 1024)
    size = str(params.get("size") or "")
    if "x" in size:
        try:
            width, height = (int(value) for value in size.split("x", 1))
        except ValueError:
            requirements["size"] = size
    elif size and size not in {"auto", "default"}:
        requirements["size"] = size
    if params.get("aspect_ratio"):
        requirements["aspect_ratio"] = params["aspect_ratio"]
    if any(params.get(key) not in {None, "", "auto", "default"} for key in ("size", "width", "height")):
        requirements["exact_dimensions"] = True
    # Never discard meaningful provider options merely because the wire lacks them.
    for key, value in params.items():
        if key not in {"count", "width", "height", "size", "seed", "provider_hint", "aspect_ratio"} and value is not None:
            requirements[key] = value
    wire = {"width": int(width), "height": int(height)}
    if "seed" in params:
        wire["seed"] = params["seed"]
    if "output_format" in params or "quality" in params:
        wire["image_options"] = {"schema_version": "1", "quality": params.get("quality", "auto"),
                                 "output_format": params.get("output_format", "png")}
    return replace(request, unit_id=f"{record['job_id']}:{index}", parameters=wire, hard_requirements=requirements)


def _normalized_unit_request(record: dict, index: int, *, versioned: bool):
    request = primary_request(record)
    requirements = dict(request.hard_requirements)
    requirements.pop("input_fidelity", None)
    wire, _ = _codex_cli_adaptation(dict(request.parameters), len(request.references))
    if versioned:
        wire["codex_adapter"] = "codex_cli_imagegen_v1"
    return replace(request, unit_id=f"{record['job_id']}:{index}", parameters=wire,
                   hard_requirements=requirements)


def _unit_request(record: dict, index: int, client=None):
    """Reconstruct frozen semantics, never upgrade an already journaled unit."""
    from render_bridge_primary import PrimaryError
    version = record.get("adapter_version")
    if version == "codex_cli_imagegen_v1":
        from render_bridge_primary.canvas import Canvas, bind_canvas
        unit = _normalized_unit_request(record, index, versioned=True)
        return bind_canvas(unit, Canvas(**record["canvas"])) if "canvas" in record else unit
    if version is not None:
        raise PrimaryError("unsupported_frozen_adapter_version")
    # PR38 and PR39 both wrote unversioned frozen records. Their existing
    # journal digest, not current capabilities, is the authority for recovery.
    try:
        legacy = _legacy_unit_request(record, index)
    except (ValueError, TypeError):
        # PR39 normalization accepted some values that PR38 could not parse.
        # They may resume only if their exact PR39 digest was already journaled.
        if client is not None:
            matched = client.match_existing_request((
                _normalized_unit_request(record, index, versioned=False),))
            if matched is not None:
                return matched
        raise PrimaryError("legacy_request_invalid") from None
    if client is not None:
        matched = client.match_existing_request((legacy,
            _normalized_unit_request(record, index, versioned=False)))
        if matched is not None:
            return matched
    # No journal means no known admission. Preserve the older strict contract
    # rather than silently weakening an unversioned request's original intent.
    return legacy


def _count(record: dict) -> int:
    return max(1, min(int(frozen_request(record).prompt_plan.provider_parameters.get("count", 1)), 8))


def _cache_path(record: dict, index: int) -> Path:
    return _path(f"result:{record['job_id']}:{index}")


@contextmanager
def _cleanup_db():
    path = settings.data_dir / 'render_bridge_primary' / 'cleanup.sqlite3'
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=1)
    try:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS cleanup (job_id TEXT PRIMARY KEY, checked_at REAL NOT NULL DEFAULT 0)')
            db.execute("""CREATE TABLE IF NOT EXISTS cache_versions (
                job_id TEXT, slot INTEGER, version TEXT NOT NULL, PRIMARY KEY(job_id, slot))""")
            yield db
    finally:
        db.close()


def request_cache_cleanup(job_id: str):
    """Durable intent, not permission to erase pending generation/settlement."""
    if load_frozen(job_id) is None: return
    with _cleanup_db() as db:
        db.execute('INSERT OR IGNORE INTO cleanup(job_id) VALUES(?)', (job_id,))


def _retire_completed_cache(record, client):
    job = repository.get_image_job(record['job_id'])
    if job is None or job.status != 'completed': return False
    if not record.get('cache_retired'):
        # Synthetic test transports need not implement storage lifecycle hooks.
        retire = getattr(client, 'retire_units', None)
        if retire is None or not retire(tuple(_unit_request(record, i, client) for i in range(_count(record)))):
            return False
    record = dict(record, cache_retired=True, references=[])
    keys = [f"job:{record['job_id']}"]
    if record.get('queue_task_id'): keys.append(f"task:{record['queue_task_id']}")
    for key in keys:
        path = _path(key)
        temporary = path.with_suffix(f'.{os.getpid()}.retire.tmp')
        with temporary.open('w', encoding='utf-8') as handle:
            json.dump(record, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    for index in range(_count(record)):
        _cache_path(record, index).unlink(missing_ok=True)
    with _cleanup_db() as db:
        db.execute('DELETE FROM cleanup WHERE job_id=?', (record['job_id'],))
        db.execute('DELETE FROM cache_versions WHERE job_id=?', (record['job_id'],))
    return True


def cleanup_published_job_cache(job_id: str):
    """No-network deletion hook; pending ACK keeps bytes for later maintenance."""
    record = load_frozen(job_id)
    if record is None: return False
    request_cache_cleanup(job_id)
    from render_bridge_primary import PrimarySettings, PrimaryTransport, PrimaryError
    try:
        client = PrimaryTransport(PrimarySettings.from_env(product='v2'), client=object())
        return _retire_completed_cache(record, client)
    except PrimaryError:
        logging.getLogger(__name__).warning('V2 Bridge completed-cache cleanup deferred by its safety guard')
        return False


def publication_pending() -> bool:
    path = settings.data_dir / 'render_bridge_primary' / 'cleanup.sqlite3'
    if not path.exists():
        return False
    with _cleanup_db() as db:
        return db.execute("SELECT 1 FROM cleanup LIMIT 1").fetchone() is not None


async def maintain_completed_caches(limit=8):
    """Bounded existing-worker maintenance; ACK only, never render or bill."""
    path = settings.data_dir / 'render_bridge_primary' / 'cleanup.sqlite3'
    if not path.exists(): return 0
    with _cleanup_db() as db:
        jobs = db.execute('SELECT job_id FROM cleanup ORDER BY checked_at, job_id LIMIT ?',
                          (max(0, min(int(limit), 32)),)).fetchall()
    completed = 0
    for (job_id,) in jobs:
        with _cleanup_db() as db:
            db.execute('UPDATE cleanup SET checked_at=? WHERE job_id=?', (time.time(), job_id))
        try:
            record = load_frozen(job_id)
            job = repository.get_image_job(job_id)
            if record is None or job is None or job.status != 'completed': continue
            if await acknowledge(record, repair_history=True): completed += 1
        except (ValueError, KeyError, TypeError):
            # A malformed historical cache stays protected. It cannot stop the
            # ordinary queue worker or authorize a fresh image/debit attempt.
            logging.getLogger(__name__).warning('V2 Bridge malformed completed cache retained for inspection')
    return completed


async def generate(record: dict, select_provider):
    """Per-output routing; earlier accepted/completed units are never regenerated."""
    client = transport(record["job_id"])
    try:
        return await _generate(record, select_provider, client)
    finally:
        await client.close()


def _write_checkpoint(record, index, result):
    cache = _cache_path(record, index)
    cache.parent.mkdir(parents=True, exist_ok=True)
    temporary = cache.with_suffix(f".{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(result.model_dump_json())
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, cache)
    if record.get("versioned_cache"):
        from render_bridge_primary.checkpoint import file_version
        with _cleanup_db() as db:
            db.execute("INSERT INTO cache_versions VALUES (?, ?, ?)",
                       (record["job_id"], index, file_version(cache)))


def _read_checkpoint(record, index, client, unit, *, native=None):
    cache = _cache_path(record, index)
    from render_bridge_primary import PrimaryError
    from render_bridge_primary.checkpoint import matches_execution, matches_original

    if record.get("versioned_cache"):
        from render_bridge_primary.checkpoint import version_matches
        with _cleanup_db() as db:
            row = db.execute("SELECT version FROM cache_versions WHERE job_id=? AND slot=?",
                             (record["job_id"], index)).fetchone()
        if not row or not version_matches(cache, row[0]):
            raise BridgeWait("bridge_checkpoint_original_unavailable", terminal=True)

    try:
        decision = client.cached_result(unit)
        result = V2ImageProviderResult.model_validate_json(cache.read_text(encoding="utf-8"))
        output, = result.outputs
        content = base64.b64decode(output.b64_json, validate=True)
    except (ValueError, PrimaryError) as exc:
        raise BridgeWait("bridge_checkpoint_invalid", terminal=True) from exc
    proof = output.metadata.get("render_bridge_primary")
    if not matches_execution(decision, proof):
        raise BridgeWait("bridge_checkpoint_binding_mismatch", terminal=True)
    bridge = decision.route == "bridge"
    if (bridge != (result.provider == "render_bridge")
            or bridge and (output.metadata.get("preserve_original_bytes") is not True
                           or len(content) != output.metadata.get("original_size_bytes"))):
        raise BridgeWait("bridge_checkpoint_binding_mismatch", terminal=True)
    dimensions = dict(width=output.width if bridge else None, height=output.height if bridge else None)
    if not matches_original(decision, content, mime_type=output.mime_type, **dimensions):
        raise BridgeWait("bridge_checkpoint_original_unavailable", terminal=True)
    if native is not None:
        path = Path(native.metadata.get("storage_path") or "")
        parent = settings.storage_dir.resolve() / "outputs" / native.job_id
        if (not matches_execution(decision, native.metadata.get("render_bridge_primary"))
                or path.resolve().parent != parent or path.stem != native.output_id
                or not matches_original(decision, path, mime_type=native.metadata.get("mime_type"),
                                        version=native.metadata.get("local_file_version"), **dimensions)):
            raise BridgeWait("bridge_checkpoint_original_unavailable", terminal=True)
    return result


async def _generate(record: dict, select_provider, client):
    from app.providers.images import V2ImageProviderRequest
    from render_bridge_primary import PrimaryError
    from render_bridge_primary.api_outcome import api_failure_outcome, close_proven_failure, stored_failure
    from render_bridge_primary.core import can_request_withdrawal, confirmed_pre_tool_failure

    if record.get('cache_retired'):
        raise BridgeWait('bridge_cache_retired', terminal=True)
    request = frozen_request(record)
    all_outputs = []
    providers = []
    count = _count(record)
    for index in range(count):
        task_queue.ensure_current_claim()
        ensure_not_cancelled(record["job_id"])
        try:
            unit = _unit_request(record, index, client)
        except PrimaryError as exc:
            raise BridgeWait(exc.code, terminal=True) from exc
        cache = _cache_path(record, index)
        if cache.exists():
            result = _read_checkpoint(record, index, client, unit)
        else:
            if task_queue.bridge_finalization_started(record["job_id"]):
                raise BridgeWait("bridge_checkpoint_original_unavailable", terminal=True)
            if record.get("versioned_cache"):
                with _cleanup_db() as db:
                    if db.execute("SELECT 1 FROM cache_versions WHERE job_id=? AND slot>=?",
                                  (record["job_id"], index)).fetchone():
                        raise BridgeWait("bridge_checkpoint_original_unavailable", terminal=True)
            if any(_cache_path(record, later).exists() for later in range(index + 1, count)):
                raise BridgeWait("bridge_checkpoint_binding_missing", terminal=True)
            try:
                decision = await client.resolve(unit)
                if can_request_withdrawal(decision):
                    task_queue.ensure_current_claim()
                    ensure_not_cancelled(record["job_id"])
                    decision = await client.withdraw_stalled(unit, decision)
                if confirmed_pre_tool_failure(decision):
                    ensure_not_cancelled(record["job_id"])
                    decision = task_queue.persist_claimed_operation(
                        lambda: client.release_unstarted_image(unit, decision)
                    )
            except PrimaryError as exc:
                raise BridgeWait(exc.code, terminal=True) from exc
            task_queue.ensure_current_claim()
            ensure_not_cancelled(record["job_id"])
            if decision.route == "bridge":
                if decision.image is None:
                    from render_bridge_primary.canvas import CANVAS_ERRORS
                    if decision.reason in CANVAS_ERRORS:
                        raise BridgeWait(decision.reason, terminal=True)
                    store_busy = decision.reason == "bridge_store_busy"
                    provenance = getattr(decision, "provenance", {})
                    attention_code = provenance.get("attention_code") if isinstance(provenance, dict) else None
                    terminal = (store_busy or decision.state in {"failed", "canceled", "cancelled", "expired", "rejected", "manual_review_required"}
                                or attention_code in {"codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue"})
                    raise BridgeWait("bridge_store_busy" if store_busy else decision.state, terminal=terminal,
                                     deadline=provenance.get("deadline") if isinstance(provenance, dict) else None,
                                     attention_code=provenance.get("attention_code") if isinstance(provenance, dict) else None,
                                     poll_failed=getattr(decision, "poll_failed", False) is True)
                adaptation = None
                if (unit.parameters.get("codex_adapter") == "codex_cli_imagegen_v1" or
                        unit.digest == _normalized_unit_request(record, index, versioned=False).digest):
                    _, adaptation = _codex_cli_adaptation(dict(request.prompt_plan.provider_parameters), len(unit.references))
                result = provider_result(decision, parameter_adaptation=adaptation)
            else:
                previous = stored_failure(decision)
                if previous:
                    raise BridgeWait(previous[0], terminal=True, api_http_status=previous[1].get("status_code"),
                                     api_request_id=decision.execution_key)
                if decision.state == "api_execution_unknown":
                    raise BridgeWait("api_execution_unknown", terminal=True, api_request_id=decision.execution_key)
                required = [image for image in request.input_images if image.provider_input_required]
                if len(required) != len(record["references"]):
                    raise BridgeWait("frozen_reference_missing", terminal=True)
                for image, reference in zip(required, record["references"], strict=True):
                    path = uploaded_asset_path(image.asset_id)
                    if path is None or not path.is_file() or path.read_bytes() != base64.b64decode(reference["content"]):
                        raise BridgeWait("frozen_reference_changed", terminal=True)
                provider = await select_provider(request.provider_hint)
                ensure_not_cancelled(record["job_id"])
                if not task_queue.persist_claimed_operation(lambda: client.claim_api(unit)):
                    raise BridgeWait("api_execution_unknown", terminal=True, api_request_id=decision.execution_key)
                params = dict(request.prompt_plan.provider_parameters)
                params["count"] = 1
                task_queue.ensure_current_claim()
                try:
                    result = await provider.generate(V2ImageProviderRequest(run_id=request.run_id,
                        prompt_plan=request.prompt_plan.model_copy(update={"provider_parameters": params}),
                        input_images=request.input_images, client_request_id=decision.execution_key))
                except (V2ImageProviderError, TimeoutError, ConnectionError) as exc:
                    _, outcome = api_failure_outcome(exc)
                    if outcome["request_state"] != "accepted_unknown":
                        task_queue.persist_claimed_operation(lambda: close_proven_failure(client, unit, outcome))
                        code = "api_rejected" if outcome["request_state"] == "terminal_failed" else "api_not_submitted"
                    else:
                        code = "api_execution_unknown"
                    raise BridgeWait(code, terminal=True, api_http_status=outcome.get("status_code"),
                                     api_request_id=decision.execution_key) from exc
                if len(result.outputs) != 1:
                    raise BridgeWait("api_output_count_mismatch", terminal=True)
                for output in result.outputs:
                    output.metadata["render_bridge_primary"] = {
                        "route": "api", "reason": decision.reason, "execution_key": decision.execution_key,
                        "origin_key": decision.origin_key}
            task_queue.persist_claimed_operation(lambda: _write_checkpoint(record, index, result))
            # The API may return HTTP success with bytes that are not an image.
            # Validate the saved response before the product can start billing.
            if decision.route == "api":
                result = _read_checkpoint(record, index, client, unit)
        all_outputs.extend(result.outputs)
        providers.append(result.provider)
    # A previously loaded slot can change while the last provider call is in flight.
    for index in range(count - 1):
        _read_checkpoint(record, index, client, _unit_request(record, index, client))
    return V2ImageProviderResult(provider=providers[0] if len(set(providers)) == 1 else "render_bridge_primary_mixed",
        model=result.model, outputs=all_outputs, raw_response_summary={"render_bridge_primary": True})


async def acknowledge(record: dict, *, repair_history: bool = False):
    from render_bridge_primary import PrimaryError
    from render_bridge_primary.http import BridgeError
    try:
        request_cache_cleanup(record['job_id'])
        await _acknowledge(record, repair_history=repair_history)
    except (BridgeWait, PrimaryError, BridgeError, OSError, sqlite3.Error):
        # Native output/debit is already durable; ACK outage cannot undo success.
        return False
    return True


async def _acknowledge(record: dict, *, repair_history: bool):
    client = transport()
    try:
        if record.get('cache_retired'):
            _retire_completed_cache(record, client)
            return
        job = repository.get_image_job(record["job_id"])
        if job is None or job.status != "completed" or len(job.outputs) != _count(record):
            raise BridgeWait("bridge_checkpoint_incomplete", terminal=True)
        checked = []
        for index, native in enumerate(job.outputs):
            task_queue.ensure_current_claim()
            if native.job_id != job.job_id or native.output_id != f"out_{job.job_id}_{index}":
                raise BridgeWait("bridge_checkpoint_binding_mismatch", terminal=True)
            unit = _unit_request(record, index, client)
            cached = _read_checkpoint(record, index, client, unit, native=native)
            checked.append((unit, cached.provider))
        if repair_history:
            from app.services.image_history import persist_image_job_history
            task_queue.ensure_current_claim()
            persist_image_job_history(job, only_missing=True)
        for index, (unit, provider) in enumerate(checked):
            task_queue.ensure_current_claim()
            if provider == "render_bridge":
                await client.acknowledge(unit, registration_ref=f"v2:{record['job_id']}:{index}")
            else:
                client.complete_api(unit)
        _retire_completed_cache(record, client)
    finally:
        await client.close()


async def cancel(record: dict):
    client = transport()
    try:
        for index in range(_count(record)):
            unit = _unit_request(record, index, client)
            if client.has_binding(unit):
                await client.cancel(unit)
    finally:
        await client.close()
