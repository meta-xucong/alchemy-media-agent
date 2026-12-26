from __future__ import annotations

import hashlib
import io
import mimetypes
import re
from tempfile import NamedTemporaryFile
import zipfile
from collections import OrderedDict
from collections.abc import Iterable
from pathlib import Path

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings
from app.repositories import repository
from app.services.case_preview_urls import case_preview_asset_path
from app.services.github_source import github_raw_image_url

DEFAULT_CASE_THUMBNAIL_VARIANT = "grid"
CASE_THUMBNAIL_VERSION = "v2"
CASE_THUMBNAIL_VARIANTS = {
    "grid": {"size": (720, 900), "quality": 84},
    "preview": {"size": (1280, 1600), "quality": 88},
}
_ARCHIVE_MEMBER_INDEX_CACHE_MAX = 4
_MAX_RECOVERY_BYTES = 16 * 1024 * 1024
_RASTER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
_RASTER_FORMATS = {"JPEG", "PNG", "WEBP"}
_SNAPSHOT_VERSION = re.compile(r"github-[A-Za-z0-9_-]+")
_archive_member_index_cache: OrderedDict[tuple[str, int, int], dict[str, str]] = OrderedDict()


def read_case_asset(asset_path: str) -> tuple[bytes, str] | None:
    normalized_path = _normalize_asset_path(asset_path)
    if not normalized_path:
        return None
    content = _read_asset_bytes(normalized_path)
    if content is None:
        return None
    return content, _case_asset_media_type(content, normalized_path)


def _case_asset_media_type(content: bytes, asset_path: str) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    return mimetypes.guess_type(asset_path)[0] or "application/octet-stream"


def read_case_thumbnail(asset_path: str, variant: str = DEFAULT_CASE_THUMBNAIL_VARIANT) -> tuple[bytes, str] | None:
    normalized_path = _normalize_asset_path(asset_path)
    if not normalized_path:
        return None
    thumbnail_variant = _thumbnail_variant(variant)
    if not thumbnail_variant:
        return None
    snapshot_path = _active_snapshot_path()
    if snapshot_path is None:
        return None
    cache_path = _thumbnail_cache_path(normalized_path, snapshot_path, thumbnail_variant)
    if cache_path.exists():
        return cache_path.read_bytes(), "image/webp"
    original = _read_asset_bytes(normalized_path, snapshot_path=snapshot_path)
    if original is None:
        return None
    try:
        thumbnail = _make_thumbnail(original, thumbnail_variant)
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError):
        return None
    write_case_media_atomically(cache_path, thumbnail)
    return thumbnail, "image/webp"


def _normalize_asset_path(asset_path: str) -> str | None:
    normalized = asset_path.replace("\\", "/").lstrip("/")
    while normalized.startswith("../"):
        normalized = normalized[3:]
    if ".." in normalized.split("/"):
        return None
    if not normalized.startswith("images/"):
        return None
    return normalized


def _read_asset_bytes(asset_path: str, snapshot_path: Path | None = None) -> bytes | None:
    active_snapshot = snapshot_path or _active_snapshot_path()
    if active_snapshot is None:
        return None
    try:
        with zipfile.ZipFile(active_snapshot) as archive:
            member = _find_archive_member(archive, asset_path, active_snapshot)
            if member:
                content = archive.read(member)
                if content:
                    return content
    except (OSError, zipfile.BadZipFile):
        pass
    return _recover_case_asset(asset_path, active_snapshot.stem)


def _recover_case_asset(asset_path: str, source_version: str) -> bytes | None:
    revision = re.fullmatch(r"github-([0-9a-f]{12}|[0-9a-f]{40})", source_version)
    extension = Path(asset_path).suffix.lower()
    if revision is None or extension not in _RASTER_EXTENSIONS:
        return None
    digest = hashlib.sha256(f"{source_version}:{asset_path}".encode()).hexdigest()
    destination = settings.case_thumbnail_dir / "recovered" / f"{digest}{extension}"
    if destination.is_file():
        return destination.read_bytes()
    # A public media path can only recover a cover already published in this index.
    if not any(case.index_version.endswith(":" + source_version) and case_preview_asset_path(case.preview_url) == asset_path
               for case in repository.list_cases(active_only=True)):
        return None
    url = github_raw_image_url(revision[1], asset_path)
    try:
        with httpx.stream("GET", url, timeout=6, follow_redirects=False) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_bytes():
                content.extend(chunk)
                if len(content) > _MAX_RECOVERY_BYTES:
                    return None
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in _RASTER_FORMATS:
                return None
            image.verify()
        write_case_media_atomically(destination, content)
    except (httpx.HTTPError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    return bytes(content)


def write_case_media_atomically(path: Path, content: bytes | bytearray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def verify_local_case_media(
    previews: Iterable[str | None], index_version: str, snapshot_dir: Path, *, verify_bytes: bool = False,
) -> dict[str, int]:
    """Check that publishing this catalog needs no GitHub requests for images."""
    paths = [case_preview_asset_path(url) for url in previews]
    if not paths or "" in paths:
        raise ValueError(f"V2 case catalog has {paths.count('')} invalid preview paths across {len(paths)} cases")
    source_version = index_version.rsplit(":", 1)[-1]
    if not _SNAPSHOT_VERSION.fullmatch(source_version):
        raise ValueError("V2 case catalog has no GitHub snapshot version")
    snapshot = snapshot_dir / f"{source_version}.zip"
    unique_paths = sorted(set(paths))
    with zipfile.ZipFile(snapshot) as archive:
        members = _archive_member_index(archive, snapshot)
        absent = [path for path in unique_paths if path not in members or archive.getinfo(members[path]).file_size < 1]
        if absent:
            raise ValueError(f"V2 case snapshot is missing {len(absent)} images, including {', '.join(absent[:5])}")
        if verify_bytes:
            for path in unique_paths:
                try:
                    with Image.open(io.BytesIO(archive.read(members[path]))) as image:
                        if image.format not in _RASTER_FORMATS:
                            raise ValueError("unsupported raster format")
                        image.verify()
                except (OSError, SyntaxError, ValueError, zipfile.BadZipFile, Image.DecompressionBombError) as exc:
                    raise ValueError(f"V2 case snapshot contains an invalid image: {path}") from exc
    return {"cases": len(paths), "unique_images": len(unique_paths)}


def _thumbnail_cache_path(asset_path: str, snapshot_path: Path, variant: str) -> Path:
    return _versioned_thumbnail_path(asset_path, repository.get_active_index_version() or snapshot_path.stem, variant)


def _versioned_thumbnail_path(asset_path: str, index_version: str, variant: str) -> Path:
    spec = CASE_THUMBNAIL_VARIANTS[variant]
    digest = hashlib.sha1(
        f"{CASE_THUMBNAIL_VERSION}:{index_version}:{asset_path}:{variant}:{spec['size']}:{spec['quality']}".encode("utf-8")
    ).hexdigest()
    return settings.case_thumbnail_dir / digest[:2] / f"{digest}.webp"


def _card_path(grid: bytes) -> Path:
    digest = hashlib.sha256(grid).hexdigest()
    return settings.case_thumbnail_dir / "cards-v1" / digest[:2] / f"{digest}.webp"


def cached_case_grid(asset_path: str, version: str | None) -> Path | None:
    """The same cache key as a grid GET, without a cold snapshot read or source recovery."""
    active = repository.get_active_index_version()
    if not active or (version and version != active):
        return None
    return _versioned_thumbnail_path(asset_path, active, "grid")


def _complete_card(card: bytes, grid_size: int) -> bool:
    # A truncated cached file can still have a valid WebP signature. Check the
    # RIFF length without decoding the pixels on the search path.
    return (20 <= len(card) < grid_size and card[:4] == b"RIFF" and card[8:12] == b"WEBP"
            and int.from_bytes(card[4:8], "little") + 8 == len(card))


def warmed_card(grid_path: Path) -> bytes | None:
    """Search must not pay for thumbnail generation, including on a cache miss."""
    with grid_path.open("rb") as source:
        grid = source.read(512 * 1024 + 1)
    if not grid or len(grid) > 512 * 1024:
        return None
    with _card_path(grid).open("rb") as cached:
        card = cached.read(96 * 1024 + 1)
    if len(card) > 96 * 1024 or not _complete_card(card, len(grid)):
        return None
    return card


def card_thumbnail(grid: bytes) -> bytes:
    """Derive a two-density list card only from an already authorized grid."""
    path = _card_path(grid)
    try:
        cached = path.read_bytes()
        if _complete_card(cached, len(grid)):
            return cached
    except OSError:
        pass
    try:
        with Image.open(io.BytesIO(grid), formats=["WEBP"]) as image:
            if image.width <= 448 and image.height <= 560:
                return grid
            image.thumbnail((448, 560), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.save(output, format="WEBP", quality=78, method=3)
            card = output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        return grid
    if len(card) >= len(grid):
        return grid
    try:
        write_case_media_atomically(path, card)
    except OSError:
        pass  # A read-only cache must not break the catalog.
    return card


def _make_thumbnail(content: bytes, variant: str = DEFAULT_CASE_THUMBNAIL_VARIANT) -> bytes:
    spec = CASE_THUMBNAIL_VARIANTS[variant]
    with Image.open(io.BytesIO(content)) as image:
        image = ImageOps.exif_transpose(image)
        image.thumbnail(spec["size"], Image.Resampling.LANCZOS)
        if image.mode in {"RGBA", "LA", "P"}:
            canvas = Image.new("RGB", image.size, (255, 255, 255))
            if image.mode == "P":
                image = image.convert("RGBA")
            canvas.paste(image, mask=image.getchannel("A") if "A" in image.getbands() else None)
            image = canvas
        else:
            image = image.convert("RGB")
        output = io.BytesIO()
        image.save(output, format="WEBP", quality=spec["quality"], method=6)
        return output.getvalue()


def _thumbnail_variant(variant: str) -> str | None:
    normalized = (variant or DEFAULT_CASE_THUMBNAIL_VARIANT).strip().lower()
    return normalized if normalized in CASE_THUMBNAIL_VARIANTS else None


def _active_snapshot_path() -> Path | None:
    index_version = repository.get_active_index_version() or ""
    source_version = index_version.rsplit(":", 1)[-1] if ":" in index_version else index_version
    if _SNAPSHOT_VERSION.fullmatch(source_version):
        return settings.remote_snapshot_dir / f"{source_version}.zip"
    snapshots = sorted(settings.remote_snapshot_dir.glob("github-*.zip"), key=lambda path: path.stat().st_mtime, reverse=True)
    return snapshots[0] if snapshots else None


def _find_archive_member(archive: zipfile.ZipFile, asset_path: str, snapshot_path: Path) -> str | None:
    index = _archive_member_index(archive, snapshot_path)
    member = index.get(asset_path)
    if member:
        return member
    suffix = f"/{asset_path}"
    for name in archive.namelist():
        normalized = name.replace("\\", "/")
        if normalized == asset_path or normalized.endswith(suffix):
            return name
    return None


def _archive_member_index(archive: zipfile.ZipFile, snapshot_path: Path) -> dict[str, str]:
    cache_key = _archive_member_index_cache_key(snapshot_path)
    cached = _archive_member_index_cache.get(cache_key)
    if cached is not None:
        _archive_member_index_cache.move_to_end(cache_key)
        return cached
    index: dict[str, str] = {}
    for name in archive.namelist():
        normalized = name.replace("\\", "/")
        index.setdefault(normalized, name)
        images_position = normalized.find("images/")
        if images_position >= 0:
            index.setdefault(normalized[images_position:], name)
    _archive_member_index_cache[cache_key] = index
    if len(_archive_member_index_cache) > _ARCHIVE_MEMBER_INDEX_CACHE_MAX:
        _archive_member_index_cache.popitem(last=False)
    return index


def _archive_member_index_cache_key(snapshot_path: Path) -> tuple[str, int, int]:
    try:
        stat = snapshot_path.stat()
        return str(snapshot_path.resolve()), stat.st_mtime_ns, stat.st_size
    except OSError:
        return str(snapshot_path), 0, 0
