import asyncio
from threading import BoundedSemaphore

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
        ready = asyncio.Event()
        arrivals = 0

        async def build(body, *, veyra_user_id, session_id):
            nonlocal arrivals
            arrivals += 1
            if arrivals == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), timeout=5)
            return lab.ExplorationSession(id=session_id, veyra_user_id=veyra_user_id, request=body,
                status="queued", created_at="2026-11-01T00:00:00Z", updated_at="2026-11-01T00:00:00Z")

        monkeypatch.setattr(lab, "_build_exploration_session", build)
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
