#!/usr/bin/env bash
# Helpers for the guarded activation shell. Only the parent owns rollback,
# the admission flag and release state. Branches must check their own exits.

release_indexes_independent() {
  python3 -IB - "$v1_media" "$v2_data" "$v2_storage" "$v2_history_dir" "$v2_history_path" "$v2_queue_db" <<'PY'
from pathlib import Path
import stat
import sys

one, two, storage, history, source, queue = map(Path, sys.argv[1:])
for root in (one, two, storage, history, queue.parent):
    if not root.is_dir() or root.resolve(strict=True) != root:
        sys.exit(1)
    if root != one and (one in root.parents or root in one.parents):
        sys.exit(1)
if any(one.samefile(root) for root in (two, storage, history, queue.parent)):
    sys.exit(1)
paths = [one / "repository.sqlite3", one / "history/outputs.jsonl",
         one / "favorites/image_favorites.json", source, queue,
         two / "image_favorites.json", two / "image_favorites.sqlite3",
         history / "image_history_index.sqlite3"]
for path in paths:
    if path.resolve() != path:
        sys.exit(1)
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            info = Path(str(path) + suffix).lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            sys.exit(1)
PY
}

release_pair_allowed() {
  local phase="$1"
  [ "$(nproc)" -ge 2 ] || return 1
  awk '/^MemAvailable:/ {ok = $2 >= 524288} END {exit !ok}' /proc/meminfo || return 1
  awk 'NR == 1 {ok = $1 + 0 <= 2.5} END {exit !ok}' /proc/loadavg || return 1
  case "$phase" in
    indexes|history) release_indexes_independent ;;
    runtime|consumers) return 0 ;;
    *) return 1 ;;
  esac
}

release_task() {
  local task="$1" rc=0 started finished unused
  read -r started unused </proc/uptime || return 1
  "$task" || rc=$?
  read -r finished unused </proc/uptime || return 1
  printf 'RELEASE_TASK name=%s start=%s end=%s status=%s\n' "$task" "$started" "$finished" "$rc"
  return "$rc"
}

run_release_pair() {
  local phase="$1" first="$2" second="$3" pid left=0 right=0
  if ! release_pair_allowed "$phase"; then
    printf 'RELEASE_PAIR phase=%s mode=serial\n' "$phase"
    release_task "$first" || return 1
    release_task "$second"
    return $?
  fi
  printf 'RELEASE_PAIR phase=%s mode=parallel\n' "$phase"
  # No background failure may run the parent's traps or restore stores
  # while a sibling is still writing. Join even if the foreground task failed.
  (trap - ERR EXIT; release_task "$first" || exit $?) &
  pid=$!
  release_task "$second" || right=$?
  wait "$pid" || left=$?
  [ "$left" -eq 0 ] && [ "$right" -eq 0 ]
}
