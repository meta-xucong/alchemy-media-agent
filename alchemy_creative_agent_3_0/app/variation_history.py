"""Retained General output elements; this module does not choose a new shot."""

import re
import unicodedata
from collections.abc import Callable, Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


VariationElementAxis = Literal[
    "viewpoint", "camera_angle", "context", "pose", "gesture", "framing",
    "scale", "presentation", "layout", "expression", "attention",
    "detail", "material", "styling", "mood", "palette", "depth", "placement",
    "concept", "composition",
]


class VariationElement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    axis: VariationElementAxis
    value: str = Field(min_length=1, max_length=80)


def axis_for(value: str) -> str:
    return "layout" if value.startswith("format_") else value


def element_key(value: str) -> str:
    return "_".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def fixed_shot_element(known_shot: str | None) -> VariationElement | None:
    if not known_shot:
        return None
    return VariationElement(
        axis="pose" if known_shot in {"quarter_turn", "changed_support", "changed_contact"} else "viewpoint",
        value=known_shot,
    )


def retained_elements_from_output(metadata: Mapping, *, known_shot: str | None) -> list[VariationElement]:
    rows = metadata.get("retained_variation_elements")
    if isinstance(rows, list) and rows:
        try:
            return [VariationElement.model_validate(row) for row in rows]
        except ValueError:
            pass
    legacy = fixed_shot_element(known_shot)
    return [legacy] if legacy else []


class _InvalidAnnotation(ValueError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def _variation_keys(
    raw: object, required: set[str], fixed: VariationElement | None,
    used: Mapping[str, set[str]], continuing: bool,
) -> dict[str, str]:
    """Stage all axes for one image; an invalid annotation reserves nothing."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= 8:
        raise _InvalidAnnotation("missing" if raw is None else "invalid", "missing per-image variation elements")
    keys: dict[str, str] = {}
    for row in raw:
        element = VariationElement.model_validate(row)
        axis, value = element.axis, element_key(element.value)
        if not value or axis in keys:
            raise _InvalidAnnotation("duplicate" if value else "empty", "invalid or repeated variation element axis")
        if value in used.get(axis, ()):
            raise _InvalidAnnotation("duplicate", f"reused variation element: {axis}={value}")
        keys[axis] = value
    if fixed and keys.get(fixed.axis) != fixed.value:
        raise _InvalidAnnotation("mismatch", "variation receipt does not match the known shot in the renderer prompt")
    if required:
        # Protected choices may hold one axis steady. Never invent a change to fill it.
        allowed = required | ({"camera_angle"} if "viewpoint" in required else set())
        if not required.intersection(keys):
            raise _InvalidAnnotation("incomplete", "missing assigned variation element axis")
        if keys.keys() - allowed:
            raise _InvalidAnnotation("mismatch", "unassigned variation element axis")
        physical = required & {"viewpoint", "pose", "gesture", "context"}
        if continuing and physical and not physical.intersection(keys):
            raise _InvalidAnnotation("incomplete", "continuation needs an unlocked shot change beyond framing")
    return keys


def validate_variation_elements(
    rows: list, history: Mapping, *, required_axes: list[set[str]],
    fixed_shots: list[VariationElement | None] | None = None,
    fixed_set: bool = False,
    on_invalid: Callable[[int, str], None] | None = None,
) -> None:
    """Check retained labels strictly, or report invalid rows to a non-blocking consumer."""
    prior = history.get("used")
    used = {
        axis: {v for v in values if isinstance(v, str)}
        for axis, values in (prior.items() if isinstance(prior, Mapping) else ())
        if isinstance(values, (list, tuple, set, frozenset))
    }
    if len(rows) != len(required_axes):
        raise ValueError("invalid output count")
    for index, (item, required) in enumerate(zip(rows, required_axes, strict=True)):
        fixed = fixed_shots[index] if fixed_shots else None
        raw = item.get("retained_variation_elements") if isinstance(item, dict) else None
        if raw == [] and fixed_set:
            continue
        try:
            keys = _variation_keys(raw, required, fixed, used, bool(history.get("delivered_shots")))
        except ValueError as exc:
            if on_invalid is None:
                raise
            on_invalid(index + 1, exc.reason if isinstance(exc, _InvalidAnnotation) else "invalid")
            continue
        for axis, value in keys.items():
            used.setdefault(axis, set()).add(value)
