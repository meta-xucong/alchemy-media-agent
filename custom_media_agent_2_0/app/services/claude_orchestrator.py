from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
import shutil
import signal
import subprocess
import hashlib
import inspect
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx

from render_bridge_primary.thinking_images import ThinkingImage, prepare_image
from render_bridge_primary.thinking_models import GPT, retryable as route_retryable
from render_bridge_primary.thinking_responses import json_request, response_text

from app.config import settings
from app.repositories.memory import utc_now
from app.schemas import (
    CaseRetrievalPlan,
    CreateCreativeRunRequest,
    CreativeOrchestratorDecision,
    OrchestratorTaskIntent,
    OrchestratorInvocationRecord,
    OrchestratorStatusResponse,
    PromptCase,
    PromptCaseSummary,
    PromptDirectives,
    StageCommand,
)
from app.services.ids import new_id
from app.services.model_routing import resolve_claude_model
from app.services.poster_layout import poster_layout_requirements
from app.services.typography_design import (
    CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE,
    CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE,
    CLAUDE_TYPOGRAPHY_GUIDANCE,
    CLAUDE_VISUAL_AUTHORITY,
    build_typography_profile,
    typography_focal_guidance,
    is_local_typography_edit,
    local_typography_edit_requested,
)
from app.services import task_queue
from app.services.task_queue import StaleTaskClaim
from app.services.asset_binding import build_asset_context
from app.services.source_copy import copy_instruction
from app.services.uploaded_assets import get_uploaded_asset
from app.services.visual_signals import build_case_visual_signals, template_prompt_evidence
from app.services.visual_grammar_lock import TEMPLATE_COLOR_LAYOUT_GUIDANCE, TEMPLATE_LAYOUT_RULE, build_visual_grammar_contract


_RECENT_INVOCATIONS: list[OrchestratorInvocationRecord] = []
_MAX_RECENT_INVOCATIONS = 30
_NON_RETRYABLE_CLAUDE_FAILURES = {"claude_output_token_limit", "claude_timeout", "claude_process_cleanup_unconfirmed"}
_CHECKPOINT_RETRYABLE_CLAUDE_FAILURES = {
    "claude_output_token_limit",
    "claude_soft_timeout",
    "claude_timeout",
    "claude_structured_output_retries_exhausted",
    "claude_candidate_access_denied",
    "claude_upstream_unavailable",
    "claude_connection_error",
    "claude_reasoning_not_supported",
    "kimi_context_canceled",
    "kimi_sub2api_502",
    "kimi_no_available_accounts",
    "kimi_upstream_error",
    "upstream_context_canceled",
}
_CLAUDE_CODE_IMMEDIATE_MODEL_FALLBACK_FAILURES = {
    "claude_timeout",
    "claude_connection_error",
    "claude_upstream_unavailable",
    "claude_candidate_access_denied",
    "claude_reasoning_not_supported",
    "kimi_context_canceled",
    "kimi_sub2api_502",
    "kimi_no_available_accounts",
    "kimi_upstream_error",
    "upstream_context_canceled",
}
_CLAUDE_DECISION_CACHE_SCHEMA = "claude_decision_v25_astra"
_CANVAS_AUTHORITY = (
    "The user's explicit output ratio, otherwise the selected output size or ratio, fixes the outer canvas. "
    "If source framing conflicts, replace it in the plan and final_prompt. Recompose the full subject and "
    "required layout within that canvas, retaining the viewpoint and internal arrangements where requested. "
    "A reference's orientation or a row of objects does not set the output orientation."
)
_DECISION_CACHE_MAX_ENTRIES = 128
_DECISION_CACHE_MAX_BYTES = 8 * 1024 * 1024
_DECISION_CACHE_MAX_ENTRY_BYTES = 64 * 1024
_DECISION_CACHE_DATABASES: dict[str, None] = {}
_DECISION_CACHE_SCHEMA_LOCK = threading.Lock()
_DECISION_CACHE_DATABASES_MAX = 8
_CLAUDE_INLINE_JSON_CHAR_BUDGET = 1500
_CLAUDE_INLINE_FINAL_PROMPT_CHAR_BUDGET = 1100
_CLAUDE_INLINE_NEGATIVE_PROMPT_CHAR_BUDGET = 240
_CLAUDE_INLINE_RATIONALE_CHAR_BUDGET = 140
_CLAUDE_CHECKPOINT_MAX_OUTPUT_TOKENS = 4096
_TEMPLATE_LAYOUT_PLANNING_RULE = (
    f"{TEMPLATE_LAYOUT_RULE} Assign distinct content to each listed position and role in final_prompt. "
    "Rewrite checkpoint directions that merge, omit or repurpose locked regions. "
    "Carry specified process cues as distinct actions. Resolve content assignments before styling type."
)
_INTERNAL_GENERATION_KEYS = {
    "prompt",
    "negative_prompt",
    "revision_source",
    "disable_semantic_cache",
    "prompt_transform_mode",
    "prompt_transform_profile",
}
ClaudeProgressCallback = Callable[[dict[str, Any]], None]


_CLAUDE_STAGE_LABELS = {
    "intent": "意图与素材理解",
    "visual_strategy": "视觉语法锁",
    "generation_decision": "最终提示词压缩",
    "generation_decision_recovery": "压缩恢复",
    "single_stage_decision": "单阶段创意决策",
}
_MULTIMODAL_SOURCE_ROLES = {"subject_reference", "logo_reference", "face_reference", "background_reference"}
_MULTIMODAL_FUSION_MODES = {
    "subject_identity",
    "template_slot_replacement",
    "logo_product_surface",
    "logo_canvas_brand_mark",
    "logo_template_slot",
    "composite_content_source",
    "face_identity",
    "background_identity",
}
_MULTIMODAL_REQUIRED_SOURCE_REASONS = {
    "provider_input_images_required",
    "hard_reference_input_image",
    "asset_binding_requires_visual_understanding",
    "prompt_requests_uploaded_image_understanding",
}


@dataclass(frozen=True)
class ClaudeSourceSelection:
    provider: str
    model: str
    stage_kwargs: dict[str, Any]
    reason: str
    multimodal_requested: bool = False


class ClaudeInvocationError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


QR_PRESERVATION_INSTRUCTION = (
    "Return optional qr_preservation_enabled=false by default. Set true only when the current user "
    "explicitly requests reuse of an existing QR from the current reference assets. Mere mention, "
    "negative prompt, automatically extracted asset facts, template/module metadata, a request for a NEW QR, "
    "uncertainty or no QR request means false. 'Preserve the original, do not invent another' can mean true. "
    "Only for an explicitly requested flat poster QR placement, use the existing task_intent.slot_plan: "
    "slot=qr_code, target_surface=poster, rule=top_left/top_right/bottom_left/bottom_right/top_center/bottom_center/center. "
    "Do not borrow a Logo's placement, guess pixel coordinates or move a packaging QR into a poster corner. "
    "Single-reference source IDs are bound by the server; omit source_asset_id. For multiple references use only a supplied exact binding. "
    "No reliable target means omit the QR slot. Internal IDs may occur only in structured bindings, never in final_prompt. "
    "user_asset_instructions contains current user directives, not automatic visual facts. "
    "In staged runs the full intent stage decides qr_preservation_enabled; final compression may confirm or disable it, never promote an absent or false intent value."
)

CLAUDE_DECISION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": True,
    "properties": {
        "mode": {"type": "string", "enum": ["template_customize", "smart_enhance", "revision", "batch"]},
        "selected_case_ids": {"type": "array", "items": {"type": "string"}},
        "case_retrieval_plan": {"type": "object"},
        "final_prompt": {"type": "string"},
        "negative_prompt": {"type": "string"},
        "provider_parameters": {"type": "object"},
        "prompt_rationale": {"type": "string"},
        "prompt_directives": {"type": "object"},
        "task_intent": {"type": "object"},
        "stage_commands": {"type": "array", "items": {"type": "object"}},
        "generation_directives": {"type": "object"},
        "quality_gates": {"type": "object"},
        "confidence": {"type": "number"},
        "qr_preservation_enabled": {"type": "boolean", "default": False},
    },
    "required": ["mode", "selected_case_ids", "final_prompt"],
}

CLAUDE_INLINE_DECISION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "qr_preservation_enabled": {"type": "boolean", "default": False},
        "task_intent": {"type": "object"},
        "mode": {"type": "string", "enum": ["template_customize", "smart_enhance", "revision", "batch"]},
        "selected_case_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "final_prompt": {"type": "string", "minLength": 30, "maxLength": _CLAUDE_INLINE_FINAL_PROMPT_CHAR_BUDGET},
        "negative_prompt": {"type": "string", "maxLength": _CLAUDE_INLINE_NEGATIVE_PROMPT_CHAR_BUDGET},
        "provider_parameters": {"type": "object", "additionalProperties": True},
        "prompt_rationale": {"type": "string", "maxLength": _CLAUDE_INLINE_RATIONALE_CHAR_BUDGET},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": [
        "mode",
        "selected_case_ids",
        "final_prompt",
        "negative_prompt",
        "provider_parameters",
        "prompt_rationale",
        "confidence",
    ],
}


def _claude_inline_decision_schema() -> dict[str, Any]:
    schema = json.loads(json.dumps(CLAUDE_INLINE_DECISION_SCHEMA))
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    final_prompt = properties.get("final_prompt") if isinstance(properties.get("final_prompt"), dict) else {}
    negative_prompt = properties.get("negative_prompt") if isinstance(properties.get("negative_prompt"), dict) else {}
    prompt_rationale = properties.get("prompt_rationale") if isinstance(properties.get("prompt_rationale"), dict) else {}
    final_prompt["maxLength"] = max(80, int(settings.claude_final_prompt_max_chars))
    negative_prompt["maxLength"] = max(20, int(settings.claude_negative_prompt_max_chars))
    prompt_rationale["maxLength"] = max(20, int(settings.claude_rationale_max_chars))
    return schema


CLAUDE_INTENT_CHECKPOINT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "qr_preservation_enabled": {"type": "boolean", "default": False},
        "stage": {"type": "string", "enum": ["intent"]},
        "mode": {"type": "string", "enum": ["template_customize", "smart_enhance", "revision", "batch"]},
        "primary_subject": {"type": "string", "maxLength": 180},
        "scene_goal": {"type": "string", "maxLength": 260},
        "must_keep": {"type": "array", "items": {"type": "string", "maxLength": 100}, "maxItems": 6},
        "must_avoid": {"type": "array", "items": {"type": "string", "maxLength": 80}, "maxItems": 6},
        "asset_requirements": {"type": "array", "items": {"type": "object"}, "maxItems": 5},
        "task_intent": {"type": "object"},
        "risk_notes": {"type": "array", "items": {"type": "string", "maxLength": 80}, "maxItems": 4},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["stage", "mode", "primary_subject", "scene_goal", "must_keep", "must_avoid", "confidence"],
}

CLAUDE_VISUAL_STRATEGY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "stage": {"type": "string", "enum": ["visual_strategy"]},
        "selected_case_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
        "composition": {"type": "string", "maxLength": 260},
        "lighting": {"type": "string", "maxLength": 180},
        "palette": {"type": "string", "maxLength": 180},
        "spatial_hierarchy": {"type": "string", "maxLength": 220},
        "template_lock_notes": {"type": "string", "maxLength": 220},
        "asset_fusion_notes": {"type": "string", "maxLength": 220},
        "template_frame_plan": {"type": "string", "maxLength": 280},
        "asset_slot_plan": {"type": "array", "items": {"type": "object"}, "maxItems": 8},
        "asset_materialization_plan": {"type": "string", "maxLength": 240},
        "virtual_content_plan": {"type": "string", "maxLength": 220},
        "typography_plan": {"type": "string", "maxLength": 220},
        "module_narrative_plan": {"type": "string", "maxLength": 240},
        "module_completion_plan": {"type": "string", "maxLength": 240},
        "template_fidelity_gates": {
            "type": "array",
            "items": {"type": "string", "maxLength": 100},
            "maxItems": 6,
        },
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": [
        "stage",
        "selected_case_ids",
        "composition",
        "lighting",
        "palette",
        "spatial_hierarchy",
        "confidence",
    ],
}


def orchestrate_creative_request(
    *,
    request: CreateCreativeRunRequest,
    fallback_mode: str,
    fallback_retrieval_plan: CaseRetrievalPlan,
    candidate_cases: list[PromptCaseSummary],
    candidate_case_details: list[PromptCase] | None = None,
    progress_callback: ClaudeProgressCallback | None = None,
) -> CreativeOrchestratorDecision:
    from app.services.runtime_model_settings import refresh_runtime_gateway_credentials

    refresh_runtime_gateway_credentials()
    started = time.perf_counter()
    fallback = _fallback_decision(
        request=request,
        fallback_mode=fallback_mode,
        fallback_retrieval_plan=fallback_retrieval_plan,
        candidate_cases=candidate_cases,
        reason=None if not settings.claude_orchestrator_enabled else "claude_orchestrator_not_used",
    )
    cache_key = _cache_key(
        request=request,
        fallback_mode=fallback_mode,
        fallback_retrieval_plan=fallback_retrieval_plan,
        candidate_cases=candidate_cases,
    )
    cache_metadata = _cache_metadata(
        request=request,
        fallback_mode=fallback_mode,
        candidate_cases=candidate_cases,
    )
    cache_read_disabled = _disable_claude_cache_read(request.output)
    workspace_id = fallback.decision_id
    if not settings.claude_orchestrator_enabled:
        decision = fallback.model_copy(
            update={
                "invocation_status": "disabled",
                "latency_ms": _elapsed_ms(started),
                "attempts": 0,
                "cache_key": cache_key,
                "workspace_id": workspace_id,
            }
        )
        _record_invocation(decision)
        return decision

    cached_raw_decision = None if cache_read_disabled else _read_cached_decision(cache_key)
    if cached_raw_decision:
        decision = _normalize_decision(
            cached_raw_decision,
            fallback=fallback,
            fallback_retrieval_plan=fallback_retrieval_plan,
            candidate_cases=candidate_cases,
        ).model_copy(
            update={
                "invocation_status": "cache_hit",
                "latency_ms": _elapsed_ms(started),
                "attempts": 0,
                "cache_hit": True,
                "cache_key": cache_key,
                "workspace_id": workspace_id,
            }
        )
        _record_invocation(decision)
        return decision

    semantic_cached = None if cache_read_disabled else _read_semantic_cached_decision(cache_metadata)
    if semantic_cached:
        cached_key, cached_raw_decision, score = semantic_cached
        decision = _normalize_decision(
            cached_raw_decision,
            fallback=fallback,
            fallback_retrieval_plan=fallback_retrieval_plan,
            candidate_cases=candidate_cases,
        ).model_copy(
            update={
                "invocation_status": "semantic_cache_hit",
                "latency_ms": _elapsed_ms(started),
                "attempts": 0,
                "cache_hit": True,
                "cache_key": f"{cache_key}:semantic:{cached_key}:{score:.2f}",
                "workspace_id": workspace_id,
            }
        )
        _record_invocation(decision)
        return decision

    if settings.claude_checkpoint_orchestrator_enabled:
        raw_decision = None
        errors: list[str] = []
        used_attempts = 0
        # Controller-stage attempts, not proof that a subprocess or HTTP request started.
        checkpoint_diagnostics: dict[str, Any] = {"attempts": 0, "trace": []}
        try:
            raw_decision, checkpoint_meta = _invoke_claude_checkpoint_mode(
                request=request,
                fallback=fallback,
                candidate_cases=candidate_cases,
                candidate_case_details=candidate_case_details or [],
                progress_callback=progress_callback,
                diagnostics=checkpoint_diagnostics,
            )
            used_attempts = int(checkpoint_meta.get("attempts") or 0)
        except StaleTaskClaim:
            raise
        except ClaudeInvocationError as exc:
            errors.append(f"claude_checkpoint_error:{exc}")
        except Exception as exc:
            errors.append(f"claude_checkpoint_error:{exc!r}")

        if raw_decision:
            _write_cached_decision(cache_key, raw_decision, metadata=cache_metadata)
            decision = _normalize_decision(
                raw_decision,
                fallback=fallback,
                fallback_retrieval_plan=fallback_retrieval_plan,
                candidate_cases=candidate_cases,
            ).model_copy(
                update={
                    "invocation_status": "checkpoint_success",
                    "latency_ms": _elapsed_ms(started),
                    "attempts": used_attempts,
                    "cache_hit": False,
                    "cache_key": cache_key,
                    "workspace_id": workspace_id,
                    "claude_stage_trace": checkpoint_meta.get("trace") or [],
                }
            )
            _record_invocation(decision)
            return decision

        if errors:
            used_attempts = int(checkpoint_diagnostics["attempts"])
        decision = fallback.model_copy(
            update={
                "fallback_reason": errors[-1] if errors else "claude_checkpoint_missing_decision",
                "invocation_status": "checkpoint_fallback",
                "latency_ms": _elapsed_ms(started),
                "attempts": used_attempts,
                "cache_key": cache_key,
                "workspace_id": workspace_id,
                "claude_stage_trace": checkpoint_diagnostics["trace"] if errors else checkpoint_meta.get("trace", []),
            }
        )
        _record_invocation(decision)
        return decision

    attempts = 1 if _claude_code_model_fallback_configured() else max(1, settings.claude_orchestrator_max_attempts)
    errors: list[str] = []
    raw_decision: dict[str, Any] | None = None
    used_attempts = 0
    for attempt in range(1, attempts + 1):
        used_attempts = attempt
        try:
            raw_decision = _invoke_claude_file_mode_compat(
                request=request,
                fallback=fallback,
                candidate_cases=candidate_cases,
                candidate_case_details=candidate_case_details or [],
                progress_callback=progress_callback,
            )
            if raw_decision:
                break
            errors.append("claude_missing_decision")
        except StaleTaskClaim:
            raise
        except ClaudeInvocationError as exc:
            failure_code = str(exc)
            errors.append(f"claude_invoke_error:{failure_code}")
            if failure_code in _NON_RETRYABLE_CLAUDE_FAILURES:
                break
        except Exception as exc:
            errors.append(f"claude_invoke_error:{exc!r}")
        if attempt < attempts and settings.claude_orchestrator_retry_delay_seconds > 0:
            time.sleep(settings.claude_orchestrator_retry_delay_seconds)

    if not raw_decision:
        reason = errors[-1] if errors else "claude_missing_decision"
        decision = fallback.model_copy(
            update={
                "fallback_reason": reason,
                "invocation_status": "fallback",
                "latency_ms": _elapsed_ms(started),
                "attempts": used_attempts,
                "cache_key": cache_key,
                "workspace_id": workspace_id,
            }
        )
        _record_invocation(decision)
        return decision

    _write_cached_decision(cache_key, raw_decision, metadata=cache_metadata)
    decision = _normalize_decision(
        raw_decision,
        fallback=fallback,
        fallback_retrieval_plan=fallback_retrieval_plan,
        candidate_cases=candidate_cases,
    ).model_copy(
        update={
            "invocation_status": "success",
            "latency_ms": _elapsed_ms(started),
            "attempts": used_attempts,
            "cache_hit": False,
            "cache_key": cache_key,
            "workspace_id": workspace_id,
        }
    )
    _record_invocation(decision)
    return decision


def _fallback_decision(
    *,
    request: CreateCreativeRunRequest,
    fallback_mode: str,
    fallback_retrieval_plan: CaseRetrievalPlan,
    candidate_cases: list[PromptCaseSummary],
    reason: str | None,
) -> CreativeOrchestratorDecision:
    selected_case_ids: list[str] = []
    if request.template_case_id:
        selected_case_ids.append(request.template_case_id)
    else:
        selected_case_ids.extend(item.case_id for item in candidate_cases[: fallback_retrieval_plan.limit])
    selected_case_ids = _dedupe(selected_case_ids)[: fallback_retrieval_plan.limit]
    return CreativeOrchestratorDecision(
        decision_id=new_id("orc"),
        provider="deterministic-fallback",
        mode=fallback_mode,  # type: ignore[arg-type]
        selected_case_ids=selected_case_ids,
        case_retrieval_plan=fallback_retrieval_plan,
        prompt_directives=PromptDirectives(
            visual_strategy="Use the local provider index as recall evidence, then compose a safe custom prompt.",
            case_selection_rationale="Planning is disabled or unavailable. Deterministic recall selected the cases.",
        ),
        stage_commands=[
            StageCommand(stage="retrieve_cases", reason="Recall candidate prompt cases from local provider index."),
            StageCommand(stage="compose_prompt", reason="Compose a new client-specific prompt from reusable case principles."),
            StageCommand(stage="safety_check", reason="Apply policy and commercial-safety checks before generation."),
            StageCommand(stage="generate", reason="Call the configured image provider after the prompt plan is approved."),
        ],
        generation_directives=dict(request.output),
        quality_gates={
            "no_raw_case_image_copying": True,
            "no_unlicensed_logo_copying": True,
            "prefer_commercial_composition": True,
        },
        confidence=0.55,
        fallback_reason=reason,
        created_at=utc_now(),
    )


def get_orchestrator_status() -> OrchestratorStatusResponse:
    cache = _read_cache_store()
    recent = list(_RECENT_INVOCATIONS)
    success_records = [
        item for item in recent if item.status in {"success", "checkpoint_success", "cache_hit", "semantic_cache_hit"}
    ]
    failure_records = [item for item in recent if item.status in {"fallback", "checkpoint_fallback", "error"}]
    latency_values = [item.latency_ms for item in recent if isinstance(item.latency_ms, int)]
    return OrchestratorStatusResponse(
        enabled=settings.claude_orchestrator_enabled,
        cli=settings.claude_orchestrator_cli,
        model=GPT,
        multimodal_model=GPT,
        tools=settings.claude_orchestrator_tools,
        fallback_model=_claude_code_model_fallback_queue()[0],
        cache_enabled=settings.claude_orchestrator_cache_enabled,
        cache_entries=len(cache),
        max_attempts=settings.claude_orchestrator_max_attempts,
        timeout_seconds=settings.claude_orchestrator_timeout_seconds,
        max_output_tokens=settings.claude_orchestrator_max_output_tokens,
        checkpoint_enabled=settings.claude_checkpoint_orchestrator_enabled,
        fallback_models=_claude_code_model_fallback_queue(),
        llm_gateway_configured=bool(settings.llm_gateway_api_key and settings.llm_gateway_base_url),
        recent_invocations=recent[:10],
        last_success_at=success_records[0].created_at if success_records else None,
        last_failure_at=failure_records[0].created_at if failure_records else None,
        average_latency_ms=int(sum(latency_values) / len(latency_values)) if latency_values else None,
    )


def reset_orchestrator_observability() -> None:
    _RECENT_INVOCATIONS.clear()


_ImageCache = dict[tuple[Path, str, int], ThinkingImage]
_stage_cache: ContextVar[_ImageCache | None] = ContextVar("v2_stage_images", default=None)


@contextmanager
def _image_scope() -> Iterator[None]:
    """One in-memory rendition per bound asset for this orchestration only."""
    if _stage_cache.get() is not None:
        yield
        return
    token = _stage_cache.set({})
    try:
        yield
    finally:
        _stage_cache.reset(token)


@_image_scope()
def _invoke_claude_checkpoint_mode(
    *,
    request: CreateCreativeRunRequest,
    fallback: CreativeOrchestratorDecision,
    candidate_cases: list[PromptCaseSummary],
    candidate_case_details: list[PromptCase],
    progress_callback: ClaudeProgressCallback | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    command = _resolve_claude_command() or []
    if not command and not _claude_code_model_fallback_configured():
        return None, {"attempts": 0, "trace": []}
    workspace = _build_workspace(
        request=request,
        fallback=fallback,
        candidate_cases=candidate_cases,
        candidate_case_details=candidate_case_details,
    )
    local_typography_edit = _local_typography_request(request.model_dump())
    # Shared only within this invocation, so exceptions cannot discard completed stages.
    trace: list[dict[str, Any]] = diagnostics["trace"] if diagnostics is not None else []
    attempts = 0

    intent, attempt_count = _invoke_checkpoint_stage_with_micro(
        command=command,
        workspace=workspace,
        stage_name="intent",
        schema=CLAUDE_INTENT_CHECKPOINT_SCHEMA,
        prompt=_build_checkpoint_stage_prompt(workspace, stage_name="intent_micro"),
        micro_prompt=_build_checkpoint_stage_prompt(workspace, stage_name="intent_micro"),
        ultra_micro_prompt=_build_checkpoint_stage_prompt(workspace, stage_name="intent_ultra_micro"),
        trace=trace,
        progress_callback=progress_callback,
        diagnostics=diagnostics,
    )
    attempts += attempt_count
    if not intent:
        _write_json(workspace / "orchestration_trace.json", {"stages": trace, "final_status": "checkpoint_failed"})
        return None, {"attempts": attempts, "trace": trace}
    _write_json(workspace / "stage_01_intent_checkpoint.json", intent)

    visual_first_stage = "visual_strategy_micro" if request.template_case_id or local_typography_edit else "visual_strategy_ultra_micro"
    visual, attempt_count = _invoke_checkpoint_stage_with_micro(
        command=command,
        workspace=workspace,
        stage_name="visual_strategy",
        schema=CLAUDE_VISUAL_STRATEGY_SCHEMA,
        prompt=_build_checkpoint_stage_prompt(workspace, stage_name=visual_first_stage, checkpoints={"intent": intent}),
        micro_prompt=_build_checkpoint_stage_prompt(workspace, stage_name="visual_strategy_micro", checkpoints={"intent": intent}),
        ultra_micro_prompt=_build_checkpoint_stage_prompt(
            workspace,
            stage_name="visual_strategy_ultra_micro",
            checkpoints={"intent": intent},
        ),
        trace=trace,
        progress_callback=progress_callback,
        diagnostics=diagnostics,
    )
    attempts += attempt_count
    if not visual:
        decision, attempt_count = _invoke_checkpoint_stage_with_micro(
            command=command,
            workspace=workspace,
            stage_name="generation_decision_recovery",
            schema=_claude_inline_decision_schema(),
            prompt=_build_checkpoint_stage_prompt(
                workspace,
                stage_name="generation_decision_recovery",
                checkpoints={"intent": intent},
            ),
            micro_prompt=_build_checkpoint_stage_prompt(
                workspace,
                stage_name="generation_decision_recovery_ultra_micro",
                checkpoints={"intent": intent},
            ),
            ultra_micro_prompt=_build_checkpoint_stage_prompt(
                workspace,
                stage_name="generation_decision_recovery_ultra_micro",
                checkpoints={"intent": intent},
            ),
            trace=trace,
            progress_callback=progress_callback,
            diagnostics=diagnostics,
        )
        attempts += attempt_count
        visual = _visual_strategy_from_partial(intent=intent, raw_decision=decision or {}, fallback=fallback)
        compressed = _compress_checkpoint_decision(
            decision or {},
            intent=intent,
            visual_strategy=visual,
            fallback=fallback,
            local_typography_edit=local_typography_edit,
        )
        _write_json(workspace / "stage_02_visual_strategy_checkpoint.json", visual)
        if decision:
            _write_json(workspace / "stage_03_generation_decision.json", decision)
        _write_json(workspace / "compressed_decision.json", compressed)
        _write_json(
            workspace / "orchestration_trace.json",
            {
                "stages": trace,
                "final_status": "recovered_from_intent_checkpoint",
                "recovery_reason": "visual_strategy_checkpoint_unavailable",
            },
        )
        return compressed, {"attempts": attempts, "trace": trace, "recovery": "intent_checkpoint_compaction"}
    _write_json(workspace / "stage_02_visual_strategy_checkpoint.json", visual)

    decision, attempt_count = _invoke_checkpoint_stage_with_micro(
        command=command,
        workspace=workspace,
        stage_name="generation_decision",
        schema=_claude_inline_decision_schema(),
        prompt=_build_checkpoint_stage_prompt(
            workspace,
            stage_name="generation_decision_micro",
            checkpoints={"intent": intent, "visual_strategy": visual},
        ),
        micro_prompt=_build_checkpoint_stage_prompt(
            workspace,
            stage_name="generation_decision_micro",
            checkpoints={"intent": intent, "visual_strategy": visual},
        ),
        ultra_micro_prompt=_build_checkpoint_stage_prompt(
            workspace,
            stage_name="generation_decision_ultra_micro",
            checkpoints={"intent": intent, "visual_strategy": visual},
        ),
        trace=trace,
        progress_callback=progress_callback,
        diagnostics=diagnostics,
    )
    attempts += attempt_count
    if not decision:
        compressed = _compress_checkpoint_decision(
            {},
            intent=intent,
            visual_strategy=visual,
            fallback=fallback,
            local_typography_edit=local_typography_edit,
        )
        _write_json(workspace / "compressed_decision.json", compressed)
        _write_json(
            workspace / "orchestration_trace.json",
            {
                "stages": trace,
                "final_status": "recovered_from_stage_checkpoints",
                "recovery_reason": "generation_decision_checkpoint_unavailable",
            },
        )
        return compressed, {"attempts": attempts, "trace": trace, "recovery": "stage_checkpoint_compaction"}

    compressed = _compress_checkpoint_decision(
        decision,
        intent=intent,
        visual_strategy=visual,
        fallback=fallback,
        local_typography_edit=local_typography_edit,
    )
    _write_json(workspace / "stage_03_generation_decision.json", decision)
    _write_json(workspace / "compressed_decision.json", compressed)
    _write_json(workspace / "orchestration_trace.json", {"stages": trace, "final_status": "success"})
    return compressed, {"attempts": attempts, "trace": trace}


def _try_primary_stage(
    *, workspace: Path, stage_name: str, prompt: str, schema: dict[str, Any], timeout: float,
    progress_callback: ClaudeProgressCallback | None, trace: list[dict[str, Any]],
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """One GPT attempt. Only classified failures can enter Claude continuation."""
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise ClaudeInvocationError("llm_gateway_not_configured")
    started = time.perf_counter()
    info = {"stage": stage_name, "provider": "openai", "model": GPT}
    _emit_claude_progress(progress_callback, **info, status="running", timeout_seconds=timeout, attempt=1)
    if diagnostics is not None:
        diagnostics["attempts"] += 1
    failure = "primary_stage_interrupted"
    try:
        result = _invoke_gateway_stage_json(
            workspace=workspace, stage_name=stage_name, prompt=prompt, schema=schema,
            model=GPT, reasoning_effort=settings.claude_orchestrator_effort, timeout_seconds=timeout,
        )
        failure = None if result else "missing_decision"
        return result
    except ClaudeInvocationError as exc:
        failure = str(exc)
        if not _is_openai_fallback_failure_retryable(exc):
            raise
        return None
    finally:
        event = dict(info, status="error" if failure else "success", failure_code=failure,
                     duration_ms=_elapsed_ms(started))
        trace.append(event)
        _emit_claude_progress(progress_callback, **event, timeout_seconds=timeout, attempt=1)


@_image_scope()
def _invoke_checkpoint_stage_with_micro(
    *,
    command: list[str],
    workspace: Path,
    stage_name: str,
    schema: dict[str, Any],
    prompt: str,
    micro_prompt: str,
    ultra_micro_prompt: str | None = None,
    trace: list[dict[str, Any]],
    stop_on_soft_timeout: bool = False,
    progress_callback: ClaudeProgressCallback | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, int]:
    stage_budget = _checkpoint_stage_hard_timeout_seconds()
    stage_deadline = time.perf_counter() + stage_budget
    result = _try_primary_stage(
        workspace=workspace, stage_name=stage_name, prompt=prompt, schema=schema,
        timeout=stage_budget / 3, progress_callback=progress_callback, trace=trace, diagnostics=diagnostics,
    )
    if result:
        return result, 1
    result, attempts = _invoke_claude_continuation(
        command=command, workspace=workspace, stage_name=stage_name, schema=schema,
        prompt=prompt, micro_prompt=micro_prompt, ultra_micro_prompt=ultra_micro_prompt,
        trace=trace, progress_callback=progress_callback, diagnostics=diagnostics,
        stop_on_soft_timeout=stop_on_soft_timeout, stage_deadline=stage_deadline,
    )
    return result, attempts + 1


def _invoke_claude_continuation(
    *,
    stage_deadline: float | None = None,
    command: list[str],
    workspace: Path,
    stage_name: str,
    schema: dict[str, Any],
    prompt: str,
    micro_prompt: str,
    ultra_micro_prompt: str | None = None,
    trace: list[dict[str, Any]],
    stop_on_soft_timeout: bool = False,
    progress_callback: ClaudeProgressCallback | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, int]:
    """Claude owns compressed checkpoint retries before yielding to Kimi."""
    stage_budget = _checkpoint_stage_hard_timeout_seconds()
    if stage_deadline is None:
        stage_deadline = time.perf_counter() + stage_budget
    attempts = 0
    source = _claude_code_source_selection(workspace)
    claude_deadline = stage_deadline - _relay_reserve(stage_budget)
    max_retries = max(0, settings.claude_checkpoint_max_stage_retries)
    prompts = [(stage_name, prompt)]
    seen_prompts = {prompt}
    retry_number = 0
    for index in range(1, max_retries + 1):
        candidates: list[tuple[str, str]] = []
        if index >= 2 and ultra_micro_prompt:
            candidates.append(("ultra_micro_retry", ultra_micro_prompt))
        candidates.append(("micro_retry", micro_prompt))
        if index < 2 and ultra_micro_prompt:
            candidates.append(("ultra_micro_retry", ultra_micro_prompt))
        selected = next(((suffix, value) for suffix, value in candidates if value not in seen_prompts), None)
        if selected is None and not ultra_micro_prompt and retry_number == 0:
            selected = ("micro_retry", micro_prompt)
        if selected is None:
            continue
        retry_suffix, retry_prompt = selected
        retry_number += 1
        seen_prompts.add(retry_prompt)
        prompts.append((f"{stage_name}_{retry_suffix}_{retry_number}", retry_prompt))
    last_failure: str | None = None
    primary_provider = source.provider
    primary_model = source.model
    primary_kwargs = dict(source.stage_kwargs)
    if primary_model and primary_model.lower().startswith("claude-") and primary_model != _claude_code_primary_model():
        primary_kwargs["model_override"] = primary_model
    for attempt_stage_name, attempt_prompt in prompts:
        attempts += 1
        started = time.perf_counter()
        remaining_stage_seconds = claude_deadline - started
        if remaining_stage_seconds <= 0:
            last_failure = "claude_timeout"
            break
        timeout_seconds = min(_checkpoint_stage_timeout_seconds(attempt_stage_name), remaining_stage_seconds)
        if attempts == 1 and len(prompts) > 1:
            # Keep a continuation window for a compressed Claude checkpoint.
            timeout_seconds = min(timeout_seconds, remaining_stage_seconds * 0.75)
        if diagnostics is not None:
            diagnostics["attempts"] += 1
        _emit_claude_progress(
            progress_callback,
            stage=attempt_stage_name,
            status="running",
            provider=primary_provider,
            model=primary_model,
            timeout_seconds=timeout_seconds,
            attempt=attempts,
        )
        try:
            result = _invoke_claude_stage_json(
                command=command,
                workspace=workspace,
                stage_name=attempt_stage_name,
                prompt=attempt_prompt,
                schema=schema,
                timeout_override=timeout_seconds,
                **primary_kwargs,
            )
        except ClaudeInvocationError as exc:
            last_failure = str(exc)
            duration_ms = _elapsed_ms(started)
            trace.append(
                {
                    "stage": attempt_stage_name,
                    "status": "error",
                    "provider": primary_provider,
                    "model": primary_model,
                    "source_reason": source.reason,
                    "failure_code": last_failure,
                    "duration_ms": duration_ms,
                }
            )
            _emit_claude_progress(
                progress_callback,
                stage=attempt_stage_name,
                status="error",
                provider=primary_provider,
                model=primary_model,
                timeout_seconds=timeout_seconds,
                duration_ms=duration_ms,
                failure_code=last_failure,
                attempt=attempts,
            )
            if last_failure not in _CHECKPOINT_RETRYABLE_CLAUDE_FAILURES and "output_token_limit" not in last_failure:
                raise
            if stop_on_soft_timeout and last_failure == "claude_soft_timeout":
                return None, attempts
            should_try_fallback = _should_try_claude_code_model_fallback(last_failure)
            if should_try_fallback or last_failure == "claude_reasoning_not_supported":
                # Compression cannot fix a capability rejection. Never restart
                # Claude after advancing to a backup.
                break
            continue
        duration_ms = _elapsed_ms(started)
        trace.append(
            {
                "stage": attempt_stage_name,
                "status": "success" if result else "missing_decision",
                "provider": primary_provider,
                "model": primary_model,
                "source_reason": source.reason,
                "failure_code": None if result else "missing_decision",
                "duration_ms": duration_ms,
            }
        )
        _emit_claude_progress(
            progress_callback,
            stage=attempt_stage_name,
            status="success" if result else "missing_decision",
            provider=primary_provider,
            model=primary_model,
            timeout_seconds=timeout_seconds,
            duration_ms=duration_ms,
            failure_code=None if result else "missing_decision",
            attempt=attempts,
        )
        if result:
            return result, attempts
        last_failure = "claude_structured_output_retries_exhausted"
    if last_failure:
        should_try_fallback = _should_try_claude_code_model_fallback(last_failure, after_compression_retries=True)
        if (_requires_multimodal_claude_source(source)
                and (should_try_fallback or last_failure == "claude_reasoning_not_supported")
                and not _read_json_list(workspace / "uploaded_assets.json")):
            recover = last_failure == "claude_structured_output_retries_exhausted"
            failure = last_failure if recover else _multimodal_required_unavailable_code(last_failure)
            status = "missing_decision" if recover else "failed"
            trace.append({"stage": stage_name, "status": status, "provider": primary_provider, "model": primary_model,
                          "failure_code": failure, "text_fallback_blocked": True, "checkpoint_recovery_allowed": recover})
            _emit_claude_progress(progress_callback, stage=stage_name, status=status, provider=primary_provider,
                                  model=primary_model, failure_code=failure, attempt=attempts)
            if recover:
                return None, attempts
            raise ClaudeInvocationError(failure)
        if should_try_fallback:
            fallback_started = time.perf_counter()
            _emit_claude_progress(
                progress_callback,
                stage=f"{stage_name}_model_fallback_after_compression",
                status="running",
                provider="claude-code-model-fallback",
                models=_claude_code_model_fallback_queue(exclude_model=primary_model),
                after_compression_retries=True,
                attempt=attempts + 1,
            )
            fallback_result, fallback_meta = _invoke_claude_code_model_fallbacks(
                command=command,
                workspace=workspace,
                stage_name=stage_name,
                prompt=ultra_micro_prompt or micro_prompt,
                schema=schema,
                deadline=stage_deadline,
                progress_callback=progress_callback,
                diagnostics=diagnostics,
            )
            attempts += int(fallback_meta.get("attempts") or 0)
            fallback_duration_ms = _elapsed_ms(fallback_started)
            trace.append(
                {
                    "stage": stage_name,
                    "status": "success" if fallback_result else "error",
                    "provider": "claude-code-model-fallback",
                    "model": fallback_meta.get("model"),
                    "failure_code": None if fallback_result else fallback_meta.get("failure_code"),
                    "duration_ms": fallback_duration_ms,
                    "after_compression_retries": True,
                }
            )
            _emit_claude_progress(
                progress_callback,
                stage=f"{stage_name}_model_fallback_after_compression",
                status="success" if fallback_result else "error",
                provider="claude-code-model-fallback",
                model=fallback_meta.get("model"),
                duration_ms=fallback_duration_ms,
                failure_code=None if fallback_result else fallback_meta.get("failure_code"),
                after_compression_retries=True,
                attempt=attempts,
            )
            if fallback_result:
                return fallback_result, attempts
            last_failure = fallback_meta.get("failure_code") or last_failure
        trace.append({"stage": stage_name, "status": "failed", "failure_code": last_failure})
        _emit_claude_progress(
            progress_callback,
            stage=stage_name,
            status="failed",
            provider=primary_provider,
            model=primary_model,
            failure_code=last_failure,
            attempt=attempts,
        )
    return None, attempts


def _claude_code_primary_model() -> str:
    configured = _text_value(getattr(settings, "claude_orchestrator_model", None))
    resolved = resolve_claude_model(settings, configured or "claude-sonnet-5-5")
    return resolved


def _multimodal_primary_model() -> str:
    configured = _text_value(getattr(settings, "claude_orchestrator_multimodal_model", None))
    return resolve_claude_model(settings, configured) if configured.lower().startswith("claude-") else _claude_code_primary_model()


def _relay_reserve(stage_budget: float) -> float:
    if not _claude_code_model_fallback_configured():
        return 0.0
    # GPT has one third. Claude can also use any time GPT returned early.
    return min(stage_budget / 3, settings.claude_orchestrator_fallback_stage_timeout_seconds)


def _claude_code_source_selection(workspace: Path | None = None) -> ClaudeSourceSelection:
    persisted = _read_json(workspace / "claude_source_selection.json") if workspace else {}
    # Historical workspace metadata describes intent, never routing authority.
    reason = _text_value(persisted.get("reason")) if isinstance(persisted, dict) else ""
    multimodal = bool(isinstance(persisted, dict) and persisted.get("multimodal_requested"))
    model = _multimodal_primary_model() if multimodal else _claude_code_primary_model()
    return ClaudeSourceSelection(
        provider="claude-code-model-fallback",
        model=model,
        stage_kwargs={},
        reason=reason or "default_text_primary",
        multimodal_requested=multimodal,
    )


def _requires_multimodal_claude_source(source: ClaudeSourceSelection) -> bool:
    if _text_value(source.reason) in _MULTIMODAL_REQUIRED_SOURCE_REASONS:
        return True
    return bool(source.multimodal_requested and _text_value(source.reason) != "uploaded_assets_soft_reference")


def _multimodal_required_unavailable_code(failure_code: str | None) -> str:
    detail = _text_value(failure_code) or "unknown"
    return f"claude_multimodal_required_unavailable:{detail}"


def _should_try_claude_code_model_fallback(
    failure_code: str | None,
    *,
    after_compression_retries: bool = False,
) -> bool:
    if not failure_code or not _claude_code_model_fallback_configured():
        return False
    if after_compression_retries:
        return failure_code in _CHECKPOINT_RETRYABLE_CLAUDE_FAILURES or "output_token_limit" in failure_code
    return failure_code in _CLAUDE_CODE_IMMEDIATE_MODEL_FALLBACK_FAILURES


def _emit_claude_progress(callback: ClaudeProgressCallback | None, **payload: Any) -> None:
    if callback is None:
        return
    event = {
        "scope": "claude_orchestration",
        "stage": _text_value(payload.get("stage")),
        "stage_label": _claude_stage_label(_text_value(payload.get("stage"))),
        "status": _text_value(payload.get("status")) or "running",
        "provider": _text_value(payload.get("provider")) or "kimi",
        "model": _text_value(payload.get("model")),
        "fallback_model": _text_value(payload.get("fallback_model")),
        "timeout_seconds": payload.get("timeout_seconds"),
        "duration_ms": payload.get("duration_ms"),
        "failure_code": _text_value(payload.get("failure_code")),
        "attempt": payload.get("attempt"),
        "models": payload.get("models") if isinstance(payload.get("models"), list) else [],
        "after_compression_retries": bool(payload.get("after_compression_retries")),
        "created_at": utc_now().isoformat(),
    }
    event["message"] = _claude_progress_message(event)
    try:
        callback({key: value for key, value in event.items() if value not in (None, "", [])})
    except StaleTaskClaim:
        raise
    except Exception:
        pass


def _claude_stage_label(stage_name: str) -> str:
    base = _claude_base_stage_name(stage_name)
    label = _CLAUDE_STAGE_LABELS.get(base, base or "创意调度")
    if "model_fallback" in stage_name:
        return f"{label} · 备用源接力"
    if "ultra_micro" in stage_name:
        return f"{label} · 超短压缩续跑"
    if "micro_retry" in stage_name:
        return f"{label} · 压缩续跑"
    return label


def _claude_base_stage_name(stage_name: str) -> str:
    for prefix in [
        "generation_decision_recovery",
        "generation_decision",
        "visual_strategy",
        "single_stage_decision",
        "intent",
    ]:
        if stage_name.startswith(prefix):
            return prefix
    return stage_name.split("_micro_retry", 1)[0].split("_ultra_micro_retry", 1)[0].split("_model_fallback", 1)[0]


def _claude_progress_message(event: dict[str, Any]) -> str:
    label = _text_value(event.get("stage_label")) or "创意调度"
    provider = _claude_progress_provider_label(_text_value(event.get("provider")), _text_value(event.get("model")))
    status = _text_value(event.get("status"))
    if status == "running":
        timeout = event.get("timeout_seconds")
        timeout_text = f"，阶段上限 {int(float(timeout))}s" if isinstance(timeout, (int, float)) and timeout else ""
        return f"{label} · {provider}运行中{timeout_text}"
    duration = _format_duration_ms(event.get("duration_ms"))
    duration_text = f"，用时 {duration}" if duration else ""
    failure = _text_value(event.get("failure_code"))
    if status == "success":
        return f"{label} · {provider}完成{duration_text}"
    if status == "missing_decision":
        return f"{label} · 未得到有效 JSON{duration_text}，准备压缩续跑"
    if status in {"error", "failed"}:
        return f"{label} · {provider}{_claude_failure_label(failure)}{duration_text}"
    return f"{label} · {status}{duration_text}"


def _claude_progress_provider_label(provider: str, model: str = "") -> str:
    if provider == "openai" and model == GPT:
        return f"主源 {model} "
    if provider == "claude-code-model-fallback":
        return f"备用源 {model} " if model else "备用源 "
    if provider == "kimi":
        return "Kimi 主源 "
    if provider == "claude-code-primary":
        return f"主源 {model} " if model else "Claude Code 主源 "
    if provider == "claude-code":
        return "Claude Code 主源 "
    if provider:
        return f"{provider} "
    return ""


def _claude_failure_label(failure_code: str) -> str:
    if failure_code.startswith("claude_multimodal_required_unavailable"):
        return "多模态主源不可用，已阻止文本备用源接管"
    if failure_code == "claude_reasoning_not_supported":
        return "模型不支持 reasoning 参数"
    if failure_code == "claude_soft_timeout":
        return "触达软上限，进入压缩续跑"
    if failure_code == "claude_timeout":
        return "触达硬上限"
    if failure_code == "claude_output_token_limit":
        return "输出超限，进入压缩续跑"
    if failure_code == "claude_policy_refusal":
        return "策略拒绝，已停止当前请求"
    if failure_code in {"kimi_context_canceled", "kimi_sub2api_502", "kimi_no_available_accounts", "kimi_upstream_error"}:
        return "上游不可用，准备备用源接力"
    if failure_code:
        return f"失败（{failure_code}）"
    return "失败"


def _format_duration_ms(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return ""
    seconds = max(0.0, float(value) / 1000)
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    return f"{minutes}m {int(seconds % 60)}s"


def _claude_code_model_fallback_configured() -> bool:
    return bool(_claude_code_model_fallback_queue() and settings.llm_gateway_api_key and settings.llm_gateway_base_url)


def _claude_code_model_fallback_queue(*, exclude_model: str | None = None) -> list[str]:
    from app.services.model_routing import configured_fallback_models
    return configured_fallback_models(settings, exclude_model=exclude_model)


def _claude_cli_gateway_base_url(base_url: str | None) -> str | None:
    """Claude Code appends its own /v1/messages path to ANTHROPIC_BASE_URL."""
    value = _text_value(base_url)
    if not value:
        return None
    normalized = value.rstrip("/")
    return normalized[:-3] if normalized.lower().endswith("/v1") else normalized


def _strip_claude_code_model_fallback_env(env: dict[str, str]) -> None:
    for key in list(env):
        if key in {"CLAUDE_CODE_EFFORT_LEVEL", "CLAUDE_CODE_SUBAGENT_MODEL"}:
            env.pop(key, None)
        elif "REASONING_EFFORT" in key:
            env.pop(key, None)


def _invoke_claude_code_model_fallbacks(
    *,
    command: list[str],
    workspace: Path,
    stage_name: str,
    prompt: str,
    schema: dict[str, Any],
    deadline: float | None = None,
    progress_callback: ClaudeProgressCallback | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    attempts = 0
    last_failure = "claude_code_model_fallback_unavailable"
    source = _claude_code_source_selection(workspace)
    queue = _claude_code_model_fallback_queue(exclude_model=source.model)
    # One bounded relay budget, not a fresh allowance for each candidate.
    relay_deadline = time.perf_counter() + settings.claude_orchestrator_fallback_stage_timeout_seconds
    if deadline is not None:
        relay_deadline = min(relay_deadline, deadline)
    for index, model in enumerate(queue):
        remaining_budget = relay_deadline - time.perf_counter()
        remaining = remaining_budget / max(1, len(queue) - index)
        if remaining <= 0:
            last_failure = "claude_stage_budget_exhausted"
            break
        attempts += 1
        if diagnostics is not None:
            diagnostics["attempts"] += 1
        next_model = queue[index + 1] if index + 1 < len(queue) else None
        fallback_stage_name = f"{stage_name}_model_fallback_{index + 1}"
        fallback_started = time.perf_counter()
        _emit_claude_progress(
            progress_callback,
            stage=fallback_stage_name,
            status="running",
            provider="claude-code-model-fallback",
            model=model,
            fallback_model=next_model,
            timeout_seconds=remaining,
            attempt=attempts,
        )
        try:
            result = _invoke_openai_compatible_stage_json(
                workspace=workspace, stage_name=fallback_stage_name, prompt=prompt, schema=schema,
                model=model, reasoning_effort=_text_value(getattr(settings, "claude_orchestrator_effort", "low")) or "low",
                timeout_seconds=remaining,
            )
        except ClaudeInvocationError as exc:
            last_failure = str(exc)
            if diagnostics is not None:
                diagnostics["trace"].append({"stage": fallback_stage_name, "model": model, "status": "error",
                                             "failure_code": last_failure, "duration_ms": _elapsed_ms(fallback_started)})
            _emit_claude_progress(
                progress_callback,
                stage=fallback_stage_name,
                status="error",
                provider="claude-code-model-fallback",
                model=model,
                fallback_model=next_model,
                timeout_seconds=remaining,
                duration_ms=_elapsed_ms(fallback_started),
                failure_code=last_failure,
                attempt=attempts,
            )
            if _is_openai_fallback_failure_retryable(exc):
                continue
            # A terminal candidate failure ends this stage, not just the relay loop.
            raise
        if result:
            _emit_claude_progress(
                progress_callback,
                stage=fallback_stage_name,
                status="success",
                provider="claude-code-model-fallback",
                model=model,
                fallback_model=next_model,
                timeout_seconds=remaining,
                duration_ms=_elapsed_ms(fallback_started),
                attempt=attempts,
            )
            return result, {"attempts": attempts, "model": model}
        last_failure = "missing_decision"
        _emit_claude_progress(
            progress_callback,
            stage=fallback_stage_name,
            status="missing_decision",
            provider="claude-code-model-fallback",
            model=model,
            fallback_model=next_model,
            timeout_seconds=remaining,
            duration_ms=_elapsed_ms(fallback_started),
            failure_code=last_failure,
            attempt=attempts,
        )
    return None, {"attempts": attempts, "failure_code": last_failure}


def _openai_chat_completions_url(base_url: str | None = None) -> str:
    base = (base_url or settings.llm_gateway_base_url or "https://api.openai.com/v1").rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def _stage_images(workspace: Path) -> list[ThinkingImage]:
    """Use only server-resolved assets of this request, in their bound order."""
    from app.services.uploaded_assets import read_uploaded_asset_content

    source = _claude_code_source_selection(workspace)
    if not (source.multimodal_requested or _requires_multimodal_claude_source(source)):
        return []
    request = (_read_json(workspace / "context.json") or {}).get("request", {})
    requested = {item if isinstance(item, str) else item.get("asset_id") for item in request.get("assets", [])}
    bound = [item.get("asset_id") for item in _read_json_list(workspace / "uploaded_assets.json")]
    required = _requires_multimodal_claude_source(source)
    if required and (not bound or set(bound) != requested):
        raise ClaudeInvocationError(_multimodal_required_unavailable_code("missing_binding"))
    images = []
    cache = _stage_cache.get()
    for asset_id in bound:
        if not asset_id or asset_id not in requested:
            raise ClaudeInvocationError(_multimodal_required_unavailable_code("invalid_binding"))
        key = (workspace, asset_id, len(bound))
        if cache is not None and key in cache:
            images.append(cache[key])
            continue
        image = read_uploaded_asset_content(asset_id)
        if not image or not image[0]:
            if required:
                raise ClaudeInvocationError(_multimodal_required_unavailable_code("missing_pixels"))
            continue
        try:
            preview = prepare_image(image[0], count=len(bound))
        except ValueError as exc:
            raise ClaudeInvocationError(_multimodal_required_unavailable_code("invalid_pixels")) from exc
        if cache is not None:
            cache[key] = preview
        images.append(preview)
    return images


def _invoke_openai_compatible_stage_json(**kwargs: Any) -> dict[str, Any] | None:
    return _invoke_gateway_stage_json(**kwargs)


def _invoke_gateway_stage_json(
    *,
    workspace: Path,
    stage_name: str,
    prompt: str,
    schema: dict[str, Any],
    model: str,
    reasoning_effort: str = "low",
    timeout_seconds: float = 90.0,
) -> dict[str, Any] | None:
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise ClaudeInvocationError("openai_fallback_not_configured")
    deadline = time.perf_counter() + timeout_seconds
    images = _stage_images(workspace)
    system = (_checkpoint_system_prompt() + "\nReturn only one JSON object matching this schema: "
              + json.dumps(schema, ensure_ascii=False, separators=(",", ":")))
    headers = {"authorization": f"Bearer {settings.llm_gateway_api_key}", "content-type": "application/json"}
    anthropic = model.lower().startswith("claude-")
    if anthropic:
        endpoint = f"{_claude_cli_gateway_base_url(settings.llm_gateway_base_url)}/v1/messages"
        headers.update({"x-api-key": settings.llm_gateway_api_key, "anthropic-version": "2023-06-01"})
        blocks = [{"type": "text", "text": prompt}]
        blocks.extend({"type": "image", "source": {"type": "base64", "media_type": image.mime, "data": image.encoded}}
                      for image in images)
        payload = {"model": model, "system": system, "messages": [{"role": "user", "content": blocks}],
                   "max_tokens": _checkpoint_stage_max_output_tokens()}
    elif model == GPT:
        endpoint = f"{_claude_cli_gateway_base_url(settings.llm_gateway_base_url)}/v1/responses"
        content = [{"type": "text", "text": prompt}]
        content.extend({"type": "image_url", "image_url": {"url": image.data_url}} for image in images)
        payload = json_request(content, base_url=endpoint, instructions=system, max_tokens=_checkpoint_stage_max_output_tokens(),
                               effort=_openai_reasoning_effort(model, reasoning_effort))
    else:
        endpoint = _openai_chat_completions_url(settings.llm_gateway_base_url)
        content = [{"type": "text", "text": prompt}]
        content.extend({"type": "image_url", "image_url": {"url": image.data_url}}
                       for image in images)
        payload = {"model": model, "messages": [{"role": "system", "content": system},
                   {"role": "user", "content": content if images else prompt}],
                   "response_format": {"type": "json_object"}}
        effort = _openai_reasoning_effort(model, reasoning_effort)
        if effort is not None:
            payload["reasoning_effort"] = effort
    try:
        async def send_request() -> dict[str, Any]:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise TimeoutError("visual input preparation exceeded stage deadline")
            async with asyncio.timeout(remaining):
                async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=min(8.0, remaining))) as client:
                    task_queue.ensure_current_claim()
                    if time.perf_counter() >= deadline:
                        raise TimeoutError("stage deadline reached before sending")
                    response = await client.post(
                        endpoint,
                        headers=headers,
                        json=payload,
                    )
                    response.raise_for_status()
                    return response.json()

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            data = asyncio.run(send_request())
        else:
            # The orchestrator is synchronous and may be called from an async
            # worker. Run the bounded async transport on a dedicated thread.
            with ThreadPoolExecutor(max_workers=1) as executor:
                context = copy_context()
                data = executor.submit(context.run, asyncio.run, send_request()).result(timeout=timeout_seconds + 1.0)
        if time.perf_counter() >= deadline:
            raise TimeoutError("stage deadline reached")
    except StaleTaskClaim:
        raise
    except (httpx.TimeoutException, TimeoutError) as exc:
        failure = "openai_fallback_timeout"
        if anthropic:
            failure = "claude_soft_timeout" if _is_checkpoint_soft_timeout(stage_name, timeout_seconds) else "claude_timeout"
        raise ClaudeInvocationError(failure, retryable=True) from exc
    except httpx.RequestError as exc:
        raise ClaudeInvocationError("claude_connection_error" if anthropic else "openai_fallback_connection_error", retryable=True) from exc
    except httpx.HTTPStatusError as exc:
        eligible = route_retryable(exc)
        if anthropic:
            failure = "claude_upstream_unavailable" if eligible else "claude_gateway_rejected"
        else:
            failure = "openai_fallback_http_retryable" if eligible else "openai_fallback_http_terminal"
        raise ClaudeInvocationError(failure, status_code=exc.response.status_code, retryable=eligible) from exc
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        data = {}
    if anthropic:
        blocks = data.get("content")
        blocks = [part for part in blocks if isinstance(part, dict)] if isinstance(blocks, list) else []
        if data.get("stop_reason") == "refusal" or any(p.get("type") == "refusal" for p in blocks):
            raise ClaudeInvocationError("claude_policy_refusal", retryable=False)
        content = "".join(str(p.get("text") or "") for p in blocks if p.get("type") == "text")
    elif model == GPT:
        try:
            content = response_text(data)
        except PermissionError as exc:
            raise ClaudeInvocationError("openai_fallback_policy_refusal", retryable=False) from exc
        except ValueError as exc:
            raise ClaudeInvocationError("openai_fallback_invalid_json", retryable=True) from exc
    else:
        if _openai_chat_policy_refusal(data):
            raise ClaudeInvocationError("openai_fallback_policy_refusal", retryable=False)
        content = _openai_chat_content(data)
    parsed = _parse_structured_output(content)
    if not parsed:
        raise ClaudeInvocationError("claude_structured_output_retries_exhausted" if anthropic
                                    else "openai_fallback_invalid_json", retryable=True)
    coerced = _coerce_checkpoint_payload(parsed, schema, workspace=workspace)
    return coerced if _matches_checkpoint_schema(coerced, schema) else None


def _openai_reasoning_effort(model: str, configured_effort: str) -> str | None:
    """Translate semantic effort into the selected model's supported field values."""

    normalized_model = _text_value(model).lower()
    normalized_effort = _text_value(configured_effort).lower()
    if normalized_model.startswith("kimi-k3"):
        return {
            "low": "low",
            "medium": "high",
            "high": "high",
            "xhigh": "max",
            "max": "max",
        }.get(normalized_effort, "low")
    if not normalized_model.startswith(("gpt-", "o1", "o3", "o4")):
        return None
    if normalized_model == GPT:
        return normalized_effort if normalized_effort in {"low", "medium", "high", "xhigh", "max"} else "low"
    if normalized_effort in {"xhigh", "max"}:
        return "high"
    if normalized_effort in {"low", "medium", "high"}:
        return normalized_effort
    return "low"


def _openai_chat_content(payload: dict[str, Any]) -> str:
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    content = message.get("content")
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                chunks.append(str(item["text"]))
        return "".join(chunks)
    return str(content or "")


def _openai_chat_policy_refusal(payload: dict[str, Any]) -> bool:
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        return False
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    if str(first.get("finish_reason") or "").strip().lower() == "content_filter" or message.get("refusal"):
        return True
    content = message.get("content")
    return bool(isinstance(content, list) and any(
        isinstance(item, dict) and str(item.get("type") or "").lower() == "refusal" for item in content
    ))


def _is_openai_fallback_failure_retryable(error: ClaudeInvocationError) -> bool:
    if error.retryable is not None:
        return error.retryable
    failure = str(error)
    return failure in _CHECKPOINT_RETRYABLE_CLAUDE_FAILURES or "output_token_limit" in failure


def _run_claude_subprocess(
    command_line: list[str],
    *,
    input_text: str,
    timeout_seconds: float,
    cwd: Path,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    popen_kwargs: dict[str, Any] = {}
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True
    task_queue.ensure_current_claim()
    process = subprocess.Popen(
        command_line,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(cwd),
        env=env,
        **popen_kwargs,
    )
    try:
        stdout, stderr = process.communicate(input=input_text, timeout=timeout_seconds)
        return subprocess.CompletedProcess(command_line, process.returncode, stdout, stderr)
    except subprocess.TimeoutExpired as exc:
        try:
            _terminate_process_tree(process)
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate(timeout=5)
        except Exception as cleanup_error:
            # Do not launch another candidate while the previous process may still run.
            raise ClaudeInvocationError("claude_process_cleanup_unconfirmed", retryable=False) from cleanup_error
        raise subprocess.TimeoutExpired(
            command_line,
            timeout_seconds,
            output=stdout or _timeout_output(exc.stdout),
            stderr=stderr or _timeout_output(exc.stderr),
        ) from exc


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except Exception:
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except Exception:
        process.kill()


def _invoke_claude_stage_json(
    *,
    command: list[str],
    workspace: Path,
    stage_name: str,
    prompt: str,
    schema: dict[str, Any],
    model_override: str | None = None,
    env_overrides: dict[str, str] | None = None,
    setting_sources_override: str | None = None,
    include_effort: bool = True,
    strip_model_fallback_env: bool = False,
    timeout_override: float | None = None,
) -> dict[str, Any] | None:
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise ClaudeInvocationError("llm_gateway_not_configured")
    source = _claude_code_source_selection(workspace)
    if not command or source.multimodal_requested or _requires_multimodal_claude_source(source):
        return _invoke_gateway_stage_json(
            workspace=workspace, stage_name=stage_name, prompt=prompt, schema=schema,
            model=source.model, timeout_seconds=timeout_override or _checkpoint_stage_timeout_seconds(stage_name),
        )
    safe_stage = re.sub(r"[^a-zA-Z0-9_.-]+", "_", stage_name).strip("_") or "stage"
    command_line = [
        *command,
        "-p",
        "--system-prompt",
        _checkpoint_system_prompt(),
        "--output-format",
        "json",
        "--permission-mode",
        settings.claude_orchestrator_permission_mode,
        "--tools",
        "none",
        "--bare",
        "--no-session-persistence",
    ]
    if include_effort:
        command_line.extend(["--effort", settings.claude_orchestrator_effort])
    command_line.extend(["--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":"))])
    _apply_claude_cli_acceleration_flags(command_line, include_effort=include_effort)
    if setting_sources_override:
        command_line.extend(["--setting-sources", setting_sources_override])
    model = resolve_claude_model(settings, model_override) if model_override else source.model
    if model:
        command_line.extend(["--model", model])
    env = dict(os.environ)
    if settings.llm_gateway_api_key:
        env["ANTHROPIC_AUTH_TOKEN"] = settings.llm_gateway_api_key
        env["ANTHROPIC_API_KEY"] = settings.llm_gateway_api_key
    if settings.llm_gateway_base_url:
        env["ANTHROPIC_BASE_URL"] = _claude_cli_gateway_base_url(settings.llm_gateway_base_url) or settings.llm_gateway_base_url
    env.setdefault("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
    env.setdefault("CLAUDE_CODE_ATTRIBUTION_HEADER", "0")
    if strip_model_fallback_env:
        _strip_claude_code_model_fallback_env(env)
    for key, value in (env_overrides or {}).items():
        if value:
            env[key] = value
    _configure_wokey_cli(env, model)
    env["MAX_STRUCTURED_OUTPUT_RETRIES"] = os.getenv("MAX_STRUCTURED_OUTPUT_RETRIES", "1")
    env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(_checkpoint_stage_max_output_tokens())
    _write_text(workspace / f"{safe_stage}_prompt.txt", prompt)
    timeout_seconds = timeout_override or _checkpoint_stage_timeout_seconds(stage_name)
    try:
        completed = _run_claude_subprocess(
            command_line,
            input_text=prompt,
            timeout_seconds=timeout_seconds,
            cwd=workspace,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = _timeout_output(exc.stdout)
        stderr = _timeout_output(exc.stderr)
        _write_text(workspace / f"{safe_stage}_stdout.json", stdout)
        _write_text(workspace / f"{safe_stage}_stderr.txt", stderr)
        parsed = _parse_structured_output(stdout)
        if isinstance(parsed, dict) and not _classify_claude_failure(stdout, stderr, 0):
            parsed = _coerce_checkpoint_payload(parsed, schema, workspace=workspace)
            if _matches_checkpoint_schema(parsed, schema):
                return parsed
        failure_code = "claude_soft_timeout" if _is_checkpoint_soft_timeout(stage_name, timeout_seconds) else "claude_timeout"
        raise ClaudeInvocationError(failure_code) from exc
    _write_text(workspace / f"{safe_stage}_stdout.json", completed.stdout or "")
    _write_text(workspace / f"{safe_stage}_stderr.txt", completed.stderr or "")
    failure = _classify_claude_failure(completed.stdout, completed.stderr, completed.returncode)
    if failure:
        raise ClaudeInvocationError(failure)
    if completed.returncode != 0:
        return None
    parsed = _parse_structured_output(completed.stdout or "")
    if not isinstance(parsed, dict):
        return None
    parsed = _coerce_checkpoint_payload(parsed, schema, workspace=workspace)
    return parsed if _matches_checkpoint_schema(parsed, schema) else None


def _checkpoint_stage_hard_timeout_seconds() -> float:
    return min(
        settings.claude_orchestrator_timeout_seconds,
        settings.claude_checkpoint_stage_timeout_seconds,
    )


def _configure_wokey_cli(env: dict[str, str], model: str) -> None:
    if not settings.llm_gateway_base_url or not settings.llm_gateway_api_key:
        raise ClaudeInvocationError("llm_gateway_not_configured")
    for key in ("CLAUDE_CODE_FALLBACK_MODEL", "ANTHROPIC_FALLBACK_MODEL",
                "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"):
        env.pop(key, None)
    env["ANTHROPIC_MODEL"] = model
    env["ANTHROPIC_BASE_URL"] = _claude_cli_gateway_base_url(settings.llm_gateway_base_url) or settings.llm_gateway_base_url
    if settings.llm_gateway_api_key:
        env["ANTHROPIC_AUTH_TOKEN"] = settings.llm_gateway_api_key
        env["ANTHROPIC_API_KEY"] = settings.llm_gateway_api_key
    env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = model
    env["ANTHROPIC_DEFAULT_OPUS_MODEL"] = model
    env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = model
    env["ANTHROPIC_SMALL_FAST_MODEL"] = model
    env["CLAUDE_CODE_SUBAGENT_MODEL"] = model


def _checkpoint_stage_timeout_seconds(stage_name: str) -> float:
    hard_timeout = _checkpoint_stage_hard_timeout_seconds()
    soft_timeout = min(hard_timeout, settings.claude_checkpoint_soft_stage_timeout_seconds)
    if "_retry_" not in stage_name:
        if stage_name.startswith("generation_decision"):
            return soft_timeout
        return soft_timeout
    if "ultra_micro" in stage_name:
        return min(hard_timeout, soft_timeout, 30.0)
    return min(hard_timeout, soft_timeout, 45.0)


def _checkpoint_stage_max_output_tokens() -> int:
    configured = int(settings.claude_orchestrator_max_output_tokens or _CLAUDE_CHECKPOINT_MAX_OUTPUT_TOKENS)
    return max(512, min(configured, _CLAUDE_CHECKPOINT_MAX_OUTPUT_TOKENS))


def _is_checkpoint_soft_timeout(stage_name: str, timeout_seconds: float) -> bool:
    return timeout_seconds < _checkpoint_stage_hard_timeout_seconds() and "_retry_" not in stage_name


def _coerce_checkpoint_payload(payload: dict[str, Any], schema: dict[str, Any], *, workspace: Path | None = None) -> dict[str, Any]:
    coerced = dict(payload)
    if "qr_preservation_enabled" in coerced:
        coerced["qr_preservation_enabled"] = coerced["qr_preservation_enabled"] is True
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    stage_spec = properties.get("stage") if isinstance(properties.get("stage"), dict) else {}
    stage_enum = stage_spec.get("enum") if isinstance(stage_spec.get("enum"), list) else []
    if stage_enum and _text_value(coerced.get("stage")):
        expected_stage = str(stage_enum[0])
        if _text_value(coerced.get("stage")).startswith(expected_stage):
            coerced["stage"] = expected_stage
    for field, spec in properties.items():
        if not isinstance(spec, dict) or field not in coerced:
            continue
        if spec.get("type") == "array" and isinstance(coerced.get(field), str):
            coerced[field] = [_text_value(coerced[field])] if _text_value(coerced[field]) else []
        if spec.get("type") == "number" and isinstance(coerced.get(field), str):
            label = _text_value(coerced[field]).lower()
            if label in {"high", "strong", "yes"}:
                coerced[field] = 0.9
            elif label in {"medium", "moderate"}:
                coerced[field] = 0.65
            elif label in {"low", "weak"}:
                coerced[field] = 0.35
            else:
                try:
                    coerced[field] = float(label)
                except ValueError:
                    pass
    mode_spec = properties.get("mode") if isinstance(properties.get("mode"), dict) else {}
    allowed_modes = mode_spec.get("enum") if isinstance(mode_spec.get("enum"), list) else []
    if allowed_modes and coerced.get("mode") not in allowed_modes:
        fallback_mode = ""
        if workspace:
            fallback = _read_json(workspace / "fallback_decision.json") or {}
            fallback_mode = _text_value(fallback.get("mode"))
        coerced["mode"] = fallback_mode if fallback_mode in allowed_modes else "smart_enhance"
    return coerced


def _checkpoint_system_prompt() -> str:
    return QR_PRESERVATION_INSTRUCTION + "\n" + (
        "You are the central creative brain for a staged image-generation orchestrator. "
        f"{_CANVAS_AUTHORITY} "
        f"{CLAUDE_VISUAL_AUTHORITY} "
        "Make a complete high-quality decision for the current narrow stage with bounded internal deliberation. "
        "For ordinary food, product, poster, menu, layout, or style-planning tasks, complete the requested schema. "
        "Think silently, then emit the compressed answer immediately. "
        "Do not write or simulate chain-of-thought, long analysis, drafts, alternatives, markdown, or commentary. "
        "The first visible character must be { and the last visible character must be }. "
        "The visible answer must be compact JSON matching the schema, with no internal ids, URLs, API names, repository names, or storage identifiers."
    )


def _build_checkpoint_stage_prompt(
    workspace: Path,
    *,
    stage_name: str,
    checkpoints: dict[str, Any] | None = None,
) -> str:
    context = _read_json(workspace / "context.json") or {}
    fallback = _read_json(workspace / "fallback_decision.json") or {}
    template_lock_contract = _read_json(workspace / "template_lock_contract.json") or {}
    task_relationship_model = _read_json(workspace / "task_relationship_model.json") or {}
    asset_binding_policy = _read_json(workspace / "asset_binding_policy.json") or {}
    visual_grammar_contract = _read_json(workspace / "visual_grammar_contract.json") or {}
    uploaded_assets = _read_json_list(workspace / "uploaded_assets.json")
    compact_task_relationship = _compact_task_relationship_model(task_relationship_model)
    template_case_id = (context.get("request") or {}).get("template_case_id")
    layout_regions = visual_grammar_contract.get("template_layout_regions")
    case_summaries = _read_json_list(workspace / "candidate_cases.json")
    focal_guidance = _claude_focal_guidance(context, case_summaries, visual_grammar_contract)
    prompt_transform_profile = context.get("prompt_transform_profile") if isinstance(context.get("prompt_transform_profile"), dict) else {}
    compact_cases = _compact_inline_cases(
        case_summaries,
        _read_json_list(workspace / "candidate_case_details.json"),
        template_case_id=template_case_id,
    )
    if stage_name.startswith("intent"):
        compact_cases = []
    elif stage_name.startswith("generation_decision"):
        compact_cases = (
            [{"raw_visual_skeleton": compact_cases[0]["raw_visual_skeleton"]}]
            if template_case_id and compact_cases and not layout_regions else []
        )
    elif "ultra_micro" in stage_name and not template_case_id:
        compact_cases = []
    elif stage_name.endswith("_micro"):
        compact_cases = compact_cases[:1]
    elif stage_name.startswith("visual_strategy") and not template_case_id:
        compact_cases = compact_cases[:2]
    if stage_name.startswith("visual_strategy"):
        compact_cases = [
            _checkpoint_visual_case(item, tight=stage_name.endswith("_micro"), manual_frame=bool(template_case_id and not layout_regions))
            for item in compact_cases
        ]
    checkpoint_payload = checkpoints or {}
    if stage_name.startswith("generation_decision"):
        checkpoint_payload = _compact_generation_checkpoints(checkpoint_payload)
    output_limits = _checkpoint_output_limits(stage_name)
    request_payload = {
        "user_prompt": (context.get("request") or {}).get("user_prompt", ""),
        "template_case_id": template_case_id,
        "output": _provider_visible_output((context.get("request") or {}).get("output", {})),
    }
    if stage_name.startswith("generation_decision"):
        request_payload = {
            "user_prompt_brief": _truncate(_text_value((context.get("request") or {}).get("user_prompt")), 260),
            "template_case_id": template_case_id,
            "output": _provider_visible_output((context.get("request") or {}).get("output", {})),
        }

    payload = {
        "stage": stage_name,
        "instruction": _checkpoint_stage_instruction(stage_name),
        "rules": (
            "Every stage is Claude-led and must be completed; do not skip Claude for any subject. "
            "For ordinary food, product, poster, menu, layout, or style-planning tasks, complete the schema instead of refusing. "
            "Think through the stage fully but silently; never write the reasoning. Output only compact JSON. "
            "The first visible character must be { and the last visible character must be }. "
            f"Hard visible output cap: total JSON <= {output_limits['total_json_chars']} characters; obey each field cap in output_limits. "
            "Follow visual_grammar_contract when present: grammar controls composition/hierarchy/mood/layout; user controls semantic content. "
            "If visual_grammar_contract.mode=uploaded_frame_visual_grammar, the uploaded reference controls the layout/composition frame and retrieved cases only polish compatible style. "
            "If visual_grammar_contract.info.active, keep poster/menu facts; use larger canvas/modules instead of dropping offers, prices, rules, requested CTA/QR, or items. "
            "Manual ID wins. Choose one eligible case or use brief with []. "
            "Assets fill slots; composite poster/menu/screenshot sources are content only; synthesize missing key anchor elements. "
            "When a selected template is present, preserve its visual grammar as a frame/slot/virtual-content/typography plan, not merely its palette; "
            "do not flatten a hero-plus-information template into an equal-card catalog unless that is the template's own structure. "
            "Do not leak internal ids, URLs, APIs, repo names, storage names, or source markers. "
            "Follow prompt_transform.claude_instruction."
        ),
        "output_contract": _checkpoint_output_contract(stage_name),
        "request": request_payload,
        "prompt_transform": prompt_transform_profile,
        "fallback": {
            "mode": fallback.get("mode"),
            "selected_case_ids": [template_case_id] if template_case_id else fallback.get("selected_case_ids", [])[:4],
            "generation_directives": fallback.get("generation_directives", {}),
        },
        "template_lock_contract": _compact_template_lock(template_lock_contract),
        "visual_grammar_contract": _compact_visual_grammar_contract(visual_grammar_contract),
        "uploaded_assets": _compact_uploaded_assets(uploaded_assets),
        "asset_binding_policy": _compact_asset_binding_policy(asset_binding_policy),
        "candidate_cases": compact_cases,
        "checkpoints": checkpoint_payload,
        "output_limits": output_limits,
        "json_skeleton": _checkpoint_json_skeleton(stage_name),
    }
    if stage_name.startswith("intent"):
        asset_instructions = _user_asset_instructions(context)
        if asset_instructions:
            payload["user_asset_instructions"] = asset_instructions
    if compact_task_relationship:
        payload["task_relationship_model"] = compact_task_relationship
    if not template_case_id:
        payload["rules"] = payload["rules"].replace(
            "When a selected template is present, preserve its visual grammar as a frame/slot/virtual-content/typography plan, not merely its palette; "
            "do not flatten a hero-plus-information template into an equal-card catalog unless that is the template's own structure. ",
            "",
        )
    if stage_name.startswith("intent") and not template_case_id and not uploaded_assets:
        # QR is impossible without source pixels; its omitted optional field
        # remains False. Keep the established no-reference context budget.
        payload["json_skeleton"].pop("qr_preservation_enabled", None)
        payload["json_skeleton"].pop("task_intent", None)
        payload["output_contract"] = (
            "Object keys: stage, mode, primary_subject, scene_goal, must_keep, must_avoid, "
            "asset_requirements, risk_notes, confidence."
        )
    if stage_name.startswith("generation_decision"):
        payload["visible_output_budget"] = {
            "final_prompt_chars": settings.claude_final_prompt_max_chars,
            "negative_prompt_chars": settings.claude_negative_prompt_max_chars,
            "rationale_chars": settings.claude_rationale_max_chars,
        }
        payload.pop("template_lock_contract", None)
        payload.pop("visual_grammar_contract", None)
        payload.pop("uploaded_assets", None)
        payload.pop("asset_binding_policy", None)
        payload["rules"] = (
            "Brief and locked frame govern; checkpoints supply compatible details. Emit one JSON decision. "
            f"Total JSON <= {output_limits['total_json_chars']} chars; final_prompt <= {output_limits['final_prompt_chars']} chars. "
            "Preserve template frame, source facts, requested CTA/contact placement, intended source/user QR placement, and provider count. "
            "Carry compatible slot, materialization and fidelity details."
        )
    if "ultra_micro" in stage_name and not uploaded_assets and not template_case_id:
        payload.pop("template_lock_contract", None)
        payload.pop("visual_grammar_contract", None)
        payload.pop("uploaded_assets", None)
        payload.pop("asset_binding_policy", None)
        payload["fallback"] = {
            "mode": fallback.get("mode"),
            "selected_case_ids": fallback.get("selected_case_ids", [])[:2],
            "generation_directives": fallback.get("generation_directives", {}),
        }
        payload["rules"] = (
            "Claude-led ultra-micro stage. Think silently, then output compact JSON only. "
            "First char {, last char }. No analysis/prose/markdown. "
            f"Total JSON <= {output_limits['total_json_chars']} chars; obey output_limits. "
            "Use only request, fallback, and checkpoints; no case comparison, ids, URLs, APIs, or source markers."
        )
        if stage_name.startswith("visual_strategy"):
            payload["output_contract"] = (
                "Object keys: stage, selected_case_ids, composition, lighting, palette, "
                "spatial_hierarchy, template_lock_notes, asset_fusion_notes, confidence."
            )
            payload["output_limits"] = {
                "total_json_chars": 1000,
                "selected_case_ids": 2,
                "composition_chars": 140,
                "lighting_chars": 90,
                "palette_chars": 90,
                "spatial_hierarchy_chars": 100,
                "template_lock_notes_chars": 90,
                "asset_fusion_notes_chars": 90,
            }
            for key in [
                "template_frame_plan",
                "asset_slot_plan",
                "asset_materialization_plan",
                "virtual_content_plan",
                "typography_plan",
                "module_narrative_plan",
                "module_completion_plan",
                "template_fidelity_gates",
            ]:
                payload["json_skeleton"].pop(key, None)
    elif not visual_grammar_contract:
        payload.pop("visual_grammar_contract", None)
    if stage_name.startswith("generation_decision"):
        payload["rules"] += " Write one provider prompt. No variants."
    if copy_rule := copy_instruction(task_relationship_model):
        payload["rules"] += " " + copy_rule
    if template_case_id:
        payload["rules"] += " " + TEMPLATE_COLOR_LAYOUT_GUIDANCE
    if layout_regions:
        payload.setdefault("visual_grammar_contract", {})["template_layout_regions"] = layout_regions
        payload["rules"] += _template_layout_planning_rules(visual_grammar_contract)
    if stage_name.endswith("_micro"):
        payload["rules"] += " This is a retry micro-stage: finish only the missing decision; no broad re-analysis."
    if focal_guidance:
        payload["instruction"] = f"{focal_guidance} {payload['instruction']}"
    if _local_typography_request(context.get("request") or {}):
        payload["instruction"] = CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE
        payload["rules"] = "Complete the current stage as compact JSON within its output limits. Keep only local type decisions."
        payload["candidate_cases"] = []
        payload["fallback"]["selected_case_ids"] = []
    return (
        "Return schema JSON only. Start with { immediately. No prose/markdown/analysis.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )


def _checkpoint_output_contract(stage_name: str) -> str:
    if stage_name.startswith("intent"):
        return (
            "Object keys: stage, mode, primary_subject, scene_goal, must_keep, must_avoid, "
            "asset_requirements, task_intent, risk_notes, confidence; optional qr_preservation_enabled. Short strings; arrays<=6."
        )
    if stage_name.startswith("visual_strategy"):
        return (
            "Object keys: stage, selected_case_ids, composition, lighting, palette, "
            "spatial_hierarchy, template_lock_notes, asset_fusion_notes, template_frame_plan, "
            "asset_slot_plan, asset_materialization_plan, virtual_content_plan, typography_plan, module_narrative_plan, module_completion_plan, template_fidelity_gates, confidence. One strategy only."
        )
    return (
        "Object keys: mode, selected_case_ids, final_prompt, negative_prompt, provider_parameters, "
        "prompt_rationale, confidence; optional qr_preservation_enabled and task_intent. final_prompt must be provider-ready and within visible_output_budget."
    )


def _checkpoint_output_limits(stage_name: str) -> dict[str, Any]:
    if stage_name.startswith("intent"):
        return {
            "total_json_chars": 1300,
            "max_array_items": 5,
            "primary_subject_chars": 120,
            "scene_goal_chars": 180,
            "list_item_chars": 70,
            "risk_note_chars": 60,
        }
    if stage_name.startswith("visual_strategy"):
        return {
            "total_json_chars": 1700,
            "selected_case_ids_items": 1 if "micro" in stage_name else 2,
            "composition_chars": 170,
            "lighting_chars": 90,
            "palette_chars": 90,
            "spatial_hierarchy_chars": 150,
            "template_lock_notes_chars": 130,
            "asset_fusion_notes_chars": 150,
            "template_frame_plan_chars": 170,
            "asset_slot_plan_items": 6,
            "asset_slot_plan_item_chars": 80,
            "asset_materialization_plan_chars": 130,
            "virtual_content_plan_chars": 130,
            "typography_plan_chars": 130,
            "module_narrative_plan_chars": 130,
            "module_completion_plan_chars": 130,
            "template_fidelity_gate_chars": 80,
        }
    return {
        "total_json_chars": 1800,
        "selected_case_ids_items": 1,
        "final_prompt_chars": settings.claude_final_prompt_max_chars,
        "negative_prompt_chars": settings.claude_negative_prompt_max_chars,
        "prompt_rationale_chars": settings.claude_rationale_max_chars,
    }


def _checkpoint_json_skeleton(stage_name: str) -> dict[str, Any]:
    if stage_name.startswith("intent"):
        return {
            "stage": "intent",
            "qr_preservation_enabled": False,
            "mode": "template_customize",
            "primary_subject": "...",
            "scene_goal": "...",
            "must_keep": ["..."],
            "must_avoid": ["..."],
            "asset_requirements": [],
            "task_intent": {
                "primary_relationship": "free_reference",
                "prompt_directive": "...",
            },
            "risk_notes": [],
            "confidence": 0.8,
        }
    if stage_name.startswith("visual_strategy"):
        return {
            "stage": "visual_strategy",
            "selected_case_ids": ["..."],
            "composition": "...",
            "lighting": "...",
            "palette": "...",
            "spatial_hierarchy": "...",
            "template_lock_notes": "...",
            "asset_fusion_notes": "...",
            "template_frame_plan": "...",
            "asset_slot_plan": [],
            "asset_materialization_plan": "...",
            "virtual_content_plan": "...",
            "typography_plan": "...",
            "module_narrative_plan": "...",
            "module_completion_plan": "...",
            "template_fidelity_gates": ["..."],
            "confidence": 0.8,
        }
    return {
        "mode": "template_customize",
        "selected_case_ids": ["..."],
        "final_prompt": "...",
        "negative_prompt": "",
        "provider_parameters": {"count": 1},
        "qr_preservation_enabled": False,
        "prompt_rationale": "...",
        "confidence": 0.8,
    }


def _matches_checkpoint_schema(payload: dict[str, Any], schema: dict[str, Any]) -> bool:
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    for field in required:
        if not isinstance(field, str):
            continue
        if field not in payload:
            return False
        value = payload.get(field)
        if value is None or value == "":
            return False
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    for field, spec in properties.items():
        if field not in payload or not isinstance(spec, dict):
            continue
        allowed = spec.get("enum")
        if isinstance(allowed, list) and payload[field] not in allowed:
            return False
    return True


def _checkpoint_visual_case(item: dict[str, Any], *, tight: bool, manual_frame: bool = False) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {}
    visual = item.get("visual_signal_brief") if isinstance(item.get("visual_signal_brief"), dict) else {}
    return {
        "case_id": item.get("case_id"),
        "title": _truncate(_text_value(item.get("title")), 38 if tight else 48),
        "category": item.get("category"),
        "summary": _truncate(_text_value(item.get("summary")), 42 if tight else 60),
        "style_tags": (item.get("style_tags") or [])[: (1 if tight else 2)],
        "use_case_tags": (item.get("use_case_tags") or [])[:1],
        "visual_brief": _truncate(_text_value(visual.get("brief")), 70 if tight else 90),
        "raw_visual_skeleton": _truncate(_text_value(item.get("raw_visual_skeleton")), 300 if manual_frame else (150 if tight else 240)),
        "reusable_principles": [
            _truncate(_text_value(value), 70 if tight else 90)
            for value in (visual.get("reusable_principles") or [])[: (2 if tight else 4)]
            if _text_value(value)
        ],
    }


def _compact_generation_checkpoints(checkpoints: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(checkpoints, dict):
        return {}
    compact: dict[str, Any] = {}
    intent = checkpoints.get("intent")
    if isinstance(intent, dict):
        compact["intent"] = {
            "mode": intent.get("mode"),
            "qr_preservation_enabled": intent.get("qr_preservation_enabled") is True,
            "primary_subject": _truncate(_text_value(intent.get("primary_subject")), 160),
            "scene_goal": _truncate(_text_value(intent.get("scene_goal")), 220),
            "must_keep": [_truncate(_text_value(item), 80) for item in (intent.get("must_keep") or [])[:6] if _text_value(item)],
            "must_avoid": [_truncate(_text_value(item), 70) for item in (intent.get("must_avoid") or [])[:4] if _text_value(item)],
        }
        task_intent = _compact_task_relationship_model(intent.get("task_intent"))
        if task_intent:
            compact["intent"]["task_intent"] = task_intent
    visual = checkpoints.get("visual_strategy")
    if isinstance(visual, dict):
        compact["visual_strategy"] = {
            "selected_case_ids": [str(item) for item in (visual.get("selected_case_ids") or [])[:3] if str(item).strip()],
            "composition": _truncate(_text_value(visual.get("composition")), 220),
            "lighting": _truncate(_text_value(visual.get("lighting")), 140),
            "palette": _truncate(_text_value(visual.get("palette")), 140),
            "spatial_hierarchy": _truncate(_text_value(visual.get("spatial_hierarchy")), 180),
            "template_lock_notes": _truncate(_text_value(visual.get("template_lock_notes")), 120),
            "asset_fusion_notes": _truncate(_text_value(visual.get("asset_fusion_notes")), 120),
            "template_frame_plan": _truncate(_text_value(visual.get("template_frame_plan")), 180),
            "asset_slot_plan": _compact_asset_slot_plan(visual.get("asset_slot_plan"), limit=6),
            "asset_materialization_plan": _truncate(_text_value(visual.get("asset_materialization_plan")), 140),
            "virtual_content_plan": _truncate(_text_value(visual.get("virtual_content_plan")), 140),
            "typography_plan": _truncate(_text_value(visual.get("typography_plan")), 140),
            "module_narrative_plan": _truncate(_text_value(visual.get("module_narrative_plan")), 140),
            "module_completion_plan": _truncate(_text_value(visual.get("module_completion_plan")), 140),
            "template_fidelity_gates": [
                _truncate(_text_value(item), 80)
                for item in (visual.get("template_fidelity_gates") or [])[:5]
                if _text_value(item)
            ],
        }
    return compact


def _checkpoint_stage_instruction(stage_name: str) -> str:
    if stage_name.startswith("intent"):
        return (
            "Understand the user's concrete image goal. Output subject, scene goal, must_keep, must_avoid, "
            "asset requirements, task_intent, risk notes, and confidence. Do not choose final wording yet."
        )
    if stage_name.startswith("visual_strategy") and "ultra_micro" in stage_name:
        return (
            "Plan composition, lighting, palette and hierarchy inside the chosen frame. No alternatives or final wording."
            f" {CLAUDE_TYPOGRAPHY_GUIDANCE}"
        )
    if stage_name.startswith("visual_strategy"):
        return (
            "Choose the reusable visual strategy: selected cases, composition, lighting, palette, hierarchy, "
            "template lock notes, asset fusion notes, template frame plan, asset slot plan, virtual content plan, "
            "typography plan, and template fidelity gates. Do not write the final image prompt yet."
            f" {CLAUDE_TYPOGRAPHY_GUIDANCE}"
        )
    return f"Resolve checkpoint conflicts in favor of the brief and locks. {CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE}"


def _template_layout_planning_rules(contract: dict[str, Any]) -> str:
    cues = contract.get("template_process_cues", "")
    return f" Apply template_layout_regions. {_TEMPLATE_LAYOUT_PLANNING_RULE} {cues}".rstrip()


def _claude_focal_guidance(context: dict[str, Any], case_summaries: list[Any], grammar: dict[str, Any]) -> str:
    request = context.get("request") or {}
    template_case_id = request.get("template_case_id")
    selected = next((item for item in case_summaries if isinstance(item, dict) and item.get("case_id") == template_case_id), {}) if template_case_id else {}
    template_evidence = _text_value(grammar.get("anchor_directive")) if template_case_id else ""
    profile = build_typography_profile(
        _text_value(request.get("user_prompt")),
        template_brief=f"{selected.get('title', '')}\n{selected.get('summary', '')}\n{template_evidence}",
        layout_regions=grammar.get("template_layout_regions") if template_case_id else None,
    )
    return typography_focal_guidance(profile)


def _compress_checkpoint_decision(
    raw: dict[str, Any],
    *,
    intent: dict[str, Any],
    visual_strategy: dict[str, Any],
    fallback: CreativeOrchestratorDecision,
    local_typography_edit: bool = False,
) -> dict[str, Any]:
    selected_case_ids = raw.get("selected_case_ids")
    if not isinstance(selected_case_ids, list) or not selected_case_ids:
        selected_case_ids = visual_strategy.get("selected_case_ids") if isinstance(visual_strategy.get("selected_case_ids"), list) else []
    selected_case_ids = [str(item) for item in selected_case_ids if str(item).strip()]
    template_case_id = _template_case_id_from_fallback(fallback)
    if template_case_id:
        selected_case_ids = [template_case_id]
    selected_case_ids = _dedupe(selected_case_ids or fallback.selected_case_ids)[:4]

    final_prompt = _sanitize_downstream_prompt(_text_value(raw.get("final_prompt")))
    if local_typography_edit:
        selected_case_ids = []
        if not final_prompt:
            final_prompt = _sanitize_downstream_prompt(
                _text_value(visual_strategy.get("typography_plan")) or _text_value(intent.get("scene_goal"))
            )
    elif not final_prompt:
        final_prompt = _fallback_prompt_from_checkpoints(intent=intent, visual_strategy=visual_strategy)
    negative_prompt = _text_value(raw.get("negative_prompt"))
    rationale = _text_value(raw.get("prompt_rationale")) or _text_value(visual_strategy.get("composition"))
    provider_parameters = raw.get("provider_parameters") if isinstance(raw.get("provider_parameters"), dict) else {}
    task_intent = _task_intent_from_checkpoints(raw=raw, intent=intent, visual_strategy=visual_strategy)

    compressed = {
        "mode": raw.get("mode") if raw.get("mode") in {"template_customize", "smart_enhance", "revision", "batch"} else fallback.mode,
        "selected_case_ids": selected_case_ids,
        "final_prompt": _truncate(final_prompt, settings.claude_final_prompt_max_chars),
        "negative_prompt": _truncate(negative_prompt, settings.claude_negative_prompt_max_chars),
        "provider_parameters": provider_parameters,
        # The final stage sees only a compact request. It cannot grant a right
        # that the full, current user-intent stage never granted.
        "qr_preservation_enabled": (
            raw.get("qr_preservation_enabled") is True
            and intent.get("qr_preservation_enabled") is True
        ),
        "prompt_rationale": _truncate(rationale, settings.claude_rationale_max_chars),
        "confidence": _bounded_float(raw.get("confidence"), _bounded_float(visual_strategy.get("confidence"), 0.78)),
    }
    if task_intent:
        compressed["task_intent"] = task_intent
    return compressed


def _visual_strategy_from_partial(
    *,
    intent: dict[str, Any],
    raw_decision: dict[str, Any],
    fallback: CreativeOrchestratorDecision,
) -> dict[str, Any]:
    selected_case_ids = raw_decision.get("selected_case_ids") if isinstance(raw_decision.get("selected_case_ids"), list) else []
    selected_case_ids = [str(item) for item in selected_case_ids if str(item).strip()]
    template_case_id = _template_case_id_from_fallback(fallback)
    if template_case_id:
        selected_case_ids = [template_case_id]
    selected_case_ids = _dedupe(selected_case_ids or fallback.selected_case_ids)[:4]
    final_prompt = _text_value(raw_decision.get("final_prompt"))
    scene_goal = _text_value(intent.get("scene_goal"))
    primary_subject = _text_value(intent.get("primary_subject"))
    must_keep = ", ".join(_text_value(item) for item in (intent.get("must_keep") or [])[:4] if _text_value(item))
    composition = _truncate(
        _sanitize_downstream_prompt(final_prompt or scene_goal or primary_subject or "Claude intent checkpoint defines the core image goal."),
        240,
    )
    if must_keep:
        composition = _truncate(f"{composition}; preserve {must_keep}", 260)
    return {
        "stage": "visual_strategy",
        "selected_case_ids": selected_case_ids,
        "composition": composition,
        "lighting": "Keep the selected template or request-compatible lighting; avoid expanding beyond the compressed Claude intent.",
        "palette": "Use a restrained palette compatible with the selected template and uploaded reference image.",
        "spatial_hierarchy": "Selected template frame first; uploaded hard-reference subject fills the replaceable subject slot.",
        "template_lock_notes": "Selected template remains the locked frame when present.",
        "asset_fusion_notes": "Hard uploaded identities remain provider input images and must not be reduced to text-only prompts.",
        "template_frame_plan": "Preserve the selected template's original visual grammar, including hero presence, information-module rhythm, background density, and layout hierarchy.",
        "asset_slot_plan": [],
        "asset_materialization_plan": "Treat uploaded images as concrete subject materials to be re-expressed in the selected template's native photography and module system, not as source frames.",
        "virtual_content_plan": "Generate missing template-native hero or background anchor content when the uploaded references do not supply it.",
        "typography_plan": "Preserve the selected template's typography discipline while using the user's requested visible language and copy.",
        "module_narrative_plan": "Map retained modules into the selected template's native narrative sequence instead of an even gallery or catalog.",
        "module_completion_plan": "Fill each retained role with visible content. Excluding copy leaves its visual content in place. Leave only declared negative space blank.",
        "template_fidelity_gates": [
            "selected template frame remains recognizable",
            "uploaded assets fill slots without overriding layout rhythm",
        ],
        "confidence": _bounded_float(raw_decision.get("confidence"), _bounded_float(intent.get("confidence"), 0.72)),
    }


def _task_intent_from_checkpoints(
    *,
    raw: dict[str, Any],
    intent: dict[str, Any],
    visual_strategy: dict[str, Any],
) -> dict[str, Any]:
    source = raw.get("task_intent") if isinstance(raw.get("task_intent"), dict) else {}
    if not source:
        source = intent.get("task_intent") if isinstance(intent.get("task_intent"), dict) else {}
    has_template_visual_plan = any(
        _text_value(visual_strategy.get(key))
        for key in [
            "template_frame_plan",
            "asset_materialization_plan",
            "virtual_content_plan",
            "typography_plan",
            "module_narrative_plan",
            "module_completion_plan",
        ]
    ) or bool(visual_strategy.get("asset_slot_plan")) or bool(visual_strategy.get("template_fidelity_gates"))
    if not source and not has_template_visual_plan:
        return {}
    payload = dict(source) if isinstance(source, dict) else {}
    field_map = {
        "template_frame_directive": "template_frame_plan",
        "visual_hierarchy_directive": "spatial_hierarchy",
        "asset_materialization_directive": "asset_materialization_plan",
        "virtual_content_directive": "virtual_content_plan",
        "typography_directive": "typography_plan",
        "module_narrative_directive": "module_narrative_plan",
        "layout_completion_directive": "module_completion_plan",
    }
    for target_key, visual_key in field_map.items():
        value = _text_value(payload.get(target_key)) or _text_value(visual_strategy.get(visual_key))
        if value:
            payload[target_key] = _truncate(value, 260)
    if not _text_value(payload.get("asset_distribution_directive")):
        slot_text = _slot_plan_text(visual_strategy.get("asset_slot_plan"))
        fallback = _text_value(visual_strategy.get("asset_fusion_notes"))
        distribution = slot_text or fallback
        if distribution:
            payload["asset_distribution_directive"] = _truncate(distribution, 260)
    if not payload.get("slot_plan"):
        slot_plan = _compact_asset_slot_plan(visual_strategy.get("asset_slot_plan"), limit=8)
        if slot_plan:
            payload["slot_plan"] = slot_plan
    if not payload.get("template_fidelity_gates"):
        gates = [
            _truncate(_text_value(item), 100)
            for item in (visual_strategy.get("template_fidelity_gates") or [])[:6]
            if _text_value(item)
        ]
        if gates:
            payload["template_fidelity_gates"] = gates
    return payload


def _fallback_prompt_from_checkpoints(*, intent: dict[str, Any], visual_strategy: dict[str, Any]) -> str:
    pieces = [
        _text_value(intent.get("primary_subject")),
        _text_value(intent.get("scene_goal")),
        _text_value(visual_strategy.get("composition")),
        _text_value(visual_strategy.get("lighting")),
        _text_value(visual_strategy.get("palette")),
        _text_value(visual_strategy.get("spatial_hierarchy")),
        _text_value(visual_strategy.get("asset_fusion_notes")),
        _text_value(visual_strategy.get("template_frame_plan")),
        _slot_plan_text(visual_strategy.get("asset_slot_plan")),
        _text_value(visual_strategy.get("asset_materialization_plan")),
        _text_value(visual_strategy.get("virtual_content_plan")),
        _text_value(visual_strategy.get("typography_plan")),
        _text_value(visual_strategy.get("module_narrative_plan")),
        _text_value(visual_strategy.get("module_completion_plan")),
        ", ".join(_text_value(item) for item in (visual_strategy.get("template_fidelity_gates") or [])[:4] if _text_value(item)),
    ]
    return _sanitize_downstream_prompt(", ".join(piece for piece in pieces if piece))


def _slot_plan_text(raw: Any) -> str:
    items = _compact_asset_slot_plan(raw, limit=6)
    if not items:
        return ""
    fragments: list[str] = []
    for item in items:
        parts = [value for value in [item.get("slot"), item.get("purpose"), item.get("scale"), item.get("rule")] if value]
        if parts:
            fragments.append(" / ".join(parts))
    if not fragments:
        return ""
    return "asset slot plan: " + "; ".join(fragments)


def _invoke_claude_file_mode(
    *,
    request: CreateCreativeRunRequest,
    fallback: CreativeOrchestratorDecision,
    candidate_cases: list[PromptCaseSummary],
    candidate_case_details: list[PromptCase],
    progress_callback: ClaudeProgressCallback | None = None,
) -> dict[str, Any] | None:
    command = _resolve_claude_command() or []
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise ClaudeInvocationError("llm_gateway_not_configured")
    workspace = _build_workspace(
        request=request, fallback=fallback,
        candidate_cases=candidate_cases, candidate_case_details=candidate_case_details,
    )
    source = _claude_code_source_selection(workspace)
    if not command or source.multimodal_requested or _requires_multimodal_claude_source(source):
        prompt = _build_inline_json_prompt(workspace)
        result, _ = _invoke_checkpoint_stage_with_micro(
            command=command, workspace=workspace, stage_name="single_stage_decision",
            prompt=prompt, micro_prompt=prompt, schema=CLAUDE_INLINE_DECISION_SCHEMA,
            trace=[], progress_callback=progress_callback,
        )
        return result
    budget = settings.claude_orchestrator_timeout_seconds
    deadline = time.perf_counter() + budget
    prompt = _build_inline_json_prompt(workspace)
    result = _try_primary_stage(
        workspace=workspace, stage_name="single_stage_decision", prompt=prompt,
        schema=CLAUDE_INLINE_DECISION_SCHEMA, timeout=budget / 3,
        trace=[], progress_callback=progress_callback,
    )
    if result:
        return result
    try:
        result = _invoke_legacy_primary(command, workspace, request, progress_callback)
        if result:
            return result
    except ClaudeInvocationError as exc:
        if not _should_try_claude_code_model_fallback(str(exc), after_compression_retries=True):
            raise
    result, meta = _invoke_claude_code_model_fallbacks(
        command=command, workspace=workspace, stage_name="single_stage_decision",
        prompt=prompt, schema=CLAUDE_INLINE_DECISION_SCHEMA,
        deadline=deadline, progress_callback=progress_callback,
    )
    if not result:
        raise ClaudeInvocationError(meta["failure_code"])
    return result


def _legacy_primary_timeout() -> float:
    budget = settings.claude_orchestrator_timeout_seconds
    return budget - budget / 3 - _relay_reserve(budget)


def _invoke_legacy_primary(
    command: list[str], workspace: Path, request: CreateCreativeRunRequest,
    progress_callback: ClaudeProgressCallback | None,
) -> dict[str, Any] | None:
    if not _uses_file_tools():
        return _invoke_claude_inline_json(command=command, workspace=workspace, progress_callback=progress_callback)
    source = _claude_code_source_selection(workspace)
    grammar = _read_json(workspace / "visual_grammar_contract.json") or {}
    focal_guidance = _claude_focal_guidance(
        {"request": request.model_dump()}, _read_json_list(workspace / "candidate_cases.json"),
        grammar,
    )
    prompt = _build_file_tool_prompt(local_typography_edit=_local_typography_request(request.model_dump()), focal_guidance=focal_guidance)
    command_line = [
        *command,
        "-p",
        "--system-prompt",
        _system_prompt(),
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(CLAUDE_INLINE_DECISION_SCHEMA, ensure_ascii=False, separators=(",", ":")),
        "--permission-mode",
        settings.claude_orchestrator_permission_mode,
        "--tools",
        settings.claude_orchestrator_tools,
        "--bare",
        "--no-session-persistence",
        "--add-dir",
        str(workspace),
    ]
    include_effort = bool(source.stage_kwargs.get("include_effort", True))
    _apply_claude_cli_acceleration_flags(command_line, include_effort=include_effort)
    if source.stage_kwargs.get("setting_sources_override"):
        command_line.extend(["--setting-sources", str(source.stage_kwargs["setting_sources_override"])])
    if source.model:
        command_line.extend(["--model", source.model])
    env = dict(os.environ)
    if source.stage_kwargs.get("strip_model_fallback_env"):
        _strip_claude_code_model_fallback_env(env)
    _configure_wokey_cli(env, source.model)
    env.setdefault("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
    env.setdefault("CLAUDE_CODE_ATTRIBUTION_HEADER", "0")
    env.setdefault("MAX_STRUCTURED_OUTPUT_RETRIES", "1")
    env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(settings.claude_orchestrator_max_output_tokens)
    started = time.perf_counter()
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="running",
        provider=source.provider,
        model=source.model,
        timeout_seconds=_legacy_primary_timeout(),
        attempt=1,
    )
    try:
        completed = _run_claude_subprocess(
            command_line,
            input_text=prompt,
            timeout_seconds=_legacy_primary_timeout(),
            cwd=workspace,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        _write_text(workspace / "claude_stdout.txt", _timeout_output(exc.stdout))
        _write_text(workspace / "claude_stderr.txt", _timeout_output(exc.stderr))
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="error",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code="claude_timeout",
            attempt=1,
        )
        raise ClaudeInvocationError("claude_timeout") from exc
    _write_text(workspace / "claude_stdout.txt", completed.stdout or "")
    _write_text(workspace / "claude_stderr.txt", completed.stderr or "")
    failure = _classify_claude_failure(completed.stdout, completed.stderr, completed.returncode)
    if failure:
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="error",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code=failure,
            attempt=1,
        )
        raise ClaudeInvocationError(failure)
    if completed.returncode != 0:
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="missing_decision",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code="nonzero_exit",
            attempt=1,
        )
        return None
    decision = _read_claude_decision(workspace)
    if isinstance(decision, dict):
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="success",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            attempt=1,
        )
        return decision
    parsed = _parse_json_from_text(completed.stdout or "")
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="success" if parsed else "missing_decision",
        provider=source.provider,
        model=source.model,
        timeout_seconds=_legacy_primary_timeout(),
        duration_ms=_elapsed_ms(started),
        failure_code=None if parsed else "missing_decision",
        attempt=1,
    )
    return parsed


def _invoke_claude_file_mode_compat(
    *,
    request: CreateCreativeRunRequest,
    fallback: CreativeOrchestratorDecision,
    candidate_cases: list[PromptCaseSummary],
    candidate_case_details: list[PromptCase],
    progress_callback: ClaudeProgressCallback | None = None,
) -> dict[str, Any] | None:
    kwargs = {
        "request": request,
        "fallback": fallback,
        "candidate_cases": candidate_cases,
        "candidate_case_details": candidate_case_details,
    }
    if _callable_accepts_keyword(_invoke_claude_file_mode, "progress_callback"):
        return _invoke_claude_file_mode(**kwargs, progress_callback=progress_callback)
    provider = "openai"
    model = GPT
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="running",
        provider=provider,
        model=model,
        timeout_seconds=_legacy_primary_timeout(),
        attempt=1,
    )
    started = time.perf_counter()
    try:
        result = _invoke_claude_file_mode(**kwargs)
    except ClaudeInvocationError as exc:
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="error",
            provider=provider,
            model=model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code=str(exc),
            attempt=1,
        )
        raise
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="success" if result else "missing_decision",
        provider=provider,
        model=model,
        timeout_seconds=_legacy_primary_timeout(),
        duration_ms=_elapsed_ms(started),
        failure_code=None if result else "missing_decision",
        attempt=1,
    )
    return result


def _callable_accepts_keyword(func: Any, keyword: str) -> bool:
    try:
        parameters = inspect.signature(func).parameters.values()
    except (TypeError, ValueError):
        return True
    for parameter in parameters:
        if parameter.kind is inspect.Parameter.VAR_KEYWORD or parameter.name == keyword:
            return True
    return False


def _invoke_claude_inline_json(
    *,
    command: list[str],
    workspace: Path,
    progress_callback: ClaudeProgressCallback | None = None,
) -> dict[str, Any] | None:
    prompt = _build_inline_json_prompt(workspace)
    source = _claude_code_source_selection(workspace)
    include_effort = bool(source.stage_kwargs.get("include_effort", True))
    command_line = [
        *command,
        "-p",
        "--system-prompt",
        _system_prompt(),
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(CLAUDE_INLINE_DECISION_SCHEMA, ensure_ascii=False, separators=(",", ":")),
        "--permission-mode",
        settings.claude_orchestrator_permission_mode,
        "--tools",
        "none",
        "--bare",
        "--no-session-persistence",
    ]
    if include_effort:
        command_line.extend(["--effort", settings.claude_orchestrator_effort])
    _apply_claude_cli_acceleration_flags(command_line, include_effort=include_effort)
    if source.stage_kwargs.get("setting_sources_override"):
        command_line.extend(["--setting-sources", str(source.stage_kwargs["setting_sources_override"])])
    if source.model:
        command_line.extend(["--model", source.model])
    env = dict(os.environ)
    if source.stage_kwargs.get("strip_model_fallback_env"):
        _strip_claude_code_model_fallback_env(env)
    _configure_wokey_cli(env, source.model)
    env.setdefault("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
    env.setdefault("CLAUDE_CODE_ATTRIBUTION_HEADER", "0")
    env.setdefault("MAX_STRUCTURED_OUTPUT_RETRIES", "1")
    env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(settings.claude_orchestrator_max_output_tokens)
    started = time.perf_counter()
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="running",
        provider=source.provider,
        model=source.model,
        timeout_seconds=_legacy_primary_timeout(),
        attempt=1,
    )
    try:
        completed = _run_claude_subprocess(
            command_line,
            input_text=prompt,
            timeout_seconds=_legacy_primary_timeout(),
            cwd=workspace,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        _write_text(workspace / "claude_stdout.txt", _timeout_output(exc.stdout))
        _write_text(workspace / "claude_stderr.txt", _timeout_output(exc.stderr))
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="error",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code="claude_timeout",
            attempt=1,
        )
        raise ClaudeInvocationError("claude_timeout") from exc
    _write_text(workspace / "claude_stdout.txt", completed.stdout or "")
    _write_text(workspace / "claude_stderr.txt", completed.stderr or "")
    failure = _classify_claude_failure(completed.stdout, completed.stderr, completed.returncode)
    if failure:
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="error",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code=failure,
            attempt=1,
        )
        raise ClaudeInvocationError(failure)
    if completed.returncode != 0:
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="missing_decision",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            failure_code="nonzero_exit",
            attempt=1,
        )
        return None
    decision = _parse_structured_output(completed.stdout or "")
    if isinstance(decision, dict):
        _write_json(workspace / "decision.json", decision)
        _emit_claude_progress(
            progress_callback,
            stage="single_stage_decision",
            status="success",
            provider=source.provider,
            model=source.model,
            timeout_seconds=_legacy_primary_timeout(),
            duration_ms=_elapsed_ms(started),
            attempt=1,
        )
        return decision
    _emit_claude_progress(
        progress_callback,
        stage="single_stage_decision",
        status="missing_decision",
        provider=source.provider,
        model=source.model,
        timeout_seconds=_legacy_primary_timeout(),
        duration_ms=_elapsed_ms(started),
        failure_code="missing_decision",
        attempt=1,
    )
    return None


def _normalize_decision(
    raw: dict[str, Any],
    *,
    fallback: CreativeOrchestratorDecision,
    fallback_retrieval_plan: CaseRetrievalPlan,
    candidate_cases: list[PromptCaseSummary],
) -> CreativeOrchestratorDecision:
    raw = _coerce_claude_decision_shape(raw)
    candidate_ids = {item.case_id for item in candidate_cases}
    selected_case_ids = [
        str(item)
        for item in raw.get("selected_case_ids", [])
        if str(item).strip() and (str(item) in candidate_ids or str(item) in fallback.selected_case_ids)
    ]
    template_case_id = _template_case_id_from_fallback(fallback)
    if template_case_id:
        selected_case_ids = [template_case_id]
    else:
        selected_case_ids = _dedupe(selected_case_ids or fallback.selected_case_ids)[: fallback_retrieval_plan.limit]
    retrieval_plan = _normalize_retrieval_plan(raw.get("case_retrieval_plan"), fallback_retrieval_plan)
    generation_directives = raw.get("generation_directives") if isinstance(raw.get("generation_directives"), dict) else {}
    provider_parameters = _normalize_provider_parameters(raw.get("provider_parameters"), generation_directives)
    provider_parameters = _apply_request_output_overrides(provider_parameters, fallback.generation_directives)
    final_prompt = _truncate(
        _sanitize_downstream_prompt(_text_value(raw.get("final_prompt")) or _text_value(generation_directives.get("prompt"))),
        settings.claude_final_prompt_max_chars,
    )
    negative_prompt = _truncate(
        _text_value(raw.get("negative_prompt")) or _text_value(generation_directives.get("negative_prompt")),
        settings.claude_negative_prompt_max_chars,
    )
    prompt_rationale = _truncate(
        _text_value(raw.get("prompt_rationale")) or _text_value(raw.get("rationale")),
        settings.claude_rationale_max_chars,
    )
    quality_gates = raw.get("quality_gates") if isinstance(raw.get("quality_gates"), dict) else {}
    return CreativeOrchestratorDecision(
        decision_id=new_id("orc"),
        qr_preservation_enabled=raw.get("qr_preservation_enabled") is True,
        provider="claude-code",
        mode=raw.get("mode") if raw.get("mode") in {"template_customize", "smart_enhance", "revision", "batch"} else fallback.mode,
        selected_case_ids=selected_case_ids,
        case_retrieval_plan=retrieval_plan,
        final_prompt=final_prompt,
        negative_prompt=negative_prompt,
        provider_parameters=provider_parameters,
        prompt_rationale=prompt_rationale,
        prompt_directives=_normalize_prompt_directives(raw.get("prompt_directives")),
        task_intent=_normalize_task_intent(raw.get("task_intent")),
        stage_commands=_normalize_stage_commands(raw.get("stage_commands")),
        generation_directives=_apply_request_output_overrides(
            {**generation_directives, **provider_parameters},
            fallback.generation_directives,
        ),
        quality_gates={**fallback.quality_gates, **quality_gates},
        confidence=_bounded_float(raw.get("confidence"), 0.78 if raw.get("selected_case_ids") else fallback.confidence),
        created_at=utc_now(),
    )


def _normalize_task_intent(raw: Any) -> OrchestratorTaskIntent | None:
    if not isinstance(raw, dict):
        return None
    payload = dict(raw)
    relationship = _text_value(payload.get("primary_relationship") or payload.get("asset_relationship"))
    relationship_aliases = {
        "template_food_slot_replacement": "replace_template_food_subject",
        "template_slot_replacement": "replace_template_subject",
        "content_extraction": "extract_composite_content",
        "content_source": "extract_composite_content",
        "slot_fill": "fill_template_slots",
        "reference": "free_reference",
    }
    if relationship:
        payload["primary_relationship"] = relationship_aliases.get(relationship, relationship)
    list_fields = ["negative_prompt_additions", "review_expectations", "template_fidelity_gates"]
    for key in list_fields:
        value = payload.get(key)
        if isinstance(value, list):
            payload[key] = [_text_value(item) for item in value if _text_value(item)]
        elif value:
            payload[key] = [_text_value(value)]
    slot_plan = payload.get("slot_plan")
    if isinstance(slot_plan, list):
        payload["slot_plan"] = [item for item in slot_plan[:8] if isinstance(item, dict)]
    elif slot_plan:
        payload["slot_plan"] = [{"slot": _text_value(slot_plan)}]
    try:
        return OrchestratorTaskIntent.model_validate(payload)
    except Exception:
        return None


def _normalize_retrieval_plan(raw: Any, fallback: CaseRetrievalPlan) -> CaseRetrievalPlan:
    if not isinstance(raw, dict):
        return fallback
    payload = fallback.model_dump()
    for key in ["query_text", "category_filters", "use_case_filters", "style_filters", "risk_filters", "limit", "diversity_level"]:
        if key in raw:
            payload[key] = raw[key]
    try:
        return CaseRetrievalPlan.model_validate(payload)
    except Exception:
        return fallback


def _normalize_stage_commands(raw: Any) -> list[StageCommand]:
    commands: list[StageCommand] = []
    if not isinstance(raw, list):
        return commands
    for item in raw[:12]:
        if not isinstance(item, dict):
            continue
        try:
            commands.append(StageCommand.model_validate(item))
        except Exception:
            continue
    return commands


def _template_case_id_from_fallback(fallback: CreativeOrchestratorDecision) -> str | None:
    if fallback.mode != "template_customize" or not fallback.selected_case_ids:
        return None
    return fallback.selected_case_ids[0]


def _coerce_claude_decision_shape(raw: dict[str, Any]) -> dict[str, Any]:
    payload = dict(raw)
    selected_cases = payload.get("selected_cases")
    if "selected_case_ids" not in payload and isinstance(selected_cases, list):
        payload["selected_case_ids"] = [
            str(item.get("case_id"))
            for item in selected_cases
            if isinstance(item, dict) and str(item.get("case_id", "")).strip()
        ]
    generated = payload.get("generation_directives") if isinstance(payload.get("generation_directives"), dict) else {}
    if not _text_value(payload.get("final_prompt")) and _text_value(generated.get("prompt")):
        payload["final_prompt"] = _text_value(generated.get("prompt"))
    if not _text_value(payload.get("negative_prompt")) and _text_value(generated.get("negative_prompt")):
        payload["negative_prompt"] = _text_value(generated.get("negative_prompt"))
    if not isinstance(payload.get("provider_parameters"), dict):
        payload["provider_parameters"] = _normalize_provider_parameters(None, generated)
    if not isinstance(payload.get("prompt_directives"), dict):
        rationale = _selection_rationale_from_cases(selected_cases)
        prompt = _text_value(payload.get("final_prompt")) or _text_value(generated.get("prompt"))
        if prompt or rationale:
            payload["prompt_directives"] = {
                "visual_strategy": prompt,
                "case_selection_rationale": rationale,
                "reusable_prompt_atoms": [
                    value
                    for value in [
                        _text_value(generated.get("style")),
                        _text_value(generated.get("mood")),
                    ]
                    if value
                ],
                "composition": _text_value(generated.get("composition")) or None,
                "lighting": _text_value(generated.get("lighting")) or None,
                "color_palette": _text_value(generated.get("color_palette")) or None,
                "negative_prompt_additions": _split_negative_prompt(generated.get("negative_prompt")),
                "safety_notes": ["Use selected cases as abstract references only; do not copy brands, logos, or raw images."],
            }
    return payload


def _normalize_provider_parameters(raw: Any, generation_directives: dict[str, Any] | None = None) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    directives = generation_directives if isinstance(generation_directives, dict) else {}
    for key in [
        "aspect_ratio",
        "count",
        "quality",
        "provider_hint",
        "output_format",
        "size",
        "background",
        "work_intensity",
    ]:
        if key in directives:
            merged[key] = directives[key]
    if isinstance(raw, dict):
        for key, value in raw.items():
            if value is not None and str(key) not in _INTERNAL_GENERATION_KEYS:
                merged[str(key)] = value
    if "count" in merged:
        try:
            merged["count"] = max(1, min(int(merged["count"]), 8))
        except Exception:
            merged.pop("count", None)
    return merged


def _apply_request_output_overrides(params: dict[str, Any], request_output: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(params or {})
    for key, value in (request_output or {}).items():
        if value is not None and str(key) not in _INTERNAL_GENERATION_KEYS:
            merged[str(key)] = value
    if "count" not in merged:
        merged["count"] = 1
    try:
        merged["count"] = max(1, min(int(merged["count"]), 8))
    except Exception:
        merged["count"] = 1
    return merged


def _provider_visible_output(output: dict[str, Any] | None) -> dict[str, Any]:
    return {
        str(key): value
        for key, value in dict(output or {}).items()
        if str(key) not in _INTERNAL_GENERATION_KEYS
    }


def _disable_claude_cache_read(output: dict[str, Any] | None) -> bool:
    value = (output or {}).get("disable_semantic_cache")
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _prompt_transform_profile(request: CreateCreativeRunRequest, *, fallback_mode: str) -> dict[str, str]:
    output = request.output or {}
    requested = str(output.get("prompt_transform_mode") or "").strip().lower()
    v2_mode = str(request.mode_hint or fallback_mode or "").strip()
    if requested not in {"stable", "enhanced", "exploration", "original", "strict", "off"}:
        requested = _default_prompt_transform_mode(v2_mode)
        source = "v2_mode_fallback"
    else:
        source = "output.prompt_transform_mode"

    alias_map = {
        "original": "stable",
        "strict": "enhanced",
        "off": "exploration",
    }
    transform_mode = alias_map.get(requested, requested)
    fidelity_mode = {
        "stable": "original",
        "enhanced": "strict",
        "exploration": "off",
    }.get(transform_mode, "strict")
    return {
        "source": source,
        "v2_mode": v2_mode,
        "transform_mode": transform_mode,
        "fidelity_mode": fidelity_mode,
        "claude_instruction": _prompt_transform_claude_instruction(transform_mode),
    }


def _default_prompt_transform_mode(v2_mode: str) -> str:
    if v2_mode == "template_customize":
        return "stable"
    if v2_mode in {"smart_enhance", "revision", "batch"}:
        return "enhanced"
    return "enhanced"


def _prompt_transform_claude_instruction(transform_mode: str) -> str:
    if transform_mode == "stable":
        return (
            "Stable mode: preserve the selected template and user intent closely; avoid unnecessary new creative direction. "
            "Produce a clean final prompt without extra prompt-guard wrapping."
        )
    if transform_mode == "exploration":
        return (
            "Exploration mode: deliberately choose a visibly different creative path from stable mode. Vary at least one "
            "major artistic lever such as camera angle, pose, lighting mood, background depth, framing, color contrast, "
            "material atmosphere, or scene staging; make the final prompt read as an intentional creative alternative, "
            "not only a slightly richer version of the baseline. Still obey safety, selected template priority, uploaded "
            "hard references, exact required text/logo constraints, and explicit negative requirements."
        )
    return (
        "Enhanced mode: optimize the creative prompt while preserving hard constraints; emphasize exact text, logo, "
        "template lock, uploaded asset intent, composition requirements, and negative requirements so downstream generation "
        "does not weaken them."
    )


def _selection_rationale_from_cases(selected_cases: Any) -> str:
    if not isinstance(selected_cases, list):
        return ""
    notes: list[str] = []
    for item in selected_cases[:4]:
        if isinstance(item, dict):
            case_id = _text_value(item.get("case_id"))
            reason = _text_value(item.get("reason"))
            if case_id and reason:
                notes.append(f"{case_id}: {reason}")
    return "; ".join(notes)


def _split_negative_prompt(value: Any) -> list[str]:
    text = _text_value(value)
    if not text:
        return []
    return [item.strip() for item in text.replace("，", ",").split(",") if item.strip()][:8]


def _normalize_prompt_directives(raw: Any) -> PromptDirectives:
    if not isinstance(raw, dict):
        return PromptDirectives()
    payload = dict(raw)
    for key in ["visual_strategy", "case_selection_rationale", "composition", "lighting", "color_palette"]:
        if key in payload:
            payload[key] = _text_value(payload[key])
    for key in ["reusable_prompt_atoms", "negative_prompt_additions", "safety_notes"]:
        value = payload.get(key)
        if isinstance(value, list):
            payload[key] = [_text_value(item) for item in value if _text_value(item)]
        elif value:
            payload[key] = [_text_value(value)]
    try:
        return PromptDirectives.model_validate(payload)
    except Exception:
        return PromptDirectives(
            visual_strategy=_text_value(raw.get("visual_strategy")),
            case_selection_rationale=_text_value(raw.get("case_selection_rationale")),
            reusable_prompt_atoms=[],
            composition=_text_value(raw.get("composition")) or None,
            lighting=_text_value(raw.get("lighting")) or None,
            color_palette=_text_value(raw.get("color_palette")) or None,
            negative_prompt_additions=[],
            safety_notes=[],
        )


def _text_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(_text_value(item) for item in value if _text_value(item))
    if isinstance(value, dict):
        return "; ".join(f"{key}: {_text_value(item)}" for key, item in value.items() if _text_value(item))
    return str(value).strip()


def _sanitize_downstream_prompt(value: str) -> str:
    clean = str(value or "")
    replacements = [
        (r"\bcase_github_[a-z0-9_.-]+\b", "selected visual reference"),
        (r"\bgithub_evolinkai_[a-z0-9_.-]+\b", "curated visual reference"),
        (r"\basset_[a-z0-9_.-]+\b", "uploaded visual reference"),
        (r"\bprovider_id\b", "source"),
        (r"\bsource_url\b", "source"),
        (r"\bapi[_ -]?key\b", "credential"),
        (r"\bEvoLinkAI\b", "curated reference"),
    ]
    for pattern, replacement in replacements:
        clean = re.sub(pattern, replacement, clean, flags=re.IGNORECASE)
    return " ".join(clean.split())


def _build_workspace(
    *,
    request: CreateCreativeRunRequest,
    fallback: CreativeOrchestratorDecision,
    candidate_cases: list[PromptCaseSummary],
    candidate_case_details: list[PromptCase],
) -> Path:
    workspace = settings.claude_orchestrator_workspace_dir / fallback.decision_id
    workspace.mkdir(parents=True, exist_ok=True)
    asset_context = build_asset_context(request)
    source_selection = _select_claude_source_for_request(request=request, asset_context=asset_context)
    local_typography_edit = is_local_typography_edit(asset_context)
    if request.template_case_id:
        candidate_case_details = [
            template_prompt_evidence(case) if case.case_id == request.template_case_id else case
            for case in candidate_case_details
        ]
    visual_grammar_contract = build_visual_grammar_contract(
        mode=fallback.mode,
        user_prompt=request.user_prompt,
        cases=[] if local_typography_edit else candidate_case_details,
        asset_context=asset_context,
        orchestrator_decision=fallback,
    )
    prompt_transform_profile = _prompt_transform_profile(request, fallback_mode=fallback.mode)
    if local_typography_edit:
        candidate_cases = []
        candidate_case_details = []
        fallback = fallback.model_copy(update={"selected_case_ids": []})
        prompt_transform_profile.pop("claude_instruction", None)
    _write_json(
        workspace / "context.json",
        {
            "request": request.model_dump(mode="json"),
            "prompt_transform_profile": prompt_transform_profile,
        },
    )
    _write_json(workspace / "candidate_cases.json", [item.model_dump(mode="json") for item in candidate_cases])
    _write_json(workspace / "candidate_case_details.json", [_case_detail_for_claude(item) for item in candidate_case_details])
    _write_json(workspace / "uploaded_assets.json", asset_context.get("uploaded_assets", []))
    _write_json(workspace / "task_relationship_model.json", asset_context.get("task_relationship_model") or {})
    _write_json(workspace / "template_lock_contract.json", asset_context.get("template_lock_contract") or {})
    _write_json(workspace / "asset_binding_policy.json", asset_context.get("asset_binding_plan") or {})
    _write_json(workspace / "visual_grammar_contract.json", visual_grammar_contract or {})
    _write_json(workspace / "claude_source_selection.json", source_selection)
    _write_json(workspace / "fallback_decision.json", fallback.model_dump(mode="json"))
    _write_json(workspace / "OUTPUT_CONTRACT.json", CLAUDE_DECISION_SCHEMA)
    _write_json(workspace / "decision_template.json", _decision_template(fallback))
    _write_text(
        workspace / "MISSION.md",
        CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE if local_typography_edit else "\n".join(
            [
                "# Claude Image Creative Orchestrator Mission",
                copy_instruction(asset_context.get("task_relationship_model") or {}),
                "",
                "- 你是 Custom Media Agent 2.0 的最高层中枢大脑，不是普通检索器。",
                "- 你的任务是审美判断、案例取舍、提示词策略、生成调度和质量门禁。",
                "- 本地结构化检索只提供候选证据；最终选择和组合由你裁决。",
                "- visual_grammar_contract.json 定义视觉语法锁：模板或主锚点控制构图、主体框架、视觉层级、氛围、光影、背景密度、排版节奏和设计语言；用户控制语义内容。",
                "- 如果 context.request.template_case_id 非空，它是用户手选原型，视觉语法强锁，优先级高于自动检索、Claude 草稿和上传图布局。",
                "- 有手选原型时，selected_case_ids[0] 必须保留该 template_case_id；final_prompt 必须在该原型的视觉语法基础上替换/改写用户主体，不得只借颜色/边框。",
                "- 有手选原型时，不得把多卡片、信息图、海报版式、注释排版或复杂背景原型简化成普通单人肖像/纯背景棚拍；除非原型本身就是这种结构。",
                f"- When visual_grammar_contract.json contains template_layout_regions: {_TEMPLATE_LAYOUT_PLANNING_RULE}",
                "- 没有手选原型时，从合格候选中选一个主视觉锚点。没有合格候选时，按用户需求构图，selected_case_ids 留空。辅助案例只提供局部风格。",
                "- 如果手选原型包含 typography、notes、cards、labels、feature sheet 或 infographic，negative_prompt 不要禁止 text；只禁止错误文字、乱码、品牌 logo、水印和签名。",
                "- 用户补充的感觉、用途、风格词只作为次级约束；如果与手选原型冲突，以手选原型为准。",
                "- 如果存在 uploaded_assets.json 和 asset_binding_policy.json，上传图只能作为证据和 slot 变量；有手选原型或自动锚点时，上传图不得覆盖视觉语法的构图、光影、版式、背景密度、空间层级、氛围和视觉节奏。",
                "- You must output task_intent as your own central-brain understanding of the user's asset/template relationship. Do not merely echo task_relationship_model.json if the user's natural-language intent says otherwise.",
                "- task_intent.primary_relationship must be one of: replace_template_food_subject, replace_template_subject, extract_composite_content, fill_template_slots, free_reference, no_uploaded_assets. Use replace_template_food_subject when uploaded food photos should replace food/product content in the selected template; use extract_composite_content only when uploaded assets are source posters/menus/screenshots whose copy, facts, QR, or business information must be extracted.",
                "- If task_intent says template-slot replacement, include a prompt_directive that preserves each uploaded replacement subject as an identifiable template-native contribution and keeps the selected template's module hierarchy intelligible; do not force literal pasted photo frames unless the user asks for a collage/gallery.",
                "- For template-driven layouts, task_intent.layout_completion_directive should assign content to every retained role, including visual content in caption-free modules.",
                "- For uploaded replacement images, task_intent.asset_materialization_directive should decide whether the upload is re-photographed/adapted as a template-native subject, used as a literal photo surface, or used as source evidence.",
                "- For selected templates with information/process/story modules, task_intent.module_narrative_directive should map the user's materials into the template's native narrative sequence instead of flattening them into a gallery.",
                "- If the user's visible copy is in Chinese, task_intent.visible_text_language should say Simplified Chinese and visible_text_policy should forbid inheriting English placeholder recipe labels from the template.",
                "- If task_relationship_model.json says primary_relationship=replace_template_food_subject or replace_template_subject, uploaded images are concrete replacement subjects for template slots; do not downgrade them to style signals or composite_content_source.",
                "- asset_binding_policy.json 中的 fusion_mode、placement_intent、target_surface 和 review_expectations 是硬素材意图约束；尤其是 Logo/主体/人脸/背景，不得被你改写成泛泛风格参考。",
                "- 如果上传图是成品海报、菜单、周卡、信息表、截图，或 fusion_mode=composite_content_source，只提取语义内容和硬引用；不得继承其整体网格、背景和版式；只有用户明确要求或源图确有二维码时才保留二维码/扫码位。",
                "- 如果视觉语法需要大主图、主视觉场景、信息带或留白区，而上传素材没有对应图片，你必须自动生成符合用户主题的虚拟内容补齐。",
                "- 如果 Logo 的 fusion_mode 是 logo_product_surface，必须把上传 Logo 作为真实参考图融入目标物体表面；不得输出为海报角标、页脚、水印、边框贴片或自行虚构的新 Logo。",
                "- 如果上传图是主体、Logo、人脸或必须背景，请在 final_prompt 中把它称为 uploaded reference image，并要求 provider 使用图片输入；不要只把硬约束降级为文字描述。",
                "- candidate_case_details.json 中的 visual_signal_brief 是系统提炼出的视觉 DNA，优先关注强调色、材质、光影、构图和审美方向。",
                "- 不要只迁移背景主色；如果案例有小面积但关键的金色、墨绿、玻璃高光、金属边缘或深色对比，也要判断是否应抽象迁移。",
                "- context.prompt_transform_profile 定义本次提示词转换档位：enhanced/strict 需要更强保真和硬约束保护；stable/original 需要轻整理、贴近原意；exploration/off 必须主动给出可见差异化的创意替代方案，例如改变角度、姿态、光影情绪、背景层次、裁切、色彩对比、材质氛围或场景调度中的至少一类，但仍必须服从安全、模板优先级、上传硬引用、精确文字/Logo约束和用户明确禁项。",
                "- 当前用户提示词明确要求的输出画布尺寸/比例优先于 context.request.output、模板和默认值；仅当提示词没有明确输出画布要求时，context.request.output 的非 auto/default 尺寸/比例才作为画幅锁。不得把参考图或物体尺寸当作输出画布，也不得追加与用户明确要求冲突的尺寸/比例；是否支持该规格由后续 Provider 能力适配决定，不支持时使用原生默认，不擅自改成近似比例。",
                "- 你必须直接输出 final_prompt、negative_prompt、provider_parameters 和 prompt_rationale。",
                "- final_prompt 是给 gpt-image-2 或兼容 ImageProvider 的最终输入，不要让下游再猜你的审美意图。",
                "- final_prompt 不得包含内部 case_id、asset_id、provider_id、source_url、API 或仓库工程标识。",
                "- 输出必须是机器可执行 JSON，写入 decision.json。",
                "- decision.json 必须简洁，建议小于 5000 字符；最多选择 4 个案例；不要输出长篇分析。",
                "- 不得要求人类中途阅读报告后再继续。",
                "- 不得绕过版权、安全和商用风险门禁。",
            ]
        ),
    )
    return workspace


def _select_claude_source_for_request(*, request: CreateCreativeRunRequest, asset_context: dict[str, Any]) -> dict[str, Any]:
    needs_multimodal, reason = _request_needs_multimodal_claude(request=request, asset_context=asset_context)
    return {
        "provider": "openai",
        "model": GPT,
        "reason": reason if needs_multimodal else "default_text_primary",
        "multimodal_requested": needs_multimodal,
        "default_text_model": GPT,
        "multimodal_model": GPT,
    }


def _request_needs_multimodal_claude(*, request: CreateCreativeRunRequest, asset_context: dict[str, Any]) -> tuple[bool, str]:
    uploaded_assets = asset_context.get("uploaded_assets") if isinstance(asset_context.get("uploaded_assets"), list) else []
    provider_images = (
        asset_context.get("provider_input_images") if isinstance(asset_context.get("provider_input_images"), list) else []
    )
    provider_plan = asset_context.get("provider_input_plan") if isinstance(asset_context.get("provider_input_plan"), dict) else {}
    binding_plan = asset_context.get("asset_binding_plan") if isinstance(asset_context.get("asset_binding_plan"), dict) else {}
    bindings = binding_plan.get("bindings") if isinstance(binding_plan.get("bindings"), list) else []
    if not uploaded_assets and not provider_images and not bindings and not request.assets:
        return False, "no_uploaded_assets"
    if provider_plan.get("reference_image_count") or provider_plan.get("requires_image_reference"):
        return True, "provider_input_images_required"
    for item in provider_images:
        if not isinstance(item, dict):
            continue
        role = _text_value(item.get("role"))
        fusion_mode = _text_value(item.get("fusion_mode"))
        if item.get("provider_input_required") or role in _MULTIMODAL_SOURCE_ROLES or fusion_mode in _MULTIMODAL_FUSION_MODES:
            return True, "hard_reference_input_image"
    for item in bindings:
        if not isinstance(item, dict):
            continue
        role = _text_value(item.get("role"))
        fusion_mode = _text_value(item.get("fusion_mode"))
        if item.get("provider_input_required") or role in _MULTIMODAL_SOURCE_ROLES or fusion_mode in _MULTIMODAL_FUSION_MODES:
            return True, "asset_binding_requires_visual_understanding"
    prompt = request.user_prompt.lower()
    if uploaded_assets and re.search(
        r"(识别|看图|读图|图片里|图中|保留.*图|二维码|qr|文案|菜单|海报|截图|产品|logo|商标|人脸|人物|食物|菜品|优惠|价格|套餐|购买)",
        prompt,
        flags=re.IGNORECASE,
    ):
        return True, "prompt_requests_uploaded_image_understanding"
    return False, "uploaded_assets_soft_reference"


def _build_file_tool_prompt(*, local_typography_edit: bool = False, focal_guidance: str = "") -> str:
    if local_typography_edit:
        return (
            "Read context.json, uploaded_assets.json, asset_binding_policy.json and OUTPUT_CONTRACT.json. "
            f"{_CANVAS_AUTHORITY} "
            f"{CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE} Write the compact decision to decision.json. Output only decision-ready."
        )
    return QR_PRESERVATION_INSTRUCTION + "\n" + "\n".join(
        [
            "请阅读当前目录内的 MISSION.md、context.json、candidate_cases.json、candidate_case_details.json、fallback_decision.json、OUTPUT_CONTRACT.json、decision_template.json。",
            "If task_relationship_model.json exists, read it before choosing prompt strategy; it defines whether uploads replace template slots, supply semantic content, or only serve as references.",
            _CANVAS_AUTHORITY,
            "如果存在 uploaded_assets.json、template_lock_contract.json、asset_binding_policy.json、visual_grammar_contract.json，也必须读取。它们定义上传图视觉摘要、模板锁合同、素材绑定 slot 和视觉语法锁。",
            "先独立判断用户真正想要的图片目标、审美方向、用途和风险，再从候选案例中选择最适合启发提示词的案例。",
            "candidate_cases.json 是轻量索引，candidate_case_details.json 包含可复用的 prompt atoms、视觉特征、visual_signal_brief 和截断后的原始提示词。",
            "visual_signal_brief 是系统预提炼的视觉 DNA：请特别判断强调色、材质、光影、构图和审美方向；不要只复用背景主色而忽略小面积但关键的点缀色或材质边缘。",
            "如果 context.json 中 request.template_case_id 非空，它是用户手选原型，必须作为最高优先级视觉语法锚点，并保留为 selected_case_ids 的第一项。",
            "有手选原型时，不要改选其他案例作为主风格；只能在手选原型基础上融合用户主体和兼容的补充要求。",
            "有手选原型时，必须迁移原型的视觉语法：主体框架、构图重心、空间层级、背景密度、排版/注释处理、主视觉强度和设计语言；不要把海报/信息图/多卡片原型改写成普通单人肖像。",
            f"When a template is hand-selected: {TEMPLATE_COLOR_LAYOUT_GUIDANCE}",
            "无手选原型时，从合格候选中选一个主视觉锚点。没有合格候选时，按用户需求构图，selected_case_ids 留空。",
            "有视觉语法锚点且存在上传图时，上传图只能填入 replaceable slots：主体、商品身份、Logo、人脸、文字内容、用户明确要求保留的源图二维码、小道具；不得覆盖锚点的构图、光影、整体风格和视觉节奏。",
            "必须遵守 asset_binding_policy 中的 fusion_mode、placement_intent、target_surface 和 review_expectations；这些字段是上传素材的真实意图判定，不是可选说明。",
            "You must output task_intent as the central-brain decision for how uploaded assets relate to the selected template. If task_relationship_model conflicts with the user's plain-language intent, task_intent should correct it.",
            "For food-photo replacement tasks, set task_intent.primary_relationship=replace_template_food_subject and make every uploaded food photo a distinct visible module inside the selected template hierarchy.",
            "For source-poster/menu/screenshot extraction tasks, set task_intent.primary_relationship=extract_composite_content and extract only the requested facts, copy, real QR, or business content without inheriting the source layout.",
            "Use task_intent.visible_text_language and visible_text_policy to keep visible copy in the user's requested language instead of inheriting template placeholder labels.",
            "If task_relationship_model.primary_relationship is replace_template_food_subject or replace_template_subject, final_prompt must frame uploaded images as replacement subjects for existing template slots, not as a new layout, style reference, or composite content sheet.",
            "When a selected template is active, task_intent should also include generic visual-grammar transfer fields when relevant: template_frame_directive, visual_hierarchy_directive, asset_distribution_directive, asset_materialization_directive, virtual_content_directive, typography_directive, module_narrative_directive, layout_completion_directive, slot_plan, and template_fidelity_gates.",
            "For multi-upload replacement tasks, do not merely say every upload is visible; decide how their relative scale and slot roles preserve the selected template's hierarchy. If the template has a hero/background visual and uploads do not supply it, use virtual_content_directive to synthesize it.",
            "If the selected template is a recipe/process/infographic poster, module_narrative_directive should preserve that narrative grammar: hero, ingredient/process evidence, benefit or serving notes, and closing offer rhythm as appropriate to the user's content.",
            "If the selected template has an explicit typography system, preserve it in final_prompt with the requested copy. "
            "Keep any typography_directive consistent with the final treatment.",
            f"{focal_guidance} {CLAUDE_TYPOGRAPHY_GUIDANCE} {CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE}".strip(),
            "若 fusion_mode=composite_content_source，上传图是内容证据而不是主画面参考；不得复制它的整页布局、菜单网格、截图结构或背景密度；不得为了通用 CTA 凭空添加二维码或扫码占位。",
            "若视觉语法锚点需要关键主视觉而上传素材没有对应素材，自动生成符合用户主题的虚拟主视觉补齐。",
            "若 Logo 的 fusion_mode=logo_product_surface，final_prompt 必须要求 uploaded reference image 中的 Logo 被自然印刷/刺绣/贴附到目标物体表面，并明确禁止被放成海报下方、角标、水印或独立贴片。",
            "无手选原型时，可以灵活适配上传图和合格案例。没有合格候选时按用户需求构图。硬素材约束仍需要通过 provider input images 保真。",
            "没有手选原型时，你可以推翻 fallback_decision 的 selected_case_ids、prompt_directives 和 generation_directives，但必须保留安全边界。",
            "必须输出 final_prompt、negative_prompt、provider_parameters 和 prompt_rationale。final_prompt 要精简、原创、可直接用于 gpt-image-2。",
            "final_prompt 不得包含内部 case_id、asset_id、provider_id、source_url、API 或仓库工程标识。",
            "只输出必要字段；selected_case_ids 最多 4 个；每个说明字段保持 1-2 句话；不要把候选案例原文复制到 decision.json。",
            "请把最终机器可执行决策写入当前目录下文件名严格等于 decision.json 的文件，不要使用绝对路径，格式遵守 OUTPUT_CONTRACT.json。",
            "stdout 只输出 decision-ready。",
            "工作目录就是当前目录。",
        ]
    )


def _user_asset_instructions(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Carry current user-authored directives separately from automatic briefs."""
    request = context.get("request")
    assets = request.get("assets") if isinstance(request, dict) else None
    if not isinstance(assets, list):
        return []
    return [
        {key: item[key] for key in ("asset_id", "role", "reference_mode", "constraint_strength", "notes")
         if key in item and item[key] is not None}
        for item in assets if isinstance(item, dict)
    ]


def _build_inline_json_prompt(workspace: Path) -> str:
    context = _read_json(workspace / "context.json") or {}
    fallback = _read_json(workspace / "fallback_decision.json") or {}
    asset_binding_policy = _read_json(workspace / "asset_binding_policy.json") or {}
    task_relationship_model = _read_json(workspace / "task_relationship_model.json") or {}
    template_lock_contract = _read_json(workspace / "template_lock_contract.json") or {}
    visual_grammar_contract = _read_json(workspace / "visual_grammar_contract.json") or {}
    uploaded_assets = _read_json_list(workspace / "uploaded_assets.json")
    template_case_id = (context.get("request") or {}).get("template_case_id")
    case_summaries = _read_json_list(workspace / "candidate_cases.json")
    focal_guidance = _claude_focal_guidance(context, case_summaries, visual_grammar_contract)
    prompt_transform_profile = context.get("prompt_transform_profile") if isinstance(context.get("prompt_transform_profile"), dict) else {}
    fallback_selected_case_ids = fallback.get("selected_case_ids", [])
    if template_case_id:
        fallback_selected_case_ids = [template_case_id]
    payload = {
        "task": "Return one compact image prompt decision as JSON only.",
        "rules": (
            "Use the locked layout and brief's content. Select one eligible case or []. Honor asset binding. "
            f"{CLAUDE_TYPOGRAPHY_GUIDANCE} {CLAUDE_TYPOGRAPHY_FINAL_GUIDANCE} "
            f"negative<={_CLAUDE_INLINE_NEGATIVE_PROMPT_CHAR_BUDGET}; rationale<={_CLAUDE_INLINE_RATIONALE_CHAR_BUDGET}; no ids/URLs/API/brand copying. "
            "Follow prompt_transform.claude_instruction."
        ),
        # No source pixels means preservation is impossible, not a semantic
        # classification shortcut. Keep the normal no-upload fast path lean.
        "qr_preservation_policy": (
            QR_PRESERVATION_INSTRUCTION if uploaded_assets
            else "No reference assets: qr_preservation_enabled=false."
        ),
        "user_request": (context.get("request") or {}).get("user_prompt", ""),
        "template_case_id": template_case_id,
        "requested_output": _provider_visible_output((context.get("request") or {}).get("output", {})),
        "prompt_transform": prompt_transform_profile,
        "fallback": {
            "mode": fallback.get("mode"),
            "selected_case_ids": fallback_selected_case_ids[:3],
            "generation_directives": fallback.get("generation_directives"),
        },
        "template_lock_contract": _compact_template_lock(template_lock_contract),
        "visual_grammar_contract": _compact_visual_grammar_contract(visual_grammar_contract),
        "task_relationship_model": _compact_task_relationship_model(task_relationship_model),
        "uploaded_assets": _compact_uploaded_assets(uploaded_assets),
        "asset_binding_policy": _compact_asset_binding_policy(asset_binding_policy),
        "candidate_cases": _compact_inline_cases(
            case_summaries,
            _read_json_list(workspace / "candidate_case_details.json"),
            template_case_id=template_case_id,
        ),
    }
    asset_instructions = _user_asset_instructions(context)
    if asset_instructions:
        payload["user_asset_instructions"] = asset_instructions
    if copy_rule := copy_instruction(task_relationship_model):
        payload["rules"] += " " + copy_rule
    if template_case_id:
        payload["rules"] += " " + TEMPLATE_COLOR_LAYOUT_GUIDANCE
    if visual_grammar_contract.get("template_layout_regions"):
        payload["rules"] += _template_layout_planning_rules(visual_grammar_contract)
    if focal_guidance:
        payload["rules"] = f"{focal_guidance} {payload['rules']}"
    if _local_typography_request(context.get("request") or {}):
        payload["rules"] = CLAUDE_LOCAL_TYPOGRAPHY_GUIDANCE
        payload["candidate_cases"] = []
        payload["fallback"]["selected_case_ids"] = []
    return (
        "Return compact JSON only. final_prompt is the exact image prompt. "
        f"Total JSON <= {_CLAUDE_INLINE_JSON_CHAR_BUDGET} chars; final_prompt <= {_CLAUDE_INLINE_FINAL_PROMPT_CHAR_BUDGET} chars. "
        "Use dense visual directives. No markdown/prose/analysis/chain-of-thought/extra keys.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )


def _compact_inline_cases(
    summaries: list[Any],
    details: list[Any],
    *,
    template_case_id: str | None = None,
) -> list[dict[str, Any]]:
    details_by_id = {str(item.get("case_id")): item for item in details if isinstance(item, dict)}
    compact: list[dict[str, Any]] = []
    source_items = summaries
    if template_case_id:
        source_items = [item for item in summaries if isinstance(item, dict) and str(item.get("case_id")) == template_case_id]
    for item in source_items[: (1 if template_case_id else 3)]:
        if not isinstance(item, dict):
            continue
        detail = details_by_id.get(str(item.get("case_id")), {})
        compact.append(
            {
                "case_id": item.get("case_id"),
                "title": _truncate(_text_value(item.get("title")), 52),
                "category": item.get("category"),
                "summary": _truncate(_text_value(item.get("summary")), 70 if template_case_id else 56),
                "style_tags": item.get("style_tags", [])[: (3 if template_case_id else 2)],
                "use_case_tags": item.get("use_case_tags", [])[: (3 if template_case_id else 2)],
                "prompt_atoms": {}
                if template_case_id
                else _compact_atoms(detail.get("prompt_atoms", {}) if isinstance(detail, dict) else {}),
                "raw_visual_skeleton": _compact_case_excerpt(_text_value(detail.get("raw_prompt_excerpt")), limit=300)
                if template_case_id and isinstance(detail, dict)
                else "",
                "visual_signal_brief": _compact_visual_signal_brief(
                    detail.get("visual_signal_brief", {}) if isinstance(detail, dict) else {},
                    tight=bool(template_case_id),
                ),
            }
        )
    return compact


def _compact_atoms(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    compact: dict[str, str] = {}
    for key in ["composition", "lighting", "color_palette", "mood"]:
        value = _text_value(raw.get(key))
        if value:
            compact[key] = _truncate(value, 50)
    return compact


def _compact_visual_signal_brief(raw: Any, *, tight: bool = False) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    compact: dict[str, Any] = {}
    brief = _text_value(raw.get("brief"))
    if brief:
        compact["brief"] = _truncate(brief, 90 if tight else 105)
    keys = [
        "accent_color_signals",
        "material_signals",
        "lighting_signals",
        "composition_signals",
    ]
    for key in keys:
        value = raw.get(key)
        if isinstance(value, list):
            compact[key] = [
                _truncate(_text_value(item), 32 if tight else 38)
                for item in value[:1]
                if _text_value(item)
            ]
    reusable = raw.get("reusable_principles")
    if isinstance(reusable, list):
        compact["reusable_principles"] = [
            _truncate(_text_value(item), 48 if tight else 56)
            for item in reusable[:1]
            if _text_value(item)
        ]
    return compact


def _compact_template_lock(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        return {}
    return {
        "priority": raw.get("priority"),
        "locked": (raw.get("locked_elements") or [])[:4],
        "slots": (raw.get("replaceable_slots") or [])[:4],
        "policy": raw.get("conflict_policy"),
    }


def _compact_visual_grammar_contract(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        return {}
    source_risk = raw.get("source_layout_risk") if isinstance(raw.get("source_layout_risk"), dict) else {}
    information_integrity = raw.get("information_integrity") if isinstance(raw.get("information_integrity"), dict) else {}
    asset_frame_strategy = raw.get("asset_frame_strategy") if isinstance(raw.get("asset_frame_strategy"), dict) else {}
    return {
        "mode": raw.get("mode"),
        "strength": raw.get("lock_strength"),
        "primary_title": _truncate(_text_value(raw.get("primary_anchor_title")), 54),
        "aux_titles": [_truncate(_text_value(item), 36) for item in (raw.get("auxiliary_case_titles") or [])[:2]],
        "locked": (raw.get("locked_visual_grammar") or [])[:6],
        "replaceable": (raw.get("replaceable_semantic_content") or [])[:5],
        "anchor": _truncate(_text_value(raw.get("anchor_directive") or raw.get("visual_signal_brief")), 240),
        **({"template_layout_regions": raw["template_layout_regions"]} if raw.get("template_layout_regions") else {}),
        "source_layout_risk": {
            "detected": bool(source_risk.get("detected")),
            "markers": (source_risk.get("markers") or [])[:5],
        },
        "info": {
            "active": bool(information_integrity.get("active")),
            "priority": information_integrity.get("priority"),
            "fields": (information_integrity.get("critical_fields") or [])[:5],
            "canvas": _truncate(_text_value(information_integrity.get("canvas_policy")), 110),
        },
        "asset_frame_strategy": {
            "mode": asset_frame_strategy.get("mode"),
            "frame_source": asset_frame_strategy.get("frame_source"),
            "uploaded_layout_may_override_case": asset_frame_strategy.get("uploaded_layout_may_override_case"),
            "content_extraction": asset_frame_strategy.get("content_extraction"),
            "reason": _truncate(_text_value(asset_frame_strategy.get("reason")), 110),
        },
        "policy": _truncate(_text_value(raw.get("conflict_policy")), 180),
    }


def _compact_task_relationship_model(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        return {}
    return {
        "primary_relationship": raw.get("primary_relationship"),
        "frame_owner": raw.get("frame_owner"),
        "uploaded_asset_role": raw.get("uploaded_asset_role"),
        "target_surface": raw.get("target_surface"),
        "target_label": raw.get("target_label"),
        "asset_count": raw.get("uploaded_asset_count"),
        "content_extraction": bool(raw.get("content_extraction")),
        "template_slot_replacement": bool(raw.get("template_slot_replacement")),
        "provider_input_priority": raw.get("provider_input_priority"),
        "review": (raw.get("review_expectations") or [])[:3],
        "directive": _truncate(_text_value(raw.get("prompt_directive")), 180),
        "frame": _truncate(_text_value(raw.get("template_frame_directive")), 120),
        "distribution": _truncate(_text_value(raw.get("asset_distribution_directive")), 120),
        "materialization": _truncate(_text_value(raw.get("asset_materialization_directive")), 120),
        "virtual": _truncate(_text_value(raw.get("virtual_content_directive")), 100),
        "typography": _truncate(_text_value(raw.get("typography_directive")), 100),
        "narrative": _truncate(_text_value(raw.get("module_narrative_directive")), 120),
        "completion": _truncate(_text_value(raw.get("layout_completion_directive")), 120),
    }


def _compact_asset_slot_plan(raw: Any, *, limit: int) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    compact: list[dict[str, str]] = []
    for item in raw[:limit]:
        if not isinstance(item, dict):
            text = _truncate(_text_value(item), 80)
            if text:
                compact.append({"slot": text})
            continue
        slot = {
            "slot": _truncate(_text_value(item.get("slot") or item.get("slot_name") or item.get("role")), 40),
            "purpose": _truncate(_text_value(item.get("purpose") or item.get("target") or item.get("content")), 60),
            "scale": _truncate(_text_value(item.get("scale") or item.get("relative_scale") or item.get("size")), 32),
            "rule": _truncate(_text_value(item.get("rule") or item.get("directive") or item.get("placement")), 80),
        }
        if slot.get("slot") == "qr_code":
            for key in ("source_asset_id", "target_surface"):
                value = item.get(key)
                if isinstance(value, str) and value:
                    slot[key] = value
        cleaned = {key: value for key, value in slot.items() if value}
        if cleaned:
            compact.append(cleaned)
    return compact


def _compact_uploaded_assets(raw: list[Any]) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for item in raw[:5]:
        if not isinstance(item, dict):
            continue
        brief = item.get("brief") if isinstance(item.get("brief"), dict) else {}
        compact.append(
            {
                "role": item.get("role"),
                "constraint_strength": item.get("constraint_strength"),
                "status": item.get("status"),
                "visual_summary": _truncate(_text_value(brief.get("visual_summary")), 90),
                "identity_requirements": (brief.get("identity_requirements") or [])[:2],
                "style_signals": (brief.get("style_signals") or [])[:2],
                "provider_input_required": brief.get("provider_input_required"),
            }
        )
    return compact


def _compact_asset_binding_policy(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    bindings: list[dict[str, Any]] = []
    template_mode = raw.get("mode") == "template_lock"
    for item in (raw.get("bindings") or [])[: (3 if template_mode else 5)]:
        if not isinstance(item, dict):
            continue
        binding: dict[str, Any] = {
            "role": item.get("role"),
            "strength": item.get("constraint_strength"),
            "slot": item.get("binding_slot"),
            "fusion": item.get("fusion_mode"),
            "placement": _compact_placement_intent(item.get("placement_intent")),
            "surface": item.get("target_surface"),
            "input_required": item.get("provider_input_required"),
            "review": (item.get("review_expectations") or [])[:2],
        }
        if not template_mode:
            binding["allowed"] = (item.get("allowed_to_override") or [])[:2]
            binding["blocked"] = (item.get("not_allowed_to_override") or [])[:3]
            binding["conflict"] = _truncate(_text_value(item.get("conflict_resolution")), 70)
        bindings.append(binding)
    return {
        "mode": raw.get("mode"),
        "bindings": bindings,
        "conflicts": (raw.get("conflicts") or [])[: (1 if template_mode else 3)],
        "provider_input_plan": _compact_provider_input_plan(raw.get("provider_input_plan")),
    }


def _compact_placement_intent(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {
        "mode": raw.get("mode"),
        "target_surface": raw.get("target_surface"),
        "target_label": raw.get("target_label"),
        "source": raw.get("source"),
        "instruction": _truncate(_text_value(raw.get("instruction")), 55),
    }


def _compact_provider_input_plan(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return {
        "operation": raw.get("operation"),
        "reference_count": raw.get("reference_image_count"),
        "requires_reference": raw.get("requires_image_reference"),
        "fusion_modes": (raw.get("fusion_modes") or [])[:3],
        "review": (raw.get("review_expectations") or [])[:2],
    }


def _compact_case_excerpt(value: str, *, limit: int) -> str:
    clean = _text_value(value)
    if not clean:
        return ""
    frame_markers = ("background", "color block", "colour block", "color field", "colour field")
    markers = [
        *frame_markers,
        "floor",
        "reflect",
        "typography",
        "composition",
        "centered",
        "oversized",
        "giant",
        "model",
        "leaning",
        "lighting",
        "poster",
        "card",
        "annotation",
    ]
    clean = _sanitize_case_excerpt_sentence(clean)
    if clean.startswith("{"):
        return _truncate(clean, min(limit, 220))
    clauses = re.split(r"(?<=[.!?。！？])\s+|\s*[,，;；]\s*", clean)
    frame = [clause.strip() for clause in clauses if any(marker in clause.lower() for marker in frame_markers)]
    other = [clause.strip() for clause in clauses if any(marker in clause.lower() for marker in markers)]
    picked = _dedupe([_truncate(clause, 180) for clause in [*frame, *other] if clause])
    return _truncate("; ".join(picked[:4]) if picked else clean, limit)


def _sanitize_case_excerpt_sentence(value: str) -> str:
    clean = _text_value(value)
    if not clean:
        return ""
    clean = re.sub(r"[\"“”][^\"“”]{1,90}[\"“”]", "campaign copy", clean)
    clean = re.sub(r"\b[A-Z][A-Z0-9]{3,}(?:\s+[A-Z0-9]{2,}){0,4}\b", "campaign text", clean)
    clean = re.sub(r"\{argument[^{}]*\}", "requested variant", clean)
    return clean


def _system_prompt() -> str:
    return (
        "You are the highest-level creative orchestration brain for a custom image generation agent. "
        f"{_CANVAS_AUTHORITY} "
        f"{CLAUDE_VISUAL_AUTHORITY} "
        "Return only compact executable JSON matching the schema. No markdown, explanations, analysis, "
        f"chain-of-thought, or extra keys. Keep total JSON under {_CLAUDE_INLINE_JSON_CHAR_BUDGET} characters."
    )


def _case_detail_for_claude(case: PromptCase) -> dict[str, Any]:
    visual_signals = build_case_visual_signals(case)
    return {
        "case_id": case.case_id,
        "title": case.title,
        "category": case.category,
        "summary": case.summary,
        "style_tags": case.style_tags,
        "use_case_tags": case.use_case_tags,
        "risk_tags": case.risk_tags,
        "prompt_atoms": case.prompt_atoms,
        "visual_features": case.visual_features,
        "visual_signal_brief": visual_signals.as_dict(),
        "quality_score": case.quality_score,
        "license_policy": case.license_policy.model_dump(mode="json"),
        "raw_prompt_excerpt": _truncate(case.raw_prompt, 900),
    }


def _decision_template(fallback: CreativeOrchestratorDecision) -> dict[str, Any]:
    return {
        "mode": fallback.mode,
        "selected_case_ids": fallback.selected_case_ids,
        "case_retrieval_plan": fallback.case_retrieval_plan.model_dump(),
        "final_prompt": "",
        "qr_preservation_enabled": False,
        "negative_prompt": "",
        "provider_parameters": {
            "aspect_ratio": fallback.generation_directives.get("aspect_ratio"),
            "count": fallback.generation_directives.get("count"),
            "quality": fallback.generation_directives.get("quality"),
            "provider_hint": fallback.generation_directives.get("provider_hint"),
        },
        "prompt_rationale": "",
        "prompt_directives": {
            "visual_strategy": "",
            "case_selection_rationale": "",
            "reusable_prompt_atoms": [],
            "composition": "",
            "lighting": "",
            "color_palette": "",
            "negative_prompt_additions": [],
            "safety_notes": [],
        },
        "task_intent": {
            "primary_relationship": "free_reference",
            "target_surface": "",
            "target_label": "",
            "fusion_mode": "",
            "content_extraction": False,
            "template_slot_replacement": False,
            "provider_input_required": False,
            "visible_text_language": "",
            "visible_text_policy": "",
            "prompt_directive": "",
            "template_frame_directive": "",
            "visual_hierarchy_directive": "",
            "asset_distribution_directive": "",
            "asset_materialization_directive": "",
            "virtual_content_directive": "",
            "typography_directive": "",
            "module_narrative_directive": "",
            "layout_completion_directive": "",
            "slot_plan": [],
            "template_fidelity_gates": [],
            "negative_prompt_additions": [],
            "review_expectations": [],
            "rationale": "",
        },
        "stage_commands": [item.model_dump() for item in fallback.stage_commands],
        "generation_directives": fallback.generation_directives,
        "quality_gates": fallback.quality_gates,
        "confidence": fallback.confidence,
    }


def _resolve_claude_command() -> list[str] | None:
    configured = str(settings.claude_orchestrator_cli or "claude").strip()
    if not configured:
        return None
    resolved = None
    if os.name == "nt" and Path(configured).suffix.lower() not in {".cmd", ".exe", ".bat", ".ps1"}:
        resolved = shutil.which(f"{configured}.cmd") or shutil.which(f"{configured}.exe")
    resolved = resolved or shutil.which(configured)
    if resolved:
        return [resolved]
    if Path(configured).exists():
        return [configured]
    return None


def _apply_claude_cli_acceleration_flags(command_line: list[str], *, include_effort: bool = True) -> None:
    if include_effort and "--effort" not in command_line:
        command_line.extend(["--effort", settings.claude_orchestrator_effort])
    if settings.claude_orchestrator_disable_slash_commands and "--disable-slash-commands" not in command_line:
        command_line.append("--disable-slash-commands")


def _parse_json_from_text(text: str) -> dict[str, Any] | None:
    cleaned = str(text or "").strip()
    if not cleaned:
        return None
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None
    return None


def _classify_claude_failure(stdout: str | None, stderr: str | None, returncode: int) -> str | None:
    if returncode == 0 and _has_successful_structured_result(stdout):
        return None
    raw_text = f"{stdout or ''}\n{stderr or ''}"
    text = raw_text.lower()
    if "usage policy" in text or '"stop_reason":"refusal"' in text or '"stop_reason": "refusal"' in text:
        return "claude_policy_refusal"
    if ("context canceled" in text or "context deadline exceeded" in text) and ("kimi" in text or "api.kimi.com" in text):
        return "kimi_context_canceled"
    if "context canceled" in text:
        return "upstream_context_canceled"
    if any(marker in text for marker in ("connection refused", "connection reset", "econnreset", "enotfound", "could not resolve", "name resolution")):
        return "claude_connection_error"
    if "no available accounts" in text or ("api_error_status" in text and "503" in text and "available" in text):
        return "kimi_no_available_accounts"
    if re.search(r"(?:status|http|api_error_status)[^0-9]{0,16}401\b", text):
        return "claude_shared_credential_rejected"
    if re.search(r"(?:status|http|api_error_status)[^0-9]{0,16}403\b", text):
        if _structured_model_scoped_denial(raw_text):
            return "claude_candidate_access_denied"
        return "claude_unclassified_forbidden"
    if re.search(r"(?:status|http|api_error_status)[^0-9]{0,16}(?:408|425|429|500|502|503|504)\b", text):
        return "claude_upstream_unavailable"
    if "reasoning" in text and ("not supported" in text or "not valid" in text):
        return "claude_reasoning_not_supported"
    if "api.kimi.com" in text:
        return "kimi_upstream_error"
    if "502" in text and ("kimi" in text or "sub2api" in text):
        return "kimi_sub2api_502"
    if (
        "output token maximum" in text
        or "max_output_tokens" in text
        or "claude_code_max_output_tokens" in text
        or "response exceeded" in text and "output token" in text
    ):
        return "claude_output_token_limit"
    if "error_max_structured_output_retries" in text or "failed to provide valid structured output" in text:
        return "claude_structured_output_retries_exhausted"
    if "api error" in text:
        return "claude_api_error"
    if returncode != 0:
        return f"claude_cli_exit_{returncode}"
    return None


def _structured_model_scoped_denial(raw_text: str) -> bool:
    """Recognize only explicit JSON error code plus candidate/model scope."""
    decoder = json.JSONDecoder()
    for index, char in enumerate(raw_text):
        if char != "{":
            continue
        try:
            payload, _ = decoder.raw_decode(raw_text[index:])
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        error = payload.get("error") if isinstance(payload.get("error"), dict) else payload
        code = str(error.get("code") or error.get("type") or "").strip().lower()
        scope = str(error.get("scope") or error.get("category") or "").strip().lower()
        if code in {"model_not_found", "model_not_available", "model_access_denied", "model_permission"} and scope in {"model", "candidate"}:
            return True
    return False


def _has_successful_structured_result(stdout: str | None) -> bool:
    try:
        parsed = json.loads(str(stdout or "").strip())
    except Exception:
        return False
    if not isinstance(parsed, dict):
        return False
    if parsed.get("type") == "result" and parsed.get("is_error") is False:
        structured = parsed.get("structured_output")
        if isinstance(structured, dict):
            return True
        result = parsed.get("result")
        return isinstance(result, str) and isinstance(_parse_json_from_text(result), dict)
    return False


def _timeout_output(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _parse_structured_output(text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(str(text or "").strip())
    except Exception:
        return _parse_json_from_text(text)
    if isinstance(parsed, dict):
        structured = parsed.get("structured_output")
        if isinstance(structured, dict):
            return structured
        result = parsed.get("result")
        if isinstance(result, str):
            return _parse_json_from_text(result)
        return parsed
    return None


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _read_json_list(path: Path) -> list[Any]:
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _read_claude_decision(workspace: Path) -> dict[str, Any] | None:
    direct = _read_json(workspace / "decision.json")
    if direct:
        return direct
    ignored = {"fallback_decision.json", "decision_template.json", "OUTPUT_CONTRACT.json"}
    for path in sorted(workspace.glob("*decision.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        if path.name in ignored:
            continue
        parsed = _read_json(path)
        if parsed:
            return parsed
    return None


def _poster_layout_cache_fields(request: CreateCreativeRunRequest) -> dict[str, list[str]]:
    layout = poster_layout_requirements(request.user_prompt) if not request.template_case_id else frozenset()
    return {"poster_layout": sorted(layout)} if layout else {}


def _decision_cache_schema(request: CreateCreativeRunRequest) -> str:
    suffix = "_locked_layout" if request.template_case_id else ""
    if _local_typography_request(request.model_dump()):
        suffix = "_source_typography"
    if request.assets or request.template_case_id:
        suffix += "_canvas_reframe"
    return _CLAUDE_DECISION_CACHE_SCHEMA + suffix + ("_source_copy_v2" if request.assets else "")


def _local_typography_request(request: dict[str, Any]) -> bool:
    return local_typography_edit_requested(
        str(request.get("user_prompt") or ""),
        edit_source_asset_id=request.get("edit_source_asset_id"),
        template_case_id=request.get("template_case_id"),
    )


def _cache_key(
    *,
    request: CreateCreativeRunRequest,
    fallback_mode: str,
    fallback_retrieval_plan: CaseRetrievalPlan,
    candidate_cases: list[PromptCaseSummary],
) -> str:
    layout_fields = _poster_layout_cache_fields(request)
    payload = {
        "cache_schema": _decision_cache_schema(request),
        "user_prompt": request.user_prompt,
        "mode_hint": request.mode_hint,
        "prompt_transform": _prompt_transform_profile(request, fallback_mode=fallback_mode),
        "template_case_id": request.template_case_id,
        "assets": _request_assets_for_cache(request),
        "output": _provider_visible_output(request.output),
        "fallback_mode": fallback_mode,
        "retrieval_plan": fallback_retrieval_plan.model_dump(mode="json"),
        "candidate_case_ids": [item.case_id for item in (candidate_cases if layout_fields else candidate_cases[:8])],
        **layout_fields,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _read_cached_decision(cache_key: str) -> dict[str, Any] | None:
    if not settings.claude_orchestrator_cache_enabled:
        return None
    cache = _read_cache_store()
    cached = cache.get(cache_key)
    return _cached_decision_payload(cached)


def _read_semantic_cached_decision(metadata: dict[str, Any]) -> tuple[str, dict[str, Any], float] | None:
    if not settings.claude_orchestrator_cache_enabled or not settings.claude_orchestrator_semantic_cache_enabled:
        return None
    cache = _read_cache_store()
    best: tuple[str, dict[str, Any], float] | None = None
    for cached_key, entry in cache.items():
        if not isinstance(cached_key, str) or not isinstance(entry, dict):
            continue
        cached_metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else None
        cached_decision = _cached_decision_payload(entry)
        if not cached_metadata or not cached_decision:
            continue
        score = _semantic_cache_score(metadata, cached_metadata)
        if score < settings.claude_orchestrator_semantic_cache_threshold:
            continue
        if best is None or score > best[2]:
            best = (cached_key, {**cached_decision, "qr_preservation_enabled": False}, score)
    return best


def _write_cached_decision(cache_key: str, raw_decision: dict[str, Any], *, metadata: dict[str, Any]) -> None:
    if not settings.claude_orchestrator_cache_enabled:
        return
    entry = {
        "cache_schema": _CLAUDE_DECISION_CACHE_SCHEMA,
        "created_at": utc_now().isoformat(),
        "metadata": metadata,
        "decision": raw_decision,
    }
    try:
        payload = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        payload_bytes = len(payload.encode("utf-8"))
        if payload_bytes > _DECISION_CACHE_MAX_ENTRY_BYTES:
            return
        connection = _decision_cache_connect()
        try:
            with connection:
                connection.execute(
                    "INSERT INTO decisions(cache_key, payload, created_at, payload_bytes) VALUES(?, ?, ?, ?) "
                    "ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload, "
                    "created_at=excluded.created_at, payload_bytes=excluded.payload_bytes",
                    (cache_key, payload, entry["created_at"], payload_bytes),
                )
                rows = connection.execute(
                    "SELECT cache_key, payload_bytes FROM decisions "
                    "ORDER BY created_at DESC, cache_key DESC LIMIT ?",
                    (_DECISION_CACHE_MAX_ENTRIES,),
                ).fetchall()
                retained: list[str] = []
                total_bytes = 0
                for row in rows:
                    size = int(row["payload_bytes"])
                    if total_bytes + size > _DECISION_CACHE_MAX_BYTES:
                        continue
                    retained.append(str(row["cache_key"]))
                    total_bytes += size
                if retained:
                    placeholders = ",".join("?" for _ in retained)
                    connection.execute(f"DELETE FROM decisions WHERE cache_key NOT IN ({placeholders})", retained)
                else:
                    connection.execute("DELETE FROM decisions")
        finally:
            connection.close()
    except Exception:
        return


def _read_cache_store() -> dict[str, Any]:
    try:
        connection = _decision_cache_connect()
    except Exception:
        return {}
    try:
        rows = connection.execute(
            "SELECT cache_key, payload, payload_bytes FROM decisions "
            "ORDER BY created_at DESC, cache_key DESC LIMIT ?",
            (_DECISION_CACHE_MAX_ENTRIES,),
        )
        result: dict[str, Any] = {}
        total_bytes = 0
        for row in rows:
            size = int(row["payload_bytes"])
            if size > _DECISION_CACHE_MAX_ENTRY_BYTES or total_bytes + size > _DECISION_CACHE_MAX_BYTES:
                continue
            result[str(row["cache_key"])] = json.loads(row["payload"])
            total_bytes += size
        return result
    except Exception:
        return {}
    finally:
        connection.close()


def _decision_cache_connect() -> sqlite3.Connection:
    path = settings.claude_orchestrator_cache_path.with_name("claude_orchestrator_cache.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=2.0)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=2000")
        key = str(path.resolve())
        if key not in _DECISION_CACHE_DATABASES:
            with _DECISION_CACHE_SCHEMA_LOCK:
                if key not in _DECISION_CACHE_DATABASES:
                    connection.execute("PRAGMA journal_mode=WAL")
                    connection.execute(
                        """CREATE TABLE IF NOT EXISTS decisions (
                            cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL,
                            created_at TEXT NOT NULL, payload_bytes INTEGER NOT NULL
                        )"""
                    )
                    connection.execute(
                        "CREATE INDEX IF NOT EXISTS decisions_recent_idx ON decisions(created_at DESC)"
                    )
                    _DECISION_CACHE_DATABASES[key] = None
                    while len(_DECISION_CACHE_DATABASES) > _DECISION_CACHE_DATABASES_MAX:
                        _DECISION_CACHE_DATABASES.pop(next(iter(_DECISION_CACHE_DATABASES)))
        return connection
    except BaseException:
        connection.close()
        raise


def _cached_decision_payload(entry: Any) -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None
    decision = entry.get("decision")
    if isinstance(decision, dict):
        return decision
    if "mode" in entry or "selected_case_ids" in entry or "final_prompt" in entry or "prompt_directives" in entry:
        return entry
    return None


def _cache_metadata(
    *,
    request: CreateCreativeRunRequest,
    fallback_mode: str,
    candidate_cases: list[PromptCaseSummary],
) -> dict[str, Any]:
    normalized_prompt = _normalize_prompt_for_cache(request.user_prompt)
    tokens = sorted(_prompt_cache_tokens(normalized_prompt))
    output = request.output or {}
    output_signature = {
        key: output.get(key)
        for key in ("aspect_ratio", "size", "count", "quality", "provider_hint")
        if output.get(key) not in (None, "", "auto", "default")
    }
    prompt_transform_profile = _prompt_transform_profile(request, fallback_mode=fallback_mode)
    layout_fields = _poster_layout_cache_fields(request)
    return {
        "cache_schema": _decision_cache_schema(request),
        "normalized_user_prompt": normalized_prompt,
        "prompt_tokens": tokens,
        "mode": request.mode_hint or fallback_mode,
        "prompt_transform": {
            "transform_mode": prompt_transform_profile["transform_mode"],
            "fidelity_mode": prompt_transform_profile["fidelity_mode"],
        },
        "template_case_id": request.template_case_id or "",
        "output_signature": output_signature,
        "assets": _request_assets_for_cache(request),
        "candidate_case_ids": [item.case_id for item in (candidate_cases if layout_fields else candidate_cases[:4])],
        **layout_fields,
    }


def _request_assets_for_cache(request: CreateCreativeRunRequest) -> list[dict[str, Any]]:
    assets: list[dict[str, Any]] = []
    for item in request.assets or []:
        if isinstance(item, str):
            assets.append(_asset_cache_payload(item))
        elif hasattr(item, "model_dump"):
            payload = item.model_dump(mode="json")
            assets.append(_asset_cache_payload(
                str(payload.get("asset_id") or ""),
                role=payload.get("role"),
                constraint_strength=payload.get("constraint_strength"),
                reference_mode=payload.get("reference_mode"),
                notes=payload.get("notes"),
            ))
    if _local_typography_request(request.model_dump()):
        for asset in assets:
            if asset["asset_id"] == request.edit_source_asset_id:
                asset["edit_source"] = True
    return assets


def _asset_cache_payload(asset_id: str, *, role: str | None = None, constraint_strength: str | None = None, reference_mode: str | None = None, notes: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "asset_id": asset_id,
        "role": role,
        "constraint_strength": constraint_strength,
        "reference_mode": reference_mode,
        "notes": notes,
    }
    if not asset_id:
        return payload
    asset = get_uploaded_asset(asset_id)
    if not asset:
        return payload
    brief = asset.brief
    payload.update(
        {
            "status": asset.status,
            "updated_at": asset.updated_at.isoformat(),
            "size_bytes": asset.size_bytes,
            "mime_type": asset.mime_type,
            "asset_role": asset.role,
            "asset_constraint_strength": asset.constraint_strength,
            "brief_role": brief.role if brief else None,
            "brief_summary": (brief.visual_summary if brief else "")[:320],
            "provider_input_required": brief.provider_input_required if brief else None,
        }
    )
    return payload


def _semantic_cache_score(current: dict[str, Any], cached: dict[str, Any]) -> float:
    for key in ["cache_schema", "mode", "prompt_transform", "template_case_id", "output_signature", "assets"]:
        if current.get(key) != cached.get(key):
            return 0.0
    current_cases = [str(item) for item in current.get("candidate_case_ids", []) if str(item)]
    cached_cases = [str(item) for item in cached.get("candidate_case_ids", []) if str(item)]
    if current.get("poster_layout") != cached.get("poster_layout"):
        return 0.0
    if current.get("poster_layout") and current_cases != cached_cases:
        return 0.0
    if current_cases and cached_cases:
        overlap = len(set(current_cases[:3]) & set(cached_cases[:3]))
        required = min(2, len(current_cases[:3]), len(cached_cases[:3]))
        if overlap < required:
            return 0.0
    current_tokens = set(current.get("prompt_tokens", []))
    cached_tokens = set(cached.get("prompt_tokens", []))
    if not current_tokens or not cached_tokens:
        return 0.0
    intersection = len(current_tokens & cached_tokens)
    union = len(current_tokens | cached_tokens)
    return intersection / max(1, union)


def _normalize_prompt_for_cache(prompt: str) -> str:
    lowered = str(prompt or "").lower().strip()
    punctuation = "，。！？、；：,.!?;:()（）[]【】{}<>《》\"'`~@#$%^&*_+=|\\/—-"
    table = str.maketrans({char: " " for char in punctuation})
    return " ".join(lowered.translate(table).split())


def _prompt_cache_tokens(normalized_prompt: str) -> set[str]:
    tokens: set[str] = set()
    for raw in normalized_prompt.split():
        token = raw.strip()
        if not token:
            continue
        if any("\u4e00" <= char <= "\u9fff" for char in token):
            tokens.update(_cjk_ngrams(token))
        elif len(token) >= 3:
            tokens.add(token)
    return tokens


def _cjk_ngrams(text: str) -> set[str]:
    chars = [char for char in text if "\u4e00" <= char <= "\u9fff"]
    if len(chars) <= 1:
        return set(chars)
    grams = {"".join(chars[index : index + 2]) for index in range(len(chars) - 1)}
    if len(chars) >= 3:
        grams.update("".join(chars[index : index + 3]) for index in range(len(chars) - 2))
    return grams


def _record_invocation(decision: CreativeOrchestratorDecision) -> None:
    record = OrchestratorInvocationRecord(
        invocation_id=new_id("orc_call"),
        provider=decision.provider,
        status=decision.invocation_status,
        fallback_reason=decision.fallback_reason,
        latency_ms=decision.latency_ms,
        attempts=decision.attempts,
        cache_hit=decision.cache_hit,
        cache_key=decision.cache_key,
        workspace_id=decision.workspace_id,
        selected_case_ids=decision.selected_case_ids,
        created_at=decision.created_at,
    )
    _RECENT_INVOCATIONS.insert(0, record)
    del _RECENT_INVOCATIONS[_MAX_RECENT_INVOCATIONS:]


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _uses_file_tools() -> bool:
    configured = str(settings.claude_orchestrator_tools or "").strip().lower()
    return configured not in {"", "none", "false", "off", "0"}


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _truncate(text: str, limit: int) -> str:
    clean = str(text or "")
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def _bounded_float(value: Any, fallback: float) -> float:
    try:
        parsed = float(value)
    except Exception:
        return fallback
    return max(0.0, min(1.0, parsed))


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique
