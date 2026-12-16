"""Exercise the public API-key middleware against isolated, contended SQLite."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import sqlite3
import threading
import time

import httpx
import pytest

from test_api_access_keys import headers, native


ACCESS = "/api/access"
POLL = ACCESS + "/capabilities"
PROJECTS = "/api/v3/creative-agent/projects"
CATALOG = "/api/v3/creative-agent/workbench-projects"


@pytest.fixture(autouse=True)
def project_reads(native, monkeypatch):
    # The workbench catalog uses the summary handler directly without gallery headers.
    def projects(limit, owner, cursor, view, **kwargs):
        native.calls.append(owner)
        return {"projects": []}

    monkeypatch.setattr(native.main.v3_route_handlers, "get_projects", projects)


def client(native):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=native.main.app), base_url="https://ui.test")


def watch_database(store, monkeypatch, callback):
    original = store._db

    @contextmanager
    def traced():
        with original() as db:
            db.set_trace_callback(callback)
            yield db

    monkeypatch.setattr(store, "_db", traced)


def test_same_loop_timer_and_session_read_progress_under_usage_lock(native, monkeypatch):
    keys = [native.store.create(101, str(i)) for i in range(3)]
    started = threading.Event()
    unlocked = threading.Event()
    timing = {}

    def trace(sql):
        if not started.is_set() and sql.startswith(("UPDATE access_keys", "BEGIN IMMEDIATE")):
            timing["start"] = time.perf_counter()
            started.set()

    watch_database(native.store, monkeypatch, trace)

    def hold_writer(locked):
        with closing(sqlite3.connect(native.store.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            locked.set()
            assert started.wait(5)
            time.sleep(0.240)
            db.rollback()
            unlocked.set()

    async def exercise():
        async with client(native) as http:
            first = asyncio.create_task(http.get(POLL, headers=headers(keys[0]["secret"])))
            assert await asyncio.to_thread(started.wait, 5)
            others = [asyncio.create_task(http.get(POLL, headers=headers(key["secret"])))
                      for key in keys for _ in range(4)]
            # Windows asyncio can wake up a whole clock tick early.
            while (remaining := timing["start"] + 0.015 - time.perf_counter()) > 0:
                await asyncio.sleep(remaining)
            timing["tick"] = time.perf_counter() - timing["start"]
            session = await http.get(ACCESS + "/me", headers=headers())
            timing["session"] = time.perf_counter() - timing["start"]
            listing = await http.get(ACCESS + "/keys", headers=headers())
            assert listing.status_code == 200
            live = not unlocked.is_set()
            responses = await asyncio.gather(first, *others)
            assert session.status_code == 200 and all(r.status_code == 200 for r in responses)
            return live

    locked = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = pool.submit(hold_writer, locked)
        assert locked.wait(5)
        live = asyncio.run(exercise())
        writer.result(timeout=5)
    print(f"240 ms lock, 15 ms timer {timing['tick']*1000:.1f} ms, session {timing['session']*1000:.1f} ms")
    assert live, "The unrelated session should finish before the writer releases the database"
    rows = native.store.list(owner_id=101)
    assert rows["summary"]["requests"] == 13
    assert {r["name"]: r["request_count"] for r in rows["items"]} == {"0": 5, "1": 4, "2": 4}


@pytest.mark.parametrize("change", ["revoke", "expiry", "lease_expiry", "ticket_expiry"])
def test_final_check_uses_state_and_time_after_acquiring_writer(native, monkeypatch, change):
    key = native.store.create(101, "wait", expires_in_days=30)
    key_id = key["key"]["id"]
    token, route = key["secret"], PROJECTS
    if change in {"lease_expiry", "ticket_expiry"}:
        ticket = native.store.issue_workbench_ticket(key_id)
        if change == "lease_expiry":
            token, _ = native.store.exchange_workbench_ticket(ticket)
            route = CATALOG
    writing = threading.Event()

    def trace(sql):
        if sql.startswith(("UPDATE access_keys", "BEGIN IMMEDIATE")):
            writing.set()

    watch_database(native.store, monkeypatch, trace)
    with closing(sqlite3.connect(native.store.path)) as db, ThreadPoolExecutor(max_workers=1) as pool:
        db.execute("BEGIN IMMEDIATE")
        if change == "ticket_expiry":
            pending = pool.submit(native.client.post, ACCESS + "/workbench/exchange", json={"ticket": ticket})
        else:
            pending = pool.submit(native.client.get, route, headers=headers(token))
        assert writing.wait(5)
        if change == "revoke":
            db.execute("UPDATE access_keys SET revoked_at=? WHERE id=?", (native.clock[0], key_id))
        else:
            native.clock[0] += {"lease_expiry": 1800, "ticket_expiry": 120, "expiry": 30 * 86400}[change]
        db.commit()
        result = pending.result(timeout=5)
    assert result.status_code == 401 and not native.calls
    expected = "workbench_access_invalid" if change == "lease_expiry" else "api_key_invalid"
    assert result.json()["detail"]["code"] == expected
    row = native.store.list(owner_id=101)["items"][0]
    assert row["request_count"] == 0 and row["last_used_at"] is None


def test_session_admin_key_and_workbench_storage_never_runs_on_loop(native, monkeypatch):
    events = []

    def trace(sql):
        events.append(threading.get_ident())

    watch_database(native.store, monkeypatch, trace)

    async def exercise():
        async with client(native) as http:
            admin = headers("session-admin", write=True)
            actor = headers(write=True)
            for who, prefix in [(actor, ACCESS), (admin, ACCESS + "/admin")]:
                created = await http.post(ACCESS + "/keys", headers=actor, json={"name": "test"})
                key = created.json()
                item = ACCESS + "/keys/" + key["key"]["id"]
                assert (await http.put(item + "/v2-response-mode", headers=actor, json={"mode": "full"})).is_success
                opened = await http.post(ACCESS + "/workbench/open", headers=headers(key["secret"]))
                ticket = opened.json()["open_path"].partition("#ticket=")[2]
                grant = await http.post(ACCESS + "/workbench/exchange", json={"ticket": ticket})
                lease = headers(grant.json()["access"])
                assert (await http.get(CATALOG, headers=lease)).is_success
                assert (await http.get(prefix + "/keys", headers=who)).is_success
                revoke = prefix + "/keys/" + key["key"]["id"] + "/revoke"
                assert (await http.post(revoke, headers=who)).is_success
                assert (await http.get(CATALOG, headers=lease)).status_code == 401
        assert events and threading.get_ident() not in events

    asyncio.run(exercise())


def test_revocation_overtakes_queued_usage_and_only_disables_the_target(native, monkeypatch):
    a = native.store.create(101, "first")
    b = native.store.create(202, "second")
    ready = threading.Event()
    release = threading.Event()
    record = native.store.record_use

    def pause_usage(key_id, **kwargs):
        if key_id == a["key"]["id"] and not ready.is_set():
            ready.set()
            release.wait(3)
        return record(key_id, **kwargs)

    monkeypatch.setattr(native.store, "record_use", pause_usage)

    async def exercise():
        async with client(native) as http:
            calls = [asyncio.create_task(http.get(PROJECTS, headers=headers(a["secret"]))) for _ in range(6)]
            try:
                assert await asyncio.to_thread(ready.wait, 2)
                other = [asyncio.create_task(http.get(POLL, headers=headers(b["secret"]))) for _ in range(8)]
                path = ACCESS + "/keys/" + a["key"]["id"] + "/revoke"
                result = await asyncio.wait_for(http.post(path, headers=headers(write=True)), 2)
                assert result.status_code == 200
                denied = await asyncio.wait_for(http.get(PROJECTS, headers=headers(a["secret"])), 2)
                assert denied.status_code == 401
            finally:
                release.set()
            assert all(r.status_code == 401 for r in await asyncio.gather(*calls))
            assert all(r.status_code == 200 for r in await asyncio.gather(*other))

    asyncio.run(exercise())
    assert native.calls == []
    assert native.store.list(owner_id=101)["summary"]["requests"] == 0
    assert native.store.list(owner_id=202)["summary"]["requests"] == 8


def test_failed_final_write_does_not_authorize_or_expose_store_errors(native, monkeypatch):
    key = native.store.create(101, "failing")

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("private-database-path")

    monkeypatch.setattr(native.store, "record_use", broken)
    result = native.client.get(PROJECTS, headers=headers(key["secret"]))
    assert result.status_code == 503 and result.json()["detail"]["code"] == "key_service_unavailable"
    assert "private-database-path" not in result.text and not native.calls
    assert native.store.list(owner_id=101)["summary"]["requests"] == 0


def test_workbench_ticket_cannot_be_issued_if_parent_was_revoked_after_auth(native, monkeypatch):
    key = native.store.create(101, "workbench")
    issue = native.store.issue_workbench_ticket

    def revoke_before_issue(key_id):
        native.store.revoke(key_id, owner_id=101, actor_id=101)
        return issue(key_id)

    monkeypatch.setattr(native.store, "issue_workbench_ticket", revoke_before_issue)
    result = native.client.post(ACCESS + "/workbench/open", headers=headers(key["secret"]))
    assert result.status_code == 401 and "open_path" not in result.json()
    # An authenticated request still counts when the downstream operation fails.
    assert native.store.list(owner_id=101)["summary"]["requests"] == 1
    assert native.client.get(POLL, headers=headers(key["secret"])).status_code == 401
    assert native.store.list(owner_id=101)["summary"]["requests"] == 1


def test_waiting_poll_expires_without_starting_a_late_write(native, monkeypatch):
    import app.api_access as access

    key = native.store.create(101, "blocked")
    auth = headers(key["secret"])
    record = native.store.record_use
    acquired = threading.Event()
    release = threading.Event()
    writes = []

    def slow_write(key_id, **kwargs):
        writes.append(key_id)
        acquired.set()
        assert release.wait(3)
        return record(key_id, **kwargs)

    monkeypatch.setattr(native.store, "record_use", slow_write)
    monkeypatch.setattr(access, "KEY_DB_WAIT_SECONDS", 0.15)

    async def exercise():
        async with client(native) as http:
            first = asyncio.create_task(http.get(POLL, headers=auth))
            try:
                assert await asyncio.to_thread(acquired.wait, 2)
                blocked = await asyncio.wait_for(http.get(PROJECTS, headers=auth), 1.5)
                assert blocked.status_code == 503
                assert blocked.json()["detail"]["code"] == "key_service_unavailable"
            finally:
                release.set()
                assert (await first).status_code == 200
            assert not native.calls and writes == [key["key"]["id"]]
            assert (await http.get(POLL, headers=auth)).status_code == 200

    asyncio.run(exercise())
    assert native.store.list(owner_id=101)["summary"]["requests"] == 2
