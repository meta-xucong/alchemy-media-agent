from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

from app.repositories import repository
from app.services.bootstrap import bootstrap_v2_repository
from app.services import structured_case_gallery as gallery
from app.services.case_assets import card_thumbnail, read_case_thumbnail
from app.services.case_preview_urls import case_preview_asset_path


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CaseThumbnailPrewarmResult:
    variant: str
    attempted: int
    succeeded: int
    failed: int
    skipped: int

    def as_dict(self) -> dict[str, int | str]:
        return {
            "variant": self.variant,
            "attempted": self.attempted,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "skipped": self.skipped,
        }


def prewarm_case_thumbnails(*, variant: str = "grid", limit: int = 0) -> CaseThumbnailPrewarmResult:
    bootstrap_v2_repository(seed_cases=True)
    asset_paths = _template_asset_paths(limit=limit)
    attempted = 0
    succeeded = 0
    failed = 0
    for asset_path in asset_paths:
        attempted += 1
        try:
            thumbnail = read_case_thumbnail(asset_path, variant=variant)
            if thumbnail and variant == "grid" and thumbnail[1] == "image/webp":
                card_thumbnail(thumbnail[0])
        except OSError:
            # Thumbnail prewarming is auxiliary.  A stale cache ownership
            # issue must not turn a successfully published case index into a
            # failed provider sync; the next read can retry this asset.
            logger.warning("case_thumbnail_prewarm_failed asset_path=%s", asset_path, exc_info=True)
            thumbnail = None
        if thumbnail:
            succeeded += 1
        else:
            failed += 1
    return CaseThumbnailPrewarmResult(
        variant=variant,
        attempted=attempted,
        succeeded=succeeded,
        failed=failed,
        skipped=max(0, len(repository.list_cases(active_only=True)) - attempted),
    )


def prewarm_structured_cards(storage_dir: Path, *, limit: int = 0) -> int:
    """Read only the displayed grid from the existing published gallery."""
    try:
        catalog = gallery.reference_payload(storage_dir)
        version = catalog.get("media_version")
        if not version:
            return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        logger.warning("Structured grid directory unavailable for prewarm", exc_info=True)
        return 0
    attempted = 0
    for row in catalog["cases"]:
        if limit and attempted >= limit:
            break
        media = row.get("media")
        if not media:
            continue
        attempted += 1
        variant = "sample-grid" if media.get("sample") else "grid"
        try:
            path = gallery.media_file(storage_dir, version, row["source_id"], variant)
            if path:
                card_thumbnail(path.read_bytes())
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            logger.warning("Structured grid unavailable for prewarm", exc_info=True)
    return attempted


def _template_asset_paths(*, limit: int = 0) -> list[str]:
    cases = repository.list_cases(active_only=True)
    cases.sort(key=lambda case: (-case.quality_score, case.category, case.title, case.case_id))
    paths: list[str] = []
    seen: set[str] = set()
    for case in cases:
        asset_path = case_preview_asset_path(case.preview_url)
        if not asset_path or asset_path in seen:
            continue
        paths.append(asset_path)
        seen.add(asset_path)
        if limit > 0 and len(paths) >= limit:
            break
    return paths
