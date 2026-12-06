import pytest

from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.schemas import EvolinkCaseSearchRequest, PromptCase
from app.services.evolink_search import CaseSearchCursorError, EvolinkCaseIndex


def case(name, title, *, subject="", layout="", provider=EVOLINKAI_PROVIDER_ID, active=True, category="poster"):
    return PromptCase(case_id=name, provider_id=provider, title=title, category=category,
                      source_url="https://example.test/case", index_version="fixture-1",
                      raw_prompt=title, prompt_atoms={"subject": subject},
                      visual_features={"composition_type": layout}, is_active=active)


@pytest.fixture
def cases():
    return [
        case("case_matcha", "Matcha Granola Ad Poster", subject="Granola with matcha"),
        case("case_drink", "Watermelon Lime Beverage Ad Poster", subject="Watermelon drink"),
        case("case_person", "Matcha Goddess Beauty Portrait", subject="Matcha"),
        case("case_grain", "E-commerce Main Image - Premium Grain Powder Ad Board",
             subject="grain powder", layout="multi_panel", category="ecommerce"),
        case("case_grain_single", "Grain Powder Main Image", subject="grain powder", category="ecommerce"),
        case("case_perfume", "Luxury Perfume Product Main Image", subject="perfume", category="ecommerce"),
        case("case_other_provider", "Matcha Granola Ad Poster", provider="other"),
        case("case_structured_example", "Matcha Granola Ad Poster"),
        case("case_retired", "Matcha Granola Ad Poster", active=False),
    ]


def query(cases, text, **kwargs):
    index = EvolinkCaseIndex(cases, "1" * 20)
    return index.search(EvolinkCaseSearchRequest(query_text=text, **kwargs))


@pytest.mark.parametrize(("text", "expected"), [
    (" ＭＡＴＣＨＡ Granola  Ad Poster ", "case_matcha"),
    ("CASE_GRAIN", "case_grain"),
    ("抹茶麦片广告海报", "case_matcha"),
    ("抹茶", "case_matcha"),
    ("谷物粉 多区块 电商主图", "case_grain"),
    ("granolla", "case_matcha"),
])
def test_named_and_bilingual_search(cases, text, expected):
    matches = query(cases, text)
    assert matches.cases[0].case_id == expected
    assert {"case_other_provider", "case_structured_example", "case_retired"}.isdisjoint(
        item.case_id for item in matches.cases
    )
    assert matches.cases[0].why_selected


def test_only_evidence_for_the_requested_subject_qualifies(cases):
    ids = [item.case_id for item in query(cases, "抹茶麦片广告海报").cases]
    assert ids == ["case_matcha"]
    assert "case_perfume" not in [item.case_id for item in query(cases, "谷物粉 多区块 电商主图").cases]
    assert query(cases, "完全不存在的钻井装置zhzz").cases == []
    assert query(cases, "case_structured_example").cases == []
    assert query(cases, "case_fake_ecommerce").cases == []


def test_chinese_literal_without_a_glossary_entry_is_searchable(cases):
    cases.append(case("case_pottery", "青花瓷茶罐", subject="青花瓷茶罐"))
    assert query(cases, "青花瓷").cases[0].case_id == "case_pottery"


def test_pagination_facets_and_cursor_stay_on_the_same_scope(cases):
    index = EvolinkCaseIndex(cases, "1" * 20)
    first = index.search(EvolinkCaseSearchRequest(query_text="海报", limit=1))
    next_page = index.search(EvolinkCaseSearchRequest(query_text="海报", limit=1, cursor=first.next_cursor))
    whole = index.search(EvolinkCaseSearchRequest(query_text="海报"))
    assert first.has_more and next_page.index_version == first.index_version
    assert first.total == next_page.total == len(whole.cases)
    assert first.cases + next_page.cases == whole.cases[:2]
    cursor = next_page.next_cursor
    paged = first.cases + next_page.cases
    while cursor:
        page = index.search(EvolinkCaseSearchRequest(query_text="海报", limit=1, cursor=cursor))
        paged += page.cases
        cursor = page.next_cursor
    assert paged == whole.cases
    assert first.facets == next_page.facets
    filtered = index.search(EvolinkCaseSearchRequest(query_text="主图", facet="ecommerce", limit=2))
    assert filtered.total >= 2 and all(item.category == "ecommerce" for item in filtered.cases)
    with pytest.raises(CaseSearchCursorError) as wrong_scope:
        index.search(EvolinkCaseSearchRequest(query_text="主图", cursor=first.next_cursor))
    assert not wrong_scope.value.stale
    with pytest.raises(CaseSearchCursorError) as stale:
        EvolinkCaseIndex(cases, "2" * 20).search(EvolinkCaseSearchRequest(query_text="海报", cursor=first.next_cursor))
    assert stale.value.stale
