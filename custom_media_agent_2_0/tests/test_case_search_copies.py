"""Verify copies using public sample evidence without persisting a user image."""
import base64
import io
from dataclasses import replace

import numpy as np
from PIL import Image

from app.services import case_discovery as discovery, case_vectors as vectors, evolink_search as search
from test_evolink_case_search import case
from test_search_sample_evidence import build, find, ids, sheet


def copy(raw):
    out = io.BytesIO()
    with Image.open(io.BytesIO(raw)) as image:
        image.resize((320, 240)).save(out, "JPEG", quality=92)
    return base64.b64encode(out.getvalue()).decode()


def test_verified_copy_orders_neighbors_like_the_catalog_without_running_encoder(tmp_path, monkeypatch):
    items = [(case(f"case_{i}", "Design", category="poster" if i < 4 else "portrait"),
              sheet(i + 2, 2, margin=i * 3)) for i in range(7)]
    index = build(tmp_path, monkeypatch, items)
    calls = []
    monkeypatch.setattr(vectors, "encode_vision", lambda image: calls.append(image.size))
    storage = discovery.published_index()
    before = storage.read_bytes()
    query = copy(items[0][1])
    for filters in ({}, {"facet": "poster"}, {"category_filters": ["portrait"]}):
        one = find(index, "", image_base64=query, related_limit=7, **filters)
        direct = find(index, "", similar_case_id="case_0", related_limit=6, **filters)
        lead = [] if "category_filters" in filters else ["case_0"]
        assert ids(one.related_cases) == lead + ids(direct.related_cases)
        assert not one.cases and not one.total
    assert not calls
    assert storage.read_bytes() == before
    find(index, "", image_base64=copy(sheet(1, 4)))
    assert len(calls) == 1


def test_collisions_and_uniform_images_keep_live_visual_inference(tmp_path, monkeypatch):
    raw = sheet(3, 3)
    flat = sheet(1, 1)
    a, b = case("case_a", "Design A"), case("case_b", "Design B")
    index = build(tmp_path, monkeypatch, [(a, raw), (b, flat)])
    samples = index.discovery.assets
    calls = []
    monkeypatch.setattr(vectors, "encode_vision", lambda image: calls.append(image.size))
    find(index, "", image_base64=copy(flat))
    assert len(calls) == 1
    # Equal coarse descriptors are insufficient if the colors disagree.
    collision = replace(samples[b.case_id], appearance=samples[a.case_id].appearance)
    monkeypatch.setattr(discovery, "samples", lambda *_: {b.case_id: collision})
    find(search.EvolinkCaseIndex([b], "7"*20), "", image_base64=copy(raw))
    assert len(calls) == 2
    # Different designs with the same raster evidence also require the encoder.
    conflict = replace(collision, frame=samples[a.case_id].frame)
    monkeypatch.setattr(discovery, "samples", lambda *_: {a.case_id: samples[a.case_id], b.case_id: conflict})
    find(search.EvolinkCaseIndex([a, b], "7"*20), "", image_base64=copy(raw))
    assert len(calls) == 3


def test_old_index_is_readable_and_incremental_build_backfills_only_frame(tmp_path, monkeypatch):
    card, raw = case("case_p", "Package"), sheet(2, 3)
    build(tmp_path, monkeypatch, [(card, raw)])
    path = discovery.published_index()
    with np.load(path, allow_pickle=False) as f:
        arrays = {k: f[k] for k in f if k != "frames"}
    np.savez_compressed(path, **arrays)
    discovery.samples.cache_clear()
    assert discovery.read_samples(path)[card.case_id].frame is None
    calls = []
    monkeypatch.setattr(vectors, "encode_vision", lambda image: calls.append(image.size))
    find(search.EvolinkCaseIndex([card], "4"*20), "", image_base64=copy(raw))
    assert len(calls) == 1
    assert discovery.build_index([card], lambda _: raw, path, require_models=False) == (1, 0)
    assert discovery.read_samples(path)[card.case_id].frame is not None
    before = path.read_bytes()
    assert discovery.build_index([card], lambda _: raw, path, require_models=False) == (1, 0)
    assert before == path.read_bytes() and len(calls) == 1
