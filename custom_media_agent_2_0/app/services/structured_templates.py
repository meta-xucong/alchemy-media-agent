"""Curated V2 templates with Alchemy-authored layout examples."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas import LicensePolicy, PromptCase

CASE_PREFIX = "case_structured_"
PROVIDER_ID = "alchemy_structured_templates"
DATA_DIR = Path(__file__).resolve().parents[2] / "provider_data"
TEMPLATE_DATA = DATA_DIR / "structured_templates.json"
REFERENCE_DATA = DATA_DIR / "structured_case_references.json"
SOURCE_REPO = "meta-xucong/awesome-gpt-image-2"
SOURCE_REVISION = "0999cbfa1f860086db384602ee5ee5485671cb58"
SOURCE_TAG = "alchemy-source-0999cbfa1f86"


def _source_url(source_id: int) -> str:
    part = 1 if source_id <= 165 else 2
    return f"https://github.com/{SOURCE_REPO}/blob/{SOURCE_TAG}/docs/gallery-part-{part}.md#case-{source_id}"


@lru_cache(maxsize=1)
def structured_case_references() -> dict[str, Any]:
    data = json.loads(REFERENCE_DATA.read_text(encoding="utf-8"))
    references = [
        {**case, "source_url": _source_url(case["source_id"])}
        for case in data["cases"]
    ]
    return {"index_version": data["index_version"], "total": len(references), "cases": references}


@lru_cache(maxsize=1)
def _catalog() -> tuple[dict[str, Any], dict[str, PromptCase]]:
    data = json.loads(TEMPLATE_DATA.read_text(encoding="utf-8"))
    index_version = data["index_version"]
    records: dict[str, PromptCase] = {}
    groups = []
    for group in data["groups"]:
        published = []
        for card in group["cases"]:
            if card["rights"] != "alchemy_original_layout":
                continue
            upstream_id = card["upstream_id"]
            case_id = f"{CASE_PREFIX}{upstream_id}"
            source_url = _source_url(upstream_id)
            regions = [
                {"position": _position(region), "role": region["role"]}
                for region in card["regions"]
            ]
            raw_prompt = json.dumps({
                "purpose": card["purpose"],
                "layout": {"sections": regions},
                "replaceable_content": card["replaceable"],
                "finish": card["finish"],
            }, ensure_ascii=False)
            records[case_id] = PromptCase(
                case_id=case_id,
                index_version=index_version,
                provider_id=PROVIDER_ID,
                title=card["title"],
                source_url=source_url,
                category=group["category"],
                summary=card["purpose"],
                raw_prompt=raw_prompt,
                prompt_atoms={"composition": card["purpose"], "style": card["finish"]},
                visual_features={"template_layout_regions": regions},
                style_tags=group["style_tags"],
                use_case_tags=group["use_case_tags"],
                license_policy=LicensePolicy(commercial_use_status="alchemy_original_layout"),
                quality_score=0.9,
            )
            published.append({
                "case_id": case_id,
                "source_id": upstream_id,
                "title": card["title"],
                "purpose": card["purpose"],
                "replaceable": card["replaceable"],
                "palette": card["palette"],
                "regions": [{"label": r["label"], "box": r["box"], "kind": r["kind"]} for r in card["regions"]],
                "source_url": source_url,
            })
        if published:
            groups.append({
                "id": group["id"], "title": group["title"], "section": group["section"],
                "description": group["description"], "cases": published,
            })
    return {
        "index_version": index_version,
        "total": len(records),
        "groups": groups,
    }, records


def _position(region: dict[str, Any]) -> str:
    col, row, width, height = region["box"]
    return f"columns {col}-{col + width - 1} and rows {row}-{row + height - 1} of the 12 by 12 template layout area"


def structured_template_catalog() -> dict[str, Any]:
    return {**_catalog()[0], "reference_total": structured_case_references()["total"]}


def get_structured_case(case_id: str) -> PromptCase | None:
    return _catalog()[1].get(case_id)
