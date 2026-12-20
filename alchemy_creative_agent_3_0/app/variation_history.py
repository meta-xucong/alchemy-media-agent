"""Retained General output elements; this module does not choose a new shot."""

import re
import unicodedata
from collections.abc import Mapping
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


def validate_variation_elements(
    rows: list, history: Mapping, *, required_axes: list[set[str]],
    fixed_shots: list[VariationElement | None] | None = None,
    fixed_set: bool = False,
) -> None:
    """Check one value per assigned dimension, against prior images and this batch."""
    used = {axis: set(values) for axis, values in (history.get("used") or {}).items()}
    if len(rows) != len(required_axes):
        raise ValueError("invalid output count")
    for index, (item, required) in enumerate(zip(rows, required_axes, strict=True)):
        fixed = fixed_shots[index] if fixed_shots else None
        raw = item.get("retained_variation_elements") if isinstance(item, dict) else None
        if raw == [] and fixed_set:
            continue
        if not isinstance(raw, list) or not 1 <= len(raw) <= 8:
            raise ValueError("missing per-image variation elements")
        axes = set()
        matched_fixed = fixed is None
        for row in raw:
            element = VariationElement.model_validate(row)
            axis, value = element.axis, element_key(element.value)
            if not value or axis in axes:
                raise ValueError("invalid or repeated variation element axis")
            if fixed and axis == fixed.axis:
                matched_fixed = value == fixed.value
            if value in used.setdefault(axis, set()):
                raise ValueError(f"reused variation element: {axis}={value}")
            used[axis].add(value)
            axes.add(axis)
        if not matched_fixed:
            raise ValueError("variation receipt does not match the known shot in the renderer prompt")
        if required:
            # The original contract authorizes several possible axes. A protected
            # user choice may hold one steady; do not invent a change to fill it.
            allowed = required | ({"camera_angle"} if "viewpoint" in required else set())
            if not required.intersection(axes):
                raise ValueError("missing assigned variation element axis")
            if axes - allowed:
                raise ValueError("unassigned variation element axis")
            physical = required & {"viewpoint", "pose", "gesture", "context"}
            if history.get("delivered_shots") and physical and not axes.intersection(physical):
                raise ValueError("continuation needs an unlocked shot change beyond framing")
