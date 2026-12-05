from __future__ import annotations

import re
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from app.config import settings
from app.services.case_parser import MarkdownCaseDocument
from app.services.github_source import github_archive_url, github_commit_api_url


CANONICAL_CASE_FILES = {
    "cases/ad-creative.md",
    "cases/character.md",
    "cases/comparison.md",
    "cases/ecommerce.md",
    "cases/portrait.md",
    "cases/poster.md",
    "cases/ui.md",
}


def fetch_evolinkai_github_cases() -> tuple[str, list[MarkdownCaseDocument]]:
    timeout = httpx.Timeout(settings.github_sync_timeout_seconds)
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        source_version = _fetch_commit_sha(client)
        snapshot_path = settings.remote_snapshot_dir / f"{source_version}.zip"
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        stream = NamedTemporaryFile(dir=snapshot_path.parent, suffix=".tmp", delete=False)
        path = Path(stream.name)
        try:
            with stream, client.stream("GET", github_archive_url(source_version.removeprefix("github-"))) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                    stream.write(chunk)
            documents = _extract_case_markdown(path)
            if not documents:
                raise RuntimeError("GitHub archive did not contain cases/*.md files.")
            path.replace(snapshot_path)
        finally:
            path.unlink(missing_ok=True)
    return source_version, documents


def fetch_evolinkai_source_version() -> str:
    timeout = httpx.Timeout(settings.github_sync_timeout_seconds)
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        return _fetch_commit_sha(client)


def _fetch_commit_sha(client: httpx.Client) -> str:
    response = client.get(github_commit_api_url(), headers={"Accept": "application/vnd.github+json"})
    response.raise_for_status()
    sha = str(response.json().get("sha") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("GitHub did not return a valid case library commit")
    return f"github-{sha[:12]}"


def _extract_case_markdown(path: Path) -> list[MarkdownCaseDocument]:
    documents: list[MarkdownCaseDocument] = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            normalized = info.filename.replace("\\", "/")
            parts = normalized.split("/", 1)
            relative = parts[1] if len(parts) == 2 else normalized
            if relative not in CANONICAL_CASE_FILES:
                continue
            with archive.open(info) as file:
                text = file.read().decode("utf-8")
            documents.append(MarkdownCaseDocument(path=relative, text=text))
    documents.sort(key=lambda item: item.path)
    return documents
