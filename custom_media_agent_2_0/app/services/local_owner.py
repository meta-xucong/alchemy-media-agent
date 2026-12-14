"""Early expiry only for an absent process in the same Linux PID namespace."""
from __future__ import annotations

import hashlib
import os
import re
import sys
import uuid
from pathlib import Path


def _scope() -> str | None:
    if sys.platform != "linux":
        return None
    try:
        boot = uuid.UUID(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip())
        return f"{boot.hex}:{os.readlink('/proc/self/ns/pid')}"
    except (OSError, ValueError):
        return None


def _tag(scope: str, nonce: str, pid: int) -> str:
    return hashlib.sha256(f"{scope}:{nonce}:{pid}".encode()).hexdigest()[:32]


def new_token() -> str:
    # Tokens are opaque fencing keys. Older readers still compare the whole key.
    nonce = uuid.uuid4().hex
    scope = _scope()
    if not scope:
        return nonce
    pid = os.getpid()
    return f"{nonce}.p1.{pid}.{_tag(scope, nonce, pid)}"


def _pid_missing(pid: int) -> bool:
    if sys.platform != "linux":
        return False
    try:
        os.kill(pid, 0)  # Linux existence probe, no signal delivered.
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False  # Includes a reused PID. Keep waiting for the ordinary TTL.


def exited(token: object) -> bool:
    if not isinstance(token, str):
        return False
    match = re.fullmatch(r"([a-f0-9]{32})\.p1\.([1-9][0-9]{0,8})\.([a-f0-9]{32})", token)
    if not match:
        return False
    scope = _scope()
    nonce, value, tag = match.groups()
    pid = int(value)
    return bool(scope and _tag(scope, nonce, pid) == tag and _pid_missing(pid))
