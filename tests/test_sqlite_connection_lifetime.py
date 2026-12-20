"""Exercise the real SQLite stores without starting a provider or wallet."""
import asyncio
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from app.integrations.render_bridge import admin
from app.integrations.render_bridge.node_rewards import NodeRewardAccountStore
from app.integrations.render_bridge.store import PreviewStore
from app.repositories import history_index, sqlite_json
from app.services import alchemy_lab
from alchemy_creative_agent_3_0.app.generation_router.bridge_primary import BatchAdmissionGate
from render_bridge_primary.core import PrimarySettings, PrimaryTransport, pending_count


@pytest.fixture
def opened(monkeypatch):
    # Keep a reference even on exceptions. Recycling or GC must not make these tests pass.
    dbs = []
    connect = sqlite3.connect

    def track(*args, **kwargs):
        db = connect(*args, **kwargs)
        dbs.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", track)
    yield dbs
    for db in dbs:
        db.close()


def assert_closed(dbs):
    assert dbs
    for db in dbs:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            db.execute("SELECT 1")


def test_primary_transaction_and_pending_reads_release_handles(tmp_path, opened, monkeypatch):
    transport = PrimaryTransport(PrimarySettings(state_dir=tmp_path), client=object())
    with transport._db() as db:
        db.execute("INSERT INTO units VALUES ('a','digest','running','{}',NULL)")
    with pytest.raises(RuntimeError):
        with transport._db() as db:
            db.execute("DELETE FROM units")
            raise RuntimeError("interrupted")
    assert_closed(opened)
    assert pending_count(tmp_path) == 1
    assert_closed(opened)
    monkeypatch.setattr(admin, "state_root", lambda: tmp_path)
    controller = SimpleNamespace(config=SimpleNamespace(storage=tmp_path))
    PreviewStore(tmp_path)
    PreviewStore(tmp_path / "native")
    assert admin.BridgeAdminController.pending_count(controller) == 1
    assert_closed(opened)


def test_node_challenge_releases_read_and_write_handles(tmp_path, opened):
    store = NodeRewardAccountStore(tmp_path / "rewards.db")
    store.create_binding_challenge(7, challenge_digest="test")
    assert store.pending_binding_challenge(7, challenge_digest="test")["user_id"] == 7
    assert_closed(opened)


def test_lab_cancellation_releases_first_handle_if_second_database_fails(tmp_path, opened, monkeypatch):
    monkeypatch.setattr(alchemy_lab, "repository", SimpleNamespace(database_path=tmp_path / "jobs.db"))
    monkeypatch.setattr(alchemy_lab, "lab_store", SimpleNamespace(database_path=tmp_path))
    with pytest.raises(sqlite3.OperationalError):
        alchemy_lab._cancel_primary_session_checkpoint("missing")
    assert_closed(opened)


def test_v1_record_iteration_closes_on_failed_select(tmp_path, opened):
    # An invalid bind parameter fails before a cursor can be returned.
    records = sqlite_json.SQLiteJsonMap(tmp_path / "records.db", object(), validator=str)
    with pytest.raises(sqlite3.ProgrammingError):
        next(iter(records))
    assert_closed(opened)


@pytest.mark.parametrize("target", ["repository", "favorites", "primary", "rewards", "batch", "inventory", "guard"])
def test_setup_failures_release_connections(target, tmp_path, opened, monkeypatch):
    connect = sqlite3.connect

    def fail_setup(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_authorizer(lambda op, name, *_: sqlite3.SQLITE_DENY
                          if target != "favorites" or name == "temp_store" else sqlite3.SQLITE_OK)
        return db

    monkeypatch.setattr(sqlite3, "connect", fail_setup)
    settings = PrimarySettings(state_dir=tmp_path)
    with pytest.raises(sqlite3.DatabaseError, match="authorized"):
        if target == "repository":
            sqlite_json.connect(tmp_path / "records.db")
        elif target == "favorites":
            history_index.read_history_page(SimpleNamespace(root=tmp_path), surface="v1", favorite=True)
        elif target == "primary":
            with PrimaryTransport(settings, client=object())._db():
                pytest.fail("setup should fail")
        elif target == "rewards":
            NodeRewardAccountStore(tmp_path / "rewards.db").list_all_bindings()
        elif target == "batch":
            asyncio.run(BatchAdmissionGate(settings, 7, "batch").__aenter__())
        else:
            from scripts import pr28_import_marker_inventory, vps_cutover_guard

            path = tmp_path / "snapshot.db"
            path.touch()
            reader = (pr28_import_marker_inventory._readonly_connect
                      if target == "inventory" else vps_cutover_guard._readonly)
            reader(path)
    assert_closed(opened)


def test_v3_batch_exit_releases_lock_even_when_commit_fails(tmp_path, opened):
    settings = PrimarySettings(state_dir=tmp_path)

    async def exercise():
        with pytest.raises(sqlite3.DatabaseError):
            async with BatchAdmissionGate(settings, 7, "batch") as gate:
                gate.cancel()
                gate.db.set_authorizer(lambda op, name, *_: sqlite3.SQLITE_DENY
                                       if op == sqlite3.SQLITE_TRANSACTION and name == "COMMIT"
                                       else sqlite3.SQLITE_OK)
        assert_closed(opened)
        async with BatchAdmissionGate(settings, 7, "batch") as gate:
            assert not gate.canceled
            gate.cancel()
        async with BatchAdmissionGate(settings, 7, "batch") as gate:
            assert gate.canceled

    asyncio.run(exercise())
    assert_closed(opened)


def test_v3_cancel_twice_while_acquiring_releases_the_late_writer(tmp_path, opened, monkeypatch):
    entered, resume = threading.Event(), threading.Event()
    connect = sqlite3.connect

    def slow_connect(*args, **kwargs):
        db = connect(*args, **kwargs)
        entered.set()
        assert resume.wait(timeout=10)
        return db

    monkeypatch.setattr(sqlite3, "connect", slow_connect)

    async def exercise():
        gate = BatchAdmissionGate(PrimarySettings(state_dir=tmp_path), 7, "batch")
        task = asyncio.create_task(gate.__aenter__())
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            for _ in range(2):
                task.cancel()
                await asyncio.sleep(0)
        finally:
            resume.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=5)

    asyncio.run(exercise())
    assert_closed(opened)
