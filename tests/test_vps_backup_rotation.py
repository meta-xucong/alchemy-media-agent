import json
import os

import pytest

from scripts import vps_backup_rotation as rotation


active = 'a' * 40
previous = 'b' * 40


def snapshot(root, rev, day):
    base = root / f'pr29-{rev[:12]}-202612{day:02d}T100000Z'
    store = base / 'stores'
    store.mkdir(parents=True)
    (store / 'sqlite-0000.db').write_bytes(b'backup')
    (store / 'manifest.json').write_text(json.dumps({
        'schema_version': 2, 'restore_scope': 'pre_candidate_writer_start_only',
        'allowed_roots': ['/var/lib/alchemy/v1'],
        'records': [{'path': '/var/lib/alchemy/v1/repository.sqlite3', 'kind': 'sqlite',
                     'existed': True, 'backup': 'sqlite-0000.db'}],
    }), encoding='utf-8')
    (base / 'runtime-contract').mkdir()
    for name in ('alchemy-v2.env', 'alchemy-v2-api.service', 'alchemy-v2-sync-worker.service',
                 'alchemy-v2-worker.service', 'v2_runtime_guard.py'):
        (base / 'runtime-contract' / name).write_bytes(b'contract')
    (base / 'alchemy-media-agent.nginx.conf').write_bytes(b'config')
    return base


@pytest.fixture
def layout(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    old = snapshot(root, previous, 1)
    keep = snapshot(root, active, 2)
    (root / 'unrelated').mkdir()
    (root / 'audit.jsonl').write_bytes(b'evidence')
    monkeypatch.setattr(rotation.guard, 'assert_live_state', lambda a, b: None)
    monkeypatch.setattr(rotation.guard, 'assert_health', lambda: None)
    monkeypatch.setattr(rotation.guard, 'assert_unreferenced', lambda paths: None)
    monkeypatch.setattr(rotation, 'MAINTENANCE', root / 'maintenance')
    return root, old, keep


def test_rotate_only_verified_older_and_idempotent(layout, monkeypatch):
    root, old, keep = layout
    seen = []
    monkeypatch.setattr(rotation.guard, 'assert_unreferenced', lambda paths: seen.extend(paths))
    assert rotation.rotate(root, active, previous, apply=False)['delete_count'] == 1
    assert old.exists() and not (root / rotation.guard.LEDGER.name).exists()
    assert rotation.rotate(root, active, previous, apply=True)['retired_count'] == 1
    assert old in seen and rotation.SOURCE / old.name in seen
    assert keep.exists() and not old.exists() and (root / 'unrelated').is_dir()
    assert (root / 'audit.jsonl').read_bytes() == b'evidence'
    assert rotation.rotate(root, active, previous, apply=True)['delete_count'] == 0
    rows = (root / rotation.guard.LEDGER.name).read_text(encoding='utf-8').splitlines()
    assert [json.loads(line)['state'] for line in rows] == ['intent', 'removed']


@pytest.mark.parametrize('problem', ['newer', 'ambiguous', 'wrong', 'missing_manifest', 'foreign',
                                     'incomplete', 'maintenance', 'unhealthy', 'referenced', 'nested_mount'])
def test_rotation_abstains_before_first_write(layout, problem, monkeypatch):
    root, old, keep = layout
    def stop(*args):
        raise rotation.guard.SnapshotBlocked('in use')
    if problem == 'newer':
        snapshot(root, 'c' * 40, 3)
    elif problem == 'ambiguous':
        snapshot(root, active, 3)
    elif problem == 'wrong':
        keep.rename(root / keep.name.replace(active[:12], 'c' * 12))
    elif problem == 'missing_manifest':
        (old / 'stores/manifest.json').unlink()
    elif problem == 'foreign':
        (old / 'stores/note.txt').write_text('my note', encoding='utf-8')
    elif problem == 'incomplete':
        (keep / 'runtime-contract/alchemy-v2.env').unlink()
    elif problem == 'maintenance':
        rotation.MAINTENANCE.touch()
    elif problem == 'unhealthy':
        monkeypatch.setattr(rotation.guard, 'assert_health', stop)
    elif problem == 'referenced':
        monkeypatch.setattr(rotation.guard, 'assert_unreferenced', stop)
    elif problem == 'nested_mount':
        monkeypatch.setattr(rotation.guard, 'mount_points', lambda: {(rotation.SOURCE / old.name).as_posix()})
    with pytest.raises(rotation.guard.SnapshotBlocked):
        rotation.rotate(root, active, previous, apply=True)
    assert old.exists() and not (root / rotation.guard.LEDGER.name).exists()


@pytest.mark.skipif(os.name != 'posix', reason='shared Linux release lock')
def test_concurrent_release_is_never_waited_on_or_preempted(tmp_path, monkeypatch):
    import fcntl
    lock = tmp_path / 'lock'
    monkeypatch.setattr(rotation, 'LOCK', lock)
    monkeypatch.setattr(rotation.guard, 'command', lambda *args: pytest.fail('must not inspect while locked'))
    with lock.open('wb') as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        assert rotation.scheduled(apply=True)['status'] == 'busy'
        fcntl.flock(fd, fcntl.LOCK_UN)
    assert not lock.read_bytes()


def test_hardlinked_journal_is_not_written(layout):
    root, old, keep = layout
    (root / rotation.guard.LEDGER.name).hardlink_to(root / 'audit.jsonl')
    with pytest.raises(rotation.guard.SnapshotBlocked, match='unsafe_retirement_ledger'):
        rotation.rotate(root, active, previous, apply=True)
    assert old.is_dir() and keep.is_dir() and (root / 'audit.jsonl').read_bytes() == b'evidence'


@pytest.mark.skipif(os.name != 'posix', reason='Linux maintenance entry point')
def test_mount_check_first_and_no_docker_when_current(layout, monkeypatch):
    root, old, keep = layout
    lock = root / 'lock'
    lock.touch()
    monkeypatch.setattr(rotation, 'LOCK', lock)
    monkeypatch.setattr(rotation.guard, 'ROOT', root)
    monkeypatch.setattr(rotation, 'SOURCE', root)
    calls = []
    def check(*args):
        calls.append(args[0])
        if args[0] == 'bash':
            raise rotation.guard.SnapshotBlocked('bad mount')
    monkeypatch.setattr(rotation.guard, 'command', check)
    with pytest.raises(rotation.guard.SnapshotBlocked, match='bad mount'):
        rotation.scheduled(apply=True)
    assert calls == ['bash'] and old.is_dir() and keep.is_dir()
    old.rename(root / 'other')
    calls.clear()
    monkeypatch.setattr(rotation.guard, 'command', lambda *args: calls.append(args[0]))
    # An unprivileged fixture must exercise the same ownership refusal as a
    # misplaced production mount. Only the root-owned fixture can fast-path.
    if root.stat().st_uid != 0:
        with pytest.raises(rotation.guard.SnapshotBlocked, match='unsafe_backup_root'):
            rotation.scheduled(apply=True)
    else:
        assert rotation.scheduled(apply=True)['status'] == 'current'
    assert calls == ['bash']
