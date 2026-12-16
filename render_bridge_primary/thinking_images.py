"""In-memory, full-frame transport for visual inference. Never a render asset."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image, ImageOps, features

# Budget the base64 on the wire, including padding. Never truncate the input list.
MAX_IMAGE_BASE64 = 512 * 1024
MAX_BATCH_BASE64 = 2 * 1024 * 1024
MAX_EDGE = 2048
DEFAULT_VISION_SECONDS = 120.0


@dataclass(frozen=True, slots=True)
class ThinkingImage:
    mime: str
    encoded: str = field(repr=False)

    @property
    def data_url(self) -> str:
        return f"data:{self.mime};base64,{self.encoded}"


def _encode(image: Image.Image, limit: int) -> tuple[str, bytes]:
    # Prefer spatial resolution over a second resize for menus, labels and fine details.
    alpha = "A" in image.getbands() or "transparency" in image.info
    image = image.convert("RGBA" if alpha else "RGB")
    image.info.clear()
    fmt = "WEBP" if features.check("webp") else ("PNG" if alpha else "JPEG")
    for attempt in range(5):
        quality = 89 if attempt == 0 else 76
        output = BytesIO()
        image.save(output, format=fmt, quality=quality, method=3)
        size = output.tell()
        if size <= limit:
            return Image.MIME[fmt], output.getvalue()
        if attempt == 0 and fmt != "PNG":
            continue
        if attempt == 4:
            break
        # Estimate the next pixel area from measured bytes. Never crop or upscale.
        edge = max(1, int(max(image.size) * (limit / size) ** 0.5 * 0.90))
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    raise ValueError("thinking_image_budget_exceeded")


def prepare_image(content: bytes, *, count: int = 1) -> ThinkingImage:
    """Decode a verified binding locally. Fail closed without uploading a large original."""
    if count < 1 or not content:
        raise ValueError("thinking_image_unavailable")
    limit = min(MAX_IMAGE_BASE64, MAX_BATCH_BASE64 // count) // 4 * 3
    try:
        with Image.open(BytesIO(content)) as src:
            if Image.MAX_IMAGE_PIXELS and src.width * src.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("thinking_image_too_large")
            if (
                len(content) <= limit and max(src.size) <= MAX_EDGE
                and src.format in {"PNG", "JPEG", "WEBP"}
                and src.getexif().get(274, 1) == 1 and not getattr(src, "is_animated", False)
            ):
                src.load()
                mime = Image.MIME[src.format]
                payload = content
            else:
                src.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                mime, payload = _encode(ImageOps.exif_transpose(src), limit)
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("thinking_image_unreadable") from exc
    return ThinkingImage(mime, base64.b64encode(payload).decode("ascii"))
