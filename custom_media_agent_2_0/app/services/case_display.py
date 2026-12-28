"""Opt-in Chinese catalog copy. Never feed display values back into the case index."""
from __future__ import annotations

from functools import lru_cache
import json

from app.services.structured_templates import CASE_PREFIX, DATA_DIR, get_structured_case, structured_template_catalog


def chinese_cards(lang: str) -> bool:
    return lang.strip().lower().replace("_", "-") in {"zh", "zh-cn", "zh-hans", "zh-hans-cn"}


@lru_cache(maxsize=1)
def _copy() -> dict:
    return json.loads((DATA_DIR / "case_cards_zh.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _group_labels() -> dict[str, str]:
    return {group["id"]: group["title"] for group in structured_template_catalog()["groups"]}


def _label(value: str, *, category: bool = False) -> str:
    copy = _copy()
    if not category and value in copy["tags"]:
        return copy["tags"][value]
    return copy["categories"].get(value) or copy["tags"].get(value, "")


def localized_case(case) -> dict:
    row = case if isinstance(case, dict) else case.model_dump(mode="json")
    case_id = row["case_id"]
    # Structured gallery rows omit their group's tags. Use the same published
    # record as search and detail, never parse a raw prompt for presentation.
    structured = get_structured_case(case_id) if case_id.startswith(CASE_PREFIX) else None
    category = _label(structured.category if structured else row.get("category", ""), category=True) or "视觉模板"
    styles = structured.style_tags if structured else row.get("style_tags", [])
    uses = structured.use_case_tags if structured else row.get("use_case_tags", [])
    tags = list(dict.fromkeys(label for value in (*styles, *uses) if (label := _label(value))))
    if structured:
        title, summary = structured.title, structured.summary
    else:
        # New imports can precede editorial copy. Prompt fragments and JSON
        # are not descriptions, even when they happen to contain Chinese.
        title, summary = _copy()["cards"].get(case_id) or (
            f"{tags[0] if tags and tags[0] != category else ''}{category}",
            f"参考样图的构图与配色，制作{category}",
        )
    return {**row, "display": {"title": title, "summary": summary, "tags": tags or [category], "category": category}}


def localized_catalog(payload: dict) -> dict:
    result = dict(payload)
    for key in ("templates", "items", "cases", "related_cases", "first_match_variants"):
        if key in payload:
            result[key] = [localized_case(case) for case in payload[key]]
    if "groups" in payload:
        result["groups"] = [
            {**group, "cases": [localized_case(case) for case in group["cases"]]}
            for group in payload["groups"]
        ]
    for key in ("categories", "style_tags", "use_case_tags", "facets"):
        if key in payload:
            result[key] = [
                {**facet, "label": _label(facet["value"], category=key == "categories")
                 or _group_labels().get(facet["value"], facet["value"])}
                for facet in payload[key]
            ]
    return result
