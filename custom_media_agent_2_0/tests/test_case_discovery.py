"""Case discovery never hands a reference to creative generation."""
import base64
import io

import pytest
from PIL import Image
from pydantic import ValidationError

from app.schemas import EvolinkCaseSearchRequest as Request
from app.services import evolink_search as search
from app.services import case_discovery as discovery, case_vectors
from test_evolink_case_search import case


def photo(color):
    buffer = io.BytesIO()
    Image.new("RGB", (128, 92), color).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def index(monkeypatch, tmp_path):
    cases = [
        case("case_drink", "Iced Latte Poster"),
        case("case_green", "Matcha Food Poster"),
        case("case_twin", "Matcha Food Poster B"),
        case("case_red", "Red Rose", category="flower"),
        case("case_other", "Forbidden Matcha", active=False),
    ]
    images = dict(zip([c.case_id for c in cases], map(photo, ["blue", "green", "green", "red", "blue"])))
    output = tmp_path / "index.npz"
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    monkeypatch.setenv("V2_SEARCH_INDEX", str(output))
    discovery.build_index(cases, lambda c: images[c.case_id], output, require_models=False)
    return search.EvolinkCaseIndex(cases, "1" * 20)


def ids(rows):
    return [row.case_id for row in rows]


def test_prewarm_populates_display_on_the_active_browse_index(index, monkeypatch):
    monkeypatch.setattr(search, "_current_index", lambda: index)
    monkeypatch.setattr(search, "_combined_index", lambda ordinary: index)
    monkeypatch.setattr(discovery, "prewarm", lambda: None)
    assert search.prewarm_evolink_search_index() == len(index.cases)
    monkeypatch.setattr(search, "_case_summary", lambda case: pytest.fail("cold display on first search"))
    request = Request(similar_case_id="case_drink", library="all")
    first = search.search_evolink_cases(request).related_cases
    assert first
    first[0].profile_tags.append("client-only")
    assert "client-only" not in search.search_evolink_cases(request).related_cases[0].profile_tags


def test_catalog_neighbor_order_reuses_only_public_work_and_checks_filters_lazily(index):
    gallery = index.discovery
    request = Request(similar_case_id="case_drink", related_limit=1)
    checked = []

    def visible(key):
        checked.append(key)
        return True

    first = gallery.neighbors(request, visible)
    assert len(first) == len(checked) == 1
    assert checked[0] == first[0][0] and checked[0] != "case_drink"
    # A cached ordering is not an authorization decision or a cached result page.
    second = gallery.neighbors(request, lambda key: key != checked[0])
    assert len(second) == 1 and second != first
    assert not gallery.neighbors(request, lambda key: False)
    assert gallery.neighbors(request, lambda key: True) == first
    assert gallery._catalog_order.cache_info().hits == 3


def test_no_weak_matches_in_catalog_totals_or_cursors(index):
    for query in ("抹茶拿铁海报", "matcha latte poster"):
        page = index.search(Request(query_text=query, related_limit=6))
        assert page.cases == [] and page.total == 0 and not page.next_cursor and not page.facets
        assert "case_drink" in ids(page.related_cases)
        assert len(set(ids(page.related_cases)) & {"case_green", "case_twin"}) == 1
        assert "case_red" not in ids(page.related_cases)
        assert not index.search(Request(query_text=query)).related_cases
    assert not index.search(Request(query_text="#52", related_limit=3)).related_cases
    assert not index.search(Request(query_text="case_missing", related_limit=3)).related_cases
    assert not index.search(Request(query_text="zzqqqqxxx", related_limit=6)).related_cases
    result = index.search(Request(query_text="抹茶", related_limit=4, limit=1))
    assert result.total == 2
    assert {"case_green", "case_twin"}.isdisjoint(ids(result.related_cases))
    assert not index.search(Request(query_text="抹茶", related_limit=4, limit=1, cursor=result.next_cursor)).related_cases


def test_similarity_uses_original_image_and_preserves_filters(index):
    data = base64.b64encode(photo("green")).decode()
    page = index.search(Request(image_base64=data))
    assert not page.cases and page.total == 0
    assert ids(page.related_cases)[0] in {"case_green", "case_twin"}
    assert len(set(ids(page.related_cases)) & {"case_green", "case_twin"}) == 1
    assert {page.related_cases[0].case_id, *ids(page.first_match_variants)} == {"case_green", "case_twin"}
    assert not index.search(Request(image_base64=data, visual_filters=["red"])).first_match_variants
    assert "case_other" not in ids(page.related_cases)
    assert not index.search(Request(similar_case_id="case_other")).related_cases
    result = index.search(Request(similar_case_id="case_green", facet="poster"))
    assert ids(result.related_cases) == ["case_drink"]
    assert not result.first_match_variants
    assert [c.case_id for c in index.search(Request(image_base64=data, category_filters=["flower"])).related_cases] == ["case_red"]
    assert index.search(Request(image_base64=data, visual_filters=["red"])).related_cases[0].case_id == "case_red"
    assert set(ids(index.search(Request(visual_filters=["green"])).cases)) == {"case_green", "case_twin"}
    with pytest.raises(search.CaseSearchCursorError):
        index.search(Request(query_text="抹茶", visual_filters=["red"],
                             cursor=index.search(Request(query_text="抹茶", limit=1)).next_cursor))


def test_private_image_rejected_without_loading_urls_or_files(index):
    for value in ("https://example.test/a.png", "/tmp/a", "aXNuJ3QgYW4gaW1hZ2U=", "X" * 720000):
        with pytest.raises((ValidationError, case_vectors.InvalidSearchImage)):
            index.search(Request(image_base64=value))
    with pytest.raises(ValidationError):
        Request(similar_case_id="case_green", image_base64="aA==")
    with pytest.raises(ValidationError):
        Request(visual_filters=["invalid"])


def test_visual_index_does_not_lend_outdated_or_wrong_evidence(index):
    original = index.cases["case_green"].case
    changed = original.model_copy(update={"title": "A different case"})
    fresh = search.EvolinkCaseIndex([changed], "2" * 20)
    assert not fresh.search(Request(visual_filters=["green"])).cases
    assert ids(fresh.search(Request(query_text="different")).cases) == ["case_green"]


def test_natural_language_and_grid_intent_still_require_the_subject(index):
    assert ids(index.search(Request(query_text="帮我找一张关于拿铁的海报模板")).cases) == ["case_drink"]
    assert ids(index.search(Request(query_text="show me a poster featuring a latte")).cases) == ["case_drink"]
    assert not index.search(Request(query_text="日系清新的抹茶饮品海报，留白多一点")).cases
    cards = search.EvolinkCaseIndex([case("case_grid", "3×3 grid")], "1"*20)
    assert ids(cards.search(Request(query_text="九格排版")).cases) == ["case_grid"]


def test_semantic_only_channel_cannot_turn_a_product_into_a_portrait(index, monkeypatch):
    import numpy as np
    # Even a perfect embedding neighbor cannot displace a known subject.
    index.discovery.text[:] = 1 / np.sqrt(384)
    monkeypatch.setattr(case_vectors, "encode_text", lambda _: index.discovery.text[:1])
    assert not index.search(Request(query_text="face cream", related_limit=6)).related_cases
    assert not index.search(Request(query_text="zzqqqqxxx", related_limit=6)).related_cases
    result = index.search(Request(query_text="绿色背景", related_limit=3))
    assert ids(result.related_cases)[0] in ("case_green", "case_twin")
    assert len(result.related_cases) == 1


def test_partial_results_cover_distinct_intents_and_respect_grid_direction():
    cards = [case(f"case_coffee_{i}", "Coffee Poster") for i in range(9)]
    cards += [case("case_food", "Restaurant Menu"), case("case_bad", "Coffee 3×3 grid")]
    index = search.EvolinkCaseIndex(cards, "1"*20)
    assert "case_food" in ids(index.search(Request(query_text="咖啡菜单", related_limit=2)).related_cases)
    assert "case_bad" not in ids(index.search(Request(query_text="咖啡六宫格", related_limit=6)).related_cases)


def test_different_encodings_of_one_sample_are_not_new_designs():
    # Two independently published templates use different sizes of the same picture.
    index = search._structured_index()
    peers = ["case_structured_287", "case_structured_146"]
    rows = [index.discovery.assets[k] for k in peers]
    assert rows[0].digest != rows[1].digest
    for key in peers:
        page = index.search(Request(library="structured", similar_case_id=key))
        assert set(peers).isdisjoint(ids(page.related_cases))
        assert ids(index.search(Request(library="structured", query_text=key)).cases) == [key]
        assert index.discovery.variants(key, lambda k: True) == [next(k for k in peers if k != key)]
        assert not index.discovery.variants(key, lambda k: False)


def test_cross_library_scope_filters_results_not_the_reference(monkeypatch, index):
    # Model files are optional. Give the isolated catalogs real sample rows.
    from app.services.structured_templates import DATA_DIR
    monkeypatch.setenv("V2_SEARCH_INDEX", str(DATA_DIR / discovery.INDEX))
    structured = search._structured_index()
    monkeypatch.setattr(search, "_current_index", lambda: index)
    source = {**structured.discovery.assets, "case_drink": index.discovery.assets["case_drink"]}
    monkeypatch.setattr(discovery, "samples", lambda *args: source)
    results = search.search_evolink_cases(Request(library="structured", similar_case_id="case_drink"))
    assert results.related_cases and all(k.startswith("case_structured_") for k in ids(results.related_cases))
    results = search.search_evolink_cases(Request(library="evolink", similar_case_id="case_structured_144"))
    assert ids(results.related_cases) == ["case_drink"]


def test_incremental_index_only_replaces_complete_changed_snapshots(monkeypatch, tmp_path):
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    rows = [case("case_a", "Bottle"), case("case_b", "Advertisement")]
    data = {"case_a": photo("red"), "case_b": photo("blue")}
    output = tmp_path / "current.npz"
    def build():
        return discovery.build_index(rows, lambda c: data[c.case_id], output, require_models=False)

    assert build() == (2, 2)
    before = output.stat().st_mtime_ns
    assert build() == (2, 0)
    assert output.stat().st_mtime_ns == before
    data["case_b"] = photo("green")
    assert build() == (2, 1)
    assert "green" in discovery.read_samples(output)["case_b"].tags
    previous = output.read_bytes()
    data["case_b"] = photo("yellow")
    def replaced():
        raise RuntimeError("changed")

    with pytest.raises(RuntimeError, match="changed"):
        discovery.build_index(rows, lambda c: data[c.case_id], output, require_models=False, before_publish=replaced)
    assert output.read_bytes() == previous
    data["case_b"] = b"broken"
    with pytest.raises(case_vectors.InvalidSearchImage):
        build()
    assert output.read_bytes() == previous
    rows.pop()
    assert build() == (1, 0)
    assert list(discovery.read_samples(output)) == ["case_a"]


def test_sync_refresh_isolated_from_requests_and_old_catalog_survives_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.workers import resource_sync_worker as worker
    import subprocess

    monkeypatch.delenv("V2_SEARCH_INDEX", raising=False)
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        raise subprocess.CalledProcessError(1, args)
    monkeypatch.setattr(subprocess, "run", run)
    result = SimpleNamespace(status="completed", stats={"adapter": "github_archive"})
    assert worker.refresh_case_discovery(result) == "builder_unavailable"
    for folder, file, _ in case_vectors.WEIGHTS.values():
        (tmp_path / folder).mkdir(exist_ok=True)
        (tmp_path / folder / file).touch()
    result.stats["adapter"] = "github_commit_check"
    assert worker.refresh_case_discovery(result) == "unchanged"
    result.stats["adapter"] = "github_archive"
    assert worker.refresh_case_discovery(result) == "retained"
    assert len(calls) == 1 and str(calls[0][1]).endswith("build_case_search.py")
    monkeypatch.setenv("V2_SEARCH_INDEX", str(tmp_path / "managed.npz"))
    assert worker.refresh_case_discovery(result) == "managed"
    assert len(calls) == 1
