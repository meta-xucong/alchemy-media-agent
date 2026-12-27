"""Conservative pixel corroboration for distinct views within one signed output.

A repeated, asymmetric foreground can disprove coverage. No amount of
similarity here establishes which view a region depicts, or proves a pass.
"""
from __future__ import annotations

import hashlib
from itertools import combinations
from pathlib import Path
import re
from typing import Any

from .contracts import GeneratedOutputResolution
from .review_evidence import _normalize_integrity_digest


_NUMBERS = dict(zip("二三四五六七八九", range(2, 10)))
_NUMBERS["两"] = 2
_NUMBERS.update(zip("two three four five six seven eight nine".split(), range(2, 10)))
_VIEWS = re.compile(
    r"(?<![\d十])([2-9二两三四五六七八九])\s*(?:视图|个?(?:不同|独立)的?(?:角度|视角|视图))"
    r"|\b(two|three|four|five|six|seven|eight|nine|[2-9])(?:[- ]view\b|\s+(?:distinct|different)\s+(?:views|angles)\b)",
    re.I,
)
_SOURCE_OR_NEGATION = re.compile(
    r"(?:不要|不需要|无需|不做|不用|避免|参考|上传的|给出的)[^，。；、,\n]{0,10}$"
    r"|\b(?:not|no|without|avoid|from|using|uploaded)(?:\s+[\w-]+){0,3}\s*$", re.I,
)
_AMBIGUOUS = re.compile(
    r"仅[供作]?参考|允许重复|可以重复|同一视角|分别出图|每张一个|"
    r"\b(?:optional|reference only|same angle|separate (?:images|files)|one per)\b",
    re.I,
)


def _request(text: str) -> tuple[int, str] | None:
    matches = list(_VIEWS.finditer(text))
    if not matches or _AMBIGUOUS.search(text):
        return None
    counts = set()
    for match in matches:
        if (_SOURCE_OR_NEGATION.search(text[:match.start()])
                or re.match(r"\s*(?:参考|素材|模板|reference\b|optional\b)", text[match.end():], re.I)):
            return None
        word = (match[1] or match[2]).lower()
        counts.add(int(_NUMBERS.get(word, word)))
    return (counts.pop(), matches[0][0]) if len(counts) == 1 else None


def repeated_view_evidence(
    resolution: GeneratedOutputResolution, goal: str, direction: dict[str, Any],
) -> dict[str, Any]:
    if (not resolution.output_id or not resolution.asset_id or not resolution.file_path
            or direction.get("output_id") != resolution.output_id
            or direction.get("asset_id") != resolution.asset_id):
        return {}
    requested = _request(goal)
    if not requested:
        return {}
    count, excerpt = requested
    signed = _request(direction["prompt"])
    if not signed or signed[0] != count:
        return {}
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageOps
    except ImportError:
        return {}
    try:
        with Path(resolution.file_path).open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
            record = resolution.metadata.get("output_record")
            if not isinstance(record, dict):
                record = {}
            for source in (resolution.metadata, record, record.get("metadata")):
                if not isinstance(source, dict):
                    continue
                if any(source.get(k) and _normalize_integrity_digest(source[k]) != digest
                       for k in ("content_sha256", "source_integrity_id")):
                    return {}
            file.seek(0)
            with Image.open(file) as image:
                if image.mode not in ("RGB", "L") or getattr(image, "is_animated", False):
                    return {}
                image.thumbnail((640, 640))
                rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
        pair = _repeated_regions(rgb, count)
    except (OSError, ValueError, Image.DecompressionBombError, cv2.error):
        # Missing/ambiguous measurements are never grounds for a retry.
        return {}
    if not pair:
        return {}
    i, j, direct, reflected = pair
    observed = (
        f"第{i}和第{j}个主体的轮廓、朝向和内部细节近乎相同，未呈现要求的{count}个不同视角。"
        if re.search(r"[\u4e00-\u9fff]", excerpt) else
        f"Regions {i} and {j} repeat the same silhouette, orientation and details. Fewer than {count} distinct views are visible."
    )
    return {"expected_excerpt": excerpt, "observed": observed, "positions": [i, j],
            "similarity": round(direct, 3), "reflected_similarity": round(reflected, 3),
            "content_sha256": digest}


def _repeated_regions(rgb, count: int) -> tuple[int, int, float, float] | None:
    import cv2
    import numpy as np

    # Only separate subjects in a uniform field. Avoid crops, overlays, and
    # guessing panel boundaries from the canvas width or the requested count.
    edge = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
    background = np.median(edge, axis=0)
    if np.percentile(np.abs(edge - background), 95) > 15:
        return None
    contrast = np.abs(rgb - background).max(axis=2).astype(np.float32)
    mask = cv2.morphologyEx((contrast > 30).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    boxes = [tuple(map(int, box[:4])) for box in stats[1:] if box[4] >= .02 * mask.size]
    if len(boxes) != count or any(min(w, h) < 24 for x, y, w, h in boxes):
        return None
    for axis in (0, 1):
        boxes.sort(key=lambda b: b[axis])
        if (all(a[axis] + a[axis + 2] < b[axis] for a, b in zip(boxes, boxes[1:]))
                and max(b[1-axis] for b in boxes) < min(b[1-axis] + b[3-axis] for b in boxes)):
            break
    else:
        return None
    regions = [cv2.resize(contrast[y:y+h, x:x+w], (56, 56), interpolation=cv2.INTER_AREA)
               for x, y, w, h in boxes]
    for i, j in combinations(range(count), 2):
        if any(min(u, v) < .9 * max(u, v) for u, v in zip(boxes[i][2:], boxes[j][2:])):
            continue
        a, b = regions[i], regions[j]
        shared = (a > 30) & (b > 30)
        if (shared.sum() < .88 * ((a > 30) | (b > 30)).sum()
                or min(a[shared].std(), b[shared].std()) < 10):
            continue
        # Require agreement in both outline and foreground detail. Symmetric
        # objects and actual mirrored views cannot settle an orientation claim.
        direct = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
        reflected = float(np.corrcoef(a.ravel(), b[:, ::-1].ravel())[0, 1])
        if direct > .96 and direct - reflected > .25 and np.corrcoef(a[shared], b[shared])[0, 1] > .9:
            return i + 1, j + 1, direct, reflected
    return None
