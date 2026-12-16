"""Bounded V3 inference for verified references, never image generation."""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable, TypeVar

import httpx

from render_bridge_primary.thinking_models import GPT, retryable, thinking_candidates

T = TypeVar("T")
logger = logging.getLogger(__name__)


class InvalidVisualReply(ValueError):
    pass


def _content_for(protocol: str, content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    blocks = []
    for part in content:
        if part["type"] in {"text", "input_text"}:
            blocks.append({"type": "text", "text": part["text"]})
            continue
        url = part["image_url"]
        if isinstance(url, dict):
            url = url["url"]
        if not url.startswith("data:image/") or ";base64," not in url:
            raise ValueError("verified image data required")
        if protocol == "anthropic":
            mime, data = url[5:].split(";base64,", 1)
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}})
        else:
            blocks.append({"type": "image_url", "image_url": {"url": url}})
    return blocks


def _request_once(*, api_key: str, base_url: str, protocol: str, model: str, timeout: float,
                  content: list[dict[str, Any]], max_tokens: int, schema: dict[str, Any] | None) -> str:
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/v1"):
        endpoint += "/v1"
    headers = {"authorization": "Bearer " + api_key}
    body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": _content_for(protocol, content)}]}
    if protocol == "anthropic":
        endpoint += "/messages"
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        body["max_tokens"] = max_tokens
        if schema:
            body["system"] = "Return only a JSON object conforming to this schema: " + json.dumps(schema, ensure_ascii=False)
    else:
        endpoint += "/chat/completions"
        body["max_completion_tokens" if model == GPT else "max_tokens"] = max_tokens
        body["response_format"] = {"type": "json_object"}
        if schema:
            body["messages"].insert(0, {"role": "system", "content":
                "Return only a JSON object conforming to this schema: " + json.dumps(schema, ensure_ascii=False)})
    with httpx.Client(timeout=timeout) as client:
        response = client.post(endpoint, json=body, headers=headers)
        response.raise_for_status()
    try:
        data = response.json()
        if protocol == "anthropic":
            if data.get("stop_reason") == "refusal" or any(p.get("type") == "refusal" for p in data["content"]):
                raise PermissionError("visual inference refused")
            return "".join(p["text"] for p in data["content"] if p.get("type") == "text")
        choice = data["choices"][0]
        if choice.get("finish_reason") == "content_filter" or choice["message"].get("refusal"):
            raise PermissionError("visual inference refused")
        return str(choice["message"]["content"] or "")
    except (KeyError, IndexError, AttributeError, ValueError, TypeError) as exc:
        raise InvalidVisualReply("unusable visual reply") from exc


def visual_json(*, api_key: str, base_url: str, model: str, timeout_seconds: float,
                content: list[dict[str, Any]], max_tokens: int, parse: Callable[[str], T],
                schema: dict[str, Any] | None = None) -> T:
    """Reserve time for every remaining slot. Validate before accepting a slot."""
    candidates = thinking_candidates(model, base_url)
    deadline = time.monotonic() + timeout_seconds
    for index, (protocol, name) in enumerate(candidates):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("visual inference deadline reached")
        started = time.monotonic()
        try:
            raw = _request_once(api_key=api_key, base_url=base_url, protocol=protocol, model=name,
                                timeout=remaining / (len(candidates) - index), content=content,
                                max_tokens=max_tokens, schema=schema)
            try:
                result = parse(raw)
                if result is None:
                    raise ValueError("missing decision")
            except ValueError as exc:
                raise InvalidVisualReply("invalid visual decision") from exc
        except Exception as exc:
            logger.warning("V3 visual inference model=%s outcome=failed error=%s elapsed_ms=%d",
                           name, type(exc).__name__, (time.monotonic() - started) * 1000)
            if index == len(candidates) - 1 or not retryable(exc, invalid_output=(InvalidVisualReply,)):
                raise
            continue
        logger.info("V3 visual inference model=%s outcome=accepted elapsed_ms=%d",
                    name, (time.monotonic() - started) * 1000)
        return result
    raise TimeoutError("visual inference unavailable")
