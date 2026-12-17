"""Astra wire format for structured inference with optional prepared images."""
from __future__ import annotations

from typing import Any

from .thinking_models import GPT, thinking_request_model


def json_request(content: list[dict], *, base_url: str | None, max_tokens: int, instructions: str = "",
                 effort: str | None = None) -> dict[str, Any]:
    blocks = []
    for part in content:
        if part["type"] in ("text", "input_text"):
            blocks.append({"type": "input_text", "text": part["text"]})
        elif part["type"] == "image_url":
            blocks.append({"type": "input_image", "image_url": part["image_url"]["url"]})
        else:
            raise ValueError("unsupported thinking input")
    payload: dict[str, Any] = {
        "model": thinking_request_model(GPT, base_url), "store": False,
        "input": [{"role": "user", "content": blocks}],
        "max_output_tokens": max_tokens,
        "text": {"format": {"type": "json_object"}},
        "instructions": instructions or "Return a JSON object only.",
    }
    if effort:
        payload["reasoning"] = {"effort": effort}
    return payload


def _field(value: Any, name: str) -> Any:
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)


def _items(value: Any, name: str) -> list:
    parts = _field(value, name)
    return parts if isinstance(parts, list) else []


def has_refusal(data: Any) -> bool:
    """Apply the same terminal signals to SDK objects and gateway JSON."""
    refused = ("refusal", "content_filter")
    if _field(data, "status") in refused or _field(data, "refusal"):
        return True
    if _field(_field(data, "incomplete_details"), "reason") in refused:
        return True
    for item in _items(data, "output"):
        if _field(item, "type") == "refusal" or _field(item, "refusal"):
            return True
        for part in _items(item, "content"):
            if _field(part, "type") == "refusal" or _field(part, "refusal"):
                return True
    return False


def response_text(data: Any) -> str:
    """Only final output is usable, even when a partial answer parses as JSON."""
    if has_refusal(data):
        raise PermissionError("inference refused")
    # Some compatible gateways omit status on a synchronous success.
    if _field(data, "status") not in (None, "completed"):
        raise ValueError("incomplete Responses output")
    text = _field(data, "output_text")
    if isinstance(text, str) and text.strip():
        return text
    chunks = []
    for item in _items(data, "output"):
        for block in _items(item, "content"):
            text = _field(block, "text")
            if _field(block, "type") == "output_text" and isinstance(text, str):
                chunks.append(text)
    text = "".join(chunks)
    if not text.strip():
        raise ValueError("missing Responses output")
    return text
