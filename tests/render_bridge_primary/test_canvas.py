"""Offline playback of size-only Bridge receipts. No prompts, user data or remote calls."""
from io import BytesIO

import pytest
from PIL import Image

from render_bridge_primary.canvas import Canvas, bind_canvas
from render_bridge_primary.core import PrimaryRequest


@pytest.mark.parametrize("requested,actual,accepted", [
    ("1024x1024", (1254, 1254), True),
    ("1024x1536", (1024, 1536), True),
    ("1536x1024", (1536, 1024), True),
    ("1152x1536", (1086, 1448), True),
    ("1024x1280", (1122, 1402), True),
    ("1152x2048", (941, 1672), True),
    ("768x1536", (887, 1774), True),
    ("1152x2048", (1448, 1086), False),
    ("1152x2048", (1199, 1312), False),
    ("1024x1792", (1024, 1536), False),
    ("1024x1536", (1086, 1448), False),
])
def test_existing_size_pairs(requested, actual, accepted):
    canvas = Canvas.parse(requested)
    assert canvas.matches(*actual) is accepted
    if accepted:
        original = b"already validated by transport"
        assert canvas.deliver(original, *actual) is original
    else:
        with pytest.raises(ValueError, match="mismatch"):
            canvas.deliver(b"", *actual)


def test_native_and_pixel_intents_have_distinct_replay_identities():
    r = PrimaryRequest("v2", "owner", "unit", "Draw a tree", {"codex_adapter": "codex_cli_imagegen_v1"})
    free = bind_canvas(r, Canvas.parse("auto"))
    ratio = bind_canvas(r, Canvas.parse("1024x1024"))
    pixels = bind_canvas(r, Canvas.parse("1024x1024", exact=True))
    assert free is r and r.prompt == "Draw a tree" and len(r.parameters) == 1
    assert len({free.digest, ratio.digest, pixels.digest}) == 3
    assert ratio.key == pixels.key == free.key
    assert ratio.parameters["width"] == ratio.parameters["height"] == 1024
    assert "1:1" in ratio.prompt and ratio.prompt.startswith(r.prompt)
    assert not Canvas.parse("9:16", exact=True).exact


@pytest.mark.parametrize("fmt,mode", [("PNG", "RGBA"), ("JPEG", "RGB")])
def test_explicit_pixels_keep_format_and_alpha(fmt, mode):
    buf = BytesIO()
    Image.new(mode, (941, 1672)).save(buf, format=fmt)
    target = Canvas.parse("864x1536", exact=True)
    data = target.deliver(buf.getvalue(), 941, 1672)
    with Image.open(BytesIO(data)) as result:
        assert result.size == (864, 1536) and result.mode == mode and result.format == fmt
    assert target.deliver(data, 864, 1536) is data
    with pytest.raises(ValueError, match="mismatch"):
        target.deliver(data, 1536, 864)
