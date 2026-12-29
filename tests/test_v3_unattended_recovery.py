"""Offline worker restart through V3's actual project and delivery paths."""
import asyncio
import base64
from decimal import Decimal
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from app import main
from alchemy_creative_agent_3_0.app.product_api.outputs import V3GeneratedOutputStore
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.product_api.service import PersistentProductJobStore
from alchemy_creative_agent_3_0.app.project_mode.store import PersistentProjectStore
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import (
    EcommerceRemoteBrainTestProvider,
    ecommerce_test_service,
)
from alchemy_creative_agent_3_0.tests.test_v3_general_canvas_authority import LAKE_PAIR
from render_bridge_primary import PrimaryTransport
from render_bridge_primary.http import BridgeClient, BridgeError


def test_restart_index_never_filters_nonterminal_or_changes_full_history(tmp_path, monkeypatch):
    from alchemy_creative_agent_3_0.app.product_api.service import (
        ProductJobRecord, ProductJobStatusValue, CreateCreativeJobRequest,
    )

    store = PersistentProductJobStore(tmp_path / "v3_jobs")
    for status in ProductJobStatusValue:
        store.save(ProductJobRecord(
            request=CreateCreativeJobRequest(user_input="offline"),
            status=status, job_id_value=f"job_{status.value}",
        ))
    expected = {"planned", "generating", "finalizing"}
    assert {r.status.value for r in store.iter_recovery_records()} == expected
    other = PersistentProductJobStore(store.storage_root)
    assert {r.status.value for r in other.iter_recovery_records()} == expected
    assert {r.status for r in other.iter_all_records()} == set(ProductJobStatusValue)
    # Even a formerly terminal job can have a later authoritative revision.
    record = store.get("job_generated")
    record.status = ProductJobStatusValue.FINALIZING
    store.save(record)
    assert "job_generated" in {r.job_id for r in other.iter_recovery_records()}
    assert other.get("job_selected").status == ProductJobStatusValue.SELECTED
    # The actual startup hook must not fall back to bulk loading history.
    monkeypatch.setattr(main.v3_route_handlers.service, "job_store", other)
    monkeypatch.setattr(other, "iter_all_records", lambda: pytest.fail("full history read"))
    assert main._recover_v3_interrupted_background_generations() == 0


@pytest.mark.skipif(sys.platform != "linux", reason="Linux release to runtime handoff")
def test_startup_uses_verified_seed_only_for_unchanged_terminal_versions(tmp_path, monkeypatch):
    from alchemy_creative_agent_3_0.app import terminal_jobs
    from alchemy_creative_agent_3_0.app.product_api.service import (
        ProductJobRecord, ProductJobStatusValue, CreateCreativeJobRequest,
    )
    from scripts.vps_cutover_guard import _TerminalScan

    store = PersistentProductJobStore(tmp_path / "v3_jobs")
    private = tmp_path / "release"
    private.mkdir(mode=0o700)
    record = ProductJobRecord(
        request=CreateCreativeJobRequest(user_input="offline"),
        status=ProductJobStatusValue.SELECTED, job_id_value="job_selected",
    )
    store.save(record)
    path = store.storage_root / "job_selected.json"
    scan = _TerminalScan(private, store.storage_root)
    assert not scan.already_terminal(path)
    scan.remember(path, "selected")
    assert scan.finish(idle=True, seed=True)["startup_seeded"]
    reads = []
    read = store._read_payload
    monkeypatch.setattr(store, "_read_payload", lambda p: reads.append(p.name) or read(p))
    assert list(store.iter_recovery_records()) == []
    assert reads == []
    index = store.storage_root / terminal_jobs.INDEX
    index.write_bytes(index.read_bytes()[:-1])
    assert list(store.iter_recovery_records()) == []
    assert reads == [path.name]
    assert list(store.iter_recovery_records()) == []
    assert reads == [path.name]
    record.status = ProductJobStatusValue.GENERATING
    store.save(record)
    assert [r.job_id for r in store.iter_recovery_records()] == ["job_selected"]
    assert reads == [path.name, path.name]
    # A read-only cache, missing index, or reboot cannot suppress a live job.
    index.unlink(missing_ok=True)
    monkeypatch.setattr(terminal_jobs, "write", lambda *_args: False)
    assert [r.job_id for r in store.iter_recovery_records()] == ["job_selected"]


class WorkerStopped(BaseException):
    pass


class LakeBrain(EcommerceRemoteBrainTestProvider):
    """Sign both lake shots with the distinct traits required by General variation history."""

    def run(self, request):
        result = super().run(request)
        if request.stage == "provider_prompt_finalize" and request.requested_image_count == 2:
            sunrise, sunset = result["canonical_provider_prompts"]
            sunrise["prompt"] += " Frame the boat in a wide view of the lake at sunrise."
            sunrise["retained_variation_elements"] = [{"axis": "framing", "value": "wide_lake_view"}]
            sunset["prompt"] += " Focus attention on the boat's reflection in the sunset."
            sunset["retained_variation_elements"] = [{"axis": "attention", "value": "sunset_reflection"}]
        return result


@pytest.fixture
def offline_worker(tmp_path, monkeypatch, request):
    config = tmp_path / "primary.json"
    config.write_text(json.dumps(dict(schema_version="1", mode="enabled", profiles=["codex-image"],
                                      base_url="https://offline.invalid", workspace="offline")), encoding="utf-8")
    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG", str(config))
    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT", str(tmp_path / "ledger"))
    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_PRIMARY_TOKEN", "test")
    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_URL", "https://offline.invalid")
    monkeypatch.setenv("ALCHEMY_RENDER_BRIDGE_WORKSPACE", "offline")
    monkeypatch.setenv("ALCHEMY_V3_OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "false")
    monkeypatch.setattr(main.settings, "default_image_provider", "openai_gpt_image")
    monkeypatch.setattr(main.settings, "openai_api_key", "sk-offline")
    monkeypatch.setattr(main.settings, "openai_base_url", "https://offline.invalid/v1")
    monkeypatch.setattr(main.settings, "openai_image_gateway_managed_failover", True)
    monkeypatch.setattr(main.settings, "veyra_auth_enabled", False)
    calls = []
    queue = []
    debits = []

    async def unavailable(*args):
        raise BridgeError("bridge_unreachable")

    async def offline(self, request):
        assert request.url.path.endswith("/images/generations")
        calls.append(request.headers["x-client-request-id"])
        buf = BytesIO()
        Image.new("RGB", (1024, 1024), "blue" if len(calls) == 1 else "orange").save(buf, format="PNG")
        return httpx.Response(200, request=request, json={"created": 1, "data": [
            {"b64_json": base64.b64encode(buf.getvalue()).decode()}]})

    def boot():
        for name in ("jobs", "live_attempts", "watchdogs", "owner_by_job", "owner_active", "pending_by_owner"):
            monkeypatch.setattr(main, "_v3_background_generation_" + name, {})
        service = ecommerce_test_service(brain_provider=LakeBrain(),
                                         job_store=PersistentProductJobStore(tmp_path / "jobs"),
                                         output_store=V3GeneratedOutputStore(tmp_path / "outputs"))
        service.account_image_billing = SimpleNamespace(
            prepare=lambda user, count: Decimal("1.00"),
            debit=lambda user, amount, job: debits.append((user, amount, job)),
        )
        handlers = V3ProductRouteHandlers(service=service, project_store=PersistentProjectStore(tmp_path / "projects"))
        monkeypatch.setattr(main, "v3_route_handlers", handlers)
        monkeypatch.setattr(main, "_v3_background_generation_runtime_id", main.uuid4().hex)
        return handlers

    def execute():
        func, args = queue.pop(0)
        func(*args)

    monkeypatch.setattr(BridgeClient, "capabilities", unavailable)
    monkeypatch.setattr(httpx.AsyncClient, "_send_single_request", offline)
    monkeypatch.setattr(main, "_v3_generation_executor",
                        SimpleNamespace(submit=lambda f, *args: queue.append((f, args))))
    handlers = boot()
    case = getattr(request, "param", 2)
    count = case if isinstance(case, int) else 2
    project = dict(user_goal="One lake illustration" if count == 1 else "Two lake illustrations",
                   primary_template_id="general_template")
    pid = handlers.post_projects(main._v3_payload_with_veyra_owner(project, 41))["project"]["project_id"]
    meta = dict(veyra_user_id=41, require_real_images=True, requested_image_count=count, requested_image_size="1:1",
                v3_user_initiated_generation=True, disable_visual_auto_retry=True)
    auto = dict(quality_mode="standard", metadata=meta)
    body = dict(user_input="Single square print of a boat." if count == 1 else
                "Two separate square prints of a boat, first sunrise, then sunset.",
                template_id="general_template", use_project_context=True, uploaded_asset_ids=[], metadata=meta)
    if isinstance(case, str):
        body["user_input"] = case
    status = handlers.post_project_job(pid, main._v3_project_job_payload_with_auto_generate_intent(body, auto))
    job = status["job_id"]
    assert status["status"] == "planned"
    return SimpleNamespace(boot=boot, execute=execute, calls=calls, queue=queue, job=job, project=pid,
                           auto=auto, debits=debits, service=handlers.service)


@pytest.mark.parametrize("damage", ["none", "missing", "cancel", "no_journal", "replaced"])
def test_project_restart_requires_bound_prefix_and_only_sends_missing_unit(offline_worker, monkeypatch, tmp_path, damage):
    w = offline_worker
    resolve = PrimaryTransport.resolve

    async def stop_second(self, request, **kwargs):
        if w.calls and not self.has_binding(request):
            raise WorkerStopped
        return await resolve(self, request, **kwargs)

    assert main._start_v3_project_generation_background(w.project, w.job, w.auto)
    with monkeypatch.context() as patch:
        patch.setattr(PrimaryTransport, "resolve", stop_second)
        with pytest.raises(WorkerStopped):
            w.execute()
    assert len(w.calls) == 1
    service = w.boot().service
    first, = service.output_store.list_by_job(w.job)
    path = Path(first.file_path)
    original = hashlib.sha256(path.read_bytes()).digest()
    if damage == "missing":
        path.unlink()
    elif damage == "replaced":
        assert service.output_store.file_for_variant(first.output_id, "download")
        Image.new("RGB", (1024, 1024), "magenta").save(path, format="PNG")
        assert service.output_store.file_for_variant(first.output_id, "download") is None
    elif damage == "cancel":
        record = service.job_store.get(w.job)
        record.request.metadata["render_bridge_primary_cancel_requested"] = True
        service.job_store.save(record)
    elif damage == "no_journal":
        (tmp_path / "ledger" / "v3" / "primary.sqlite3").rename(tmp_path / "saved.sqlite3")

    main._recover_v3_interrupted_background_generations()
    if damage != "none":
        assert not w.queue and len(w.calls) == 1
        return
    assert len(w.queue) == 1
    w.execute()
    assert service.job_store.get(w.job).status.value == "generated"
    assert len(service.output_store.list_by_job(w.job)) == 2
    assert hashlib.sha256(path.read_bytes()).digest() == original
    assert len(w.calls) == len(set(w.calls)) == 2
    # General retains bound outputs during an inspector outage. Verify exactly
    # what was delivered and charged, including after another cold boot.
    record = service.job_store.get(w.job)
    package = record.generation_result.metadata["post_generation_review_package"]
    outputs = {o.output_id for o in service.output_store.list_by_job(w.job)}
    delivery, visible, _ = service._public_final_delivery_projection(record.generation_result)
    assert delivery["final_delivery_output_count"] == 2 and delivery["reviewed_output_count"] == 0
    assert outputs == set(package["quality_advisory_output_ids"]) == set(visible)
    assert record.account_image_billing.charged
    assert len(record.account_image_billing.output_ids) == 2 and set(record.account_image_billing.output_ids) == outputs
    assert w.debits == [(41, Decimal("2.00"), w.job)]
    w.boot()
    main._recover_v3_interrupted_background_generations()
    assert not w.queue and len(w.calls) == 2
    assert w.debits == [(41, Decimal("2.00"), w.job)]


def test_only_accepted_executor_work_survives_queued_restart(offline_worker):
    w = offline_worker
    w.boot()
    main._recover_v3_interrupted_background_generations()
    assert not w.queue  # An unclaimed planning record alone cannot authorize generation.
    assert main._start_v3_project_generation_background(w.project, w.job, w.auto)
    w.queue.clear()
    service = w.boot().service
    main._recover_v3_interrupted_background_generations()
    assert len(w.queue) == 1
    w.execute()
    assert service.job_store.get(w.job).status.value == "generated"
    assert len(w.calls) == len(set(w.calls)) == 2


@pytest.mark.parametrize("offline_worker,boundary", [
    (2, "review"), (2, "vision_unavailable"), (2, "debit"), (2, "charged"), (2, "lost_file"),
    (1, "charged"), (1, "lost_file"), (1, "no_timeout"), (1, "wrong_owner"), (1, "wrong_attempt"),
    (1, "cancelled"), (1, "unpaid"), (1, "same_runtime"),
], indirect=["offline_worker"])
def test_restart_finalizing_never_reenters_generation(offline_worker, monkeypatch, boundary):
    _restart_finalizing(offline_worker, monkeypatch, boundary)


@pytest.mark.parametrize("offline_worker", [
    "同一座湖的两张独立方形风景插画，一张是日出，另一张是蓝调时刻。",
    LAKE_PAIR,
], indirect=True, ids=["zh-lake", "en-lake"])
def test_pre_dispatch_rejection_settles_one_batch_even_after_restart(offline_worker, monkeypatch):
    from alchemy_creative_agent_3_0.tests.test_v3_bridge_primary_transport import Client
    w = offline_worker
    attempts = []
    client = Client()

    async def reject(self, payload):
        attempts.append(payload)
        index = len(attempts)
        return {"remote_task_id": f"task_{index}", "origin_key": payload["origin_key"], "request": payload,
                "attempt_id": f"attempt_{index}", "state": "failed", "receipt_id": None,
                "delivery_ack": "pending", "action_required_detail": {"code": "codex_image_tool_arguments_rejected"}}

    monkeypatch.setattr(BridgeClient, "capabilities", lambda self: client.capabilities())
    monkeypatch.setattr(BridgeClient, "create_task", reject)
    _restart_finalizing(w, monkeypatch, "charged")
    assert len(attempts) == len({x["origin_key"] for x in attempts}) == 2
    assert all(x["references"] == [] for x in attempts)
    assert len(set(w.calls)) == len(w.calls) == 2
    service = w.boot().service
    main._recover_v3_interrupted_background_generations()
    assert not w.queue and w.debits == [(41, Decimal("2.00"), w.job)]
    assert len(service.output_store.list_by_job(w.job)) == 2


def _restart_finalizing(w, monkeypatch, boundary):
    from app.services.image_recovery import tasks

    count = w.auto["metadata"]["requested_image_count"]
    assert main._start_v3_project_generation_background(w.project, w.job, w.auto)

    def approve_offline(service):
        review = service._attach_post_generation_review

        def approved(*args, **kwargs):
            result = review(*args, **kwargs)
            for item in result.metadata["post_generation_review_package"]["inspections"]:
                item.update(status="pass", mode="vision_model", verification_state="verified",
                            evidence={"provider_pixel_result_certified": True})
            return result

        monkeypatch.setattr(service, "_attach_post_generation_review", approved)

    def stop(*args, **kwargs):
        if boundary == "debit":
            w.debits.append(args)
        raise WorkerStopped

    if count == 1 or boundary in {"charged", "lost_file"}:
        approve_offline(w.service)
        monkeypatch.setattr(w.service, "_persist_output_store_job_closure", stop)
    elif boundary == "debit":
        approve_offline(w.service)
        monkeypatch.setattr(w.service.account_image_billing, "debit", stop)
    else:
        monkeypatch.setattr(w.service, "_attach_post_generation_review", stop)
    with pytest.raises(WorkerStopped):
        w.execute()
    service = w.boot().service
    if boundary == "review":
        approve_offline(service)
    record = service.job_store.get(w.job)
    assert record.status.value == "finalizing"
    if count == 1 or boundary in {"charged", "lost_file"}:
        assert record.account_image_billing.charged
        original_ids = record.account_image_billing.output_ids
        assert len(original_ids) == count
        if boundary == "lost_file":
            Path(service.output_store.list_by_job(w.job)[0].file_path).unlink()
    if count == 1:
        assert record.background_generation_request is None
        md = record.request.metadata
        if boundary == "wrong_owner":
            md["veyra_user_id"] = 42
        elif boundary == "wrong_attempt":
            md["background_generation_attempt_id"] = "different-attempt"
        elif boundary == "cancelled":
            md["render_bridge_primary_cancel_requested"] = True
        elif boundary == "unpaid":
            record.account_image_billing.charged = False
        elif boundary == "same_runtime":
            md["background_generation_watchdog"]["runtime_id"] = main._v3_background_generation_runtime_id
        elif boundary == "no_timeout":
            md["background_generation_watchdog"]["enabled"] = False
        service.job_store.save(record)
        monkeypatch.setattr(service.account_image_billing, "debit", lambda *a: pytest.fail("duplicate debit"))
    assert len(w.calls) == count
    monkeypatch.setattr(service.scenario_runtime, "generate_job", lambda *a, **k: pytest.fail("replayed generation"))

    must_stay_held = boundary in {"wrong_owner", "wrong_attempt", "cancelled", "unpaid", "same_runtime"}

    async def restart():
        tasks.start(1)
        try:
            main._recover_v3_interrupted_background_generations()
            if must_stay_held:
                if tasks.tasks:
                    await asyncio.wait_for(asyncio.gather(*list(tasks.tasks.values())), timeout=2)
                assert not w.queue
                return
            if boundary in {"debit", "charged", "lost_file", "no_timeout"}:
                assert ("v3", w.job) in tasks.tasks
                assert not w.queue
                # Advance past the stored wallet cooldown without a browser poll.
                monkeypatch.setattr("alchemy_creative_agent_3_0.app.product_api.service.time",
                                    lambda: record.account_image_billing.retry_after + 1)
                for _ in range(100):
                    if w.queue:
                        break
                    await asyncio.sleep(.01)
            assert len(w.queue) == 1
        finally:
            await tasks.close()

    asyncio.run(restart())
    if must_stay_held:
        assert len(w.calls) == len(w.debits) == 1
        assert service.job_store.get(w.job).status.value == "finalizing"
        return
    w.execute()
    assert len(w.calls) == count
    saved = service.job_store.get(w.job)
    if count == 1:
        assert saved.account_image_billing.output_ids == original_ids
        assert [o.output_id for o in service.output_store.list_by_job(w.job)] == list(original_ids)
        assert w.debits == [(41, Decimal("1.00"), w.job)]
    if boundary == "lost_file":
        assert saved.status.value == "finalizing" and saved.account_image_billing.charged
        assert saved.account_image_billing.code == "delivery_unavailable"
        assert len(w.debits) == 1
        return
    if boundary == "vision_unavailable":
        assert saved.status.value == "blocked"
        assert not w.debits
        return
    assert saved.status.value == "generated"
    assert saved.account_image_billing.charged
    if count == 1:
        assert service.output_store.file_for_variant(original_ids[0], "download")
        w.boot()
        main._recover_v3_interrupted_background_generations()
        assert not w.queue and len(w.debits) == len(w.calls) == 1
    elif boundary == "debit":
        assert w.debits == [(41, Decimal("2.00"), w.job)] * 2
    else:
        assert w.debits == [(41, Decimal("2.00"), w.job)]


@pytest.mark.parametrize("failure", ["response_lost", "still_down", "insufficient_balance"])
def test_live_settlement_after_partial_review_never_reopens_generation(offline_worker, monkeypatch, failure):
    from app.services.image_recovery import tasks
    from alchemy_creative_agent_3_0.app.product_api.account_billing import V3AccountImageBillingError

    w = offline_worker
    review = w.service._attach_post_generation_review
    reviewed = []
    wallet = {}
    wakeups = []
    notify = tasks.notify_from_worker

    def track_wakeup(product, identifier, advance):
        wakeups.append((product, identifier))
        notify(product, identifier, advance)

    monkeypatch.setattr(tasks, "notify_from_worker", track_wakeup)

    def partial_review(*args, **kwargs):
        result = review(*args, **kwargs)
        a, b = result.metadata["post_generation_review_package"]["inspections"]
        # Replace both offline findings. Leaving vision_provider_unavailable
        # on A would describe an advisory outage, not an explicit review hold.
        a.update(status="manual_review", mode="vision_model", verification_state="verified",
                 detected_issues=[], evidence={"provider_status": "manual_review", "provider_pixel_result_certified": True})
        b.update(status="pass", mode="vision_model", verification_state="verified",
                 detected_issues=[], evidence={"provider_status": "pass", "provider_pixel_result_certified": True})
        reviewed.append(b["output_id"])
        return result

    def debit(user, amount, job):
        w.debits.append((user, amount, job))
        if failure == "response_lost":
            wallet.setdefault(job, amount)
            if len(w.debits) > 1:
                return
        raise V3AccountImageBillingError(
            "insufficient_balance" if failure == "insufficient_balance" else "wallet_unavailable")

    monkeypatch.setattr(w.service, "_attach_post_generation_review", partial_review)
    monkeypatch.setattr(w.service.account_image_billing, "debit", debit)

    async def simulate():
        tasks.start(1)
        try:
            assert main._start_v3_project_generation_background(w.project, w.job, w.auto)
            await asyncio.to_thread(w.execute)
            record = w.service.job_store.get(w.job)
            assert record.status.value == "finalizing" and list(record.account_image_billing.output_ids) == reviewed
            _, visible, _ = w.service._public_final_delivery_projection(record.generation_result)
            assert set(visible) == set(reviewed)
            assert w.debits == [(41, Decimal("1.00"), w.job)]
            monkeypatch.setattr("alchemy_creative_agent_3_0.app.product_api.service.time",
                                lambda: record.account_image_billing.retry_after + 1)
            for _ in range(500):
                await asyncio.sleep(.01)
                if w.queue or not tasks.tasks:
                    break
            if failure != "insufficient_balance":
                assert len(w.queue) == 1
                await asyncio.to_thread(w.execute)
                await asyncio.sleep(.1)
            # Do not even schedule a redundant read after the server has
            # handed settlement back to the owner.
            assert wakeups == ([] if failure == "insufficient_balance" else [("v3", w.job)])
            assert not w.queue and not tasks.tasks
            current = w.service.job_store.get(w.job)
            monkeypatch.setattr("alchemy_creative_agent_3_0.app.product_api.service.time",
                                lambda: current.account_image_billing.retry_after + 1)

            async def owner(*args):
                return 41
            monkeypatch.setattr(main, "_require_v3_job_read_visible", owner)
            await main.v3_get_job_endpoint(w.job, None, "")
            assert not w.queue
            if failure != "response_lost":
                assert not await main._recover_v3_pending_settlement(w.job)
                assert not w.queue
        finally:
            await tasks.close()

    asyncio.run(simulate())
    record = w.service.job_store.get(w.job)
    assert len(w.calls) == 2 and len(reviewed) == 1
    assert w.debits == [(41, Decimal("1.00"), w.job)] * (1 if failure == "insufficient_balance" else 2)
    assert record.account_image_billing.charged == (failure == "response_lost")
    assert wallet == ({w.job: Decimal("1.00")} if failure == "response_lost" else {})
    if failure != "response_lost":
        assert w.service.get_job(w.job).metadata["image_billing"]["resume_required"] is True
        before = list(w.debits)
        monkeypatch.setattr(main, "_require_v3_job_visible", lambda *a: 42)
        with pytest.raises(main.HTTPException):
            asyncio.run(main.v3_resume_settlement(w.job, None, ""))
        assert w.debits == before
        monkeypatch.setattr(main, "_require_v3_job_visible", lambda *a: 41)
        def funded(user, amount, job):
            w.debits.append((user, amount, job))
            wallet.setdefault(job, amount)
        monkeypatch.setattr(w.service.account_image_billing, "debit", funded)
        asyncio.run(main.v3_resume_settlement(w.job, None, ""))
        with pytest.raises(main.HTTPException) as stale:
            asyncio.run(main.v3_resume_settlement(w.job, None, ""))
        assert stale.value.status_code == 409
        assert w.debits == before + [before[0]]
        assert wallet == {w.job: Decimal("1.00")} and len(w.calls) == 2
        assert w.service.job_store.get(w.job).status.value == "generated"


def test_unknown_api_acceptance_does_not_create_a_replacement(offline_worker, monkeypatch):
    w = offline_worker
    send = httpx.AsyncClient._send_single_request

    async def lose_response(client, request):
        response = await send(client, request)
        if len(w.calls) == 2:
            raise WorkerStopped
        return response

    assert main._start_v3_project_generation_background(w.project, w.job, w.auto)
    with monkeypatch.context() as patch:
        patch.setattr(httpx.AsyncClient, "_send_single_request", lose_response)
        with pytest.raises(WorkerStopped):
            w.execute()

    for _ in range(2):
        service = w.boot().service
        main._recover_v3_interrupted_background_generations()
        assert not w.queue
        assert len(w.calls) == 2
        assert len(service.output_store.list_by_job(w.job)) == 1
        assert not w.debits
