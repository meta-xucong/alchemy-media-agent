"""Verify authenticated image downloads without re-encoding the original."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

from anyio import CapacityLimiter, to_thread
from fastapi import HTTPException, Request, Response
from PIL import Image

# Bound concurrent pixel buffers independently of the shared web thread pool.
_decode_slots = CapacityLimiter(2)


def verification_requested(request: Request) -> bool:
    return bool(getattr(request.state, "alchemy_api_key_id", None)) or (
        request.headers.get("x-alchemy-verify-original") == "1"
    )


def invalid_original() -> HTTPException:
    return HTTPException(status_code=502, detail={"code": "original_image_invalid"})


def _inspect(source: Path | bytes) -> tuple[bytes, str, str]:
    data = source if isinstance(source, bytes) else source.read_bytes()
    with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as image:
        fmt = image.format
        # Some decoders tolerate missing terminal bytes after the last pixel.
        if ((fmt == "PNG" and not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"))
                or (fmt == "JPEG" and not data.endswith(b"\xff\xd9"))
                or (fmt == "WEBP" and int.from_bytes(data[4:8], "little") != len(data) - 8)):
            raise ValueError("incomplete image")
        image.verify()
    # verify() checks structure but does not guarantee decodable pixels.
    with Image.open(BytesIO(data), formats=(fmt,)) as image:
        for index in range(getattr(image, "n_frames", 1)):
            image.seek(index)
            image.load()
    return data, Image.MIME[fmt], sha256(data).hexdigest()


async def verified_original(source: Path | bytes, *, filename: str = "", disposition: str = "") -> Response:
    try:
        data, mime, digest = await to_thread.run_sync(_inspect, source, limiter=_decode_slots)
    except (OSError, EOFError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise invalid_original() from exc
    headers = {
        "Cache-Control": "private, no-store",
        "X-Alchemy-Original-Bytes": str(len(data)),
        "X-Alchemy-Original-SHA256": digest,
    }
    if filename:
        disposition = f'attachment; filename="{filename}"' if quote(filename) == filename else (
            "attachment; filename*=utf-8''" + quote(filename)
        )
    if disposition:
        headers["Content-Disposition"] = disposition
    # Serve the exact buffer inspected above, even if the path changes later.
    return Response(content=data, media_type=mime, headers=headers)
