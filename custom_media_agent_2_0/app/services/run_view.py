"""Public, read-only projection of the resolved V2 creative run."""

from app.schemas import CreativeRun


# Keep existing JSON paths. Opt in to fields so new provider metadata, plans,
# accounting details and local paths never expand the compact response.
_COMPACT_FIELDS = {
    "run_id": True,
    "status": True,
    "mode": True,
    "trace_id": True,
    "failure_code": True,
    "created_at": True,
    "updated_at": True,
    "next_actions": True,
    "progress_summary": {
        "stage", "stage_label", "status", "elapsed_ms", "finished_stage_count",
        "updated_at", "retry_count", "events_count",
    },
    "safety_decision": {"decision", "user_confirmation_required"},
    "selected_cases": {"__all__": {"case_id", "title"}},
    "generation_jobs": {"__all__": {
        "job_id": True,
        "run_id": True,
        "status": True,
        "created_at": True,
        "updated_at": True,
        "error": {
            "code": True,
            "error_code": True,
            "message": True,
            "retryable": True,
            "detail": {
                "state", "reason", "attention_code", "api_http_status",
                "queue_reconciliation_required", "reconciliation_deadline",
            },
        },
        "outputs": {"__all__": {
            "output_id": True,
            "job_id": True,
            "url": True,
            "created_at": True,
            "metadata": {"width", "height", "format", "mime_type", "preview_url", "thumbnail_url"},
            "review": {"decision", "score", "analysis_mode", "failure_code"},
        }},
    }},
}


def compact_run_view(run: CreativeRun) -> dict:
    return run.model_dump(mode="json", include=_COMPACT_FIELDS)
