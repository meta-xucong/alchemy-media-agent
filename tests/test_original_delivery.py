"""Offline original delivery checks at the real access boundary."""
import hashlib
import zlib
from pathlib import Path

import httpx
import pytest

from original_fixture import PNG
from test_api_access_keys import create, headers, native

APP = Path(__file__).resolve().parents[1] / "src_skeleton/app"
PATHS = [
    "/v1/outputs/out_1/download",
    "/api/v2/outputs/out_1/download",
    "/api/v3/creative-agent/outputs/out_1/download",
    "/api/lab/outputs/out_1/download",
]


@pytest.fixture
def original(native, tmp_path, monkeypatch):
    main = native.main
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "offline-test")
    path = tmp_path / "out_1.png"
    path.write_bytes(PNG)
    remote = {"status": 200, "headers": {"content-type": "image/png"}}

    async def visible(*args, **kwargs):
        pass

    async def redirect(**kwargs):
        return "https://media.invalid/legacy"

    async def read_v2(client, method, url, **kwargs):
        assert method == "GET" and "direct=true" in url
        return httpx.Response(remote["status"], content=path.read_bytes(), headers=remote["headers"])

    monkeypatch.setattr(httpx.AsyncClient, "request", read_v2)
    monkeypatch.setattr(main, "_require_output_visible", visible)
    monkeypatch.setattr(main, "_require_v3_output_read_visible", visible)
    monkeypatch.setattr(main, "_is_lab_output_id", lambda *_: True)
    monkeypatch.setattr(main, "_resolve_output_file", lambda *_: (path, "png"))
    monkeypatch.setattr(main, "signed_v1_output_url", redirect)
    monkeypatch.setattr(main.v3_output_store, "file_for_variant", lambda *_: (path, "image/png", path.name))
    key = create(native)["secret"]

    def get(url, auth=None):
        return native.client.get(url, headers=auth or headers(key), follow_redirects=False)

    return get, path, remote


def assert_proof(response, data):
    assert response.status_code == 200
    assert response.content == data
    assert response.headers["X-Alchemy-Original-Bytes"] == str(len(data))
    assert response.headers["X-Alchemy-Original-SHA256"] == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("url", PATHS)
def test_authorized_original_returns_exact_encoded_bytes(url, original):
    get, _, _ = original
    result = get(url)
    assert_proof(result, PNG)
    if url == PATHS[2]:
        assert "out_1.png" in result.headers["content-disposition"]
    assert_proof(get(url, {**headers(), "X-Alchemy-Verify-Original": "1"}), PNG)


@pytest.mark.parametrize("url", PATHS)
def test_invalid_original_is_a_read_only_failure(url, original):
    get, path, _ = original
    # Also corrupt IDAT with a *valid* chunk CRC, so verify() alone would pass.
    chunk = b"IDAT" + bytes(11)
    unreadable = PNG[:37] + chunk + zlib.crc32(chunk).to_bytes(4, "big") + PNG[56:]
    for bad in (PNG[:8], PNG[:-6], PNG[:43] + b"broken" + PNG[49:], unreadable):
        path.write_bytes(bad)
        result = get(url)
        assert result.status_code == 502
        assert "x-alchemy-original-sha256" not in result.headers
        diagnostic = result.json()["diagnostic"]
        assert diagnostic["code"] == "original_image_invalid"
        assert diagnostic["action"] == "retry_read"
        assert diagnostic["stage"] == "delivery"
        assert str(path) not in result.text
    path.write_bytes(PNG)
    assert_proof(get(url), PNG)


def test_browser_keeps_acceleration_and_previews(original):
    get, path, _ = original
    assert get(PATHS[0], headers()).status_code == 302
    path.write_bytes(b"preview-stub")
    assert get(PATHS[2], headers()).content == b"preview-stub"
    preview = get(PATHS[2].replace("download", "preview"))
    assert preview.status_code == 200 and "x-alchemy-original-sha256" not in preview.headers


@pytest.mark.parametrize("status,extra", [
    (206, {}), (200, {"Content-Range": "bytes 0-67/100"}), (200, {"Content-Length": "500"}),
])
def test_partial_v2_reply_cannot_be_certified(original, status, extra):
    get, _, remote = original
    remote["status"] = status
    remote["headers"].update(extra)
    result = get(PATHS[1])
    assert result.status_code == 502 and "x-alchemy-original-sha256" not in result.headers


@pytest.mark.parametrize("file, mime", [
    ("mobile_static/showcase/city-poster.jpg", "image/jpeg"),
    ("static/alchemy-logo/00.webp", "image/webp"),
])
def test_original_formats_are_not_reencoded(original, file, mime):
    get, path, remote = original
    data = (APP / file).read_bytes()
    path.write_bytes(data)
    remote["headers"]["content-type"] = "application/octet-stream"
    result = get(PATHS[1])
    assert_proof(result, data)
    assert result.headers["content-type"] == mime
    path.write_bytes(data[:-3])
    assert get(PATHS[1]).status_code == 502
