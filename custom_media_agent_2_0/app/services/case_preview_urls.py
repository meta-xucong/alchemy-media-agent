from __future__ import annotations

import base64
import binascii
import re
from urllib.parse import ParseResult, quote, unquote, urlparse

from app.services.github_source import allowed_case_repo_keys


def thumbnail_asset_path(path: str) -> str:
    """Map a browser thumbnail ID to the existing snapshot and cache key."""
    if not path.startswith("id/"):
        return path
    key = path[3:]
    # One directory and one raster filename (7..511 ASCII bytes) as
    # canonical, unpadded base64url. No additional URL decoding is needed.
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,682}", key):
        return ""
    try:
        raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
    except binascii.Error:
        return ""
    if base64.urlsafe_b64encode(raw).rstrip(b"=") != key.encode("ascii"):
        return ""
    if not re.fullmatch(rb"[A-Za-z0-9_-]{1,255}/[A-Za-z0-9_.-]{1,250}\.(?:jpe?g|png|webp)", raw, re.I):
        return ""
    return "images/" + raw.decode("ascii")


def normalize_case_preview_url(url: str | None) -> str | None:
    cleaned = str(url or "").strip()
    if not cleaned:
        return None
    if cleaned.startswith("/api/v2/"):
        return cleaned
    return local_case_preview_url(cleaned) or cleaned


def local_case_preview_url(url: str | None) -> str | None:
    """Public case image field. Source links are separate from image URLs."""
    asset_path = case_preview_asset_path(url)
    return _case_thumbnail_url(asset_path) if asset_path else None


def case_preview_asset_path(url: str | None) -> str:
    cleaned = str(url or "").strip()
    if not cleaned:
        return ""
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return ""
    if cleaned.startswith(("/api/v2/case-thumbnails/", "/api/v2/case-assets/")):
        asset_path = unquote(parsed.path.split("/", 4)[-1])
        if asset_path.startswith(("grid/", "preview/")):
            asset_path = asset_path.split("/", 1)[1]
            if cleaned.startswith("/api/v2/case-thumbnails/"):
                asset_path = thumbnail_asset_path(asset_path)
    elif parsed.scheme.lower() in {"http", "https"}:
        return _github_repo_image_path(parsed) or ""
    elif parsed.scheme or parsed.netloc:
        return ""
    else:
        asset_path = unquote(parsed.path.replace("\\", "/"))
    while asset_path.startswith("./"):
        asset_path = asset_path[2:]
    while asset_path.startswith("../"):
        asset_path = asset_path[3:]
    asset_path = asset_path.lstrip("/")
    return _image_path_from_parts(asset_path.split("/")) if asset_path.startswith("images/") else ""


def _case_thumbnail_url(asset_path: str) -> str:
    return f"/api/v2/case-thumbnails/{quote(asset_path, safe='/')}"


def _github_repo_image_path(parsed: ParseResult) -> str | None:
    host = parsed.netloc.lower()
    path_parts = [unquote(part) for part in parsed.path.replace("\\", "/").split("/") if part]
    if host == "raw.githubusercontent.com":
        if len(path_parts) < 4:
            return None
        owner, repo = path_parts[0].lower(), path_parts[1].lower()
        if (owner, repo) not in allowed_case_repo_keys():
            return None
        return _image_path_from_parts(path_parts[2:])
    if host == "github.com":
        if len(path_parts) < 6:
            return None
        owner, repo = path_parts[0].lower(), path_parts[1].lower()
        if (owner, repo) not in allowed_case_repo_keys():
            return None
        return _image_path_from_parts(path_parts[4:] if path_parts[2] == "blob" else path_parts[2:])
    return None


def _image_path_from_parts(parts: list[str]) -> str:
    try:
        image_index = parts.index("images")
    except ValueError:
        return ""
    segments = parts[image_index:]
    if len(segments) < 2 or any(part in {"", ".", ".."} or "\\" in part or "/" in part for part in segments):
        return ""
    return "/".join(segments)
