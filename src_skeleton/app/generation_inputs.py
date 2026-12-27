"""Validate explicit choices at HTTP admission, before project or billing writes."""
from __future__ import annotations

from fastapi import HTTPException
from pydantic_core import PydanticCustomError


def image_count(value):
    """Field constraints supply each product's upper bound. Old clients send digits."""
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit() and len(value.strip()) <= 10:
        value = int(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if type(value) is not int:
        raise PydanticCustomError("int_type", "Expected an integer image count.")
    return value


def check_v3_request(payload):
    """Compare the planning and rendering requests without changing stored request hashes."""
    def reject(path, code):
        raise HTTPException(422, detail=[{"loc": ["body", *path], "type": code}])

    explicit = {}
    sources = [((), payload)]
    if payload.get("auto_generate") is not None:
        sources.append((("auto_generate",), payload["auto_generate"]))
    for prefix, source in sources:
        if not isinstance(source, dict):
            reject(prefix, "dict_type")
        metadata = source.get("metadata", {})
        if not isinstance(metadata, dict):
            reject((*prefix, "metadata"), "dict_type")
        # Old rendering payloads (including stored idempotent submissions)
        # carry count directly. Compare aliases without re-serializing them.
        if "count" in metadata or "count" in source and not prefix:
            reject((*prefix, "metadata", "count") if "count" in metadata else ("count",), "v3_option_location")
        for field in ("requested_image_count", "requested_image_size", "aspect_ratio"):
            if field in source:
                reject((*prefix, field), "v3_option_location")
        for name, path, record, field in (
            ("requested_image_count", (*prefix, "count"), source, "count"),
            ("requested_image_count", (*prefix, "metadata", "requested_image_count"), metadata, "requested_image_count"),
            ("requested_image_size", (*prefix, "metadata", "requested_image_size"), metadata, "requested_image_size"),
        ):
            if field not in record:
                continue
            value = record[field]
            if name == "requested_image_count":
                try:
                    value = image_count(value)
                except ValueError:
                    reject(path, "int_type")
                if value < 1:
                    reject(path, "positive_count")
            else:
                if value is None or value == "":
                    continue
                if not isinstance(value, str):
                    reject(path, "string_type")
                value = value.lower().replace("×", "x").replace(" by ", "x").replace(" ", "")
            if name in explicit and explicit[name] != value:
                reject(path, "v3_option_conflict")
            explicit[name] = value
