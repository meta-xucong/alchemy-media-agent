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
        case("case_person", "Matcha Goddess Beauty Portrait", subject="Matcha", category="portrait"),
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


def test_combined_search_does_not_relax_unmatched_constraints(cases):
    cases += [
        case("case_latte", "Latte Art Storyboard", category="storyboard"),
        case("case_minimal", "Minimal Studio", category="portrait"),
        case("case_minposter", "Minimal Matcha Poster"),
        case("case_coffee", "Coffee Product Shot", category="ecommerce"),
        case("case_film", "Coffee Storyboard", category="storyboard"),
    ]
    def ids(text):
        return {c.case_id for c in query(cases, text).cases}
    for text in ("抹茶拿铁", "抹茶六宫格", "咖啡菜单", "咖啡九宫格", "不存在的海报", "海报zzzxxy"):
        assert not ids(text), text
    assert ids("极简海报") == ids("极简") & ids("海报") == {"case_minposter"}
    assert ids("咖啡分镜") == {"case_film"}
    assert ids("抹茶海报") == {"case_matcha", "case_minposter"}
    cases.append(case("case_both", "Iced Matcha Latte Poster"))
    assert ids("抹茶拿铁") == ids("matcha latte") == {"case_both"}


def test_bilingual_subjects_and_composites_are_not_independent_english_words():
    cases = [case("case_oil", "Floral Serum Product Shot"),
             case("case_cream", "Facial Cream Ad"), case("case_gloss", "Lipstick Ad"),
             case("case_person", "Face portrait on cream paper"), case("case_food", "Ice Cream Ad")]
    for zh, en, key in [("精华液", "serum", "case_oil"), ("面霜", "face cream", "case_cream"),
                        ("口红", "lipstick", "case_gloss"), ("人物", "portrait", "case_person")]:
        for text in [zh, en]:
            assert [row.case_id for row in query(cases, text).cases] == [key]


def test_layout_evidence_in_descriptions_counts_without_treating_aspect_or_pixels_as_a_grid():
    cases = [
        case("case_grid", "Coffee Storyboard").model_copy(update={
            "summary": "A storyboard in a 3x3 grid, nine 16:9 panels.", "raw_prompt": "Coffee"}),
        case("case_six", "Coffee Campaign").model_copy(update={"raw_prompt": "3x2 grid (6 frames)"}),
        case("case_sheet", "Weightless Morning Storyboard").model_copy(update={"summary": "A cinematic 6-panel storyboard sheet."}),
        case("case_no", "Coffee portrait", layout="16-panel, 3:2 aspect, 1024x1536"),
        case("case_sixteen", "十六格动作设定", layout="4×4"),
    ]
    for q in ["九宫格", "3x3", "3×3", "3 X 3", "3*3", "咖啡 九宮格"]:
        assert [c.case_id for c in query(cases, q).cases] == ["case_grid"], q
    assert {c.case_id for c in query(cases, "六宫格").cases} == {"case_sheet", "case_six"}
    assert [c.case_id for c in query(cases, "咖啡六宫格").cases] == ["case_six"]
    assert [c.case_id for c in query(cases, "十六格").cases] == ["case_sixteen", "case_no"]


def test_aspect_ratio_is_not_a_panel_count_and_rectangular_grid_order_matters():
    cases = [
        case("case_generic", "Morning").model_copy(update={"summary": "A 6-panel sheet of widescreen 16:9 panels."}),
        case("case_wide", "Three columns", layout="3×2 grid"),
        case("case_tall", "Two columns", layout="两列三行"),
        case("case_aspect", "Portrait", layout="4：6 panels, 第九格, 3:2 banner"),
    ]
    def found(text):
        return {c.case_id for c in query(cases, text).cases}
    assert found("六宫格") == {"case_generic", "case_wide", "case_tall"}
    assert found("3x2") == found("两行三列") == {"case_wide"}
    assert found("2 × 3") == found("三行两列") == {"case_tall"}
    assert not found("九宫格")


def test_structured_scope_titles_id_facets_and_selection_do_not_change_the_legacy_library():
    from app.services.evolink_search import search_evolink_cases
    from app.services.structured_templates import get_structured_case

    def find(text, **options):
        return search_evolink_cases(EvolinkCaseSearchRequest(library="structured", query_text=text, **options))

    for name in ["#52", "case_structured_52", "CASE_STRUCTURED_52"]:
        assert [r.case_id for r in find(name).cases] == ["case_structured_52"]
    assert not find("#99999").cases
    for text in ["山脊人像", "山脊 人像", "Cloud balloon ridge travel portrait"]:
        assert find(text).cases[0].case_id == "case_structured_529"
    for joined, split, expected in [("电商主图", "电商 主图", 519), ("产品海报", "产品 海报", 441),
                                    ("香水海报", "香水 海报", 367)]:
        matches = find(joined, limit=1000).cases
        assert matches == find(split, limit=1000).cases
        assert f"case_structured_{expected}" in {r.case_id for r in matches}
    assert find("面霜").cases[0].case_id == "case_structured_144"
    assert "case_structured_125" not in {r.case_id for r in find("产品海报", limit=1000).cases}
    assert "case_structured_347" not in {r.case_id for r in find("六宫格").cases}
    assert "case_structured_136" not in {r.case_id for r in find("菜单").cases}
    result = find("六宫格柠檬饮料微缩广告", facet="product-commerce-visual")
    assert result.cases[0].case_id == "case_structured_532"
    assert not find("#532", facet="poster-layout-system").cases
    assert get_structured_case(result.cases[0].case_id).title == result.cases[0].title
    first = find("海报", limit=2)
    assert first.total > 2 and first.next_cursor
    second = find("海报", limit=2, cursor=first.next_cursor)
    assert first.cases + second.cases == find("海报", limit=4).cases
    with pytest.raises(CaseSearchCursorError):
        search_evolink_cases(EvolinkCaseSearchRequest(query_text="海报", library="all", cursor=first.next_cursor))


def test_all_structured_titles_round_trip_in_both_locales():
    from app.services.evolink_search import search_evolink_cases
    from app.services.structured_templates import DATA_DIR, structured_template_catalog
    import json
    titles = json.loads((DATA_DIR / "search_titles_en.json").read_text(encoding="utf-8"))
    for group in structured_template_catalog()["groups"]:
        for item in group["cases"]:
            for text in (item["title"], titles[item["title"]], f'#{item["source_id"]}'):
                page = search_evolink_cases(EvolinkCaseSearchRequest(library="structured", query_text=text))
                assert item["case_id"] in {row.case_id for row in page.cases if row.score == 1}, text
