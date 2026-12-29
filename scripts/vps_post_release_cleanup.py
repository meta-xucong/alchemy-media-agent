"""Clean replaceable Alchemy release artifacts after the guarded cutover."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess

from scripts import vps_archive_inactive_runtime as runtime_guard
from scripts import vps_prune_backup_snapshots as backup_guard


RELEASES = backup_guard.RELEASES
ACTIVE = backup_guard.ACTIVE
ENV_FILE = Path('src_skeleton/.env')
VENV = Path('custom_media_agent_2_0/.venv')
RUNTIME_MANIFEST = VENV.with_name('.alchemy-v2-runtime.json')
BRIDGE = Path('render_bridge_primary')
EGG_METADATA = {'PKG-INFO', 'SOURCES.txt', 'dependency_links.txt', 'entry_points.txt', 'requires.txt', 'top_level.txt'}
IMAGE_REPOSITORY = 'alchemy-media-agent'
PIP_CACHE = Path('/root/.cache/pip')
APT_CACHE = Path('/var/cache/apt/archives')
command = backup_guard.command


class CleanupBlocked(RuntimeError):
    pass


BLOCKED = (CleanupBlocked, backup_guard.SnapshotBlocked, runtime_guard.ArchiveBlocked, OSError, ValueError)


def old_revision(repository: Path, revision: str, previous: str) -> bool:
    if not backup_guard.REVISION.fullmatch(revision) or revision == previous:
        return False
    result = subprocess.run(['git', '-C', str(repository), 'merge-base', '--is-ancestor', revision, previous],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return result.returncode == 0


def candidate_images(active: Path, active_sha: str, previous_sha: str) -> list[str]:
    container_ids = command('docker', 'ps', '-aq').split()
    if not container_ids:
        raise CleanupBlocked('container_inventory_empty')
    containers = json.loads(command('docker', 'inspect', *container_ids))
    if len(containers) != len(container_ids) or any(not item.get('Image') for item in containers):
        raise CleanupBlocked('container_image_inventory_incomplete')
    protected_ids = {item['Image'] for item in containers}
    for tag in (f'{IMAGE_REPOSITORY}:latest', f'{IMAGE_REPOSITORY}:rollback-pr29'):
        protected_ids.add(json.loads(command('docker', 'image', 'inspect', tag))[0]['Id'])
    ids = sorted(set(command('docker', 'image', 'ls', '-q', '--filter', f'reference={IMAGE_REPOSITORY}:*').split()))
    if not ids:
        raise CleanupBlocked('candidate_image_inventory_empty')
    tags = []
    for image in json.loads(command('docker', 'image', 'inspect', *ids)):
        revision = ((image.get('Config') or {}).get('Labels') or {}).get('org.opencontainers.image.revision', '')
        if image['Id'] in protected_ids or revision == active_sha or not old_revision(active, revision, previous_sha):
            continue
        tag = f'{IMAGE_REPOSITORY}:candidate-{revision}'
        if image.get('RepoTags') == [tag] and not image.get('RepoDigests'):
            tags.append(tag)
    return sorted(tags)


def detached_releases(active: Path, active_sha: str, previous_sha: str) -> list[tuple[Path, str]]:
    if RELEASES.resolve() != RELEASES:
        raise CleanupBlocked('release_root_linked')
    releases = []
    entries = command('git', '-C', str(active), 'worktree', 'list', '--porcelain', '-z').split('\0\0')
    for entry in entries:
        fields = entry.split('\0')
        if len(fields) != 3 or fields[2] != 'detached' or not fields[0].startswith('worktree ') or not fields[1].startswith('HEAD '):
            continue
        path = Path(fields[0][len('worktree '):])
        revision = fields[1][len('HEAD '):]
        if path != RELEASES / ('doc276-277-' + revision[:12]) or revision == active_sha:
            continue
        if old_revision(active, revision, previous_sha):
            releases.append((path, revision))
    return sorted(releases)


def same_regular_file(first: Path, second: Path) -> bool:
    if not all(path.is_file() and not path.is_symlink() for path in (first, second)):
        return False
    return first.read_bytes() == second.read_bytes()


def generated_bridge_build(release: Path, path: Path) -> bool:
    if not path.is_dir() or path.is_symlink():
        return False
    for item in path.rglob('*'):
        parts = item.relative_to(path).parts
        if item.is_symlink():
            return False
        if item.is_dir():
            continue
        if parts[:2] != ('lib', 'render_bridge_primary') or not same_regular_file(item, release / BRIDGE / Path(*parts[2:])):
            return False
    return True


def replaceable_ignored_entry(release: Path, revision: str, relative: Path, protected: tuple[Path, Path]) -> bool:
    path = release / relative
    if path.is_symlink() or path.resolve() != path:
        return False
    if relative == ENV_FILE:
        return any(same_regular_file(path, keep / ENV_FILE) for keep in protected)
    if relative == VENV:
        runtime_guard.inventory(runtime_guard.validate_runtime(revision, root=RELEASES))
        return True
    if relative == RUNTIME_MANIFEST:
        if not path.is_file():
            return False
        manifest = json.loads(path.read_text(encoding='utf-8'))
        return manifest.get('schema_version') == 1 and manifest.get('venv_python') == str(release / VENV / 'bin/python')
    if relative.name == '__pycache__' and path.is_dir():
        return all(item.is_file() and not item.is_symlink() and item.suffix == '.pyc' for item in path.iterdir())
    if relative == BRIDGE / 'alchemy_render_bridge_primary.egg-info' and path.is_dir():
        return all(item.is_file() and not item.is_symlink() and item.name in EGG_METADATA for item in path.iterdir())
    if relative == BRIDGE / 'build':
        return generated_bridge_build(release, path)
    return False


def verify_release(release: Path, revision: str, protected: tuple[Path, Path]) -> None:
    if (release in protected or release != RELEASES / ('doc276-277-' + revision[:12])
            or release.is_symlink() or release.resolve(strict=True) != release):
        raise CleanupBlocked('release_path_not_managed')
    if any(Path(mount).is_relative_to(release) for mount in backup_guard.mount_points()):
        raise CleanupBlocked('release_contains_mount')
    root_git = release / '.git'
    if (not root_git.is_file() or root_git.is_symlink()
            or command('git', '-C', str(release), 'rev-parse', 'HEAD').strip() != revision):
        raise CleanupBlocked('worktree_identity_changed')
    status = command('git', '--no-optional-locks', '-C', str(release), 'status', '--porcelain=v1',
                     '--ignored=matching', '--untracked-files=normal', '-z')
    for entry in filter(None, status.split('\0')):
        if not entry.startswith('!! '):
            raise CleanupBlocked('worktree_modified_or_untracked')
        relative = PurePosixPath(entry[3:].rstrip('/'))
        if relative.is_absolute() or '..' in relative.parts or not replaceable_ignored_entry(release, revision, Path(relative), protected):
            raise CleanupBlocked('worktree_contains_unowned_content')


def check_download_cache(root: Path) -> None:
    """A package cache can be in use or mounted independently of its parent."""
    if (not root.is_dir() or root.resolve(strict=True) != root
            or any(Path(mount).is_relative_to(root) for mount in backup_guard.mount_points())):
        raise CleanupBlocked('unsafe_download_cache')
    owner = root.stat().st_uid
    for path in root.rglob('*'):
        info = path.lstat()
        # APT normally assigns the partial directory to the _apt sandbox.
        if stat.S_ISDIR(info.st_mode) and (info.st_uid == owner or path == APT_CACHE / 'partial'):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != owner:
            raise CleanupBlocked('unexpected_cache_entry')
    backup_guard.assert_unreferenced([root])


def clear_caches() -> tuple[list[str], list[str]]:
    cleared, preserved = [], []
    if os.path.lexists(PIP_CACHE):
        try:
            if PIP_CACHE.lstat().st_uid != 0:
                raise CleanupBlocked('unexpected_pip_cache_owner')
            check_download_cache(PIP_CACHE)
            if command('python3', '-m', 'pip', 'cache', 'dir').strip() != str(PIP_CACHE):
                raise CleanupBlocked('unexpected_pip_cache')
            command('python3', '-m', 'pip', '--cache-dir', str(PIP_CACHE), 'cache', 'purge')
        except BLOCKED:
            preserved.append(str(PIP_CACHE))
        else:
            cleared.append(str(PIP_CACHE))
    if os.path.lexists(APT_CACHE):
        # Let APT acquire its standard lock. A concurrent package operation
        # can refuse cleanup without jeopardizing the already healthy release.
        try:
            if APT_CACHE.lstat().st_uid != 0:
                raise CleanupBlocked('unexpected_apt_cache_owner')
            check_download_cache(APT_CACHE)
            command('apt-get', '-o', 'DPkg::Lock::Timeout=0', '-o', f'Dir::Cache::archives={APT_CACHE}', 'clean')
        except BLOCKED:
            preserved.append(str(APT_CACHE))
        else:
            cleared.append(str(APT_CACHE))
    return cleared, preserved


def cleanup(active_sha: str, previous_sha: str, snapshot: str, *, apply: bool) -> dict:
    if active_sha == previous_sha or Path('/etc/alchemy/alchemy-media-agent-maintenance').exists():
        raise CleanupBlocked('public_release_not_ready')
    backup_guard.assert_live_state(active_sha, previous_sha)
    backup_guard.assert_health()
    active = ACTIVE.resolve(strict=True)
    previous = RELEASES / ('doc276-277-' + previous_sha[:12])
    protected = (active, previous)
    if apply:
        backup_guard.verify_keep_snapshot(backup_guard.snapshot_identity(snapshot), active_sha)

    before = shutil.disk_usage(RELEASES).free
    images = candidate_images(active, active_sha, previous_sha)
    removed_images, preserved_images = [], []
    for tag in images if apply else ():
        try:
            if tag not in candidate_images(active, active_sha, previous_sha):
                raise CleanupBlocked('candidate_image_now_protected')
            # Let Docker reclaim this build's unreferenced parent layers.
            # --no-prune strands the whole classic-builder chain after untagging.
            command('docker', 'image', 'rm', tag)
        except BLOCKED as error:
            preserved_images.append({'tag': tag, 'reason': str(error)})
        else:
            removed_images.append(tag)

    eligible_releases, removed_releases, preserved = [], [], []
    for release, revision in detached_releases(active, active_sha, previous_sha):
        try:
            verify_release(release, revision, protected)
            if not apply:
                backup_guard.assert_unreferenced([release])
            eligible_releases.append(release.name)
            if apply:
                runtime_guard.assert_unreferenced([release], active_sha)
                verify_release(release, revision, protected)
                command('git', '-C', str(active), 'worktree', 'remove', str(release))
                if release.exists() or release.is_symlink():
                    raise CleanupBlocked('worktree_still_present_after_remove')
                removed_releases.append(release.name)
        except BLOCKED as error:
            preserved.append({'release': release.name, 'reason': str(error)})

    cleared, preserved_caches = clear_caches() if apply else ([], [])
    backup_guard.assert_live_state(active_sha, previous_sha)
    backup_guard.assert_health()
    system_free = shutil.disk_usage(RELEASES).free
    return {'status': 'complete' if apply else 'plan', 'protected_releases': [path.name for path in protected],
            'images_eligible': images, 'images_removed': removed_images, 'images_preserved': preserved_images,
            'releases_eligible': eligible_releases, 'releases_removed': removed_releases, 'releases_preserved': preserved,
            'caches_cleared': cleared, 'caches_preserved': preserved_caches,
            'system_free_bytes': system_free, 'system_freed_bytes': system_free - before}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--active-sha', required=True)
    parser.add_argument('--previous-sha', required=True)
    parser.add_argument('--keep-snapshot', default='')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(cleanup(args.active_sha, args.previous_sha, args.keep_snapshot, apply=args.apply), sort_keys=True))
    except BLOCKED as error:
        print(json.dumps({'status': 'blocked', 'reason': str(error)}))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
