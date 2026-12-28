"""Public V2 card localization must never edit search evidence or machine values."""
from copy import deepcopy
import json
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.schemas import EvolinkCaseSearchResponse, PromptCaseSummary
from app.services.structured_templates import CASE_PREFIX, DATA_DIR, structured_template_catalog


SAMPLES = [
    ("0185_e7e0d7", "亚麻肌理杂志海报"),
    ("0177_007c39", "抹茶燕麦脆广告"),
    ("0145_05a4ce", "Nike霓虹运动海报"),
    ("0131_a142c3", "奢品风趣味广告"),
    ("0167_45d4d7", "水母主题家居海报"),
    ("0193_a5b445", "SPLASH液态标志海报"),
]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "_require_veyra_user_if_enabled", lambda *args: None)
    monkeypatch.setattr(main, "_template_response_cache", main.OrderedDict())
    return TestClient(main.app)


def sample(suffix="0167_45d4d7"):
    return PromptCaseSummary(
        case_id="case_github_evolinkai_ad_creative_" + suffix, title="Source title", category="ad-creative",
        summary='{"type":"pastel lifestyle", "prompt":"GPT Image 2 on ChatGPT"}',
        style_tags=["premium", "cinematic", "studio-lighting", "minimal"],
        use_case_tags=["ad-creative", "premium"], preview_url="/sample", score=0.75,
    )


def test_published_search_snapshot_has_real_chinese_copy_for_every_ordinary_case():
    data = json.loads((DATA_DIR / "case_cards_zh.json").read_text(encoding="utf-8"))
    with np.load(DATA_DIR / "case_search_v2.npz", allow_pickle=False) as snapshot:
        ordinary = {key for key in snapshot["keys"] if not key.startswith(CASE_PREFIX)}
    assert ordinary and not ordinary.difference(data["cards"])
    for title, summary in data["cards"].values():
        for text in (title, summary):
            assert re.search("[一-龥]", text)
            assert not re.search(r"[{}<>]|https?://|PROMPT|ChatGPT", text)


def test_localized_search_covers_all_card_lists_without_mutating_results(client, monkeypatch):
    result = EvolinkCaseSearchResponse(
        cases=[sample(s) for s, _ in SAMPLES], related_cases=[sample()], first_match_variants=[sample()],
        facets=[{"value": "cinematic", "count": 6}], total=6, next_cursor="unchanged", has_more=True,
        ranking_explanation="unchanged", index_version="index-1",
    )
    original = result.model_dump(mode="json")
    monkeypatch.setattr(main, "search_evolink_cases", lambda _: result)
    monkeypatch.setattr(main, "search_lead_card", lambda *_: {"case_id": "first", "webp": "unchanged"})
    url = "/api/v2/prompt-cases/search"
    body = {"query_text": "stationery", "limit": 6}
    res = client.post(url + "?lang=zh-CN", json=body, headers={"X-Alchemy-Search-Card": "card-v1"})
    page = res.json()
    assert page.pop("lead_card")["webp"] == "unchanged"
    assert "v2_total" in res.headers["server-timing"]
    assert page["facets"][0].pop("label") == "电影感"
    assert [r["display"]["title"] for r in page["cases"]] == [t for _, t in SAMPLES]
    for key in ("cases", "related_cases", "first_match_variants"):
        for row in page[key]:
            card = row.pop("display")
            assert card["tags"] == ["高级质感", "电影感", "棚拍布光", "极简", "广告创意"]
            assert card["category"] == "广告创意"
            assert re.search("[一-龥]", card["summary"]) and "{" not in card["summary"]
    assert page == original == result.model_dump(mode="json")
    assert client.post(url, json=body).json() == original
    assert client.post(url + "?lang=en", json=body).json() == original
    more = client.post(url + "?lang=zh", json={**body, "cursor": "unchanged"}).json()
    assert more["cases"][4]["display"]["title"] == SAMPLES[4][1] and "lead_card" not in more


def test_page_index_and_detail_keep_ids_cache_and_raw_prompts(client, monkeypatch):
    row = sample()
    detail = {**row.model_dump(), "raw_prompt": "Original {prompt}"}
    index = {"categories": [{"value": "ecommerce", "count": 1}], "style_tags": [{"value": "minimal", "count": 2}]}
    monkeypatch.setattr(main.repository, "get_active_index_version", lambda: "snapshot")
    monkeypatch.setattr(main, "list_templates", lambda **kw: [row])
    monkeypatch.setattr(main, "get_prompt_case", lambda _: detail)
    monkeypatch.setattr(main.case_intelligence, "list_templates_page", lambda **kw: {"items": [row], "next_cursor": "24"})
    monkeypatch.setattr(main.case_intelligence, "list_template_index", lambda: index)
    url = "/api/v2/templates/page"
    raw = client.get(url)
    zh = client.get(url + "?lang=zh-CN", headers={"If-None-Match": raw.headers["etag"]})
    assert zh.status_code == 200 and zh.headers["etag"] != raw.headers["etag"]
    assert zh.json()["next_cursor"] == "24"
    assert client.get(url + "?lang=zh-Hans", headers={"If-None-Match": zh.headers["etag"]}).status_code == 304
    assert client.get(url).content == raw.content
    card = zh.json()["items"][0]["display"]
    assert card["title"] == "水母主题家居海报"
    assert client.get("/api/v2/templates?lang=zh-CN").json()["templates"][0]["display"] == card
    case = client.get("/api/v2/prompt-cases/" + row.case_id + "?lang=zh-CN").json()
    assert case.pop("display") == card and case == detail
    result = client.get("/api/v2/templates/index?lang=zh").json()
    assert result["categories"][0] == {"value": "ecommerce", "label": "电商主图", "count": 1}
    assert result["style_tags"][0]["label"] == "极简"
    assert client.get("/api/v2/templates/index").json() == index


def test_structured_cards_use_authored_descriptions(client, monkeypatch):
    monkeypatch.setattr(main, "grid_urls", lambda *_: {})
    monkeypatch.setattr(main, "gallery_revision", lambda *_: "test")
    before = deepcopy(structured_template_catalog())
    zh = client.get("/api/v2/structured-templates?lang=zh-CN").json()
    for group in zh["groups"]:
        for row in group["cases"]:
            card = row.pop("display")
            assert card["title"] == row["title"] and card["summary"] == row["purpose"]
            assert card["tags"] and all(re.search("[一-龥]", t) for t in card["tags"])
    assert before == zh == structured_template_catalog()


def test_new_case_never_uses_prompt_fragments_as_copy(client, monkeypatch):
    row = sample().model_copy(update={"case_id": "future", "style_tags": ["new-value"], "use_case_tags": []})
    monkeypatch.setattr(main, "list_templates", lambda **kw: [row])
    result = client.get("/api/v2/templates?lang=zh-CN").json()["templates"][0]
    assert result["summary"] == row.summary
    assert all(re.search("[一-龥]", result["display"][key]) for key in ("title", "summary"))
    assert "GPT Image" not in str(result["display"]) and "new-value" not in str(result["display"])
