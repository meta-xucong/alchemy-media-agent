"""Pure model routing rules shared by the V3 Brain and visual review."""

from __future__ import annotations

import os
from render_bridge_primary.thinking_models import (
    GPT,
    KIMI as V3_FINAL_FALLBACK_MODEL,
    STRUCTURED_CLAUDE as AISELF_WOKEY_CLAUDE_MODEL,
    claude_model as resolve_claude_model,
    is_aiself_gateway,
    thinking_candidates,
)


def model_protocol(model: str | None) -> str | None:
    normalized = str(model or "").strip().lower()
    if normalized.startswith("claude-"):
        return "anthropic"
    if normalized.startswith(("gpt-", "o1", "o3", "o4", "deepseek-", "kimi-", "doubao-")):
        return "openai"
    return None


def build_v3_model_candidates(
    primary_model: str | None,
    backup_model: str | None,
) -> tuple[tuple[str, str], ...]:
    """Keep the old call signature without honoring legacy queue overrides."""
    return thinking_candidates(primary_model, v3_gateway_credentials()[1], backup_model or os.getenv("V3_LLM_BRAIN_BACKUP_MODEL"))


def v3_gateway_credentials() -> tuple[str | None, str | None]:
    """Read and normalize the only supported V3 model gateway credentials."""

    raw_key = os.getenv("LLM_GATEWAY_API_KEY")
    api_key = str(raw_key).strip().lstrip("\ufeff").strip() if raw_key is not None else ""
    raw_base_url = os.getenv("LLM_GATEWAY_BASE_URL")
    base_url = str(raw_base_url).strip() if raw_base_url is not None else ""
    return api_key or None, base_url or None


def v3_vision_gateway() -> tuple[str | None, str | None, str]:
    key, base_url = v3_gateway_credentials()
    return key, base_url, GPT
