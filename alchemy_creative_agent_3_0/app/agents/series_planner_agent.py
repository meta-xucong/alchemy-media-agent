"""Asset series planning agent."""

from __future__ import annotations

from math import gcd
import re

from .base import AgentResult, BaseAgent
from ..creative_core.rules import (
    RULE_VERSION,
    asset_type_for_platform,
    default_platforms_for_industry,
    detect_platforms,
    is_single_image_request,
    platform_aspect_ratio,
    purpose_for_asset,
    stable_id,
    wants_series,
)
from ..schemas import AssetSpec, BrandProfile, CommercialBrief, CreativeJob, Platform, SeriesPlan


class SeriesPlannerAgent(BaseAgent):
    agent_name = "SeriesPlannerAgent"

    def create_series_plan(
        self,
        job: CreativeJob,
        brief: CommercialBrief,
        brand_profile: BrandProfile,
    ) -> AgentResult[SeriesPlan]:
        normalized = str(job.metadata.get("normalized_input", ""))
        detected = detect_platforms(normalized)
        requested_count = _requested_image_count(job.metadata.get("requested_image_count"))
        single = requested_count == 1 or (is_single_image_request(normalized) and not wants_series(normalized))
        platforms = detected or default_platforms_for_industry(brief.industry)
        if requested_count is not None:
            platforms = _platforms_for_requested_count(platforms, requested_count)
        elif single:
            platforms = [platforms[0] if platforms else Platform.GENERIC_SOCIAL]
        elif detected and len(platforms) > 3:
            platforms = platforms[:3]
        elif brief.industry == "ecommerce_product" and wants_series(normalized) and len(platforms) == 1:
            platforms = [platforms[0], platforms[0]]

        canvas_ratio = _single_general_aspect(job) if len(platforms) == 1 else None
        assets: list[AssetSpec] = []
        for index, platform in enumerate(platforms):
            asset_type = asset_type_for_platform(platform, index, brief.industry, single=single)
            asset_id = stable_id("asset", job.job_id, platform.value, asset_type.value, index)
            assets.append(
                AssetSpec(
                    asset_id=asset_id,
                    asset_type=asset_type,
                    platform=platform,
                    aspect_ratio=canvas_ratio or platform_aspect_ratio(platform),
                    purpose=purpose_for_asset(platform, asset_type, brief.industry),
                    priority=index + 1,
                    metadata={
                        "source_agent": self.agent_name,
                        "rules_version": RULE_VERSION,
                        "brand_id": brand_profile.brand_id,
                    },
                )
            )
        series = SeriesPlan(
            series_plan_id=stable_id("series_plan", job.job_id, ",".join(asset.asset_id for asset in assets)),
            job_id=job.job_id,
            assets=assets,
            series_strategy="coherent commercial asset series with platform-specific ratios",
            metadata=self.metadata(
                rules_version=RULE_VERSION,
                selected_platforms=[asset.platform for asset in assets],
                requested_image_count=requested_count,
            ),
        )
        return AgentResult(output=series, reasoning_summary="Planned deterministic platform asset series.")


def _single_general_aspect(job: CreativeJob) -> str | None:
    """Use the resolved General canvas before the platform's default layout."""
    meta = job.metadata
    if meta.get("scenario_id") != "general_creative" or meta.get("template_id") not in (None, "", "general_template"):
        return None
    ratio = str(meta.get("requested_image_aspect_ratio") or "").strip().replace("：", ":")
    if re.fullmatch(r"[1-9]\d*(?:\.\d+)?:[1-9]\d*(?:\.\d+)?", ratio):
        return ratio
    size = re.fullmatch(r"([1-9]\d{0,4})\s*[xX×]\s*([1-9]\d{0,4})", str(meta.get("requested_image_size") or "").strip())
    if not size:
        return None
    w, h = map(int, size.groups())
    divisor = gcd(w, h)
    return f"{w // divisor}:{h // divisor}"


def _requested_image_count(value: object) -> int | None:
    if value in {None, ""}:
        return None
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return None


def _platforms_for_requested_count(platforms: list[Platform], count: int) -> list[Platform]:
    base = list(platforms) or [Platform.GENERIC_SOCIAL]
    if len(base) >= count:
        return base[:count]
    while len(base) < count:
        base.append(base[-1])
    return base
