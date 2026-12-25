from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image
import pytest

import app.main as main
from app.services import case_assets


def webp(size):
    output = BytesIO()
    Image.effect_noise(size, 70).save(output, "WEBP", quality=86)
    return output.getvalue()


@pytest.mark.parametrize("path", [
    "/api/v2/case-thumbnails/grid/images/set/cover.jpg",
    "/api/v2/structured-templates/media/0123456789abcdef/101/grid",
    "/api/v2/structured-templates/media/0123456789abcdef/305/sample-grid",
])
def test_card_is_opt_in_from_authorized_grid_only(tmp_path, monkeypatch, path):
    old = webp((720, 900))
    source = tmp_path / "source.webp"
    source.write_bytes(old)
    calls = []
    monkeypatch.setattr(case_assets, "settings", SimpleNamespace(case_thumbnail_dir=tmp_path / "cache"))
    monkeypatch.setattr(main, "media_file", lambda *args: source)
    monkeypatch.setattr(main, "read_case_thumbnail", lambda *a, **kw: (old, "image/webp"))
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *args: calls.append(1))
    client = TestClient(main.app)
    original = client.get(path)
    assert original.content == old and "x-alchemy-grid" in original.headers["vary"].lower()
    headers = {"X-Alchemy-Grid": "card-v1"}
    response = client.get(path, headers=headers)
    assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
    assert "x-alchemy-grid" in response.headers["vary"].lower()
    assert len(response.content) < len(old)
    with Image.open(BytesIO(response.content)) as image:
        assert image.size == (448, 560)
    assert client.get(path, headers=headers).content == response.content
    assert len(list((tmp_path / "cache").rglob("*.webp"))) == 1
    assert client.get(path, headers={"X-Alchemy-Grid": "invalid"}).content == old
    preview = path.replace("sample-grid", "preview").replace("grid", "preview")
    assert client.get(preview, headers=headers).content == old
    assert len(calls) == 5 and source.read_bytes() == old
    if "structured-templates" in path:
        assert client.get(preview.replace("preview", "original"), headers=headers).content == old


def test_small_or_bad_grids_and_unwritable_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(case_assets, "settings", SimpleNamespace(case_thumbnail_dir=tmp_path))
    small = webp((128, 128))
    assert case_assets.card_thumbnail(small) == small
    assert case_assets.card_thumbnail(b"invalid") == b"invalid"
    def blocked(*_):
        raise OSError("read only")
    monkeypatch.setattr(case_assets, "write_case_media_atomically", blocked)
    source = webp((900, 600))
    assert len(case_assets.card_thumbnail(source)) < len(source)
