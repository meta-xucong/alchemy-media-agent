"""Disposable negative index for restart work, never a source of job state.

Only the fenced release process can populate its own private scratch index.
The application gets a separate copy, and cannot feed hints back to a release.
No job payload, owner, prompt, or authorization data goes into either index.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile


TERMINAL = frozenset({"generated", "selected", "not_found", "blocked", "failed"})
INDEX = ".v3-terminal-revisions-v1"
_MAX_BYTES = 16 * 1024 * 1024
_PREFIX = b"v3-terminal-revisions-v1\0"


def revision(path: Path) -> bytes | None:
    """Use Linux inode change time as well as content modification time.

    An atomic replacement changes the inode. Restoring mtime after an in-place
    change still changes ctime. Windows ctime is creation time, so miss there.
    """
    if sys.platform != "linux":
        return None
    try:
        info = path.lstat()
    except OSError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_ino
            or info.st_ctime_ns % 1_000_000_000 == 0):
        return None
    key = (path.name, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return hashlib.sha256(_PREFIX + repr(key).encode("utf-8")).digest()


def read(directory: Path) -> set[bytes]:
    """A missing, untrusted or torn index is equivalent to a cold scan."""
    if sys.platform != "linux":
        return set()
    try:
        fd = os.open(directory / INDEX, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077
                    or info.st_uid != os.geteuid() or info.st_size > _MAX_BYTES):
                return set()
            data = stream.read(_MAX_BYTES + 1)
    except OSError:
        return set()
    if (len(data) != info.st_size or len(data) % 32
            or hashlib.sha256(_PREFIX + data[32:]).digest() != data[:32]):
        return set()
    return {data[i:i + 32] for i in range(32, len(data), 32)}


def write(directory: Path, revisions: set[bytes]) -> bool:
    """Best effort only. Commit by rename and never write through a symlink."""
    if sys.platform != "linux" or (1 + len(revisions)) * 32 > _MAX_BYTES:
        return False
    body = b"".join(sorted(revisions))
    try:
        if not stat.S_ISDIR(directory.lstat().st_mode):
            return False
        with tempfile.NamedTemporaryFile(dir=directory, prefix=INDEX + ".", delete=False) as stream:
            temp = Path(stream.name)
            try:
                stream.write(hashlib.sha256(_PREFIX + body).digest())
                stream.write(body)
                stream.close()
                temp.replace(directory / INDEX)
            finally:
                temp.unlink(missing_ok=True)
    except OSError:
        return False
    return True
