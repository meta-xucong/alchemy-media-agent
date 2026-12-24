"""Only the read-only search index sees sample evidence, never the original template."""
import base64
from dataclasses import replace
from io import BytesIO

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.schemas import EvolinkCaseSearchRequest as Request
from app.services import case_discovery as discovery, evolink_search as search
from test_evolink_case_search import case


def sheet(cols, rows, *, margin=0, gutter=0):
    # Deterministic geometry fixtures. No generated assets or providers.
    image = Image.new("RGB", (480, 360), "white")
    draw = ImageDraw.Draw(image)
    for y in range(rows):
        for x in range(cols):
            def edge(k, n, span):
                return margin + (span - 2 * margin) * k // n
            draw.rectangle((edge(x, cols, 480), edge(y, rows, 360),
                            edge(x+1, cols, 480)-1-gutter, edge(y+1, rows, 360)-1-gutter),
                           fill=("navy" if (x+y) % 2 else "orange"))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def build(tmp_path, monkeypatch, items):
    path = tmp_path / "offline.npz"
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    monkeypatch.setenv("V2_SEARCH_INDEX", str(path))
    photos = {c.case_id: data for c, data in items}
    cards = [c for c, data in items]
    discovery.build_index(cards, lambda c: photos[c.case_id], path, require_models=False)
    return search.EvolinkCaseIndex(cards, "1"*20)


def find(index, query, **options):
    return index.search(Request(query_text=query, **options))


def ids(rows):
    return [row.case_id for row in rows]


@pytest.mark.parametrize("cols,rows,query", [(2, 2, "四宫格"), (3, 2, "六宫格"), (2, 3, "2x3"),
                                             (3, 3, "3x3"), (4, 4, "十六宫格")])
def test_count_requires_the_right_full_frame_even_when_title_promises_it(tmp_path, monkeypatch, cols, rows, query):
    a = case("case_single", f"Single {query} brochure")
    b = case("case_true", f"Product {query} layout")
    index = build(tmp_path, monkeypatch, [(a, sheet(1, 1)), (b, sheet(cols, rows, margin=9, gutter=2))])
    assert ids(find(index, query).cases) == [b.case_id]
    assert ids(find(index, a.title).cases) == [a.case_id]
    assert ids(find(index, a.case_id).cases) == [a.case_id]


def test_actual_orientation_and_side_mentions(tmp_path, monkeypatch):
    single = case("case_stationery", "Stationery collection").model_copy(update={
        "summary": "Accessories include tiny wristwatch icons and a 3x3 pattern on a notebook."})
    wrong = case("case_tall", "Sports layouts", layout="3x2")
    yes = case("case_wide", "Stationery storyboard", layout="3x2")
    index = build(tmp_path, monkeypatch, [(single, sheet(1, 1)), (wrong, sheet(2, 3)), (yes, sheet(3, 2))])
    assert not find(index, "九宫格").cases
    assert not find(index, "手表").cases
    assert ids(find(index, "3x2").cases) == [yes.case_id]
    assert set(ids(find(index, "六宫格").cases)) == {wrong.case_id, yes.case_id}
    assert ids(find(index, "2x3").cases) == [wrong.case_id]
    assert not find(index, "手表", related_limit=3).related_cases


def test_grid_without_count_needs_an_unambiguous_visual_lattice(tmp_path, monkeypatch):
    main = case("case_main", "Travel storyboard")
    extra = case("case_extra", "Travel six-panel grid")
    inner = case("case_inner", "Travel 3x3 Gallery")
    page = Image.new("RGB", (600, 860), "white")
    page.paste(Image.open(BytesIO(sheet(3, 3, gutter=4))), (75, 135))
    draw = ImageDraw.Draw(page)
    for y in (60, 580, 620, 660):
        draw.line((75, y, 450, y), "grey", width=4)
    result = BytesIO()
    page.save(result, "PNG")
    index = build(tmp_path, monkeypatch, [(main, sheet(3, 3)), (extra, sheet(4, 3)),
                                          (inner, result.getvalue())])
    assert set(ids(find(index, "九宫格").cases)) == {main.case_id, inner.case_id}
    assert not find(index, "六宫格").cases


def test_subtype_in_summary_needs_both_an_explicit_and_a_visual_parent(tmp_path, monkeypatch):
    item = case("case_poster", "Tea product poster").model_copy(update={"summary": "A matcha drink."})
    raw = sheet(1, 1)
    original = build(tmp_path, monkeypatch, [(item, raw)])
    assert not find(original, "抹茶").cases
    row = original.discovery.assets[item.case_id]
    monkeypatch.setattr(discovery, "samples", lambda *_: {
        item.case_id: replace(row, subjects=frozenset({"subject.tea"}))})
    index = search.EvolinkCaseIndex([item], "3"*20)
    assert ids(find(index, "抹茶").cases) == [item.case_id]
    assert not find(index, "奶茶").cases


def test_cross_subject_candidate_needs_verified_grid_and_both_visual_cues(tmp_path, monkeypatch):
    rows = [case("case_related", "Pet storyboard"), case("case_false", "Furniture grid"),
            case("case_other", "Cat portrait")]
    original = build(tmp_path, monkeypatch, list(zip(rows, [sheet(3, 3), sheet(3, 3, gutter=5), sheet(1, 1)])))
    samples = {key: replace(row, subjects=frozenset({"subject.cat", "subject.pet"}))
               for key, row in original.discovery.assets.items()}
    monkeypatch.setattr(discovery, "samples", lambda *_: samples)
    index = search.EvolinkCaseIndex(rows, "8" * 20)
    result = find(index, "猫九宫格", related_limit=5)
    assert result.total == 0 and not result.cases
    assert ids(result.related_cases) == ["case_related", "case_other"]
    assert not find(index, "狗九宫格", related_limit=5).related_cases
    assert ids(find(index, "猫六宫格", related_limit=5).related_cases) == ["case_other"]


def test_missing_combination_prioritizes_required_design_over_subject(monkeypatch, tmp_path):
    # A format describes what the user will select. A picture of its subject
    # alone cannot outrank the format, even with many identical keyword hits.
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    catalog = [case("case_subject", "Luxury Chocolate Ad Poster"),
               case("case_document", "Lunch Menu"), case("case_city", "City Landmark Photography"),
               case("case_guide", "Resort Map")]
    index = search.EvolinkCaseIndex(catalog, "1"*20)
    for query, target in [("巧克力菜单", "case_document"), ("city map", "case_guide")]:
        page = find(index, query, related_limit=2)
        assert not page.cases and not page.total and not page.facets
        assert ids(page.related_cases)[0] == target


def test_duplicate_picture_prefers_supported_caption_without_changing_selection(tmp_path, monkeypatch):
    first = case("case_a", "Elegant Lamp Product")
    second = case("case_b", "Colorful Shoes Campaign")
    raw = sheet(1, 1)
    original = build(tmp_path, monkeypatch, [(first, raw), (second, raw)])
    rows = original.discovery.assets
    samples = {first.case_id: replace(rows[first.case_id], title_fit=0.2),
               second.case_id: replace(rows[second.case_id], title_fit=4.8, subjects=frozenset({"subject.shoe"}))}
    monkeypatch.setattr(discovery, "samples", lambda *_: samples)
    index = search.EvolinkCaseIndex([first, second], "2"*20)
    assert not find(index, "灯具").cases
    assert not find(index, "lamp poster", related_limit=6).related_cases
    assert ids(find(index, "鞋").cases) == [second.case_id]
    assert ids(find(index, first.title).cases) == [first.case_id]
    assert ids(find(index, first.case_id).cases) == [first.case_id]
    assert find(index, "").total == 2
    photo = find(index, "", image_base64=base64.b64encode(raw).decode())
    assert ids(photo.related_cases) == [second.case_id]
    assert ids(photo.first_match_variants) == [first.case_id]
    assert not find(index, "", similar_case_id=second.case_id).related_cases
    assert index.cases[first.case_id].case is first
    assert first.raw_prompt == "Elegant Lamp Product"


def test_no_change_export_keeps_caption_and_subject_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "DATA_DIR", tmp_path)
    monkeypatch.setattr(discovery, "translations", lambda: {})
    card = case("case_stable", "Studio portrait")
    raw = sheet(2, 3)
    monkeypatch.setattr(discovery.vectors, "encode_vision", lambda _: np.ones(512, dtype=np.float32))
    monkeypatch.setattr(discovery.vectors, "encode_text", lambda texts, labels=False:
                        np.ones((len(texts), 512 if labels else 384), dtype=np.float32))
    calls = []

    def calibrate(vision, captions):
        calls.append(vision)
        return [(frozenset({"subject.portrait"}), 2.5)]

    monkeypatch.setattr(discovery.evidence, "calibrate", calibrate)
    bundle, exported = tmp_path / discovery.INDEX, tmp_path / "published.npz"
    assert discovery.build_index([card], lambda _: raw, bundle) == (1, 1)
    assert discovery.build_index([card], lambda _: raw, exported) == (1, 0)
    assert len(calls) == 1
    row = discovery.read_samples(exported)[card.case_id]
    assert row.subjects == {"subject.portrait"} and row.title_fit == 2.5


def test_legacy_index_prefers_signature_checked_bundle_until_rebuild(tmp_path, monkeypatch):
    legacy = tmp_path / "case_search_v1.npz"
    np.savez(legacy, version="clip-minilm-appearance-v1")
    monkeypatch.setenv("V2_SEARCH_INDEX", str(legacy))
    monkeypatch.setenv("V2_SEARCH_MODELS", str(tmp_path))
    assets = discovery.samples(*discovery.index_stamp())
    assert assets["case_structured_532"].grid == "2x3"
    other = case("case_fake", "Journal layout")
    assert not search.EvolinkCaseIndex([other], "a" * 20).discovery.assets
    discovery.build_index([other], lambda _: sheet(2, 3), legacy, require_models=False)
    assert discovery.read_samples(legacy)[other.case_id].grid == "2x3"


def test_compatible_captions_are_not_mutually_exclusive(tmp_path, monkeypatch):
    rows = [case("case_a", "Sneaker ad"), case("case_b", "Editorial shoe poster")]
    original = build(tmp_path, monkeypatch, [(row, sheet(1, 1)) for row in rows])
    samples = {key: replace(row, title_fit=score, subjects=frozenset({"subject.shoe"}))
               for (key, row), score in zip(original.discovery.assets.items(), (0.5, 4.0))}
    monkeypatch.setattr(discovery, "samples", lambda *_: samples)
    index = search.EvolinkCaseIndex(rows, "4" * 20)
    assert set(ids(find(index, "鞋").cases)) == {"case_a", "case_b"}


def test_published_visual_evidence_on_previous_counterexamples(monkeypatch):
    # Snapshot fixtures only. Use the actual precomputed features, no model
    # download, filesystem gallery or creative run required.
    rows = discovery.read_samples(discovery.DATA_DIR / discovery.INDEX)
    prefix = "case_github_evolinkai_"
    for suffix in ("ui_0196_37b6cf", "ui_0176_a39d71"):
        assert rows[prefix + suffix].grid == "3x3"
    for suffix in ("portrait_0131_a75294", "portrait_0011_3a9ef5", "poster_0003_0dc752",
                   "ecommerce_0116_d9be65", "ui_0165_500356"):
        assert rows[prefix + suffix].grid != "3x3"
    assert rows[prefix + "ui_0173_3ff3bd"].grid == "3x2"
    assert rows[prefix + "poster_0279_e00c52"].grid not in {"2x3", "3x2"}
    for number in (184, 235, 302):
        assert rows[f"case_structured_{number}"].grid == "3x3"
    for number in (204, 400, 496, 532):
        assert rows[f"case_structured_{number}"].grid == "2x3"
    assert "subject.coffee" not in rows[prefix + "poster_0281_b67daa"].subjects
    fixtures = {
        "poster_0170_230cb5": "Iced Coffee Product Infographic",
        "ad_creative_0170_ac05bf": "Urban fruit juice ad poster",
        "ui_0130_56a9eb": "Annotated Coffee Table Mood Board",
        "ui_0108_47a1b4": "Anime Girl and Man Date Photo Collage",
    }
    cards = [case(prefix + suffix, name) for suffix, name in fixtures.items()]
    monkeypatch.setattr(discovery, "samples", lambda *_: {
        x.case_id: replace(rows[x.case_id], signature=discovery.fingerprint(x)) for x in cards})
    index = search.EvolinkCaseIndex(cards, "f"*20)
    assert not find(index, "咖啡").cases
    assert len(index.discovery.conflicts) == 2
    for card in cards:
        assert ids(find(index, card.case_id).cases) == [card.case_id]
