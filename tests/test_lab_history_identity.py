"""Lab media IDs must round trip through the public history without rewriting storage."""
from copy import deepcopy

import pytest

from app.repositories import history_index
from app.services import alchemy_lab as lab
from test_api_access_keys import headers, native


@pytest.fixture(params=["lab_0123456789ab", "lab_" + "c" * 32])
def completed(native, request, monkeypatch, tmp_path):
    key = request.param
    store = lab.AlchemyLabStore(tmp_path / "history.sqlite3")
    monkeypatch.setattr(lab, "lab_store", store)
    rows, variants = [], []
    for i in range(2):
        asset = {"job_id": f"job_{i}", "output_id": f"out_{i}", "url": f"/api/lab/outputs/out_{i}/download",
                 "review": {"review_status": "passed"}}
        variants.append(lab.GenerationVariant(id=f"item{i}", session_id=key, prompt_id=f"p{i}",
                        style_preset_id="M002", index_within_style=i, status="succeeded", asset=asset,
                        created_at="today"))
        rows.append({"id": asset["output_id"], "job_id": asset["job_id"], "url": asset["url"],
                     "session_id": "ses_" + key, "source_app": lab.LAB_PROJECT_ID,
                     "veyra_user_id": 101, "prompt": "test"})
    snapshot = deepcopy(rows)
    store.save(lab.ExplorationSession(id=key, veyra_user_id=101, status="completed", variants=variants,
                                     request=lab.ExplorationRequest(idea="test", target_count=2),
                                     created_at="today", updated_at="today"))
    def page(*_, surface, owner_id, limit, offset, **kw):
        assert surface == "lab" and owner_id == 101
        return rows[offset:offset+limit], len(rows)
    monkeypatch.setattr(history_index, "read_history_page", page)
    monkeypatch.setattr(lab, "_schedule_exploration_session", lambda *a, **k: pytest.fail("unexpected submit"))
    monkeypatch.setattr(native.main.repository, "get_job", lambda *_: pytest.fail("unexpected job recovery"))
    auth = headers(native.store.create(101, "history", ["lab"])["secret"])
    yield key, auth, store
    assert rows == snapshot
    assert store.get("ses_" + key) is None


ROOT = "/api/lab/rare-style-explorer/sessions/"


def test_both_history_views_return_the_exploration_id(native, completed, monkeypatch):
    key, auth, store = completed
    before = store.get(key)
    # Paging cannot introduce one session database read per output.
    with monkeypatch.context() as m:
        m.setattr(store, "get", lambda *_: pytest.fail("history should be a pure projection"))
        for endpoint in ("/api/lab/history", "/api/lab/rare-style-explorer/history"):
            items = native.client.get(endpoint, headers=auth).json()["items"]
            assert [(r["id"], r["job_id"], r["session_id"]) for r in items] == [
                ("out_0", "job_0", key), ("out_1", "job_1", key)]
    for session in (items[0]["session_id"], "ses_" + key):
        response = native.client.get(ROOT + session, headers=auth)
        assert response.status_code == 200
        result = response.json()
        assert result["board"]["session_id"] == result["session"]["id"] == key
        assert [(v["session_id"], v["asset"]["output_id"]) for v in result["session"]["variants"]] == [
            (key, "out_0"), (key, "out_1")]
    assert store.get(key) == before


def test_saved_media_id_cannot_cross_accounts_or_target_another_session(native, completed):
    key, auth, store = completed
    other = headers(native.store.create(202, "other", ["lab"])["secret"])
    old = ROOT + "ses_" + key
    for credential, uri in ((other, old), (auth, ROOT + "ses_ses_" + key), (auth, old + "_other")):
        assert native.client.get(uri, headers=credential).status_code == 404
        assert native.client.post(uri + "/favorites", json={"variant_ids": ["item1"]}, headers=credential).status_code == 404
    assert not store.get(key).favorites
    assert native.client.post(old + "/resume", headers=auth).status_code == 409
    saved = native.client.post(old + "/favorites", headers=auth, json={"variant_ids": ["item1"]})
    assert saved.status_code == 200
    assert saved.json()["session"]["id"] == key
    assert store.get(key).favorites == ["item1"]


@pytest.mark.parametrize("value", [None, "lab_already", "legacy", "ses_unrelated", "ses_ses_lab_123"])
def test_history_does_not_guess_from_unrelated_identifiers(value):
    item = lab._lab_history_item_from_record({"source_app": lab.LAB_PROJECT_ID, "session_id": value,
                                             "id": "out_demo", "job_id": "job_demo"})
    assert item.session_id == value
