"""Red tests for default Body source-analysis provider wiring."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from alchemy_creative_agent_3_0.app.llm_brain.adapter import V3LLMBrainAdapter  # noqa: F401
from alchemy_creative_agent_3_0.app.product_api import service as service_module
from alchemy_creative_agent_3_0.app.product_api.body_cross_view_review_provider import (
    OpenAICompatibleBodyCrossViewReviewProvider,
)
from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
from alchemy_creative_agent_3_0.app.scenario_runtime.runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.visual_assets import body_proportion_evidence_profile as profile_module
from alchemy_creative_agent_3_0.app.visual_assets.body_proportion_evidence_profile import (
    OpenAICompatibleBodySourceAnalysisProvider,
)


def test_factory_reads_shared_gateway_only(monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "configured")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "kimi-k3")
    provider = profile_module.create_configured_body_source_analysis_provider()
    assert isinstance(provider, OpenAICompatibleBodySourceAnalysisProvider)
    assert provider.api_key == "configured"
    assert provider.base_url == "https://vision.example/v1"
    assert provider.model == "claude-sonnet-5-5"


@pytest.mark.parametrize("missing", ["LLM_GATEWAY_API_KEY", "LLM_GATEWAY_BASE_URL"])
def test_missing_gateway_stays_unconfigured(monkeypatch, missing):
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "configured")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.delenv(missing)
    monkeypatch.setenv("LAB_VISION_PROVIDER", "kimi")
    assert profile_module.create_configured_body_source_analysis_provider() is None


def test_default_product_api_and_runtime_share_the_same_wired_analyzer(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr(
        service_module,
        "create_configured_body_source_analysis_provider",
        lambda: sentinel,
    )

    service = V3ProductApiService()

    assert service.body_proportion_source_analyzer is sentinel
    assert service.scenario_runtime.body_proportion_source_analyzer is sentinel


def test_default_product_api_wires_cross_view_reviewer_from_gateway(monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "configured")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setenv("V3_LLM_BRAIN_MODEL", "gpt-6.1-sol")
    service = V3ProductApiService(body_proportion_source_analyzer=object())

    assert isinstance(
        service.body_cross_view_review_provider,
        OpenAICompatibleBodyCrossViewReviewProvider,
    )
    assert service.body_cross_view_review_provider.output_store is service.output_store
    assert service.body_cross_view_review_provider.api_key == "configured"
    assert service.body_cross_view_review_provider.base_url == "https://vision.example/v1"
    assert service.body_cross_view_review_provider.model == "claude-sonnet-5-5"


def test_explicit_analyzer_injection_is_not_replaced_by_factory(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr(
        service_module,
        "create_configured_body_source_analysis_provider",
        lambda: pytest.fail("factory must not replace explicit injection"),
    )

    service = V3ProductApiService(body_proportion_source_analyzer=sentinel)

    assert service.body_proportion_source_analyzer is sentinel
    assert service.scenario_runtime.body_proportion_source_analyzer is sentinel


@pytest.mark.parametrize("source_mode", ["ordinary", "inference_first"])
def test_wired_analyzer_does_not_cross_mode_boundary(monkeypatch, source_mode: str) -> None:
    provider = object()
    runtime = ScenarioRuntime(body_proportion_source_analyzer=provider)
    monkeypatch.setattr(runtime, "_is_professional_mode_selected", lambda _request: True)
    metadata = {
        "professional_character_card_body_refresh_source_mode": source_mode,
        "professional_character_card_stage": "body_silhouette",
        "professional_character_card_slot": "body.front_full",
    }

    assert runtime._body_proportion_profile_for_brain(  # noqa: SLF001
        SimpleNamespace(metadata=metadata),
        stage="plan",
    ) is None
