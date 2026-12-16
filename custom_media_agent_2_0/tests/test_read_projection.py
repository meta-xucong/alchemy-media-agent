"""Bounded, isolated reads of synthetic queue records. No worker or provider."""
import json
import sqlite3
from dataclasses import replace
from unittest.mock import Mock

import pytest
from app import main
from app.services import task_queue as queue
from test_compact_run_view import saved_run, STAMP
from test_keyed_admission import isolated, RUN, REQUEST


def failed(f, monkeypatch):
    monkeypatch.setattr(queue, "settings", replace(queue.settings, task_queue_busy_timeout_seconds=.1))
    run_id = f.client.post(RUN+"/async", headers=f.headers, json=REQUEST).json()["run_id"]
    run = saved_run()
    run.run_id = run.generation_jobs[0].run_id = run_id
    run.generation_jobs[0].outputs[0].metadata["veyra_user_id"] = 25
    run.progress_summary["status"] = "running"
    run.status = "generating"
    with queue._connect() as db:
        db.execute("UPDATE v2_tasks SET status='failed',queued_run_json=?,updated_at=? WHERE run_id=?",
                   (run.model_dump_json(), STAMP, run_id))
    return run_id


def test_read_under_writer_never_initializes_or_writes(isolated, monkeypatch):
    f = isolated
    run_id = failed(f, monkeypatch)
    init = Mock(wraps=queue.initialize_task_queue)
    monkeypatch.setattr(queue, "initialize_task_queue", init)
    with queue._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            for view in ("full", "compact"):
                assert f.client.get(RUN+"/"+run_id+"?view="+view).status_code == 200
            assert f.client.get(f.lookup).json() == {"run_id":run_id}
        finally:
            db.rollback()
    init.assert_not_called()
    assert not f.calls


def test_terminal_progress_time_and_bounded_replay(isolated, monkeypatch):
    f = isolated
    run_id = failed(f, monkeypatch)
    for view in ("full", "compact"):
        url = RUN+"/"+run_id+"?view="+view
        a = f.client.get(url)
        b = f.client.get(url)
        assert a.json()["status"] == a.json()["progress_summary"]["status"] == "failed"
        assert a.json()["updated_at"] == STAMP and a.json() == b.json()
        for route in (RUN, RUN+"/async"):
            replay = f.client.post(route+"?view="+view, headers=f.headers, json=REQUEST)
            assert replay.status_code == 202 and replay.json() == a.json()
            assert (len(replay.content)<6000) == (view=="compact")
    headers = {**f.headers, "X-Alchemy-Access-Run-View":"compact"}
    assert len(f.client.post(RUN+"/async", headers=headers, json=REQUEST).content) < 6000
    assert len(f.client.post(RUN+"?view=full", headers=headers, json=REQUEST).content) > 170000
    assert not f.calls and not f.debits


def test_actual_busy_read_maps_to_retryable_503(isolated, monkeypatch):
    monkeypatch.setattr(main, "get_run_snapshot", Mock(side_effect=sqlite3.OperationalError("database is locked")))
    response = isolated.client.get(RUN+"/run_123")
    assert response.status_code == 503 and int(response.headers["Retry-After"]) > 0
    assert response.json()["detail"]["error_code"] in {"storage_busy","local_database_busy"}


def test_invalid_view_is_rejected_before_any_write(isolated):
    f = isolated
    for query in ("?view=bad", "?view=compact&view=full"):
        res = f.client.post(RUN+query, headers=f.headers, json=REQUEST)
        assert res.status_code == 422
        assert f.client.get(f.lookup).status_code == 404
    assert not f.calls
