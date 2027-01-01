"""Offline V2 entry/queue tests; no V1 or real renderer imports."""
import asyncio
import base64
import io
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from PIL import Image

from app.config import settings
from app.repositories import repository
from app.schemas import CreateImageJobRequest, ImagePromptPlan, ProviderInputImage
from app.services import generation, render_bridge_primary as bridge, output_storage, task_queue
from app.providers.images.base import V2ImageProviderOutput, V2ImageProviderResult


CODEX_ADAPTER_CONTRACT = {"values": ["codex_cli_imagegen_v1"], "image_options_contract": {
    "quality": {"values": ["auto"]}, "output_format": {"values": ["png", "jpeg"]},
    "transparent_background": {"values": [True]}, "references": {"max_count": 5}}}


def request(count=1):
    return CreateImageJobRequest(prompt_plan=ImagePromptPlan(plan_id="p", mode="smart_enhance",
        prompt="A blue vase", provider_parameters={"count": count, "quality": "auto"}))


def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (23, 19), "blue").save(stream, format="PNG")
    return stream.getvalue()


def run_immediate(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as completed:
        return completed.value
    coroutine.close()
    raise AssertionError("fake Bridge recovery unexpectedly waited for I/O")


class Transport:
    settings = SimpleNamespace(enabled=True)
    def __init__(self):
        self.calls, self.acks, self.claims, self.cancelled = [], [], [], []
        self.created_units = set()
        self.pending = False
        self.api = False
        self.owned = set()
        self.bindings = {}
        self.decisions = {}
        self.before_resolve = None
    async def resolve(self, unit):
        self.calls.append(unit)
        if self.before_resolve:
            self.before_resolve(unit)
        self.created_units.add(unit.key)
        identity = self.bindings.setdefault(unit.key, {
            "origin_key": "origin-" + unit.key[:12],
            "task_id": "bridge-task-" + unit.unit_id,
            "receipt_id": "receipt-" + unit.unit_id,
            "attempt_id": "attempt-" + unit.unit_id,
        })
        content = image_bytes()
        ready = "api_ready" if self.api else "artifacts_ready"
        decision = SimpleNamespace(route="api" if self.api else "bridge", state="queued" if self.pending else ready,
            reason="queue_capacity" if self.api else "bridge_primary", origin_key=identity["origin_key"],
            execution_key=unit.key, task_id=identity["task_id"], receipt_id=identity["receipt_id"],
            provenance={"attempt_id": identity["attempt_id"], "deadline": "2099-01-01T00:00:00+00:00"},
            image=None if self.pending or self.api else SimpleNamespace(content=content, mime_type="image/png",
                width=23, height=19))
        self.decisions[unit.key] = decision
        return decision
    def cached_result(self, unit):
        return self.decisions.get(unit.key)
    def claim_api(self, unit):
        self.claims.append(unit.key)
        if unit.key in self.owned: return False
        self.owned.add(unit.key)
        self.decisions[unit.key].state = "api_execution_unknown"
        return True
    def complete_api(self, unit):
        self.decisions[unit.key].state = "api_completed"
    async def acknowledge(self, unit, registration_ref):
        assert repository.get_image_job(unit.unit_id.rsplit(":", 1)[0]).status == "completed"
        self.acks.append(registration_ref)
    async def close(self): pass
    def has_binding(self, unit): return True
    async def cancel(self, unit): self.cancelled.append(unit.unit_id)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    from dataclasses import replace
    monkeypatch.setattr(task_queue, "settings", replace(settings, task_queue_db_path=tmp_path / "queue.sqlite3"))
    original_storage = settings.storage_dir
    object.__setattr__(settings, "storage_dir", tmp_path / "storage")
    from app.services import image_history
    monkeypatch.setattr(image_history, "settings", replace(settings, image_history_path=tmp_path / "history.jsonl"))
    fake = Transport()
    monkeypatch.setattr(bridge, "transport", lambda *args: fake)
    monkeypatch.setattr(bridge, "enabled", lambda: fake.settings.enabled)
    monkeypatch.setattr(generation, "_with_prompt_transform", lambda request: request)
    monkeypatch.setattr(generation, "_with_prompt_integrity_preflight", lambda request: (request, {"status": "passed"}))
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: False)
    monkeypatch.setattr(generation, "review_image_job", lambda job: job)
    monkeypatch.setattr(generation, "persist_image_job_history", lambda job: None)
    try:
        yield fake
    finally:
        object.__setattr__(settings, "storage_dir", original_storage)


def test_bridge_entry_without_api_credentials_preserves_original_and_replay(isolated, monkeypatch):
    async def forbidden(*args): raise AssertionError("API selection must not run")
    monkeypatch.setattr(generation, "get_v2_image_provider", forbidden)
    running = asyncio.run(generation.create_running_image_job(request()))
    assert running.status == "running"
    result = asyncio.run(generation.create_image_job(request(), job_id=running.job_id))
    assert result.status == "completed" and result.provider_id == "render_bridge"
    output = result.outputs[0]
    assert output_storage.read_output_content(output.output_id)[0] == image_bytes()
    assert output.output_id == f"out_{running.job_id}_0"
    assert "original_sha256" not in output.metadata
    assert output.metadata["render_bridge_primary"]["parameter_adaptation"]["adapter"] == "codex_cli_imagegen_v1"
    assert output.metadata["render_bridge_primary"]["parameter_adaptation"]["defaults_applied"]["quality"] == "native_default"
    assert (output.metadata["width"], output.metadata["height"]) == (23, 19)
    again = asyncio.run(generation.create_image_job(request(), job_id=running.job_id))
    assert again.outputs[0].output_id == output.output_id
    assert len(isolated.calls) == 1


def test_pending_resumes_frozen_request_without_mock_or_api(isolated, monkeypatch):
    async def forbidden(*args): raise AssertionError("must not select API/mock")
    monkeypatch.setattr(generation, "get_v2_image_provider", forbidden)
    isolated.pending = True
    first = asyncio.run(generation.create_image_job(request(), job_id="frozen-job"))
    assert first.error["error_code"] == "bridge_wait"
    isolated.pending = False
    changed = request().model_copy(update={"prompt_plan": request().prompt_plan.model_copy(update={"prompt": "CHANGED"})})
    result = asyncio.run(generation.create_image_job(changed, job_id="frozen-job"))
    assert result.status == "completed"
    assert isolated.calls[0].digest == isolated.calls[1].digest
    assert isolated.calls[1].prompt == "A blue vase"


def test_bridge_rejection_code_without_attempt_proof_is_terminal_and_displays_reason(isolated, monkeypatch):
    from app.services.queue_worker import _job_retry_directive

    code = "codex_image_tool_arguments_rejected"
    async def failed(unit):
        return SimpleNamespace(route="bridge", reason="bridge_primary", state="failed",
                               image=None, provenance={"attention_code": code})
    async def forbidden(*args):
        raise AssertionError("An error code alone must not start a new API request")
    monkeypatch.setattr(isolated, "resolve", failed)
    monkeypatch.setattr(generation, "get_v2_image_provider", forbidden)
    result = asyncio.run(generation.create_image_job(request(count=2), job_id="image-call-arguments-rejected"))
    assert result.status == "failed" and not result.outputs
    assert result.error["error_code"] == "bridge_terminal"
    assert result.error["detail"]["attention_code"] == code
    assert result.error["message"] == "Codex 图片工具拒绝了不支持的参数，生图请求未发送。"
    assert _job_retry_directive(result.error) is None
    assert not isolated.claims


def test_legacy_v2_artifacts_ready_task_resumes_by_job_identity_without_sha(tmp_path, monkeypatch):
    from render_bridge_primary import PrimarySettings, PrimaryTransport

    job_id = "job_legacy_resume"
    bridge_task_id = "task_existing_artifact"
    attempt_id = "attempt_existing_artifact"
    receipt_id = "receipt_existing_artifact"
    origin_key = "rb_existing_origin"
    product_request = request()
    record = {
        "adapter_version": "codex_cli_imagegen_v1",
        "request": product_request.model_dump(mode="json"),
        "job_id": job_id,
        "created_at": "2026-11-07T00:00:00+00:00",
        "qr": False,
        "references": [],
        "requirements": {},
        "queue_task_id": None,
    }
    monkeypatch.setattr(bridge, "settings", SimpleNamespace(data_dir=tmp_path / "data"))
    legacy_file = tmp_path / "data" / "render_bridge_primary" / "requests" / ("a" * 64 + ".json")
    legacy_file.parent.mkdir(parents=True)
    legacy_file.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    assert bridge.load_frozen(job_id) == record
    assert bridge._path(f"job:{job_id}") == legacy_file

    unit = bridge._unit_request(record, 0)
    wire_request = {
        "schema_version": "1",
        "origin_key": origin_key,
        "binding_id": "legacy_binding",
        "operation": "image.generate",
        "execution_profile_id": "codex-image",
        "execution_profile_revision": "1",
        "prompt": unit.prompt,
        "parameters": unit.parameters,
        "references": [],
        "output_slot": {"slot_id": "primary", "count": 1},
        "deadline": "2099-01-01T00:00:00+00:00",
        "routing": "bridge_only",
    }

    class ExistingArtifactClient:
        def __init__(self):
            self.by_origin_calls = []
            self.created_tasks = 0
            self.created_inputs = 0
            self.uploads = 0

        async def by_origin(self, key):
            self.by_origin_calls.append(key)
            return {"origin_key": origin_key, "request": wire_request,
                    "remote_task_id": bridge_task_id, "attempt_id": attempt_id,
                    "receipt_id": receipt_id, "state": "artifacts_ready"}

        async def receipt(self, key):
            assert key == receipt_id
            return {"task_id": bridge_task_id, "receipt_id": receipt_id,
                    "attempt_id": attempt_id, "execution_profile_id": "codex-image",
                    "execution_profile_revision": "1", "slot_id": "primary",
                    "artifact_id": "artifact_existing", "size": len(image_bytes()),
                    "mime_type": "image/png", "dimensions": {"width": 23, "height": 19}}

        async def artifact(self, artifact_id, maximum_bytes):
            assert artifact_id == "artifact_existing" and maximum_bytes == 16777216
            return image_bytes(), "image/png"

        async def create_task(self, payload):
            self.created_tasks += 1
            raise AssertionError("recovery must reuse the existing task")

        async def create_input(self, payload):
            self.created_inputs += 1
            raise AssertionError("recovery must reuse existing inputs")

        async def upload_input(self, *args):
            self.uploads += 1
            raise AssertionError("recovery must not upload inputs again")

        async def close(self):
            return None

    client = ExistingArtifactClient()
    transport = PrimaryTransport(PrimarySettings(enabled=True, base_url="https://bridge.test",
        token="fixture", workspace="v2-workspace", state_dir=tmp_path / "ledger"), client=client)
    current_row = transport._start(unit)
    current_data = json.loads(current_row["data"])
    current_data.pop("identity_version", None)
    current_data.update(state="queued", task_id=bridge_task_id, attempt_id=attempt_id,
        origin_key=origin_key, payload=wire_request)
    with transport._db() as db:
        db.execute("UPDATE units SET key=?,digest=?,state=?,data=?,image=NULL WHERE key=?", (
            "b" * 64, "legacy-digest-value", "queued", json.dumps(current_data), current_row["key"]))

    result = run_immediate(transport.resolve(unit))
    assert result.route == "bridge" and result.state == "artifacts_ready"
    assert result.task_id == bridge_task_id and result.receipt_id == receipt_id
    assert result.image.content == image_bytes()
    assert client.by_origin_calls == [origin_key]
    assert (client.created_tasks, client.created_inputs, client.uploads) == (0, 0, 0)
    with transport._db() as db:
        rows = db.execute("SELECT key,state FROM units").fetchall()
    assert len(rows) == 1 and rows[0]["key"] == "b" * 64
    assert rows[0]["state"] == "artifacts_ready"


def test_bridge_output_id_uses_job_and_index_without_sha(monkeypatch):
    product_request = request()
    item = V2ImageProviderOutput(b64_json=base64.b64encode(image_bytes()).decode("ascii"),
        mime_type="image/png", format="png", width=23, height=19,
        metadata={"render_bridge_primary": {"route": "bridge"}})
    result = V2ImageProviderResult(provider="render_bridge", model="codex-image", outputs=[item])
    monkeypatch.setattr(generation, "save_provider_output", lambda **kwargs: kwargs["output"])

    job = generation._job_from_result(product_request, result, job_id="job_stable_output",
        created_at=datetime(2026, 11, 7, tzinfo=timezone.utc))

    assert job.outputs[0].output_id == "out_job_stable_output_0"


def test_v2_entry_fails_store_busy_without_api_and_retains_same_preflight_unit(
    isolated, monkeypatch, tmp_path
):
    import time
    from types import SimpleNamespace
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    from render_bridge_primary.http import BridgeError

    class InputClient:
        def __init__(self):
            self.busy = True
            self.input_payloads = []
            self.uploads = []
            self.tasks = []
        async def capabilities(self):
            return {
                "admission": {"accepting_new_tasks": True},
                "routing_availability_v1": {"profiles": [
                    {"profile_id": "codex-image", "health": "unavailable", "reason_code": "auth_attention"}
                ]},
                "profiles": [{
                    "execution_profile_id": "codex-image", "execution_profile_revision": "1",
                    "parameter_contract": {"dimension_semantics": "original_dimensions_recorded",
                        "codex_adapter": CODEX_ADAPTER_CONTRACT},
                    "image_options_contract": {"quality": {"values": ["auto"]},
                        "output_format": {"values": ["png", "jpeg"]},
                        "transparent_background": {"values": [True]}, "references": {"max_count": 5}},
                }],
                "limits": {"max_input_bytes": 16777216, "max_input_image_pixels": 16777216},
            }
        async def create_input(self, payload):
            self.input_payloads.append(dict(payload))
            return {"input_id": payload["input_key"]}
        async def upload_input(self, input_id, content, mime_type):
            self.uploads.append((input_id, content, mime_type))
            if self.busy:
                raise BridgeError("store_busy", status=503, retry_not_before=time.time() + 60)
        async def create_task(self, payload):
            self.tasks.append(payload)
            return {"remote_task_id": "bridge-v2-task", "origin_key": payload["origin_key"],
                "request": payload, "state": "queued", "receipt_id": None, "attempt_id": "attempt-v2"}
        async def close(self):
            pass

    async def no_wait(_delay):
        pass
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    reference_path = tmp_path / "v2-reference.png"
    reference_path.write_bytes(image_bytes())
    monkeypatch.setattr(bridge, "uploaded_asset_path", lambda _asset_id: reference_path)
    monkeypatch.setattr(bridge, "settings", SimpleNamespace(data_dir=tmp_path / "v2-data"))

    client = InputClient()
    transport = PrimaryTransport(PrimarySettings(enabled=True, base_url="http://127.0.0.1:9999",
        token="fixture", state_dir=tmp_path / "primary-v2"), client=client)
    monkeypatch.setattr(bridge, "transport", lambda _job_id: transport)
    async def forbidden_provider(*_args):
        raise AssertionError("V2 must not select API after Bridge input staging busy")
    monkeypatch.setattr(generation, "get_v2_image_provider", forbidden_provider)
    req = request().model_copy(update={"input_images": [ProviderInputImage(
        asset_id="v2-reference", role="subject_reference", provider_input_required=True)]}, deep=True)

    first = asyncio.run(generation.create_image_job(req, job_id="v2-store-busy-recovery"))
    frozen = bridge.load_frozen("v2-store-busy-recovery")
    unit = bridge._unit_request(frozen, 0)
    row = transport._read(unit)
    import json
    assert first.status == "failed"
    assert first.error and first.error["provider"] == "render_bridge"
    assert first.error["error_code"] == "bridge_terminal"
    assert first.error["detail"]["state"] == "bridge_store_busy"
    assert "no remote image task was created" in first.error["message"]
    assert client.tasks == []
    assert json.loads(row["data"])["state"] == "preflight"
    assert len(client.uploads) == 2 and client.uploads[0] == client.uploads[1]

    client.busy = False
    resumed = asyncio.run(transport.resolve(unit))
    assert resumed.route == "bridge" and resumed.state == "queued"
    assert len(client.tasks) == 1 and client.tasks[0]["origin_key"] == "rb_" + unit.key
    assert len(client.input_payloads) == 2
    assert client.input_payloads[0]["input_key"] == client.input_payloads[1]["input_key"]
    assert client.uploads[-1] == (client.input_payloads[0]["input_key"], image_bytes(), "image/png")


@pytest.mark.parametrize("mode", ["direct", "queue"])
@pytest.mark.parametrize("boundary", ["history", "ack", "deleted"])
def test_completed_restart_needs_no_read_or_render(isolated, monkeypatch, tmp_path, mode, boundary):
    from dataclasses import replace
    from contextlib import nullcontext
    from app.services import image_history
    from app.schemas import CreativeRun

    history_path = tmp_path / "logs" / "history.jsonl"
    monkeypatch.setattr(image_history, "settings", replace(settings, persist_image_history=True,
                                                           image_history_path=history_path))
    monkeypatch.setattr(isolated, "retire_units", lambda units: len(units) == 2, raising=False)
    req = request(2).model_copy(update={"run_id": "repair"})
    job = asyncio.run(generation.create_running_image_job(req))
    now = generation.utc_now()
    scope = nullcontext()
    if mode == "queue":
        run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="offline",
                          trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
        repository.save_creative_run(run)
        task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
        scope = task_queue.claimed_task(task_queue.claim_next_task("interrupted"))

    def cut(*args, **kwargs):
        raise asyncio.CancelledError

    with monkeypatch.context() as patch, scope:
        if boundary == "ack":
            patch.setattr(generation, "persist_image_job_history", image_history.persist_image_job_history)
            patch.setattr(bridge, "acknowledge", cut)
        else:
            patch.setattr(generation, "persist_image_job_history", cut)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(generation.create_image_job(req, job_id=job.job_id))
    saved = repository.get_image_job(job.job_id)
    assert saved.status == "completed" and len(saved.outputs) == 2 and not isolated.acks
    if boundary == "deleted":
        repository.delete_output(saved.outputs[0].output_id)
    if boundary == "ack" and mode == "direct":
        from app import main
        from render_bridge_primary.http import BridgeError

        async def offline(*args, **kwargs):
            raise BridgeError("bridge_unreachable")

        with monkeypatch.context() as patch:
            patch.setattr(isolated, "acknowledge", offline)
            assert asyncio.run(main._recover_direct_publications("startup"))
        assert not asyncio.run(main._recover_direct_publications("startup"))
    else:
        assert asyncio.run(bridge.maintain_completed_caches()) == int(boundary != "deleted")
    assert asyncio.run(bridge.maintain_completed_caches()) == 0
    assert len(isolated.calls) == 2
    if boundary == "deleted":
        assert not isolated.acks and not history_path.exists()
        return
    assert len(set(isolated.acks)) == len(isolated.acks) == 2
    rows = history_path.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 2
    assert {json.loads(row)["output_id"] for row in rows} == {o.output_id for o in saved.outputs}


def test_batch_caches_first_unit_while_second_waits(isolated, monkeypatch):
    async def forbidden(*args): raise AssertionError("no API")
    monkeypatch.setattr(generation, "get_v2_image_provider", forbidden)
    isolated.before_resolve = lambda unit: setattr(isolated, "pending", unit.unit_id.endswith(":1"))
    first = asyncio.run(generation.create_image_job(request(2), job_id="batch"))
    assert first.status == "queued" and len(isolated.calls) == 2
    isolated.before_resolve = None
    isolated.pending = False
    result = asyncio.run(generation.create_image_job(request(2), job_id="batch"))
    assert result.status == "completed" and len(result.outputs) == 2
    assert [unit.unit_id for unit in isolated.calls] == ["batch:0", "batch:1", "batch:1"]


@pytest.mark.parametrize("code", ["codex_workspace_routing_failed", "codex_image_tool_arguments_rejected",
                                  "bridge_preparation_stalled"])
def test_v2_pre_tool_failure_uses_original_queue_unit_once(isolated, tmp_path, monkeypatch, code):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    calls = []
    class Client:
        async def capabilities(self):
            return {"profiles": [{"execution_profile_id": "codex-image", "execution_profile_revision": "1",
                                  "parameter_contract": {"dimension_semantics": "original_dimensions_recorded",
                                                         "codex_adapter": CODEX_ADAPTER_CONTRACT}}],
                    "limits": {"max_input_bytes": 16777216, "max_input_image_pixels": 16777216}}
        async def create_task(self, payload):
            calls.append(("bridge", payload["origin_key"]))
            if code == "bridge_preparation_stalled":
                import hashlib
                raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                return {"remote_task_id": "existing", "attempt_id": "frozen", "origin_key": payload["origin_key"],
                        "request": payload, "state": "queued", "delivery_ack": "pending", "receipt_id": None,
                        "task_digest": hashlib.sha256(raw.encode()).hexdigest(),
                        "preparation": {"stalled": True, "received_bytes": 0, "idle_seconds": 705}}
            return {"remote_task_id": "existing", "attempt_id": "frozen", "origin_key": payload["origin_key"],
                    "request": payload, "state": "failed", "delivery_ack": "pending", "receipt_id": None,
                    "action_required_detail": {"code": code}}
        async def withdraw_before_start(self, task_id, payload):
            assert task_id == "existing" and payload["require_stalled"] and len(calls) == 1
            return dict(payload, task_id=task_id, withdrawal_ref="proof_v2", status="withdrawn_before_start")
        async def close(self): pass
    class Provider:
        async def generate(self, req):
            calls.append(("api", req.client_request_id))
            return V2ImageProviderResult(provider="native_api", model="test", outputs=[
                V2ImageProviderOutput(b64_json=base64.b64encode(image_bytes()).decode())])
    async def select(_): return Provider()
    cfg = PrimarySettings(enabled=True, base_url="https://bridge.test", token="fixture", state_dir=tmp_path/"ledger")
    monkeypatch.setattr(bridge, "transport", lambda *args: PrimaryTransport(cfg, Client()))
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    result = asyncio.run(generation.create_image_job(request(), job_id="v2-pre-tool"))
    assert result.status == "completed"
    again = asyncio.run(generation.create_image_job(request(), job_id="v2-pre-tool"))
    assert again.outputs == result.outputs
    unit = bridge._unit_request(bridge.load_frozen("v2-pre-tool"), 0)
    decision = PrimaryTransport(cfg, Client()).cached_result(unit)
    assert calls == [("bridge", decision.origin_key), ("api", decision.execution_key)]
    assert decision.task_id == "existing" and decision.state == "api_completed"
    assert decision.reason == code


def test_explicit_nonadmission_api_runs_once(isolated, monkeypatch):
    isolated.api = True
    calls = []
    class Provider:
        async def generate(self, request):
            calls.append(request)
            return V2ImageProviderResult(provider="native_api", model="test", outputs=[V2ImageProviderOutput(
                b64_json=base64.b64encode(image_bytes()).decode())])
    async def select(hint): return Provider()
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    result = asyncio.run(generation.create_image_job(request(), job_id="api-job"))
    assert result.status == "completed" and len(calls) == 1
    result = asyncio.run(generation.create_image_job(request(), job_id="api-job"))
    assert result.status == "completed" and len(calls) == 1
    assert result.outputs[0].metadata["render_bridge_primary"]["reason"] == "queue_capacity"


def test_postprocessing_requirements_are_not_silently_dropped(isolated):
    req = request()
    req.prompt_plan.user_variables["reference_delivery"] = {"deterministic_text_overlay": {"items": [{"text": "hello"}]}}
    frozen = bridge.freeze(req, "overlay", generation.utc_now(), True)
    assert bridge._unit_request(frozen, 0).hard_requirements["deterministic_postprocess"] is True


def test_reference_bytes_are_frozen_and_strong_fusion_is_hard(isolated, tmp_path, monkeypatch):
    from render_bridge_primary.thinking_images import prepare_image
    from PIL import Image

    path = tmp_path / "reference.png"
    Image.new("RGB", (2500, 1250), "blue").save(path, compress_level=0)
    original = path.read_bytes()
    assert len(prepare_image(original).encoded) < len(original)
    monkeypatch.setattr(bridge, "uploaded_asset_path", lambda asset: path)
    req = request()
    req.input_images = [ProviderInputImage(asset_id="asset", role="subject_reference", provider_input_required=True)]
    frozen = bridge.freeze(req, "reference", generation.utc_now(), False)
    path.write_bytes(b"changed")
    primary = bridge._unit_request(frozen, 0)
    assert primary.references[0].content == original
    assert primary.hard_requirements["reference_fusion"] is True


def test_codex_reference_limit_accepts_five_and_rejects_six_without_truncation():
    from render_bridge_primary import PrimaryRequest, PrimaryTransport, Reference
    caps = {"profiles": [{"execution_profile_id": "codex-image", "execution_profile_revision": "1",
        "parameter_contract": {"dimension_semantics": "original_dimensions_recorded",
                        "codex_adapter": CODEX_ADAPTER_CONTRACT},
        "image_options_contract": {"references": {"max_count": 5}}}],
        "limits": {"max_dimension": 40000, "max_image_pixels": 40000000,
                   "max_input_bytes": 16777216, "max_input_image_pixels": 16777216}}
    refs = tuple(Reference(content=image_bytes(), mime_type="image/png") for _ in range(5))
    request_with_five = PrimaryRequest(product="v2", owner_id="owner", unit_id="five",
        prompt="A blue vase", parameters={}, references=refs)
    request_with_six = PrimaryRequest(product="v2", owner_id="owner", unit_id="six",
        prompt="A blue vase", parameters={}, references=refs + (Reference(content=image_bytes(), mime_type="image/png"),))
    assert PrimaryTransport._supported(request_with_five, caps, "codex-image")
    assert not PrimaryTransport._supported(request_with_six, caps, "codex-image")


def test_bridge_unknown_reconciliation_uses_finite_retry_budget():
    from app.services.queue_worker import _job_retry_directive
    directive = _job_retry_directive({"provider": "render_bridge", "error_code": "bridge_wait",
                                      "retryable": True, "detail": {"state": "execution_unknown"}})
    assert directive.consume_attempt is False
    assert directive.retry_delay_seconds == 120


@pytest.mark.parametrize('state', ['queued', 'running', 'uploading'])
def test_normal_bridge_observation_uses_prompt_result_polling(state):
    from app.services.queue_worker import _job_retry_directive
    directive = _job_retry_directive({'provider': 'render_bridge', 'error_code': 'bridge_wait',
        'retryable': True, 'detail': {'state': state}})
    assert directive.retry_delay_seconds == 10
    assert directive.consume_attempt is False


@pytest.mark.parametrize('state', ['queued', 'running', 'uploading'])
def test_failed_bridge_observation_preserves_reconciliation_delay(isolated, monkeypatch, state):
    from app.services.queue_worker import _job_retry_directive
    isolated.pending = True
    resolve = isolated.resolve

    async def failed_observation(unit):
        result = await resolve(unit)
        result.state = state
        result.poll_failed = True
        return result

    monkeypatch.setattr(isolated, 'resolve', failed_observation)
    job = asyncio.run(generation.create_image_job(request(), job_id='poll-failed-' + state))
    assert job.error['detail']['state'] == state
    assert job.error['detail']['poll_failed'] is True
    directive = _job_retry_directive(job.error)
    assert directive.retry_delay_seconds == 120
    assert directive.consume_attempt is False
    assert len(isolated.created_units) == 1 and not isolated.acks


@pytest.mark.parametrize("scenario", ["reader-disconnected", "account-and-bridge-dns"])
def test_dec28_cake_recovery(isolated, monkeypatch, scenario):
    """Redacted production event sequences. SQLite, queue and delivery are real.

    First run: 13 reads, then no caller for the final 110 seconds.
    Second: balance lookup failed before dispatch, then the same accepted unit
    reported running with three failed reads. Recovery after that is simulated.
    """
    from datetime import timedelta
    from app.schemas import CreativeRun
    from app.services import queue_worker
    from app.services.veyra_auth import VeyraAuthError

    interrupted = scenario == "account-and-bridge-dns"
    now = [generation.utc_now()]
    monkeypatch.setattr(task_queue, "utc_now", lambda: now[0])
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    rule = SimpleNamespace(key="alchemy:v2", source="alchemy:v2", charge_amount=0.07)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    reads, debits, usage = [], [], []

    class Wallet:
        async def account(self, user_id):
            reads.append(user_id)
            if interrupted and len(reads) == 1:
                raise VeyraAuthError("offline DNS unavailable", reason="transport_error")
            return SimpleNamespace(balance=10)

        async def debit(self, **args):
            debits.append(args)
            return SimpleNamespace(**args, balance_after=9.93, replayed=False)

    monkeypatch.setattr(generation, "VeyraSub2APIClient", Wallet)
    monkeypatch.setattr(generation, "record_veyra_usage", usage.append)
    monkeypatch.setattr(generation, "get_v2_image_provider",
                        lambda *_: pytest.fail("a lost observation must not start an API render"))
    resolve = isolated.resolve

    async def observe(unit):
        isolated.pending = interrupted and len(isolated.calls) < 3
        result = await resolve(unit)
        if isolated.pending:
            result.state, result.poll_failed = "running", True
        return result

    monkeypatch.setattr(isolated, "resolve", observe)
    run = CreativeRun(run_id="offline-" + scenario, status="generating", mode="smart_enhance",
                      intent_summary="offline cake", trace_id="test", created_at=now[0], updated_at=now[0])
    req = request().model_copy(update={"run_id": run.run_id, "veyra_user_id": 17})
    task_id = task_queue.enqueue_creative_task(kind="creative_run",
        request_payload={"user_prompt": "offline cake", "veyra_user_id": 17}, queued_run=run)
    if not interrupted:
        for _ in range(13):
            assert task_queue.get_run_snapshot(run.run_id).status == "generating"
        now[0] += timedelta(seconds=110)

    for step in range(5 if interrupted else 1):
        claim = task_queue.claim_next_task(f"replacement-worker-{step}")
        assert claim.task_id == task_id
        # The queue's frozen binding, not a freshly suggested job id, owns resumption.
        with task_queue.claimed_task(claim):
            job = asyncio.run(generation.create_image_job(req, job_id=f"cake-job-{step}"))
        run = run.model_copy(update={"generation_jobs": [job]})
        if not interrupted or step == 4:
            assert job.status == "completed"
            assert task_queue.complete_task(claim, run.model_copy(update={"status": "completed"}))
            break
        assert not debits and not usage and not isolated.acks
        directive = queue_worker._job_retry_directive(job.error)
        if step == 0:
            assert job.error["error_code"] == "veyra_auth_error" and not isolated.calls
        else:
            assert job.error["detail"]["poll_failed"] is True
            assert len(isolated.created_units) == 1 and not directive.consume_attempt
        assert task_queue.retry_task(claim, directive.message, run,
            retry_delay_seconds=directive.retry_delay_seconds, consume_attempt=directive.consume_attempt)
        now[0] += timedelta(seconds=directive.retry_delay_seconds)

    for _ in range(2):
        result = task_queue.get_run_snapshot(run.run_id)
        assert result.status == "completed" and result.veyra_user_id == 17
        assert len(result.generation_jobs) == len(result.generation_jobs[0].outputs) == 1
        output = result.generation_jobs[0].outputs[0]
        assert output_storage.read_output_content(output.output_id)[0] == image_bytes()
    assert len(isolated.created_units) == len(isolated.acks) == len(debits) == len(usage) == 1
    assert not isolated.claims and task_queue.claim_next_task("late-worker") is None
    assert reads == ([17, 17] if interrupted else [17])
    assert debits[0]["reference_id"] == task_id
    assert usage[0].reference_id == job.job_id
    assert debits[0]["idempotency_key"] == usage[0].idempotency_key == f"alchemy:v2:task:{task_id}"
    assert debits[0]["amount"] == usage[0].amount == 0.07


@pytest.mark.parametrize('state', ['execution_unknown', 'bridge_submission_unknown',
                                  'awaiting_user', 'cancel_requested', 'artifacts_ready', ''])
def test_non_normal_bridge_states_keep_conservative_delay(state):
    from app.services.queue_worker import _job_retry_directive
    error = {'provider': 'render_bridge', 'error_code': 'bridge_wait',
             'retryable': True, 'detail': {'state': state}}
    assert _job_retry_directive(error).retry_delay_seconds == 120
    assert _job_retry_directive(dict(error, retryable=False)) is None


def test_bridge_billing_finalization_keeps_conservative_delay():
    from app.services.queue_worker import _job_retry_directive
    directive = _job_retry_directive({'provider': 'veyra_billing',
        'error_code': 'bridge_finalization_wait', 'detail': {'state': 'billing_finalization_pending'}})
    assert directive.retry_delay_seconds == 120 and directive.consume_attempt is False


@pytest.mark.parametrize('legacy_interval,discovered_at,queries', [(120, 120, 2), (None, 100, 11)])
def test_result_poll_schedule_reuses_queue_and_frozen_generation(
    isolated, monkeypatch, legacy_interval, discovered_at, queries,
):
    from datetime import timedelta
    from app.schemas import CreativeRun
    from app.services import queue_worker

    started = generation.utc_now()
    clock = [started]
    monkeypatch.setattr(task_queue, 'utc_now', lambda: clock[0])
    if legacy_interval is not None:
        monkeypatch.setattr(queue_worker, '_BRIDGE_RESULT_POLL_SECONDS', legacy_interval)
    req = request().model_copy(update={'run_id': 'poll-comparison-run'})
    run = CreativeRun(run_id=req.run_id, status='generating', mode='smart_enhance',
        intent_summary='offline', trace_id='poll-trace', created_at=started, updated_at=started)
    repository.save_creative_run(run)
    task_id = task_queue.enqueue_creative_task(kind='creative_run',
        request_payload={'user_prompt': 'offline'}, queued_run=run)
    for _ in range(15):
        claim = task_queue.claim_next_task('poll-worker')
        assert claim is not None and claim.task_id == task_id and claim.attempts == 1
        isolated.pending = (clock[0] - started).total_seconds() < 94
        with task_queue.claimed_task(claim):
            job = asyncio.run(generation.create_image_job(req, job_id='poll-comparison-job'))
        run = run.model_copy(update={'generation_jobs': [job]})
        if job.status == 'completed':
            assert task_queue.complete_task(claim, run.model_copy(update={'status': 'completed'}))
            break
        directive = queue_worker._job_retry_directive(job.error)
        assert directive.consume_attempt is False
        assert task_queue.retry_task(claim, directive.message, run,
            retry_delay_seconds=directive.retry_delay_seconds, consume_attempt=directive.consume_attempt)
        clock[0] += timedelta(seconds=directive.retry_delay_seconds - 0.01)
        assert task_queue.claim_next_task('too-early') is None
        clock[0] += timedelta(seconds=0.01)
    else:
        pytest.fail('same Bridge task was not delivered within the comparison window')

    assert (clock[0] - started).total_seconds() == discovered_at
    assert len(isolated.calls) == queries
    assert len(isolated.created_units) == 1
    assert len({unit.unit_id for unit in isolated.calls}) == 1
    assert all(unit.prompt == 'A blue vase' for unit in isolated.calls)
    assert len(isolated.acks) == 1 and not isolated.claims
    assert len(job.outputs) == 1
    assert output_storage.read_output_content(job.outputs[0].output_id)[0] == image_bytes()
    assert task_queue.claim_next_task('after-complete') is None


def test_bridge_reconciliation_deadline_is_authoritative_and_timezone_aware():
    from datetime import datetime, timezone
    expired = "2026-10-25T00:00:00+00:00"
    future = "2026-10-27T00:00:00+00:00"
    assert generation._bridge_reconciliation_deadline_elapsed(expired,
        now=datetime(2026, 10, 26, tzinfo=timezone.utc))
    assert not generation._bridge_reconciliation_deadline_elapsed(future,
        now=datetime(2026, 10, 26, tzinfo=timezone.utc))
    assert not generation._bridge_reconciliation_deadline_elapsed("invalid",
        now=datetime(2026, 10, 26, tzinfo=timezone.utc))
    assert not generation._bridge_reconciliation_deadline_valid("2026-10-27T00:00:00")


def test_bridge_wait_without_valid_deadline_fails_to_manual_reconciliation_not_infinite_retry(isolated, monkeypatch):
    async def no_deadline(*args, **kwargs):
        raise bridge.BridgeWait("execution_unknown")
    monkeypatch.setattr(bridge, "generate", no_deadline)
    failed = asyncio.run(generation.create_image_job(request(), job_id="bridge-no-deadline"))
    assert failed.status == "failed"
    assert failed.error["retryable"] is False
    assert failed.error["detail"]["queue_reconciliation_required"] is True
    assert failed.error["detail"]["state"] == "bridge_reconciliation_deadline_missing_or_invalid"


@pytest.mark.parametrize("attention_code", ["codex_turn_timed_out", "codex_turn_timeout_unconfirmed", "execution_reconciliation_overdue"])
def test_timeout_attention_is_terminal_and_curated_in_v2_error(isolated, monkeypatch, attention_code):
    async def timed_out(*args, **kwargs):
        raise bridge.BridgeWait("execution_unknown", attention_code=attention_code)
    monkeypatch.setattr(bridge, "generate", timed_out)
    failed = asyncio.run(generation.create_image_job(request(), job_id=f"bridge-{attention_code}"))
    assert failed.status == "failed"
    assert failed.error["detail"]["attention_code"] == attention_code
    assert ("600" if "codex_turn_timeout" in attention_code or attention_code == "codex_turn_timed_out" else "租约已过期") in failed.error["message"]
    if attention_code == "codex_turn_timed_out":
        assert "已释放执行名额" in failed.error["message"]
        assert "可能产生重复结果" in failed.error["message"]
        assert "不会自动切换 API" in failed.error["message"]
    if attention_code == "codex_turn_timeout_unconfirmed":
        assert "名额仍被占用" in failed.error["message"]
        assert "不会自动切换 API" in failed.error["message"]
    assert failed.provider_id == "render_bridge"


def test_unknown_bridge_task_keeps_same_queue_identity_until_bridge_deadline(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app.schemas import CreativeRun, ImageJob
    from app.services import queue_worker
    monkeypatch.setattr(task_queue, "settings", replace(settings,
        task_queue_db_path=tmp_path / "queue.sqlite3", task_queue_max_attempts=2))
    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "bridge-unknown-budget"})
    job = ImageJob(job_id="bridge-unknown-job", run_id=req.run_id, status="failed",
        provider_id="render_bridge", model="render-bridge-primary", prompt_plan=req.prompt_plan,
        error={"provider": "render_bridge", "error_code": "bridge_wait",
               "message": "not final", "retryable": True,
               "detail": {"state": "execution_unknown"}}, created_at=now, updated_at=now)
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance",
        intent_summary="offline", trace_id="trace-unknown-budget", created_at=now,
        updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    task_id = task_queue.enqueue_creative_task(kind="creative_run",
        request_payload={"user_prompt": "offline"}, queued_run=run)
    directive = queue_worker._job_retry_directive(job.error)
    first_claim = task_queue.claim_next_task("bridge-unknown-1")
    assert first_claim and first_claim.task_id == task_id
    assert task_queue.retry_task(first_claim, directive.message, run,
        retry_delay_seconds=0, consume_attempt=directive.consume_attempt)
    with task_queue._connect() as conn:
        conn.execute("UPDATE v2_tasks SET not_before=NULL WHERE task_id=?", (task_id,))
    second_claim = task_queue.claim_next_task("bridge-unknown-2")
    assert second_claim and second_claim.task_id == task_id
    waiting = queue_worker._waiting_run_snapshot(run, directive.message)
    assert task_queue.retry_task(second_claim, directive.message, waiting,
        retry_delay_seconds=0, consume_attempt=directive.consume_attempt)
    snapshot = task_queue.get_run_snapshot(req.run_id)
    assert snapshot.status == "generating"
    with task_queue._connect() as conn:
        row = conn.execute("SELECT status,attempts FROM v2_tasks WHERE task_id=?", (task_id,)).fetchone()
        assert row[0] == "queued" and row[1] == 0
    assert isolated.calls == []


def test_expired_bridge_task_is_terminal_but_same_queue_task_can_resume(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app import main
    from app.schemas import CreativeRun, ImageJob
    from fastapi import HTTPException
    monkeypatch.setattr(task_queue, "settings", replace(settings,
        task_queue_db_path=tmp_path / "queue-resume.sqlite3", task_queue_max_pending=4))
    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "bridge-resume-run", "veyra_user_id": 17})
    job = ImageJob(job_id="bridge-resume-job", run_id=req.run_id, veyra_user_id=17, status="failed",
        provider_id="render_bridge", model="render-bridge-primary", prompt_plan=req.prompt_plan,
        outputs=[], error={"provider": "render_bridge", "error_code": "bridge_wait",
            "retryable": False, "detail": {"state": "bridge_reconciliation_deadline_elapsed",
                "queue_reconciliation_required": True}}, created_at=now, updated_at=now)
    run = CreativeRun(run_id=req.run_id, status="failed", mode="smart_enhance", intent_summary="offline",
        trace_id="trace-resume", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    repository.save_image_job(job)
    task_id = task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
    with task_queue._connect() as conn:
        conn.execute("UPDATE v2_tasks SET status='failed', result_json=?, error_json=? WHERE task_id=?",
            (task_queue._json_dumps(run.model_dump(mode="json")), task_queue._json_dumps({"message": "deadline", "retryable": False}), task_id))
    frozen = {"adapter_version": "codex_cli_imagegen_v1", "job_id": job.job_id, "request": req.model_dump(mode="json"),
        "created_at": now.isoformat(), "qr": False, "references": [], "requirements": {},
        "queue_task_id": task_id}
    isolated.pending = True
    original_bridge_state = asyncio.run(isolated.resolve(bridge._unit_request(frozen, 0, isolated)))
    frozen["bridge_origin_key"] = original_bridge_state.origin_key
    frozen["bridge_task_id"] = original_bridge_state.task_id
    frozen["bridge_attempt_id"] = original_bridge_state.provenance["attempt_id"]
    isolated.pending = False
    monkeypatch.setattr(bridge, "load_frozen", lambda job_id=None: frozen)
    monkeypatch.setattr(main, "settings", replace(settings, veyra_auth_enabled=True))
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *args: 22)
    with pytest.raises(HTTPException) as forbidden:
        asyncio.run(main.resume_bridge_image_job(job.job_id, object(), ""))
    assert forbidden.value.status_code == 404
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *args: 17)
    with pytest.raises(HTTPException) as wrong_action:
        asyncio.run(main.resume_bridge_image_job(job.job_id, object(), "", settlement_only=True))
    assert wrong_action.value.status_code == 409
    resumed = asyncio.run(main.resume_bridge_image_job(job.job_id, object(), ""))
    assert resumed.status == "queued"
    with task_queue._connect() as conn:
        row = conn.execute("SELECT task_id,status,attempts FROM v2_tasks WHERE task_id=?", (task_id,)).fetchone()
        assert tuple(row) == (task_id, "queued", 0)
    claim = task_queue.claim_next_task("same-task-recovery")
    assert claim and claim.task_id == task_id
    assert claim.run_id == req.run_id
    assert frozen["job_id"] == job.job_id and frozen["queue_task_id"] == task_id
    with task_queue.claimed_task(claim):
        completed_job = asyncio.run(generation.create_image_job(req, job_id=job.job_id))
    assert completed_job.status == "completed"
    metadata = completed_job.outputs[0].metadata["render_bridge_primary"]
    assert metadata["origin_key"] == frozen["bridge_origin_key"]
    assert metadata["task_id"] == frozen["bridge_task_id"]
    assert metadata["receipt_id"] == original_bridge_state.receipt_id
    assert metadata["attempt_id"] == frozen["bridge_attempt_id"]
    assert len(isolated.calls) == 2
    assert isolated.calls[0].key == isolated.calls[1].key
    assert isolated.calls[0].unit_id == isolated.calls[1].unit_id
    assert len(isolated.created_units) == 1
    completed_run = run.model_copy(update={"status": "completed", "generation_jobs": [completed_job]})
    assert task_queue.complete_task(claim, completed_run)
    with task_queue._connect() as conn:
        assert conn.execute("SELECT status FROM v2_tasks WHERE task_id=?", (task_id,)).fetchone()[0] == "completed"


@pytest.mark.parametrize("boundary", ["planning", "bridge_wait", "publishing", "disconnect"])
def test_direct_run_keeps_other_routes_live_and_waits_for_pixels(isolated, monkeypatch, boundary):
    """One ASGI loop, one direct admission, an unrelated V1 billing read and a reconnect."""
    from dataclasses import replace
    from threading import Event
    from uuid import uuid4

    import httpx
    from app import main
    from app.agents import runtime
    from app.schemas import CreativeOrchestratorDecision

    key = str(uuid4())
    endpoint = "/api/v2/creative/runs"
    body = {"user_prompt": "A blue vase", "output": {"count": 1}}
    started, release = Event(), Event()
    released, debits = [], []
    waiting, deliver = asyncio.Event(), asyncio.Event()
    resume = main._resume_direct_bridge_run
    save_output = generation.save_provider_output

    def save(*args, **kwargs):
        if boundary == "publishing":
            started.set()
            released.append(release.wait(timeout=3))
        return save_output(*args, **kwargs)

    def plan(**kwargs):
        assert task_queue.current_lease_token.get() == task_queue._DIRECT_START.get().token
        if boundary != "publishing":
            started.set()
        if boundary in {"planning", "disconnect"}:
            released.append(release.wait(timeout=3))
        kwargs["progress_callback"]({"stage": "compose", "status": "success"})
        return CreativeOrchestratorDecision(
            decision_id="fixture", provider="claude-code", mode=kwargs["fallback_mode"], created_at=generation.utc_now(),
            case_retrieval_plan=kwargs["fallback_retrieval_plan"], final_prompt=body["user_prompt"])

    async def wait_for_delivery(run):
        if boundary == "publishing":
            return run
        assert run.generation_jobs[0].status == "queued"
        waiting.set()
        await deliver.wait()
        isolated.pending = False
        return await resume(run)

    async def balance(**kwargs):
        pass

    class Wallet:
        async def debit(self, **kwargs):
            debits.append(kwargs["idempotency_key"])
            return SimpleNamespace(**kwargs, balance_after=10, replayed=False)

    isolated.pending = boundary != "publishing"
    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)
    monkeypatch.setattr(main, "settings", replace(main.settings, veyra_auth_enabled=True))
    monkeypatch.setattr(main, "verify_session_token", lambda _: 17)
    monkeypatch.setattr(main, "get_billing_settings", lambda k: {"enabled": True, "charge_amount": 1})
    monkeypatch.setattr(main, "_DIRECT_BRIDGE_RESUME_POLL_SECONDS", 0)
    monkeypatch.setattr(main, "_resume_direct_bridge_run", wait_for_delivery)
    monkeypatch.setattr(main.creative_manager, "_search_cases", lambda *a, **kw: SimpleNamespace(cases=[]))
    monkeypatch.setattr(runtime, "orchestrate_creative_request", plan)
    monkeypatch.setattr(generation, "save_provider_output", save)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Wallet)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda *_: None)

    async def simulate():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test",
                                     headers={"Authorization": "Bearer fixture"}) as client:
            async def post():
                return await client.post(endpoint, json=body, headers={"Idempotency-Key": key})

            first = asyncio.create_task(post())
            try:
                assert await asyncio.to_thread(started.wait, 5)
                if boundary == "disconnect":
                    first.cancel()
                billing = await client.get("/api/v2/veyra/billing/settings/public?rule_key=alchemy:v1")
                receipt = await client.get("/api/v2/creative/submissions/" + key)
                assert billing.status_code == receipt.status_code == 200
                rid = receipt.json()["run_id"]
                if boundary == "disconnect":
                    replay = (await post()).json()
                    assert replay["run_id"] == rid and replay["status"] == "composing_prompt"
                    assert not isolated.calls and not debits
                release.set()
                if boundary != "publishing":
                    await asyncio.wait_for(waiting.wait(), timeout=5)
                if boundary == "bridge_wait":
                    saved = repository.get_creative_run(rid)
                    assert saved.status == "generating"
                    for response in (await client.get(endpoint + "/" + rid),
                                     await client.get(endpoint + "/" + rid + "?view=compact"), await post()):
                        data = response.json()
                        assert data["status"] == "generating" and data["run_id"] == rid
                        assert data["generation_jobs"][0]["status"] == "queued"
                        assert data.get("progress_summary", {}).get("status") != "success"
                    assert not debits
            finally:
                release.set()
                deliver.set()
                if first.cancelled():
                    assert boundary == "disconnect"
                else:
                    response = await asyncio.wait_for(first, timeout=5)
                    assert response.status_code == 202 and response.json()["run_id"] == rid
                await asyncio.wait_for(asyncio.gather(*tuple(main._direct_executions)), timeout=5)
            done = (await client.get(endpoint + "/" + rid)).json()
            assert done["status"] == "completed" and done["run_id"] == rid
            if boundary != "bridge_wait":
                assert released == [True], f"billing and receipt reads stalled behind {boundary}"
            child = done["generation_jobs"][0]
            assert child["status"] == "completed" and len(child["outputs"]) == 1
            assert (await post()).json()["generation_jobs"][0]["job_id"] == child["job_id"]
            assert len(isolated.created_units) == len(debits) == len(isolated.acks) == 1

    asyncio.run(simulate())


def _delivered_job(job):
    from app.schemas import ImageOutput

    now = generation.utc_now()
    output = ImageOutput(job_id=job.job_id, output_id="out_" + job.job_id, url="/output.png", created_at=now)
    return job.model_copy(update={"status": "completed", "outputs": [output], "error": None, "updated_at": now})


@pytest.mark.parametrize("child,expected", [
    ("queued", "generating"), ("running", "generating"), ("cancelled", "cancelled"),
    ("failed", "failed"), ("empty", "failed"), ("completed", "completed"),
])
def test_parent_requires_every_child_to_deliver_on_read_and_resume(isolated, child, expected):
    from app import main
    from app.schemas import CreativeRun, ImageJob

    now = generation.utc_now()
    job = ImageJob(job_id="a", run_id="root", status="queued", provider_id="render_bridge",
                   model="offline", prompt_plan=request().prompt_plan, created_at=now, updated_at=now)
    other = job.model_copy(update={"job_id": "b", "status": "completed" if child == "empty" else child})
    if child == "completed":
        other = _delivered_job(other)
    if child == "queued":
        other.error = {"error_code": "bridge_finalization_wait", "retryable": True}
    # Simulate the contradictory snapshot persisted by the previous release.
    legacy = CreativeRun(run_id="root", status="completed", mode="smart_enhance", intent_summary="fixture",
                         trace_id="trace", generation_jobs=[_delivered_job(job), other],
                         progress_summary={"status": "success"}, created_at=now, updated_at=now)
    for view in ("compact", "full"):
        public = main._public_run(legacy, view)
        data = public if isinstance(public, dict) else public.model_dump()
        assert data["status"] == expected
        assert (data["progress_summary"]["status"] == "success") == (expected == "completed")
    assert legacy.status == "completed"  # read-only
    saved = asyncio.run(main._save_direct_bridge_run_projection(legacy, _delivered_job(job)))
    assert saved.status == expected
    assert not isolated.calls


def test_sync_creative_run_resumes_same_direct_bridge_job_and_updates_projection(isolated, monkeypatch):
    from app import main
    from app.schemas import CreateCreativeRunRequest, CreativeRun, ImageJob

    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "direct-bridge-run", "veyra_user_id": 17})
    job = ImageJob(job_id="direct-bridge-job", run_id=req.run_id, veyra_user_id=17, status="queued",
        provider_id="render_bridge", model="render-bridge-primary", prompt_plan=req.prompt_plan,
        outputs=[], error={"provider": "render_bridge", "error_code": "bridge_wait", "retryable": True,
            "detail": {"state": "artifacts_ready"}}, created_at=now, updated_at=now)
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="direct",
        trace_id="direct-bridge-trace", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    frozen = {"job_id": job.job_id, "request": req.model_dump(mode="json"), "created_at": now.isoformat(),
        "qr": False, "queue_task_id": None}
    monkeypatch.setattr(bridge, "load_frozen", lambda job_id=None: frozen)
    monkeypatch.setattr(main, "_DIRECT_BRIDGE_RESUME_POLL_SECONDS", 0)
    completed = _delivered_job(job)

    async def create_image_job(frozen_request, *, job_id, created_at, _qr_preservation_enabled):
        assert frozen_request.run_id == req.run_id
        assert job_id == job.job_id
        assert created_at == now
        assert _qr_preservation_enabled is False
        return completed

    async def manager_run(_request, *, run_id):
        assert run_id == req.run_id
        return run

    async def run_capacity(operation):
        return await operation()

    monkeypatch.setattr(main, "create_image_job", create_image_job)
    monkeypatch.setattr(main.creative_manager, "run", manager_run)
    monkeypatch.setattr(main, "new_id", lambda prefix: req.run_id)
    # The creative entry accepts a creative request. The frozen provider job
    # below is a separate, lower-level object used only for reconciliation.
    monkeypatch.setattr(main, "_with_veyra_user", lambda body, *_: body.model_copy(update={"veyra_user_id": 17}))
    monkeypatch.setattr(main, "_require_creative_asset_count", lambda _assets: None)
    monkeypatch.setattr(main, "run_with_generation_capacity", run_capacity)
    request_context = main.Request({"type": "http", "method": "POST", "path": "/api/v2/creative/runs", "headers": []})

    result = asyncio.run(main.create_creative_run(CreateCreativeRunRequest(user_prompt="resume"), request_context, ""))

    assert result.status == "completed"
    assert result.generation_jobs[0].job_id == job.job_id
    assert result.generation_jobs[0].status == "completed"
    saved = repository.get_creative_run(req.run_id)
    assert saved.status == "completed"
    assert saved.generation_jobs[0].status == "completed"


def test_direct_bridge_resume_budget_returns_terminal_run_error(isolated, monkeypatch):
    from app import main
    from app.schemas import CreativeRun, ImageJob

    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "direct-bridge-timeout"})
    job = ImageJob(job_id="direct-bridge-timeout-job", run_id=req.run_id, status="queued",
        provider_id="render_bridge", model="render-bridge-primary", prompt_plan=req.prompt_plan,
        outputs=[], error={"provider": "render_bridge", "error_code": "bridge_wait", "retryable": True,
            "detail": {"state": "running"}}, created_at=now, updated_at=now)
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="timeout",
        trace_id="direct-bridge-timeout-trace", created_at=now, updated_at=now, generation_jobs=[job])
    frozen = {"job_id": job.job_id, "request": req.model_dump(mode="json"), "created_at": now.isoformat(),
        "qr": False, "queue_task_id": None}
    monkeypatch.setattr(bridge, "load_frozen", lambda job_id=None: frozen)
    monkeypatch.setattr(main, "_DIRECT_BRIDGE_RESUME_BUDGET_SECONDS", 0)

    result = asyncio.run(main._resume_direct_bridge_run(run))

    assert result.status == "failed"
    assert result.generation_jobs[0].status == "failed"
    assert result.generation_jobs[0].error["retryable"] is False
    assert result.generation_jobs[0].error["detail"]["state"] == "bridge_wait_budget_exhausted"
    assert "API fallback was not started" in result.next_actions[0]


def test_direct_bridge_resume_updates_repository_run_projection(isolated, monkeypatch):
    from app import main
    from app.schemas import CreativeRun, ImageJob

    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "direct-bridge-resume-projection", "veyra_user_id": 17})
    job = ImageJob(job_id="direct-bridge-resume-projection-job", run_id=req.run_id, veyra_user_id=17,
        status="queued", provider_id="render_bridge", model="render-bridge-primary", prompt_plan=req.prompt_plan,
        outputs=[], error={"provider": "render_bridge", "error_code": "bridge_wait", "retryable": True,
            "detail": {"state": "artifacts_ready"}}, created_at=now, updated_at=now)
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="resume",
        trace_id="direct-bridge-resume-projection-trace", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    frozen = {"job_id": job.job_id, "request": req.model_dump(mode="json"), "created_at": now.isoformat(),
        "qr": False, "queue_task_id": None}
    completed = _delivered_job(job)

    async def create_image_job(frozen_request, *, job_id, _resume_only):
        assert _resume_only is True
        assert frozen_request.run_id == req.run_id
        assert job_id == job.job_id
        return completed

    async def run_capacity(operation):
        return await operation()

    monkeypatch.setattr(main, "_bridge_job_request", lambda *args, **kwargs: frozen)
    monkeypatch.setattr(main, "create_image_job", create_image_job)
    monkeypatch.setattr(main, "run_with_generation_capacity", run_capacity)

    resumed = asyncio.run(main.resume_bridge_image_job(job.job_id, object(), ""))

    assert resumed.status == "completed"
    saved = repository.get_creative_run(req.run_id)
    assert saved.status == "completed"
    assert saved.generation_jobs[0].status == "completed"


def test_cancel_addresses_same_unit_only(isolated):
    frozen = bridge.freeze(request(2), "cancel-job", generation.utc_now(), False)
    asyncio.run(bridge.cancel(frozen))
    assert isolated.cancelled == ["cancel-job:0", "cancel-job:1"]


def test_v2_adapter_has_no_cross_product_imports():
    import ast
    from pathlib import Path
    path = Path(bridge.__file__)
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom):
            assert not any(term in (node.module or "") for term in ("src_skeleton", "alchemy_creative_agent_3_0", "integrations.render_bridge"))


def test_queue_recovery_bypasses_planning_and_preserves_job(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app.agents.runtime import CreativeManagerRuntime
    from app.schemas import CreateCreativeRunRequest, CreativeRun
    monkeypatch.setattr(task_queue, "settings", replace(settings, task_queue_db_path=tmp_path / "queue.sqlite3"))
    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "run"})
    job = asyncio.run(generation.create_running_image_job(req))
    run = CreativeRun(run_id="run", status="generating", mode="smart_enhance", intent_summary="offline",
                      trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
    claim = task_queue.claim_next_task("worker")
    with task_queue.claimed_task(claim):
        isolated.pending = True
        first = asyncio.run(generation.create_image_job(req, job_id=job.job_id))
        assert first.error["error_code"] == "bridge_wait"
        isolated.pending = False
        runtime = CreativeManagerRuntime()
        async def forbidden(*a, **k): raise AssertionError("must not replan")
        monkeypatch.setattr(runtime, "_run_deterministic_manager", forbidden)
        resumed = asyncio.run(runtime.complete_queued_run(CreateCreativeRunRequest(user_prompt="different"), "run"))
        assert resumed.status == "completed"
        assert resumed.generation_jobs[0].job_id == job.job_id
        assert task_queue.get_success_checkpoint().status == "completed"


def test_stale_claim_after_bridge_response_cannot_debit_or_store(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app.schemas import CreativeRun
    monkeypatch.setattr(task_queue, "settings", replace(settings, task_queue_db_path=tmp_path / "queue.sqlite3"))
    now = generation.utc_now()
    run = CreativeRun(run_id="stale", status="generating", mode="smart_enhance", intent_summary="offline",
                      trace_id="trace", created_at=now, updated_at=now)
    repository.save_creative_run(run)
    task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
    claim = task_queue.claim_next_task("old")
    def supersede(_):
        with task_queue._connect() as db:
            db.execute("UPDATE v2_tasks SET claim_token='superseded' WHERE task_id=?", (claim.task_id,))
    isolated.before_resolve = supersede
    with task_queue.claimed_task(claim), pytest.raises(task_queue.StaleTaskClaim):
        asyncio.run(generation.create_image_job(request(), job_id="stale-job"))
    assert not list((settings.storage_dir / "outputs").glob("**/*"))
    assert isolated.acks == []


@pytest.fixture
def codex_transport(isolated, tmp_path, monkeypatch):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    class Client:
        content = None
        acks = 0
        calls = 0
        async def capabilities(self):
            return {"admission": {"accepting_new_tasks": True}, "routing_availability_v1": {"profiles": [
                {"profile_id": "codex-image", "health": "available", "valid_until": "2099-01-01T00:00:00+00:00"}]},
                "profiles": [{"execution_profile_id": "codex-image", "execution_profile_revision": "1",
                    "parameter_contract": {"dimension_semantics": "original_dimensions_recorded",
                        "codex_adapter": CODEX_ADAPTER_CONTRACT},
                    "image_options_contract": {"quality": {"values": ["auto"]}, "output_format": {"values": ["png", "jpeg"]},
                        "transparent_background": {"values": [True]}, "references": {"max_count": 5}}}],
                "limits": {"max_input_bytes": 16777216, "max_input_image_pixels": 16777216}}
        async def create_task(self, payload):
            self.calls += 1
            self.payload = payload
            task = {"remote_task_id": "task", "origin_key": payload["origin_key"], "request": payload, "state": "queued"}
            if self.content:
                task.update(state="artifacts_ready", attempt_id="attempt", receipt_id="receipt")
            return task

        async def artifact(self, artifact_id, limit):
            return self.content, {}

        async def receipt(self, receipt_id):
            return {"task_id": "task", "attempt_id": "attempt", "receipt_id": receipt_id, "artifact_id": "blob",
                    "execution_profile_id": "codex-image", "execution_profile_revision": "1", "slot_id": "primary",
                    "dimensions": {"width": 1254, "height": 1254}, "size": len(self.content), "mime_type": "image/png"}

        async def accept_registered_receipt(self, receipt_id, **kwargs):
            self.acks += 1

        async def close(self): pass
    client = Client()
    core = PrimaryTransport(PrimarySettings(enabled=True, base_url="http://localhost:9999", token="fixture", state_dir=tmp_path / "core"), client=client)
    monkeypatch.setattr(bridge, "transport", lambda *args: core)
    return client


@pytest.mark.parametrize("prompt,params,variables,delivered", [
    ("A lamp", {"size": "1024x1024"}, {}, 1024),
    ("A lamp", {"size": "1024x1024"}, {"size_mode": "aspect"}, 1254),
    ("A lamp", {"aspect_ratio": "1024x1024"}, {}, 1254),
    ("A lamp, output 512x512", {}, {}, 512),
    ("A lamp", {"size": "1024x1024"}, {"user_prompt": "output 1:1",
        "aspect_lock": {"locked": True, "value": "1024x1024", "source": "user_prompt.size"}}, 1254),
    ("Reference 512x512", {"size": "1024x1024"}, {"user_prompt": "A lamp",
        "aspect_lock": {"locked": True, "value": "1024x1024", "source": "output.aspect_ratio"}}, 1254),
    ("A lamp", {"size": "1024x1024"}, {"user_prompt": "A lamp",
        "aspect_lock": {"locked": True, "value": "1024x1024", "source": "output.size"}}, 1024),
    ("A lamp", {"aspect_ratio": "3:4"}, {}, None),
])
def test_v2_canvas_through_frozen_request_and_delivery(codex_transport, prompt, params, variables, delivered):
    source = io.BytesIO()
    Image.new("RGB", (1254, 1254)).save(source, format="PNG")
    codex_transport.content = source.getvalue()
    req = request()
    req.prompt_plan.prompt = prompt
    req.prompt_plan.provider_parameters.update(params)
    req.prompt_plan.user_variables.update(variables)
    result = asyncio.run(generation.create_image_job(req, job_id="canvas"))
    assert codex_transport.calls == 1
    if not delivered:
        assert result.status == "failed" and not result.outputs and not codex_transport.acks
        assert result.error["error_code"] == "bridge_terminal"
        assert "aspect ratio" in result.error["message"]
        return
    output, = result.outputs
    data = output_storage.read_output_content(output.output_id)[0]
    assert (data == source.getvalue()) == (delivered == 1254)
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (delivered, delivered)
    assert output.metadata["render_bridge_primary"]["canvas"]["native_width"] == 1254
    assert codex_transport.acks == 1


def test_codex_adapter_defaults_unsupported_provider_controls_and_keeps_bridge_primary(codex_transport, monkeypatch):
    client = codex_transport
    auto = asyncio.run(generation.create_image_job(request(), job_id="auto"))
    assert auto.error["error_code"] == "bridge_wait" and client.calls == 1
    req = request()
    req.prompt_plan.provider_parameters.update({"quality": "high", "output_format": "webp",
        "size": "1024x1536", "aspect_ratio": "2:3", "seed": 41, "input_fidelity": "high",
        "background": "transparent", "count": 1})
    seen = []
    class Provider:
        async def generate(self, req):
            seen.append(req.prompt_plan.provider_parameters)
            return V2ImageProviderResult(provider="native_api", model="test", outputs=[V2ImageProviderOutput(b64_json=base64.b64encode(image_bytes()).decode())])
    async def select(_): return Provider()
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    high = asyncio.run(generation.create_image_job(req, job_id="high"))
    assert high.error["error_code"] == "bridge_wait" and client.calls == 2
    assert seen == []
    assert client.payload["parameters"] == {"codex_adapter": "codex_cli_imagegen_v1", "width": 1024, "height": 1536,
                                            "image_options": {"schema_version": "1", "transparent_background": True}}
    assert "2:3" in client.payload["prompt"]
    assert client.payload["references"] == []


def test_explicit_queue_rejection_uses_untouched_original_provider_parameters(isolated, tmp_path, monkeypatch):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    from render_bridge_primary.http import BridgeError
    class Full:
        calls = 0
        async def capabilities(self):
            return {"admission": {"accepting_new_tasks": True}, "routing_availability_v1": {"profiles": [
                {"profile_id": "codex-image", "health": "available", "valid_until": "2099-01-01T00:00:00+00:00"}]},
                "profiles": [{"execution_profile_id": "codex-image", "execution_profile_revision": "1",
                    "parameter_contract": {"dimension_semantics": "original_dimensions_recorded",
                        "codex_adapter": CODEX_ADAPTER_CONTRACT},
                    "image_options_contract": {"quality": {"values": ["auto"]}, "output_format": {"values": ["png", "jpeg"]},
                        "transparent_background": {"values": [True]}, "references": {"max_count": 5}}}],
                "limits": {"max_input_bytes": 16777216, "max_input_image_pixels": 16777216}}
        async def create_task(self, payload):
            self.calls += 1
            self.payload = payload
            raise BridgeError("queue_capacity", status=429)
        async def close(self): pass
    client = Full()
    core = PrimaryTransport(PrimarySettings(enabled=True, base_url="http://localhost:9999", token="fixture", state_dir=tmp_path / "core"), client=client)
    monkeypatch.setattr(bridge, "transport", lambda *args: core)
    req = request()
    req.prompt_plan.provider_parameters.update({"quality": "high", "output_format": "webp",
        "size": "1024x1536", "aspect_ratio": "2:3", "seed": 41, "background": "transparent"})
    seen = []
    class Provider:
        async def generate(self, value):
            seen.append(value.prompt_plan.provider_parameters)
            return V2ImageProviderResult(provider="native_api", model="test", outputs=[V2ImageProviderOutput(
                b64_json=base64.b64encode(image_bytes()).decode())])
    async def select(_): return Provider()
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    result = asyncio.run(generation.create_image_job(req, job_id="api-original"))
    assert result.status == "completed"
    assert seen[0]["quality"] == "high" and seen[0]["output_format"] == "webp"
    assert seen[0]["size"] == "1024x1536" and seen[0]["seed"] == 41
    assert result.outputs[0].metadata["render_bridge_primary"]["reason"] == "bridge_queue_capacity"


def test_direct_controls_require_matching_owner_and_reject_queue_owned(isolated, monkeypatch):
    from dataclasses import replace
    from fastapi import HTTPException
    from app import main
    req = request().model_copy(update={"veyra_user_id": 17})
    bridge.freeze(req, "private", generation.utc_now(), False)
    monkeypatch.setattr(main, "settings", replace(settings, veyra_auth_enabled=True))
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *a: 22)
    with pytest.raises(HTTPException) as wrong:
        main._bridge_job_request("private", object(), "")
    assert wrong.value.status_code == 404
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *a: 17)
    assert main._bridge_job_request("private", object(), "")["job_id"] == "private"
    frozen = bridge.load_frozen("private")
    frozen["queue_task_id"] = "queue-task"
    monkeypatch.setattr(bridge, "load_frozen", lambda job_id=None: frozen)
    with pytest.raises(HTTPException) as owned:
        main._bridge_job_request("private", object(), "")
    assert owned.value.status_code == 409


def test_cancelled_direct_job_cannot_resume_generation(isolated, monkeypatch):
    from app import main
    isolated.pending = True
    pending = asyncio.run(generation.create_image_job(request(), job_id="cancelled"))
    assert pending.error["error_code"] == "bridge_wait"
    cancelled = asyncio.run(main.cancel_bridge_image_job("cancelled", object(), ""))
    assert cancelled.status == "cancelled"
    count = len(isolated.calls)
    isolated.pending = False
    resumed = asyncio.run(generation.create_image_job(request(), job_id="cancelled"))
    assert resumed.status == "cancelled" and len(isolated.calls) == count


def test_receipt_ack_failure_does_not_undo_committed_output(isolated, monkeypatch):
    from render_bridge_primary.http import BridgeError
    async def unavailable(*args, **kwargs): raise BridgeError("bridge_unreachable")
    monkeypatch.setattr(isolated, "acknowledge", unavailable)
    result = asyncio.run(generation.create_image_job(request(), job_id="ack-outage"))
    assert result.status == "completed"
    again = asyncio.run(generation.create_image_job(request(), job_id="ack-outage"))
    assert again.outputs[0].output_id == result.outputs[0].output_id
    assert len(isolated.calls) == 1


@pytest.mark.parametrize("path", ["creative/runs", "creative/runs/async", "image/jobs",
                                  "outputs/out_source/revisions", "outputs/out_source/revisions/async"])
def test_same_key_one_transport_output_and_wallet_call(isolated, monkeypatch, path):
    """Replace planning and external services, retain real worker, storage and billing paths."""
    from dataclasses import replace
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from app import main
    from app.schemas import CreateCreativeRunRequest
    from app.services import queue_worker

    balances, debits = [], []
    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)

    async def balance(**kwargs):
        balances.append(kwargs)

    class Wallet:
        async def debit(self, **kwargs):
            debits.append(kwargs)
            return SimpleNamespace(**kwargs, balance_after=10, replayed=False)

    async def visible(*args, **kwargs):
        return {"user_id": 17}

    async def queue_balance(*args, **kwargs):
        return None

    async def plan(body, *, run_id, **kwargs):
        job = await generation.create_image_job(request().model_copy(update={
            "run_id": run_id, "veyra_user_id": body.veyra_user_id,
        }))
        run = main.creative_manager.build_queued_run(body).model_copy(update={
            "run_id": run_id, "status": job.status, "generation_jobs": [job],
        })
        return repository.save_creative_run(run)

    monkeypatch.setattr(main, "settings", replace(main.settings, veyra_auth_enabled=True))
    monkeypatch.setattr(main, "verify_session_token", lambda _: 17)
    monkeypatch.setattr(main, "_require_output_visible", visible)
    monkeypatch.setattr(main, "build_revision_request", lambda *a, **kw: CreateCreativeRunRequest(
        user_prompt="revision", mode_hint="revision", edit_source_asset_id=str(uuid4())))
    monkeypatch.setattr(main.creative_manager, "_run_deterministic_manager", plan)
    monkeypatch.setattr(queue_worker, "_preflight_veyra_balance", queue_balance)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Wallet)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda *_: None)

    key = str(uuid4())
    client = TestClient(main.app, headers={"Authorization": "Bearer fixture", "Idempotency-Key": key})
    endpoint = "/api/v2/" + path
    low = path == "image/jobs"
    body = request().model_dump(mode="json") if low else (
        {"feedback": "adjust"} if "revisions" in path else {"user_prompt": "fixture"})
    other = endpoint if low else (endpoint.removesuffix("/async") if path.endswith("/async") else endpoint+"/async")

    # The first response is discarded. Recover by key and repeat before and after execution.
    assert client.post(endpoint, json=body).status_code == 202
    receipt = client.get("/api/v2/creative/submissions/" + key).json()
    field = "job_id" if low else "run_id"
    assert client.post(other, json=body).json()[field] == receipt[field]
    processed = queue_worker.process_next_task_once(main.creative_manager, "offline-worker")
    assert processed == path.endswith("/async")
    assert not queue_worker.process_next_task_once(main.creative_manager, "second-worker")
    identifiers = []
    for route in (endpoint, other):
        result = client.post(route, json=body).json()
        assert result[field] == receipt[field] and result["status"] == "completed"
        job = result if low else result["generation_jobs"][0]
        identifiers.append(job["outputs"][0]["output_id"])
    assert identifiers[0] == identifiers[1]
    assert len(isolated.calls) == len(isolated.created_units) == len(balances) == len(debits) == 1
    assert debits[0]["user_id"] == 17 and debits[0]["amount"] == 1
    assert debits[0]["idempotency_key"].startswith("alchemy:v2:")


def test_restart_after_debit_reuses_pixels_and_billing_idempotency(isolated, monkeypatch):
    charged = set()
    debit_calls = []
    balance_calls = []
    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    async def balance(**kwargs): balance_calls.append(kwargs)
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    class Billing:
        async def debit(self, **kwargs):
            key = kwargs["idempotency_key"]
            replayed = key in charged
            charged.add(key)
            debit_calls.append(key)
            return SimpleNamespace(user_id=17, amount=1, balance_after=0, idempotency_key=key,
                                   replayed=replayed, source="v2")
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Billing)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda *_: None)
    save = generation._job_from_result
    def crash(*args, **kwargs): raise OSError("simulated crash after debit")
    monkeypatch.setattr(generation, "_job_from_result", crash)
    req = request().model_copy(update={"veyra_user_id": 17})
    with pytest.raises(OSError):
        asyncio.run(generation.create_image_job(req, job_id="billing-recovery"))
    monkeypatch.setattr(generation, "_job_from_result", save)
    result = asyncio.run(generation.create_image_job(req, job_id="billing-recovery"))
    assert result.status == "completed"
    assert len(charged) == 1 and len(debit_calls) == 2
    assert len(isolated.calls) == 1 and len(balance_calls) == 1


@pytest.mark.parametrize("damage", ["swapped", "duplicate", "foreign_receipt", "replaced_bytes", "missing", "canceled"])
def test_replay_and_ack_require_all_matching_unit_caches(isolated, damage):
    async def forbidden(*args):
        pytest.fail("no new image request")

    req = request(2)
    frozen = bridge.freeze(req, "cache-integrity", generation.utc_now(), False)
    initial = asyncio.run(bridge.generate(frozen, forbidden))
    repository.save_image_job(generation._job_from_result(
        req, initial, job_id="cache-integrity", created_at=generation.utc_now()))
    cache = bridge._cache_path(frozen, 1)
    contents = json.loads(cache.read_text(encoding="utf-8"))
    output = contents["outputs"][0]
    unit = isolated.calls[1]
    if damage == "swapped":
        contents = json.loads(bridge._cache_path(frozen, 0).read_text(encoding="utf-8"))
    elif damage == "duplicate":
        contents["outputs"].append(output)
    elif damage == "foreign_receipt":
        output["metadata"]["render_bridge_primary"]["receipt_id"] = "other"
    elif damage == "replaced_bytes":
        output["b64_json"] = base64.b64encode(bytes(len(image_bytes()))).decode()
    elif damage == "missing":
        isolated.decisions.pop(unit.key)
    elif damage == "canceled":
        isolated.decisions[unit.key].state = "cancel_requested"
    cache.write_text(json.dumps(contents), encoding="utf-8")
    with pytest.raises(bridge.BridgeWait) as caught:
        asyncio.run(bridge.generate(frozen, forbidden))
    assert caught.value.terminal and "checkpoint" in caught.value.state
    assert len(isolated.calls) == 2 and not isolated.claims
    assert asyncio.run(bridge.acknowledge(frozen)) is False
    assert cache.exists() and not isolated.acks


def test_unreadable_api_payload_never_enters_billing(isolated, monkeypatch):
    isolated.api = True
    calls = []
    class Provider:
        async def generate(self, request):
            calls.append(request.client_request_id)
            return V2ImageProviderResult(provider="native_api", model="fixture", outputs=[
                V2ImageProviderOutput(b64_json=base64.b64encode(b"gateway error").decode())])
    async def select(_hint):
        return Provider()
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    monkeypatch.setattr(task_queue, "begin_bridge_finalization",
                        lambda *args: pytest.fail("invalid output cannot enter settlement"))
    for _ in range(2):
        job = asyncio.run(generation.create_image_job(request(), job_id="unreadable-api"))
        assert job.status == "failed" and not job.outputs
    assert len(calls) == 1


@pytest.mark.parametrize("replace_cache", [False, True])
def test_pending_api_with_a_matching_cache_resumes_without_another_call(isolated, replace_cache):
    isolated.api = True
    calls = []
    class Provider:
        async def generate(self, request):
            calls.append(request)
            return V2ImageProviderResult(provider="native_api", model="test", outputs=[
                V2ImageProviderOutput(b64_json=base64.b64encode(image_bytes()).decode(), format="png",
                                      mime_type="image/png", width=23, height=19)])
    async def select(_hint):
        return Provider()

    frozen = bridge.freeze(request(), "api-checkpoint", generation.utc_now(), False)
    original = asyncio.run(bridge.generate(frozen, select))
    assert asyncio.run(bridge.generate(frozen, select)) == original
    if replace_cache:
        path = bridge._cache_path(frozen, 0)
        entry = json.loads(path.read_text(encoding="utf-8"))
        stream = io.BytesIO()
        Image.new("RGB", (23, 19), "magenta").save(stream, format="PNG")
        entry["outputs"][0]["b64_json"] = base64.b64encode(stream.getvalue()).decode()
        path.write_text(json.dumps(entry), encoding="utf-8")
        with pytest.raises(bridge.BridgeWait, match="checkpoint"):
            asyncio.run(bridge.generate(frozen, select))
        assert len(calls) == len(isolated.claims) == 1
        return
    isolated.decisions[isolated.calls[0].key].state = "failed"
    with pytest.raises(bridge.BridgeWait):
        asyncio.run(bridge.generate(frozen, select))
    assert len(calls) == len(isolated.claims) == 1


def test_api_response_loss_is_not_another_provider_attempt(isolated, monkeypatch):
    from app.providers.images.base import V2ImageProviderError
    isolated.api = True
    calls = []
    class Provider:
        async def generate(self, request):
            calls.append(request)
            raise V2ImageProviderError("response lost", provider="native_api")
    async def select(hint): return Provider()
    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    first = run_immediate(generation.create_image_job(request(), job_id="api-loss"))
    assert first.status == "failed"
    again = run_immediate(generation.create_image_job(request(), job_id="api-loss"))
    assert again.error["detail"]["state"] == "api_execution_unknown"
    assert again.error["message"] == (
        "API 执行结果未知（请求可能已到达上游）；系统不会自动重试，以免重复生成或扣费。"
        "本次未收到可展示的图片。"
    )
    assert len(calls) == 1


@pytest.mark.parametrize(("http_status", "expected_state"), [
    (402, "api_rejected"),
    (503, "api_execution_unknown"),
    (None, "api_execution_unknown"),
])
def test_claimed_api_failure_preserves_the_first_outcome(isolated, monkeypatch, http_status, expected_state):
    from app.providers.images.base import V2ImageProviderRuntimeError
    from app.services.queue_worker import _job_retry_directive

    isolated.api = True
    calls, rejected = [], []
    isolated.reject_api = lambda unit, status: rejected.append((unit.key, status))

    class Provider:
        async def generate(self, arg):
            calls.append(arg.client_request_id)
            raise V2ImageProviderRuntimeError(
                "upstream failure", provider="openai_gpt_image", retryable=http_status != 402,
                detail={"http_status": http_status, "operation": "images.generate"},
            )

    async def select(_hint):
        return Provider()

    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    result = run_immediate(generation.create_image_job(request(), job_id="api-terminal"))
    readback = run_immediate(generation.create_image_job(request(), job_id="api-terminal"))
    assert result.status == "failed" and result.outputs == []
    assert readback.error == result.error
    assert len(calls) == 1
    assert _job_retry_directive(result.error) is None
    assert result.error["detail"]["state"] == expected_state
    assert result.error["detail"]["api_request_id"] == calls[0]
    assert result.error["detail"].get("api_http_status") == http_status
    assert rejected == ([(calls[0], 402)] if http_status == 402 else [])
    if http_status == 402:
        assert "余额或额度不足" in result.error["message"]


@pytest.mark.parametrize("kind", ["before_send", "timeout", "conflict"])
def test_api_delivery_evidence_survives_queue_readback(isolated, monkeypatch, kind):
    from app.providers.images.base import V2ImageProviderNotConfiguredError, V2ImageProviderRuntimeError
    from app.services.queue_worker import _job_retry_directive

    isolated.api = True
    calls, closed = [], []
    isolated.reject_api = lambda unit, status, **kw: closed.append((unit.key, status, kw))

    class Provider:
        async def generate(self, arg):
            calls.append(arg.client_request_id)
            if kind == "before_send":
                raise V2ImageProviderNotConfiguredError("missing configuration")
            if kind == "timeout":
                raise TimeoutError("lost response")
            raise V2ImageProviderRuntimeError("conflicting evidence", detail={
                "http_status": 422, "operation": "images.generate",
                "transport_outcome": {"request_state": "accepted_unknown"},
            })

    async def select(_hint):
        return Provider()

    monkeypatch.setattr(generation, "get_v2_image_provider", select)
    result = run_immediate(generation.create_image_job(request(), job_id="api-evidence"))
    readback = run_immediate(generation.create_image_job(request(), job_id="api-evidence"))
    assert result.status == "failed" and not result.outputs
    assert result.error == readback.error and len(calls) == 1
    assert _job_retry_directive(result.error) is None
    expected = "api_not_submitted" if kind == "before_send" else "api_execution_unknown"
    assert result.error["detail"]["state"] == expected
    assert closed == ([(calls[0], None, {"not_submitted": True})] if kind == "before_send" else [])


def test_claimed_openai_unit_sends_one_post_with_the_original_request_id(monkeypatch):
    from app.providers.images.base import V2ImageProviderRequest, V2ImageProviderRuntimeError
    from app.providers.images import openai_gpt_image_2 as provider

    calls = []

    class Unavailable(Exception):
        status_code = 503

    async def generate(**kwargs):
        calls.append(kwargs["extra_headers"]["X-Client-Request-Id"])
        raise Unavailable("upstream unavailable")

    async def acquire(**_kwargs):
        return {}

    monkeypatch.setattr(provider._openai_image_rate_limiter, "acquire", acquire)
    client = SimpleNamespace(images=SimpleNamespace(generate=generate))
    arg = V2ImageProviderRequest(prompt_plan=request().prompt_plan, client_request_id="original-unit")
    with pytest.raises(V2ImageProviderRuntimeError) as error:
        asyncio.run(provider.V2OpenAIGPTImage2Provider()._generate_one(client, arg, index=0))
    assert error.value.detail["http_status"] == 503
    assert calls == ["original-unit"]


def test_claimed_openai_422_logs_structured_diagnostics_without_the_response_body(monkeypatch, caplog):
    from app.providers.images.base import V2ImageProviderRequest, V2ImageProviderRuntimeError
    from app.providers.images import openai_gpt_image_2 as provider

    class Rejected(Exception):
        status_code = 422
        request_id = "req_gateway_422"
        body = {"error": {"type": "invalid_request_error", "code": "invalid_value", "param": "size",
                          "message": "private-upstream-response"}}

    async def generate(**kwargs):
        raise Rejected("private-upstream-response")

    async def acquire(**kwargs):
        return {}

    monkeypatch.setattr(provider._openai_image_rate_limiter, "acquire", acquire)
    client = SimpleNamespace(images=SimpleNamespace(generate=generate))
    arg = V2ImageProviderRequest(prompt_plan=request().prompt_plan, client_request_id="original-unit")
    with pytest.raises(V2ImageProviderRuntimeError) as error:
        asyncio.run(provider.V2OpenAIGPTImage2Provider()._generate_one(client, arg, index=0))

    assert error.value.detail["http_status"] == 422
    assert "client_request_id=original-unit" in caplog.text
    assert "upstream_request_id=req_gateway_422" in caplog.text
    assert "upstream_error_code=invalid_value" in caplog.text
    assert "upstream_error_param=size" in caplog.text
    assert "private-upstream-response" not in caplog.text


def test_explicit_edit_without_source_stops_before_claude_or_image_dispatch(isolated, monkeypatch):
    from app.agents import runtime
    from app.schemas import CreateCreativeRunRequest

    def unexpected(*args, **kwargs):
        pytest.fail("An edit without its original reached Claude.")

    monkeypatch.setattr(runtime, "orchestrate_creative_request", unexpected)
    result = asyncio.run(runtime.CreativeManagerRuntime().run(
        CreateCreativeRunRequest(user_prompt="请保留原图内容，只调整标题的排版", assets=[]),
    ))
    assert result.status == "failed"
    assert not result.generation_jobs
    assert "请上传并选定要修改的原图" in result.next_actions[0]
    assert runtime._requests_existing_image_edit("优化一下图片里的文字和排版")
    assert not runtime._requests_existing_image_edit("按选定案例生成一张海报，保持干净排版")
    assert not runtime._requests_existing_image_edit("生成一张海报，优化图中文字排版")


def test_worker_recovery_does_not_repeat_balance_preflight(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app.agents.runtime import CreativeManagerRuntime
    from app.schemas import CreativeRun
    from app.services import queue_worker
    monkeypatch.setattr(task_queue, "settings", replace(settings, task_queue_db_path=tmp_path / "queue.sqlite3"))
    now = generation.utc_now()
    req = request().model_copy(update={"run_id": "worker-recovery", "veyra_user_id": 17})
    job = asyncio.run(generation.create_running_image_job(req))
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="offline",
                      trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline", "veyra_user_id": 17}, queued_run=run)
    claim = task_queue.claim_next_task("before-restart")
    with task_queue.claimed_task(claim):
        isolated.pending = True
        pending = asyncio.run(generation.create_image_job(req, job_id=job.job_id))
        assert pending.error["error_code"] == "bridge_wait"
        assert task_queue.retry_task(claim, "recover", run, retry_delay_seconds=0, consume_attempt=False)
    isolated.pending = False
    async def forbidden(*args): raise AssertionError("no fresh balance preflight after admitted task")
    monkeypatch.setattr(queue_worker, "_preflight_veyra_balance", forbidden)
    assert queue_worker.process_next_task_once(CreativeManagerRuntime(), "after-restart")
    assert task_queue.get_run_snapshot(req.run_id).status == "completed"
    assert len(isolated.calls) == 2


@pytest.mark.parametrize("pending", [False, True])
def test_cancel_during_first_unit_prevents_next_unit_and_failed_overwrite(isolated, pending):
    isolated.pending = pending
    def cancel_local(unit):
        job = repository.get_image_job("cancel-race")
        repository.save_image_job(job.model_copy(update={"status": "cancelled"}))
    isolated.before_resolve = cancel_local
    result = asyncio.run(generation.create_image_job(request(2), job_id="cancel-race"))
    assert result.status == "cancelled"
    assert repository.get_image_job("cancel-race").status == "cancelled"
    assert [unit.unit_id for unit in isolated.calls] == ["cancel-race:0"]
    assert not list((settings.storage_dir / "outputs").glob("**/*"))


def test_actual_cancel_handler_revokes_queued_claim_and_never_requeues(isolated, monkeypatch, tmp_path):
    from dataclasses import replace
    from app import main
    from app.schemas import CreativeRun
    monkeypatch.setattr(task_queue, "settings", replace(settings, task_queue_db_path=tmp_path / "queue.sqlite3"))
    now = generation.utc_now()
    req = request(2).model_copy(update={"run_id": "cancel-queue"})
    job = asyncio.run(generation.create_running_image_job(req))
    run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="offline",
                      trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
    repository.save_creative_run(run)
    task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
    claim = task_queue.claim_next_task("old-worker")
    with task_queue.claimed_task(claim):
        isolated.pending = True
        pending = asyncio.run(generation.create_image_job(req, job_id=job.job_id))
        assert pending.error["error_code"] == "bridge_wait"
    cancelled = asyncio.run(main.cancel_bridge_image_job(job.job_id, object(), ""))
    assert cancelled.status == "cancelled"
    assert task_queue.get_run_snapshot(req.run_id).status == "cancelled"
    assert not task_queue.task_claim_is_current(claim)
    assert not task_queue.retry_task(claim, "late", run, retry_delay_seconds=0)
    assert task_queue.claim_next_task("new-worker") is None
    with task_queue.claimed_task(claim), pytest.raises(task_queue.StaleTaskClaim):
        asyncio.run(generation.create_image_job(req, job_id=job.job_id))
    assert len(isolated.calls) == 1


@pytest.mark.parametrize("error_name", ["GenerationCapacityExceeded", "GenerationCapacityStorageBusy"])
def test_resume_maps_local_busy_without_dispatch(isolated, monkeypatch, error_name):
    from app import main
    from fastapi import HTTPException
    bridge.freeze(request(), "resume-busy", generation.utc_now(), False)
    async def busy(*args, **kwargs): raise getattr(main, error_name)("busy")
    monkeypatch.setattr(main, "run_with_generation_capacity", busy)
    with pytest.raises(HTTPException) as error:
        asyncio.run(main.resume_bridge_image_job("resume-busy", object(), ""))
    assert error.value.status_code in {429, 503}
    assert isolated.calls == []


@pytest.mark.parametrize("queued", [False, True])
def test_cancel_after_applied_debit_defers_and_publishes_same_pixels(isolated, monkeypatch, queued):
    from app import main
    from app.schemas import CreativeRun
    from fastapi import HTTPException
    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    async def balance(**kwargs): pass
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda *_: None)
    req = request().model_copy(update={"veyra_user_id": 17, "run_id": "paid-run" if queued else None})
    job = asyncio.run(generation.create_running_image_job(req))
    claim = None
    if queued:
        now = generation.utc_now()
        run = CreativeRun(run_id="paid-run", status="generating", mode="smart_enhance", intent_summary="offline",
            trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
        repository.save_creative_run(run)
        task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline"}, queued_run=run)
        claim = task_queue.claim_next_task("billing-worker")
    charged = []
    async def scenario():
        applied, release = asyncio.Event(), asyncio.Event()
        class Billing:
            async def debit(self, **kwargs):
                charged.append(kwargs["idempotency_key"])
                applied.set()
                await release.wait()
                return SimpleNamespace(user_id=17, amount=1, balance_after=0, idempotency_key=kwargs["idempotency_key"], replayed=False)
        monkeypatch.setattr(generation, "VeyraSub2APIClient", Billing)
        if claim is not None:
            with task_queue.claimed_task(claim):
                pending = asyncio.create_task(generation.create_image_job(req, job_id=job.job_id))
        else:
            pending = asyncio.create_task(generation.create_image_job(req, job_id=job.job_id))
        await asyncio.wait_for(applied.wait(), 3)
        try:
            with pytest.raises(HTTPException) as rejected:
                await main.cancel_bridge_image_job(job.job_id, object(), "")
            assert rejected.value.status_code == 409
            assert rejected.value.detail["error_code"] == "bridge_finalization_in_progress"
            if claim is not None:
                assert task_queue.task_claim_is_current(claim)
        finally:
            release.set()
        return await pending
    result = asyncio.run(scenario())
    assert result.status == "completed" and len(result.outputs) == 1
    assert isolated.cancelled == [] and len(charged) == 1 and len(isolated.calls) == 1
    assert output_storage.read_output_content(result.outputs[0].output_id)[0] == image_bytes()


def test_finalization_restart_replays_frozen_debit_even_if_runtime_policy_changes(isolated, monkeypatch):
    from app import main
    from fastapi import HTTPException
    rule = SimpleNamespace(key="alchemy:v2", source="original-source", charge_amount=1)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    async def balance(**kwargs): pass
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda *_: None)
    debits = []
    class Billing:
        async def debit(self, **kwargs):
            debits.append(kwargs)
            if len(debits) == 1:
                raise OSError("debit applied; response lost during process crash")
            return SimpleNamespace(user_id=17, amount=1, balance_after=0,
                idempotency_key=kwargs["idempotency_key"], replayed=True)
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Billing)
    req = request().model_copy(update={"veyra_user_id": 17})
    with pytest.raises(OSError):
        asyncio.run(generation.create_image_job(req, job_id="finalization-restart"))
    with pytest.raises(HTTPException) as rejected:
        asyncio.run(main.cancel_bridge_image_job("finalization-restart", object(), ""))
    assert rejected.value.status_code == 409
    rule.charge_amount = 9
    rule.source = "changed-source"
    rule.key = "changed-key"
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: False)
    result = asyncio.run(generation.create_image_job(req, job_id="finalization-restart"))
    assert result.status == "completed"
    assert debits[0] == debits[1]
    assert len(isolated.calls) == 1


@pytest.mark.parametrize("declined", [True, False])
@pytest.mark.parametrize("mode", ["direct", "queue", "missing"])
def test_wallet_hold_is_bounded_across_restart(isolated, monkeypatch, declined, mode):
    from datetime import timedelta
    from app.agents.runtime import CreativeManagerRuntime
    from app.schemas import CreativeRun
    from app.services import queue_worker
    from app import main
    from app.services.queue_worker import _job_retry_directive

    calls = []
    funded = False
    async def preflight(**kwargs):
        pass

    class Wallet:
        async def debit(self, **params):
            calls.append(params)
            if not funded:
                if declined:
                    raise generation.VeyraInsufficientBalance("balance changed")
                raise generation.VeyraAuthError("unavailable")
            return SimpleNamespace(**params, balance_after=0, replayed=True)

    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    monkeypatch.setattr(generation, "_ensure_veyra_balance", preflight)
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Wallet)
    monkeypatch.setattr(generation, "record_veyra_usage", lambda record: None)
    now = generation.utc_now()
    req = request(2).model_copy(update={"veyra_user_id": 17, "run_id": "wallet-hold"})
    if mode == "queue":
        job = asyncio.run(generation.create_running_image_job(req))
        run = CreativeRun(run_id=req.run_id, status="generating", mode="smart_enhance", intent_summary="offline",
                          trace_id="trace", created_at=now, updated_at=now, generation_jobs=[job])
        repository.save_creative_run(run)
        task_queue.enqueue_creative_task(kind="creative_run", request_payload={"user_prompt": "offline", "veyra_user_id": 17}, queued_run=run)
        claim = task_queue.claim_next_task("before-restart")
        with task_queue.claimed_task(claim):
            isolated.pending = True
            pending = asyncio.run(generation.create_image_job(req, job_id=job.job_id))
            assert pending.error["error_code"] == "bridge_wait"
            assert task_queue.retry_task(claim, "recover", run, retry_delay_seconds=0, consume_attempt=False)
        isolated.pending = False
        ticks = []
        for tick in range(3):
            clock = now + timedelta(seconds=125 * tick + 2)
            monkeypatch.setattr(task_queue, "utc_now", lambda: clock)
            ticks.append(queue_worker.process_next_task_once(CreativeManagerRuntime(), "after-restart"))
        assert ticks == [True, not declined, False]
        assert task_queue.get_run_snapshot(req.run_id).status == "failed"
        assert task_queue.get_run_snapshot(req.run_id).generation_jobs[0].error["detail"]["state"] == "billing_finalization_paused"
        assert len(calls) == (1 if declined else 2)
        funded = True
        task_queue.resume_bridge_owned_task(task_id=claim.task_id, run_id=req.run_id, job_id=job.job_id, settlement_only=True)
        assert queue_worker.process_next_task_once(CreativeManagerRuntime(), "resume")
        assert not queue_worker.process_next_task_once(CreativeManagerRuntime(), "idle")
        assert task_queue.get_run_snapshot(req.run_id).status == "completed"
        job = repository.get_image_job(job.job_id)
    else:
        first = asyncio.run(generation.create_image_job(req, job_id="settle"))
        async def admitted(callback):
            return await callback()
        monkeypatch.setattr(main, "run_with_generation_capacity", admitted)
        async def competing_workers():
            async with main._direct_resume_locks.setdefault(first.job_id, asyncio.Lock()):
                ticks = [asyncio.create_task(main._recover_direct_job(first.job_id)) for _ in range(2)]
                await asyncio.sleep(0)
            await asyncio.gather(*ticks)
        asyncio.run(competing_workers())
        for _ in range(3):
            asyncio.run(main._recover_direct_job(first.job_id))
        assert len(calls) == (1 if declined else 2)
        assert first.job_id not in repository.pending_primary_job_ids()
        assert _job_retry_directive(repository.get_image_job(first.job_id).error) is None
        funded = True
        if mode == "missing":
            bridge._cache_path(bridge.load_frozen(first.job_id), 1).unlink()
            held = asyncio.run(main._continue_direct_job(first.job_id, req))
            assert held.status == "failed" and not held.outputs
            assert len(calls) == (1 if declined else 2)
            assert len(isolated.calls) == 2
            return
        job = asyncio.run(main._continue_direct_job(first.job_id, req, settlement_only=True))
        with pytest.raises(main.HTTPException) as stale:
            asyncio.run(main._continue_direct_job(first.job_id, req, settlement_only=True))
        assert stale.value.status_code == 409
    assert job.status == "completed" and len(job.outputs) == 2
    assert len(calls) == (2 if declined else 3) and all(p == calls[0] for p in calls)
    assert len(isolated.created_units) == 2


def test_uncertain_billing_retains_nonconsuming_finalization_wait(isolated, monkeypatch):
    from app.services.queue_worker import _job_retry_directive
    from app.services.veyra_auth import VeyraAuthError
    rule = SimpleNamespace(key="alchemy:v2", source="v2", charge_amount=1)
    monkeypatch.setattr(generation, "get_billing_rule", lambda _: rule)
    monkeypatch.setattr(generation, "_should_bill_veyra", lambda *a, **k: True)
    async def balance(**kwargs): pass
    monkeypatch.setattr(generation, "_ensure_veyra_balance", balance)
    class Billing:
        async def debit(self, **kwargs): raise VeyraAuthError("billing transport unavailable")
    monkeypatch.setattr(generation, "VeyraSub2APIClient", Billing)
    waiting = asyncio.run(generation.create_image_job(request(), job_id="debit-wait"))
    assert waiting.status == "queued"
    assert waiting.error["error_code"] == "bridge_finalization_wait"
    assert _job_retry_directive(waiting.error).consume_attempt is False
    assert len(isolated.calls) == 1


@pytest.mark.parametrize("version", ["pr38", "pr39"])
@pytest.mark.parametrize("operation", ["resume", "cancel", "ack", "api", "downloaded"])
def test_unversioned_frozen_units_preserve_journal_semantics(isolated, tmp_path, monkeypatch, version, operation):
    import json
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    frozen = bridge.freeze(request(), "upgrade", generation.utc_now(), False)
    frozen.pop("adapter_version")
    frozen.pop("versioned_cache")
    # These are the two exact historical adaptations, not migration of a row.
    unit = (bridge._legacy_unit_request(frozen, 0) if version == "pr38" else
            bridge._normalized_unit_request(frozen, 0, versioned=False))
    class Client:
        calls = []
        async def by_origin(self, origin):
            self.calls.append("lookup")
            return {"origin_key": origin, "request": payload, "remote_task_id": "old-task", "state": "queued"}
        async def cancel(self, task): self.calls.append("cancel")
        async def accept_registered_receipt(self, receipt, **kwargs): self.calls.append("ack")
        async def close(self): pass
    client = Client()
    core = PrimaryTransport(PrimarySettings(enabled=True, base_url="http://localhost:9999", token="fake",
                            state_dir=tmp_path / "core"), client=client)
    data = json.loads(core._start(unit)["data"])
    payload = {"parameters": unit.parameters}
    data.update(payload=payload, task_id="old-task", state="queued")
    if operation == "api":
        core._api(unit, data, "bridge_unavailable")
        assert core.claim_api(unit)
        data = json.loads(core._read(unit)["data"])
    else:
        core._save(unit, data)
    digest = core._read(unit)["digest"]
    monkeypatch.setattr(bridge, "transport", lambda *a: core)
    async def forbidden(*args): raise AssertionError("must not execute API")
    if operation == "resume":
        with pytest.raises(bridge.BridgeWait, match="queued"):
            asyncio.run(bridge.generate(frozen, forbidden))
        assert client.calls == ["lookup"]
    elif operation == "cancel":
        asyncio.run(bridge.cancel(frozen))
        assert "cancel" in client.calls
    else:
        if operation in {"ack", "downloaded"}:
            data.update(receipt_id="receipt", image={"mime_type": "image/png", "width": 23,
                        "height": 19, "size": len(image_bytes())})
            core._save(unit, data, state="artifacts_ready", image=image_bytes())
            result = bridge.provider_result(core._result(core._read(unit)))
        else:
            # PR38 and PR39 already wrote these identifiers into API cache entries.
            result = V2ImageProviderResult(provider="native_api", model="fixture", outputs=[
                V2ImageProviderOutput(b64_json=base64.b64encode(image_bytes()).decode(), metadata={
                    "render_bridge_primary": {k: data[k] for k in ("route", "reason", "execution_key", "origin_key")}
                })])
        cache = bridge._cache_path(frozen, 0)
        cache.parent.mkdir(parents=True, exist_ok=True)
        if operation != "downloaded":
            cache.write_text(result.model_dump_json(), encoding="utf-8")
        recovered = asyncio.run(bridge.generate(frozen, forbidden))
        assert recovered.outputs[0].b64_json == result.outputs[0].b64_json
        if operation == "downloaded":
            provenance = recovered.outputs[0].metadata["render_bridge_primary"]
            assert ("parameter_adaptation" in provenance) == (version == "pr39")
        assert asyncio.run(bridge.acknowledge(frozen)) is False
        repository.save_image_job(generation._job_from_result(
            request(), recovered, job_id="upgrade", created_at=generation.utc_now()))
        # Retain the original wire request for the final identity assertion.
        monkeypatch.setattr(core, "retire_units", lambda units: False)
        assert asyncio.run(bridge.acknowledge(frozen)) is True
        assert core._read(unit)["state"] == ("acked" if operation in {"ack", "downloaded"} else "api_completed")
    assert core._read(unit)["digest"] == digest
    assert json.loads(core._read(unit)["data"])["payload"] == payload


def test_new_frozen_adapter_is_versioned_and_old_without_ledger_stays_strict(isolated, tmp_path):
    from render_bridge_primary import PrimarySettings, PrimaryTransport
    frozen = bridge.freeze(request(), "new-version", generation.utc_now(), False)
    assert bridge.load_frozen("new-version")["adapter_version"] == "codex_cli_imagegen_v1"
    core = PrimaryTransport(PrimarySettings(state_dir=tmp_path / "no-ledger"), client=isolated)
    assert bridge._unit_request(frozen, 0, core).parameters == {"codex_adapter": "codex_cli_imagegen_v1"}
    frozen.pop("adapter_version")
    assert bridge._unit_request(frozen, 0, core).parameters == {"width": 1024, "height": 1024,
        "image_options": {"schema_version": "1", "quality": "auto", "output_format": "png"}}
    assert not core.path.exists()


@pytest.mark.parametrize("field", ["prompt", "owner", "references"])
def test_historical_reconstruction_does_not_relax_digest_guard(isolated, tmp_path, field):
    from render_bridge_primary import PrimarySettings, PrimaryTransport, PrimaryError
    frozen = bridge.freeze(request(), "tamper", generation.utc_now(), False)
    frozen.pop("adapter_version")
    core = PrimaryTransport(PrimarySettings(state_dir=tmp_path / "core"), client=isolated)
    old = bridge._legacy_unit_request(frozen, 0)
    core._start(old)
    if field == "prompt": frozen["request"]["prompt_plan"]["prompt"] = "changed"
    elif field == "references": frozen["references"] = [{"content": base64.b64encode(image_bytes()).decode(), "mime_type": "image/png"}]
    else:
        # Explicit different-owner candidate cannot be used to search another key.
        from dataclasses import replace
        with pytest.raises(PrimaryError, match="invalid_request_candidates"):
            core.match_existing_request((old, replace(old, owner_id="other")))
        return
    with pytest.raises(PrimaryError, match="request_semantics_changed"):
        bridge._unit_request(frozen, 0, core)


def test_pr39_unparseable_legacy_parameters_resume_only_exact_existing_digest(isolated, tmp_path):
    from render_bridge_primary import PrimarySettings, PrimaryTransport, PrimaryError
    req = request()
    req.prompt_plan.provider_parameters['width'] = 'native'
    frozen = bridge.freeze(req, 'pr39-only', generation.utc_now(), False)
    frozen.pop('adapter_version')
    core = PrimaryTransport(PrimarySettings(state_dir=tmp_path / 'core'), client=isolated)
    with pytest.raises(PrimaryError, match='legacy_request_invalid'):
        bridge._unit_request(frozen, 0, core)
    old = bridge._normalized_unit_request(frozen, 0, versioned=False)
    core._start(old)
    assert bridge._unit_request(frozen, 0, core).digest == old.digest


def test_direct_batch_restarts_without_polling_or_queue_takeover(isolated, monkeypatch):
    from dataclasses import replace
    from unittest.mock import AsyncMock
    import app.main as main
    monkeypatch.setattr(main, "settings", replace(main.settings, sync_github_on_startup=False,
                        enable_remote_github_sync=False, task_queue_inline_worker_enabled=False))
    monkeypatch.setattr(main.PrimaryHealthMonitor, "run_forever", AsyncMock())
    monkeypatch.setattr(main, "_prewarm_case_search_index", AsyncMock())
    req = request()
    req.prompt_plan.provider_parameters["count"] = 2
    job = asyncio.run(generation.create_running_image_job(req))
    resolve = isolated.resolve

    async def stop_second(unit, **kwargs):
        if isolated.calls:
            raise asyncio.CancelledError
        return await resolve(unit, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(isolated, "resolve", stop_second)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(generation.create_image_job(req, job_id=job.job_id))
    frozen = bridge.load_frozen(job.job_id)
    assert bridge._cache_path(frozen, 0).exists()
    monkeypatch.setattr(main, "bootstrap_v2_repository", lambda **kw: None)
    async def boot():
        async with main.app.router.lifespan_context(main.app):
            for _ in range(100):
                current = repository.get_image_job(job.job_id)
                if current.status == "completed":
                    assert len(current.outputs) == 2
                    return
                await asyncio.sleep(.02)
            pytest.fail("direct job has no worker after restart")
    asyncio.run(boot())
    asyncio.run(boot())
    assert len(isolated.calls) == 2


def test_direct_restart_never_steals_a_queue_claim_or_recreates_missing_freeze(isolated, monkeypatch):
    from app import main
    req = request(count=2)
    job = asyncio.run(generation.create_running_image_job(req))
    with pytest.raises(ValueError, match="bridge_checkpoint_binding_mismatch"):
        asyncio.run(main._continue_direct_job(job.job_id, req))
    frozen = bridge.freeze(req, job.job_id, job.created_at, False)
    for mismatch in ({"queue_task_id": "leased-task"}, {"job_id": "unrelated-job"}):
        monkeypatch.setattr(bridge, "load_frozen", lambda _: {**frozen, **mismatch})
        assert asyncio.run(main._recover_direct_job(job.job_id)) is False
    assert not isolated.calls
    assert repository.get_image_job(job.job_id).status == "running"
