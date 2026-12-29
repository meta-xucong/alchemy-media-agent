from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from scripts import vps_post_release_cleanup as guard


def git(repository: Path, *args: str) -> str:
    result = subprocess.run(['git', '-C', str(repository), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


@pytest.fixture
def release_series(tmp_path, monkeypatch):
    repository = tmp_path / 'repository'
    repository.mkdir()
    git(repository, 'init')
    git(repository, 'config', 'user.email', 'tests@example.invalid')
    git(repository, 'config', 'user.name', 'Release Test')
    (repository / '.gitignore').write_text('src_skeleton/.env\nprivate-output/\n', encoding='utf-8')
    release_root = tmp_path.resolve() / 'releases'
    release_root.mkdir()

    versions = []
    for index in range(5):
        (repository / 'version').write_text(str(index), encoding='utf-8')
        git(repository, 'add', '.')
        git(repository, 'commit', '-m', str(index))
        revision = git(repository, 'rev-parse', 'HEAD')
        checkout = release_root / ('doc276-277-' + revision[:12])
        git(repository, 'worktree', 'add', '--detach', str(checkout), revision)
        (checkout / 'src_skeleton').mkdir()
        (checkout / guard.ENV_FILE).write_text('generated-config\n', encoding='utf-8')
        versions.append((checkout, revision))

    old, private, previous, active, future = versions
    (private[0] / guard.ENV_FILE).write_text('different-config\n', encoding='utf-8')
    monkeypatch.setattr(guard, 'RELEASES', release_root)
    monkeypatch.setattr(guard, 'ACTIVE', active[0])
    monkeypatch.setattr(guard.backup_guard, 'assert_live_state', lambda *args: None)
    monkeypatch.setattr(guard.backup_guard, 'assert_health', lambda: None)
    monkeypatch.setattr(guard.backup_guard, 'mount_points', lambda: set())
    monkeypatch.setattr(guard.backup_guard, 'assert_unreferenced', lambda *args: None)
    monkeypatch.setattr(guard.runtime_guard, 'assert_unreferenced', lambda *args: None)
    return old, private, previous, active, future


def test_cleanup_removes_only_a_replaceable_detached_ancestor(release_series, monkeypatch):
    old, private, previous, active, future = release_series
    monkeypatch.setattr(guard, 'candidate_images', lambda *args: [])
    monkeypatch.setattr(guard, 'clear_caches', lambda: ([], []))
    monkeypatch.setattr(guard.backup_guard, 'snapshot_identity', lambda name: {'name': name})
    verified = []
    monkeypatch.setattr(guard.backup_guard, 'verify_keep_snapshot', lambda *args: verified.append(args))

    plan = guard.cleanup(active[1], previous[1], '', apply=False)
    assert plan['releases_eligible'] == [old[0].name]
    assert old[0].exists() and not verified

    result = guard.cleanup(active[1], previous[1], 'latest-cutover', apply=True)
    assert verified == [({'name': 'latest-cutover'}, active[1])]
    assert result['releases_removed'] == [old[0].name]
    assert not old[0].exists()
    assert all(path.exists() for path, _ in (private, previous, active, future))


def test_missing_snapshot_blocks_cleanup_before_image_inventory(release_series, monkeypatch):
    old, _, previous, active, _ = release_series

    def missing_snapshot(*args):
        raise guard.backup_guard.SnapshotBlocked('snapshot_missing')

    monkeypatch.setattr(guard.backup_guard, 'snapshot_identity', missing_snapshot)
    monkeypatch.setattr(guard, 'candidate_images', lambda *args: pytest.fail('inventory after a missing snapshot'))
    with pytest.raises(guard.backup_guard.SnapshotBlocked, match='snapshot_missing'):
        guard.cleanup(active[1], previous[1], 'missing', apply=True)
    assert old[0].is_dir()


def test_cleanup_keeps_a_release_that_gains_a_live_reference(release_series, monkeypatch):
    old, _, previous, active, _ = release_series
    monkeypatch.setattr(guard, 'candidate_images', lambda *args: [])
    monkeypatch.setattr(guard, 'clear_caches', lambda: ([], []))
    monkeypatch.setattr(guard.backup_guard, 'snapshot_identity', lambda name: {'name': name})
    monkeypatch.setattr(guard.backup_guard, 'verify_keep_snapshot', lambda *args: None)

    def new_reference(paths, active_sha):
        assert paths == [old[0]] and active_sha == active[1]
        raise guard.runtime_guard.ArchiveBlocked('release_still_referenced')

    monkeypatch.setattr(guard.runtime_guard, 'assert_unreferenced', new_reference)
    result = guard.cleanup(active[1], previous[1], 'latest-cutover', apply=True)
    assert old[0].is_dir() and not result['releases_removed']
    assert {'release': old[0].name, 'reason': 'release_still_referenced'} in result['releases_preserved']


def test_only_unreferenced_and_unaliased_old_images_are_eligible(release_series, monkeypatch):
    old, private, previous, active, future = release_series

    def image(version, image_id, extra_tags=()):
        return {'Id': image_id, 'Config': {'Labels': {'org.opencontainers.image.revision': version}},
                'RepoTags': [f'alchemy-media-agent:candidate-{version}', *extra_tags], 'RepoDigests': []}

    images = [image(old[1], 'old'), image(private[1], 'in-use'), image(previous[1], 'previous'),
              image(active[1], 'current'), image(future[1], 'future'), image(old[1], 'aliased', ('other:tag',))]
    answers = {
        ('docker', 'ps', '-aq'): 'container\n',
        ('docker', 'inspect', 'container'): json.dumps([{'Image': 'in-use'}]),
        ('docker', 'image', 'inspect', 'alchemy-media-agent:latest'): json.dumps([images[3]]),
        ('docker', 'image', 'inspect', 'alchemy-media-agent:rollback-pr29'): json.dumps([images[2]]),
        ('docker', 'image', 'ls', '-q', '--filter', 'reference=alchemy-media-agent:*'): '\n'.join(row['Id'] for row in images),
        ('docker', 'image', 'inspect', *sorted(row['Id'] for row in images)): json.dumps(images),
    }
    monkeypatch.setattr(guard, 'command', lambda *args: answers[args])
    assert guard.candidate_images(active[0], active[1], previous[1]) == [f'alchemy-media-agent:candidate-{old[1]}']


@pytest.mark.parametrize('still_eligible', [True, False])
def test_cleanup_reclaims_only_retired_candidate_build_chain(release_series, monkeypatch, still_eligible):
    old, _, previous, active, _ = release_series
    tag = f'alchemy-media-agent:candidate-{old[1]}'
    inventory = iter([[tag], [tag] if still_eligible else []])
    calls = []
    monkeypatch.setattr(guard.backup_guard, 'snapshot_identity', lambda name: {})
    monkeypatch.setattr(guard.backup_guard, 'verify_keep_snapshot', lambda *args: None)
    monkeypatch.setattr(guard, 'candidate_images', lambda *args: next(inventory))
    monkeypatch.setattr(guard, 'detached_releases', lambda *args: [])
    monkeypatch.setattr(guard, 'clear_caches', lambda: ([], []))
    monkeypatch.setattr(guard, 'command', lambda *args: calls.append(args))

    result = guard.cleanup(active[1], previous[1], 'latest-cutover', apply=True)
    # Classic Docker leaves a full chain of dangling parents with --no-prune.
    assert calls == ([('docker', 'image', 'rm', tag)] if still_eligible else [])
    assert result['images_removed'] == ([tag] if still_eligible else [])


@pytest.mark.parametrize('condition', ['in_use', 'mounted', 'linked'])
def test_download_cache_guard_refuses_busy_or_redirected_trees(tmp_path, monkeypatch, condition):
    root = tmp_path.resolve() / 'downloads'
    root.mkdir()
    item = root / 'pkg'
    item.write_bytes(b'package')
    monkeypatch.setattr(guard.backup_guard, 'mount_points', lambda: {str(item)} if condition == 'mounted' else set())

    def busy(paths):
        assert paths == [root]
        if condition == 'in_use':
            raise guard.backup_guard.SnapshotBlocked('snapshot_still_referenced')

    monkeypatch.setattr(guard.backup_guard, 'assert_unreferenced', busy)
    if condition == 'linked':
        (tmp_path / 'elsewhere').hardlink_to(item)
    with pytest.raises(guard.BLOCKED):
        guard.check_download_cache(root)
    assert item.read_bytes() == b'package'
