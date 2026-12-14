"""Read-only verification of a product checkpoint against its existing image unit."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from .core import PrimaryResult


def matches_execution(result: PrimaryResult | None, stored: dict | None) -> bool:
    if result is None or not isinstance(stored, dict):
        return False
    if not all(getattr(result, name) and stored.get(name) == getattr(result, name)
               for name in ("execution_key", "origin_key", "route")):
        return False
    if result.route == "api":
        # An interrupted product write may be just ahead of complete_api.
        return result.state in {"api_execution_unknown", "api_completed"}
    if result.route != "bridge" or result.state not in {"artifacts_ready", "acked"}:
        return False
    return (bool(result.task_id and result.receipt_id)
            and stored.get("task_id") == result.task_id
            and stored.get("receipt_id") == result.receipt_id
            and ("attempt_id" not in stored or stored["attempt_id"] == result.provenance.get("attempt_id")))


def matches_original(result: PrimaryResult, original: Path | bytes, *, mime_type, width, height) -> bool:
    """Use available original bytes directly. No new fingerprints or pixel copies on disk."""
    try:
        if isinstance(original, Path) and (not original.is_file() or original.is_symlink()):
            return False
        if result.route == "bridge":
            if result.image is not None:
                image = result.image
                if (mime_type, width, height) != (image.mime_type, image.width, image.height):
                    return False
                return (original.read_bytes() if isinstance(original, Path) else original) == image.content
            expected = result.provenance.get("image") or {}
            size = original.stat().st_size if isinstance(original, Path) else len(original)
            if not size or size != expected.get("size"):
                return False
            if (mime_type, width, height) != tuple(expected.get(k) for k in ("mime_type", "width", "height")):
                return False
        source = original if isinstance(original, Path) else io.BytesIO(original)
        with Image.open(source) as image:
            if mime_type and Image.MIME.get(image.format) != mime_type:
                return False
            if ((width is not None and image.width != width)
                    or (height is not None and image.height != height)):
                return False
            image.load()
            return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False
