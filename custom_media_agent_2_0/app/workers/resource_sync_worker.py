from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import time

from app.config import PROJECT_ROOT, ensure_runtime_dirs, settings
from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.services.bootstrap import bootstrap_v2_repository
from app.services.case_thumbnail_prewarm import prewarm_case_thumbnails, prewarm_structured_cards
from app.services.resource_sync import describe_sync_error, sync_resource_provider


logger = logging.getLogger(__name__)


def refresh_case_discovery(result) -> str:
    """Only the sync worker builds indexes. Never fetch weights on a user request."""
    if result.status != "completed" or result.stats.get("adapter") != "github_archive":
        return "unchanged"
    if os.getenv("V2_SEARCH_INDEX"):
        return "managed"
    from app.services.case_vectors import WEIGHTS, model_root

    root = model_root()
    if not all((root / folder / name).is_file() for folder, name, _ in WEIGHTS.values()):
        return "builder_unavailable"
    # Release the encoder memory when the build exits. A failed enhancement
    # must never mark an otherwise valid published catalog as failed.
    try:
        subprocess.run([sys.executable, str(PROJECT_ROOT / "scripts" / "build_case_search.py")],
                       check=True, timeout=3600)
    except (OSError, subprocess.SubprocessError):
        logger.exception("V2 discovery refresh failed, keeping the previous visual index")
        return "retained"
    return "updated"


def _prewarm(variant: str, limit: int) -> dict:
    limit = max(0, limit)
    result = prewarm_case_thumbnails(variant=variant, limit=limit)
    payload = result.as_dict()
    if variant == "grid" and (not limit or result.attempted < limit):
        payload["structured_attempted"] = prewarm_structured_cards(
            settings.storage_dir, limit=limit - result.attempted if limit else 0,
        )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Custom Media Agent 2.0 provider sync worker.")
    parser.add_argument("--provider-id", default=EVOLINKAI_PROVIDER_ID)
    parser.add_argument("--mode", choices=["auto", "seed", "remote"], default="auto")
    parser.add_argument("--once", action="store_true", help="Run one provider sync and exit.")
    parser.add_argument("--interval-minutes", type=int, default=settings.resource_sync_interval_minutes)
    parser.add_argument("--prewarm-only", action="store_true", help="Only prewarm case thumbnails for the current index.")
    parser.add_argument("--skip-prewarm", action="store_true", help="Skip thumbnail prewarm after a successful sync.")
    parser.add_argument("--prewarm-limit", type=int, default=settings.case_thumbnail_prewarm_limit)
    parser.add_argument("--prewarm-variant", default=settings.case_thumbnail_prewarm_variant)
    args = parser.parse_args()

    ensure_runtime_dirs()
    bootstrap_v2_repository(seed_cases=True)

    while True:
        try:
            if args.prewarm_only:
                prewarm = _prewarm(args.prewarm_variant, args.prewarm_limit)
                print({"provider_id": args.provider_id, "status": "prewarmed", "thumbnail_prewarm": prewarm}, flush=True)
                if args.once:
                    return
                time.sleep(max(60, args.interval_minutes * 60))
                continue

            result = sync_resource_provider(args.provider_id, mode=args.mode)  # type: ignore[arg-type]
            discovery = refresh_case_discovery(result)
            prewarm_payload = None
            if result.status == "completed" and settings.case_thumbnail_prewarm_enabled and not args.skip_prewarm:
                prewarm_payload = _prewarm(args.prewarm_variant, args.prewarm_limit)
            print(
                {
                    "provider_id": result.provider_id,
                    "sync_run_id": result.sync_run_id,
                    "status": result.status,
                    "source_version": result.source_version,
                    "stats": result.stats,
                    "case_discovery": discovery,
                    "thumbnail_prewarm": prewarm_payload,
                },
                flush=True,
            )
        except Exception as exc:
            error = describe_sync_error(exc)
            logger.exception(
                "resource_sync_worker_failed provider_id=%s error_type=%s path=%s",
                args.provider_id,
                error.get("error_type"),
                error.get("path"),
            )
            print({"provider_id": args.provider_id, "status": "failed", "error": error}, flush=True)

        if args.once:
            return
        time.sleep(max(60, args.interval_minutes * 60))


if __name__ == "__main__":
    main()
