"""Hold strong references so a GC pass cannot hide an unclosed SQLite handle."""
from dataclasses import replace
import sqlite3

import pytest

from app.repositories import sqlite_json
from app.services import generation_capacity, task_queue as queue


@pytest.fixture
def connections(tmp_path, monkeypatch):
    monkeypatch.setattr(queue, "settings", replace(queue.settings, task_queue_db_path=tmp_path / "queue.db"))
    opened = []
    connect = sqlite3.connect

    def remember(*args, **kwargs):
        db = connect(*args, **kwargs)
        opened.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", remember)
    yield opened
    for db in opened:
        db.close()


def assert_closed(opened):
    assert opened
    for db in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            db.execute("SELECT 1")


def test_empty_poll_and_direct_replay_release_connections(connections):
    for _ in range(16):
        assert queue.claim_next_task("idle") is None
    assert_closed(connections)
    submission = queue.Submission.from_request("id", 17, "image_job", {"count": 2})
    assert queue.admit_direct(submission, "original", payload={"count": 2}, token="owner") is None
    assert queue.admit_direct(submission, "duplicate").resource_id == "original"
    assert queue.lookup_submission("id", 17, submission).resource_id == "original"
    assert queue.pending_direct_ids() == ["id"]
    assert_closed(connections)


def test_failed_admission_rolls_back_and_releases_writer(connections):
    submission = queue.Submission.from_request("id", 17, "image_job", {})
    with pytest.raises(TypeError):
        queue.admit_direct(submission, "not-committed", payload={"invalid": object()})
    assert queue.lookup_submission("id", 17) is None
    assert_closed(connections)
    assert queue.admit_direct(submission, "new") is None
    assert queue.lookup_submission("id", 17).resource_id == "new"
    assert_closed(connections)


def test_commit_error_cannot_publish_a_receipt_or_keep_the_writer(connections):
    queue.initialize_task_queue()
    with pytest.raises(sqlite3.DatabaseError, match="authorized"):
        with queue._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            queue._admit(db, queue.Submission.from_request("id", 17, "image_job", {}), "abort", queued=False)
            db.set_authorizer(lambda op, name, *_: sqlite3.SQLITE_DENY
                              if op == sqlite3.SQLITE_TRANSACTION and name == "COMMIT"
                              else sqlite3.SQLITE_OK)
    assert queue.lookup_submission("id", 17) is None
    assert_closed(connections)


@pytest.mark.parametrize("target", ["queue", "capacity", "repository", "history", "favorites", "decisions"])
def test_setup_error_releases_connection(target, tmp_path, connections, monkeypatch):
    from app.services import claude_orchestrator, favorites, image_history

    monkeypatch.setattr(image_history, "settings", replace(
        image_history.settings, image_history_path=tmp_path / "history.jsonl"))
    monkeypatch.setattr(claude_orchestrator, "settings", replace(
        claude_orchestrator.settings, claude_orchestrator_cache_path=tmp_path / "cache.json"))
    connect = sqlite3.connect

    def deny_pragma(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_authorizer(lambda op, *_: sqlite3.SQLITE_DENY if op == sqlite3.SQLITE_PRAGMA else sqlite3.SQLITE_OK)
        return db

    monkeypatch.setattr(sqlite3, "connect", deny_pragma)
    with pytest.raises(sqlite3.DatabaseError, match="authorized"):
        if target == "queue":
            queue.initialize_task_queue()
        elif target == "capacity":
            with generation_capacity._database(tmp_path / "capacity.db"):
                pytest.fail("setup should fail")
        elif target == "repository":
            sqlite_json.connect(tmp_path / "records.db")
        elif target == "history":
            image_history._history_connect()
        elif target == "favorites":
            favorites._connect()
        else:
            claude_orchestrator._decision_cache_connect()
    assert_closed(connections)


def test_mapping_iteration_releases_connection_on_query_failure(tmp_path, connections):
    # An invalid bind parameter fails before a cursor can be returned.
    records = sqlite_json.SQLiteJsonMap(tmp_path / "records.db", object(), validator=str)
    with pytest.raises(sqlite3.ProgrammingError):
        next(iter(records))
    assert_closed(connections)
