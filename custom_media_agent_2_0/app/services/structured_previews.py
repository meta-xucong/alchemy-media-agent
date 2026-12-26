"""Read-only thumbnail projection for the ranked results and the template picker."""

import base64
import logging
import re
from functools import lru_cache
from pathlib import Path

from app.schemas import EvolinkCaseSearchResponse
from app.services.case_assets import cached_case_grid, warmed_card
from app.services.case_preview_urls import case_preview_asset_path
from app.services.structured_case_gallery import gallery_root, gallery_version, manifest_path, media_file, reference_payload
from app.services.structured_templates import CASE_PREFIX

logger = logging.getLogger(__name__)

# One exact ID per decoded tile in the browser's bounded search cache.
_CARD_HINT = re.compile(r"card-v1(?:,case_[A-Za-z0-9_-]{1,123}){0,32}")


def search_lead_card(result: EvolinkCaseSearchResponse, storage_dir: Path, hint: str) -> dict | None:
    """Only the authorized first row selects bytes. Client IDs can only suppress transmission."""
    if not hint or not _CARD_HINT.fullmatch(hint):
        return None
    rows = result.cases or result.related_cases
    if not rows or rows[0].case_id in hint.split(",")[1:]:
        return None
    row = rows[0]
    url = row.preview_url or ""
    try:
        if row.case_id.startswith(CASE_PREFIX):
            match = re.fullmatch(r"/api/v2/structured-templates/media/([a-f0-9]{16})/([1-9]\d*)/(sample-grid|grid)", url)
            if not match or row.case_id != CASE_PREFIX + match[2]:
                return None
            path = media_file(storage_dir, match[1], int(match[2]), match[3])
        elif url.startswith("/api/v2/case-thumbnails/"):
            asset = case_preview_asset_path(url)
            path = cached_case_grid(asset, row.index_version) if asset else None
        else:
            return None
        card = warmed_card(path) if path else None
    except FileNotFoundError:
        return None
    except Exception:
        # A missing/corrupt optional cache must not make the ranked page unavailable.
        logger.warning("Could not read a warmed search card", exc_info=True)
        return None
    if card:
        return {"case_id": row.case_id, "preview_url": url, "webp": base64.b64encode(card).decode("ascii")}
    return None


def gallery_revision(storage_dir: Path) -> str:
    version = gallery_version()
    try:
        stamp = manifest_path(gallery_root(storage_dir), version).stat().st_mtime_ns
    except OSError:
        stamp = 0
    return f"{version}:{stamp}"


@lru_cache(maxsize=2)
def grid_urls(storage_dir: Path, revision: str) -> dict[str, str]:
    # Use the same published sample/illustration decision as the full directory.
    # Keep the projection separate from the immutable search and generation index.
    try:
        return {
            f"{CASE_PREFIX}{row['source_id']}": (media.get("sample") or media)["grid_url"]
            for row in reference_payload(storage_dir)["cases"]
            if (media := row.get("media"))
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # A partial or invalid manifest must not turn a valid search into a 500.
        logger.warning("V2 preview directory unavailable at revision %s", revision, exc_info=True)
        return {}


def search_previews(result: EvolinkCaseSearchResponse, storage_dir: Path) -> EvolinkCaseSearchResponse:
    fields = ("cases", "related_cases", "first_match_variants")
    if not any(row.case_id.startswith(CASE_PREFIX) for name in fields for row in getattr(result, name)):
        return result
    urls = grid_urls(storage_dir, gallery_revision(storage_dir))
    if not urls:
        return result
    return result.model_copy(update={
        name: [
            row.model_copy(update={"preview_url": urls[row.case_id]}) if row.case_id in urls else row
            for row in getattr(result, name)
        ] for name in fields
    })


def catalog_previews(catalog: dict, urls: dict[str, str]) -> dict:
    if not urls:
        return catalog
    return {**catalog, "groups": [
        {**group, "cases": [
            {**card, "preview_url": urls[card["case_id"]]} if card["case_id"] in urls else card
            for card in group["cases"]
        ]} for group in catalog["groups"]
    ]}
