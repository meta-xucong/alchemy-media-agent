#!/usr/bin/env python3
"""Work fence inspection and bounded SQLite cutover snapshots.

Inspection is read-only by default. Activation opts into private per-release
file revisions and can seed a disposable restart index once writers stop.

This utility never starts services, imports the application, runs providers, or
prints database payloads. Restore is intended only before candidate writers are
allowed to run and while all production writers remain stopped.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import sqlite3
import stat
import tempfile
import subprocess
import sys
import time
import uuid
from urllib.parse import urlsplit


V1_ACTIVE = {
    "created", "queued", "planning", "safety_check", "generating",
    "postprocessing", "evaluating", "processing", "submitted",
    "planned", "finalizing",
}
V1_KNOWN = V1_ACTIVE | {
    "provider_not_configured", "ready", "generated", "selected", "failed",
    "canceled", "cancelled", "rejected", "blocked", "not_found",
}
LAB_ACTIVE = {"queued", "running"}
LAB_KNOWN = LAB_ACTIVE | {"completed", "partial_success", "failed"}
V2_ACTIVE = {"queued", "running"}
V2_KNOWN = V2_ACTIVE | {"completed", "failed", "cancelled", "rejected"}
V3_ACTIVE = {
    "created", "queued", "planning", "safety_check", "generating",
    "postprocessing", "evaluating", "processing", "submitted", "planned",
    "finalizing",
}
V3_KNOWN = V3_ACTIVE | {
    "provider_not_configured", "ready", "generated", "selected", "not_found",
    "failed", "blocked", "canceled", "cancelled", "rejected",
}
V3_PLANNING_STATES = {"planning", "planning_failed"}


class CutoverBlocked(RuntimeError):
    pass


def _private_mode(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        if os.name != "nt":
            raise


def _readonly(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise CutoverBlocked("required_database_missing")
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1.0)
    try:
        connection.execute("PRAGMA query_only=ON")
        return connection
    except BaseException:
        connection.close()
        raise


def _tables(connection: sqlite3.Connection) -> set[str]:
    return {str(row[0]) for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}


def _read_v3_bootstrap_environment(path: Path | None, relevant: set[str] | None = None) -> dict[str, str]:
    if path is None:
        return {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        raise CutoverBlocked("v3_bootstrap_environment_unreadable") from None
    relevant = relevant or {
        "ALCHEMY_V3_PROJECT_DIR", "ALCHEMY_V3_JOB_DIR", "MEDIA_STORAGE_ROOT",
        "MEDIA_AGENT_RUNTIME_ENV_FILE", "ALCHEMY_MEDIA_AGENT_ENV_FILE",
        "ALCHEMY_MEDIA_RUNTIME_ENV_FILE",
    }
    values: dict[str, str] = {}
    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[7:].lstrip()
        key, separator, raw_value = entry.partition("=")
        key = key.strip()
        if key not in relevant:
            tokens = key.split(None, 1)
            if tokens and tokens[0] in relevant:
                raise CutoverBlocked("v3_storage_environment_ambiguous")
            continue
        if not separator or key in values:
            raise CutoverBlocked("v3_storage_environment_ambiguous")
        value = raw_value.strip()
        if value.startswith(("'", '"')):
            quote = value[0]
            closing = value.find(quote, 1)
            trailing = value[closing + 1:].strip() if closing >= 0 else "invalid"
            if closing < 0 or (trailing and not trailing.lstrip().startswith("#")):
                raise CutoverBlocked("v3_storage_environment_ambiguous")
            value = value[1:closing]
        else:
            value = value.split(" #", 1)[0].strip()
        values[key] = value
    return values


def verify_v3_storage_roots(
    container_inspect: object, v1_media_root: Path, bootstrap_env_file: Path | None = None,
) -> dict:
    """Verify V3's effective container roots map to the guarded host mount."""
    if not isinstance(container_inspect, list) or len(container_inspect) != 1:
        raise CutoverBlocked("v3_container_inspect_ambiguous")
    container = container_inspect[0]
    config = container.get("Config") if isinstance(container, dict) else None
    mounts = container.get("Mounts") if isinstance(container, dict) else None
    if not isinstance(config, dict) or not isinstance(mounts, list):
        raise CutoverBlocked("v3_container_inspect_invalid")

    workdir = config.get("WorkingDir") or "/"
    if not isinstance(workdir, str) or not workdir.startswith("/"):
        raise CutoverBlocked("v3_container_workdir_invalid")
    env_items = config.get("Env")
    if not isinstance(env_items, list):
        raise CutoverBlocked("v3_storage_environment_ambiguous")
    relevant = {
        "ALCHEMY_V3_PROJECT_DIR", "ALCHEMY_V3_JOB_DIR", "MEDIA_STORAGE_ROOT",
        "MEDIA_AGENT_RUNTIME_ENV_FILE", "ALCHEMY_MEDIA_AGENT_ENV_FILE",
        "ALCHEMY_MEDIA_RUNTIME_ENV_FILE",
    }
    env: dict[str, str] = {}
    for item in env_items:
        if not isinstance(item, str) or "=" not in item:
            raise CutoverBlocked("v3_storage_environment_ambiguous")
        key, value = item.split("=", 1)
        if key not in relevant:
            continue
        if key in env:
            raise CutoverBlocked("v3_storage_environment_ambiguous")
        env[key] = value
    bootstrap_env = _read_v3_bootstrap_environment(bootstrap_env_file)
    effective_env = {**bootstrap_env, **env}
    runtime_pointers = (
        "MEDIA_AGENT_RUNTIME_ENV_FILE", "ALCHEMY_MEDIA_AGENT_ENV_FILE",
        "ALCHEMY_MEDIA_RUNTIME_ENV_FILE",
    )
    if any(bootstrap_env.get(key) for key in runtime_pointers) or any(
        effective_env.get(key) for key in runtime_pointers
    ):
        raise CutoverBlocked("v3_runtime_env_file_unsupported")

    def resolved_container_path(value: str) -> str:
        if not value:
            raise CutoverBlocked("v3_storage_root_invalid")
        path = PurePosixPath(value)
        if not path.is_absolute():
            path = PurePosixPath(workdir) / path
        return posixpath.normpath(str(path))

    project_value = effective_env.get("ALCHEMY_V3_PROJECT_DIR") or "/app/.media_storage/v3_projects"
    job_base = effective_env.get("ALCHEMY_V3_JOB_DIR") or effective_env.get("MEDIA_STORAGE_ROOT") or "/app/.media_storage"
    project_root = resolved_container_path(project_value)
    jobs_root = resolved_container_path(str(PurePosixPath(job_base) / "v3_jobs"))
    expected_project = "/app/.media_storage/v3_projects"
    expected_jobs = "/app/.media_storage/v3_jobs"
    for key, value in bootstrap_env.items():
        if not value:
            continue
        if key == "ALCHEMY_V3_PROJECT_DIR" and resolved_container_path(value) != expected_project:
            raise CutoverBlocked("v3_storage_root_mismatch")
        if (
            key in {"ALCHEMY_V3_JOB_DIR", "MEDIA_STORAGE_ROOT"}
            and resolved_container_path(value) != "/app/.media_storage"
        ):
            raise CutoverBlocked("v3_storage_root_mismatch")
    if project_root != expected_project or jobs_root != expected_jobs:
        raise CutoverBlocked("v3_storage_root_mismatch")

    try:
        expected_host_root = v1_media_root.resolve(strict=True)
    except (OSError, RuntimeError):
        raise CutoverBlocked("v3_storage_mount_mismatch") from None
    storage_mounts = [mount for mount in mounts if isinstance(mount, dict)
                      and mount.get("Destination") == "/app/.media_storage"]
    if len(storage_mounts) != 1:
        raise CutoverBlocked("v3_storage_mount_mismatch")
    storage_mount = storage_mounts[0]
    source = storage_mount.get("Source")
    if not isinstance(source, str) or not source:
        raise CutoverBlocked("v3_storage_mount_mismatch")
    try:
        actual_host_root = Path(source).resolve(strict=True)
    except (OSError, RuntimeError):
        raise CutoverBlocked("v3_storage_mount_mismatch") from None
    if actual_host_root != expected_host_root or storage_mount.get("RW") is not True:
        raise CutoverBlocked("v3_storage_mount_mismatch")
    for relative_root in ("v3_projects", "v3_jobs"):
        try:
            if not _within(expected_host_root / relative_root, [expected_host_root]):
                raise CutoverBlocked("v3_storage_root_mismatch")
        except (OSError, RuntimeError):
            raise CutoverBlocked("v3_storage_root_mismatch") from None

    for mount in mounts:
        if not isinstance(mount, dict):
            raise CutoverBlocked("v3_storage_mount_mismatch")
        destination = mount.get("Destination")
        if not isinstance(destination, str) or not destination.startswith("/"):
            raise CutoverBlocked("v3_storage_mount_mismatch")
        normalized = posixpath.normpath(destination)
        for record_root in (expected_project, expected_jobs):
            if normalized == record_root or normalized.startswith(record_root + "/"):
                raise CutoverBlocked("v3_storage_mount_shadowing")

    return {
        "status": "verified",
        "v3_projects_root": project_root,
        "v3_jobs_root": jobs_root,
        "v1_media_mount": str(actual_host_root),
    }


def _parse_cutover_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


BRIDGE_ROOT = Path("/var/lib/alchemy/render-bridge-primary")
LEGACY_BRIDGE_PATHS = {
    "ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG": str(BRIDGE_ROOT / "control.json"),
    "ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT": str(BRIDGE_ROOT / "ledgers"),
}
BRIDGE_PATHS = {
    "ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG": str(BRIDGE_ROOT / "control" / "control.json"),
    "ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT": str(BRIDGE_ROOT / "ledgers"),
}


def verify_bridge_storage_configuration(v1_environment: Path, v2_environment: Path,
                                        release_roots: tuple[Path, ...] = ()) -> dict:
    keys = set(BRIDGE_PATHS) | {"ALCHEMY_RENDER_BRIDGE_URL", "ALCHEMY_RENDER_BRIDGE_WORKSPACE"}
    environments = [_read_v3_bootstrap_environment(p, keys) for p in (v1_environment, v2_environment)]
    effective = []
    for env in environments:
        paths = {}
        for key, default in BRIDGE_PATHS.items():
            value = env.get(key, default)
            if value == LEGACY_BRIDGE_PATHS[key]:
                value = default
            if not value or not Path(value).is_absolute():
                raise CutoverBlocked("bridge_persistent_path_not_absolute")
            resolved = Path(value).resolve()
            if resolved == Path("/") or any(resolved.is_relative_to(root.resolve()) for root in release_roots):
                raise CutoverBlocked("bridge_path_not_persistent")
            paths[key] = str(resolved)
        effective.append(paths)
    if effective[0] != effective[1]:
        raise CutoverBlocked("bridge_persistent_path_conflict")
    for key in ("ALCHEMY_RENDER_BRIDGE_URL", "ALCHEMY_RENDER_BRIDGE_WORKSPACE"):
        values = {env[key] for env in environments if env.get(key)}
        if len(values) > 1:
            raise CutoverBlocked("bridge_source_scope_conflict")
    config = Path(effective[0]["ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG"])
    state = Path(effective[0]["ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT"])
    legacy_control = Path(LEGACY_BRIDGE_PATHS["ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG"])
    default_control = Path(BRIDGE_PATHS["ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG"]).resolve()
    if config.parent == Path("/") or config == state or config.is_relative_to(state):
        raise CutoverBlocked("bridge_storage_layout_invalid")
    # Admin updates control.json with atomic rename, so a directory bind is
    # required. Never bind an unrelated config/secret directory into the container.
    if config.parent.is_dir():
        for path in config.parent.rglob("*"):
            resolved = path.resolve()
            if resolved == config or resolved == state or resolved.is_relative_to(state):
                continue
            if path.is_dir() and state.is_relative_to(resolved):
                continue
            raise CutoverBlocked("bridge_control_directory_not_dedicated")
    control_to_validate = config if config.exists() else legacy_control if config == default_control else config
    if control_to_validate.exists():
        try:
            control = json.loads(control_to_validate.read_text(encoding="utf-8"))
            if not isinstance(control, dict) or control.get("schema_version") != "1":
                raise ValueError()
            if control.get("mode") not in {"disabled", "enabled", "draining"}:
                raise ValueError()
            profiles = control.get("profiles")
            if (not isinstance(profiles, list) or not profiles or
                any(not isinstance(p, str) or p not in {"fake-image", "codex-image", "midjourney-manual"} for p in profiles) or
                len(profiles) != len(set(profiles))):
                raise ValueError()
            base = control.get("base_url", "")
            workspace = control.get("workspace", "")
            if not isinstance(base, str) or not isinstance(workspace, str):
                raise ValueError()
            if base:
                parsed = urlsplit(base.rstrip("/"))
                if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or
                    parsed.query or parsed.fragment or parsed.path not in {"", "/"}):
                    raise ValueError()
                _ = parsed.port
            elif control["mode"] != "disabled":
                raise ValueError()
        except (OSError, ValueError, TypeError):
            raise CutoverBlocked("bridge_control_configuration_invalid") from None
        for env in environments:
            expected_url = env.get("ALCHEMY_RENDER_BRIDGE_URL", "").rstrip("/")
            expected_workspace = env.get("ALCHEMY_RENDER_BRIDGE_WORKSPACE", "")
            if expected_url and base and expected_url != base.rstrip("/"):
                raise CutoverBlocked("bridge_control_endpoint_conflict")
            if expected_workspace and workspace and expected_workspace != workspace:
                raise CutoverBlocked("bridge_control_workspace_conflict")
    result = {"status": "verified", "scope": "bridge_persistent_paths",
              "control_path": str(config), "control_dir": str(config.parent), "state_root": str(state)}
    if config == default_control:
        result["legacy_control_path"] = str(legacy_control)
    return result


def verify_bridge_runtime(container: object, processes: list[dict[str, str]],
                          control_path: Path, state_root: Path) -> dict:
    if not isinstance(container, list) or len(container) != 1:
        raise CutoverBlocked("bridge_container_inspect_invalid")
    item = container[0]
    expected = {"ALCHEMY_RENDER_BRIDGE_PRIMARY_CONFIG": str(control_path.resolve()),
                "ALCHEMY_RENDER_BRIDGE_PRIMARY_STATE_ROOT": str(state_root.resolve())}
    env = {}
    for entry in item.get("Config", {}).get("Env", []):
        key, separator, value = entry.partition("=")
        if key in expected and separator:
            if key in env: raise CutoverBlocked("bridge_container_environment_ambiguous")
            env[key] = value
    for actual in [env, *processes]:
        if any(not actual.get(key) or str(Path(actual[key]).resolve()) != value for key, value in expected.items()):
            raise CutoverBlocked("bridge_runtime_path_mismatch")
    for root in (control_path.resolve().parent, state_root.resolve()):
        matches = [m for m in item.get("Mounts", []) if m.get("Destination") == str(root)]
        if (len(matches) != 1 or matches[0].get("Type") != "bind" or not matches[0].get("RW") or
            Path(matches[0].get("Source", "")).resolve() != root):
            raise CutoverBlocked("bridge_runtime_mount_mismatch")
    return {"status": "verified", "scope": "bridge_runtime_paths_and_mounts"}


def list_v2_api_unknown_job_ids(root: Path) -> list[str]:
    """List V2 API-unknown job IDs without changing either durable store.

    This is diagnostic only. ``inspect_active_work`` classifies a terminal
    failed/no-output owner job from its persisted V2 and Bridge evidence; no
    per-release job-ID override is required.
    """
    if root.exists() and not root.is_dir():
        raise CutoverBlocked("bridge_state_root_invalid")
    job_ids: set[str] = set()
    if not root.exists():
        return []
    for path in sorted(root.glob("*/primary.sqlite3")):
        db = _readonly(path)
        try:
            if "units" not in _tables(db):
                raise CutoverBlocked("bridge_ledger_unreadable")
            for state, raw in db.execute("SELECT state,data FROM units"):
                if state != "api_execution_unknown":
                    continue
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise CutoverBlocked("bridge_ledger_unreadable")
                if data.get("product") != "v2" or data.get("route") != "api":
                    continue
                unit_id = data.get("unit_id")
                job_id = unit_id.partition(":")[0] if isinstance(unit_id, str) and ":" in unit_id else ""
                if not job_id:
                    raise CutoverBlocked("api_unknown_identity_unreadable")
                job_ids.add(job_id)
        except (sqlite3.Error, ValueError, TypeError):
            raise CutoverBlocked("bridge_ledger_unreadable") from None
        finally:
            db.close()
    return sorted(job_ids)


def _bridge_unit_is_terminal(state: str, data: dict) -> bool:
    terminal = state in {"acked", "api_completed"}
    # An artifact-ready Bridge task remains unresolved unless cancellation was
    # explicitly requested and reconciled. Reconciliation does not rewrite
    # the immutable execution result.
    if (
        not terminal
        and state == "artifacts_ready"
        and data.get("route") == "bridge"
        and data.get("cancel_requested") is True
        and data.get("cancel_reconciled") is True
    ):
        terminal = True
    if state in {"canceled", "failed", "expired"}:
        terminal = not data.get("cancel_requested") or bool(data.get("cancel_reconciled"))
    return terminal


def _terminal_unknown_v2_api_outcome(state: str, data: dict, native_job: dict | None) -> bool:
    """Separate a non-replayable API outcome from active work when its owner is terminal."""
    if (
        state != "api_execution_unknown"
        or data.get("state") != state
        or data.get("product") != "v2"
        or data.get("route") != "api"
        # The Bridge ledger omits cancel_requested until a cancellation is
        # requested. Treat only absent/explicit False as the default no-cancel
        # state; malformed values and True remain fail-closed.
        or ("cancel_requested" in data and data.get("cancel_requested") is not False)
        or data.get("task_id") not in (None, "")
        or data.get("receipt_id") not in (None, "")
        or data.get("image") is not None
        or not isinstance(native_job, dict)
        or native_job.get("status") != "failed"
        or native_job.get("provider_id") != "render_bridge"
        or native_job.get("outputs") != []
    ):
        return False
    error = native_job.get("error")
    if not isinstance(error, dict):
        return False
    detail = error.get("detail")
    return (
        error.get("provider") == "render_bridge"
        and error.get("error_code") == "bridge_terminal"
        and error.get("retryable") is False
        and isinstance(detail, dict)
        and detail.get("state") == "api_execution_unknown"
    )


def _b64(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")


def _checkpoint_version(path: Path) -> str:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not info.st_size or path.resolve() != path:
        raise ValueError("checkpoint_unavailable")
    return f"{info.st_ino:x}.{info.st_size:x}.{info.st_mtime_ns:x}.{info.st_ctime_ns:x}"


def _stopped_api_batch(db, product, job_id, job, v1_database, frozen, queue):
    """Recognize private checkpoints only behind a proven non-replayable stop.

    A claim precedes the API call. Completion follows delivery of the whole
    batch. Never synthesize completion, release a claim or retire the files.
    """
    if (not job or job.get("status") != "failed" or job.get("outputs") != []
            or not re.fullmatch(r"job_[A-Za-z0-9_-]+", job_id)):
        return {}
    error = job["error"]
    if error["retryable"] is not False:
        return {}
    if product == "v1":
        if (job["job_type"] != "image" or job["id"] != job_id or v1_database is None
                or error["code"] not in {"api_rejected", "api_execution_unknown"}):
            return {}
        summary = job["raw_response_summary"]
        primary = summary["primary_image_transport"]
        if (primary.get("billing_finalizing", False) is not False or primary.get("debit") is not None
                or primary.get("delivery_pending", False) is not False or summary.get("veyra_billing") is not None):
            return {}
        request = primary["request"]
        owner = request["veyra_user_id"]
        count = request["prompt_plan"]["count"]
        timeout = error["code"] == "api_execution_unknown"
        end = len(primary["outputs"])
        if set(primary["units"]) != {str(i) for i in range(end + 1)}:
            return {}
        with closing(_readonly(v1_database)) as native:
            for output in primary["outputs"]:
                if native.execute("SELECT 1 FROM v1_records WHERE namespace IN ('outputs','output_delete_claims') "
                                  "AND record_key=?", (output["id"],)).fetchone():
                    return {}
    elif product == "v2":
        if (job["job_id"] != job_id or job["provider_id"] != "render_bridge" or frozen is None
                or error["provider"] != "render_bridge" or error["error_code"] != "bridge_terminal"):
            return {}
        detail = error["detail"]
        if detail["state"] != "api_rejected" or detail["route"] != "api":
            return {}

        def cache(name):
            return frozen / ("v2_" + _b64(name) + ".json")

        binding = cache("job:" + job_id)
        _checkpoint_version(binding)
        record = json.loads(binding.read_text(encoding="utf-8"))
        owner = job["veyra_user_id"]
        count = job["prompt_plan"]["provider_parameters"]["count"]
        if (record["job_id"] != job_id or record.get("cache_retired") or record["versioned_cache"] is not True
                or record["request"]["veyra_user_id"] != owner
                or record["request"]["prompt_plan"]["provider_parameters"]["count"] != count):
            return {}
        if queue is None:
            return {}
        with closing(_readonly(queue)) as tasks:
            if tasks.execute("SELECT 1 FROM v2_bridge_finalizations WHERE job_id=?", (job_id,)).fetchone():
                return {}
            task_id = record["queue_task_id"]
            if task_id is not None and tasks.execute(
                "SELECT status,locked_by,claim_token,success_checkpoint_json FROM v2_tasks "
                "WHERE task_id=? AND run_id=?", (task_id, job["run_id"]),
            ).fetchall() != [("failed", None, None, None)]:
                return {}
        timeout = False
    else:
        return {}

    if type(owner) is not int or owner <= 0 or type(count) is not int or not 1 <= count <= 8:
        return {}
    # Indexes, owners and the terminal request must agree, not just job ID.
    rows = db.execute("SELECT key,state,data,image IS NOT NULL FROM units "
                      "WHERE instr(json_extract(data,'$.unit_id'),?)=1", (job_id + ":",)).fetchall()
    if product == "v2":
        end = len(rows) - 1
    if not 0 <= end < count or len(rows) != end + 1:
        return {}
    by_key = {key: (state, json.loads(raw), image) for key, state, raw, image in rows}
    if len(by_key) != len(rows):
        return {}
    owner_hash = hashlib.sha256(str(owner).encode()).hexdigest()
    classes = {}
    for i in range(end + 1):
        uid = f"{job_id}:{i}"
        identity = json.dumps([product, str(owner), uid], separators=(",", ":"))
        key = "v2_" + _b64(identity) if product == "v2" else hashlib.sha256(identity.encode()).hexdigest()
        state, unit, has_blob = by_key[key]
        expected = {"route": "api", "execution_key": "api_" + key, "origin_key": "rb_" + key}
        if (has_blob or unit["product"] != product or unit["unit_id"] != uid or unit["state"] != state
                or unit["owner_hash"] != owner_hash or unit.get("cancel_requested", False) is not False
                or any(unit.get(n) not in (None, "") for n in ("task_id", "receipt_id", "registration_ref",
                                                             "attempt_id", "image", "cancel_reconciled", "cache_retired"))
                or any(unit[k] != v for k, v in expected.items())):
            return {}
        if product == "v1":
            saved = primary["units"][str(i)]
            if any(saved[k] != v for k, v in expected.items()):
                return {}
        if i == end and not timeout:
            http = unit["api_http_status"]
            if (state != "failed" or type(http) is not int
                    or http not in {400, 401, 402, 403, 404, 405, 413, 415, 422, 429}):
                return {}
            if product == "v2" and (detail["api_http_status"] != http or detail["api_request_id"] != unit["execution_key"]):
                return {}
            if product == "v1" and saved["state"] != "failed":
                return {}
            break
        if state != "api_execution_unknown" or unit.get("api_http_status") is not None or unit.get("api_not_submitted"):
            return {}
        if i == end:
            if saved["state"] != state:
                return {}
            classes[uid] = "terminal_unknown_api_outcome"
            break
        if product == "v1":
            output = primary["outputs"][i]
            oid = "out_" + hashlib.sha256(f"{job_id}:primary:{i}".encode()).hexdigest()[:32]
            ext = {"png": "png", "webp": "webp", "jpeg": "jpg"}[output["format"]]
            original = v1_database.parent / "generated_images" / job_id / (oid + "." + ext)
            if (output["id"] != oid or output["job_id"] != job_id or output["metadata"]["veyra_user_id"] != owner
                    or output["metadata"].get("veyra_billing") is not None
                    or primary["original_versions"][oid] != _checkpoint_version(original)):
                return {}
            proof = output["metadata"]["primary_provenance"]
        else:
            original = cache(f"result:{job_id}:{i}")
            with closing(_readonly(frozen.parent / "cleanup.sqlite3")) as versions:
                version = versions.execute("SELECT version FROM cache_versions WHERE job_id=? AND slot=?",
                                           (job_id, i)).fetchall()
            if version != [(_checkpoint_version(original),)]:
                return {}
            result = json.loads(original.read_text(encoding="utf-8"))
            if len(result["outputs"]) != 1 or not result["outputs"][0]["b64_json"]:
                return {}
            proof = result["outputs"][0]["metadata"]["render_bridge_primary"]
        if any(proof[k] != v for k, v in expected.items()):
            return {}
        classes[uid] = "terminal_unpublished_api_checkpoint"
    return classes


def _api_batch_evidence(db, path, v1_database, v2_jobs, frozen, queue):
    """Use the same evidence for the diagnostic report and activation fence."""
    product = path.parent.name
    if product not in ("v1", "v2") or (product == "v1" and v1_database is None):
        return {}, {}
    classes, jobs = {}, {}
    if not {"key", "image"} <= {x[1] for x in db.execute("PRAGMA table_info(units)")}:
        return classes, jobs
    # Release the SQLite reader before checking files and the other stores.
    ids = db.execute("SELECT json_extract(data,'$.unit_id') FROM units WHERE state='api_execution_unknown'").fetchall()
    for (uid,) in ids:
        if not isinstance(uid, str) or ":" not in uid:
            continue
        job_id = uid.partition(":")[0]
        if job_id in jobs:
            continue
        if product == "v1":
            with closing(_readonly(v1_database)) as native:
                rows = native.execute("SELECT payload FROM v1_records WHERE namespace='jobs' AND record_key=?",
                                      (job_id,)).fetchall()
                job = json.loads(rows[0][0]) if len(rows) == 1 else None
        else:
            job = v2_jobs.get(job_id)
        jobs[job_id] = job
        try:
            classes.update(_stopped_api_batch(db, product, job_id, job, v1_database, frozen, queue))
        except (KeyError, TypeError, AttributeError, IndexError, sqlite3.Error, OSError, ValueError, CutoverBlocked):
            # Missing or changed evidence keeps every claim in this batch blocking.
            continue
    return classes, jobs


def _bridge_owners(root: Path, v2_repository: Path | None) -> dict:
    """Read the native V2 owners once for both queue and Bridge checks."""
    if root.exists() and not root.is_dir():
        raise CutoverBlocked("bridge_state_root_invalid")

    native_jobs: dict[str, dict] = {}
    if v2_repository is not None and v2_repository.exists():
        db = _readonly(v2_repository)
        try:
            if "v2_records" not in _tables(db):
                raise CutoverBlocked("v2_direct_job_state_unreadable")
            for raw, in db.execute("SELECT payload FROM v2_records WHERE namespace='image_jobs'"):
                job = json.loads(raw)
                if not isinstance(job, dict) or not isinstance(job.get("job_id"), str):
                    raise ValueError()
                if job["job_id"] in native_jobs:
                    raise ValueError()
                native_jobs[job["job_id"]] = job
        except (sqlite3.Error, ValueError, TypeError):
            raise CutoverBlocked("v2_direct_job_state_unreadable") from None
        finally:
            db.close()
    return native_jobs


def list_unresolved_bridge_units(root: Path, v2_repository: Path | None = None,
                                 v1_database: Path | None = None, frozen_root: Path | None = None,
                                 v2_queue: Path | None = None) -> dict:
    """Report lifecycle metadata only. Never emit checkpoint or request payloads."""
    return _bridge_report(root, _bridge_owners(root, v2_repository), v1_database, frozen_root, v2_queue)


def _bridge_report(root, native_jobs, v1_database, frozen_root, v2_queue):
    units = []
    blocking_count = 0
    for path in sorted(root.glob("*/primary.sqlite3")) if root.exists() else ():
        db = _readonly(path)
        try:
            if "units" not in _tables(db):
                raise CutoverBlocked("bridge_ledger_unreadable")
            version = db.execute("PRAGMA data_version").fetchone()
            classes, owners = _api_batch_evidence(db, path, v1_database, native_jobs, frozen_root, v2_queue)
            for state, raw in db.execute("SELECT state,data FROM units"):
                data = json.loads(raw)
                if not isinstance(data, dict) or not isinstance(state, str):
                    raise ValueError()
                if _bridge_unit_is_terminal(state, data):
                    continue
                unit_id = data.get("unit_id")
                if not isinstance(unit_id, str):
                    unit_id = None
                job_id = unit_id.partition(":")[0] if unit_id and ":" in unit_id else unit_id
                native = owners.get(job_id) if path.parent.name == "v1" else native_jobs.get(job_id)
                classification = classes.get(unit_id) if state == "api_execution_unknown" else None
                if _terminal_unknown_v2_api_outcome(state, data, native):
                    classification = "terminal_unknown_api_outcome"
                blocks_cutover = classification is None
                blocking_count += blocks_cutover
                outputs = native.get("outputs") if isinstance(native, dict) else None
                error = native.get("error") if isinstance(native, dict) else None
                error_code = error.get("error_code", error.get("code")) if isinstance(error, dict) else None
                error_provider = error.get("provider") if isinstance(error, dict) else None
                provider_id = native.get("provider_id") if isinstance(native, dict) else None
                units.append({
                    "unit_id": unit_id,
                    "state": state,
                    "classification": classification or "unresolved_active_work",
                    "blocks_cutover": blocks_cutover,
                    "product": data.get("product") if isinstance(data.get("product"), str) else None,
                    "route": data.get("route") if isinstance(data.get("route"), str) else None,
                    "cancel_requested": data.get("cancel_requested") is True,
                    "cancel_reconciled": data.get("cancel_reconciled") is True,
                    "remote_task_present": isinstance(data.get("task_id"), str) and bool(data["task_id"]),
                    "receipt_present": isinstance(data.get("receipt_id"), str) and bool(data["receipt_id"]),
                    "bridge_image_metadata_present": isinstance(data.get("image"), dict),
                    "native_job_status": native.get("status") if isinstance(native, dict) else None,
                    "native_output_count": len(outputs) if isinstance(outputs, list) else None,
                    "native_provider_id": provider_id if isinstance(provider_id, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", provider_id) else None,
                    "native_error_code": error_code if isinstance(error_code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", error_code) else None,
                    "native_error_provider": error_provider if isinstance(error_provider, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", error_provider) else None,
                    "native_error_retryable": error.get("retryable") if isinstance(error, dict) and type(error.get("retryable")) is bool else None,
                    "native_created_at": native.get("created_at") if isinstance(native, dict) else None,
                    "native_updated_at": native.get("updated_at") if isinstance(native, dict) else None,
                })
            if classes and db.execute("PRAGMA data_version").fetchone() != version:
                raise CutoverBlocked("bridge_inventory_changed")
        except (sqlite3.Error, ValueError, TypeError):
            raise CutoverBlocked("bridge_ledger_unreadable") from None
        finally:
            db.close()

    units.sort(key=lambda item: (item["unit_id"] or "", item["state"]))
    return {"status": "listed", "unresolved_count": len(units),
            "blocking_count": blocking_count, "units": units}


def inspect_bridge_work(root: Path, frozen_root: Path | None = None,
                        v2_repository: Path | None = None, v1_database: Path | None = None,
                        v2_queue: Path | None = None) -> dict[str, int]:
    jobs = _bridge_owners(root, v2_repository)
    native_terminal = {k for k, job in jobs.items() if job.get("status") in {"completed", "failed", "cancelled"}}
    report = _bridge_report(root, jobs, v1_database, frozen_root, v2_queue)
    counts = {"bridge_unresolved_units": report["blocking_count"], "bridge_unresolved_frozen_jobs": 0,
              "v2_direct_active_jobs": len(jobs) - len(native_terminal),
              "bridge_terminal_unknown_api_outcomes": 0, "bridge_unpublished_api_checkpoints": 0}
    for unit in report["units"]:
        if unit["classification"] == "terminal_unpublished_api_checkpoint":
            counts["bridge_unpublished_api_checkpoints"] += 1
        elif unit["classification"] == "terminal_unknown_api_outcome":
            counts["bridge_terminal_unknown_api_outcomes"] += 1
    if frozen_root and frozen_root.exists():
        pending = set()
        for path in frozen_root.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(record, dict):
                    raise ValueError()
                # The same directory stores result caches; only request records
                # and their compact retirement tombstones carry job_id.
                if "request" not in record and "job_id" not in record:
                    continue
                if not isinstance(record.get("job_id"), str):
                    raise ValueError()
            except (ValueError, OSError):
                raise CutoverBlocked("bridge_frozen_request_unreadable") from None
            if record["job_id"] not in native_terminal:
                pending.add(record["job_id"])
        counts["bridge_unresolved_frozen_jobs"] = len(pending)
    return counts


class _TerminalScan:
    """Reuse only files fully read during this release, never application hints."""

    def __init__(self, directory: Path, jobs: Path):
        # This script also runs standalone from stdin for read-only diagnostics.
        # Only the opt-in release invocation needs this stdlib-only helper.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        try:
            from alchemy_creative_agent_3_0.app import terminal_jobs
        finally:
            sys.path.pop(0)

        self.index = terminal_jobs
        self.directory = directory
        self.jobs = jobs
        self.started = time.monotonic()
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or directory.resolve() != directory.absolute()
                or directory.resolve() == jobs.resolve()
                or (sys.platform == "linux" and (info.st_uid != os.geteuid() or info.st_mode & 0o077))):
            raise CutoverBlocked("v3_scan_directory_not_private")
        self.previous = self.index.read(self.directory)
        self.verified: set[bytes] = set()
        self.seen: dict[Path, bytes | None] = {}
        self.hits = 0
        self.parallel_pairs = 0

    def already_terminal(self, path: Path) -> bool:
        version = self.index.revision(path)
        self.seen[path] = version
        if version is None or version not in self.previous:
            return False
        self.verified.add(version)
        self.hits += 1
        return True

    def remember(self, path: Path, status: str) -> None:
        version = self.seen[path]
        if version is not None and status in self.index.TERMINAL:
            self.verified.add(version)

    def finish(self, *, idle: bool, seed: bool) -> dict:
        # A replace or arrival during a long pass must not yield a stale idle.
        if {p: self.index.revision(p) for p in self.jobs.glob("job_*.json")} != self.seen:
            raise CutoverBlocked("v3_job_catalog_changed_during_scan")
        cached = seeded = False
        if idle:
            cached = self.index.write(self.directory, self.verified)
            if seed and self.jobs.is_dir():
                seeded = self.index.write(self.jobs, self.verified)
        return {"decoded": len(self.seen) - self.hits, "reused": self.hits,
                "parallel_pairs": self.parallel_pairs,
                "cache_written": cached, "startup_seeded": seeded,
                "inventory_ms": round(1000 * (time.monotonic() - self.started))}


def _read_v3_record(path: Path, kind: str, container_started: datetime | None) -> tuple[int, int, int, str | None]:
    """Return counts and cache eligibility only. Never pass a payload across processes."""
    planning = 0
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise CutoverBlocked("v3_state_unreadable") from None
    if not isinstance(payload, dict):
        raise CutoverBlocked("v3_state_unreadable")
    metadata_value = payload.get("metadata")
    if metadata_value is not None and not isinstance(metadata_value, dict):
        raise CutoverBlocked("v3_project_metadata_unreadable")
    metadata = metadata_value if isinstance(metadata_value, dict) else {}
    operation = metadata.get("doc277_planning_current_operation")
    if operation is not None:
        if not isinstance(operation, dict) or not isinstance(operation.get("state"), str):
            raise CutoverBlocked("v3_planning_state_unreadable")
        operation_state = operation["state"].lower()
        if operation_state not in V3_PLANNING_STATES:
            raise CutoverBlocked("v3_planning_state_unknown")
        planning = int(operation_state == "planning")
    if kind != "job":
        return planning, 0, 0, None
    status = payload.get("status")
    if not isinstance(status, str):
        raise CutoverBlocked("v3_job_state_unreadable")
    normalized_status = status.lower()
    if normalized_status not in V3_KNOWN:
        raise CutoverBlocked("v3_job_state_unknown")
    if normalized_status == "planned":
        request = payload.get("request")
        request_metadata = request.get("metadata", {}) if isinstance(request, dict) else None
        if not isinstance(request_metadata, dict):
            raise CutoverBlocked("v3_job_request_state_unreadable")
        has_attempt_marker = any(
            marker in request_metadata
            for marker in ("background_generation_attempt_id", "background_generation_watchdog")
        )
        created_at = _parse_cutover_timestamp(payload.get("created_at"))
        if created_at is None:
            raise CutoverBlocked("v3_job_created_time_unreadable")
        # ProductJobRecord persists the canonical project scope in
        # request.metadata. Keep recognizing the legacy top-level
        # field too, so old or adapter-produced records fail closed.
        has_project_scope = (
            payload.get("project_id") is not None
            or request_metadata.get("project_id") is not None
        )
        active = (container_started is None or has_attempt_marker or has_project_scope
                  or created_at >= container_started)
        return planning, int(active), int(not active), None
    return planning, int(normalized_status in V3_ACTIVE), 0, status if operation is None else None


def _scan_pair_budget() -> int:
    """Limit two full decodes together. Leave room for live services and object expansion."""
    try:
        if len(os.sched_getaffinity(0)) < 2 or os.getloadavg()[0] > 2.5:
            return 0
        with open("/proc/meminfo", encoding="ascii") as stream:
            available = next(int(row.split()[1]) for row in stream if row.startswith("MemAvailable:"))
        return max(0, (available - 224 * 1024) * 1024 // 10)
    except (AttributeError, OSError, ValueError, StopIteration, IndexError):
        return 0


def _read_release_jobs(paths: list[Path], scan: _TerminalScan, container_started: datetime | None):
    # The CLI is single-threaded and has already closed both SQLite connections.
    # Size pairs before scheduling, never queue an entire directory of documents.
    import multiprocessing
    from bisect import bisect_right
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool

    pending = sorted((p.stat().st_size, p) for p in paths)
    try:
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("fork")) as pool:
            while pending:
                size, path = pending.pop()
                limit = _scan_pair_budget() - size if pending else 0
                partner = bisect_right(pending, limit, key=lambda entry: entry[0]) - 1
                if partner < 0:
                    yield path, _read_v3_record(path, "job", container_started)
                    continue
                _, other = pending.pop(partner)
                future = pool.submit(_read_v3_record, other, "job", container_started)
                first = _read_v3_record(path, "job", container_started)
                second = future.result()
                scan.parallel_pairs += 1
                yield path, first
                yield other, second
    except BrokenProcessPool:
        raise CutoverBlocked("v3_scan_helper_failed") from None


def inspect_active_work(
    v1_database: Path,
    v2_queue_database: Path,
    v3_projects: Path,
    *,
    v3_container_started_at: str | None = None,
    bridge_state_root: Path | None = None,
    bridge_frozen_root: Path | None = None,
    v2_repository: Path | None = None,
    v3_scan_dir: Path | None = None,
    seed_v3_recovery: bool = False,
    parallel_v3_scan: bool = False,
    stop_if_busy: bool = False,
) -> dict:
    scan = _TerminalScan(v3_scan_dir, v3_projects.parent / "v3_jobs") if v3_scan_dir else None
    container_started = _parse_cutover_timestamp(v3_container_started_at)
    if v3_container_started_at is not None and container_started is None:
        raise CutoverBlocked("v3_container_start_time_unreadable")
    counts = {"v1_active_jobs": 0, "v3_active_jobs": 0, "v3_planning_operations": 0,
              "v2_queued_or_running_tasks": 0, "v2_unexpired_generation_leases": 0,
              "lab_active_sessions": 0, "v3_preserved_planned_jobs": 0}
    v1 = _readonly(v1_database)
    try:
        if "v1_records" not in _tables(v1):
            raise CutoverBlocked("v1_repository_schema_missing")
        for (payload_text,) in v1.execute("SELECT payload FROM v1_records WHERE namespace='jobs'"):
            try:
                payload = json.loads(payload_text)
            except (TypeError, json.JSONDecodeError):
                raise CutoverBlocked("v1_job_state_unreadable") from None
            if not isinstance(payload, dict) or not isinstance(payload.get("status"), str):
                raise CutoverBlocked("v1_job_state_unreadable")
            status = payload["status"].lower()
            if status not in V1_KNOWN:
                raise CutoverBlocked("v1_job_state_unknown")
            counts["v1_active_jobs"] += status in V1_ACTIVE
        for (payload_text,) in v1.execute("SELECT payload FROM v1_records WHERE namespace='lab_sessions'"):
            try:
                payload = json.loads(payload_text)
            except (TypeError, json.JSONDecodeError):
                raise CutoverBlocked("lab_session_state_unreadable") from None
            if not isinstance(payload, dict) or not isinstance(payload.get("status"), str):
                raise CutoverBlocked("lab_session_state_unreadable")
            status = payload["status"].lower()
            if status not in LAB_KNOWN:
                raise CutoverBlocked("lab_session_state_unknown")
            counts["lab_active_sessions"] += status in LAB_ACTIVE
    finally:
        v1.close()

    v2 = _readonly(v2_queue_database)
    try:
        if "v2_tasks" not in _tables(v2):
            raise CutoverBlocked("v2_task_queue_schema_missing")
        for (raw_status,) in v2.execute("SELECT status FROM v2_tasks"):
            status = str(raw_status).lower()
            if status not in V2_KNOWN:
                raise CutoverBlocked("v2_task_state_unknown")
            counts["v2_queued_or_running_tasks"] += status in V2_ACTIVE
        if "resource_leases" in _tables(v2):
            columns = {str(row[1]) for row in v2.execute("PRAGMA table_info(resource_leases)")}
            if not {"namespace", "lease_until"}.issubset(columns):
                raise CutoverBlocked("v2_generation_lease_schema_unknown")
            counts["v2_unexpired_generation_leases"] = int(v2.execute(
                "SELECT COUNT(*) FROM resource_leases WHERE namespace='generation' AND lease_until>?",
                (time.time(),),
            ).fetchone()[0])
    finally:
        v2.close()

    # A release can stop on positive evidence of live work. Diagnostics still
    # collect the complete inventory. Only a complete scan can return idle.
    if stop_if_busy:
        for key, count in counts.items():
            if count:
                raise CutoverBlocked("busy_" + key)
    if not v3_projects.is_dir():
        raise CutoverBlocked("v3_projects_root_missing")
    for directory_name, kind in (("v3_projects", "project"), ("v3_jobs", "job")):
        root = v3_projects.parent / directory_name
        # Project timeline files are auxiliary. Never use them as project records.
        pattern = "project_*/project.json" if kind == "project" else "job_*.json"
        pending = [path for path in root.glob(pattern)
                   if not (scan is not None and kind == "job" and scan.already_terminal(path))]
        if parallel_v3_scan and scan is not None and kind == "job" and len(pending) > 1 and sys.platform == "linux":
            results = _read_release_jobs(pending, scan, container_started)
        else:
            results = ((path, _read_v3_record(path, kind, container_started)) for path in pending)
        for path, (planning, active_jobs, preserved, terminal) in results:
            if stop_if_busy and (planning or active_jobs):
                raise CutoverBlocked("busy_v3_planning" if planning else "busy_v3_job")
            counts["v3_planning_operations"] += planning
            counts["v3_active_jobs"] += active_jobs
            counts["v3_preserved_planned_jobs"] += preserved
            if scan is not None and terminal is not None:
                scan.remember(path, terminal)

    if bridge_state_root is not None:
        counts.update(inspect_bridge_work(
            bridge_state_root, bridge_frozen_root, v2_repository, v1_database, v2_queue_database,
        ))
    active = sum(value for key, value in counts.items()
                 if key not in {"v3_preserved_planned_jobs", "bridge_terminal_unknown_api_outcomes",
                                "bridge_unpublished_api_checkpoints"})
    result = {"status": "idle" if active == 0 else "blocked", "scope": "durable_active_work_inventory",
              "counts": counts, "active_work_items": active}
    if scan is not None:
        result["v3_scan"] = scan.finish(idle=active == 0, seed=seed_v3_recovery)
    return result


_V2_STORAGE_KEYS = (
    "V2_DATA_DIR", "V2_STORAGE_DIR", "V2_IMAGE_HISTORY_PATH", "V2_TASK_QUEUE_DB_PATH",
)
_V2_UNITS = ("alchemy-v2-api.service", "alchemy-v2-worker.service", "alchemy-v2-sync-worker.service")


def _canonical_absolute(value: str) -> str:
    path = Path(value)
    if not path.is_absolute():
        raise CutoverBlocked("v2_storage_root_not_absolute")
    return str(path.resolve(strict=False))


def verify_v2_storage_roots(
    expected_environment: dict[str, str],
    unit_configuration: dict[str, dict[str, list[str]]],
    process_environments: dict[str, dict[str, str]],
    allowed_drop_ins: dict[str, list[str]] | None = None,
    allowed_environment_files: dict[str, list[str]] | None = None,
) -> dict:
    """Require identical absolute roots in all running V2 services and known unit config."""
    result = verify_v2_storage_unit_roots(
        expected_environment, unit_configuration, allowed_drop_ins, allowed_environment_files,
    )
    expected = {key: _canonical_absolute(expected_environment[key]) for key in _V2_STORAGE_KEYS}
    for unit in _V2_UNITS:
        process_environment = process_environments[unit]
        if not all(key in process_environment for key in _V2_STORAGE_KEYS):
            raise CutoverBlocked("v2_process_storage_root_missing")
        actual = {key: _canonical_absolute(process_environment[key]) for key in _V2_STORAGE_KEYS}
        if actual != expected:
            raise CutoverBlocked("v2_process_storage_root_mismatch")
    return {**result, "processes_checked": len(_V2_UNITS)}


def verify_v2_storage_unit_roots(
    expected_environment: dict[str, str],
    unit_configuration: dict[str, dict[str, list[str]]],
    allowed_drop_ins: dict[str, list[str]] | None = None,
    allowed_environment_files: dict[str, list[str]] | None = None,
) -> dict:
    """Verify configured roots and file precedence before any service starts."""
    if set(expected_environment) != set(_V2_STORAGE_KEYS):
        raise CutoverBlocked("v2_storage_root_inventory_incomplete")
    for value in expected_environment.values():
        _canonical_absolute(value)
    if set(unit_configuration) != set(_V2_UNITS):
        raise CutoverBlocked("v2_storage_unit_inventory_incomplete")
    for unit in _V2_UNITS:
        config = unit_configuration[unit]
        env_files = [str(Path(item).resolve(strict=False)) for item in config.get("environment_files", [])]
        drop_ins = config.get("drop_in_paths", [])
        permitted_drop_ins = (allowed_drop_ins or {}).get(unit, [])
        permitted_env_files = (allowed_environment_files or {}).get(unit, ["/etc/alchemy/alchemy-v2.env"])
        permitted_env_files = [str(Path(item).resolve(strict=False)) for item in permitted_env_files]
        permitted_drop_ins = [str(Path(item).resolve(strict=False)) for item in permitted_drop_ins]
        if env_files != permitted_env_files or drop_ins != permitted_drop_ins:
            raise CutoverBlocked("v2_unit_environment_override_unknown")
    return {"status": "verified", "units_checked": len(_V2_UNITS), "root_keys_checked": len(_V2_STORAGE_KEYS)}


def read_v2_unit_configuration(unit_names: tuple[str, ...] = _V2_UNITS) -> dict[str, dict[str, list[str]]]:
    """Read systemd file precedence without requiring the unit to be running."""
    units: dict[str, dict[str, list[str]]] = {}
    for unit in unit_names:
        result = subprocess.run(
            ["systemctl", "show", unit, "--property=EnvironmentFiles", "--property=DropInPaths"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise CutoverBlocked("v2_systemd_inspection_failed")
        values: dict[str, list[str]] = {}
        for line in result.stdout.splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values.setdefault(key, []).append(value.strip())
        env_files = [
            part.split(" ", 1)[0]
            for raw_env_files in values.get("EnvironmentFiles", [])
            for part in raw_env_files.split()
            if part.startswith("/")
        ]
        drop_ins = [
            part
            for raw_drop_ins in values.get("DropInPaths", [])
            for part in raw_drop_ins.split()
            if part.startswith("/")
        ]
        units[unit] = {"environment_files": env_files, "drop_in_paths": drop_ins}
    return units


def estimate_cutover_space(
    *, databases: list[Path], sources: list[Path], index_growth_bytes: int,
    restore_temporary_bytes: int, reserve_bytes: int, verification_scratch_bytes: int = 0,
) -> dict[str, int]:
    """Compute required peak bytes; missing/unreadable inputs are not guessed."""
    if min(index_growth_bytes, restore_temporary_bytes, reserve_bytes, verification_scratch_bytes) < 0:
        raise CutoverBlocked("cutover_space_estimate_invalid")
    backup_bytes = 0
    for path in [*databases, *sources]:
        try:
            backup_bytes += path.stat().st_size
        except FileNotFoundError:
            continue
        except OSError:
            raise CutoverBlocked("cutover_space_input_unreadable") from None
    for database in databases:
        try:
            backup_bytes += Path(str(database) + "-wal").stat().st_size
        except FileNotFoundError:
            pass
        except OSError:
            raise CutoverBlocked("cutover_space_input_unreadable") from None
    backup_bytes = max(16 * 1024 * 1024, backup_bytes + backup_bytes // 4 + 16 * 1024 * 1024)
    required = backup_bytes + index_growth_bytes + restore_temporary_bytes + verification_scratch_bytes + reserve_bytes
    return {
        "backup_bytes": backup_bytes,
        "index_growth_bytes": index_growth_bytes,
        "restore_temporary_bytes": restore_temporary_bytes,
        "verification_scratch_bytes": verification_scratch_bytes,
        "reserve_bytes": reserve_bytes,
        "required_backup_bytes": backup_bytes + reserve_bytes,
        "required_data_bytes": index_growth_bytes + restore_temporary_bytes + verification_scratch_bytes + reserve_bytes,
        "required_bytes": required,
    }


def estimate_cutover_space_from_files(databases: list[Path], sources: list[Path], reserve_bytes: int) -> dict:
    database_footprint = 0
    largest_database = 0
    source_footprint = 0
    for database in databases:
        size = 0
        for path in (database, Path(str(database) + "-wal")):
            try:
                size += path.stat().st_size
            except FileNotFoundError:
                continue
            except OSError:
                raise CutoverBlocked("cutover_space_input_unreadable") from None
        database_footprint += size
        largest_database = max(largest_database, size)
    for source in sources:
        try:
            source_footprint += source.stat().st_size
        except FileNotFoundError:
            continue
        except OSError:
            raise CutoverBlocked("cutover_space_input_unreadable") from None
    # The read projections duplicate row-level metadata/payloads. Use a
    # deliberately high multiplier; this is a conservative planning estimate,
    # not a mathematical upper bound. Unreadable inputs fail closed.
    index_growth = max(16 * 1024 * 1024, database_footprint * 2 + source_footprint * 4)
    verification_scratch = max(16 * 1024 * 1024, source_footprint * 2)
    return estimate_cutover_space(
        databases=databases, sources=sources, index_growth_bytes=index_growth,
        restore_temporary_bytes=largest_database, reserve_bytes=reserve_bytes,
        verification_scratch_bytes=verification_scratch,
    )


def read_v2_process_configuration(unit_names: tuple[str, ...] = _V2_UNITS) -> tuple[dict, dict]:
    """Read non-secret systemd properties and only V2 storage keys from /proc."""
    units = read_v2_unit_configuration(unit_names)
    processes: dict[str, dict[str, str]] = {}
    for unit in unit_names:
        result = subprocess.run(
            ["systemctl", "show", unit, "--property=MainPID"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise CutoverBlocked("v2_systemd_inspection_failed")
        values = {}
        for line in result.stdout.splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values[key] = value.strip()
        pid = values.get("MainPID", "")
        if not pid.isdecimal() or pid == "0":
            raise CutoverBlocked("v2_process_not_running")
        try:
            raw = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
        except OSError:
            raise CutoverBlocked("v2_process_environment_unavailable") from None
        environment = {}
        for entry in raw:
            key, separator, value = entry.partition(b"=")
            if separator and key.decode(errors="ignore") in _V2_STORAGE_KEYS:
                environment[key.decode()] = value.decode(errors="strict")
        processes[unit] = environment
    return units, processes


def _read_simple_environment_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        raise CutoverBlocked("v2_environment_file_unreadable") from None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition("=")
        if not separator:
            raise CutoverBlocked("v2_environment_file_invalid")
        key = key.strip()
        if key in _V2_STORAGE_KEYS:
            if key in values:
                raise CutoverBlocked("v2_environment_file_duplicate_root")
            values[key] = value.strip().strip('"').strip("'")
    return values


def verify_live_v2_storage_roots(environment_file: Path, expected_environment: dict[str, str]) -> dict:
    file_values = _read_simple_environment_file(environment_file)
    if set(file_values) != set(_V2_STORAGE_KEYS):
        raise CutoverBlocked("v2_environment_file_root_inventory_incomplete")
    expected = {key: _canonical_absolute(expected_environment[key]) for key in _V2_STORAGE_KEYS}
    configured = {key: _canonical_absolute(file_values[key]) for key in _V2_STORAGE_KEYS}
    if configured != expected:
        raise CutoverBlocked("v2_environment_file_root_mismatch")
    units, processes = read_v2_process_configuration()
    return verify_v2_storage_roots(expected, units, processes)


def verify_live_v2_storage_unit_roots(
    environment_file: Path, expected_environment: dict[str, str],
    runtime_drop_in: str | None = None, runtime_env_path: str | None = None,
) -> dict:
    file_values = _read_simple_environment_file(environment_file)
    if set(file_values) != set(_V2_STORAGE_KEYS):
        raise CutoverBlocked("v2_environment_file_root_inventory_incomplete")
    expected = {key: _canonical_absolute(expected_environment[key]) for key in _V2_STORAGE_KEYS}
    configured = {key: _canonical_absolute(file_values[key]) for key in _V2_STORAGE_KEYS}
    if configured != expected:
        raise CutoverBlocked("v2_environment_file_root_mismatch")
    if bool(runtime_drop_in) != bool(runtime_env_path):
        raise CutoverBlocked("v2_cutover_environment_file_missing")
    allowed_drop_ins = None
    allowed_environment_files = None
    if runtime_drop_in and runtime_env_path:
        verify_v2_api_runtime_contract(Path(runtime_env_path), Path(runtime_drop_in))
        allowed_drop_ins = {"alchemy-v2-api.service": [runtime_drop_in]}
        allowed_environment_files = {
            "alchemy-v2-api.service": [str(environment_file), runtime_env_path],
        }
    units = read_v2_unit_configuration()
    return verify_v2_storage_unit_roots(
        expected, units, allowed_drop_ins=allowed_drop_ins,
        allowed_environment_files=allowed_environment_files,
    )


def verify_live_v2_storage_roots_with_api_runtime_contract(
    environment_file: Path, expected_environment: dict[str, str], runtime_drop_in: str, runtime_env_path: str,
) -> dict:
    file_values = _read_simple_environment_file(environment_file)
    if set(file_values) != set(_V2_STORAGE_KEYS):
        raise CutoverBlocked("v2_environment_file_root_inventory_incomplete")
    expected = {key: _canonical_absolute(expected_environment[key]) for key in _V2_STORAGE_KEYS}
    configured = {key: _canonical_absolute(file_values[key]) for key in _V2_STORAGE_KEYS}
    if configured != expected:
        raise CutoverBlocked("v2_environment_file_root_mismatch")
    units, processes = read_v2_process_configuration()
    allowed = {"alchemy-v2-api.service": [runtime_drop_in]}
    env_files = {"alchemy-v2-api.service": ["/etc/alchemy/alchemy-v2.env", runtime_env_path]}
    return verify_v2_storage_roots(
        expected, units, processes, allowed_drop_ins=allowed, allowed_environment_files=env_files,
    )


def verify_v2_api_side_effects_disabled(environment: dict[str, str]) -> dict:
    keys = (
        "V2_TASK_QUEUE_INLINE_WORKER_ENABLED", "V2_SYNC_GITHUB_ON_STARTUP",
        "V2_ENABLE_REMOTE_GITHUB_SYNC",
    )
    if any(key not in environment for key in keys):
        raise CutoverBlocked("v2_api_side_effect_setting_missing")
    if any(environment[key].strip().lower() not in {"0", "false", "no", "off"} for key in keys):
        raise CutoverBlocked("v2_api_background_writer_enabled")
    return {"status": "verified", "settings_checked": len(keys)}


def verify_v2_api_runtime_contract(environment_file: Path, drop_in: Path) -> dict:
    expected_flags = {
        "V2_TASK_QUEUE_INLINE_WORKER_ENABLED": "false",
        "V2_SYNC_GITHUB_ON_STARTUP": "false",
        "V2_ENABLE_REMOTE_GITHUB_SYNC": "false",
    }
    try:
        lines = [line.strip() for line in environment_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        drop_lines = [line.strip() for line in drop_in.read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError:
        raise CutoverBlocked("v2_api_runtime_contract_unreadable") from None
    parsed: dict[str, str] = {}
    for line in lines:
        key, separator, value = line.partition("=")
        if not separator or key in parsed:
            raise CutoverBlocked("v2_api_runtime_contract_invalid")
        parsed[key] = value
    if parsed != expected_flags:
        raise CutoverBlocked("v2_api_runtime_contract_invalid")
    expected_drop_lines = ["[Service]", f"EnvironmentFile={environment_file}"]
    if drop_lines != expected_drop_lines:
        raise CutoverBlocked("v2_api_runtime_contract_invalid")
    return {"status": "verified", "settings_checked": len(expected_flags)}


def read_process_environment(pid: int) -> dict[str, str]:
    try:
        entries = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    except OSError:
        raise CutoverBlocked("v2_process_environment_unavailable") from None
    values = {}
    for entry in entries:
        key, separator, value = entry.partition(b"=")
        if separator:
            values[key.decode(errors="ignore")] = value.decode(errors="strict")
    return values


def _within(path: Path, roots: list[Path]) -> bool:
    resolved = path.resolve()
    return any(resolved == root.resolve() or root.resolve() in resolved.parents for root in roots)


def _original_file_metadata(path: Path) -> dict:
    try:
        details = path.stat(follow_symlinks=False)
    except OSError:
        raise CutoverBlocked("backup_source_metadata_unavailable") from None
    if not stat.S_ISREG(details.st_mode):
        raise CutoverBlocked("backup_source_not_regular_file")
    return {"uid": int(details.st_uid), "gid": int(details.st_gid), "mode": stat.S_IMODE(details.st_mode)}


def _apply_file_metadata(path: Path, metadata: dict) -> None:
    uid, gid, mode = metadata.get("uid"), metadata.get("gid"), metadata.get("mode")
    if (not isinstance(uid, int) or isinstance(uid, bool) or uid < 0 or
            not isinstance(gid, int) or isinstance(gid, bool) or gid < 0 or
            not isinstance(mode, int) or isinstance(mode, bool) or mode < 0 or mode > 0o7777):
        raise CutoverBlocked("backup_manifest_metadata_invalid")
    try:
        if hasattr(os, "chown"):
            os.chown(path, uid, gid, follow_symlinks=False)
        elif os.name != "nt":
            raise CutoverBlocked("restore_owner_metadata_unsupported")
        if os.name == "nt":
            os.chmod(path, mode)
        else:
            os.chmod(path, mode, follow_symlinks=False)
        observed = path.stat(follow_symlinks=False)
    except (OSError, NotImplementedError):
        raise CutoverBlocked("restore_file_metadata_failed") from None
    if stat.S_IMODE(observed.st_mode) != mode:
        raise CutoverBlocked("restore_file_mode_mismatch")
    if os.name != "nt" and (int(observed.st_uid) != uid or int(observed.st_gid) != gid):
        raise CutoverBlocked("restore_file_owner_mismatch")


def verify_v2_write_access(directories: list[Path], databases: list[Path], append_files: list[Path]) -> dict:
    checked_directories = 0
    checked_databases = 0
    checked_append_files = 0
    for directory in directories:
        if not directory.is_dir():
            raise CutoverBlocked("write_probe_directory_missing")
        descriptor, probe_name = tempfile.mkstemp(prefix=".alchemy-write-check-", dir=directory)
        os.close(descriptor)
        Path(probe_name).unlink()
        checked_directories += 1
    for database in databases:
        if not database.is_file():
            raise CutoverBlocked("write_probe_database_missing")
        connection = None
        try:
            uri = database.resolve().as_uri() + "?mode=rw"
            connection = sqlite3.connect(uri, uri=True, timeout=1.0, isolation_level=None)
            connection.execute("BEGIN IMMEDIATE")
            probe_table = f"__alchemy_cutover_probe_{uuid.uuid4().hex}"
            connection.execute(f'CREATE TABLE "{probe_table}" (value INTEGER NOT NULL)')
            connection.execute(f'INSERT INTO "{probe_table}" (value) VALUES (1)')
            connection.execute("ROLLBACK")
            residue = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (probe_table,),
            ).fetchone()
            if residue is not None:
                raise CutoverBlocked("write_probe_database_rollback_failed")
        except (sqlite3.Error, OSError):
            if connection is not None and connection.in_transaction:
                try:
                    connection.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            raise CutoverBlocked("write_probe_database_unwritable") from None
        finally:
            if connection is not None:
                connection.close()
        checked_databases += 1
    for source in append_files:
        if not source.exists():
            continue
        try:
            details = source.stat(follow_symlinks=False)
            if not stat.S_ISREG(details.st_mode):
                raise CutoverBlocked("write_probe_append_file_not_regular")
            descriptor = os.open(source, os.O_WRONLY | os.O_APPEND)
            os.close(descriptor)
        except OSError:
            raise CutoverBlocked("write_probe_append_file_unwritable") from None
        checked_append_files += 1
    return {"status": "verified", "directories": checked_directories,
            "databases": checked_databases, "append_files": checked_append_files}


def create_backup(backup_dir: Path, roots: list[Path], databases: list[Path], sources: list[Path]) -> dict:
    backup_dir = backup_dir.resolve()
    if backup_dir.exists():
        raise CutoverBlocked("backup_destination_already_exists")
    if not roots or any(not root.is_dir() for root in roots):
        raise CutoverBlocked("backup_root_missing")
    backup_dir.mkdir(mode=0o700, parents=True)
    _private_mode(backup_dir, 0o700)
    records = []
    try:
        seen: set[Path] = set()
        for index, database in enumerate(databases):
            path = database.resolve()
            if path in seen:
                continue
            seen.add(path)
            if not _within(path, roots):
                raise CutoverBlocked("database_outside_allowed_roots")
            existed = path.is_file()
            item = {"kind": "sqlite", "path": str(path), "existed": existed}
            if existed:
                item["metadata"] = _original_file_metadata(path)
                target = backup_dir / f"sqlite-{index:04d}.db"
                source = _readonly(path)
                try:
                    destination = sqlite3.connect(target)
                    try:
                        source.backup(destination)
                        check = destination.execute("PRAGMA quick_check").fetchone()
                        if not check or check[0] != "ok":
                            raise CutoverBlocked("sqlite_backup_quick_check_failed")
                    finally:
                        destination.close()
                finally:
                    source.close()
                _private_mode(target, 0o600)
                item.update({"backup": target.name})
            records.append(item)

        for index, source_path in enumerate(sources):
            path = source_path.resolve()
            if not _within(path, roots):
                raise CutoverBlocked("source_outside_allowed_roots")
            existed = path.is_file()
            item = {"kind": "source", "path": str(path), "existed": existed}
            if existed:
                item["metadata"] = _original_file_metadata(path)
                target = backup_dir / f"source-{index:04d}-{path.name}"
                shutil.copy2(path, target)
                _private_mode(target, 0o600)
                item.update({"backup": target.name})
            records.append(item)

        manifest = {"schema_version": 2, "restore_scope": "pre_candidate_writer_start_only",
                    "allowed_roots": [str(root.resolve()) for root in roots], "records": records}
        manifest_path = backup_dir / "manifest.json"
        temporary = backup_dir / "manifest.json.tmp"
        temporary.write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
        _private_mode(temporary, 0o600)
        os.replace(temporary, manifest_path)
        return {"status": "backed_up", "database_count": sum(item["kind"] == "sqlite" for item in records),
                "source_count": sum(item["kind"] == "source" for item in records)}
    except Exception:
        # Keep partial evidence for operator inspection; do not silently remove it.
        raise


def restore_backup(manifest_path: Path, roots: list[Path]) -> dict:
    manifest_path = manifest_path.resolve()
    backup_dir = manifest_path.parent
    if not _within(manifest_path, [backup_dir]) or not manifest_path.is_file():
        raise CutoverBlocked("backup_manifest_missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 2 or manifest.get("restore_scope") != "pre_candidate_writer_start_only":
        raise CutoverBlocked("backup_manifest_invalid")
    declared_roots = [Path(value).resolve() for value in manifest.get("allowed_roots", [])]
    if {str(root) for root in declared_roots} != {str(root.resolve()) for root in roots}:
        raise CutoverBlocked("backup_roots_mismatch")
    restored = 0
    for item in manifest.get("records", []):
        target = Path(item["path"]).resolve()
        if not _within(target, roots):
            raise CutoverBlocked("restore_path_outside_allowed_roots")
        if not item.get("existed"):
            if target.exists():
                target.unlink()
            if item.get("kind") == "sqlite":
                for suffix in ("-wal", "-shm", "-journal"):
                    sidecar = Path(str(target) + suffix)
                    if not _within(sidecar, roots):
                        raise CutoverBlocked("restore_path_outside_allowed_roots")
                    sidecar.unlink(missing_ok=True)
        else:
            backup = (backup_dir / item["backup"]).resolve()
            if backup.parent != backup_dir or not backup.is_file():
                raise CutoverBlocked("backup_file_missing")
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".cutover-restore-tmp")
            shutil.copy2(backup, temporary)
            _apply_file_metadata(temporary, item.get("metadata", {}))
            os.replace(temporary, target)
            if item["kind"] == "sqlite":
                for suffix in ("-wal", "-shm", "-journal"):
                    Path(str(target) + suffix).unlink(missing_ok=True)
                connection = _readonly(target)
                try:
                    check = connection.execute("PRAGMA quick_check").fetchone()
                    if not check or check[0] != "ok":
                        raise CutoverBlocked("restored_sqlite_quick_check_failed")
                finally:
                    connection.close()
        restored += 1
    return {"status": "restored", "record_count": restored}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect = subparsers.add_parser("inspect-active-work")
    inspect.add_argument("--v1-database", required=True, type=Path)
    inspect.add_argument("--v2-queue-database", required=True, type=Path)
    inspect.add_argument("--v3-projects-root", required=True, type=Path)
    inspect.add_argument("--v3-container-started-at", required=True)
    inspect.add_argument("--v3-scan-dir", type=Path, help="New private scratch directory for one release only")
    inspect.add_argument("--parallel-v3-scan", action="store_true", help="Allow one bounded decoder for this release")
    inspect.add_argument("--stop-if-busy", action="store_true", help="Block immediately on positive evidence of work")
    inspect.add_argument("--seed-v3-recovery", action="store_true", help="Publish hints after fencing all writers")
    inspect.add_argument("--bridge-state-root", type=Path)
    inspect.add_argument("--bridge-frozen-root", type=Path)
    inspect.add_argument("--v2-repository", type=Path)
    list_api_unknown = subparsers.add_parser("list-v2-api-unknown-job-ids")
    list_api_unknown.add_argument("--bridge-state-root", required=True, type=Path)
    list_bridge_units = subparsers.add_parser("list-unresolved-bridge-units")
    list_bridge_units.add_argument("--bridge-state-root", required=True, type=Path)
    list_bridge_units.add_argument("--v2-repository", type=Path)
    list_bridge_units.add_argument("--v1-database", type=Path)
    list_bridge_units.add_argument("--bridge-frozen-root", type=Path)
    list_bridge_units.add_argument("--v2-queue-database", type=Path)
    bridge_paths = subparsers.add_parser("verify-bridge-storage-configuration")
    bridge_paths.add_argument("--v1-environment", required=True, type=Path)
    bridge_paths.add_argument("--v2-environment", required=True, type=Path)
    bridge_paths.add_argument("--release-root", action="append", default=[], type=Path)
    bridge_runtime = subparsers.add_parser("verify-bridge-runtime")
    bridge_runtime.add_argument("--control-path", required=True, type=Path)
    bridge_runtime.add_argument("--state-root", required=True, type=Path)
    bridge_runtime.add_argument("--pid", required=True, action="append", type=int)
    verify_v3_roots = subparsers.add_parser("verify-v3-storage-roots")
    verify_v3_roots.add_argument("--v1-media-root", required=True, type=Path)
    verify_v3_roots.add_argument("--bootstrap-env-file", required=True, type=Path)
    roots = subparsers.add_parser("verify-v2-storage-roots")
    roots.add_argument("--environment-file", required=True, type=Path)
    roots.add_argument("--data-dir", required=True)
    roots.add_argument("--storage-dir", required=True)
    roots.add_argument("--history-path", required=True)
    roots.add_argument("--queue-db", required=True)
    roots.add_argument("--allow-api-drop-in", type=str)
    roots.add_argument("--allow-api-environment-file", type=str)
    api_flags = subparsers.add_parser("verify-v2-api-no-background-writers")
    api_flags.add_argument("--pid", required=True, type=int)
    unit_roots = subparsers.add_parser("verify-v2-storage-unit-roots")
    unit_roots.add_argument("--environment-file", required=True, type=Path)
    unit_roots.add_argument("--data-dir", required=True)
    unit_roots.add_argument("--storage-dir", required=True)
    unit_roots.add_argument("--history-path", required=True)
    unit_roots.add_argument("--queue-db", required=True)
    unit_roots.add_argument("--allow-api-drop-in", type=str)
    unit_roots.add_argument("--allow-api-environment-file", type=str)
    api_override = subparsers.add_parser("verify-v2-api-runtime-contract")
    api_override.add_argument("--environment-file", required=True, type=Path)
    api_override.add_argument("--drop-in", required=True, type=Path)
    backup = subparsers.add_parser("backup")
    backup.add_argument("--backup-dir", required=True, type=Path)
    backup.add_argument("--allowed-root", action="append", required=True, type=Path)
    backup.add_argument("--database", action="append", default=[], type=Path)
    backup.add_argument("--source", action="append", default=[], type=Path)
    estimate = subparsers.add_parser("estimate-space")
    estimate.add_argument("--inventory-file", required=True, type=Path)
    estimate.add_argument("--source", action="append", default=[], type=Path)
    estimate.add_argument("--reserve-bytes", required=True, type=int)
    restore = subparsers.add_parser("restore")
    restore.add_argument("--manifest", required=True, type=Path)
    restore.add_argument("--allowed-root", action="append", required=True, type=Path)
    write_probe = subparsers.add_parser("verify-v2-write-access")
    write_probe.add_argument("--directory", action="append", default=[], type=Path)
    write_probe.add_argument("--sqlite-db", action="append", default=[], type=Path)
    write_probe.add_argument("--append-file", action="append", default=[], type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "list-v2-api-unknown-job-ids":
            result = {"status": "listed", "job_ids": list_v2_api_unknown_job_ids(args.bridge_state_root)}
        elif args.command == "list-unresolved-bridge-units":
            result = list_unresolved_bridge_units(args.bridge_state_root, args.v2_repository,
                                                  args.v1_database, args.bridge_frozen_root, args.v2_queue_database)
        elif args.command == "inspect-active-work":
            result = inspect_active_work(
                args.v1_database,
                args.v2_queue_database,
                args.v3_projects_root,
                v3_container_started_at=args.v3_container_started_at,
                bridge_state_root=args.bridge_state_root,
                bridge_frozen_root=args.bridge_frozen_root,
                v2_repository=args.v2_repository,
                v3_scan_dir=args.v3_scan_dir,
                seed_v3_recovery=args.seed_v3_recovery,
                parallel_v3_scan=args.parallel_v3_scan,
                stop_if_busy=args.stop_if_busy,
            )
        elif args.command == "verify-bridge-runtime":
            result = verify_bridge_runtime(json.load(sys.stdin), [read_process_environment(pid) for pid in args.pid],
                                           args.control_path, args.state_root)
        elif args.command == "verify-bridge-storage-configuration":
            result = verify_bridge_storage_configuration(args.v1_environment, args.v2_environment, tuple(args.release_root))
        elif args.command == "verify-v3-storage-roots":
            try:
                container_inspect = json.load(sys.stdin)
            except (OSError, json.JSONDecodeError):
                raise CutoverBlocked("v3_container_inspect_invalid") from None
            result = verify_v3_storage_roots(
                container_inspect, args.v1_media_root, args.bootstrap_env_file
            )
        elif args.command == "verify-v2-storage-roots":
            expected_roots = {
                "V2_DATA_DIR": args.data_dir,
                "V2_STORAGE_DIR": args.storage_dir,
                "V2_IMAGE_HISTORY_PATH": args.history_path,
                "V2_TASK_QUEUE_DB_PATH": args.queue_db,
            }
            if args.allow_api_drop_in:
                if not args.allow_api_environment_file:
                    raise CutoverBlocked("v2_cutover_environment_file_missing")
                result = verify_live_v2_storage_roots_with_api_runtime_contract(
                    args.environment_file, expected_roots, args.allow_api_drop_in,
                    args.allow_api_environment_file,
                )
            else:
                result = verify_live_v2_storage_roots(args.environment_file, expected_roots)
        elif args.command == "verify-v2-api-no-background-writers":
            result = verify_v2_api_side_effects_disabled(read_process_environment(args.pid))
        elif args.command == "verify-v2-storage-unit-roots":
            expected_roots = {
                "V2_DATA_DIR": args.data_dir,
                "V2_STORAGE_DIR": args.storage_dir,
                "V2_IMAGE_HISTORY_PATH": args.history_path,
                "V2_TASK_QUEUE_DB_PATH": args.queue_db,
            }
            result = verify_live_v2_storage_unit_roots(
                args.environment_file, expected_roots, args.allow_api_drop_in,
                args.allow_api_environment_file,
            )
        elif args.command == "verify-v2-api-runtime-contract":
            result = verify_v2_api_runtime_contract(args.environment_file, args.drop_in)
        elif args.command == "estimate-space":
            if args.reserve_bytes <= 0:
                raise CutoverBlocked("cutover_space_reserve_invalid")
            try:
                databases = [Path(value.decode()) for value in args.inventory_file.read_bytes().split(b"\0") if value]
            except OSError:
                raise CutoverBlocked("cutover_space_inventory_unreadable") from None
            result = {"status": "estimated", **estimate_cutover_space_from_files(databases, args.source, args.reserve_bytes)}
        elif args.command == "backup":
            result = create_backup(args.backup_dir, args.allowed_root, args.database, args.source)
        elif args.command == "verify-v2-write-access":
            result = verify_v2_write_access(args.directory, args.sqlite_db, args.append_file)
        else:
            result = restore_backup(args.manifest, args.allowed_root)
        print(json.dumps(result, separators=(",", ":")))
        return 0 if result.get("status") in {"idle", "backed_up", "restored", "estimated", "verified", "listed"} else 2
    except (CutoverBlocked, OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        # Keep output suitable for deployment logs and omit paths/payloads.
        reason = str(exc) if isinstance(exc, CutoverBlocked) else type(exc).__name__
        print(json.dumps({"status": "blocked", "reason": reason}, separators=(",", ":")))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
