import asyncio
from threading import BoundedSemaphore
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.services import alchemy_lab as lab


def test_concurrent_lab_workbench_submission_schedules_one_original(tmp_path, monkeypatch):
    store = lab.AlchemyLabStore(tmp_path / "lab.sqlite3")
    capacity = BoundedSemaphore(4)
    scheduled = []
    monkeypatch.setattr(lab, "lab_store", store)
    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", capacity)
    monkeypatch.setattr(lab, "_should_run_inline", lambda _: False)

    def schedule(session_id, *, veyra_user_id):
        scheduled.append((session_id, veyra_user_id))
        capacity.release()

    monkeypatch.setattr(lab, "_schedule_exploration_session", schedule)
    request = lab.ExplorationRequest(idea="Test", target_count=1, selected_style_ids=["M002"], aspect_ratio="4:5")
    submission = "12345678-1234-4123-a123-1234567890ab"

    async def simulate():
        monkeypatch.setattr(lab, "_build_exploration_session", AsyncMock(side_effect=AssertionError("premature plan")))
        first, retry = await asyncio.gather(
            lab.create_exploration_session(request, veyra_user_id=10, submission_id=submission),
            lab.create_exploration_session(request, veyra_user_id=10, submission_id=submission),
        )
        assert first.id == retry.id
        assert scheduled == [(first.id, 10)]
        assert (await lab.create_exploration_session(request, veyra_user_id=10, submission_id=submission)).id == first.id
        with pytest.raises(lab.LabSubmissionConflict):
            await lab.create_exploration_session(request.model_copy(update={"idea": "Different"}), veyra_user_id=10,
                                                 submission_id=submission)
        other = await lab.create_exploration_session(request, veyra_user_id=20, submission_id=submission)
        assert other.id != first.id
        assert scheduled == [(first.id, 10), (other.id, 20)]

    asyncio.run(simulate())


KEY = "12345678-1234-4123-a123-1234567890ab"


def test_lab_receipt_precedes_planning_and_survives_lost_ack(tmp_path, monkeypatch):
    store = lab.AlchemyLabStore(tmp_path / "lab.sqlite3")
    monkeypatch.setattr(lab, "lab_store", store)
    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", BoundedSemaphore(2))
    schedule = Mock()
    monkeypatch.setattr(lab, "_schedule_exploration_session", schedule)
    plan = AsyncMock(return_value=None)
    monkeypatch.setattr(lab, "plan_lab_intent", plan)
    monkeypatch.setattr(lab, "_should_run_inline", lambda _: False)
    request = lab.ExplorationRequest(idea="menu", selected_style_ids=["M002"])

    async def exercise():
        receipt = await lab.create_exploration_session(request, veyra_user_id=12, submission_id=KEY)
        plan.assert_not_awaited()
        assert receipt.status == "queued" and not receipt.variants and receipt.progress["total"] == 1
        assert lab.comparison_board(receipt).groups == []
        assert lab.get_lab_submission(KEY, 12).id == receipt.id
        assert lab.get_lab_submission(KEY, 13) is None
        assert (await lab.create_exploration_session(request, veyra_user_id=12, submission_id=KEY)).id == receipt.id
        schedule.assert_called_once_with(receipt.id, veyra_user_id=12)
        # Simulate process loss after admission and two owners reaching preparation.
        first, second = store.get(receipt.id), store.get(receipt.id)
        prepared, won = await lab._prepare_admitted_session(first)
        assert won and len(prepared.variants) == 1
        latest, won = await lab._prepare_admitted_session(second)
        assert not won and latest.variants[0].id == prepared.variants[0].id
        replay = await lab.create_exploration_session(request, veyra_user_id=12, submission_id=KEY)
        assert replay.variants[0].id == prepared.variants[0].id
        assert schedule.call_count == 1
        with pytest.raises(lab.LabSubmissionConflict):
            await lab.create_exploration_session(request.model_copy(update={"target_count": 4}),
                                                veyra_user_id=12, submission_id=KEY)
        with pytest.raises(lab.LabSubmissionConflict):
            await lab.create_exploration_session(request.model_copy(update={"idea": "other"}),
                                                veyra_user_id=12, submission_id=KEY)
    asyncio.run(exercise())


def test_preparation_failure_or_cancellation_cannot_start_generation(tmp_path, monkeypatch):
    store = lab.AlchemyLabStore(tmp_path / "store.sqlite")
    monkeypatch.setattr(lab, "lab_store", store)
    monkeypatch.setattr(lab, "_LAB_SESSION_CAPACITY", BoundedSemaphore(2))
    monkeypatch.setattr(lab, "_schedule_exploration_session", Mock())
    monkeypatch.setattr(lab, "_build_exploration_session", AsyncMock(side_effect=ValueError("private detail")))
    submit = AsyncMock()
    monkeypatch.setattr(lab, "submit_image_job", submit)
    request = lab.ExplorationRequest(idea="menu")
    async def exercise():
        receipt = await lab.create_exploration_session(request, veyra_user_id=1, submission_id=KEY)
        failed = await lab.run_exploration_session(receipt.id)
        assert failed.status == "failed" and "private detail" not in failed.model_dump_json()
        assert (await lab.create_exploration_session(request, veyra_user_id=1, submission_id=KEY)).status == "failed"
        pending = await lab.create_exploration_session(request, veyra_user_id=2, submission_id=KEY)
        store.save(pending.model_copy(update={"status": "failed", "progress": {"message": "cancelled"}}))
        saved, admitted = await lab._prepare_admitted_session(pending)
        assert not admitted and saved.progress["message"] == "cancelled"
        submit.assert_not_awaited()
    asyncio.run(exercise())


def test_lab_review_projection_uses_only_bound_output(monkeypatch):
    from app.schemas import VisualReviewResult
    session = lab.ExplorationSession(id="lab_1", veyra_user_id=7, request=lab.ExplorationRequest(idea="menu"),
        status="completed", created_at="today", updated_at="today", variants=[
            lab.GenerationVariant(id="variant", session_id="lab_1", prompt_id="prompt", style_preset_id="M002",
                index_within_style=1, status="succeeded", created_at="today",
                asset={"job_id": "job", "output_id": "out", "url": "/v1/outputs/out/download"})])
    review = VisualReviewResult(review_status="failed", checks={"source_copy": {"score": 0, "message": "missing"}},
                                issues=[{"code": "source_copy_unverified", "severity": "high", "internal": "private"}])
    output = SimpleNamespace(id="out", visual_review=review)
    job = SimpleNamespace(id="job", session_id="ses_lab_1", idempotency_key="lab:lab_1:variant:attempt:0",
                          outputs=[output], status=lab.JobStatus.ready)
    monkeypatch.setattr(lab.repository, "list_jobs", lambda *, session_id: [job])
    monkeypatch.setattr(lab.repository, "get_session", lambda _: SimpleNamespace(veyra_user_id=7))
    def projected():
        result = asyncio.run(lab.public_exploration_session_with_bridge_status(session))
        return result["variants"][0]["asset"].get("review")
    data = projected()
    assert data["review_status"] == "failed" and data["checks"]["source_copy"]["score"] == 0
    assert "private" not in str(data) and "review" not in session.variants[0].asset
    output.id = "another"
    assert projected() is None
    output.id = "out"
    job.idempotency_key = "lab:lab_1:another:attempt:0"
    assert projected() is None
    job.idempotency_key = "lab:lab_1:variant:attempt:0"
    session.veyra_user_id = 8
    assert projected() is None
