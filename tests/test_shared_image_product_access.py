"""Delegated credentials must follow resource identity across the shared V1/Lab store."""
import base64

import pytest
from original_fixture import PNG
from test_api_access_keys import native, headers
from test_v1_lab_history_index import stores, job, manifest
from app.repositories import history_index
from app.schemas import Session


@pytest.fixture
def shared(native, stores, monkeypatch):
    media, repo = stores
    monkeypatch.setattr(native.main, "repository", repo)
    monkeypatch.setattr(native.main, "media_store", media)
    native.keys = {p: headers(native.store.create(101, p, p.split("+"))["secret"])
                   for p in ("v1", "lab", "v1+lab")}
    native.keys["foreign"] = headers(native.store.create(202, "foreign", ["v1", "lab"])["secret"])
    for number, (sid, project, key) in enumerate([
        ("ses_regular", "normal", "legacy"),
        ("ses_lab_story", history_index.LAB_PROJECT, "lab:lab_story:variant"),
        ("ses_project", history_index.LAB_PROJECT, "normal-key"),
        ("ses_lab_wrapper", "legacy", "normal-key"),
        ("ses_old", "normal", "lab:legacy"),
        ("ses_bridge", history_index.V2_PROJECT, "normal-key"),
    ]):
        repo.sessions[sid] = Session(id=sid, project_id=project, created_at="date", veyra_user_id=101)
        value = job(number, session=sid, owner=101)
        value.idempotency_key = key
        repo.jobs[value.id] = value
        repo.outputs[value.outputs[0].id] = value.outputs[0]
    for name, owner, lab in (("v1", 101, False), ("lab", 101, True), ("old", None, False)):
        _, path = manifest(media, output_id="out_" + name, owner=owner, lab=lab)
        path.write_bytes(PNG)
    history_index.prepare_history_index(media)
    return native


@pytest.mark.parametrize("number", [1, 2, 3, 4, 5])
def test_delegated_v1_rejects_other_product_jobs_even_for_common_owner(shared, number):
    repo = shared.main.repository
    value = repo.get_job(f"job_{number:012d}")
    sid, jid = value.session_id, value.id
    key = base64.urlsafe_b64encode(value.idempotency_key.encode()).decode().rstrip("=")
    for group in ("v1", "v1+lab"):
        a = shared.keys[group]
        paths = [f"/v1/image/jobs/{jid}?read_only=true",
                 f"/v1/order-ownership?parent_id={sid}&task_id={jid}",
                 f"/v1/outputs/{value.outputs[0].id}/download"]
        lookup = f"/v1/sessions/{sid}/image-submissions"
        assert shared.client.get(lookup, headers={**a, "X-Alchemy-Image-Key":key}).status_code == 404
        if ":" not in value.idempotency_key:
            paths.append(lookup+"/"+value.idempotency_key)
        if number != 4:
            paths.append(f"/v1/sessions/{sid}/events")
        for path in paths:
            r = shared.client.get(path, headers={**a, "X-Alchemy-Order-Key": key} if "ownership" in path else a)
            assert r.status_code == 404, (path, r.status_code)
        for action in ("cancel", "resume"):
            assert shared.client.post(f"/v1/image/jobs/{jid}/{action}", headers=a).status_code == 404


def test_shared_media_requires_matching_product_and_account(shared):
    for path, allowed in [
        ("/v1/outputs/out_v1/download", {"v1","v1+lab"}),
        ("/api/lab/outputs/out_lab/download", {"lab","v1+lab"}),
        ("/api/lab/outputs/out_v1/download", set()),
        ("/v1/outputs/out_lab/download", {"v1+lab"}),  # older dual-product clients
        ("/v1/outputs/out_old/download", set()),
    ]:
        for group, auth in shared.keys.items():
            r = shared.client.get(path, headers=auth)
            if group in allowed:
                assert r.status_code == 200 and r.content == PNG, (group,path,r.status_code)
            else:
                assert r.status_code in (403,404) and r.content != PNG, (group,path,r.status_code)
    for ext in ("preview", "thumbnail"):
        assert shared.client.get("/v1/outputs/out_lab/"+ext, headers=shared.keys["v1"]).status_code == 404
    assert shared.client.get("/v1/outputs/out_old/download", headers=headers()).status_code == 200


def test_lab_only_keys_can_follow_their_own_history_links(shared, monkeypatch):
    from app.services import alchemy_lab
    monkeypatch.setattr(alchemy_lab, "media_store", shared.main.media_store)
    a = shared.keys["lab"]
    for path in ("/api/lab/history", "/api/lab/rare-style-explorer/history"):
        result = shared.client.get(path, headers=a).json()
        assert result["total"] == 1
        item = result["items"][0]
        assert item["url"] == "/api/lab/outputs/out_lab/download"
        assert item["thumbnail_url"] == item["preview_url"] == "/api/lab/outputs/out_lab/preview"
        assert shared.client.get(item["url"],headers=a).content == PNG


def test_migrated_v1_page_removes_old_misclassified_wrapper_without_exposing_it(shared):
    from app.repositories.sqlite_json import connect
    media = shared.main.media_store
    db = connect(media.root/"repository.sqlite3")
    try:
        with db:
            db.execute("UPDATE v1_read_sources SET non_v1=0 WHERE session_id='ses_lab_wrapper'")
            db.execute("INSERT OR IGNORE INTO v1_read_dirty VALUES('resolve','out_000000000003')")
    finally:
        db.close()
    result = shared.client.get("/v1/image/history", headers=shared.keys["v1"]).json()
    assert {i["id"] for i in result["items"]} == {"out_v1","out_000000000000"}
    assert result["total"] == 2


def test_delegated_history_excludes_ownerless_rows_and_keeps_exact_totals(shared):
    for group in ("v1", "v1+lab"):
        auth = shared.keys[group]
        data = shared.client.get("/v1/image/history", headers=auth).json()
        assert {i["id"] for i in data["items"]} == {"out_v1","out_000000000000"}
        assert data["total"] == 2
        assert shared.client.get("/v1/image/history?limit=1&offset=2",headers=auth).json()["items"] == []
        assert shared.client.get("/v1/image/jobs/job_000000000000?read_only=true", headers=auth).status_code == 200
        assert shared.client.get("/v1/sessions/ses_regular/image-submissions/legacy",headers=auth).status_code == 200
    assert "out_old" in {i["id"] for i in shared.client.get("/v1/image/history",headers=headers()).json()["items"]}


def test_reserved_session_and_job_markers_never_dispatch(shared, monkeypatch):
    monkeypatch.setattr(shared.main, "submit_image_job", lambda **kwargs: pytest.fail("unexpected dispatch"))
    a = shared.keys["v1+lab"]
    for project in (history_index.LAB_PROJECT, history_index.V2_PROJECT):
        assert shared.client.post("/v1/sessions", headers=a, json={"project_id": project}).status_code == 422
    for sid, key, status in [("ses_regular","lab:other",422), ("ses_regular","v2:other",422),
                             ("ses_lab_story","legacy",404), ("ses_project","legacy",404)]:
        body = {"session_id":sid, "prompt":"offline", "idempotency_key":key}
        assert shared.client.post("/v1/image/jobs", headers=a, json=body).status_code == status
    assert shared.client.delete("/v1/image/history/out_lab", headers=a).status_code == 404
    assert shared.client.get("/api/lab/outputs/out_lab/download",headers=a).content == PNG
