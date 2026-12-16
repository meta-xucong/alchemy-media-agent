from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx

from render_bridge_primary.thinking_images import DEFAULT_VISION_SECONDS, ThinkingImage, prepare_image
from render_bridge_primary.thinking_models import retryable, thinking_candidates
from app.config import openai_sdk_client_kwargs, settings
from app.services.alchemy_lab_uploads import MAX_LAB_REFERENCE_ASSET_COUNT


LAB_LLM_PROVIDERS = {"anthropic", "openai", "kimi", "deepseek", "doubao"}
LAB_TEXT_LOGICAL_TIMEOUT_SECONDS = 210.0
LAB_CANDIDATE_TIMEOUT_SECONDS = 90.0


class LabLLMError(RuntimeError):
    def __init__(self, message: str, *, model_attempts: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.model_attempts = list(model_attempts or [])


class LabStructuredOutputError(LabLLMError):
    """A remote LAB text model returned content outside the JSON contract."""


async def plan_lab_json(
    *,
    system_prompt: str,
    user_payload: dict[str, Any],
    reasoning_effort: str = "low",
    max_tokens: int = 1200,
    temperature: float = 0.2,
    timeout_seconds: float = DEFAULT_VISION_SECONDS / 2,
    image_paths: list[Path] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not settings.lab_llm_enabled:
        raise LabLLMError("Lab LLM planning is disabled")
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise LabLLMError("Unified text LLM gateway key and base URL must both be configured")
    if image_paths and not settings.lab_vision_enabled:
        raise LabLLMError("Lab vision is disabled")
    if image_paths and len(image_paths) > MAX_LAB_REFERENCE_ASSET_COUNT:
        raise LabLLMError("Lab vision reference limit exceeded")
    errors: dict[str, str] = {}
    model_attempts: list[dict[str, Any]] = []
    # Preserve the two-window Lab API. All three models share the resulting
    # deadline, including local image preparation and any network transfer.
    request_deadline = time.monotonic() + (
        min(LAB_TEXT_LOGICAL_TIMEOUT_SECONDS, max(1.0, timeout_seconds * 2.0))
        if image_paths
        else LAB_TEXT_LOGICAL_TIMEOUT_SECONDS
    )
    images: tuple[ThinkingImage, ...] = ()
    if image_paths:
        try:
            async with asyncio.timeout(request_deadline - time.monotonic()):
                images = await asyncio.to_thread(_prepare_images, image_paths)
        except (ValueError, OSError, TimeoutError) as exc:
            raise LabLLMError("Lab vision input preparation failed") from exc
    candidates = _planner_candidates(image_paths=bool(images))
    for index, candidate in enumerate(candidates):
        provider = candidate["provider"]
        model = candidate["model"]
        remaining = request_deadline - time.monotonic()
        if remaining <= 0:
            break
        candidate_timeout = _lab_candidate_timeout_seconds(remaining, len(candidates) - index)
        started = time.perf_counter()
        try:
            attempt_deadline = time.monotonic() + candidate_timeout
            async with asyncio.timeout(candidate_timeout):
                result = await _ask_provider_for_json(
                    provider=provider,
                    model=model,
                    system_prompt=system_prompt,
                    user_payload=user_payload,
                    reasoning_effort=reasoning_effort,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    timeout_seconds=candidate_timeout,
                    images=images,
                )
            if time.monotonic() >= min(attempt_deadline, request_deadline):
                raise TimeoutError("Lab planning deadline reached")
            model_attempts.append({
                "model": model,
                "outcome": "accepted",
                "elapsed_ms": _elapsed_milliseconds(started),
            })
            return result, {
                "llm_provider": f"lab_{provider}",
                "llm_model": model,
                "primary_model": candidates[0]["model"],
                "selected_model": model,
                "selected_provider": provider,
                "fallback_used": index > 0 and bool(errors),
                "model_attempts": model_attempts,
                "vision_used": bool(image_paths),
                **errors,
            }
        except Exception as exc:
            model_attempts.append({
                "model": model,
                "outcome": "failed",
                "failure_class": _safe_failure_class(exc),
                "elapsed_ms": _elapsed_milliseconds(started),
            })
            errors["selected_llm_error" if index == 0 else f"fallback_llm_error_{index}"] = type(exc).__name__
            if not _is_failover_eligible(exc):
                break
    detail = "; ".join(f"{key}={value}" for key, value in errors.items())
    raise LabLLMError(
        f"No configured Lab LLM planner could return JSON{': ' + detail if detail else ''}",
        model_attempts=model_attempts,
    )


async def describe_lab_images(
    *,
    system_prompt: str,
    user_payload: dict[str, Any],
    image_paths: list[Path],
    timeout_seconds: float = 60.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not settings.lab_vision_enabled or not image_paths:
        raise LabLLMError("Lab vision planning is disabled or no images were supplied")
    return await plan_lab_json(
        system_prompt=system_prompt,
        user_payload=user_payload,
        reasoning_effort="low",
        max_tokens=1000,
        temperature=0.1,
        timeout_seconds=timeout_seconds,
        image_paths=image_paths,
    )


def lab_llm_status() -> dict[str, Any]:
    text_provider, text_model = thinking_candidates(settings.default_llm_model, settings.llm_gateway_base_url)[0]
    return {
        "enabled": bool(settings.lab_llm_enabled),
        "provider": text_provider,
        "model": text_model,
        "configured": bool(settings.llm_gateway_api_key and settings.llm_gateway_base_url),
        "vision_enabled": bool(settings.lab_vision_enabled),
        "vision_provider": text_provider,
        "vision_model": text_model,
        "vision_configured": bool(settings.llm_gateway_api_key and settings.llm_gateway_base_url),
    }


def _planner_candidates(*, image_paths: bool) -> list[dict[str, str]]:
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        return []
    return [
        {"provider": protocol, "model": model}
        for protocol, model in thinking_candidates(settings.default_llm_model, settings.llm_gateway_base_url)
    ]


def _lab_candidate_timeout_seconds(remaining_seconds: float, remaining_candidates: int) -> float:
    """Bound each LAB attempt by wall clock and leave room for later candidates."""

    share = max(0.0, remaining_seconds) / max(1, remaining_candidates)
    return min(LAB_CANDIDATE_TIMEOUT_SECONDS, share)


def _elapsed_milliseconds(started: float) -> int:
    return max(0, min(3_600_000, int((time.perf_counter() - started) * 1000)))


def _safe_failure_class(exc: BaseException) -> str:
    if isinstance(exc, LabStructuredOutputError):
        return "invalid_structured_response"
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout"
    if _is_failover_eligible(exc):
        return "retryable_upstream"
    return "provider_error"


async def _ask_provider_for_json(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_payload: dict[str, Any],
    reasoning_effort: str,
    max_tokens: int,
    temperature: float,
    timeout_seconds: float,
    images: tuple[ThinkingImage, ...],
) -> dict[str, Any]:
    if provider not in {"openai", "anthropic"}:
        raise LabLLMError("The selected LAB text model has no supported gateway protocol route")
    if provider == "openai":
        return await _ask_openai_json(
            system_prompt=system_prompt,
            user_payload=user_payload,
            model=model,
            reasoning_effort=reasoning_effort,
            temperature=temperature,
            timeout_seconds=timeout_seconds,
            images=images,
            provider=provider,
        )
    return await _ask_anthropic_compatible_json(
        provider=provider,
        system_prompt=system_prompt,
        user_payload=user_payload,
        model=model,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        temperature=temperature,
        timeout_seconds=timeout_seconds,
        images=images,
    )


async def _ask_openai_json(
    *,
    system_prompt: str,
    user_payload: dict[str, Any],
    model: str,
    reasoning_effort: str,
    temperature: float,
    timeout_seconds: float,
    images: tuple[ThinkingImage, ...],
    provider: str = "openai",
) -> dict[str, Any]:
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise LabLLMError("Unified text LLM gateway key and base URL must both be configured")
    try:
        from openai import AsyncOpenAI
    except ModuleNotFoundError as exc:
        raise LabLLMError("openai package is not installed") from exc
    token = settings.llm_gateway_api_key
    if not token:
        raise LabLLMError("Lab OpenAI API key is not configured")
    client = AsyncOpenAI(
        **openai_sdk_client_kwargs(
            api_key=token,
            base_url=settings.llm_gateway_base_url,
            timeout=httpx.Timeout(timeout_seconds, connect=min(8.0, timeout_seconds)),
            max_retries=0,
        )
    )
    if _is_kimi_k3(model):
        content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(user_payload, ensure_ascii=False)}]
        for image in images:
            content.append({"type": "image_url", "image_url": {"url": image.data_url}})
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            response_format={"type": "json_object"},
            reasoning_effort=_kimi_reasoning_effort(reasoning_effort),
        )
        return _loads_json_object(_chat_completion_text(response))

    content = [{"type": "input_text", "text": json.dumps(user_payload, ensure_ascii=False)}]
    for image in images:
        content.append({"type": "input_image", "image_url": image.data_url})
    response_kwargs: dict[str, Any] = {}
    if not _is_gpt_6_1_sol(model):
        response_kwargs["temperature"] = temperature
    response = await client.responses.create(
        model=model,
        input=[{"role": "system", "content": system_prompt}, {"role": "user", "content": content}],
        reasoning={"effort": reasoning_effort},
        text={"format": {"type": "json_object"}},
        store=False,
        **response_kwargs,
    )
    return _loads_json_object(_response_text(response))


async def _ask_anthropic_compatible_json(
    *,
    provider: str,
    system_prompt: str,
    user_payload: dict[str, Any],
    model: str,
    max_tokens: int,
    reasoning_effort: str,
    temperature: float,
    timeout_seconds: float,
    images: tuple[ThinkingImage, ...],
) -> dict[str, Any]:
    if not settings.llm_gateway_api_key or not settings.llm_gateway_base_url:
        raise LabLLMError("Unified text LLM gateway key and base URL must both be configured")
    token = settings.llm_gateway_api_key
    if not token:
        raise LabLLMError(f"Lab {provider} token is not configured")
    content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(user_payload, ensure_ascii=False)}]
    for image in images:
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image.mime,
                    "data": image.encoded,
                },
            }
        )
    payload = {
        "model": model,
        "max_tokens": _anthropic_max_tokens(provider, model, max_tokens),
        "system": system_prompt,
        "messages": [{"role": "user", "content": content}],
    }
    if _is_claude_sonnet_55(model) and reasoning_effort in {"low", "medium", "high", "xhigh", "max"}:
        payload["output_config"] = {"effort": reasoning_effort}
    elif "claude" not in model.lower():
        payload["temperature"] = temperature
    headers = {
        "content-type": "application/json",
        "anthropic-version": "2023-06-01",
        "authorization": f"Bearer {token}",
        "x-api-key": token,
    }
    base_url = settings.llm_gateway_base_url
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds, connect=min(8.0, timeout_seconds))) as client:
        response = await client.post(_anthropic_messages_url(base_url), headers=headers, json=payload)
        response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise LabStructuredOutputError("Invalid thinking model response") from exc
    return _loads_json_object(_anthropic_response_text(payload))


def _is_claude_sonnet_55(model: str) -> bool:
    return str(model or "").strip().lower().startswith("claude-sonnet-5-5")


def _is_kimi_k3(model: str) -> bool:
    return str(model or "").strip().lower().startswith("kimi-k3")


def _is_gpt_6_1_sol(model: str) -> bool:
    return str(model or "").strip().lower().startswith("gpt-6.1-sol")


def _kimi_reasoning_effort(configured_effort: str | None) -> str:
    normalized = str(configured_effort or "").strip().lower()
    return {
        "low": "low",
        "medium": "high",
        "high": "high",
        "xhigh": "max",
        "max": "max",
    }.get(normalized, "low")


def _anthropic_messages_url(base_url: str | None) -> str:
    base = (base_url or "https://api.anthropic.com").rstrip("/")
    if base.endswith("/v1/messages"):
        return base
    if base.endswith("/v1"):
        return f"{base}/messages"
    return f"{base}/v1/messages"


def _is_failover_eligible(exc: BaseException) -> bool:
    return retryable(exc, invalid_output=(LabStructuredOutputError,))


def _anthropic_max_tokens(provider: str, model: str, requested: int) -> int:
    if provider == "deepseek" or "deepseek" in (model or "").lower():
        return max(int(requested or 0), 768)
    return requested


def _response_text(response: Any) -> str:
    incomplete = getattr(response, "incomplete_details", None)
    incomplete_reason = getattr(incomplete, "reason", None)
    if str(incomplete_reason or "").lower() in {"content_filter", "refusal"}:
        raise PermissionError("OpenAI-compatible LAB model refused or filtered the request; fallback is not permitted")
    output_text = getattr(response, "output_text", None)
    chunks: list[str] = []
    for item in getattr(response, "output", []) or []:
        if str(getattr(item, "type", "")).lower() == "refusal":
            raise PermissionError("OpenAI-compatible LAB model refused the request; fallback is not permitted")
        for content in getattr(item, "content", []) or []:
            content_type = str(getattr(content, "type", "")).lower()
            if content_type == "refusal" or getattr(content, "refusal", None):
                raise PermissionError("OpenAI-compatible LAB model refused the request; fallback is not permitted")
            text = getattr(content, "text", None)
            if text:
                chunks.append(text)
    if output_text and str(getattr(response, "status", "")).lower() != "incomplete":
        return output_text
    if chunks:
        return "".join(chunks)
    raise LabStructuredOutputError("Lab LLM response did not include text")


def _chat_completion_text(response: Any) -> str:
    choices = getattr(response, "choices", None) or []
    choice = choices[0] if choices else None
    message = getattr(choice, "message", None)
    refusal = getattr(message, "refusal", None)
    if refusal or str(getattr(choice, "finish_reason", "") or "").lower() == "content_filter":
        raise PermissionError("Kimi refused or filtered the request; fallback is not permitted")
    content = getattr(message, "content", None)
    if isinstance(content, str) and content.strip():
        return content
    if isinstance(content, list):
        text = "".join(str(getattr(item, "text", "") or "") for item in content)
        if text.strip():
            return text
    raise LabStructuredOutputError("Kimi response did not include text")


def _anthropic_response_text(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        raise LabStructuredOutputError("Expected an object from the thinking model")
    if str(payload.get("stop_reason") or "").lower() == "refusal":
        raise PermissionError("Claude refused the request; fallback is not permitted")
    content = payload.get("content") or []
    chunks: list[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "refusal":
            raise PermissionError("Claude refused the request")
        if isinstance(item, dict) and item.get("text"):
            chunks.append(str(item["text"]))
    if chunks:
        return "".join(chunks)
    if payload.get("completion"):
        return str(payload["completion"])
    raise LabStructuredOutputError("Lab LLM response did not include text")


def _loads_json_object(value: str) -> dict[str, Any]:
    text = str(value or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as first_error:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end < start:
            raise LabStructuredOutputError("Lab LLM response was not valid JSON") from first_error
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LabStructuredOutputError("Lab LLM response was not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise LabStructuredOutputError("Lab LLM response was not a JSON object")
    return parsed


def _prepare_images(paths: list[Path]) -> tuple[ThinkingImage, ...]:
    return tuple(prepare_image(path.read_bytes(), count=len(paths)) for path in paths)
