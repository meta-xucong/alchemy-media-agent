from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app import main as main_module
from app.services import queue_worker
from app.services.case_intelligence import get_prompt_case
from app.services.prompting import compose_prompt_plan
from app.services.structured_case_gallery import gallery_root, gallery_version, manifest_path
from app.services.structured_templates import SOURCE_REPO, SOURCE_REVISION, SOURCE_TAG, structured_template_catalog
from scripts import build_structured_case_gallery as builder
from test_v2_api import fresh_client


def test_catalog_sources_are_unique_and_original_layouts_are_selectable():
    manifest = Path(__file__).resolve().parents[1] / "provider_data" / "structured_templates.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    catalog = structured_template_catalog()
    assert len(data["groups"]) == len(catalog["groups"]) == 22
    assert len({group["id"] for group in catalog["groups"]}) == 22
    cards = [card for group in catalog["groups"] for card in group["cases"]]
    assert all(group["cases"] for group in catalog["groups"])
    assert len(cards) == len({card["case_id"] for card in cards}) == catalog["total"] == 453
    assert len({card["source_url"] for card in cards}) == len(cards)
    assert get_prompt_case("case_structured_0") is None

    for card in cards:
        case = get_prompt_case(card["case_id"])
        assert case.license_policy.commercial_use_status == "alchemy_original_layout"
        assert case.license_policy.template_reuse_allowed
        assert case.preview_url is None and case.is_active
        assert card["source_url"].startswith(f"https://github.com/{SOURCE_REPO}/blob/{SOURCE_TAG}/docs/gallery-part-")
        assert case.source_url not in case.raw_prompt and "https://" not in case.raw_prompt
        occupied = set()
        for region in card["regions"]:
            x, y, width, height = region["box"]
            assert min(x, y, width, height) > 0 and max(x + width, y + height) <= 13
            area = {(col, row) for col in range(x, x + width) for row in range(y, y + height)}
            assert not occupied.intersection(area)
            occupied.update(area)
        regions = case.visual_features["template_layout_regions"]
        assert len(regions) == len(card["regions"])
        plan = compose_prompt_plan(
            mode="template_customize",
            user_prompt="Use my own subject and copy in the selected layout.",
            cases=[case],
            output={"count": 1},
            asset_context={"template_lock_contract": {"locked_case_id": case.case_id}},
        )
        for region in regions:
            assert f"{region['position']} ({region['role']})" in plan.prompt, case.case_id


def test_new_catalog_and_old_page_have_separate_counts_and_unchanged_case_lookup():
    client = fresh_client()
    before = client.get("/api/v2/templates/page?limit=2")
    assert before.status_code == 200 and before.json()["total"] > 0
    response = client.get("/api/v2/structured-templates")
    assert response.status_code == 200 and response.json()["total"] == 453
    assert response.json()["reference_total"] == 453
    assert client.get("/api/v2/structured-templates", headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    assert client.get("/api/v2/templates/page?limit=2").json() == before.json()
    old_id = before.json()["items"][0]["case_id"]
    assert client.get(f"/api/v2/prompt-cases/{old_id}").json()["case_id"] == old_id
    assert old_id.startswith("case_") and not old_id.startswith("case_structured_")
    assert client.get("/api/v2/prompt-cases/case_structured_532").json()["case_id"] == "case_structured_532"
    assert client.get("/api/v2/prompt-cases/case_structured_0").status_code == 404


def test_all_reference_entries_have_exactly_one_selectable_layout():
    client = fresh_client()
    catalog = structured_template_catalog()
    response = client.get("/api/v2/structured-templates/references")
    assert response.status_code == 200
    references = response.json()["cases"]
    assert len(references) == response.json()["total"] == catalog["reference_total"] == 453
    references_by_id = {row["source_id"]: row for row in references}
    assert len(references_by_id) == len({row["source_url"] for row in references}) == 453
    for duplicate in ((318, 317), (226, 44), (82, 81)):
        assert len(references_by_id.keys() & set(duplicate)) == 1
    for row in references:
        assert set(row) <= {"source_id", "title", "category", "attribution", "source_url", "media"}
        assert row["source_url"].startswith(f"https://github.com/{SOURCE_REPO}/blob/{SOURCE_TAG}/")
    cards = [card for group in catalog["groups"] for card in group["cases"]]
    assert all(card["source_url"] == references_by_id[card["source_id"]]["source_url"] for card in cards)
    native = {card["source_id"] for card in cards}
    assert native == references_by_id.keys()
    assert client.get("/api/v2/prompt-cases/case_structured_340").json()["case_id"] == "case_structured_340"
    excluded = next(source_id for source_id in (318, 317) if source_id not in native)
    assert client.get(f"/api/v2/prompt-cases/case_structured_{excluded}").status_code == 404
    unavailable = client.post("/api/v2/creative/runs/async", json={
        "user_prompt": "An original illustration.",
        "template_case_id": f"case_structured_{excluded}",
    })
    assert unavailable.status_code == 404
    assert unavailable.json()["detail"]["error_code"] == "template_case_unavailable"
    assert client.get(
        "/api/v2/structured-templates/references", headers={"If-None-Match": response.headers["etag"]},
    ).status_code == 304


def test_unreadable_gallery_does_not_disable_search_or_template_selection():
    client = fresh_client()
    path = manifest_path(gallery_root(main_module.settings.storage_dir), gallery_version())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")
    result = client.post("/api/v2/prompt-cases/search", json={"library": "structured", "query_text": "#305"})
    assert result.status_code == 200
    assert result.json()["cases"][0]["case_id"] == "case_structured_305"
    assert result.json()["cases"][0]["preview_url"] is None
    catalog = client.get("/api/v2/structured-templates")
    assert catalog.status_code == 200 and catalog.json()["total"] == 453
    assert client.get("/api/v2/prompt-cases/case_structured_305").status_code == 200


def test_prepared_media_keeps_illustration_and_serves_approved_original_on_demand(tmp_path, monkeypatch):
    client = fresh_client()
    storage = main_module.settings.storage_dir
    before_cards = client.get("/api/v2/structured-templates")
    before = client.get("/api/v2/structured-templates/references")
    references = before.json()["cases"][:2]
    sample = io.BytesIO()
    original_image = Image.new("RGB", (1150, 650), "#417ba0")
    ImageDraw.Draw(original_image).rectangle((0, 0, 340, 650), fill="#dca653")
    original_image.save(sample, "PNG")
    raw = sample.getvalue()
    original_id = references[0]["source_id"]
    art_id = references[1]["source_id"]
    approval = {
        "path": "data/images/fixture.png",
        "git_blob": hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest(),
        "author": "Fixture Artist",
        "permission_url": "https://permission.example.test/fixture",
    }
    rights = tmp_path / "explicit-approval.json"
    rights.write_text(json.dumps({str(original_id): approval}), encoding="utf-8")
    monkeypatch.setattr(builder, "ORIGINALS_DATA", rights)
    monkeypatch.setattr(builder, "structured_case_references", lambda: {"cases": references, "total": 2})

    archive_bytes = io.BytesIO()
    with tarfile.open(fileobj=archive_bytes, mode="w:gz") as archive:
        member = tarfile.TarInfo(f"fixture/{approval['path']}")
        member.size = len(raw)
        archive.addfile(member, io.BytesIO(raw))

    def fetch_approved(url, timeout):
        assert url == f"https://codeload.github.com/{SOURCE_REPO}/tar.gz/{SOURCE_REVISION}"
        return io.BytesIO(archive_bytes.getvalue())

    monkeypatch.setattr(builder, "urlopen", fetch_approved)
    manifest = builder.prepare_gallery(storage)
    assert builder.prepare_gallery(storage, verify=True) == manifest
    catalog = client.get("/api/v2/structured-templates/references", headers={"If-None-Match": before.headers["etag"]})
    assert catalog.status_code == 200
    data = catalog.json()
    assert data["media_total"] == 2 and data["original_total"] == 1
    media = {row["source_id"]: row["media"] for row in data["cases"] if row["media"]}
    assert media[original_id]["kind"] == media[art_id]["kind"] == "illustration"
    assert "sample" not in media[art_id]
    sample_media = media[original_id]["sample"]
    assert sample_media["author"] == approval["author"]
    assert sample_media["permission_url"] == approval["permission_url"]
    updated = client.get("/api/v2/structured-templates", headers={"If-None-Match": before_cards.headers["etag"]})
    assert updated.status_code == 200
    cards = {row["source_id"]: row for group in updated.json()["groups"] for row in group["cases"]}
    for source_id, grid in ((original_id, sample_media["grid_url"]), (art_id, media[art_id]["grid_url"])):
        assert cards[source_id]["preview_url"] == grid
        key = f"case_structured_{source_id}"
        results = client.post("/api/v2/prompt-cases/search", json={"query_text": f"#{source_id}", "library": "structured"})
        assert results.status_code == 200
        match = next(item for item in results.json()["cases"] if item["case_id"] == key)
        assert match["preview_url"] == grid
        assert get_prompt_case(key).preview_url is None
    assert all("preview_url" not in row for group in structured_template_catalog()["groups"] for row in group["cases"])
    for source_id in (original_id, art_id):
        for variant, width in zip(builder.VARIANTS, (512, 1280)):
            response = client.get(media[source_id][f"{variant}_url"])
            assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
            assert "private" in response.headers["cache-control"]
            with Image.open(io.BytesIO(response.content)) as picture:
                # The approved image is deliberately wide with an asymmetric
                # color block; the fallback follows its own curated layout.
                if source_id == original_id:
                    assert picture.width == (512 if variant == "grid" else 960)
                    assert abs(picture.width / picture.height - 1150 / 650) < .01
                    rgb = picture.convert("RGB")
                    left = rgb.getpixel((round(.15 * rgb.width), rgb.height // 2))
                    right = rgb.getpixel((round(.75 * rgb.width), rgb.height // 2))
                    assert left[0] - left[2] > 60
                    assert right[2] - right[0] > 50
                else:
                    assert picture.width == width
    response = client.get(sample_media["grid_url"])
    assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(response.content)) as picture:
        assert picture.width == 512
    full = client.get(sample_media["original_url"])
    assert full.status_code == 200 and full.headers["content-type"] == "image/png"
    assert full.content == raw
    assert "private" in full.headers["cache-control"]
    assert client.get(f"/api/v2/structured-templates/media/{gallery_version()}/{art_id}/original").status_code == 404
    path = f"/api/v2/structured-templates/media/{gallery_version()}/{art_id}"
    assert client.get(path + "/arbitrary").status_code == 404
    assert client.get(path.replace(gallery_version(), "not-a-version") + "/grid").status_code == 404
    assert client.get(path.replace(f"/{art_id}", "/0") + "/grid").status_code == 404
    original = manifest[str(original_id)]["sample"]["original"]
    original_file = builder.object_path(builder.gallery_root(storage), original["sha256"], original["extension"])
    original_file.write_bytes(b"truncated")
    with pytest.raises(ValueError, match="Wrong image contents.*original"):
        builder.prepare_gallery(storage, verify=True)
    original_file.write_bytes(raw)

    # A new visual revision can render entirely from the pinned original on
    # disk. It must never fetch the mirror when the verified object is cached.
    monkeypatch.setattr(builder, "gallery_version", lambda: "f" * 16)
    def network_is_unexpected(*args, **kwargs):
        raise AssertionError("An approved original is already cached on disk")
    monkeypatch.setattr(builder, "urlopen", network_is_unexpected)
    assert builder.prepare_gallery(storage) == manifest

    image = manifest[str(art_id)]["grid"]
    builder.object_path(builder.gallery_root(storage), image["sha256"]).write_bytes(b"truncated")
    with pytest.raises(ValueError, match="Wrong image contents"):
        builder.prepare_gallery(storage, verify=True)


@pytest.mark.parametrize("case_id", ["case_structured_532", "case_structured_340"])
def test_structured_case_uses_existing_v2_queue_and_retains_all_regions(monkeypatch, case_id):
    client = fresh_client()
    source_case = get_prompt_case(case_id)

    def unexpected_legacy_search(*args, **kwargs):
        raise AssertionError("A locked structured template must not retrieve old-library candidates.")

    monkeypatch.setattr(main_module.creative_manager, "_search_cases", unexpected_legacy_search)
    created = client.post("/api/v2/creative/runs/async", json={
        "user_prompt": "An herbal soda campaign with our own packaging and short Spanish copy.",
        "template_case_id": case_id,
        "output": {"count": 1},
    })
    assert created.status_code == 202
    assert queue_worker.process_next_task_once(main_module.creative_manager, "structured-template-test-worker")
    run = client.get(f"/api/v2/creative/runs/{created.json()['run_id']}").json()
    assert run["status"] == "completed"
    assert [case["case_id"] for case in run["selected_cases"]] == [case_id]
    plan = run["generation_jobs"][0]["prompt_plan"]
    regions = plan["user_variables"]["visual_grammar_contract"]["template_layout_regions"]
    assert regions == source_case.visual_features["template_layout_regions"]
    assert all(region["position"] in plan["prompt"] for region in regions)
    assert source_case.source_url not in plan["prompt"]
    assert case_id not in plan["prompt"]


def test_dense_structured_cases_keep_each_panel_in_the_compiled_prompt():
    case = get_prompt_case("case_structured_347")
    plan = compose_prompt_plan(
        mode="template_customize",
        user_prompt="Show sixteen stages of the same paper puppet opening a box.",
        cases=[case],
        output={"count": 1},
        asset_context={"template_lock_contract": {"locked_case_id": case.case_id}},
    )
    regions = case.visual_features["template_layout_regions"]
    assert len(regions) == 16
    assert all(region["position"] in plan.prompt for region in regions)
