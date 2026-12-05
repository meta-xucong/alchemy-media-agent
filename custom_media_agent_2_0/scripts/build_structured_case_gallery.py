"""Stage and verify both image sizes for the pinned structured case catalog."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import urlopen

from PIL import Image, ImageOps

from app.services.structured_case_art import SIZE, render_case
from app.services.structured_case_gallery import (
    ORIGINALS_DATA, VARIANTS, gallery_root, gallery_version, manifest_path, object_path, read_manifest,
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
        permission = urlsplit(record["permission_url"])
        if (permission.scheme != "https" or not permission.hostname or permission.username
                or not record["author"].strip()
                or not re.fullmatch(r"data/images/[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp)", record["path"])
                or not re.fullmatch(r"[0-9a-f]{40}", record["git_blob"])):
            raise ValueError(f"Incomplete approved original record {source_id}")
    return approved


def _get_original(record: dict) -> Image.Image:
    url = f"https://raw.githubusercontent.com/{SOURCE_REPO}/{SOURCE_REVISION}/{record['path']}"
    limit = 20 * 1024 * 1024
    with urlopen(url, timeout=25) as response:
        raw = response.read(limit + 1)
    blob_hash = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if len(raw) > limit or blob_hash != record["git_blob"]:
        raise ValueError(f"Pinned source image does not match: {record['path']}")
    with Image.open(io.BytesIO(raw)) as source:
        oriented = ImageOps.exif_transpose(source).convert("RGBA")
        canvas = Image.new("RGB", oriented.size, "#faf9f7")
        canvas.paste(oriented, mask=oriented.getchannel("A"))
        return canvas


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
    digest = hashlib.sha256(data).hexdigest()
    destination = object_path(root, digest)
    if not destination.is_file() or destination.read_bytes() != data:
        _write_atomic(destination, data)
    return {"sha256": digest, "bytes": len(data), "width": fitted.width, "height": fitted.height}


def _validate(root: Path, manifest: dict, references: dict, approved: dict) -> None:
    if set(manifest) != set(references):
        raise ValueError("Gallery manifest does not cover the reference catalog")
    for source_id, entry in manifest.items():
        if source_id in approved:
            if entry["kind"] != "original" or any(
                entry[k] != approved[source_id][k] for k in ("author", "permission_url")
            ):
                raise ValueError(f"Original case {source_id} does not match approved source and credit")
        elif entry["kind"] != "illustration":
            raise ValueError(f"Unapproved original for case {source_id}")
        for variant in VARIANTS:
            metadata = entry[variant]
            digest = metadata["sha256"]
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"Invalid image path for case {source_id}")
            data = object_path(root, digest).read_bytes()
            dimensions, _ = TARGETS[variant]
            if (not 0 < len(data) <= MAX_MEDIA_BYTES or metadata["bytes"] != len(data)
                    or hashlib.sha256(data).hexdigest() != digest):
                raise ValueError(f"Wrong image contents for case {source_id} {variant}")
            with Image.open(io.BytesIO(data)) as image:
                if (image.format != "WEBP" or image.size != (metadata["width"], metadata["height"])
                        or any(actual > expected for actual, expected in zip(image.size, dimensions))):
                    raise ValueError(f"Wrong image dimensions for case {source_id} {variant}")
                image.verify()


def prepare_gallery(storage_dir: Path, *, verify: bool = False) -> dict:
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
    for source_id, reference in references.items():
        record = approved.get(source_id)
        entry = {"kind": "illustration"} if record is None else {
            "kind": "original", "author": record["author"], "permission_url": record["permission_url"],
        }
        image = render_case(reference, templates.get(source_id)) if record is None else _get_original(record)
        with image:
            for variant in VARIANTS:
                entry[variant] = _save_variant(root, image, variant)
        manifest[source_id] = entry
    _validate(root, manifest, references, approved)
    _write_atomic(manifest_path(root, version), json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage-dir", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    manifest = prepare_gallery(args.storage_dir, verify=args.verify)
    total_bytes = sum(image["bytes"] for entry in manifest.values() for image in (entry["grid"], entry["preview"]))
    print(f"structured_case_gallery={gallery_version()} cases={len(manifest)} variants={len(manifest) * 2} bytes={total_bytes}")


if __name__ == "__main__":
    main()
