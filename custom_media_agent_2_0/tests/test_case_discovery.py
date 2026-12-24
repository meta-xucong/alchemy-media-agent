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
    assert "case_other" not in ids(page.related_cases)
    assert not index.search(Request(similar_case_id="case_other")).related_cases
    result = index.search(Request(similar_case_id="case_green", facet="poster"))
    assert ids(result.related_cases) == ["case_drink"]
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
