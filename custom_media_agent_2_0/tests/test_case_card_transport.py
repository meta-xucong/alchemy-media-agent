from base64 import b64decode, urlsafe_b64encode
from io import BytesIO
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image
import pytest

import app.main as main
from app.services import case_assets, structured_previews
from app.schemas import EvolinkCaseSearchResponse
from app.services import case_thumbnail_prewarm as warm
from app.services.case_preview_urls import case_preview_asset_path
from app.workers import resource_sync_worker as worker


def webp(size):
    output = BytesIO()
    Image.effect_noise(size, 70).save(output, "WEBP", quality=86)
    return output.getvalue()


def thumb_id(name):
    return urlsafe_b64encode(name.encode()).decode().rstrip("=")


@pytest.mark.parametrize("structured", [False, True])
def test_ranked_lead_uses_only_an_authorized_warm_card(tmp_path, monkeypatch, structured):
    version = "github-aabbccddeeff"
    seed = "case_structured_31" if structured else "case_example"
    asset = "images/set/cover.jpg"
    url = ("/api/v2/structured-templates/media/0123456789abcdef/31/sample-grid" if structured
           else "/api/v2/case-thumbnails/" + asset)
    result = EvolinkCaseSearchResponse(
        cases=[], ranking_explanation="", index_version=version, total=0, next_cursor=None,
        has_more=False, facets=[], related_cases=[
            dict(case_id=seed, title="First", category="poster", preview_url=url),
            dict(case_id="case_other", title="Other", category="poster"),
        ],
    )
    calls = []
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda _, auth: calls.append(auth))
    monkeypatch.setattr(main, "search_evolink_cases", lambda _: result)
    monkeypatch.setattr(structured_previews, "grid_urls", lambda *_: {seed: url})
    monkeypatch.setattr(case_assets, "settings", SimpleNamespace(case_thumbnail_dir=tmp_path, remote_snapshot_dir=tmp_path))
    monkeypatch.setattr(case_assets.repository, "get_active_index_version", lambda: version)
    monkeypatch.setattr(case_assets, "_read_asset_bytes", lambda *a, **kw: pytest.fail("no cold lookup"))
    grid = case_assets._thumbnail_cache_path(asset, tmp_path / (version + ".zip"), "grid")
    monkeypatch.setattr(structured_previews, "media_file", lambda *a: grid, raising=False)
    monkeypatch.setattr(main, "media_file", lambda *a: grid)
    client = TestClient(main.app)
    body = {"library": "all", "similar_case_id": "case_input", "related_limit": 18}

    def query(hint="card-v1"):
        headers = {"Authorization": "Bearer example"}
        if hint:
            headers["X-Alchemy-Search-Card"] = hint
        res = client.post("/api/v2/prompt-cases/search", json=body, headers=headers)
        assert res.status_code == 200 and "v2_total" in res.headers["server-timing"]
        return res

    before = query(None).json()
    assert query().json() == before  # no cached grid
    grid.parent.mkdir(parents=True, exist_ok=True)
    grid.write_bytes(webp((560, 410)))
    assert query().json() == before  # no warmed card
    assert not (tmp_path / "cards-v1").exists()
    normal = client.get(url, headers={"X-Alchemy-Grid": "card-v1", "Authorization": "Bearer example"})
    assert normal.status_code == 200 and len(normal.content) < grid.stat().st_size
    hit = query()
    enhanced = hit.json()
    card = enhanced.pop("lead_card")
    assert enhanced == before == result.model_dump(mode="json")
    assert card["case_id"] == seed and card["preview_url"] == url
    assert b64decode(card["webp"], validate=True) == normal.content
    assert "private" in hit.headers["cache-control"] and "no-store" in hit.headers["cache-control"]
    assert query("card-v1," + seed).json() == before
    assert query("bad").json() == query(None).json() == before
    assert calls == ["Bearer example"] * 8
    cached = case_assets._card_path(grid.read_bytes())
    cached.write_bytes(normal.content[:24])
    assert query().json() == before
    assert client.get(url, headers={"X-Alchemy-Grid": "card-v1", "Authorization": "Bearer example"}).content == normal.content
    assert cached.read_bytes() == normal.content
    # A full hint must still allow a new lead, and an older hit must omit only the card.
    others = [f"case_cached_{i}" for i in range(32)]
    full = "card-v1," + ",".join(others)
    assert query(full).json() == {**before, "lead_card": card}
    assert query("card-v1," + ",".join([seed, *others[1:]])).json() == before
    for invalid in (full + ",case_extra", "card-v1,case_bad/path", "card-v1,case_" + "x" * 124):
        assert query(invalid).json() == before
    # Similarity search is single-page. Only keyword search accepts a cursor.
    page_two = client.post(
        "/api/v2/prompt-cases/search", json={"library": "all", "query_text": "coffee", "cursor": "second"},
        headers={"Authorization": "Bearer example", "X-Alchemy-Search-Card": "card-v1"},
    )
    assert page_two.status_code == 200 and page_two.json() == before
    result.related_cases[0].preview_url = "https://outside.invalid/images/set/cover.jpg"
    monkeypatch.setattr(structured_previews, "grid_urls", lambda *_: {})
    assert "lead_card" not in query().json()

    def deny(*_):
        raise main.HTTPException(status_code=403)

    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", deny)
    monkeypatch.setattr(main, "search_evolink_cases", lambda _: pytest.fail("unauthorized search"))
    assert client.post("/api/v2/prompt-cases/search", json=body, headers={"X-Alchemy-Search-Card": "card-v1"}).status_code == 403


@pytest.mark.parametrize("variant", ["grid", "preview"])
def test_browser_thumbnail_id_reuses_authorized_legacy_reader(monkeypatch, variant):
    name = "ad-creative_case174/output.jpg"
    root = f"/api/v2/case-thumbnails/{variant}/"
    calls = []
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda _, auth: calls.append(auth))

    def read(path, *, variant):
        calls.append((path, variant))
        return b"fixture", "image/webp"

    monkeypatch.setattr(main, "read_case_thumbnail", read)
    client = TestClient(main.app)
    for suffix in ("images/" + name, "id/" + thumb_id(name)):
        url = root + suffix + "?v=123"
        assert case_preview_asset_path(url) == "images/" + name
        response = client.get(url, headers={"Authorization": "Bearer fixture"})
        assert response.status_code == 200 and response.content == b"fixture"
        assert calls == ["Bearer fixture", ("images/" + name, variant)]
        calls.clear()
    for invalid in ("a", "!", "x" * 700, "YS9iLmpwZx", thumb_id(name) + "=", thumb_id("../secret.jpg"),
                    thumb_id("set/../out.jpg"), thumb_id("set/out.svg"), thumb_id("set/out.jpg\x00"),
                    thumb_id("set/a\\b.jpg"), thumb_id("/set/a.jpg"), thumb_id("set/..")):
        url = root + "id/" + invalid
        assert case_preview_asset_path(url) == ""
        response = client.get(url)
        assert response.status_code == 404
        assert calls == [""]  # Same access check, no attempt to open untrusted paths.
        calls.clear()


@pytest.mark.parametrize("path", [
    "/api/v2/case-thumbnails/grid/images/set/cover.jpg",
    "/api/v2/case-thumbnails/grid/id/" + thumb_id("set/cover.jpg"),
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


def test_existing_grid_worker_warms_only_displayed_derivatives(tmp_path, monkeypatch):
    settings = SimpleNamespace(storage_dir=tmp_path, case_thumbnail_dir=tmp_path / "cards")
    monkeypatch.setattr(case_assets, "settings", settings)
    monkeypatch.setattr(worker, "settings", settings)
    monkeypatch.setattr(warm, "bootstrap_v2_repository", lambda **kw: None)
    monkeypatch.setattr(warm, "_template_asset_paths", lambda **kw: ["example"])
    monkeypatch.setattr(warm.repository, "list_cases", lambda **kw: ["example"])
    regular = webp((600, 400))
    monkeypatch.setattr(warm, "read_case_thumbnail", lambda *a, **kw: (regular, "image/webp"))
    requests = []

    def local_file(storage, version, source_id, variant):
        assert storage == tmp_path and version == "current"
        requests.append((source_id, variant))
        return tmp_path / str(source_id)

    from app.services import structured_case_gallery as gallery
    monkeypatch.setattr(gallery, "reference_payload", lambda storage: {
        "media_version": "current", "cases": [
            {"source_id": 101, "media": {"sample": {"grid_url": "sample-grid"}}},
            {"source_id": 305, "media": {"grid_url": "grid"}},
            {"source_id": 345, "media": None},
        ]})
    monkeypatch.setattr(gallery, "media_file", local_file)
    for key in (101, 305):
        (tmp_path / str(key)).write_bytes(webp((600, 600)))

    worker._prewarm("preview", 0)
    assert not requests and not settings.case_thumbnail_dir.exists()
    worker._prewarm("grid", 1)
    assert not requests and len(list(settings.case_thumbnail_dir.rglob("*.webp"))) == 1
    worker._prewarm("grid", 0)
    assert requests == [(101, "sample-grid"), (305, "grid")]
    assert len(list(settings.case_thumbnail_dir.rglob("*.webp"))) == 3
    monkeypatch.setattr(case_assets.Image, "open", lambda *a, **kw: pytest.fail("unexpected re-encoding"))
    assert len(case_assets.card_thumbnail(regular)) < len(regular)
    for key in (101, 305):
        assert case_assets.card_thumbnail((tmp_path / str(key)).read_bytes())
