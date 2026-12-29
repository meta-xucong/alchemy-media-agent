from pathlib import Path
import subprocess
import sys
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "scripts/vps_release_tasks.sh"
WORKFLOW = ROOT / ".github/workflows/guarded-vps-activate.yml"
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="VPS runs Bash on Linux")


def run(tmp_path, body):
    return subprocess.run(["bash", "-Eeuo", "pipefail", "-c", 'source "$1"\n' + body, "test", str(TASKS)],
                          cwd=tmp_path, capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("failure", ["left", "right", "both", "neither"])
def test_pair_joins_both_sides_before_recovery_or_next_phase(tmp_path, failure):
    proc = run(tmp_path, 'failure=' + failure + '\n' + """
        trap 'touch premature' ERR
        release_pair_allowed() { return 0; }
        branch() {
          touch "$1.started"
          local i
          for i in {1..100}; do
            if [ -f "$2.started" ]; then break; fi
            sleep .02
          done
          test -f "$2.started" || return 91
          if [ "$1" = left ]; then sleep .05; fi
          touch "$1.finished"
          [ "$failure" != "$1" ] && [ "$failure" != both ]
        }
        left() { branch left right; }
        right() { branch right left; }
        if run_release_pair test left right; then
          touch next
        else
          touch recover
        fi
        test -f left.finished && test -f right.finished
    """)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    assert not (tmp_path / "premature").exists()
    assert (tmp_path / "recover").exists() == (failure != "neither")
    assert (tmp_path / "next").exists() == (failure == "neither")


def test_serial_fallback_is_ordered_and_stops_on_failure(tmp_path):
    proc = run(tmp_path, """
        release_pair_allowed() { return 1; }
        left() { echo one >>log; }
        right() { echo two >>log; }
        run_release_pair test left right
        left() { echo stop >>log; return 9; }
        run_release_pair test left right
    """)
    assert proc.returncode != 0
    assert (tmp_path / "log").read_text().splitlines() == ["one", "two", "stop"]


@pytest.mark.parametrize("conflict", ["none", "directory", "symlink", "hardlink", "alias"])
def test_index_pair_requires_independent_stores(tmp_path, conflict):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "repository.sqlite3").touch()
    target = b / "image_history_index.sqlite3"
    if conflict == "directory":
        b = a
    elif conflict == "symlink":
        target.symlink_to(a / "repository.sqlite3")
    elif conflict == "hardlink":
        target.hardlink_to(a / "repository.sqlite3")
    elif conflict == "alias":
        (tmp_path / "link").symlink_to(a, target_is_directory=True)
        b = tmp_path / "link"
    proc = run(tmp_path, f"""
        v1_media="{a}"
        v2_data="{b}"
        v2_storage="$v2_data"
        v2_history_dir="$v2_data"
        v2_history_path="$v2_data/image_history.jsonl"
        v2_queue_db="$v2_data/task_queue.sqlite3"
        release_indexes_independent
    """)
    assert (proc.returncode == 0) == (conflict == "none"), proc.stderr


def test_script_orders_pairs_before_admission_and_keeps_all_guards():
    raw = WORKFLOW.read_text(encoding="utf-8")
    script = textwrap.dedent(raw.split("<<'REMOTE_SCRIPT'\n")[1].split("          REMOTE_SCRIPT")[0])
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)
    subprocess.run(["bash", "-n", str(TASKS)], check=True)
    phases = [
        "inspect_active_work || stop_pre durable_work_changed_while_fencing",
        "backup_stores || stop_pre", "prepare_and_verify_target_indexes || stop_pre",
        "candidate_services_started=1", "candidate_v2_api_background_writer_enabled",
        "candidate_env_not_bound", "run_release_pair runtime", "run_release_pair history",
        "started_before_admission", "run_release_pair consumers",
        "candidate_v2_storage_roots_unverified", "bridge_runtime_paths_unverified",
        "candidate_v2_api_background_writer_enabled_after_admission", "tw1_origin_changed_before_admission",
        "rm -f \"$maintenance_flag\" || fail_post public_gate_open_failed",
    ]
    positions = [script.index(phase) for phase in phases]
    assert positions == sorted(positions)
    assert "run_release_pair indexes" in script
    assert script.count("inspect_active_work || stop_pre") == 4
    assert "candidate_services_started" in script.split("rollback() {")[1].split("restore \\")[0]
    assert "verify_v2_unit_contract || fail_post" in script
    assert 'headers={"X-Alchemy-Readiness": "face-integrity"}' in script
    assert "sys.exit(0 if conn.getresponse().status == 204 else 1)" in script
    assert "face_gate_not_enabled >&2; return 1" in script
    assert script.count("review_withheld_face_integrity") >= 2
