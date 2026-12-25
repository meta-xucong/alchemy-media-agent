"""Search-only recall. Generated prompts and selected template records stay untouched."""
from dataclasses import replace

import pytest

from app.services import case_discovery as discovery, evolink_search as search
from test_evolink_case_search import case
from test_search_sample_evidence import build, find, ids, sheet


def grounded(tmp_path, monkeypatch, *records):
    cards = [card for card, _ in records]
    data = [(card, sheet(1, 1, margin=i * 15)) for i, card in enumerate(cards)]
    index = build(tmp_path, monkeypatch, data)
    assets = {c.case_id: replace(index.discovery.assets[c.case_id], subjects=frozenset(subjects))
              for c, subjects in records}
    monkeypatch.setattr(discovery, "samples", lambda *_: assets)
    return search.EvolinkCaseIndex(cards, "1" * 20)


@pytest.mark.parametrize("parent,child,zh", [
    ("coffee", "latte", "咖啡"), ("pet", "cat", "宠物"), ("beverage", "coffee", "饮品"),
])
def test_contextual_relations_only_suggest_with_support_for_both(tmp_path, monkeypatch, parent, child, zh):
    both = {"subject." + parent, "subject." + child}
    candidate = case("case_hit", child + " poster")
    index = grounded(tmp_path, monkeypatch,
                     (candidate, both), (case("case_wrong", "Lamp ad"), both),
                     (case("case_weak", child + " portrait"), {"subject." + child}))
    for query in (parent, zh):
        page = find(index, query, related_limit=5)
        assert not page.cases and not page.total and not page.facets
        assert ids(page.related_cases) == ["case_hit"]
        assert not find(index, query).related_cases
        assert not find(index, query, facet="unknown", related_limit=5).related_cases
    assert index.cases["case_hit"].case is candidate
    assert not find(index, parent + " menu", related_limit=3).related_cases


def test_no_reclassification_of_qualified_variants_or_other_formats(tmp_path, monkeypatch):
    both = {"subject.coffee", "subject.latte"}
    index = grounded(tmp_path, monkeypatch,
                     (case("case_matcha", "抹茶拿铁海报"), both),
                     (case("case_tea", "Tea latte poster"), both),
                     (case("case_coffee", "Coffee poster"), both))
    assert not find(index, "咖啡", related_limit=5).related_cases
    assert ids(find(index, "抹茶拿铁").cases) == ["case_matcha"]
    assert not find(index, "coffee menu", related_limit=6).related_cases
    assert not find(index, "latte", related_limit=6).related_cases


def test_conflicting_topic_cannot_reenter_through_visual_grid(tmp_path, monkeypatch):
    card = case("case_tea", "Matcha latte grid")
    original = build(tmp_path, monkeypatch, [(card, sheet(3, 3))])
    sample = original.discovery.assets[card.case_id]
    monkeypatch.setattr(discovery, "samples", lambda *_: {
        card.case_id: replace(sample, subjects=frozenset({"subject.coffee", "subject.latte"}))})
    index = search.EvolinkCaseIndex([card], "f"*20)
    assert ids(find(index, "抹茶九宫格").cases) == [card.case_id]
    assert not find(index, "coffee 3x3", related_limit=3).related_cases


def test_catalog_layout_can_be_in_the_body_but_needs_independent_evidence(tmp_path, monkeypatch):
    itemized = "Menu photo grid showing dishes. Names and prices for each dish."
    doc = case("case_flyer", "Delivery flyer", subject="character").model_copy(update={"raw_prompt": itemized})
    tags = {"subject.menu"}
    index = grounded(tmp_path, monkeypatch,
                     (doc, tags),
                     (case("case_a", "Lunch menu makeover", layout="One dish and its price"), tags),
                     (case("case_nav", "App navigation menu", category="ui"), tags),
                     (case("case_ref", "Portrait", subject="woman").model_copy(
                         update={"raw_prompt": "A menu board in the background with names and prices."}), tags),
                     (case("case_wrong", "Design flyer", subject="portrait").model_copy(
                         update={"raw_prompt": itemized}), {"subject.portrait"}))
    for word in ("菜单", "menu"):
        assert ids(find(index, word).cases) == ["case_flyer", "case_a"]
    for phrase in ("咖啡菜单", "chocolate menu", "饮品价目表", "café price list"):
        page = find(index, phrase, related_limit=5)
        assert not page.total and not page.facets
        assert ids(page.related_cases)[0] == "case_flyer"
    assert ids(find(index, "App navigation menu").cases) == ["case_nav"]
    assert ids(find(index, doc.case_id).cases) == [doc.case_id]
    assert index.cases[doc.case_id].case is doc


def test_unambiguous_subtypes_recall_only_in_parent_direction():
    index = search.EvolinkCaseIndex([case("case_dress", "Dress poster"), case("case_sofa", "沙发"),
                                     case("case_w", "Watermelon"), case("case_fruit", "水果")], "a" * 20)
    for parent, child in [("服装", "case_dress"), ("furniture", "case_sofa"), ("水果", "case_w")]:
        assert child in ids(find(index, parent).cases)
    assert ids(find(index, "西瓜").cases) == ["case_w"]
    assert not find(index, "卫衣").cases


def test_layout_request_beats_terms_about_content_and_secondary_subjects(tmp_path, monkeypatch):
    first = case("case_a", "Service price list")
    second = case("case_b", "Salon price list")
    index = grounded(tmp_path, monkeypatch,
                     (first, set()), (second, set()),
                     (case("case_content", "Product styling portrait"), set()),
                     (case("case_drink", "Coffee poster"), {"subject.coffee", "subject.beverage"}))
    assets = index.discovery.assets.copy()
    assets["case_b"] = replace(assets["case_b"], tags=frozenset({"handwritten"}))
    monkeypatch.setattr(discovery, "samples", lambda *_: assets)
    index = search.EvolinkCaseIndex([v.case for v in index.cases.values()], "1"*20)
    for query in ("手写服务价目表", "price list with hand lettering", "hand-lettered price list"):
        page = find(index, query, related_limit=3)
        assert ids(page.related_cases) == ["case_b", "case_a"]
    for query in ("把商品名称和价格做个排版", "product names and prices", "用菜品和价格做一个排版"):
        page = find(index, query, related_limit=5)
        assert page.total == 0 and set(ids(page.related_cases)) == {"case_a", "case_b"}
    assert not find(index, "抹茶饮品", related_limit=5).related_cases
    assert not find(index, "product portrait", related_limit=5).related_cases
