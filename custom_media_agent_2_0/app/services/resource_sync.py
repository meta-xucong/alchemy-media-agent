from __future__ import annotations

from typing import Literal
from zipfile import BadZipFile

from app.config import settings
from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID, build_evolinkai_provider, load_seed_cases
from app.repositories import repository
from app.repositories.memory import utc_now
from app.services.case_assets import verify_local_case_media
from app.schemas import ProviderSyncRun, ResourceProvider
from app.services.case_index_store import save_case_index
from app.services.case_parser import parse_evolinkai_markdown_cases
from app.services.github_archive import fetch_evolinkai_github_cases, fetch_evolinkai_source_version
from app.services.ids import new_id


SyncMode = Literal["auto", "seed", "remote"]


def describe_sync_error(exc: BaseException) -> dict[str, object]:
    """Return safe, structured diagnostics for a sync failure.

    The sync state machine must keep its old-index fallback behavior.  This
    helper only makes the failure observable enough to identify the failing
    stage/path on a remote worker; it must not be used as a creative fallback.
    """

    details: dict[str, object] = {
        "error_type": type(exc).__name__,
        "message": str(exc) or repr(exc),
    }
    if isinstance(exc, PermissionError):
        details["cause_code"] = "permission_denied"
    if getattr(exc, "errno", None) is not None:
        details["errno"] = exc.errno
    if getattr(exc, "filename", None) is not None:
        details["path"] = str(exc.filename)
    if getattr(exc, "filename2", None) is not None:
        details["path2"] = str(exc.filename2)
    return details


def list_resource_providers() -> list[ResourceProvider]:
    ensure_default_provider()
    return repository.list_providers()


def ensure_default_provider() -> ResourceProvider:
    provider = repository.get_provider(EVOLINKAI_PROVIDER_ID)
    if provider:
        return provider
    return repository.upsert_provider(build_evolinkai_provider())


def sync_resource_provider(provider_id: str, mode: SyncMode = "auto") -> ProviderSyncRun:
    provider = repository.get_provider(provider_id)
    if not provider:
        if provider_id == EVOLINKAI_PROVIDER_ID:
            provider = ensure_default_provider()
        else:
            raise KeyError(f"Unknown resource provider: {provider_id}")

    started_at = utc_now()
    sync_run = ProviderSyncRun(
        sync_run_id=new_id("sync"),
        provider_id=provider.provider_id,
        status="fetching",
        started_at=started_at,
    )
    repository.save_sync_run(sync_run)

    if provider.provider_id != EVOLINKAI_PROVIDER_ID:
        failed = sync_run.model_copy(
            update={
                "status": "failed",
                "finished_at": utc_now(),
                "error": {
                    "error_code": "provider_not_supported",
                    "message": f"Provider {provider.provider_id} does not have an adapter yet.",
                    "retryable": False,
                },
            }
        )
        return repository.save_sync_run(failed)

    try:
        if _should_use_remote(mode):
            source_version = fetch_evolinkai_source_version()
            expected_index_version = f"{provider.provider_id}:{source_version}"
            current_cases = repository.list_cases(active_only=True)
            if provider.active_index_version == expected_index_version and current_cases and _case_index_has_preview_assets(current_cases):
                finished_at = utc_now()
                completed = sync_run.model_copy(
                    update={
                        "status": "completed",
                        "source_version": source_version,
                        "finished_at": finished_at,
                        "stats": {
                            "cases_published": len(current_cases),
                            "adapter": "github_commit_check",
                            "index_version": expected_index_version,
                            "case_index_path": str(settings.case_index_path),
                            "skipped": True,
                            "skip_reason": "local index already matches GitHub main commit",
                        },
                    }
                )
                repository.upsert_provider(provider.model_copy(update={"last_sync_at": finished_at}))
                return repository.save_sync_run(completed)
        source_version, cases, adapter = _load_provider_cases(mode)
        if cases and adapter == "github_archive":
            verify_local_case_media(
                (case.preview_url for case in cases), source_version, settings.remote_snapshot_dir, verify_bytes=True,
            )
    except Exception as exc:
        error_details = describe_sync_error(exc)
        failed = sync_run.model_copy(
            update={
                "status": "failed",
                "finished_at": utc_now(),
                "error": {
                    "error_code": "provider_sync_failed",
                    "message": error_details["message"],
                    **{key: value for key, value in error_details.items() if key != "message"},
                    "retryable": True,
                    "safe_fallback": "Keep the previously active case index.",
                },
            }
        )
        return repository.save_sync_run(failed)

    if not cases:
        failed = sync_run.model_copy(
            update={
                "status": "failed",
                "finished_at": utc_now(),
                "error": {
                    "error_code": "empty_case_index",
                    "message": "Provider sync produced no PromptCase records.",
                    "retryable": True,
                    "safe_fallback": "Keep the previously active case index.",
                },
            }
        )
        return repository.save_sync_run(failed)

    repository.replace_cases_for_provider(provider.provider_id, cases)
    index_path = save_case_index(cases)
    finished_at = utc_now()
    updated_provider = provider.model_copy(
        update={
            "last_sync_at": finished_at,
            "active_index_version": cases[0].index_version if cases else None,
        }
    )
    repository.upsert_provider(updated_provider)
    from app.services.case_intelligence import prewarm_case_search_index

    prewarm_case_search_index()
    completed = sync_run.model_copy(
        update={
            "status": "completed",
            "source_version": source_version,
            "finished_at": finished_at,
            "stats": {
                "cases_published": len(cases),
                "adapter": adapter,
                "index_version": cases[0].index_version if cases else None,
                "case_index_path": str(index_path),
            },
        }
    )
    return repository.save_sync_run(completed)


def get_sync_run(sync_run_id: str) -> ProviderSyncRun | None:
    return repository.get_sync_run(sync_run_id)


def _load_provider_cases(mode: SyncMode) -> tuple[str, list, str]:
    resolved_mode = mode
    if mode == "auto":
        resolved_mode = "remote" if settings.enable_remote_github_sync else "seed"

    if resolved_mode == "remote":
        source_version, documents = fetch_evolinkai_github_cases()
        cases = parse_evolinkai_markdown_cases(documents, source_version=source_version)
        return source_version, cases, "github_archive"

    source_version, cases = load_seed_cases()
    return source_version, cases, "seed_snapshot"


def _should_use_remote(mode: SyncMode) -> bool:
    if mode == "remote":
        return True
    return mode == "auto" and settings.enable_remote_github_sync


def _case_index_has_preview_assets(cases: list) -> bool:
    try:
        verify_local_case_media((case.preview_url for case in cases), cases[0].index_version, settings.remote_snapshot_dir)
    except (OSError, BadZipFile, ValueError):
        return False
    return True
