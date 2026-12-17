"""The configured V2 model queue, shared by planning and visual review."""
from __future__ import annotations

from render_bridge_primary.thinking_models import (
    STRUCTURED_CLAUDE as AISELF_WOKEY_CLAUDE_MODEL,
    claude_model,
    thinking_candidates,
)


def resolve_claude_model(config, model: str) -> str:
    return claude_model(model, getattr(config, "llm_gateway_base_url", None))


def configured_fallback_models(config, *, exclude_model: str | None = None) -> list[str]:
    # Old settings (including a one-candidate cap) cannot truncate this queue.
    route = thinking_candidates(getattr(config, "claude_orchestrator_model", None),
                                getattr(config, "llm_gateway_base_url", None))
    # The Claude adapter handles compression and continuation within slot 2.
    start = 2 if (exclude_model or "").lower().startswith("claude-") else 1
    return [model for _, model in route[start:]]


def visual_review_models(config) -> list[str]:
    primary = str(getattr(config, "claude_orchestrator_multimodal_model", None) or "").strip()
    if not primary.lower().startswith("claude-"):
        primary = getattr(config, "claude_orchestrator_model", None)
    return [model for _, model in thinking_candidates(primary, getattr(config, "llm_gateway_base_url", None))]
