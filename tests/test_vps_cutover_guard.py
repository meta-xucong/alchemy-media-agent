from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys

import pytest


_PATH = Path(__file__).parents[1] / "scripts" / "vps_cutover_guard.py"
_SPEC = importlib.util.spec_from_file_location("vps_cutover_guard", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)


def _databases(tmp_path: Path, *, v1_status: str = "ready", v2_status: str = "completed"):
    v1 = tmp_path / "v1" / "repository.sqlite3"
    v1.parent.mkdir()
    connection = sqlite3.connect(v1)
    try:
        connection.execute("CREATE TABLE v1_records(namespace TEXT, record_key TEXT, payload TEXT)")
        connection.execute("INSERT INTO v1_records VALUES('jobs','j1',?)", (json.dumps({"status": v1_status}),))
        connection.execute("INSERT INTO v1_records VALUES('lab_sessions','s-terminal',?)", (json.dumps({"status": "completed"}),))
        connection.commit()
    finally:
        connection.close()
    v2 = tmp_path / "v2" / "task_queue.sqlite3"
    v2.parent.mkdir()
    connection = sqlite3.connect(v2)
    try:
        connection.execute("CREATE TABLE v2_tasks(status TEXT)")
        connection.execute("CREATE TABLE resource_leases(namespace TEXT, lease_until REAL)")
        connection.execute("INSERT INTO v2_tasks VALUES(?)", (v2_status,))
        connection.commit()
    finally:
        connection.close()
    projects = tmp_path / "v1" / "v3_projects"
    projects.mkdir()
    (tmp_path / "v1" / "v3_jobs").mkdir()
    return v1, v2, projects


def test_inspect_active_work_reports_idle_without_mutating(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    before = {path: path.read_bytes() for path in (v1, v2)}

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "idle"
    assert result["active_work_items"] == 0
    assert {path: path.read_bytes() for path in (v1, v2)} == before


@pytest.mark.skipif(sys.platform != "linux", reason="production file change times and private cache")
def test_fenced_terminal_scan_reuses_only_verified_files(tmp_path, monkeypatch):
    v1, v2, projects = _databases(tmp_path)
    jobs = projects.parent / "v3_jobs"
    private = tmp_path / "release"
    private.mkdir(mode=0o700)
    inactive = jobs / "job_old.json"
    inactive.write_text('{"status":"generated","text":"not-in-cache"}', encoding="utf-8")
    plan = jobs / "job_plan.json"
    plan.write_text('{"status":"planned","request":{},"created_at":"2023-01-01T00:00:00Z"}', encoding="utf-8")
    reads = []
    read = Path.read_text

    def track(self, *args, **kwargs):
        if self.parent == jobs and self.name.startswith("job_"):
            reads.append(self.name)
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track)

    def inspect(**kwargs):
        reads.clear()
        return _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private,
                                           v3_container_started_at="2026-01-01T00:00:00Z", **kwargs)

    assert inspect()["status"] == "idle"
    assert set(reads) == {inactive.name, plan.name}
    assert inspect()["status"] == "idle"
    assert reads == [plan.name]
    assert not any(p.name.startswith(".") for p in jobs.iterdir())
    assert inspect(seed_v3_recovery=True)["status"] == "idle"
    assert reads == [plan.name]
    assert set(jobs.iterdir()) - {inactive, plan}
    for p in (set(jobs.iterdir()) - {inactive, plan}) | set(private.iterdir()):
        assert b"not-in-cache" not in p.read_bytes()
        assert p.stat().st_mode & 0o077 == 0
    # No trust transfer in the opposite direction or across releases.
    for p in private.iterdir():
        p.write_bytes(b"corrupt")
    assert inspect()["status"] == "idle"
    assert inactive.name in reads
    new = jobs / "job_new.json"
    new.write_text('{"status":"finalizing"}', encoding="utf-8")
    assert inspect()["counts"]["v3_active_jobs"] == 1
    new.unlink()
    old = inactive.stat()
    replacement = jobs / "tmp"
    replacement.write_bytes(inactive.read_bytes().replace(b"generated", b"submitted"))
    os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
    replacement.replace(inactive)
    assert inspect()["status"] == "blocked"
    inactive.write_text("{", encoding="utf-8")
    with pytest.raises(_MODULE.CutoverBlocked, match="v3_state_unreadable"):
        inspect()


def test_release_busy_short_circuit_cannot_publish_or_hide_unreadable_state(tmp_path):
    v1, v2, projects = _databases(tmp_path, v2_status="running")
    private = tmp_path / "release"
    private.mkdir(mode=0o700)
    jobs = projects.parent / "v3_jobs"
    (jobs / "job_broken.json").write_text("{")
    with pytest.raises(_MODULE.CutoverBlocked, match="v2_queued_or_running_tasks"):
        _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private,
                                    stop_if_busy=True, seed_v3_recovery=True)
    with pytest.raises(_MODULE.CutoverBlocked, match="v3_state_unreadable"):
        _MODULE.inspect_active_work(v1, v2, projects)
    assert not list(private.iterdir()) and not list(jobs.glob(".*"))


def test_terminal_job_does_not_mask_a_new_planning_operation_or_lease(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    private = tmp_path / "release"
    private.mkdir(mode=0o700)
    job = projects.parent / "v3_jobs" / "job_existing.json"
    job.write_text('{"status":"selected"}', encoding="utf-8")

    def inspect():
        return _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private)

    assert inspect()["status"] == "idle"
    job.write_text(json.dumps({"status": "selected", "metadata": {
        "doc277_planning_current_operation": {"state": "planning"}}}), encoding="utf-8")
    assert inspect()["status"] == inspect()["status"] == "blocked"
    job.write_text('{"status":"selected"}', encoding="utf-8")
    assert inspect()["status"] == "idle"
    with sqlite3.connect(v2) as db:
        db.execute("INSERT INTO resource_leases VALUES('generation', 9999999999)")
    assert inspect()["status"] == "blocked"


@pytest.mark.skipif(sys.platform != "linux", reason="release CLI uses a Linux helper")
@pytest.mark.parametrize("allow_pair", [True, False])
def test_release_scan_same_authority_under_concurrency_or_memory_pressure(tmp_path, monkeypatch, allow_pair):
    v1, v2, projects = _databases(tmp_path)
    jobs = projects.parent / "v3_jobs"
    private = tmp_path / "scan"
    private.mkdir(mode=0o700)
    for i in range(6):
        (jobs / f"job_{i}.json").write_text(json.dumps({"status": "generated", "pad": "x" * i}))
    monkeypatch.setattr(_MODULE, "_scan_pair_budget", lambda: 1024 if allow_pair else 0)
    options = dict(v3_container_started_at="2026-01-01T00:00:00Z")

    def full():
        return _MODULE.inspect_active_work(v1, v2, projects, **options)

    def scan(**kwargs):
        return _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private,
                                           parallel_v3_scan=True, **options, **kwargs)

    first = scan()
    assert first["counts"] == full()["counts"]
    assert first["v3_scan"]["parallel_pairs"] == (3 if allow_pair else 0)
    assert scan()["v3_scan"]["reused"] == 6
    (jobs / "job_1.json").write_text('{"status":"planned","request":{},"created_at":"2021-01-01T00:00:00Z"}')
    (jobs / "job_2.json").write_text('{"status":"submitted"}')
    (jobs / "job_3.json").write_text('{"status":"generated","metadata":{"doc277_planning_current_operation":{"state":"planning"}}}')
    (jobs / "job_4.json").write_text('{"status":"planned","request":{"metadata":{"project_id":"p"}},"created_at":"2021-01-01T00:00:00Z"}')
    changed = scan(seed_v3_recovery=True)
    assert changed["counts"] == full()["counts"]
    assert changed["active_work_items"] == 3 and not changed["v3_scan"]["startup_seeded"]
    assert changed["counts"]["v3_preserved_planned_jobs"] == 1
    assert changed["v3_scan"]["reused"] == 2
    assert not list(jobs.glob(".*"))
    for path in jobs.glob("job_*.json"):
        path.write_text('{"status":"generated"}')
    (jobs / "job_4.json").write_text('{"status":"?"}')
    with pytest.raises(_MODULE.CutoverBlocked, match="v3_job_state_unknown"):
        scan()
    (jobs / "job_4.json").write_text('{')
    with pytest.raises(_MODULE.CutoverBlocked, match="v3_state_unreadable"):
        scan()


@pytest.mark.skipif(sys.platform != "linux", reason="release CLI uses a Linux helper")
def test_release_helper_failure_or_arrival_cannot_seed(tmp_path, monkeypatch):
    v1, v2, projects = _databases(tmp_path)
    jobs = projects.parent / "v3_jobs"
    private = tmp_path / "scan"
    private.mkdir(mode=0o700)
    for i in range(4):
        (jobs / f"job_{i}.json").write_text('{"status":"generated"}')
    monkeypatch.setattr(_MODULE, "_scan_pair_budget", lambda: 1024)
    parent = os.getpid()
    read = Path.read_text
    for failure in ("crash", "arrival"):
        def replace(path, *args, **kwargs):
            if path.parent == jobs and os.getpid() != parent:
                if failure == "crash":
                    os._exit(9)
                (jobs / "job_new.json").write_text('{"status":"planning"}')
            return read(path, *args, **kwargs)
        monkeypatch.setattr(Path, "read_text", replace)
        expected = "helper_failed" if failure == "crash" else "catalog_changed"
        with pytest.raises(_MODULE.CutoverBlocked, match=expected):
            _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private, parallel_v3_scan=True,
                                        seed_v3_recovery=True)
        assert not list(private.iterdir()) and not list(jobs.glob(".*"))


@pytest.mark.skipif(sys.platform != "linux", reason="production release scratch permissions")
def test_scan_refuses_changed_inventory_and_untrusted_workspaces(tmp_path, monkeypatch):
    v1, v2, projects = _databases(tmp_path)
    jobs = projects.parent / "v3_jobs"
    private = tmp_path / "release"
    private.mkdir()
    private.chmod(0o755)
    job = jobs / "job_done.json"
    job.write_text('{"status":"generated"}', encoding="utf-8")

    def inspect():
        return _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=private, seed_v3_recovery=True)

    with pytest.raises(_MODULE.CutoverBlocked, match="not_private"):
        inspect()
    jobs.chmod(0o700)
    with pytest.raises(_MODULE.CutoverBlocked, match="not_private"):
        _MODULE.inspect_active_work(v1, v2, projects, v3_scan_dir=jobs)
    private.chmod(0o700)
    original = _MODULE._TerminalScan.finish

    def arrived(self, **kwargs):
        (jobs / "job_arrived.json").write_text('{"status":"generating"}', encoding="utf-8")
        return original(self, **kwargs)

    monkeypatch.setattr(_MODULE._TerminalScan, "finish", arrived)
    with pytest.raises(_MODULE.CutoverBlocked, match="catalog_changed"):
        inspect()
    assert not list(private.iterdir())
    assert not list(jobs.glob(".*"))
    monkeypatch.setattr(_MODULE._TerminalScan, "finish", original)
    assert inspect()["status"] == "blocked"
    assert not list(jobs.glob(".*"))


@pytest.mark.parametrize("v1_status,v2_status", [("generating", "completed"), ("ready", "queued"), ("ready", "running")])
def test_inspect_active_work_blocks_durable_work(tmp_path, v1_status, v2_status):
    v1, v2, projects = _databases(tmp_path, v1_status=v1_status, v2_status=v2_status)
    assert _MODULE.inspect_active_work(v1, v2, projects)["status"] == "blocked"


def test_inspect_active_work_fails_closed_on_unknown_job_status(tmp_path):
    v1, v2, projects = _databases(tmp_path, v1_status="mystery")
    with pytest.raises(_MODULE.CutoverBlocked, match="unknown"):
        _MODULE.inspect_active_work(v1, v2, projects)


@pytest.mark.parametrize("status", ["queued", "running"])
def test_inspect_active_work_blocks_queued_or_running_lab_sessions(tmp_path, status):
    v1, v2, projects = _databases(tmp_path)
    with sqlite3.connect(v1) as connection:
        connection.execute(
            "INSERT INTO v1_records VALUES('lab_sessions','s-active',?)",
            (json.dumps({"status": status}),),
        )

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "blocked"
    assert result["counts"]["lab_active_sessions"] == 1


@pytest.mark.parametrize("payload", ["{", json.dumps({"status": "unknown"}), json.dumps({})])
def test_inspect_active_work_fails_closed_on_malformed_or_unknown_lab_state(tmp_path, payload):
    v1, v2, projects = _databases(tmp_path)
    with sqlite3.connect(v1) as connection:
        connection.execute("INSERT INTO v1_records VALUES('lab_sessions','s-bad',?)", (payload,))

    with pytest.raises(_MODULE.CutoverBlocked, match="lab_session"):
        _MODULE.inspect_active_work(v1, v2, projects)


@pytest.mark.parametrize("status", ["queued", "generating", "finalizing"])
def test_inspect_active_work_blocks_v3_jobs_in_nonterminal_states(tmp_path, status):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    (jobs / "job_1.json").write_text(json.dumps({"status": status}), encoding="utf-8")

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1


def _write_v3_job(
    jobs: Path, *, status: str, created_at: str | None, metadata=None,
    project_id=None, legacy_top_level_project_id=None,
):
    request_metadata = dict(metadata or {})
    if project_id is not None:
        request_metadata["project_id"] = project_id
    payload = {
        "status": status,
        "request": {"metadata": request_metadata},
    }
    if created_at is not None:
        payload["created_at"] = created_at
    if legacy_top_level_project_id is not None:
        payload["project_id"] = legacy_top_level_project_id
    path = jobs / "job_planned.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_inspect_active_work_preserves_plans_predating_v3_container(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    job = _write_v3_job(jobs, status="planned", created_at="2026-09-29T23:13:35.881162+00:00")
    before = job.read_bytes()

    result = _MODULE.inspect_active_work(
        v1, v2, projects, v3_container_started_at="2026-10-10T22:24:17.777457791Z"
    )

    assert result["status"] == "idle"
    assert result["active_work_items"] == 0
    assert result["counts"]["v3_active_jobs"] == 0
    assert result["counts"]["v3_preserved_planned_jobs"] == 1
    assert job.read_bytes() == before


def test_inspect_active_work_blocks_plan_created_during_v3_container_lifetime(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    _write_v3_job(jobs, status="planned", created_at="2026-10-10T22:24:17.777457791Z")

    result = _MODULE.inspect_active_work(
        v1, v2, projects, v3_container_started_at="2026-10-10T22:24:17.777457791Z"
    )

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1
    assert result["counts"]["v3_preserved_planned_jobs"] == 0


def test_inspect_active_work_blocks_old_plan_with_background_attempt_marker(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    _write_v3_job(
        jobs,
        status="planned",
        created_at="2026-09-29T23:13:35.881162+00:00",
        metadata={"background_generation_attempt_id": "attempt-1"},
    )

    result = _MODULE.inspect_active_work(
        v1, v2, projects, v3_container_started_at="2026-10-10T22:24:17.777457791Z"
    )

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1


@pytest.mark.parametrize(
    "project_scope_kwargs",
    [
        {"project_id": "project_1"},
        {"legacy_top_level_project_id": "project_1"},
    ],
    ids=["persisted-request-metadata", "legacy-top-level"],
)
def test_inspect_active_work_keeps_old_project_plan_blocking_for_executor_queue_safety(
    tmp_path, project_scope_kwargs
):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    _write_v3_job(
        jobs,
        status="planned",
        created_at="2026-09-29T23:13:35.881162+00:00",
        **project_scope_kwargs,
    )

    result = _MODULE.inspect_active_work(
        v1, v2, projects, v3_container_started_at="2026-10-10T22:24:17.777457791Z"
    )

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1
    assert result["counts"]["v3_preserved_planned_jobs"] == 0


@pytest.mark.parametrize(
    "created_at,container_started_at",
    [
        (None, "2026-10-10T22:24:17.777457791Z"),
        ("invalid", "2026-10-10T22:24:17.777457791Z"),
        ("2026-09-29T23:13:35.881162+00:00", "invalid"),
    ],
)
def test_inspect_active_work_fails_closed_on_unreadable_planned_job_times(
    tmp_path, created_at, container_started_at
):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    _write_v3_job(jobs, status="planned", created_at=created_at)

    with pytest.raises(_MODULE.CutoverBlocked, match="time_unreadable"):
        _MODULE.inspect_active_work(
            v1, v2, projects, v3_container_started_at=container_started_at
        )


def test_inspect_active_work_keeps_planned_jobs_blocking_without_container_start_evidence(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    _write_v3_job(jobs, status="planned", created_at="2026-09-29T23:13:35.881162+00:00")

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1


def test_inspect_active_work_fails_closed_on_malformed_planned_job_request_metadata(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    payload = {"status": "planned", "created_at": "2026-09-29T23:13:35.881162+00:00", "request": {"metadata": []}}
    (jobs / "job_planned.json").write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_job_request_state_unreadable"):
        _MODULE.inspect_active_work(
            v1, v2, projects, v3_container_started_at="2026-10-10T22:24:17.777457791Z"
        )


def test_inspect_active_work_fails_closed_on_unknown_v3_job_and_planning_states(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    jobs = tmp_path / "v1" / "v3_jobs"
    job = jobs / "job_1.json"
    job.write_text(json.dumps({"status": "unrecognized"}), encoding="utf-8")
    with pytest.raises(_MODULE.CutoverBlocked, match="unknown"):
        _MODULE.inspect_active_work(v1, v2, projects)

    job.unlink()
    project = projects / "project_1" / "project.json"
    project.parent.mkdir()
    project.write_text(json.dumps({"metadata": {"doc277_planning_current_operation": {"state": "mystery"}}}), encoding="utf-8")
    with pytest.raises(_MODULE.CutoverBlocked, match="planning_state_unknown"):
        _MODULE.inspect_active_work(v1, v2, projects)


def test_inspect_active_work_blocks_pending_v3_planning_operation(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    project = projects / "project_1" / "project.json"
    project.parent.mkdir()
    project.write_text(json.dumps({"metadata": {"doc277_planning_current_operation": {"state": "planning"}}}), encoding="utf-8")

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "blocked"
    assert result["counts"]["v3_planning_operations"] == 1


def test_inspect_active_work_ignores_project_timeline_json_arrays(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    project_dir = projects / "project_1"
    project_dir.mkdir()
    (project_dir / "project.json").write_text(json.dumps({"metadata": {}}), encoding="utf-8")
    (project_dir / "timeline.json").write_text(json.dumps([]), encoding="utf-8")
    (project_dir / "timeline.before.json").write_text(json.dumps([]), encoding="utf-8")

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "idle"
    assert result["counts"]["v3_planning_operations"] == 0


def test_inspect_active_work_fails_closed_on_unreadable_authoritative_v3_project(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    project = projects / "project_1" / "project.json"
    project.parent.mkdir()
    project.write_text("{", encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_state_unreadable"):
        _MODULE.inspect_active_work(v1, v2, projects)


def test_inspect_active_work_does_not_skip_real_project_jobs_beside_timeline(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    project_dir = projects / "project_1"
    project_dir.mkdir()
    (project_dir / "project.json").write_text(json.dumps({"metadata": {}}), encoding="utf-8")
    (project_dir / "timeline.json").write_text(json.dumps([{}]), encoding="utf-8")
    job_dir = tmp_path / "v1" / "v3_jobs"
    (job_dir / "job_1.json").write_text(json.dumps({"status": "generating"}), encoding="utf-8")

    result = _MODULE.inspect_active_work(v1, v2, projects)

    assert result["status"] == "blocked"
    assert result["counts"]["v3_active_jobs"] == 1


def _v3_container_inspect(tmp_path, *, env=None, workdir="/app", storage_mount=None, nested_mounts=()):
    media_root = tmp_path / "media_storage"
    media_root.mkdir(exist_ok=True)
    mounts = [{
        "Destination": "/app/.media_storage",
        "Source": str(storage_mount or media_root),
        "RW": True,
    }]
    mounts.extend(nested_mounts)
    environment = [f"{key}={value}" for key, value in (env or {}).items()]
    return [{
        "Config": {"Env": environment, "WorkingDir": workdir},
        "Mounts": mounts,
    }], media_root


def test_v3_storage_root_verifier_accepts_actual_default_container_layout(tmp_path):
    inspect, media_root = _v3_container_inspect(
        tmp_path, env={"MEDIA_STORAGE_ROOT": ".media_storage"}
    )

    result = _MODULE.verify_v3_storage_roots(inspect, media_root)

    assert result["status"] == "verified"
    assert result["v3_projects_root"] == "/app/.media_storage/v3_projects"
    assert result["v3_jobs_root"] == "/app/.media_storage/v3_jobs"


def test_v3_storage_root_verifier_accepts_equivalent_explicit_overrides(tmp_path):
    inspect, media_root = _v3_container_inspect(
        tmp_path,
        env={
            "ALCHEMY_V3_PROJECT_DIR": ".media_storage/v3_projects",
            "ALCHEMY_V3_JOB_DIR": ".media_storage",
        },
    )

    result = _MODULE.verify_v3_storage_roots(inspect, media_root)

    assert result["status"] == "verified"


def test_v3_storage_root_verifier_accepts_canonical_bootstrap_env_path(tmp_path):
    inspect, media_root = _v3_container_inspect(tmp_path)
    env_file = tmp_path / "bootstrap.env"
    env_file.write_text("MEDIA_STORAGE_ROOT=.media_storage\n", encoding="utf-8")

    result = _MODULE.verify_v3_storage_roots(inspect, media_root, env_file)

    assert result["status"] == "verified"


@pytest.mark.parametrize(
    "pointer",
    [
        "MEDIA_AGENT_RUNTIME_ENV_FILE",
        "ALCHEMY_MEDIA_AGENT_ENV_FILE",
        "ALCHEMY_MEDIA_RUNTIME_ENV_FILE",
    ],
)
def test_v3_storage_root_verifier_fails_closed_on_runtime_env_file_pointer(tmp_path, pointer):
    inspect, media_root = _v3_container_inspect(tmp_path)
    env_file = tmp_path / "bootstrap.env"
    env_file.write_text(f"{pointer}=/etc/alchemy/runtime.env\n", encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_runtime_env_file_unsupported"):
        _MODULE.verify_v3_storage_roots(inspect, media_root, env_file)


@pytest.mark.parametrize(
    "pointer",
    [
        "MEDIA_AGENT_RUNTIME_ENV_FILE",
        "ALCHEMY_MEDIA_AGENT_ENV_FILE",
        "ALCHEMY_MEDIA_RUNTIME_ENV_FILE",
    ],
)
def test_v3_storage_root_verifier_fails_closed_on_container_runtime_env_file_pointer(tmp_path, pointer):
    inspect, media_root = _v3_container_inspect(
        tmp_path, env={pointer: "/etc/alchemy/runtime.env"}
    )

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_runtime_env_file_unsupported"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_fails_closed_on_bootstrap_env_path_override(tmp_path):
    inspect, media_root = _v3_container_inspect(tmp_path)
    env_file = tmp_path / "bootstrap.env"
    env_file.write_text("ALCHEMY_V3_PROJECT_DIR=/srv/v3/projects\n", encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_root_mismatch"):
        _MODULE.verify_v3_storage_roots(inspect, media_root, env_file)


def test_v3_storage_root_verifier_does_not_hide_bootstrap_path_override_behind_container_env(tmp_path):
    inspect, media_root = _v3_container_inspect(
        tmp_path, env={"MEDIA_STORAGE_ROOT": ".media_storage"}
    )
    env_file = tmp_path / "bootstrap.env"
    env_file.write_text("MEDIA_STORAGE_ROOT=/srv/media\n", encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_root_mismatch"):
        _MODULE.verify_v3_storage_roots(inspect, media_root, env_file)


def test_v3_storage_root_verifier_fails_closed_on_duplicate_bootstrap_path(tmp_path):
    inspect, media_root = _v3_container_inspect(tmp_path)
    env_file = tmp_path / "bootstrap.env"
    env_file.write_text("MEDIA_STORAGE_ROOT=.media_storage\nMEDIA_STORAGE_ROOT=/srv/media\n", encoding="utf-8")

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_environment_ambiguous"):
        _MODULE.verify_v3_storage_roots(inspect, media_root, env_file)


@pytest.mark.parametrize("env", [
    {"ALCHEMY_V3_PROJECT_DIR": "/srv/v3/projects"},
    {"ALCHEMY_V3_JOB_DIR": "/srv/v3/jobs"},
    {"MEDIA_STORAGE_ROOT": "/srv/media"},
])
def test_v3_storage_root_verifier_fails_closed_on_runtime_override_outside_mount(tmp_path, env):
    inspect, media_root = _v3_container_inspect(tmp_path, env=env)

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_root_mismatch"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_fails_closed_when_expected_bind_mount_differs(tmp_path):
    inspect, media_root = _v3_container_inspect(
        tmp_path, storage_mount=tmp_path / "other-media"
    )

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_mount_mismatch"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_fails_closed_on_duplicate_path_environment(tmp_path):
    inspect, media_root = _v3_container_inspect(tmp_path)
    inspect[0]["Config"]["Env"] = ["MEDIA_STORAGE_ROOT=.media_storage", "MEDIA_STORAGE_ROOT=/srv/media"]

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_environment_ambiguous"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_fails_closed_on_malformed_environment_entry(tmp_path):
    inspect, media_root = _v3_container_inspect(tmp_path)
    inspect[0]["Config"]["Env"] = ["MEDIA_STORAGE_ROOT"]

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_environment_ambiguous"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_fails_closed_on_nested_mount_shadowing(tmp_path):
    inspect, media_root = _v3_container_inspect(
        tmp_path,
        nested_mounts=[{
            "Destination": "/app/.media_storage/v3_jobs",
            "Source": str(tmp_path / "other-jobs"),
            "RW": True,
        }],
    )

    with pytest.raises(_MODULE.CutoverBlocked, match="v3_storage_mount_shadowing"):
        _MODULE.verify_v3_storage_roots(inspect, media_root)


def test_v3_storage_root_verifier_cli_reads_inspect_json_without_echoing_environment(tmp_path, monkeypatch, capsys):
    inspect, media_root = _v3_container_inspect(
        tmp_path, env={"MEDIA_STORAGE_ROOT": ".media_storage", "UNRELATED_SECRET": "hidden"}
    )
    bootstrap_env = tmp_path / "bootstrap.env"
    bootstrap_env.write_text("# only relevant path values are reported\n", encoding="utf-8")
    monkeypatch.setattr(_MODULE.sys, "stdin", __import__("io").StringIO(json.dumps(inspect)))

    assert _MODULE.main([
        "verify-v3-storage-roots", "--v1-media-root", str(media_root),
        "--bootstrap-env-file", str(bootstrap_env),
    ]) == 0

    output = capsys.readouterr().out
    assert '"status":"verified"' in output
    assert "hidden" not in output


def test_backup_and_restore_preserve_database_and_source_epoch(tmp_path):
    v1, v2, _projects = _databases(tmp_path)
    source = tmp_path / "v1" / "history.jsonl"
    source.write_text('{"id":"before"}\n', encoding="utf-8")
    roots = [tmp_path / "v1", tmp_path / "v2"]
    backup_dir = tmp_path / "backup"

    result = _MODULE.create_backup(backup_dir, roots, [v1, v2], [source])
    assert result["status"] == "backed_up"
    assert "manifest_sha256" not in result
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    assert all("sha256" not in item for item in manifest["records"])
    if os.name != "nt":
        assert (backup_dir.stat().st_mode & 0o777) == 0o700

    connection = sqlite3.connect(v1)
    try:
        connection.execute("UPDATE v1_records SET payload='{}'")
        connection.commit()
    finally:
        connection.close()
    v2.unlink()
    source.write_text('{"id":"after"}\n', encoding="utf-8")

    restored = _MODULE.restore_backup(backup_dir / "manifest.json", roots)
    assert restored["status"] == "restored"
    with sqlite3.connect(v1) as connection:
        assert json.loads(connection.execute("SELECT payload FROM v1_records").fetchone()[0]) == {"status": "ready"}
    with sqlite3.connect(v2) as connection:
        assert connection.execute("SELECT status FROM v2_tasks").fetchone()[0] == "completed"
    assert source.read_text(encoding="utf-8") == '{"id":"before"}\n'


def test_backup_restore_does_not_compute_or_compare_content_sha(tmp_path):
    root = tmp_path / "v1"
    root.mkdir()
    source = root / "history.jsonl"
    source.write_text("before\n", encoding="utf-8")
    backup_dir = tmp_path / "backup"

    result = _MODULE.create_backup(backup_dir, [root], [], [source])
    assert "manifest_sha256" not in result
    manifest_path = backup_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    record = manifest["records"][0]
    assert "sha256" not in record
    (backup_dir / record["backup"]).write_text("backup copy\n", encoding="utf-8")

    restored = _MODULE.restore_backup(manifest_path, [root])

    assert restored["status"] == "restored"
    assert source.read_text(encoding="utf-8") == "backup copy\n"


def test_backup_refuses_database_outside_allowed_roots(tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.sqlite3"
    sqlite3.connect(outside).close()
    with pytest.raises(_MODULE.CutoverBlocked, match="outside"):
        _MODULE.create_backup(tmp_path / "backup", [allowed], [outside], [])


def test_restore_refuses_changed_allowed_roots(tmp_path):
    v1, v2, _projects = _databases(tmp_path)
    roots = [tmp_path / "v1", tmp_path / "v2"]
    backup_dir = tmp_path / "backup"
    _MODULE.create_backup(backup_dir, roots, [v1, v2], [])
    with pytest.raises(_MODULE.CutoverBlocked, match="roots_mismatch"):
        _MODULE.restore_backup(backup_dir / "manifest.json", [tmp_path / "v1"])


def test_restore_removes_new_database_and_sqlite_sidecars_created_after_backup(tmp_path):
    root = tmp_path / "v2"
    root.mkdir()
    future_database = root / "image_history_index.sqlite3"
    backup_dir = tmp_path / "backup"

    _MODULE.create_backup(backup_dir, [root], [future_database], [])
    connection = sqlite3.connect(future_database)
    try:
        connection.execute("CREATE TABLE created_after_backup(value TEXT)")
    finally:
        connection.close()
    for suffix in ("-wal", "-shm", "-journal"):
        Path(str(future_database) + suffix).write_bytes(b"stale sidecar")

    _MODULE.restore_backup(backup_dir / "manifest.json", [root])

    assert not future_database.exists()
    assert all(not Path(str(future_database) + suffix).exists() for suffix in ("-wal", "-shm", "-journal"))


def test_v2_storage_root_verification_requires_all_live_processes_to_match(tmp_path):
    expected = {
        "V2_DATA_DIR": str(tmp_path / "data"),
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "data" / "image_history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "data" / "task_queue.sqlite3"),
    }
    units = {name: {"environment_files": ["/etc/alchemy/alchemy-v2.env"], "drop_in_paths": []}
             for name in _MODULE._V2_UNITS}
    processes = {name: dict(expected) for name in units}

    assert _MODULE.verify_v2_storage_roots(expected, units, processes)["status"] == "verified"

    processes["alchemy-v2-worker.service"]["V2_DATA_DIR"] = str(tmp_path / "other")
    with pytest.raises(_MODULE.CutoverBlocked, match="storage_root"):
        _MODULE.verify_v2_storage_roots(expected, units, processes)


def test_v2_storage_root_verification_rejects_relative_or_unverified_unit_config(tmp_path):
    expected = {
        "V2_DATA_DIR": "relative/data",
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "queue.sqlite3"),
    }
    units = {name: {"environment_files": ["/etc/alchemy/alchemy-v2.env"], "drop_in_paths": []}
             for name in _MODULE._V2_UNITS}
    processes = {name: dict(expected) for name in units}
    with pytest.raises(_MODULE.CutoverBlocked, match="absolute"):
        _MODULE.verify_v2_storage_roots(expected, units, processes)

    expected = {
        "V2_DATA_DIR": str(tmp_path / "data"),
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "queue.sqlite3"),
    }
    units["alchemy-v2-api.service"]["drop_in_paths"] = ["/etc/systemd/system/alchemy-v2-api.service.d/99-override.conf"]
    processes = {name: dict(expected) for name in units}
    with pytest.raises(_MODULE.CutoverBlocked, match="unit_environment"):
        _MODULE.verify_v2_storage_roots(expected, units, processes)


def test_cutover_space_estimate_includes_indexes_restore_temporary_and_reserve(tmp_path):
    database = tmp_path / "source.sqlite3"
    database.write_bytes(b"x" * 1000)
    source = tmp_path / "history.jsonl"
    source.write_bytes(b"y" * 2000)

    estimate = _MODULE.estimate_cutover_space(
        databases=[database], sources=[source], index_growth_bytes=3000,
        restore_temporary_bytes=1000, reserve_bytes=4000,
    )

    assert estimate["backup_bytes"] >= 3000
    assert estimate["index_growth_bytes"] == 3000
    assert estimate["restore_temporary_bytes"] == 1000
    assert estimate["reserve_bytes"] == 4000
    assert estimate["required_bytes"] >= 11000


def test_file_space_estimate_accounts_for_index_growth_and_verifier_scratch(tmp_path):
    database = tmp_path / "repository.sqlite3"
    database.write_bytes(b"d" * 2048)
    Path(str(database) + "-wal").write_bytes(b"w" * 1024)
    source = tmp_path / "history.jsonl"
    source.write_bytes(b"s" * 4096)

    estimate = _MODULE.estimate_cutover_space_from_files([database], [source], 4096)

    assert estimate["index_growth_bytes"] >= 2 * 2048 + 4 * 4096
    assert estimate["verification_scratch_bytes"] >= 2 * 4096
    assert estimate["restore_temporary_bytes"] >= 2048 + 1024
    assert estimate["required_data_bytes"] >= (
        estimate["index_growth_bytes"] + estimate["verification_scratch_bytes"]
        + estimate["restore_temporary_bytes"] + 4096
    )


def test_v2_api_side_effect_guard_requires_all_background_writer_flags_false():
    flags = {
        "V2_TASK_QUEUE_INLINE_WORKER_ENABLED": "false",
        "V2_SYNC_GITHUB_ON_STARTUP": "0",
        "V2_ENABLE_REMOTE_GITHUB_SYNC": "off",
    }
    assert _MODULE.verify_v2_api_side_effects_disabled(flags)["status"] == "verified"
    flags["V2_ENABLE_REMOTE_GITHUB_SYNC"] = "true"
    with pytest.raises(_MODULE.CutoverBlocked, match="background_writer_enabled"):
        _MODULE.verify_v2_api_side_effects_disabled(flags)


def test_v2_api_runtime_contract_is_exact_and_fail_closed(tmp_path):
    environment = tmp_path / "api.env"
    drop_in = tmp_path / "api.conf"
    environment.write_text(
        "V2_TASK_QUEUE_INLINE_WORKER_ENABLED=false\n"
        "V2_SYNC_GITHUB_ON_STARTUP=false\n"
        "V2_ENABLE_REMOTE_GITHUB_SYNC=false\n",
        encoding="utf-8",
    )
    drop_in.write_text(f"[Service]\nEnvironmentFile={environment}\n", encoding="utf-8")
    assert _MODULE.verify_v2_api_runtime_contract(environment, drop_in)["status"] == "verified"
    environment.write_text(environment.read_text(encoding="utf-8").replace("REMOTE_GITHUB_SYNC=false", "REMOTE_GITHUB_SYNC=true"), encoding="utf-8")
    with pytest.raises(_MODULE.CutoverBlocked, match="runtime_contract_invalid"):
        _MODULE.verify_v2_api_runtime_contract(environment, drop_in)


def test_v2_storage_roots_accept_only_the_api_specific_worker_ownership_overlay(tmp_path):
    expected = {
        "V2_DATA_DIR": str(tmp_path / "data"),
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "queue.sqlite3"),
    }
    overlay = str(tmp_path / "alchemy-v2-api-runtime.env")
    drop_in = str(tmp_path / "90-alchemy-worker-ownership.conf")
    base_environment = str(tmp_path / "alchemy-v2.env")
    units = {
        "alchemy-v2-api.service": {
                "environment_files": [base_environment, overlay],
            "drop_in_paths": [drop_in],
        },
        "alchemy-v2-worker.service": {
            "environment_files": [base_environment], "drop_in_paths": [],
        },
        "alchemy-v2-sync-worker.service": {
            "environment_files": [base_environment], "drop_in_paths": [],
        },
    }
    processes = {name: dict(expected) for name in units}
    permitted_drop_ins = {"alchemy-v2-api.service": [drop_in]}
    permitted_env_files = {
        "alchemy-v2-api.service": [base_environment, overlay],
        "alchemy-v2-worker.service": [base_environment],
        "alchemy-v2-sync-worker.service": [base_environment],
    }

    assert _MODULE.verify_v2_storage_roots(
        expected, units, processes, permitted_drop_ins, permitted_env_files,
    )["status"] == "verified"
    units["alchemy-v2-api.service"]["environment_files"] = [overlay, "/etc/alchemy/alchemy-v2.env"]
    with pytest.raises(_MODULE.CutoverBlocked, match="unit_environment_override_unknown"):
        _MODULE.verify_v2_storage_roots(
            expected, units, processes, permitted_drop_ins, permitted_env_files,
        )


def test_prestart_storage_unit_verification_needs_no_running_processes(tmp_path, monkeypatch):
    roots = {
        "V2_DATA_DIR": str(tmp_path / "data"),
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "queue.sqlite3"),
    }
    environment_file = tmp_path / "alchemy-v2.env"
    environment_file.write_text("".join(f"{key}={value}\n" for key, value in roots.items()), encoding="utf-8")
    units = {
        unit: {"environment_files": ["/etc/alchemy/alchemy-v2.env"], "drop_in_paths": []}
        for unit in _MODULE._V2_UNITS
    }
    monkeypatch.setattr(_MODULE, "read_v2_unit_configuration", lambda: units)
    monkeypatch.setattr(
        _MODULE, "read_v2_process_configuration",
        lambda: pytest.fail("pre-start root verification must not require process PIDs"),
    )

    assert _MODULE.verify_live_v2_storage_unit_roots(environment_file, roots)["status"] == "verified"


def test_read_v2_unit_configuration_preserves_repeated_environment_files(monkeypatch, tmp_path):
    roots = {
        "V2_DATA_DIR": str(tmp_path / "data"),
        "V2_STORAGE_DIR": str(tmp_path / "storage"),
        "V2_IMAGE_HISTORY_PATH": str(tmp_path / "history.jsonl"),
        "V2_TASK_QUEUE_DB_PATH": str(tmp_path / "queue.sqlite3"),
    }
    base_environment = "/etc/alchemy/alchemy-v2.env"
    api_environment = "/etc/alchemy/alchemy-v2-api-runtime.env"
    api_drop_in = "/etc/systemd/system/alchemy-v2-api.service.d/90-alchemy-worker-ownership.conf"

    def fake_run(command, *, capture_output, text, check):
        unit = command[2]
        if unit == "alchemy-v2-api.service":
            stdout = (
                f"EnvironmentFiles={base_environment} (ignore_errors=no)\n"
                f"EnvironmentFiles={api_environment} (ignore_errors=no)\n"
                f"DropInPaths={api_drop_in}\n"
            )
        else:
            stdout = f"EnvironmentFiles={base_environment} (ignore_errors=no)\nDropInPaths=\n"
        return type("Result", (), {"returncode": 0, "stdout": stdout})()

    monkeypatch.setattr(_MODULE.subprocess, "run", fake_run)
    units = _MODULE.read_v2_unit_configuration()

    assert units["alchemy-v2-api.service"] == {
        "environment_files": [base_environment, api_environment],
        "drop_in_paths": [api_drop_in],
    }
    resolved = lambda value: str(Path(value).resolve(strict=False))
    allowed_drop_ins = {"alchemy-v2-api.service": [api_drop_in]}
    allowed_environment_files = {
        "alchemy-v2-api.service": [base_environment, api_environment],
        "alchemy-v2-worker.service": [base_environment],
        "alchemy-v2-sync-worker.service": [base_environment],
    }
    units = {
        unit: {
            "environment_files": [resolved(path) for path in config["environment_files"]],
            "drop_in_paths": [resolved(path) for path in config["drop_in_paths"]],
        }
        for unit, config in units.items()
    }
    allowed_drop_ins = {unit: [resolved(path) for path in paths] for unit, paths in allowed_drop_ins.items()}
    allowed_environment_files = {
        unit: [resolved(path) for path in paths]
        for unit, paths in allowed_environment_files.items()
    }
    assert _MODULE.verify_v2_storage_unit_roots(
        roots, units, allowed_drop_ins, allowed_environment_files,
    )["status"] == "verified"


def test_backup_restore_preserves_original_file_metadata_and_keeps_backup_private(tmp_path):
    v1, _v2, _projects = _databases(tmp_path)
    source = tmp_path / "v1" / "history.jsonl"
    source.write_text('{"id":"before"}\n', encoding="utf-8")
    if os.name != "nt":
        os.chmod(v1, 0o660)
        os.chmod(source, 0o640)
    roots = [tmp_path / "v1"]
    backup_dir = tmp_path / "backup"
    _MODULE.create_backup(backup_dir, roots, [v1], [source])
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 2
    assert all({"uid", "gid", "mode"} <= set(item["metadata"]) for item in manifest["records"] if item["existed"])
    if os.name != "nt":
        assert all((backup_dir / item["backup"]).stat().st_mode & 0o777 == 0o600 for item in manifest["records"] if item["existed"])
        os.chmod(v1, 0o600)
        os.chmod(source, 0o600)
    _MODULE.restore_backup(backup_dir / "manifest.json", roots)
    if os.name != "nt":
        assert v1.stat().st_mode & 0o777 == 0o660
        assert source.stat().st_mode & 0o777 == 0o640
        assert v1.stat().st_uid == manifest["records"][0]["metadata"]["uid"]
        assert source.stat().st_gid == manifest["records"][1]["metadata"]["gid"]


def test_restore_rejects_legacy_manifest_without_original_metadata(tmp_path):
    v1, _v2, _projects = _databases(tmp_path)
    roots = [tmp_path / "v1"]
    backup_dir = tmp_path / "backup"
    _MODULE.create_backup(backup_dir, roots, [v1], [])
    manifest_path = backup_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = 1
    manifest["records"][0].pop("metadata", None)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(_MODULE.CutoverBlocked, match="manifest_invalid"):
        _MODULE.restore_backup(manifest_path, roots)


@pytest.mark.parametrize("journal_mode", ["DELETE", "WAL"])
def test_v2_write_access_probe_checks_directory_sqlite_and_append_paths(tmp_path, journal_mode):
    root = tmp_path / "v2"
    root.mkdir()
    database = root / "queue.sqlite3"
    with sqlite3.connect(database) as connection:
        assert connection.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0].upper() == journal_mode
        connection.execute("CREATE TABLE tasks(value TEXT)")
        connection.execute("INSERT INTO tasks VALUES ('existing')")
    append_file = root / "history.jsonl"
    append_file.write_text("{}\n", encoding="utf-8")

    result = _MODULE.verify_v2_write_access([root], [database], [append_file])

    assert result["status"] == "verified"
    assert database.exists() and append_file.read_text(encoding="utf-8") == "{}\n"
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT value FROM tasks").fetchall() == [("existing",)]
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE '__alchemy_cutover_probe_%'"
        ).fetchall() == []


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="requires POSIX permission enforcement by an unprivileged user")
@pytest.mark.parametrize("journal_mode", ["DELETE", "WAL"])
def test_v2_write_access_probe_rejects_read_only_database_file(tmp_path, journal_mode):
    database = tmp_path / "queue.sqlite3"
    with sqlite3.connect(database) as connection:
        assert connection.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0].upper() == journal_mode
        connection.execute("CREATE TABLE tasks(value TEXT)")
        connection.execute("INSERT INTO tasks VALUES ('keep')")
    database.chmod(0o444)
    try:
        with pytest.raises(_MODULE.CutoverBlocked, match="write_probe_database_unwritable"):
            _MODULE.verify_v2_write_access([], [database], [])
    finally:
        database.chmod(0o600)


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="requires POSIX directory permission enforcement by an unprivileged user")
@pytest.mark.parametrize("journal_mode", ["DELETE", "WAL"])
def test_v2_write_access_probe_rejects_unwritable_journal_directory(tmp_path, journal_mode):
    root = tmp_path / "v2"
    root.mkdir()
    database = root / "queue.sqlite3"
    connection = sqlite3.connect(database)
    try:
        assert connection.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0].upper() == journal_mode
        connection.execute("CREATE TABLE tasks(value TEXT)")
        connection.commit()
    finally:
        connection.close()
    if journal_mode == "WAL":
        assert not Path(f"{database}-wal").exists()
        assert not Path(f"{database}-shm").exists()
    root.chmod(0o555)
    try:
        with pytest.raises(_MODULE.CutoverBlocked, match="write_probe_database_unwritable"):
            _MODULE.verify_v2_write_access([], [database], [])
    finally:
        root.chmod(0o700)


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="requires POSIX permission enforcement by an unprivileged user")
def test_v2_write_access_probe_allows_existing_writable_wal_sidecars(tmp_path):
    root = tmp_path / "v2"
    root.mkdir()
    database = root / "queue.sqlite3"
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].upper() == "WAL"
        connection.execute("CREATE TABLE tasks(value TEXT)")
        connection.commit()
        wal = Path(f"{database}-wal")
        shm = Path(f"{database}-shm")
        assert wal.is_file() and shm.is_file()

        root.chmod(0o555)
        result = _MODULE.verify_v2_write_access([], [database], [])
        connection.execute("INSERT INTO tasks VALUES ('control')")
        connection.commit()
        assert result["status"] == "verified"
    finally:
        root.chmod(0o700)
        connection.close()
    with sqlite3.connect(database) as reopened:
        assert reopened.execute("SELECT value FROM tasks").fetchall() == [("control",)]


def test_v2_write_access_probe_rejects_missing_sqlite_file(tmp_path):
    with pytest.raises(_MODULE.CutoverBlocked, match="write_probe_database_missing"):
        _MODULE.verify_v2_write_access([tmp_path], [tmp_path / "missing.sqlite3"], [])


def test_v2_write_access_probe_cli_returns_verified_json(tmp_path, capsys):
    root = tmp_path / "v2"
    root.mkdir()
    database = root / "queue.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE tasks(value TEXT)")

    exit_code = _MODULE.main(["verify-v2-write-access", "--directory", str(root), "--sqlite-db", str(database)])

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["status"] == "verified"


def test_bridge_paths_default_and_custom_are_consistent(tmp_path, monkeypatch):
    bridge_root = tmp_path / 'bridge-root'
    monkeypatch.setattr(_MODULE, 'BRIDGE_ROOT', bridge_root)
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control' / 'control.json'))
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control.json'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    v1, v2 = tmp_path / 'v1.env', tmp_path / 'v2.env'
    for p in (v1, v2): p.write_text('VEYRA_SECRET=untouched\n')
    default_result = _MODULE.verify_bridge_storage_configuration(v1, v2)
    assert Path(default_result['state_root']).name == 'ledgers'
    assert Path(default_result['control_path']).parts[-2:] == ('control', 'control.json')
    assert default_result['legacy_control_path'] == str(bridge_root / 'control.json')
    config = tmp_path / 'persistent' / 'control.json'
    state = tmp_path / 'persistent' / 'state'
    text = f'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG={config}\nALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT={state}\n'
    for p in (v1, v2): p.write_text(text)
    result = _MODULE.verify_bridge_storage_configuration(v1, v2)
    assert result['control_path'] == str(config)
    v2.write_text('')
    with pytest.raises(_MODULE.CutoverBlocked, match='path_conflict'):
        _MODULE.verify_bridge_storage_configuration(v1, v2)
    assert v1.read_text() == text


def test_bridge_legacy_default_paths_migrate_to_dedicated_control_directory(tmp_path, monkeypatch):
    bridge_root = tmp_path / 'bridge-root'
    monkeypatch.setattr(_MODULE, 'BRIDGE_ROOT', bridge_root)
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control' / 'control.json'))
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control.json'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    v1, v2 = tmp_path / 'v1.env', tmp_path / 'v2.env'
    legacy = _MODULE.LEGACY_BRIDGE_PATHS
    text = '\n'.join(f'{key}={value}' for key, value in legacy.items()) + '\n'
    v1.write_text(text)
    legacy_config = legacy['ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG']
    v2.write_text(text.replace(legacy_config, '"' + legacy_config + '"'))

    result = _MODULE.verify_bridge_storage_configuration(v1, v2)

    assert Path(result['control_path']).parts[-2:] == ('control', 'control.json')
    assert Path(result['state_root']).name == 'ledgers'
    assert result['legacy_control_path'] == str(bridge_root / 'control.json')


def test_bridge_legacy_root_can_contain_other_runtime_files_after_control_path_migration(tmp_path, monkeypatch):
    bridge_root = tmp_path / 'bridge-root'
    monkeypatch.setattr(_MODULE, 'BRIDGE_ROOT', bridge_root)
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control' / 'control.json'))
    monkeypatch.setitem(_MODULE.BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG', str(bridge_root / 'control.json'))
    monkeypatch.setitem(_MODULE.LEGACY_BRIDGE_PATHS, 'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT', str(bridge_root / 'ledgers'))
    bridge_root.mkdir()
    (bridge_root / 'control.json').write_text(json.dumps({'schema_version': '1', 'mode': 'disabled', 'profiles': ['codex-image']}))
    (bridge_root / 'api-credentials.env').write_text('PRESERVE_ME=true\n')
    (bridge_root / 'ledgers').mkdir()
    v1, v2 = tmp_path / 'v1.env', tmp_path / 'v2.env'
    legacy = _MODULE.LEGACY_BRIDGE_PATHS
    text = '\n'.join(f'{key}={value}' for key, value in legacy.items()) + '\n'
    for path in (v1, v2):
        path.write_text(text)

    result = _MODULE.verify_bridge_storage_configuration(v1, v2)

    assert Path(result['control_path']).parent == bridge_root / 'control'
    assert result['legacy_control_path'] == str(bridge_root / 'control.json')


def test_bridge_paths_reject_checkout_or_relative(tmp_path):
    v1, v2 = tmp_path / 'v1.env', tmp_path / 'v2.env'
    for value in ('relative', str(tmp_path / 'release' / 'control.json')):
        for p in (v1, v2): p.write_text(f'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG={value}\n')
        with pytest.raises(_MODULE.CutoverBlocked):
            _MODULE.verify_bridge_storage_configuration(v1, v2, (tmp_path / 'release',))


def _bridge_inventory_fixture(tmp_path, state, native_status='completed', cancel=False, reconciled=False,
                              route=None, native_provider_id=None, native_error=None, native_outputs=None):
    root = tmp_path / 'ledgers'
    (root / 'v2').mkdir(parents=True)
    db = sqlite3.connect(root / 'v2' / 'primary.sqlite3')
    db.execute('CREATE TABLE units(state TEXT, data TEXT)')
    db.execute('INSERT INTO units VALUES (?,?)', (state, json.dumps(dict(state=state, product='v2', unit_id='job1:0', route=route or ('api' if state.startswith('api') else 'bridge'), cancel_requested=cancel, cancel_reconciled=reconciled))))
    db.commit(); db.close()
    frozen = tmp_path / 'requests'; frozen.mkdir()
    (frozen / 'job.json').write_text(json.dumps({'job_id': 'job1', 'request': {}}))
    (frozen / 'task.json').write_text(json.dumps({'job_id': 'job1', 'request': {}}))
    (frozen / 'result.json').write_text(json.dumps({'provider':'render_bridge', 'outputs':[]}))
    repository = tmp_path / 'repository.sqlite3'
    db = sqlite3.connect(repository)
    db.execute('CREATE TABLE v2_records(namespace TEXT,payload TEXT)')
    native_job = {'job_id': 'job1', 'status': native_status,
                  'outputs': [] if native_outputs is None else native_outputs}
    if native_provider_id is not None:
        native_job['provider_id'] = native_provider_id
    if native_error is not None:
        native_job['error'] = native_error
    db.execute('INSERT INTO v2_records VALUES (?,?)', ('image_jobs', json.dumps(native_job)))
    db.commit(); db.close()
    return root, frozen, repository


def test_v2_api_unknown_job_listing_matches_only_guard_scoped_units(tmp_path):
    root, _, _ = _bridge_inventory_fixture(
        tmp_path, 'api_execution_unknown', native_status='failed', route='api',
    )
    with sqlite3.connect(root / 'v2' / 'primary.sqlite3') as db:
        db.execute(
            'INSERT INTO units VALUES (?,?)',
            ('api_execution_unknown', json.dumps({
                'product': 'v3', 'unit_id': 'v3-job:0', 'route': 'api',
            })),
        )
        db.execute(
            'INSERT INTO units VALUES (?,?)',
            ('api_completed', json.dumps({
                'product': 'v2', 'unit_id': 'completed-job:0', 'route': 'api',
            })),
        )
    nested = root / 'archive' / 'nested' / 'primary.sqlite3'
    nested.parent.mkdir(parents=True)
    with sqlite3.connect(nested) as db:
        db.execute('CREATE TABLE units(state TEXT, data TEXT)')
        db.execute(
            'INSERT INTO units VALUES (?,?)',
            ('api_execution_unknown', json.dumps({
                'product': 'v2', 'unit_id': 'out-of-scope-job:0', 'route': 'api',
            })),
        )

    assert _MODULE.list_v2_api_unknown_job_ids(root) == ['job1']


def test_v2_api_unknown_job_listing_fails_closed_on_malformed_unit_identity(tmp_path):
    root, _, _ = _bridge_inventory_fixture(
        tmp_path, 'api_execution_unknown', native_status='failed', route='api',
    )
    with sqlite3.connect(root / 'v2' / 'primary.sqlite3') as db:
        db.execute(
            'UPDATE units SET data=?',
            (json.dumps({'product': 'v2', 'route': 'api'}),),
        )

    with pytest.raises(_MODULE.CutoverBlocked, match='api_unknown_identity_unreadable'):
        _MODULE.list_v2_api_unknown_job_ids(root)


def test_unresolved_bridge_unit_report_correlates_native_job_without_exposing_payload(tmp_path):
    root, _, repository = _bridge_inventory_fixture(
        tmp_path, 'artifacts_ready', native_status='completed', route='bridge',
    )
    ledger = root / 'v2' / 'primary.sqlite3'
    with sqlite3.connect(ledger) as db:
        db.execute(
            'UPDATE units SET data=?',
            (json.dumps({
                'product': 'v2', 'unit_id': 'job1:0', 'route': 'bridge',
                'task_id': 'private-remote-task-id', 'receipt_id': 'private-receipt-id',
                'image': {'mime_type': 'image/png', 'width': 1024, 'height': 1024},
                'payload': {'prompt': 'private prompt', 'token': 'private credential'},
            }),),
        )
        db.execute(
            'INSERT INTO units VALUES (?,?)',
            ('acked', json.dumps({'product': 'v2', 'unit_id': 'job2:0', 'route': 'bridge'})),
        )
    with sqlite3.connect(repository) as db:
        db.execute(
            'UPDATE v2_records SET payload=?',
            (json.dumps({
                'job_id': 'job1', 'status': 'completed',
                'outputs': [{'output_id': 'private-output-id', 'image_data': 'private image'}],
                'created_at': '2026-11-10T10:00:00Z', 'updated_at': '2026-11-10T10:05:00Z',
                'prompt': 'private native prompt',
                'provider_id': 'image_provider',
                'error': {'error_code': 'provider_timeout', 'provider': 'image_provider',
                          'retryable': True, 'message': 'private error detail'},
            }),),
        )
    before = {path: path.read_bytes() for path in (ledger, repository)}

    result = _MODULE.list_unresolved_bridge_units(root, repository)

    assert result == {
        'status': 'listed',
        'unresolved_count': 1,
        'blocking_count': 1,
        'units': [{
            'unit_id': 'job1:0', 'state': 'artifacts_ready',
            'classification': 'unresolved_active_work', 'blocks_cutover': True,
            'product': 'v2', 'route': 'bridge',
            'cancel_requested': False, 'cancel_reconciled': False,
            'remote_task_present': True, 'receipt_present': True,
            'bridge_image_metadata_present': True, 'native_job_status': 'completed',
            'native_output_count': 1, 'native_provider_id': 'image_provider',
            'native_error_code': 'provider_timeout', 'native_error_provider': 'image_provider',
            'native_error_retryable': True, 'native_created_at': '2026-11-10T10:00:00Z',
            'native_updated_at': '2026-11-10T10:05:00Z',
        }],
    }
    serialized = json.dumps(result)
    for private_value in (
        'private prompt', 'private credential', 'private-remote-task-id',
        'private-receipt-id', 'private-output-id', 'private image',
        'private error detail',
    ):
        assert private_value not in serialized
    assert {path: path.read_bytes() for path in (ledger, repository)} == before


def _terminal_api_unknown_fixture(tmp_path, *, native_status='failed', native_provider_id='render_bridge',
                                  native_error=None, native_outputs=None, bridge_extra=None):
    root, frozen, repository = _bridge_inventory_fixture(
        tmp_path, 'api_execution_unknown', native_status=native_status, route='api',
        native_provider_id=native_provider_id,
        native_error=native_error or {
            'provider': 'render_bridge', 'error_code': 'bridge_terminal',
            'retryable': False, 'detail': {'state': 'api_execution_unknown'},
        },
        native_outputs=native_outputs,
    )
    if bridge_extra:
        with sqlite3.connect(root / 'v2' / 'primary.sqlite3') as db:
            state, raw = db.execute('SELECT state,data FROM units').fetchone()
            data = json.loads(raw)
            data.update(bridge_extra)
            db.execute('UPDATE units SET state=?,data=?', (state, json.dumps(data)))
    return root, frozen, repository


def test_failed_v2_api_unknown_is_reported_but_does_not_block_cutover(tmp_path):
    root, frozen, repository = _terminal_api_unknown_fixture(tmp_path)
    ledger = root / 'v2' / 'primary.sqlite3'
    with sqlite3.connect(ledger) as db:
        before = db.execute('SELECT state,data FROM units').fetchone()

    counts = _MODULE.inspect_bridge_work(root, frozen, repository)

    assert counts['bridge_unresolved_units'] == 0
    assert counts['bridge_terminal_unknown_api_outcomes'] == 1
    with sqlite3.connect(ledger) as db:
        assert db.execute('SELECT state,data FROM units').fetchone() == before


@pytest.mark.parametrize('kwargs', [
    {'native_status': 'running'},
    {'native_outputs': [{'output_id': 'out-existing'}]},
    {'native_provider_id': 'openai_gpt_image'},
    {'native_error': {'provider': 'render_bridge', 'error_code': 'bridge_terminal',
                      'retryable': False, 'detail': {'state': 'bridge_submission_unknown'}}},
    {'bridge_extra': {'task_id': 'unexpected-task'}},
    {'bridge_extra': {'image': {'mime_type': 'image/png'}}},
])
def test_api_unknown_only_stops_blocking_when_native_failure_proves_terminal_no_output(kwargs, tmp_path):
    root, frozen, repository = _terminal_api_unknown_fixture(tmp_path, **kwargs)

    counts = _MODULE.inspect_bridge_work(root, frozen, repository)

    assert counts['bridge_unresolved_units'] == 1
    assert counts['bridge_terminal_unknown_api_outcomes'] == 0


def test_api_unknown_diagnostic_separates_terminal_unknown_from_blockers(tmp_path):
    root, _, repository = _terminal_api_unknown_fixture(tmp_path)

    report = _MODULE.list_unresolved_bridge_units(root, repository)

    assert report['unresolved_count'] == 1
    assert report['blocking_count'] == 0
    assert report['units'][0]['classification'] == 'terminal_unknown_api_outcome'
    assert report['units'][0]['blocks_cutover'] is False
    assert 'payload' not in report['units'][0]


def test_api_unknown_classification_accepts_omitted_default_cancel_flag(tmp_path):
    root, frozen, repository = _terminal_api_unknown_fixture(tmp_path)
    ledger = root / 'v2' / 'primary.sqlite3'
    with sqlite3.connect(ledger) as db:
        state, raw = db.execute('SELECT state,data FROM units').fetchone()
        data = json.loads(raw)
        data.pop('cancel_requested')
        db.execute('UPDATE units SET data=?', (json.dumps(data),))

    counts = _MODULE.inspect_bridge_work(root, frozen, repository)
    report = _MODULE.list_unresolved_bridge_units(root, repository)

    assert counts['bridge_unresolved_units'] == 0
    assert counts['bridge_terminal_unknown_api_outcomes'] == 1
    assert report['blocking_count'] == 0
    assert report['units'][0]['classification'] == 'terminal_unknown_api_outcome'


def test_active_work_report_is_idle_but_counts_unknown_api_outcome(tmp_path):
    v1, v2, projects = _databases(tmp_path)
    bridge_root, frozen, repository = _terminal_api_unknown_fixture(tmp_path)

    report = _MODULE.inspect_active_work(
        v1, v2, projects,
        bridge_state_root=bridge_root,
        bridge_frozen_root=frozen,
        v2_repository=repository,
    )

    assert report['status'] == 'idle'
    assert report['active_work_items'] == 0
    assert report['counts']['bridge_terminal_unknown_api_outcomes'] == 1


def _stopped_batch(tmp_path, product, fault=''):
    import base64
    import hashlib
    v1, queue, projects = _databases(tmp_path)
    v2 = queue.parent / 'repository.sqlite3'
    frozen = queue.parent / 'render_bridge_primary' / 'requests'
    frozen.mkdir(parents=True)
    root = tmp_path / 'ledgers'
    ledger = root / product / 'primary.sqlite3'
    ledger.parent.mkdir(parents=True)
    job_id = 'job_fixture'
    owner = 11
    timeout = product == 'v1' and fault in {'timeout', 'generating', 'delivery', 'debit', 'timeout_gap'}
    pending = fault == 'generating'
    end = 1 if timeout else 2

    def checkpoint(name):
        return frozen / ('v2_' + base64.urlsafe_b64encode(name.encode()).decode().rstrip('=') + '.json')

    def version(p):
        s = p.stat()
        return f'{s.st_ino:x}.{s.st_size:x}.{s.st_mtime_ns:x}.{s.st_ctime_ns:x}'

    units, outputs, versions = {}, [], {}
    with sqlite3.connect(ledger) as con:
        con.execute('CREATE TABLE units(key TEXT, state TEXT, data TEXT, image BLOB)')
        for i in range(end + 1):
            uid = f'{job_id}:{i}'
            raw = json.dumps([product, str(owner), uid], separators=(',', ':')).encode()
            key = (hashlib.sha256(raw).hexdigest() if product == 'v1'
                   else 'v2_' + base64.urlsafe_b64encode(raw).decode().rstrip('='))
            state = 'failed' if i == end and not timeout else 'api_execution_unknown'
            unit = dict(product=product, owner_hash=hashlib.sha256(str(owner).encode()).hexdigest(),
                        unit_id=uid, state=state, route='api', origin_key='rb_' + key, execution_key='api_' + key)
            if state == 'failed':
                unit['api_http_status'] = 400
            proof = {n: unit[n] for n in ('route', 'execution_key', 'origin_key', 'state')}
            units[str(i)] = dict(proof)
            if i != end:
                if fault == 'wrong_execution' and i == 0:
                    proof['execution_key'] = 'wrong'
                if product == 'v1':
                    oid = 'out_' + hashlib.sha256(f'{job_id}:primary:{i}'.encode()).hexdigest()[:32]
                    f = v1.parent / 'generated_images' / job_id / (oid + '.png')
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(b'fixture')
                    versions[oid] = version(f)
                    outputs.append(dict(id=oid, format='png', job_id=job_id, metadata=dict(
                        veyra_user_id=owner, primary_provenance=proof)))
                else:
                    f = checkpoint(f'result:{job_id}:{i}')
                    f.write_text(json.dumps({'outputs': [{'metadata': {'render_bridge_primary': proof},
                                                         'b64_json': 'private bytes'}]}), encoding='utf-8')
                    with sqlite3.connect(frozen.parent / 'cleanup.sqlite3') as vc:
                        vc.execute('CREATE TABLE IF NOT EXISTS cache_versions(job_id TEXT,slot INTEGER,version TEXT)')
                        vc.execute('INSERT INTO cache_versions VALUES(?,?,?)', (job_id, i, version(f)))
                if fault == 'changed_file' and i == 0:
                    with f.open('ab') as stream:
                        # Keep the JSON valid to isolate the file version fence.
                        stream.write(b' ')
            if i == 0 and fault in {'cancel_requested', 'task_id', 'registration_ref', 'receipt_id', 'image'}:
                unit[fault] = True
            if i == 0 and fault == 'different_owner':
                unit['owner_hash'] = 'other'
            if i == end and fault == 'bad_http':
                unit['api_http_status'] = 502
            if i == end and fault in ('missing_stop', 'timeout_gap'):
                continue
            con.execute('INSERT INTO units VALUES(?,?,?,?)', (
                key, state, json.dumps(unit), b'unread' if fault == 'blob' and i == 0 else None))
    job = dict(status='generating' if pending else 'failed', outputs=['published'] if fault == 'outputs' else [])
    with sqlite3.connect(queue) as con:
        con.execute('CREATE TABLE v2_bridge_finalizations(job_id TEXT, state TEXT)')
        for col in ('task_id', 'run_id', 'locked_by', 'claim_token', 'success_checkpoint_json'):
            con.execute('ALTER TABLE v2_tasks ADD COLUMN ' + col + ' TEXT')
        con.execute("INSERT INTO v2_tasks(status,task_id,run_id) VALUES ('failed','queue_id','run_id')")
        if fault == 'settling':
            con.execute("INSERT INTO v2_bridge_finalizations VALUES (?, 'pending')", (job_id,))
        if fault == 'success_receipt':
            con.execute("UPDATE v2_tasks SET success_checkpoint_json='{}' WHERE task_id='queue_id'")
    if product == 'v1':
        job.update(id=job_id, job_type='image',
                   error=dict(code='api_execution_unknown' if timeout else 'api_rejected', retryable=fault == 'retryable'),
                   raw_response_summary={'primary_image_transport': dict(
                       request=dict(veyra_user_id=owner, prompt_plan={'count': 4}), units=units,
                       billing_finalizing=False, debit={'pending': True} if fault == 'debit' else None,
                       delivery_pending=fault == 'delivery', outputs=outputs, original_versions=versions)})
        with sqlite3.connect(v1) as con:
            con.execute("INSERT INTO v1_records VALUES('jobs',?,?)", (job_id, json.dumps(job)))
            if fault == 'published':
                con.execute("INSERT INTO v1_records VALUES('outputs',?,'{}')", (outputs[0]['id'],))
    else:
        job.update(job_id=job_id, run_id='run_id', provider_id='render_bridge', veyra_user_id=owner,
                   prompt_plan={'provider_parameters': {'count': 4}},
                   error=dict(error_code='bridge_terminal', provider='render_bridge', retryable=fault == 'retryable',
                              detail=dict(state='api_rejected', route='api', api_http_status=400,
                                          api_request_id=units[str(end)]['execution_key'])))
        checkpoint('job:' + job_id).write_text(json.dumps(dict(
            job_id=job_id, versioned_cache=True, queue_task_id='queue_id',
            request=dict(veyra_user_id=owner, prompt_plan=job['prompt_plan']))),
            encoding='utf-8')
    with sqlite3.connect(v2) as con:
        con.execute('CREATE TABLE v2_records(namespace TEXT, record_key TEXT, payload TEXT)')
        if product == 'v2':
            con.execute("INSERT INTO v2_records VALUES('image_jobs',?,?)", (job_id, json.dumps(job)))
    return v1, queue, projects, root, frozen, v2, ledger


@pytest.mark.parametrize('product,fault', [('v1', ''), ('v2', ''), ('v1', 'timeout')])
def test_verified_undelivered_prefix_is_not_active_or_rewritten(tmp_path, product, fault):
    v1, queue, projects, root, frozen, v2, ledger = _stopped_batch(tmp_path, product, fault)
    before = {p: p.read_bytes() for p in (v1, queue, v2, ledger)}
    result = _MODULE.inspect_active_work(v1, queue, projects, bridge_state_root=root,
                                         bridge_frozen_root=frozen, v2_repository=v2)
    assert result['status'] == 'idle'
    assert result['counts']['bridge_unpublished_api_checkpoints'] == (1 if fault else 2)
    assert result['counts']['bridge_terminal_unknown_api_outcomes'] == int(bool(fault))
    report = _MODULE.list_unresolved_bridge_units(root, v2, v1, frozen, queue)
    assert report['blocking_count'] == 0
    assert report['units'][0]['classification'] == 'terminal_unpublished_api_checkpoint'
    if fault:
        assert report['units'][-1]['classification'] == 'terminal_unknown_api_outcome'
    assert 'private bytes' not in json.dumps(report) and 'execution_key' not in json.dumps(report)
    assert all(p.read_bytes() == saved for p, saved in before.items())


@pytest.mark.parametrize('product', ['v1', 'v2'])
@pytest.mark.parametrize('fault', ['outputs', 'wrong_execution', 'changed_file', 'receipt_id', 'task_id', 'image',
                                   'blob', 'cancel_requested', 'registration_ref', 'different_owner',
                                   'retryable', 'bad_http', 'missing_stop'])
def test_incomplete_batch_evidence_preserves_whole_fence(tmp_path, product, fault):
    v1, queue, projects, root, frozen, v2, _ = _stopped_batch(tmp_path, product, fault)
    report = _MODULE.list_unresolved_bridge_units(root, v2, v1, frozen, queue)
    assert report['blocking_count'] == 2
    assert _MODULE.inspect_active_work(v1, queue, projects, bridge_state_root=root,
                                      bridge_frozen_root=frozen, v2_repository=v2)['status'] == 'blocked'


@pytest.mark.parametrize('product,fault', [('v1', 'generating'), ('v1', 'delivery'), ('v1', 'debit'),
                                           ('v1', 'timeout_gap'), ('v1', 'published'),
                                           ('v2', 'settling'), ('v2', 'success_receipt')])
def test_live_or_unproven_api_timeout_still_blocks(tmp_path, product, fault):
    v1, queue, projects, root, frozen, v2, _ = _stopped_batch(tmp_path, product, fault)
    assert _MODULE.inspect_active_work(v1, queue, projects, bridge_state_root=root,
                                      bridge_frozen_root=frozen, v2_repository=v2)['status'] == 'blocked'


def test_unresolved_bridge_unit_report_cli_emits_json(tmp_path, capsys):
    root, _, repository = _bridge_inventory_fixture(
        tmp_path, 'running', native_status='running', route='bridge',
    )

    exit_code = _MODULE.main([
        'list-unresolved-bridge-units', '--bridge-state-root', str(root),
        '--v2-repository', str(repository),
    ])

    report = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert report['status'] == 'listed'
    assert report['unresolved_count'] == 1
    assert report['blocking_count'] == 1
    assert report['units'][0]['state'] == 'running'


@pytest.mark.parametrize('state', ['acked','api_completed','canceled','failed','expired'])
def test_bridge_completed_inventory_is_idle(tmp_path, state):
    args = _bridge_inventory_fixture(tmp_path,state)
    assert sum(_MODULE.inspect_bridge_work(*args).values()) == 0


@pytest.mark.parametrize('state', ['preflight','api_ready','api_execution_unknown','bridge_submission_unknown','running','artifacts_ready'])
def test_bridge_pending_units_prevent_cutover(tmp_path, state):
    args = _bridge_inventory_fixture(tmp_path,state)
    assert _MODULE.inspect_bridge_work(*args)['bridge_unresolved_units'] == 1


def test_direct_job_and_frozen_without_neutral_unit_blocks(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(tmp_path,'acked',native_status='running')
    counts = _MODULE.inspect_bridge_work(root,frozen,repository)
    assert counts['v2_direct_active_jobs'] == 1
    assert counts['bridge_unresolved_frozen_jobs'] == 1  # job + task files deduplicated


def test_cancel_pending_vs_reconciled_inventory(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(tmp_path,'canceled',cancel=True)
    assert _MODULE.inspect_bridge_work(root,frozen,repository)['bridge_unresolved_units'] == 1
    with sqlite3.connect(root/'v2'/'primary.sqlite3') as db:
        db.execute('UPDATE units SET data=?',(json.dumps({'cancel_requested':True,'cancel_reconciled':True}),))
    assert _MODULE.inspect_bridge_work(root,frozen,repository)['bridge_unresolved_units'] == 0


def test_reconciled_abandonment_of_ready_artifact_allows_cutover(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(
        tmp_path,'artifacts_ready',cancel=True,reconciled=True,
    )
    counts = _MODULE.inspect_bridge_work(root,frozen,repository)
    assert counts['bridge_unresolved_units'] == 0


def test_ready_artifact_stays_blocking_until_cancel_reconciled(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(
        tmp_path,'artifacts_ready',cancel=True,reconciled=False,
    )
    counts = _MODULE.inspect_bridge_work(root,frozen,repository)
    assert counts['bridge_unresolved_units'] == 1


def test_reconciled_api_artifact_does_not_use_bridge_abandonment_rule(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(
        tmp_path,'artifacts_ready',cancel=True,reconciled=True,route='api',
    )
    counts = _MODULE.inspect_bridge_work(root,frozen,repository)
    assert counts['bridge_unresolved_units'] == 1


def test_reconciled_running_bridge_unit_still_blocks_cutover(tmp_path):
    root,frozen,repository = _bridge_inventory_fixture(
        tmp_path,'running',cancel=True,reconciled=True,
    )
    counts = _MODULE.inspect_bridge_work(root,frozen,repository)
    assert counts['bridge_unresolved_units'] == 1


def _bridge_control_envs(tmp_path, control):
    dedicated = tmp_path/'bridge'; dedicated.mkdir()
    path = dedicated/'control.json'; path.write_text(control)
    envs = (tmp_path/'v1.env', tmp_path/'v2.env')
    for env in envs:
        env.write_text(f'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG={path}\nALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT={dedicated}/ledgers\n')
    return envs, dedicated


def test_bridge_valid_disabled_control_and_malformed_control(tmp_path):
    envs, directory = _bridge_control_envs(tmp_path,json.dumps({'schema_version':'1','mode':'disabled','profiles':['codex-image']}))
    assert _MODULE.verify_bridge_storage_configuration(*envs)['status'] == 'verified'
    (directory/'control.json').write_text('{bad')
    with pytest.raises(_MODULE.CutoverBlocked,match='configuration_invalid'):
        _MODULE.verify_bridge_storage_configuration(*envs)


def test_bridge_control_directory_cannot_expose_unrelated_secrets(tmp_path):
    envs, directory = _bridge_control_envs(tmp_path,json.dumps({'schema_version':'1','mode':'disabled','profiles':['codex-image']}))
    (directory/'veyra.env').write_text('PRIVATE=do-not-expose\n')
    with pytest.raises(_MODULE.CutoverBlocked,match='not_dedicated'):
        _MODULE.verify_bridge_storage_configuration(*envs)


def test_bridge_control_https_root_and_environment_binding(tmp_path):
    control = {'schema_version':'1','mode':'enabled','profiles':['codex-image'],'base_url':'https://bridge.example','workspace':'production'}
    envs,directory = _bridge_control_envs(tmp_path,json.dumps(control))
    assert _MODULE.verify_bridge_storage_configuration(*envs)['status'] == 'verified'
    for url in ['http://bridge.example','https://bridge.example/prefix','https://user:password@bridge.example']:
        (directory/'control.json').write_text(json.dumps({**control,'base_url':url}))
        with pytest.raises(_MODULE.CutoverBlocked,match='configuration_invalid'):
            _MODULE.verify_bridge_storage_configuration(*envs)
    (directory/'control.json').write_text(json.dumps(control))
    for env in envs:
        env.write_text(env.read_text()+'ALCHEMY_RENDER_BRIDGE_URL=https://other.example\n')
    with pytest.raises(_MODULE.CutoverBlocked,match='endpoint_conflict'):
        _MODULE.verify_bridge_storage_configuration(*envs)


def test_bridge_effective_runtime_paths_and_mounts(tmp_path):
    control = tmp_path/'bridge'/'control.json'; state = tmp_path/'bridge'/'ledgers'
    env = {'ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG':str(control),'ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT':str(state)}
    container = [{'Config':{'Env':[f'{k}={v}' for k,v in env.items()]},'Mounts':[
        {'Type':'bind','Source':str(p),'Destination':str(p),'RW':True} for p in (control.parent,state)]}]
    assert _MODULE.verify_bridge_runtime(container,[env,env,env],control,state)['status'] == 'verified'
    with pytest.raises(_MODULE.CutoverBlocked,match='path_mismatch'):
        _MODULE.verify_bridge_runtime(container,[{}],control,state)
    container[0]['Mounts'][0]['RW'] = False
    with pytest.raises(_MODULE.CutoverBlocked,match='mount_mismatch'):
        _MODULE.verify_bridge_runtime(container,[env],control,state)
