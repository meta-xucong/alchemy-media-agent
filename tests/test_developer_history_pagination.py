"""Public history pages must not silently skip records at the old 200-row boundary."""
import sqlite3
from contextlib import closing

import pytest

from app.repositories import history_index
from app.repositories.sqlite_json import connect
from app.services import alchemy_lab, favorites
from test_api_access_keys import native, headers
from test_v1_lab_history_index import stores, job, manifest, put_jobs


@pytest.fixture
def history(native, stores, monkeypatch):
    media, repo = stores
    for module in (native.main, alchemy_lab, favorites):
        monkeypatch.setattr(module, "media_store", media)
    monkeypatch.setattr(native.main, "repository", repo)
    auth = {p: headers(native.store.create(101, p, [p])["secret"]) for p in ("v1", "lab")}

    def get(path, product, expected=200, **params):
        response = native.client.get(path, params=params, headers=auth[product])
        assert response.status_code == expected
        return response.json()

    return media, repo, get


def test_v1_full_pages_do_not_skip_between_offsets_or_cross_owners(history, monkeypatch):
    media, repo, get = history
    put_jobs(repo, (job(n, owner=101 if n < 1007 else 202) for n in range(1013)))
    manifest(media, output_id="out_private_lab", owner=101, lab=True)
    manifest(media, output_id="out_legacy_public")
    history_index.prepare_history_index(media)
    favorites.prepare_favorites_index()
    expected = [f"out_{n:012d}" for n in reversed(range(1007))]
    with closing(connect(repo.database_path)) as conn, conn:
        conn.executemany("INSERT INTO v1_favorites VALUES(?,?,?,?,?)",
                         ((oid, "101", 101, "", "") for oid in expected[::2]))
        conn.execute("INSERT INTO v1_favorites VALUES(?,?,?,?,?)", (expected[1], "202", 202, "", ""))

    def legacy_connect(path):
        db = connect(path)
        if hasattr(db, "setlimit"):
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        return db

    monkeypatch.setattr(favorites, "connect", legacy_connect)
    path = "/v1/image/history"
    assert len(get(path, "v1")["items"]) == 50
    first = get(path, "v1", limit=500)
    assert first["total"] == len(expected)
    assert [i["id"] for i in first["items"]] == expected[:500]
    tail = [get(path, "v1", limit=500, offset=n) for n in (500, 1000, 1500)]
    assert [i["id"] for page in tail for i in page["items"]] == expected[500:]
    large = get(path, "v1", limit=1000, session_id="s")
    assert [i["id"] for i in large["items"]] == expected[:1000]
    assert [i["id"] for i in large["items"] if i["favorite"]] == expected[:1000:2]
    selected = get(path, "v1", limit=500, offset=4, favorite=True)
    assert selected["total"] == 504
    assert [i["id"] for i in selected["items"]] == expected[8::2]
    get(path, "lab", 403)
    for invalid in (0, 1001):
        get(path, "v1", 422, limit=invalid)


def test_lab_history_aliases_share_one_ordered_filtered_page(history):
    media, repo, get = history
    media._ensure_history_index()
    directory = media.generated_root / "job_000000000001"
    directory.mkdir(parents=True, exist_ok=True)
    expected = [f"out_{n:012d}" for n in range(550)]
    with closing(connect(repo.database_path)) as conn, conn:
        for n, oid in enumerate([*expected, "out_other_owner", "out_mock"]):
            (directory / f"{oid}.png").write_bytes(b"fixture")
            media._upsert_history_index(conn, {
                "id": oid, "job_id": directory.name, "format": "png",
                "created_at": "2026-01-01T00:00:00Z", "veyra_user_id": 202 if n == 550 else 101,
                "source_app": history_index.LAB_PROJECT, "provider": "mock_image" if n == 551 else "live",
            })
    history_index.prepare_history_index(media)
    for path in ("/api/lab/history", "/api/lab/rare-style-explorer/history"):
        first = get(path, "lab", limit=500)
        assert first["total"] == 550
        assert [i["id"] for i in first["items"]] == expected[:500]
        last = get(path, "lab", limit=500, offset=500)
        assert [i["id"] for i in last["items"]] == expected[500:]
        assert get(path, "lab", offset=550)["items"] == []
        all_items = get(path, "lab", limit=1000, include_mock=True)
        assert [i["id"] for i in all_items["items"]] == [*expected, "out_mock"]
        get(path, "v1", 403)
        get(path, "lab", 422, limit=1001)
