"""Bounded V3 inference for verified references, never image generation."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import json
import logging
import time
from typing import Any, Callable, TypeVar

import httpx

from render_bridge_primary.thinking_images import prepare_image
from render_bridge_primary.thinking_responses import json_request, response_text
from render_bridge_primary.thinking_models import GPT, retryable, thinking_candidates

T = TypeVar("T")
logger = logging.getLogger(__name__)


class InvalidVisualReply(ValueError):
    pass


def _prepare_content(parts: list[dict[str, Any]], deadline: float) -> list[dict[str, Any]]:
    count = sum(part["type"] == "image_bytes" for part in parts)
    prepared = []
    for part in parts:
        if time.monotonic() >= deadline:
            raise TimeoutError("visual preparation deadline reached")
        if part["type"] in {"text", "input_text"}:
            prepared.append(part)
        elif part["type"] == "image_bytes":
            image = prepare_image(part["content"], count=count)
            prepared.append({"type": "image_url", "image_url": {"url": image.data_url}})
        else:
            raise ValueError("verified image bytes required")
    return prepared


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
    deadline = time.monotonic() + timeout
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
    elif model == GPT:
        endpoint += "/responses"
        instructions = "Return only a JSON object conforming to this schema: " + json.dumps(schema, ensure_ascii=False) if schema else ""
        body = json_request(body["messages"][0]["content"], base_url=base_url,
                            max_tokens=max_tokens, instructions=instructions)
    else:
        endpoint += "/chat/completions"
        body["max_tokens"] = max_tokens
        body["response_format"] = {"type": "json_object"}
        if schema:
            body["messages"].insert(0, {"role": "system", "content":
                "Return only a JSON object conforming to this schema: " + json.dumps(schema, ensure_ascii=False)})

    async def send() -> httpx.Response:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("visual request deadline reached")
        async with asyncio.timeout(remaining):
            async with httpx.AsyncClient(timeout=httpx.Timeout(remaining, connect=min(8.0, remaining))) as client:
                if time.monotonic() >= deadline:
                    raise TimeoutError("visual request deadline reached")
                response = await client.post(endpoint, json=body, headers=headers)
                response.raise_for_status()
                return response

    # This adapter is synchronous even when called by an async host. Join the
    # cancelled exchange before allowing another model to use the same input.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        response = asyncio.run(send())
    else:
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = executor.submit(copy_context().run, asyncio.run, send()).result()
    try:
        data = response.json()
        if protocol == "anthropic":
            if data.get("stop_reason") == "refusal" or any(p.get("type") == "refusal" for p in data["content"]):
                raise PermissionError("visual inference refused")
            return "".join(p["text"] for p in data["content"] if p.get("type") == "text")
        if model == GPT:
            return response_text(data)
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
    preparation_started = time.monotonic()
    deadline = preparation_started + timeout_seconds
    candidates = thinking_candidates(model, base_url)
    content = _prepare_content(content, deadline)
    sizes = [len(part["image_url"]["url"]) for part in content if part["type"] == "image_url"]
    logger.info("V3 visual preparation images=%d data_url_bytes=%d elapsed_ms=%d total_budget_ms=%d",
                len(sizes), sum(sizes), (time.monotonic() - preparation_started) * 1000, timeout_seconds * 1000)
    for index, (protocol, name) in enumerate(candidates):
        started = time.monotonic()
        remaining = deadline - started
        if remaining <= 0:
            raise TimeoutError("visual inference deadline reached")
        allowance = remaining / (len(candidates) - index)
        try:
            raw = _request_once(api_key=api_key, base_url=base_url, protocol=protocol, model=name,
                                timeout=allowance, content=content,
                                max_tokens=max_tokens, schema=schema)
            try:
                result = parse(raw)
                if result is None:
                    raise ValueError("missing decision")
            except ValueError as exc:
                raise InvalidVisualReply("invalid visual decision") from exc
            if time.monotonic() >= started + allowance:
                raise TimeoutError("visual inference attempt exceeded its budget")
        except Exception as exc:
            logger.warning("V3 visual inference model=%s outcome=failed error=%s status=%s elapsed_ms=%d budget_ms=%d",
                           name, type(exc).__name__, getattr(getattr(exc, "response", None), "status_code", None),
                           (time.monotonic() - started) * 1000, allowance * 1000)
            if index == len(candidates) - 1 or not retryable(exc, invalid_output=(InvalidVisualReply,)):
                raise
            continue
        logger.info("V3 visual inference model=%s outcome=accepted elapsed_ms=%d",
                    name, (time.monotonic() - started) * 1000)
        return result
    raise TimeoutError("visual inference unavailable")
