"""Catalog timings belong to one search, never to the response body or the index."""
import re

from fastapi.testclient import TestClient

from test_case_search_copies import copy
from test_evolink_case_search import case
from test_search_sample_evidence import build, sheet


def test_catalog_timing_distinguishes_sample_inference_and_id(tmp_path, monkeypatch):
    from app import main
    from app.services import evolink_search as search

    source = sheet(2, 2)
    index = build(tmp_path, monkeypatch, [(case("case_a", "Example A"), source),
                                         (case("case_b", "Example B"), sheet(3, 2))])
    monkeypatch.setattr(search, "_current_index", lambda: index)
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *_: None)
    client = TestClient(main.app)

    def query(**payload):
        r = client.post("/api/v2/prompt-cases/search", json=dict(related_limit=6, **payload))
        assert r.status_code == 200
        assert "timing" not in r.text and "image_base64" not in r.text
        stages = dict(re.findall(r"(v2_[a-z]+);dur=([\d.]+)", r.headers["server-timing"]))
        assert {"v2_auth", "v2_index", "v2_rank", "v2_total"} <= stages.keys()
        return stages, [item["case_id"] for item in r.json()["related_cases"]]

    stages, ids = query(image_base64=copy(source))
    assert ids[0] == "case_a" and {"v2_decode", "v2_reuse"} <= stages.keys()
    assert "v2_vision" not in stages and "v2_queue" not in stages
    # Resizing this third-width boundary shifts the spatial descriptor.
    stages, _ = query(image_base64=copy(sheet(3, 2)))
    # The isolated fixture deliberately has no model files. A fallback must
    # not be reported as a successful model run.
    assert {"v2_decode", "v2_features", "v2_queue", "v2_novision"} <= stages.keys()
    assert "v2_reuse" not in stages
    stages, neighbors = query(similar_case_id="case_a")
    assert ids[1:] == neighbors
    assert not ({"v2_vision", "v2_queue", "v2_decode", "v2_features", "v2_reuse"} & stages.keys())
    assert client.post("/api/v2/prompt-cases/search", json={"image_base64":"not-base64"}).status_code == 422
    stages, _ = query(query_text="Example B")
    assert "v2_decode" not in stages


def test_encoder_queue_timing_is_scoped_to_one_search(monkeypatch, tmp_path):
    from fastapi import Response
    from app.services import case_search_timing as timing, case_vectors as vectors

    class Busy:
        def __enter__(self):
            now[0] += 7

        def __exit__(self, *_):
            pass

    now = [0.]
    monkeypatch.setattr(timing, "perf_counter", lambda: now[0])
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    monkeypatch.setattr(vectors, "_ENCODER_SLOT", Busy())
    first, second = Response(), Response()
    with timing.trace_search(first):
        vectors.encode_text(["offline"])
        now[0] += .03
        timing.mark("text")
    vectors.encode_text(["outside a request"])
    with timing.trace_search(second):
        now[0] += .01
    assert "v2_queue;dur=7000.0" in first.headers["server-timing"]
    assert "v2_text;dur=30.0" in first.headers["server-timing"]
    assert "v2_queue" not in second.headers["server-timing"]
    assert "v2_total;dur=10.0" in second.headers["server-timing"]
