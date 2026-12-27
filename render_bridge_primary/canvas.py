"""Canvas decisions for the Codex wire and its verified delivery, never API input."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PIL import Image

if TYPE_CHECKING:
    from .core import PrimaryRequest


CANVAS_ERRORS = {
    "bridge_canvas_mismatch": "The image did not match the requested aspect ratio. It was not published or retried.",
    "bridge_canvas_conversion_failed": "The image could not be delivered at the requested pixel size.",
}


def terminal_canvas_error(error: dict | None) -> str | None:
    """Identify a confirmed post-render failure without trusting provider prose."""
    if not error or error.get("error_code") != "bridge_terminal" or error.get("retryable") is not False:
        return None
    detail = error.get("detail")
    state = detail.get("state") if isinstance(detail, dict) else None
    return state if isinstance(state, str) and state in CANVAS_ERRORS else None


@dataclass(frozen=True)
class Canvas:
    width: int
    height: int
    exact: bool = False

    @classmethod
    def parse(cls, value, *, exact=False) -> Canvas | None:
        match = re.fullmatch(r"\s*([1-9]\d{0,4})\s*([xX×:：])\s*([1-9]\d{0,4})\s*", str(value or ""))
        if not match:
            return None
        w, sep, h = match.groups()
        width, height = int(w), int(h)
        if sep in ":：":
            # Use representative dimensions on the wire, never a 3 x 4 pixel canvas.
            divisor = math.gcd(width, height)
            width, height = width // divisor, height // divisor
            scale = 1024 if width == height else max(1, round(1536 / max(width, height)))
            return cls(width * scale, height * scale)
        return cls(width, height, bool(exact))

    @property
    def ratio(self):
        divisor = math.gcd(self.width, self.height)
        return f"{self.width // divisor}:{self.height // divisor}"

    def matches(self, width, height):
        # Rounding both ideal sides to integer pixels can move each edge by 0.5px.
        return 2 * abs(width * self.height - height * self.width) <= self.width + self.height

    def deliver(self, content: bytes, width: int, height: int) -> bytes:
        if not self.matches(width, height):
            raise ValueError("bridge_canvas_mismatch")
        if not self.exact or (width, height) == (self.width, self.height):
            return content
        if self.width * self.height > 40_000_000 or max(self.width, self.height) > 40_000:
            raise ValueError("bridge_canvas_conversion_failed")
        with Image.open(io.BytesIO(content)) as source:
            fmt = source.format
            if source.mode in ("1", "P"):
                source = source.convert("RGBA" if "transparency" in source.info else "RGB")
            resized = source.resize((self.width, self.height), Image.Resampling.LANCZOS)
            options = {"quality": 95, "subsampling": 0} if fmt == "JPEG" else {}
            if source.info.get("icc_profile"):
                options["icc_profile"] = source.info["icc_profile"]
            buf = io.BytesIO()
            resized.save(buf, format=fmt, **options)
            return buf.getvalue()


def bind_canvas(request: PrimaryRequest, canvas: Canvas | None) -> PrimaryRequest:
    if canvas is None:
        return request
    shape = ("square" if canvas.width == canvas.height else
             "portrait" if canvas.width < canvas.height else "landscape")
    # The Codex tool consumes aspect via text only. Width/height are Bridge
    # parameters, not additional imagegen arguments. Leave the API plan intact.
    directive = (f"Output canvas: {canvas.ratio} {shape}. Use this ratio for the entire image, "
                 "regardless of reference dimensions. Keep all content inside the frame without borders.")
    return replace(request, canvas=canvas, prompt=request.prompt + "\n\n" + directive,
                   parameters={**request.parameters, "width": canvas.width, "height": canvas.height})
