#!/usr/bin/env python3
"""Catch up after a skipped post-release cleanup. No deployment or service changes."""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
import stat
import sys
import tempfile

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import vps_prune_backup_snapshots as guard


LOCK = Path('/run/lock/alchemy-media-agent-release.lock')
MAINTENANCE = Path('/etc/alchemy/alchemy-media-agent-maintenance')
SOURCE = Path('/mnt/alchemy-data/alchemy-release-backups')
MOUNT_CHECK = Path(__file__).resolve().parents[1] / 'ops/vps-release/verify-backup-mount.sh'
CONTRACT = {'alchemy-v2.env', 'alchemy-v2-api.service', 'alchemy-v2-worker.service',
            'alchemy-v2-sync-worker.service', 'v2_runtime_guard.py'}


def verify_tree(root: Path, item: dict) -> None:
    """Only release-managed trees may be retired without an operator's selection."""
    name = item['name']
    base = root / name
    guard.verify_keep_snapshot(item, name.split('-')[1], root=root)
    allowed = {'stores', 'runtime-contract', 'alchemy-media-agent.nginx.conf', 'bridge-control-legacy.json'}
    stores = base / 'stores'
    records = json.loads((stores / 'manifest.json').read_text(encoding='utf-8'))['records']
    files = {'manifest.json'}
    for record in records:
        if record['kind'] not in ('sqlite', 'source') or type(record['existed']) is not bool:
            raise guard.SnapshotBlocked('unexpected_store_record')
        if record['existed']:
            filename = record['backup']
            if not filename.startswith(record['kind'] + '-') or filename in files:
                raise guard.SnapshotBlocked('unexpected_store_file')
            files.add(filename)
    if (not any(n.startswith('sqlite-') and (stores / n).stat().st_size for n in files)
            or not {p.name for p in base.iterdir()} <= allowed
            or {p.name for p in (base / 'runtime-contract').iterdir()} != CONTRACT
            or {p.name for p in stores.iterdir()} != files
            or any(p.is_dir() and p not in (stores, base / 'runtime-contract') for p in base.rglob('*'))):
        raise guard.SnapshotBlocked('unmanaged_snapshot_contents')
    owner = root.stat().st_uid
    if item['uid'] != owner or any(p.lstat().st_uid != owner for p in base.rglob('*')):
        raise guard.SnapshotBlocked('unexpected_snapshot_owner')


def rotate(root: Path, active: str, previous: str, *, apply: bool) -> dict:
    def check_live():
        if os.path.lexists(MAINTENANCE):
            raise guard.SnapshotBlocked('maintenance_in_progress')
        guard.assert_live_state(active, previous)
        guard.assert_health()

    def check_references(paths):
        # /var/backups/alchemy is a bind mount. A reader can use either path.
        guard.assert_unreferenced(paths + [SOURCE / p.name for p in paths])

    if active == previous or not guard.REVISION.fullmatch(active) or not guard.REVISION.fullmatch(previous):
        raise guard.SnapshotBlocked('ambiguous_rollback')
    if any(SOURCE in Path(mount).parents for mount in guard.mount_points()):
        raise guard.SnapshotBlocked('nested_source_mount')
    ledger = root / guard.LEDGER.name
    if os.path.lexists(ledger):
        info = ledger.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != root.stat().st_uid:
            raise guard.SnapshotBlocked('unsafe_retirement_ledger')
    snapshots, _ = guard.inventory_snapshots(root=root)
    active_trees = [s for s in snapshots if s['name'].startswith('pr29-' + active[:12] + '-')]
    if len(active_trees) != 1 or any(s['kind'] != 'directory' for s in snapshots):
        raise guard.SnapshotBlocked('ambiguous_active_snapshot')
    keep = active_trees[0]

    def timestamp(s):
        return datetime.strptime(s['name'].split('-')[2], '%Y%m%dT%H%M%SZ')

    # A newer tree can belong to a failed cutover needing manual recovery.
    if any(timestamp(s) >= timestamp(keep) for s in snapshots if s != keep):
        raise guard.SnapshotBlocked('newer_or_simultaneous_cutover')
    for item in snapshots:
        verify_tree(root, item)
    check_live()
    old = [Path(s['path']) for s in snapshots if s != keep]
    if not apply or not old:
        if old:
            check_references(old)
        return {'status': 'plan' if not apply else 'current', 'keep': keep['name'],
                'delete_count': len(old), 'delete_bytes': sum(s['bytes'] for s in snapshots if s != keep)}
    # The existing retirement primitive rechecks this exact inventory under
    # the same lock, then journals intent and completion for each deletion.
    selection = ','.join(guard.selection_token(s) for s in snapshots)
    result = guard.retire_snapshots(selection, keep['name'], active, previous, root=root,
                                    ledger=ledger, live_check=check_live,
                                    reference_check=check_references)
    return {'status': 'complete', 'retired_count': result['retired_count'],
            'bytes': result['freed_snapshot_bytes'], 'keep': keep['name']}


def run_cycle(root: Path, *, apply: bool, system_cleanup: bool) -> dict:
    """The snapshot count cannot tell us whether release cleanup also ran."""
    snapshots = [p for p in root.iterdir() if p.name.startswith('pr29-')]
    if apply and not system_cleanup and len(snapshots) < 2:
        return {'status': 'current', 'delete_count': 0}
    active = guard.command('git', '-C', str(guard.ACTIVE), 'rev-parse', 'HEAD').strip()
    previous = guard.command('docker', 'image', 'inspect', '--format',
                             '{{index .Config.Labels "org.opencontainers.image.revision"}}',
                             'alchemy-media-agent:rollback-pr29').strip()
    receipt = root / '.last-system-cleanup-v1'

    def identity(snapshot: Path) -> str:
        info = snapshot.lstat()
        return f'{active} {previous} {snapshot.name} {info.st_dev} {info.st_ino} {info.st_ctime_ns}\n'

    if apply and system_cleanup and os.path.lexists(receipt):
        info = receipt.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != root.stat().st_uid
                or info.st_size > 512 or info.st_dev != root.stat().st_dev):
            raise guard.SnapshotBlocked('unsafe_cleanup_receipt')
        if len(snapshots) == 1 and receipt.read_text(encoding='utf-8') == identity(snapshots[0]):
            return {'status': 'current', 'delete_count': 0}

    report = rotate(root, active, previous, apply=apply)
    if not system_cleanup:
        return report

    from scripts import vps_post_release_cleanup as releases

    keep = report['keep']
    before = identity(root / keep)
    try:
        result = releases.cleanup(active, previous, keep, apply=apply)
    except (releases.CleanupBlocked, releases.runtime_guard.ArchiveBlocked) as exc:
        raise guard.SnapshotBlocked('system_cleanup_blocked: ' + str(exc)) from exc
    report['system'] = result
    if not apply:
        return report
    if result['status'] != 'complete' or any(result[k] for k in (
            'images_preserved', 'releases_preserved', 'caches_preserved')):
        report['status'] = 'partial'
        return report
    if before != identity(root / keep):
        raise guard.SnapshotBlocked('snapshot_changed_during_system_cleanup')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=root, delete=False) as stream:
        stream.write(before)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, receipt)
    report['status'] = 'complete'
    return report


def scheduled(*, apply: bool, system_cleanup: bool = False) -> dict:
    import fcntl
    with LOCK.open('rb') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {'status': 'busy'}
        if os.path.lexists(MAINTENANCE):
            return {'status': 'maintenance'}
        guard.command('bash', str(MOUNT_CHECK))
        root = guard.ROOT
        if root.resolve() != root or not root.samefile(SOURCE) or root.stat().st_uid != 0 or root.stat().st_mode & 0o022:
            raise guard.SnapshotBlocked('unsafe_backup_root')
        return run_cycle(root, apply=apply, system_cleanup=system_cleanup)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Retire verified older snapshots. Default is read-only.')
    parser.add_argument('--system-cleanup', action='store_true', help='Also check replaceable releases, images and caches.')
    parser.add_argument('--quiet', action='store_true', help='Only report removals and failures.')
    args = parser.parse_args()
    try:
        report = scheduled(apply=args.apply, system_cleanup=args.system_cleanup)
    except (guard.SnapshotBlocked, OSError, ValueError, KeyError, TypeError) as exc:
        reason = str(exc) if isinstance(exc, guard.SnapshotBlocked) else type(exc).__name__
        print(json.dumps({'status': 'blocked', 'reason': reason}))
        sys.exit(1)
    if not args.quiet or report['status'] in ('complete', 'partial'):
        print(json.dumps(report, sort_keys=True))
    if report['status'] == 'partial':
        sys.exit(1)
