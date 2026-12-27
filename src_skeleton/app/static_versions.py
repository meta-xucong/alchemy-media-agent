"""Use identical content versions for shell links, capability discovery and downloads."""
import hashlib
from pathlib import Path

version_cache: dict[Path, tuple[int, int, str]] = {}


def asset_version(path: Path) -> str:
    stat = path.stat()
    cached = version_cache.get(path)
    if cached and cached[:2] == (stat.st_mtime_ns, stat.st_size):
        return cached[2]
    version = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    version_cache[path] = (stat.st_mtime_ns, stat.st_size, version)
    return version


def download_url(name: str) -> str:
    path = Path(__file__).parent / "static" / "downloads" / name
    return f"/static/downloads/{name}?v={asset_version(path)}"
