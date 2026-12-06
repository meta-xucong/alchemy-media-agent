"""Stage diagrams and optional source images for the pinned V2 case catalog."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
from pathlib import Path
from tarfile import open as open_archive
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import urlopen

from PIL import Image, ImageOps

from app.services.structured_case_art import SIZE, render_case, render_source_layout
from app.services.structured_case_gallery import (
    IMAGE_EXTENSIONS, MAX_ORIGINAL_BYTES, ORIGINALS_DATA, VARIANTS, gallery_root, gallery_version, manifest_path,
    object_path, read_manifest,
)
from app.services.structured_templates import (
    SOURCE_REPO, SOURCE_REVISION, structured_case_references, structured_template_catalog,
)

TARGETS = {"grid": ((512, 640), 78), "preview": (SIZE, 88)}
MAX_MEDIA_BYTES = 2 * 1024 * 1024


def _allowed_originals(references: dict[str, dict]) -> dict:
    approved = json.loads(ORIGINALS_DATA.read_text(encoding="utf-8"))
    for source_id, record in approved.items():
        if source_id not in references:
            raise ValueError(f"Unrecognized original case {source_id}")
        permission = urlsplit(record.get("permission_url", ""))
        if permission.geturl() and (permission.scheme != "https" or not permission.hostname or permission.username):
            raise ValueError(f"Invalid permission URL for case {source_id}")
        if (not re.fullmatch(r"data/images/[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp)", record["path"])
                or not re.fullmatch(r"[0-9a-f]{40}", record["git_blob"])):
            raise ValueError(f"Incomplete approved original record {source_id}")
    return approved


def _git_blob_digest(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def _original_images(approved: dict, source_archive: Path | None):
    if not approved:
        return
    remaining = {}
    for source_id, record in approved.items():
        remaining.setdefault(record["path"], []).append(source_id)
    url = f"https://codeload.github.com/{SOURCE_REPO}/tar.gz/{SOURCE_REVISION}"
    source = source_archive.open("rb") if source_archive else urlopen(url, timeout=60)
    with source, open_archive(fileobj=source, mode="r|gz") as archive:
        for member in archive:
            _, _, path = member.name.partition("/")
            if path not in remaining:
                continue
            if not member.isfile() or not 0 < member.size <= MAX_ORIGINAL_BYTES:
                raise ValueError(f"Invalid source image in pinned archive: {path}")
            with archive.extractfile(member) as image_file:
                raw = image_file.read()
            digest = _git_blob_digest(raw)
            for source_id in remaining.pop(path):
                if digest != approved[source_id]["git_blob"]:
                    raise ValueError(f"Pinned source image does not match: {path}")
                yield source_id, raw
            if not remaining:
                break
    if remaining:
        raise ValueError(f"Missing approved images in pinned archive: {len(remaining)}")


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def _save_variant(root: Path, image: Image.Image, variant: str) -> dict:
    dimensions, quality = TARGETS[variant]
    fitted = image.copy()
    fitted.thumbnail(dimensions, Image.Resampling.LANCZOS)
    while quality >= 54:
        encoded = io.BytesIO()
        fitted.save(encoded, format="WEBP", quality=quality, method=2)
        data = encoded.getvalue()
        if len(data) <= MAX_MEDIA_BYTES:
            break
        quality -= 8
    else:
        raise ValueError(f"Cannot fit {variant} image into the workbench media limit")
    return _save_media(root, data, "webp", fitted.size)


def _save_media(root: Path, data: bytes, extension: str, size: tuple[int, int]) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    destination = object_path(root, digest, extension)
    if not destination.is_file() or destination.read_bytes() != data:
        _write_atomic(destination, data)
    return {"sha256": digest, "bytes": len(data), "width": size[0], "height": size[1], "extension": extension}


def _sample_credit(reference: dict, approval: dict) -> dict:
    return {
        "author": approval.get("author") or reference.get("attribution") or "",
        "permission_url": approval.get("permission_url") or "",
    }


def _illustration(root: Path, image: Image.Image) -> dict:
    return {"kind": "illustration", **{variant: _save_variant(root, image, variant) for variant in VARIANTS}}


def _cached_originals(root: Path, approved: dict):
    """Reuse exact source objects already indexed on the persistent volume."""
    remaining = set(approved)
    manifests = sorted((root / "manifests").glob("*.json"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
    for manifest in manifests:
        prior = read_manifest(root, manifest.stem)
        for source_id in sorted(remaining.intersection(prior)):
            media = prior[source_id].get("sample", {}).get("original", {})
            digest, extension = media.get("sha256", ""), media.get("extension", "")
            if not re.fullmatch(r"[a-f0-9]{64}", digest) or extension not in IMAGE_EXTENSIONS.values():
                continue
            path = object_path(root, digest, extension)
            if not path.is_file() or not 0 < path.stat().st_size <= MAX_ORIGINAL_BYTES:
                continue
            raw = path.read_bytes()
            if _git_blob_digest(raw) == approved[source_id]["git_blob"]:
                remaining.remove(source_id)
                yield source_id, raw
        if not remaining:
            return


def _prepare_source_case(root: Path, reference: dict, approval: dict, raw: bytes) -> dict:
    with Image.open(io.BytesIO(raw)) as image:
        extension = IMAGE_EXTENSIONS.get(image.format)
        if not extension:
            raise ValueError(f"Unsupported original format: {approval['path']}")
        with ImageOps.exif_transpose(image).convert("RGBA") as oriented:
            with render_source_layout(oriented) as study:
                entry = _illustration(root, study)
            grid = _save_variant(root, oriented, "grid")
        full = _save_media(root, raw, extension, image.size)
    entry["sample"] = {"grid": grid, "original": full, **_sample_credit(reference, approval)}
    return entry


def _validate_image(root: Path, metadata: dict, label: str,
                    *, dimensions: tuple[int, int] | None = None, git_blob: str | None = None) -> None:
    digest = metadata["sha256"]
    extension = metadata["extension"] if git_blob else "webp"
    if not re.fullmatch(r"[a-f0-9]{64}", digest) or extension not in IMAGE_EXTENSIONS.values():
        raise ValueError(f"Invalid image path for {label}")
    data = object_path(root, digest, extension).read_bytes()
    byte_limit = MAX_ORIGINAL_BYTES if git_blob else MAX_MEDIA_BYTES
    if (not 0 < len(data) <= byte_limit or metadata["bytes"] != len(data)
            or hashlib.sha256(data).hexdigest() != digest or (git_blob and _git_blob_digest(data) != git_blob)):
        raise ValueError(f"Wrong image contents for {label}")
    with Image.open(io.BytesIO(data)) as image:
        if (IMAGE_EXTENSIONS.get(image.format) != extension or image.size != (metadata["width"], metadata["height"])
                or (dimensions and any(actual > expected for actual, expected in zip(image.size, dimensions)))):
            raise ValueError(f"Wrong image dimensions or format for {label}")
        image.verify()


def _validate(root: Path, manifest: dict, references: dict, approved: dict) -> None:
    if set(manifest) != set(references):
        raise ValueError("Gallery manifest does not cover the reference catalog")
    for source_id, entry in manifest.items():
        if entry["kind"] != "illustration":
            raise ValueError(f"Missing default illustration for case {source_id}")
        for variant in VARIANTS:
            _validate_image(root, entry[variant], f"case {source_id} {variant}", dimensions=TARGETS[variant][0])
        approval, sample = approved.get(source_id), entry.get("sample")
        if approval:
            credit = _sample_credit(references[source_id], approval)
            if not sample or any(sample.get(key) != value for key, value in credit.items()):
                raise ValueError(f"Original case {source_id} does not match approved source and credit")
            reference_grid = sample["grid"]
            _validate_image(root, reference_grid, f"case {source_id} sample grid", dimensions=TARGETS["grid"][0])
            _validate_image(root, sample["original"], f"case {source_id} original", git_blob=approval["git_blob"])
            # Both thumbnails must occupy the same frame before and after hover.
            grid = entry["grid"]
            if any(abs(grid[side] - reference_grid[side]) > 1 for side in ("width", "height")):
                raise ValueError(f"Schematic frame differs from original case {source_id}")
        elif sample:
            raise ValueError(f"Unapproved original for case {source_id}")


def prepare_gallery(storage_dir: Path, *, verify: bool = False, source_archive: Path | None = None) -> dict:
    catalog = structured_case_references()
    references = {str(row["source_id"]): row for row in catalog["cases"]}
    if len(references) != catalog["total"] or not references:
        raise ValueError("Reference directory contains missing or duplicate case IDs")
    root = gallery_root(storage_dir)
    version = gallery_version()
    approved = _allowed_originals(references)
    manifest = read_manifest(root, version)
    if verify or manifest:
        _validate(root, manifest, references, approved)
        return manifest
    templates = {str(card["source_id"]): card for group in structured_template_catalog()["groups"] for card in group["cases"]}
    if source_archive is None:
        for source_id, raw in _cached_originals(root, approved):
            manifest[source_id] = _prepare_source_case(root, references[source_id], approved[source_id], raw)
    missing = {source_id: approval for source_id, approval in approved.items() if source_id not in manifest}
    for source_id, raw in _original_images(missing, source_archive):
        manifest[source_id] = _prepare_source_case(root, references[source_id], approved[source_id], raw)
    for source_id, reference in references.items():
        if source_id not in manifest:
            with render_case(reference, templates.get(source_id)) as image:
                manifest[source_id] = _illustration(root, image)
    _validate(root, manifest, references, approved)
    _write_atomic(manifest_path(root, version), json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage-dir", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--source-archive", type=Path, help="Build from a local copy of the pinned GitHub archive")
    args = parser.parse_args()
    manifest = prepare_gallery(args.storage_dir, verify=args.verify, source_archive=args.source_archive)
    samples = [entry["sample"] for entry in manifest.values() if "sample" in entry]
    total_bytes = sum(entry[variant]["bytes"] for entry in manifest.values() for variant in VARIANTS)
    total_bytes += sum(sample[key]["bytes"] for sample in samples for key in ("grid", "original"))
    print(f"structured_case_gallery={gallery_version()} cases={len(manifest)} originals={len(samples)} bytes={total_bytes}")


if __name__ == "__main__":
    main()
