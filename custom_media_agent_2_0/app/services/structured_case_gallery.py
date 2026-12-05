"""Read the prebuilt V2 case gallery from the persistent storage volume."""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from .structured_templates import DATA_DIR, REFERENCE_DATA, TEMPLATE_DATA, structured_case_references

ORIGINALS_DATA = DATA_DIR / "structured_case_originals.json"
VARIANTS = ("grid", "preview")
SAMPLE_VARIANTS = {"sample-grid": "grid", "original": "original"}
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_ORIGINAL_BYTES = 4 * 1024 * 1024
MEDIA_PATH = "/api/v2/structured-templates/media"
_SERVICE_FILE = Path(__file__).resolve()


@lru_cache(maxsize=1)
def gallery_version() -> str:
    inputs = (
        REFERENCE_DATA, TEMPLATE_DATA, ORIGINALS_DATA, _SERVICE_FILE,
        _SERVICE_FILE.with_name("structured_templates.py"),
        _SERVICE_FILE.with_name("structured_case_art.py"),
        _SERVICE_FILE.parents[2] / "scripts" / "build_structured_case_gallery.py",
    )
    digest = hashlib.sha256()
    for path in inputs:
        digest.update(hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).digest())
    return digest.hexdigest()[:16]


def gallery_root(storage_dir: Path) -> Path:
    return storage_dir / "structured_case_gallery"


def manifest_path(root: Path, version: str) -> Path:
    return root / "manifests" / f"{version}.json"


@lru_cache(maxsize=4)
def _read_manifest(path: Path, modified_ns: int) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_manifest(root: Path, version: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{16}", version):
        return {}
    path = manifest_path(root, version)
    try:
        return _read_manifest(path, path.stat().st_mtime_ns)
    except FileNotFoundError:
        return {}


def object_path(root: Path, digest: str, extension: str = "webp") -> Path:
    return root / "objects" / f"{digest}.{extension}"


def media_file(storage_dir: Path, version: str, source_id: int, variant: str) -> Path | None:
    if variant not in VARIANTS and variant not in SAMPLE_VARIANTS:
        return None
    root = gallery_root(storage_dir)
    entry = read_manifest(root, version).get(str(source_id), {})
    if variant in SAMPLE_VARIANTS:
        media = entry.get("sample", {}).get(SAMPLE_VARIANTS[variant], {})
    else:
        media = entry.get(variant, {})
    digest = media.get("sha256", "")
    extension = media.get("extension", "webp") if variant == "original" else "webp"
    if not re.fullmatch(r"[a-f0-9]{64}", digest) or extension not in IMAGE_EXTENSIONS.values():
        return None
    path = object_path(root, digest, extension)
    return path if path.is_file() else None


@lru_cache(maxsize=2)
def _reference_payload(path: Path, modified_ns: int, version: str) -> dict:
    catalog = structured_case_references()
    manifest = _read_manifest(path, modified_ns) if modified_ns else {}
    cases = []
    for reference in catalog["cases"]:
        source_id = reference["source_id"]
        entry = manifest.get(str(source_id))
        media = None
        if entry:
            media = {
                "kind": entry["kind"],
                **{f"{variant}_url": f"{MEDIA_PATH}/{version}/{source_id}/{variant}" for variant in VARIANTS},
            }
            if sample := entry.get("sample"):
                media["sample"] = {
                    "kind": "original",
                    "grid_url": f"{MEDIA_PATH}/{version}/{source_id}/sample-grid",
                    "original_url": f"{MEDIA_PATH}/{version}/{source_id}/original",
                    **{key: sample[key] for key in ("author", "permission_url") if sample.get(key)},
                }
        cases.append({**reference, "media": media})
    return {
        **catalog, "cases": cases, "media_version": version if manifest else None,
        "media_total": len(manifest), "original_total": sum("sample" in item for item in manifest.values()),
    }


def reference_payload(storage_dir: Path) -> dict:
    version = gallery_version()
    path = manifest_path(gallery_root(storage_dir), version)
    try:
        modified_ns = path.stat().st_mtime_ns
    except FileNotFoundError:
        modified_ns = 0
    return _reference_payload(path, modified_ns, version)
