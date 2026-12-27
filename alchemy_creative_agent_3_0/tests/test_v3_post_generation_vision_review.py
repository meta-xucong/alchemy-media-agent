import base64
from contextlib import nullcontext
import hashlib
from io import BytesIO
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector import (
    _issue_payload, _status_from_issues,
)
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.quality_review import OutputQualityReviewMerger
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.review_scope import classify_review_outcome

from alchemy_creative_agent_3_0.app.brand_memory import BrandProfileService, BrandProfileStore
from alchemy_creative_agent_3_0.app.llm_brain import V3LLMBrainAdapter
from alchemy_creative_agent_3_0.app.llm_brain.providers import V3LLMBrainProvider
from alchemy_creative_agent_3_0.tests.ecommerce_test_support import EcommerceRemoteBrainTestProvider
from alchemy_creative_agent_3_0.app.product_api import ProductJobStatusValue, V3ProductApiService
from alchemy_creative_agent_3_0.app.product_api.contracts import GenerateContinuation
from alchemy_creative_agent_3_0.app.product_api.assets import V3UploadedAssetStore
from alchemy_creative_agent_3_0.app.product_api.output_resolver import GeneratedOutputResolver
from alchemy_creative_agent_3_0.app.product_api.outputs import V3GeneratedOutputStore
from alchemy_creative_agent_3_0.app.scenario_runtime import ScenarioRuntime
from alchemy_creative_agent_3_0.app.schemas import AssetType, MemoryUpdate, PackagedAsset, Platform, ReferenceAsset
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import GeneratedOutputResolution, VisionOutputInspector
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.contracts import ReviewEvidencePlan
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.review_evidence import review_plan_digest
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_provider import (
    OpenAIVisionInspectionProvider,
    VisionInspectionProviderError,
    VisionInspectionProviderMalformedJSON,
    VisionInspectionProviderPolicyRefusal,
    VisionInspectionProviderUnavailable,
    _inspection_prompt,
    _is_timeout_error,
)


def _png_base64(width: int = 96, height: int = 72) -> str:
    from PIL import Image

    image = Image.new("RGB", (width, height), color=(110, 170, 210))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _asset(output_id: str | None = None, candidate_id: str = "candidate_doc55") -> PackagedAsset:
    candidate_metadata = {"output_id": output_id, "candidate_id": candidate_id} if output_id else {}
    return PackagedAsset(
        asset_id="asset_doc55",
        asset_type=AssetType.SINGLE_IMAGE,
        platform=Platform.GENERIC_SOCIAL,
        aspect_ratio="1:1",
        purpose="doc55 generated image",
        metadata={
            "selected_candidate_id": candidate_id,
            "candidate_metadata": candidate_metadata,
        },
    )


class _LocalBrainProvider(EcommerceRemoteBrainTestProvider):
    provider = "post_generation_vision_test_brain"
    model = "contract-fixture-v1"



def _service(tmp_path: Path, **overrides) -> V3ProductApiService:
    overrides.setdefault(
        "scenario_runtime",
        ScenarioRuntime(llm_brain_adapter=V3LLMBrainAdapter(provider=_LocalBrainProvider())),
    )
    return V3ProductApiService(
        brand_profile_service=BrandProfileService(BrandProfileStore(tmp_path / "brand_memory")),
        **overrides,
    )


def _create_general_job(service: V3ProductApiService):
    return service.create_job(
        {
            "user_input": "生成一张夏日清凉东方美女写真，干净明亮，适合社媒封面",
            "scenario_selection": {
                "scenario_id": "general_creative",
                "mode_id": "social_cover",
                "preset_id": "social_cover",
            },
            "metadata": {"requested_image_count": 1},
        }
    )


def _ready_resolution(tmp_path: Path) -> GeneratedOutputResolution:
    image_path = tmp_path / "ready.png"
    content = base64.b64decode(_png_base64())
    image_path.write_bytes(content)
    return GeneratedOutputResolution(
        resolution_id="resolution_ready",
        project_id="project_doc55",
        job_id="job_doc55",
        candidate_id="candidate_doc55",
        asset_id="asset_doc55",
        output_id="output_doc55",
        file_path=str(image_path),
        mime_type="image/png",
        width=96,
        height=72,
        status="ready",
        metadata={"content_sha256": hashlib.sha256(content).hexdigest()},
    )


@pytest.mark.parametrize("provider_status", ["pass", "warning", "fail_retryable", "fail_final"])
@pytest.mark.parametrize("scene", ["portrait", "product", "landscape"])
def test_composition_only_is_advisory_across_scenes(tmp_path, provider_status, scene) -> None:
    report = VisionOutputInspector(
        vision_provider=_StaticVisionProvider(
            {"status": provider_status, "confidence": 0.95, "issue_codes": ["composition_mismatch"]}
        )
    ).inspect(
        _ready_resolution(tmp_path),
        metadata={"vision_inspection_mode": "vision_model", "user_prompt": f"A {scene} image"},
    )
    assert report.status == "warning"
    assert report.verification_state == "verified"
    assert report.retryable is False
    assert report.detected_issues[0]["retryable"] is False
    assert classify_review_outcome(report)["quality_failure"] is False
    merger = OutputQualityReviewMerger()
    signal = merger._real_review_signal_package(
        job_id="job_doc354", project_id="project_doc354", inspections=[report],
    )
    assert signal.candidate_signals[0].recommended_action == "keep_with_warning"
    service = V3ProductApiService.__new__(V3ProductApiService)
    assert service._directly_deliverable_inspection(report.model_dump(mode="json"))
    assert service._visual_retry_signal_from_real_review(signal.model_dump(mode="json")) == ([], {})
    decisions = merger._auto_retry_decisions("job_doc354", "project_doc354", [report], max_attempts=1)
    assert decisions and all(not decision.should_retry for decision in decisions)


def test_composition_advice_preserves_specific_failure_and_manual_gates() -> None:
    assert _status_from_issues(["composition_mismatch"], "manual_review") == "manual_review"
    for code in ("delivery_set_role_mismatch", "identity_drift", "visible_text_artifact"):
        assert _status_from_issues(["composition_mismatch", code], "warning") == "fail_retryable"
        assert _issue_payload(code, 0.95)["retryable"] is True
    assert _status_from_issues(["composition_mismatch", "policy_or_safety_block"], "warning") == "fail_final"


def test_vision_provider_is_enabled_by_default_and_can_be_explicitly_disabled(monkeypatch) -> None:
    monkeypatch.delenv("V3_VISION_INSPECTION_ENABLED", raising=False)
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    provider = OpenAIVisionInspectionProvider()

    assert provider.available() is True

    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "false")
    assert provider.available() is False


def test_vision_provider_uses_astra_responses_and_disables_retries(tmp_path, monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.model_routing import build_v3_model_candidates, v3_gateway_credentials

    calls: list[str] = []
    captured: dict[str, object] = {}

    async def claude_failure(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        raise TimeoutError("Claude gateway unavailable")

    class FakeResponses:
        async def create(self, **kwargs):  # noqa: ANN003
            calls.append(kwargs["model"])
            captured["request"] = kwargs
            return SimpleNamespace(model_dump=lambda: {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text", "text": '{"status":"pass","confidence":0.95}'}]}]})

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            captured["client"] = kwargs
            self.responses = FakeResponses()

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=lambda **kw: nullcontext(FakeOpenAI(**kw))))
    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.delenv("V3_LLM_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("V3_LLM_BRAIN_BACKUP_MODEL", raising=False)
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", claude_failure)

    provider = OpenAIVisionInspectionProvider(timeout_seconds=23)
    payload = provider.inspect(_ready_resolution(tmp_path))
    brain = V3LLMBrainProvider()
    assert provider.model_candidates == build_v3_model_candidates(brain.model, brain.backup_model)
    assert brain._credentials() == v3_gateway_credentials() == ("test-key", "https://vision.example/v1")
    assert calls == ["gpt-6.3-astra"]
    assert payload["status"] == "pass"
    assert payload["_vision_route_receipt"]["selected_model"] == "gpt-6.3-astra"
    assert payload["_vision_route_receipt"]["fallback_used"] is False
    assert captured["client"]["max_retries"] == 0
    assert 12 < captured["request"]["timeout"] <= 23 * 4 / 7
    assert "temperature" not in captured["request"]
    assert captured["request"]["text"]["format"] == {"type": "json_object"}
    assert not captured["request"]["store"]
    assert captured["request"]["input"][0]["content"][1]["type"] == "input_image"


def test_vision_provider_falls_back_after_malformed_astra_json(tmp_path, monkeypatch) -> None:
    calls: list[str] = []

    async def astra_malformed(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        return '{"status":"pass"'

    async def claude_success(self, **kwargs):
        calls.append(kwargs["model"])
        return '{"status":"pass","confidence":0.95}'

    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", claude_success)
    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_chat_completions", astra_malformed)

    payload = OpenAIVisionInspectionProvider().inspect(_ready_resolution(tmp_path))

    assert calls == ["gpt-6.3-astra", "claude-sonnet-5-5"]
    assert payload["_vision_route_receipt"]["selected_model"] == "claude-sonnet-5-5"
    assert payload["_vision_route_receipt"]["model_attempts"][0]["failure_class"] == "malformed_json"


def test_vision_provider_reaches_kimi_only_after_astra_and_claude_fail(tmp_path, monkeypatch) -> None:
    calls: list[str] = []

    async def fail_model(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        raise TimeoutError("model unavailable")

    async def chat_model(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        if kwargs["model"] == "gpt-6.3-astra":
            raise TimeoutError("Astra route unavailable")
        return '{"status":"pass","confidence":0.95}'

    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", fail_model)
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_chat_completions", chat_model)
    provider = OpenAIVisionInspectionProvider()

    payload = provider.inspect(_ready_resolution(tmp_path))

    assert calls == ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
    assert payload["_vision_route_receipt"]["selected_model"] == "kimi-k3"
    assert payload["_vision_route_receipt"]["fallback_used"] is True


@pytest.mark.parametrize("case", [
    "restored", "still_down", "changed", "different_job", "no_peer", "refusal",
    "auth", "malformed", "timeout", "low_confidence", "real_failure",
])
def test_batch_review_restarts_in_order_only_for_verified_transient_exhaustion(tmp_path, monkeypatch, case):
    import httpx
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    first = _ready_resolution(tmp_path)
    second = first.model_copy(update={"output_id": "other", "candidate_id": "other",
                                      "job_id": "other" if case == "different_job" else first.job_id})
    calls = {"a": [], "b": []}

    async def inspect(self, *, metadata, model, **kwargs):
        key = metadata["item"]
        calls[key].append(model)
        if model == "claude-sonnet-5-5" and key == "b" and case != "no_peer":
            return '{"status":"pass","confidence":0.99}'
        if key == "a" and len(calls[key]) == 1:
            if case == "auth":
                raise httpx.HTTPStatusError("denied", request=httpx.Request("POST", "https://vision.example"),
                                            response=httpx.Response(401))
            if case == "refusal":
                raise VisionInspectionProviderPolicyRefusal("refused")
            if case == "timeout":
                raise TimeoutError("no response")
            if case == "malformed":
                return "not JSON"
            if case == "low_confidence":
                return '{"status":"pass","confidence":0.2}'
        if len(calls[key]) == 4 and case != "still_down":
            if case == "real_failure":
                return '{"status":"fail_final","confidence":0.99,"issue_codes":["visible_watermark"]}'
            return '{"status":"pass","confidence":0.98}'
        if key == "a" and case == "changed" and len(calls[key]) == 3:
            Path(first.file_path).write_bytes(base64.b64decode(_png_base64(120, 110)))
        raise httpx.HTTPStatusError("unavailable", request=httpx.Request("POST", "https://vision.example"),
                                    response=httpx.Response({"gpt-6.3-astra":429, "claude-sonnet-5-5":502, "kimi-k3":503}[model]))

    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", inspect)
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_chat_completions", inspect)
    provider = OpenAIVisionInspectionProvider()
    reports = V3ProductApiService._inspect_outputs_in_order(
        VisionOutputInspector(vision_provider=provider), [(first, {"item":"a"}, None), (second, {"item":"b"}, None)],
        base_metadata={"vision_inspection_mode":"vision_model"})
    assert [r.output_id for r in reports] == [first.output_id, second.output_id]
    assert reports[1].status == ("manual_review" if case == "no_peer" else "pass")
    assert calls["b"] == list(provider.model_chain[:3 if case == "no_peer" else 2])
    if case in {"restored", "still_down", "real_failure"}:
        second_round = provider.model_chain if case == "still_down" else provider.model_chain[:1]
        assert calls["a"] == [*provider.model_chain, *second_round]
        evidence = reports[0].evidence
        assert evidence["provider_review_attempts"] == 2
        assert len(evidence["initial_vision_route_receipt"]["model_attempts"]) == 3
        assert len(evidence["vision_route_receipt"]["model_attempts"]) == len(second_round)
        assert reports[0].status == {"restored":"pass", "still_down":"manual_review", "real_failure":"fail_final"}[case]
    else:
        assert len(calls["a"]) <= 3 and reports[0].status != "pass"


def test_claude_vision_request_uses_native_messages_without_temperature(tmp_path, monkeypatch) -> None:
    import httpx

    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):  # noqa: ANN201
            return {"content": [{"type": "text", "text": '{"status":"pass","confidence":0.95}'}]}

    class FakeClient:
        def __init__(self, *, timeout):  # noqa: ANN001
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):  # noqa: ANN002
            return None

        async def post(self, url, *, headers, json):  # noqa: ANN001
            captured.update({"url": url, "headers": headers, "request": json})
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "sk-shared")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example/v1")
    monkeypatch.delenv("V3_VISION_INSPECTION_API_KEY", raising=False)
    monkeypatch.delenv("V3_VISION_INSPECTION_BASE_URL", raising=False)

    async def unavailable(self, **kwargs):
        assert kwargs["model"] == "gpt-6.3-astra"
        raise TimeoutError("primary unavailable")
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_chat_completions", unavailable)
    payload = OpenAIVisionInspectionProvider(timeout_seconds=300).inspect(_ready_resolution(tmp_path))

    request = captured["request"]
    assert payload["status"] == "pass"
    assert captured["url"] == "https://gateway.example/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-shared"
    assert 195 < captured["timeout"].connect <= 200
    assert captured["timeout"].read == captured["timeout"].connect
    assert request["model"] == "claude-sonnet-5-5"
    assert "temperature" not in request
    assert request["messages"][0]["content"][1]["type"] == "image"


def test_vision_provider_refusal_does_not_fallback(tmp_path, monkeypatch) -> None:
    calls: list[str] = []

    async def astra_refusal(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        raise VisionInspectionProviderPolicyRefusal("refused")

    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_chat_completions", astra_refusal)

    with pytest.raises(VisionInspectionProviderPolicyRefusal):
        OpenAIVisionInspectionProvider().inspect(_ready_resolution(tmp_path))

    assert calls == ["gpt-6.3-astra"]


@pytest.mark.parametrize("status_code", [401, 403])
def test_vision_provider_auth_error_does_not_fallback(tmp_path, monkeypatch, status_code: int) -> None:
    import httpx

    calls: list[str] = []

    async def astra_auth_failure(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        request = httpx.Request("POST", "https://gateway.example/v1/messages")
        response = httpx.Response(status_code, request=request)
        raise httpx.HTTPStatusError("gateway auth failure", request=request, response=response)

    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setattr(
        OpenAIVisionInspectionProvider,
        "_inspect_with_chat_completions",
        astra_auth_failure,
    )

    with pytest.raises(VisionInspectionProviderError, match="rejected authentication or permission") as exc_info:
        OpenAIVisionInspectionProvider().inspect(_ready_resolution(tmp_path))

    assert calls == ["gpt-6.3-astra"]
    receipt = exc_info.value.vision_route_receipt
    assert receipt["selected_model"] == "gpt-6.3-astra"
    assert receipt["model_attempts"][0]["failure_class"] == f"http_{status_code}"
    assert "gateway.example" not in str(exc_info.value)


def test_vision_provider_model_scoped_403_falls_back_like_brain(tmp_path, monkeypatch) -> None:
    import httpx

    calls: list[str] = []

    async def astra_model_forbidden(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        request = httpx.Request("POST", "https://gateway.example/v1/messages")
        response = httpx.Response(
            403,
            request=request,
            json={"error": {"code": "model_access_denied", "scope": "model"}},
        )
        raise httpx.HTTPStatusError("model access denied", request=request, response=response)

    async def claude_success(self, **kwargs):  # noqa: ANN001, ANN003
        calls.append(kwargs["model"])
        return '{"status":"pass","confidence":0.95}'

    monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://vision.example/v1")
    monkeypatch.setattr(
        OpenAIVisionInspectionProvider,
        "_inspect_with_chat_completions",
        astra_model_forbidden,
    )
    monkeypatch.setattr(
        OpenAIVisionInspectionProvider,
        "_inspect_with_anthropic_messages",
        claude_success,
    )

    payload = OpenAIVisionInspectionProvider().inspect(_ready_resolution(tmp_path))

    assert calls == ["gpt-6.3-astra", "claude-sonnet-5-5"]
    assert payload["_vision_route_receipt"]["selected_model"] == "claude-sonnet-5-5"
    assert payload["_vision_route_receipt"]["model_attempts"][0]["failure_class"] == "http_403"


def test_visual_review_shares_one_explicit_budget_across_the_fallback_chain(tmp_path, monkeypatch) -> None:
    from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster import vision_inspector

    observed: dict[str, float] = {}
    original_inspect_with_timeout = vision_inspector._inspect_with_timeout

    class ThreeModelProvider:
        provider_name = "shared_route_test"
        max_request_attempts = 3

        def available(self, *, force: bool = False) -> bool:
            return True

        def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
            observed["inner"] = float(metadata["_inner_timeout_seconds"])
            return {
                "status": "pass",
                "confidence": 0.95,
                "issue_codes": [],
                "_vision_route_receipt": {"selected_model": "claude-sonnet-5-5"},
            }

    def capture_budgets(provider, resolution, *, metadata, timeout_seconds, provider_request_timeout_seconds=None):
        observed["chain"] = float(timeout_seconds)
        observed["request"] = float(provider_request_timeout_seconds)
        return original_inspect_with_timeout(
            provider,
            resolution,
            metadata=metadata,
            timeout_seconds=timeout_seconds,
            provider_request_timeout_seconds=provider_request_timeout_seconds,
        )

    monkeypatch.setattr(vision_inspector, "_inspect_with_timeout", capture_budgets)
    report = VisionOutputInspector(vision_provider=ThreeModelProvider()).inspect(
        _ready_resolution(tmp_path),
        metadata={"vision_inspection_mode": "vision_model", "vision_inspection_timeout_seconds": 300},
    )

    assert report.status == "pass"
    assert observed == {"chain": 300.0, "request": 300.0, "inner": 300.0}
    assert report.evidence["vision_route_receipt"]["selected_model"] == "claude-sonnet-5-5"


def test_vision_inspector_does_not_repeat_image_review_after_malformed_json(tmp_path, monkeypatch) -> None:
    class MalformedVisionProvider:
        provider_name = "malformed_vision"

        def __init__(self) -> None:
            self.calls = 0
            self.metadata_calls: list[dict] = []

        def available(self, *, force: bool = False) -> bool:
            return True

        def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
            self.calls += 1
            self.metadata_calls.append(dict(metadata or {}))
            raise VisionInspectionProviderMalformedJSON(
                "vision inspection returned malformed JSON at character 1808"
            )

    monkeypatch.delenv("V3_VISION_INSPECTION_MAX_ATTEMPTS", raising=False)
    monkeypatch.setattr(
        "alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector.time.sleep",
        lambda _seconds: None,
    )
    provider = MalformedVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={"vision_inspection_mode": "vision_model", "vision_inspection_max_attempts": 5},
    )

    assert provider.calls == 1
    assert "_vision_json_recovery_attempt" not in provider.metadata_calls[0]
    assert report.status == "manual_review"
    assert report.verification_state == "verification_failed"
    assert report.retryable is False
    assert report.detected_issues[0]["retryable"] is False
    assert report.evidence["provider_review_attempts"] == 1
    assert report.evidence["provider_json_recovery_attempted"] is False
    assert report.evidence["provider_json_recovery_succeeded"] is False


def test_vision_inspector_keeps_malformed_json_fail_closed_without_retry(tmp_path, monkeypatch) -> None:
    class BrokenVisionProvider:
        provider_name = "broken_vision"

        def __init__(self) -> None:
            self.calls = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
            self.calls += 1
            raise VisionInspectionProviderMalformedJSON("vision inspection returned malformed JSON at character 9")

    monkeypatch.delenv("V3_VISION_INSPECTION_MAX_ATTEMPTS", raising=False)
    monkeypatch.setattr(
        "alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector.time.sleep",
        lambda _seconds: None,
    )
    provider = BrokenVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={"vision_inspection_mode": "vision_model"},
    )

    assert provider.calls == 1
    assert report.status == "manual_review"
    assert report.verification_state == "verification_failed"
    assert report.retryable is False
    assert report.evidence["provider_error_class"] == "malformed_json"
    assert report.evidence["provider_review_attempts"] == 1
    assert report.evidence["provider_json_recovery_attempted"] is False
    assert report.evidence["provider_json_recovery_succeeded"] is False


@pytest.mark.parametrize("issue_code", ["provider_timeout", "provider_error", "provider_malformed_json"])
def test_provider_review_failure_does_not_auto_resume_same_image_review(issue_code: str) -> None:
    package = {
        "inspections": [
            {
                "status": "manual_review",
                "verification_state": "verification_failed",
                "detected_issues": [{"code": issue_code}],
            }
        ]
    }

    assert V3ProductApiService._post_generation_review_package_requires_resume(package) is False


def test_vision_provider_uses_shared_gateway_even_when_lab_route_is_configured(tmp_path, monkeypatch) -> None:
    from app.config import settings

    captured: dict[str, object] = {}
    original_values = {
        "lab_vision_enabled": settings.lab_vision_enabled,
        "lab_vision_provider": settings.lab_vision_provider,
        "lab_doubao_vision_api_key": settings.lab_doubao_vision_api_key,
        "lab_doubao_vision_base_url": settings.lab_doubao_vision_base_url,
        "lab_doubao_vision_model": settings.lab_doubao_vision_model,
    }

    async def claude_failure(self, **kwargs):  # noqa: ANN001, ANN003
        raise TimeoutError("Claude route unavailable")

    class FakeChatCompletions:
        async def create(self, **kwargs):  # noqa: ANN003
            captured["request"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"status":"pass","confidence":0.95}'))]
            )

    class FakeChat:
        completions = FakeChatCompletions()

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            captured["client"] = kwargs
            self.chat = FakeChat()
            self.responses = SimpleNamespace(create=self.unavailable)

        async def unavailable(self, **kwargs):
            assert kwargs["model"] == "gpt-6.3-astra"
            raise TimeoutError("first slot offline")

    try:
        monkeypatch.delenv("V3_VISION_INSPECTION_API_KEY", raising=False)
        monkeypatch.delenv("V3_VISION_INSPECTION_BASE_URL", raising=False)
        monkeypatch.setenv("LLM_GATEWAY_API_KEY", "sk-shared-gateway")
        monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
        monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
        monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=lambda **kw: nullcontext(FakeOpenAI(**kw))))
        monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", claude_failure)
        settings.lab_vision_enabled = True
        settings.lab_vision_provider = "doubao"
        settings.lab_doubao_vision_api_key = "sk-lab-vision"
        settings.lab_doubao_vision_base_url = "https://vision.example.test/v1"
        settings.lab_doubao_vision_model = "doubao-vision-test"

        provider = OpenAIVisionInspectionProvider()
        assert provider.available(force=True) is True
        payload = provider.inspect(_ready_resolution(tmp_path))
    finally:
        for key, value in original_values.items():
            setattr(settings, key, value)

    assert payload["status"] == "pass"
    assert payload["_vision_route_receipt"]["selected_model"] == "kimi-k3"
    assert captured["client"]["api_key"] == "sk-shared-gateway"
    assert str(captured["client"]["base_url"]) == "https://gateway.example.test/v1"
    assert captured["request"]["model"] == "kimi-k3"


def test_openai_lab_settings_do_not_override_shared_brain_route(tmp_path, monkeypatch) -> None:
    from app.config import settings

    captured: dict[str, object] = {}
    original_key = settings.lab_openai_api_key
    original_url = settings.lab_openai_base_url

    async def claude_failure(self, **kwargs):  # noqa: ANN001, ANN003
        raise TimeoutError("Claude route unavailable")

    class FakeChatCompletions:
        async def create(self, **kwargs):  # noqa: ANN003
            captured["request"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"status":"pass","confidence":0.95}'))]
            )

    class FakeChat:
        completions = FakeChatCompletions()

    class FakeOpenAI:
        def __init__(self, **kwargs):  # noqa: ANN003
            captured["client"] = kwargs
            self.chat = FakeChat()
            self.responses = SimpleNamespace(create=self.unavailable)

        async def unavailable(self, **kwargs):
            assert kwargs["model"] == "gpt-6.3-astra"
            raise TimeoutError("first slot offline")

    try:
        monkeypatch.setenv("LLM_GATEWAY_API_KEY", "sk-shared-gateway")
        monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.example.test/v1")
        monkeypatch.setenv("V3_VISION_INSPECTION_ENABLED", "true")
        monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=lambda **kw: nullcontext(FakeOpenAI(**kw))))
        monkeypatch.setattr(OpenAIVisionInspectionProvider, "_inspect_with_anthropic_messages", claude_failure)
        settings.lab_openai_api_key = "sk-lab-openai"
        settings.lab_openai_base_url = "https://lab-openai.example.test/v1"

        payload = OpenAIVisionInspectionProvider().inspect(_ready_resolution(tmp_path))
    finally:
        settings.lab_openai_api_key = original_key
        settings.lab_openai_base_url = original_url

    assert payload["status"] == "pass"
    assert captured["client"]["api_key"] == "sk-shared-gateway"
    assert str(captured["client"]["base_url"]) == "https://gateway.example.test/v1"
    assert captured["request"]["model"] == "kimi-k3"


def test_legacy_vision_credentials_do_not_bypass_the_shared_gateway(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("LLM_GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("LLM_GATEWAY_BASE_URL", raising=False)
    monkeypatch.setenv("V3_VISION_INSPECTION_API_KEY", "legacy-key")
    monkeypatch.setenv("V3_VISION_INSPECTION_BASE_URL", "https://legacy.example/v1")

    provider = OpenAIVisionInspectionProvider()

    assert provider.available(force=True) is False
    with pytest.raises(VisionInspectionProviderUnavailable, match="unified vision gateway credentials"):
        provider.inspect(_ready_resolution(tmp_path))


def _openai_resolution_with_aigc_metadata(tmp_path: Path) -> GeneratedOutputResolution:
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo

    image_path = tmp_path / "openai_with_aigc_metadata.png"
    image = Image.new("RGB", (128, 128), color=(235, 244, 248))
    png_info = PngInfo()
    png_info.add_text(
        "UserComment",
        '{"AIGC":{"Label":"1","ContentProducer":"third_party","ReservedCode1":"{\\"Type\\":\\" TC260PG\\"}"}}',
    )
    image.save(image_path, pnginfo=png_info)
    return GeneratedOutputResolution(
        resolution_id="resolution_openai_aigc",
        project_id="project_doc55",
        job_id="job_doc55",
        candidate_id="candidate_openai_aigc",
        asset_id="asset_doc55",
        output_id="output_openai_aigc",
        file_path=str(image_path),
        mime_type="image/png",
        width=128,
        height=128,
        provider="openai_gpt_image",
        model="gpt-image-2",
        status="ready",
        metadata={"content_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest()},
    )


class _StaticVisionProvider:
    provider_name = "static_test_vision"

    def __init__(self, payload: dict, *, available: bool = True) -> None:
        self.payload = payload
        self.available_flag = available
        self.calls: list[GeneratedOutputResolution] = []
        self.metadata_calls: list[dict] = []

    def available(self, *, force: bool = False) -> bool:
        return self.available_flag

    def inspect(self, resolution: GeneratedOutputResolution, *, metadata: dict | None = None) -> dict:
        self.calls.append(resolution)
        self.metadata_calls.append(dict(metadata or {}))
        return dict(self.payload)


class _HangingVisionProvider:
    provider_name = "hanging_test_vision"

    def __init__(self) -> None:
        self.calls = 0

    def available(self, *, force: bool = False) -> bool:
        return True

    def inspect(self, resolution: GeneratedOutputResolution, *, metadata: dict | None = None) -> dict:
        self.calls += 1
        time.sleep(0.3)
        return {"status": "pass", "confidence": 0.95, "issue_codes": []}


class _SettledTimeoutThenPassVisionProvider:
    provider_name = "settled_timeout_then_pass_vision"

    def __init__(self) -> None:
        self.calls = 0

    def available(self, *, force: bool = False) -> bool:
        return True

    def inspect(self, resolution: GeneratedOutputResolution, *, metadata: dict | None = None) -> dict:
        self.calls += 1
        if self.calls == 1:
            raise TimeoutError("transient settled review timeout")
        return {"status": "pass", "confidence": 0.95, "issue_codes": []}


def test_slow_vision_provider_returns_actual_result_without_outer_timeout(tmp_path) -> None:
    provider = _HangingVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={
            "enable_real_vision_inspection": True,
            "vision_inspection_timeout_seconds": 0.05,
        },
    )

    assert report.status == "pass"
    assert not any(issue.get("code") == "provider_timeout" for issue in report.detected_issues)
    assert provider.calls == 1


def test_settled_vision_timeout_fails_closed_without_second_request(tmp_path) -> None:
    provider = _SettledTimeoutThenPassVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={
            "enable_real_vision_inspection": True,
            "capability_execution_envelope": {
                "resolved_constraint_ledger": {"hard_semantic_contract": True},
            },
        },
    )

    assert report.status == "manual_review"
    assert report.verification_state == "verification_failed"
    assert report.retryable is False
    assert provider.calls == 1
    assert report.evidence["provider_review_attempts"] == 1
    assert report.evidence["provider_timeout_recovery_attempted"] is False
    assert report.evidence["provider_timeout_recovery_succeeded"] is False


def test_hard_semantic_review_waits_for_one_actual_provider_result(tmp_path) -> None:
    provider = _HangingVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={
            "enable_real_vision_inspection": True,
            "vision_inspection_timeout_seconds": 0.05,
            "capability_execution_envelope": {
                "resolved_constraint_ledger": {"hard_semantic_contract": True},
            },
        },
    )

    assert report.status == "pass"
    assert not any(issue.get("code") == "provider_timeout" for issue in report.detected_issues)
    assert provider.calls == 1


class _SequencedVisionProvider(_StaticVisionProvider):
    def __init__(self, payloads: list[dict]) -> None:
        super().__init__({})
        self.payloads = list(payloads)

    def inspect(self, resolution: GeneratedOutputResolution, *, metadata: dict | None = None) -> dict:
        self.calls.append(resolution)
        self.metadata_calls.append(dict(metadata or {}))
        index = min(len(self.calls) - 1, len(self.payloads) - 1)
        return dict(self.payloads[index])


class _StaticReadyResolver:
    def __init__(self, resolution: GeneratedOutputResolution) -> None:
        self.resolution = resolution

    def resolve_result(self, result, project_id: str | None = None):
        return [self.resolution.model_copy(update={"project_id": project_id or self.resolution.project_id, "job_id": result.creative_job.job_id})]


class _DistinctAttemptReadyResolver(_StaticReadyResolver):
    """Give each retry materialization its own output identity."""

    def __init__(self, resolution: GeneratedOutputResolution) -> None:
        super().__init__(resolution)
        self.attempt_count = 0

    def resolve_result(self, result, project_id: str | None = None):
        self.attempt_count += 1
        resolved = []
        for index, packaged in enumerate(result.asset_pack.assets, 1):
            metadata = dict(packaged.metadata or {})
            candidate_metadata = metadata.get("candidate_metadata")
            candidate_metadata = candidate_metadata if isinstance(candidate_metadata, dict) else {}
            candidate_id = metadata.get("selected_candidate_id") or candidate_metadata.get("candidate_id")
            output_index = self.attempt_count * 10 + index
            output_id = f"v3_output_{output_index:020d}"
            resolved.append(
                self.resolution.model_copy(
                    update={
                        "resolution_id": f"resolution_{output_id}",
                        "project_id": project_id or self.resolution.project_id,
                        "job_id": result.creative_job.job_id,
                        "candidate_id": str(candidate_id) if candidate_id else None,
                        "asset_id": packaged.asset_id,
                        "output_id": output_id,
                    }
                )
            )
        return resolved


class _BoundReadyResolver(_StaticReadyResolver):
    """Bind a fixture's pixels to the result's actual append-only candidate."""

    def resolve_result(self, result, project_id: str | None = None):
        packaged = result.asset_pack.assets[0]
        metadata = packaged.metadata.get("candidate_metadata", {})
        return [
            self.resolution.model_copy(
                update={
                    "project_id": project_id or self.resolution.project_id,
                    "job_id": result.creative_job.job_id,
                    "candidate_id": packaged.metadata.get("selected_candidate_id"),
                    "asset_id": packaged.asset_id,
                    "output_id": metadata.get("output_id"),
                }
            )
        ]


def _ready_uploaded_reference(service: V3ProductApiService, *, filename: str = "reference.png") -> str:
    content = base64.b64decode(_png_base64())
    upload = service.create_uploaded_asset(
        {
            "filename": filename,
            "mime_type": "image/png",
            "size_bytes": len(content),
            "role": "product_reference",
        }
    )
    stored = service.store_uploaded_asset_content(
        upload.asset_id,
        {"content_base64": base64.b64encode(content).decode("ascii"), "mime_type": "image/png"},
    )
    assert stored is not None
    completed = service.complete_uploaded_asset(upload.asset_id)
    assert completed is not None
    return upload.asset_id


def test_doc121_review_uses_only_admitted_job_reference_pixels(tmp_path) -> None:
    asset_store = V3UploadedAssetStore(tmp_path / "uploads")
    service = _service(tmp_path, asset_store=asset_store)
    admitted_asset_id = _ready_uploaded_reference(service, filename="admitted.png")
    unrelated_asset_id = _ready_uploaded_reference(service, filename="unrelated.png")
    created = service.create_job(
        {
            "user_input": "Create one natural outdoor full-length fashion portrait from the admitted reference.",
            "scenario_selection": {
                "scenario_id": "general_creative",
                "mode_id": "social_cover",
                "preset_id": "social_cover",
            },
            "uploaded_asset_ids": [admitted_asset_id, unrelated_asset_id],
            "metadata": {"requested_image_count": 1},
        }
    )
    record = service.job_store.get(created.job_id)
    assert record is not None
    resolution = _ready_resolution(tmp_path).model_copy(
        update={
            "metadata": {
                "candidate_metadata": {
                    "reference_asset_ids": [admitted_asset_id],
                    "reference_input_execution": {
                        "admission_outcome": "admitted",
                        "operation_outcome": "pixels_received",
                        "reference_count": 1,
                    },
                }
            }
        }
    )

    reviewer_metadata = service._admitted_review_reference_metadata(record, resolution)  # noqa: SLF001

    assert reviewer_metadata["review_reference_evidence_required"] is True
    assert reviewer_metadata["review_reference_evidence_available"] is True
    assert [item["asset_id"] for item in reviewer_metadata["uploaded_assets"]] == [admitted_asset_id]
    assert reviewer_metadata["uploaded_assets"][0]["source_type"] == "uploaded"
    assert reviewer_metadata["uploaded_assets"][0]["use_policy"] == "admitted_generation_reference"
    assert "content_url" not in reviewer_metadata["uploaded_assets"][0]

    unadmitted_resolution = resolution.model_copy(
        update={
            "metadata": {
                "candidate_metadata": {
                    "reference_asset_ids": [unrelated_asset_id],
                    "reference_input_execution": {
                        "admission_outcome": "admitted",
                        "operation_outcome": "submitted",
                        "reference_count": 1,
                    },
                }
            }
        }
    )
    unadmitted_metadata = service._admitted_review_reference_metadata(record, unadmitted_resolution)  # noqa: SLF001
    assert unadmitted_metadata["review_evidence_plan"]["channels"]["product_truth"]["evidence_state"] == "unavailable"
    assert "uploaded_assets" not in unadmitted_metadata

    missing_source_resolution = resolution.model_copy(
        update={
            "metadata": {
                "candidate_metadata": {
                    "reference_asset_ids": ["v3_asset_unknown"],
                    "reference_input_execution": {
                        "admission_outcome": "admitted",
                        "operation_outcome": "pixels_received",
                        "reference_count": "1",
                    },
                }
            }
        }
    )
    missing_source_metadata = service._admitted_review_reference_metadata(record, missing_source_resolution)  # noqa: SLF001
    assert missing_source_metadata["review_evidence_plan"]["channels"]["product_truth"]["evidence_state"] == "unavailable"
    assert "uploaded_assets" not in missing_source_metadata
    assert missing_source_metadata["review_evidence_plan"]["output_id"] == resolution.output_id
def test_doc121_missing_admitted_reference_is_non_certifying(tmp_path) -> None:
    provider = _StaticVisionProvider({"status": "pass", "confidence": 0.96, "issue_codes": []})
    inspector = VisionOutputInspector(vision_provider=provider)

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={
            "vision_inspection_mode": "hybrid",
            "review_reference_evidence_required": True,
            "review_reference_evidence_available": False,
        },
    )

    assert provider.calls == []
    assert report.mode == "hybrid"
    assert report.status == "manual_review"
    assert report.verification_state == "unverified"
    assert [item["code"] for item in report.detected_issues] == ["reference_evidence_unavailable"]
    assert report.evidence["not_verifiable"] == ["reference_truth"]


def test_generated_output_resolver_finds_original_file_by_output_id(tmp_path) -> None:
    store = V3GeneratedOutputStore(tmp_path / "outputs")
    record = store.save_base64_output(
        job_id="job_doc55",
        candidate_id="candidate_doc55",
        asset_id="asset_doc55",
        provider="test_provider",
        model="test-model",
        encoded_image=_png_base64(),
        mime_type="image/png",
        output_format="png",
    )
    resolver = GeneratedOutputResolver(store)

    resolution = resolver.resolve_asset("job_doc55", _asset(record.output_id), project_id="project_doc55")

    assert resolution.status == "ready"
    assert resolution.output_id == record.output_id
    assert resolution.file_path == record.file_path
    assert Path(resolution.file_path).exists()
    assert resolution.width == 96
    assert resolution.height == 72


def test_generated_output_resolver_missing_output_becomes_safe_missing(tmp_path) -> None:
    resolver = GeneratedOutputResolver(V3GeneratedOutputStore(tmp_path / "outputs"))

    resolution = resolver.resolve_asset("job_doc55", _asset(None), project_id="project_doc55")

    assert resolution.status == "missing"
    assert resolution.warnings


def test_vision_inspector_fake_visible_text_becomes_retryable(tmp_path) -> None:
    resolver = GeneratedOutputResolver(V3GeneratedOutputStore(tmp_path / "outputs"))
    resolution = resolver.resolve_asset("job_doc55", _asset(None), project_id="project_doc55")
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        resolution,
        metadata={"post_generation_fake_issue_codes": ["visible_text_artifact"]},
    )

    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert report.retry_patch["negative_additions"]
    assert report.detected_issues[0]["code"] == "visible_text_artifact"


def test_vision_inspector_corner_watermark_trace_becomes_retryable(tmp_path) -> None:
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={"post_generation_fake_issue_codes": ["faint_corner_watermark", "lower_right_mark_artifact"]},
    )

    assert report.status == "fail_retryable"
    assert report.retryable is True
    patch_text = " ".join(
        [
            *report.retry_patch["negative_additions"],
            *report.retry_patch["artifact_repair"],
        ]
    )
    assert "lower-right logo" in patch_text
    assert "semi-transparent mark" in patch_text
    assert any(issue["code"] == "faint_corner_watermark" for issue in report.detected_issues)


def test_vision_inspector_product_label_issue_becomes_retryable(tmp_path) -> None:
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={"post_generation_fake_issue_codes": ["product_label_unreadable"]},
    )

    patch_text = " ".join(
        [
            *report.retry_patch["negative_additions"],
            *report.retry_patch["artifact_repair"],
            *report.retry_patch["product_reinforcement"],
        ]
    )
    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert report.detected_issues[0]["code"] == "product_label_unreadable"
    assert "readable" in patch_text
    assert "product label" in patch_text


def test_vision_inspector_ai_face_issue_becomes_retryable(tmp_path) -> None:
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={"post_generation_fake_issue_codes": ["plastic_skin", "template_smile"]},
    )

    patch_text = " ".join(
        [
            *report.retry_patch["negative_additions"],
            *report.retry_patch["artifact_repair"],
            *report.retry_patch["identity_reinforcement"],
            *report.retry_patch["prompt_additions"],
        ]
    )
    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert [issue["code"] for issue in report.detected_issues] == ["plastic_skin", "template_smile"]
    assert "over-smoothed skin" in patch_text
    assert "real photographed skin" in patch_text
    assert "varying expression" in patch_text


def test_vision_inspector_flags_openai_gpt_image_aigc_provenance_mismatch(tmp_path) -> None:
    inspector = VisionOutputInspector()

    report = inspector.inspect(_openai_resolution_with_aigc_metadata(tmp_path))

    issue_codes = [issue["code"] for issue in report.detected_issues]
    patch_text = " ".join(
        [
            *report.retry_patch["negative_additions"],
            *report.retry_patch["artifact_repair"],
        ]
    )
    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert "third_party_aigc_metadata" in issue_codes
    assert "provider_provenance_mismatch" in issue_codes
    assert "ai_generated_badge_trace" in issue_codes
    assert report.evidence["expected_openai_gpt_image"] is True
    assert report.evidence["has_aigc_metadata"] is True
    assert "third-party AIGC label" in patch_text


def test_vision_inspector_low_confidence_does_not_retry(tmp_path) -> None:
    resolver = GeneratedOutputResolver(V3GeneratedOutputStore(tmp_path / "outputs"))
    resolution = resolver.resolve_asset("job_doc55", _asset(None), project_id="project_doc55")
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        resolution,
        metadata={"post_generation_fake_issue_codes": ["visible_text_artifact"], "post_generation_fake_confidence": 0.4},
    )

    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.retry_patch == {}


def test_vision_inspector_unreadable_file_becomes_manual_review(tmp_path) -> None:
    broken = tmp_path / "broken.png"
    broken.write_text("not an image", encoding="utf-8")
    resolution = GeneratedOutputResolution(
        resolution_id="resolution_broken",
        job_id="job_doc55",
        candidate_id="candidate_broken",
        asset_id="asset_broken",
        output_id="output_broken",
        file_path=str(broken),
        status="ready",
    )
    inspector = VisionOutputInspector()

    report = inspector.inspect(resolution)

    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.detected_issues[0]["code"] == "file_unreadable"


def test_metadata_only_review_is_non_certifying_and_reports_unverifiable_dimensions(tmp_path) -> None:
    report = VisionOutputInspector().inspect(
        _ready_resolution(tmp_path),
        metadata={"vision_inspection_mode": "metadata_only"},
    )

    assert report.mode == "metadata_only"
    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.detected_issues[0]["code"] == "metadata_only_non_certifying"
    assert report.evidence["provenance"] == "metadata_only"
    assert report.evidence["not_verifiable"] == [
        "visual_quality",
        "reference_fidelity",
        "near_duplicate_or_role_collapse",
        "feedback_compliance",
    ]


def _internal_generation_metadata(service: V3ProductApiService, job_id: str) -> dict:
    """Read the durable audit record, not the browser/API projection."""

    record = service.job_store.get(job_id)
    assert record is not None and record.generation_result is not None
    return record.generation_result.metadata


def test_vision_inspector_fake_provider_error_does_not_retry(tmp_path) -> None:
    inspector = VisionOutputInspector()

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={"post_generation_fake_issue_codes": ["provider_error"]},
    )

    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.retry_patch == {}


def test_vision_inspector_calls_injected_real_provider_for_ready_file(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "fail_retryable",
            "confidence": 0.91,
            "issue_codes": ["watermark_or_signature"],
            "scores": {"overall": 0.44},
            "summary": ["V3 发现图片里有不该出现的标记"],
        }
    )
    inspector = VisionOutputInspector(vision_provider=provider)

    report = inspector.inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})

    assert provider.calls
    assert report.mode == "vision_model"
    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert "watermark" in " ".join(report.retry_patch["negative_additions"])


def test_live_pixel_feedback_and_similarity_verdicts_are_bounded_review_signals(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "pass",
            "confidence": 0.92,
            "issue_codes": [],
            "feedback_verdict": {"status": "violation", "violated_directions": ["too dark"]},
            "similarity_verdict": {
                "status": "near_duplicate",
                "compared_reference_output_ids": ["output_selected_dark"],
            },
        }
    )
    metadata = {
        "vision_inspection_mode": "vision_model",
        "capability_activation_plan": {
            "plan_id": "plan_doc109_feedback",
            "activation_mode": "enforced",
            "dependency_order": ["visual_grammar", "universal_visual_quality"],
        },
        "project_context_snapshot": {
            "negative_direction_notes": ["too dark"],
            "selected_visual_references": [
                {"source_type": "selected_output", "output_id": "output_selected_dark"}
            ],
        },
    }
    inspector = VisionOutputInspector(vision_provider=provider)

    report = inspector.inspect(_ready_resolution(tmp_path), metadata=metadata)
    prompt = _inspection_prompt(metadata)

    assert report.status == "fail_retryable"
    assert report.retryable is True
    assert {issue["code"] for issue in report.detected_issues} >= {
        "feedback_direction_not_resolved",
        "near_duplicate_risk",
    }
    assert report.evidence["feedback_review"]["feedback_verdict_status"] == "violation"
    assert report.evidence["feedback_review"]["similarity_verdict_status"] == "near_duplicate"
    assert "too dark" in prompt
    assert "Feedback acceptance contract:" in prompt


def test_live_pixel_feedback_review_is_manual_when_the_provider_cannot_verdict(tmp_path) -> None:
    metadata = {
        "vision_inspection_mode": "vision_model",
        "project_context_snapshot": {
            "negative_direction_notes": ["avoid the dark lighting"],
            "selected_visual_references": [
                {"source_type": "selected_output", "output_id": "output_selected_dark"}
            ],
        },
    }
    report = VisionOutputInspector(
        vision_provider=_StaticVisionProvider({"status": "pass", "confidence": 0.92, "issue_codes": []})
    ).inspect(_ready_resolution(tmp_path), metadata=metadata)

    assert report.status == "manual_review"
    assert report.retryable is False
    assert any(issue["code"] == "feedback_or_similarity_not_verifiable" for issue in report.detected_issues)


def test_vision_inspector_provider_unavailable_becomes_manual_review(tmp_path) -> None:
    inspector = VisionOutputInspector(vision_provider=_StaticVisionProvider({}, available=False))

    report = inspector.inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "vision_model"})

    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.detected_issues[0]["code"] == "vision_provider_unavailable"


def test_identity_vision_provider_failures_use_bounded_default_attempts(tmp_path, monkeypatch) -> None:
    class FailingVisionProvider:
        provider_name = "failing_vision"

        def __init__(self) -> None:
            self.calls = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
            self.calls += 1
            raise VisionInspectionProviderError("Request timed out.")

    monkeypatch.delenv("V3_VISION_INSPECTION_MAX_ATTEMPTS", raising=False)
    monkeypatch.setattr(
        "alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector.time.sleep",
        lambda _seconds: None,
    )
    provider = FailingVisionProvider()
    inspector = VisionOutputInspector(vision_provider=provider)

    report = inspector.inspect(
        _ready_resolution(tmp_path),
        metadata={
            "vision_inspection_mode": "hybrid",
            "require_real_images": True,
            "uploaded_assets": [{"asset_id": "face", "role": "face_reference"}],
        },
    )

    assert provider.calls == 1
    assert report.status == "manual_review"
    assert report.evidence["provider_review_attempts"] == 1


def test_hard_semantic_pixel_contract_does_not_retry_transient_reviewer_failure(tmp_path, monkeypatch) -> None:
    class FlakyVisionProvider:
        provider_name = "hard_semantic_flaky_vision"

        def __init__(self) -> None:
            self.calls = 0

        def available(self, *, force: bool = False) -> bool:
            return True

        def inspect(self, resolution, *, metadata=None):  # noqa: ANN001
            self.calls += 1
            if self.calls == 1:
                raise VisionInspectionProviderError("vision inspection returned empty output")
            return {"status": "pass", "confidence": 0.91, "issue_codes": []}

    monkeypatch.delenv("V3_VISION_INSPECTION_MAX_ATTEMPTS", raising=False)
    monkeypatch.setattr(
        "alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector.time.sleep",
        lambda _seconds: None,
    )
    provider = FlakyVisionProvider()
    report = VisionOutputInspector(vision_provider=provider).inspect(
        _ready_resolution(tmp_path),
        metadata={
            "vision_inspection_mode": "hybrid",
            "capability_execution_envelope": {
                "activation_plan": {"activation_mode": "enforced"},
                "resolved_constraint_ledger": {"hard_semantic_contract": True},
            },
        },
    )

    assert provider.calls == 1
    assert report.status == "manual_review"
    assert report.evidence["provider_review_attempts"] == 1
    assert report.retryable is False


def test_vision_timeout_detection_covers_sdk_and_gateway_messages() -> None:
    assert _is_timeout_error(TimeoutError("request stalled")) is True
    assert _is_timeout_error(RuntimeError("Request timed out.")) is True
    assert _is_timeout_error(RuntimeError("unsupported endpoint")) is False


def test_vision_inspector_real_provider_low_confidence_does_not_retry(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "fail_retryable",
            "confidence": 0.44,
            "issue_codes": ["visible_text_artifact"],
        }
    )
    inspector = VisionOutputInspector(vision_provider=provider)

    report = inspector.inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_mode": "hybrid"})

    assert report.status == "manual_review"
    assert report.retryable is False
    assert report.retry_patch == {}
    assert any(issue["code"] == "low_confidence_review" for issue in report.detected_issues)


def test_product_api_noncertified_doc55_signal_requires_manual_review_without_retry(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            post_generation_fake_issue_codes=("visible_text_artifact",),
            max_visual_retry_attempts=1,
        ),
    )

    retry_summary = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]
    retry_candidates = [candidate for candidate in generated.candidates if candidate.metadata.get("visual_auto_retry_output")]
    internal_metadata = _internal_generation_metadata(service, created.job_id)
    internal_review = internal_metadata["post_generation_review_package"]
    internal_retry = internal_metadata["visual_auto_retry"]

    assert generated.status == ProductJobStatusValue.GENERATED
    assert review["inspections"][0]["status"] == "fail_retryable"
    assert internal_review["real_review_signal_package"] is None
    assert internal_review["metadata"]["review_disposition"] == "manual_review_only"
    assert retry_summary["executed_count"] == 0
    assert retry_candidates == []
    assert internal_retry["records"] == []


def test_product_api_noncertified_aigc_provenance_issue_requires_manual_review(tmp_path) -> None:
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_openai_resolution_with_aigc_metadata(tmp_path)),
    )
    created = _create_general_job(service)

    generated = service.generate_job(
        created.job_id,
        {
            "quality_mode": "standard",
            "metadata": {},
        },
    )

    retry_summary = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]
    retry_candidates = [candidate for candidate in generated.candidates if candidate.metadata.get("visual_auto_retry_output")]
    issue_codes = [issue["code"] for issue in review["inspections"][0]["detected_issues"]]
    assert generated.status == ProductJobStatusValue.GENERATED
    assert review["inspections"][0]["status"] == "fail_retryable"
    assert review["real_pixel_review_certified"] is False
    assert "third_party_aigc_metadata" in issue_codes
    assert "provider_provenance_mismatch" in issue_codes
    assert retry_summary["enabled"] is True
    assert retry_summary["max_attempts"] == 1
    assert retry_summary["executed_count"] == 0
    assert retry_candidates == []


def test_product_api_low_confidence_doc55_signal_does_not_retry(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            post_generation_fake_issue_codes=("visible_text_artifact",),
            post_generation_fake_confidence=0.4,
            max_visual_retry_attempts=1,
        ),
    )

    retry_summary = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]

    assert generated.status == ProductJobStatusValue.GENERATED
    assert review["inspections"][0]["status"] == "manual_review"
    assert retry_summary["executed_count"] == 0
    assert not any(candidate.metadata.get("visual_auto_retry_output") for candidate in generated.candidates)


def test_human_realism_retry_skip_does_not_claim_a_retry_is_ready(tmp_path) -> None:
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(
            vision_provider=_StaticVisionProvider(
                {
                    "status": "fail_retryable",
                    "confidence": 0.92,
                    "issue_codes": ["human_skin_or_retouch"],
                }
            )
        ),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {"quality_mode": "standard"},
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="hybrid",
            max_visual_retry_attempts=1,
            # The static image is not a certified input to automatic retry.
            force_visual_retry_issue_codes=("human_skin_or_retouch",),
        ),
    )

    retry = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]
    internal_retry = _internal_generation_metadata(service, created.job_id)["visual_auto_retry"]

    assert retry["executed_count"] == 0
    assert retry["records"][0]["status"] == "skipped"
    assert internal_retry["records"][0]["blocked_reason"] == "human_realism_manual_confirmation"
    assert any("manual confirmation" in line.lower() for line in review["user_visible_summary"])
    assert not any("retry is ready" in line.lower() for line in review["user_visible_summary"])


def test_doc118_verified_manual_review_withholds_final_delivery_and_replaces_planning_hint(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "fail_retryable",
            "confidence": 0.44,
            "issue_codes": ["visible_text_artifact"],
        }
    )
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="hybrid",
            max_visual_retry_attempts=1,
        ),
    )

    review = generated.metadata["post_generation_review"]
    delivery = generated.metadata["final_delivery"]

    assert review["inspections"][0]["mode"] == "hybrid"
    assert review["inspections"][0]["verification_state"] == "verified"
    assert review["inspections"][0]["status"] == "manual_review"
    assert generated.metadata["visual_auto_retry"]["executed_count"] == 0
    assert generated.metadata["visual_auto_retry"]["manual_confirmation_required"] is True
    assert delivery == {
        "final_delivery_status": "withheld_manual_confirmation",
        "automatic_delivery_available": False,
        "manual_confirmation_required": True,
        "reviewed_output_count": 1,
        "final_delivery_output_count": 0,
        "delivery_gate_applies": True,
    }
    assert generated.asset_series == []
    assert generated.candidates == []
    assert generated.general_creative is not None
    assert any("Generated pixels were checked through hybrid." == item for item in generated.general_creative.review_hints)
    assert not any("metadata-only" in item.lower() or "no candidate pixels" in item.lower() for item in generated.general_creative.review_hints)
    assert generated.metadata["post_generation_review"]["recommended_output_ids"] == []
    assert generated.metadata["post_generation_review"]["hidden_output_ids"] == []

    selection = service.select_result(created.job_id, {})

    assert selection.selected_result.metadata["selection_status"] == "final_delivery_withheld"
    assert selection.selected_result.metadata["manual_confirmation_required"] is True
    assert selection.metadata["selection_held"] is True
    assert selection.metadata["hold_reason"] == "withheld_manual_confirmation"


@pytest.mark.parametrize("issue,confidence,available", [
    ("visible_text_artifact", .44, True),
    ("lighting_mismatch", .95, True),
    ("role_collapse", .95, True),
    ("vision_provider_unavailable", .95, False),
])
def test_general_keeps_bound_image_without_faking_visual_approval(tmp_path, issue, confidence, available):
    provider = _StaticVisionProvider({
        "status": "fail_retryable", "confidence": confidence, "issue_codes": [issue],
        "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
    }, available=available)
    service = _service(tmp_path, output_resolver=_BoundReadyResolver(_ready_resolution(tmp_path)),
                       vision_inspector=VisionOutputInspector(vision_provider=provider))
    created = _create_general_job(service)
    generated = service.generate_job_with_continuation(
        created.job_id, {"quality_mode": "standard"},
        continuation=GenerateContinuation(job_id=created.job_id, vision_inspection_mode="vision_model",
                                          max_visual_retry_attempts=0),
    )
    final = generated.metadata["final_delivery"]
    assert final["automatic_delivery_available"] is True
    assert final["final_delivery_output_count"] == 1 and final["reviewed_output_count"] == int(available)
    assert not final["manual_confirmation_required"]
    assert len(generated.asset_series) == len(generated.candidates) == 1
    review = generated.metadata["post_generation_review"]
    assert review["inspections"][0]["status"] != "pass"
    assert review["recommended_output_ids"] == [review["inspections"][0]["output_id"]]
    assert generated.metadata["visual_auto_retry"]["executed_count"] == 0
    from alchemy_creative_agent_3_0.app.project_mode.service import V3ProjectModeService

    output = SimpleNamespace(output_id=review["recommended_output_ids"][0])
    projection = V3ProjectModeService._public_output_review_projection(generated, output)
    assert projection["certification_state"] == "advisory"
    assert V3ProjectModeService._review_projection_allows_project_delivery(projection)
    result = service.job_store.get(created.job_id).generation_result.model_copy(deep=True)
    package = result.metadata["post_generation_review_package"]
    assert service._public_final_delivery_projection(result)[1] == {output.output_id}
    package["inspections"][0]["detected_issues"].append({"code": "policy_or_safety_block"})
    assert service._public_final_delivery_projection(result)[1] == set()
    package["inspections"][0]["detected_issues"].pop()
    package["resolutions"][0]["job_id"] = "unrelated"
    assert service._public_final_delivery_projection(result)[1] == set()


def test_general_exhausted_quality_retry_delivers_only_the_bound_winner(tmp_path):
    provider = _StaticVisionProvider({
        "status": "fail_retryable", "confidence": .93, "issue_codes": ["visible_text_artifact"],
        "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
    })
    service = _service(tmp_path, output_resolver=_BoundReadyResolver(_ready_resolution(tmp_path)),
                       vision_inspector=VisionOutputInspector(vision_provider=provider))
    created = _create_general_job(service)
    generated = service.generate_job_with_continuation(
        created.job_id, {"quality_mode": "standard"},
        continuation=GenerateContinuation(job_id=created.job_id, vision_inspection_mode="vision_model",
                                          max_visual_retry_attempts=1),
    )
    internal = _internal_generation_metadata(service, created.job_id)
    assert generated.metadata["visual_auto_retry"]["executed_count"] == 1
    assert len(internal["post_generation_review_package"]["review_attempts"]) == 2
    assert not internal["reviewed_delivery_preference"]["latest_attempt_won"]
    assert generated.metadata["final_delivery"]["final_delivery_output_count"] == 1
    assert len(generated.asset_series) == len(generated.candidates) == 1
    assert generated.metadata["post_generation_review"]["recommended_output_ids"] == (
        internal["reviewed_delivery_preference"]["preferred_output_ids"]
    )
    # Re-enter settlement from the persisted job. The interrupted retry has
    # no billable output, and a second settlement pass must not debit again.
    from alchemy_creative_agent_3_0.tests.test_v3_account_image_billing import (
        PRICE, USER_ID, V3AccountImageBillingCheckpoint, Wallet,
    )

    wallet = Wallet()
    service.account_image_billing = wallet
    record = service.job_store.get(created.job_id)
    record.request.metadata["veyra_user_id"] = USER_ID
    record.account_image_billing = V3AccountImageBillingCheckpoint(user_id=USER_ID, unit_price=PRICE)
    service._finalize_reviewed_image_delivery(record)
    service._finalize_reviewed_image_delivery(service.job_store.get(created.job_id))
    assert wallet.debit_calls == [(USER_ID, PRICE, created.job_id)]


def test_doc118_verified_warning_remains_eligible_for_final_delivery(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "warning",
            "confidence": 0.93,
            "issue_codes": [],
            "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
        }
    )
    service = _service(
        tmp_path,
        output_resolver=_BoundReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=0,
        ),
    )

    assert generated.metadata["post_generation_review"]["inspections"][0]["status"] == "warning"
    assert generated.metadata["final_delivery"]["final_delivery_status"] == "ready"
    assert generated.metadata["final_delivery"]["automatic_delivery_available"] is True
    assert len(generated.asset_series) == 1
    assert len(generated.candidates) == 1


def test_product_api_real_vision_signal_triggers_retry_and_inspects_retry_output(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "fail_retryable",
            "confidence": 0.88,
            "issue_codes": ["visible_text_artifact"],
            "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
            "summary": ["V3 发现图片里有多余文字"],
        }
    )
    service = _service(
        tmp_path,
        output_resolver=_DistinctAttemptReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=1,
        ),
    )

    retry_summary = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]
    internal_review = _internal_generation_metadata(service, created.job_id)["post_generation_review_package"]

    assert generated.status == ProductJobStatusValue.GENERATED
    assert review["inspections"][0]["mode"] == "vision_model"
    assert review["inspections"][0]["status"] == "fail_retryable"
    assert retry_summary["executed_count"] == 1
    assert len(provider.calls) >= 2
    assert internal_review["final_review"]["status"] == "failed_after_retry"
    assert internal_review["final_review"]["additional_retry_allowed"] is False
    assert [attempt["stage"] for attempt in internal_review["review_attempts"]] == ["initial", "final_retry"]


def test_product_api_hides_planning_only_review_warning_after_live_pixel_review(tmp_path) -> None:
    provider = _StaticVisionProvider(
        {
            "status": "pass",
            "confidence": 0.95,
            "issue_codes": [],
            "summary": ["The final pixels passed live review."],
        }
    )
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=0,
        ),
    )

    assert generated.status == ProductJobStatusValue.GENERATED
    assert generated.metadata["post_generation_review"]["inspections"][0]["mode"] == "vision_model"
    internal_review = _internal_generation_metadata(service, created.job_id)["post_generation_review_package"]
    assert internal_review["quality_review_reports"][0]["review_mode"] == "vision_model"
    assert not any("output_review_metadata_only" in warning for warning in generated.warnings)


def test_product_api_review_context_preserves_exact_user_direction(tmp_path) -> None:
    """The shared pixel reviewer must receive prompt-owned channels explicitly.

    A generated output can legitimately change wardrobe, background, hair
    styling, or lighting relative to an identity reference.  The reviewer
    needs the original request to distinguish those prompt-owned changes from
    identity/reference leakage; the public review payload remains unchanged.
    """

    provider = _StaticVisionProvider(
        {
            "status": "pass",
            "confidence": 0.96,
            "issue_codes": [],
            "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
        }
    )
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    user_input = (
        "Create a natural real-camera portrait of the same person in a "
        "plain white studio with a soft gray top and neutral lighting."
    )
    created = service.create_job(
        {
            "user_input": user_input,
            "scenario_selection": {"scenario_id": "general_creative"},
            "metadata": {"requested_image_count": 1},
        }
    )

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=0,
        ),
    )

    assert generated.metadata["post_generation_review"]["inspections"][0]["status"] == "pass"
    assert provider.metadata_calls
    review_metadata = provider.metadata_calls[0]
    assert review_metadata["user_input"] == user_input
    assert review_metadata["original_user_input"] == user_input


def test_product_api_retry_review_becomes_authoritative_and_preserves_initial_failure(tmp_path) -> None:
    provider = _SequencedVisionProvider(
        [
            {
                "status": "fail_retryable",
                "confidence": 0.91,
                "issue_codes": ["visible_text_artifact"],
                "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
                "summary": ["V3 found extra text in the first output."],
            },
            {
                "status": "pass",
                "confidence": 0.93,
                "issue_codes": [],
                "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
                "summary": ["The retry output passed the visual review."],
            },
        ]
    )
    service = _service(
        tmp_path,
        output_resolver=_DistinctAttemptReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=1,
        ),
    )

    review = generated.metadata["post_generation_review"]
    internal_metadata = _internal_generation_metadata(service, created.job_id)
    internal_review = internal_metadata["post_generation_review_package"]
    history = internal_review["review_attempts"]
    final_review = internal_review["final_review"]

    assert len(provider.calls) == 2
    assert [attempt["stage"] for attempt in history] == ["initial", "final_retry"]
    assert history[0]["statuses"] == ["fail_retryable"]
    assert history[0]["issue_codes"] == ["visible_text_artifact"]
    assert history[1]["statuses"] == ["pass"]
    assert review["inspections"][0]["status"] == "pass"
    assert final_review["status"] == "pass"
    assert final_review["additional_retry_allowed"] is False
    assert generated.metadata["visual_auto_retry"]["executed_count"] == 1
    cluster_review = internal_metadata["shared_capabilities"]["visual_cluster"]["post_generation_review_package"]
    assert cluster_review["final_review"]["status"] == "pass"


def test_doc95_worse_retry_does_not_replace_stronger_initial_attempt(tmp_path) -> None:
    provider = _SequencedVisionProvider(
        [
            {
                "status": "fail_retryable",
                "confidence": 0.94,
                "issue_codes": ["visible_text_artifact"],
                "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
                "scores": {
                    "same_person_readability": 0.96,
                    "prompt_owned_channel_obedience": 0.95,
                    "human_realism": 0.91,
                    "commercial_finish": 0.90,
                },
            },
            {
                "status": "fail_retryable",
                "confidence": 0.92,
                "issue_codes": ["visible_text_artifact"],
                "human_naturalness_verdict": {"status": "pass", "issue_codes": []},
                "scores": {
                    "same_person_readability": 0.55,
                    "prompt_owned_channel_obedience": 0.72,
                    "human_realism": 0.67,
                    "commercial_finish": 0.70,
                },
            },
        ]
    )
    service = _service(
        tmp_path,
        output_resolver=_DistinctAttemptReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=provider),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=1,
        ),
    )

    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    preference = record.generation_result.metadata["reviewed_delivery_preference"]
    assert preference["preferred_attempt_index"] == 0
    assert preference["latest_attempt_won"] is False
    assert preference["ranked_attempts"][0]["score"] > preference["ranked_attempts"][1]["score"]


def test_doc95_delivery_selection_compares_each_suite_role_independently(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    generated = record.generation_result

    def inspection(output_id: str, asset_id: str, score: float, issue_code: str | None = None) -> dict:
        return {
            "output_id": output_id,
            "asset_id": asset_id,
            "status": "fail_retryable" if issue_code else "warning",
            "detected_issues": [{"code": issue_code}] if issue_code else [],
            "score_card": {
                "same_person_readability": score,
                "prompt_owned_channel_obedience": score,
                "human_realism": score,
                "commercial_finish": score,
            },
        }

    package = {
        "review_attempts": [
            {
                "stage": "initial",
                "attempt_index": 0,
                "output_ids": ["initial_a", "initial_b"],
                "statuses": ["warning"],
                "issue_codes": [],
                "inspections": [inspection("initial_a", "role_a", 0.94), inspection("initial_b", "role_b", 0.62)],
            },
            {
                "stage": "final_retry",
                "attempt_index": 1,
                "output_ids": ["retry_a", "retry_b"],
                "statuses": ["warning"],
                "issue_codes": [],
                "inspections": [
                    inspection("retry_a", "role_a", 0.99, "same_type_not_same_person"),
                    inspection("retry_b", "role_b", 0.91),
                ],
            },
        ]
    }
    candidate = generated.model_copy(
        update={"metadata": {**dict(generated.metadata), "post_generation_review_package": package}}
    )

    preferred = service._apply_reviewed_delivery_preference(candidate)  # noqa: SLF001
    preference = preferred.metadata["reviewed_delivery_preference"]

    assert preference["selection_scope"] == "per_asset_role"
    assert set(preference["preferred_output_ids"]) == {"initial_a", "retry_b"}
    assert preference["preferred_attempt_index"] is None
    retry_a = next(item for item in preference["ranked_outputs"] if item["output_id"] == "retry_a")
    assert retry_a["hard_gate_passed"] is False
    assert retry_a["hard_gate_failures"] == ["identity_truth_not_respected"]


def test_retry_winner_projection_keeps_old_and_new_role_winners_with_own_receipts(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    result = record.generation_result

    def inspection(output_id: str, asset_id: str, status: str, score: float) -> dict:
        return {
            "inspection_id": f"inspection_{output_id}",
            "output_id": output_id,
            "asset_id": asset_id,
            "status": status,
            "mode": "vision_model",
            "verification_state": "verified",
            "evidence": {"provider_pixel_result_certified": True},
            "detected_issues": [],
            "score_card": {
                "same_person_readability": score,
                "prompt_owned_channel_obedience": score,
                "human_realism": score,
                "commercial_finish": score,
            },
        }

    def package(package_id: str, rows: list[dict]) -> dict:
        resolutions = [
            {
                "resolution_id": f"resolution_{row['output_id']}",
                "job_id": created.job_id,
                "output_id": row["output_id"],
                "asset_id": row["asset_id"],
                "candidate_id": f"candidate_{row['output_id']}",
                "status": "ready",
            }
            for row in rows
        ]


        plans = {}
        digests = {}
        for row in rows:
            output_id = row["output_id"]
            plan = {
                "contract_version": "review_evidence_plan_v1",
                "plan_id": f"plan_{output_id}",
                "job_id": created.job_id,
                "output_id": output_id,
                "review_mode": "real_pixel",
                "channels": {
                    "product_truth": {
                        "applicability": "not_applicable",
                        "evidence_state": "not_applicable",
                    },
                    "person_identity": {
                        "applicability": "not_applicable",
                        "evidence_state": "not_applicable",
                    },
                    "prompt_semantics": {
                        "applicability": "required",
                        "evidence_state": "available",
                        "evidence_ids": ["prompt_contract"],
                        "source_type": "prompt_contract",
                    },
                    "selected_output": {
                        "applicability": "required",
                        "evidence_state": "available",
                        "evidence_ids": [output_id],
                    },
                },
                "source_binding_digest": f"binding_{output_id}",
                "review_plan_digest": "pending",
            }
            plan = ReviewEvidencePlan.model_validate(plan).model_dump(mode="json")
            plan["review_plan_digest"] = review_plan_digest(plan)
            plans[output_id] = plan
            digests[output_id] = plan["review_plan_digest"]
        return {
            "package_id": package_id,
            "job_id": created.job_id,
            "review_evidence_receipt_status": "complete",
            "review_evidence_receipt_errors": [],
            "resolutions": resolutions,
            "review_evidence_plans": plans,
            "review_evidence_plan_digests": digests,
            "inspections": rows,
        }

    initial_package = package(
        "initial_package",
        [
            inspection("old_a", "role_z", "warning", 0.93),
            inspection("old_b", "role_b", "fail_final", 0.35),
        ],
    )
    retry_package = package(
        "retry_package",
        [
            inspection("new_a", "role_z", "fail_final", 0.31),
            inspection("new_b", "role_b", "warning", 0.91),
        ],
    )
    initial_package["user_visible_summary"] = ["The initial batch included one failed image."]
    retry_package["user_visible_summary"] = ["The latest retry still has an unresolved image failure."]
    initial = result.model_copy(
        update={
            "metadata": {
                **dict(result.metadata),
                "post_generation_review_package": initial_package,
            }
        }
    )
    retry = result.model_copy(
        update={
            "metadata": {
                **dict(result.metadata),
                "visual_auto_retry_attempt": 1,
                "post_generation_review_package": retry_package,
            }
        }
    )

    merged = service._merge_retry_generation_result(  # noqa: SLF001 - real retry merge boundary
        initial,
        retry,
        records=[],
        max_attempts=1,
    )
    preferred = service._apply_reviewed_delivery_preference(merged)  # noqa: SLF001 - real winner selection
    final_delivery, eligible_output_ids, _eligible_asset_ids = service._public_final_delivery_projection(  # noqa: SLF001 - public authority
        preferred
    )

    assert preferred.metadata["reviewed_delivery_preference"]["preferred_output_ids"] == ["old_a", "new_b"]
    assert eligible_output_ids == {"old_a", "new_b"}, preferred.metadata["post_generation_review_package"]
    assert final_delivery["final_delivery_status"] == "ready"
    review_attempts = preferred.metadata["post_generation_review_package"]["review_attempts"]
    assert [item["review_evidence_receipt_status"] for item in review_attempts] == ["complete", "complete"]
    projected_package = preferred.metadata["post_generation_review_package"]
    assert projected_package["review_evidence_receipt_status"] == "complete", projected_package
    assert {item["output_id"] for item in projected_package["inspections"]} == {"old_a", "new_b"}
    assert set(projected_package["review_evidence_plans"]) == {"old_a", "new_b"}
    assert {item["output_id"] for item in projected_package["resolutions"]} == {"old_a", "new_b"}
    assert projected_package["user_visible_summary"] == [
        "V3 checked the final selected images.",
        "The final selected set is usable with minor warnings.",
    ]
    assert service._public_post_generation_review(projected_package)["user_visible_summary"] == [  # noqa: SLF001
        "V3 checked the final selected images.",
        "The final selected set is usable with minor warnings.",
    ]


def _store_mixed_review_selection_job(service: V3ProductApiService, tmp_path: Path) -> tuple[str, dict[str, str]]:
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    base_result = record.generation_result
    base_asset = base_result.asset_pack.assets[0]
    ids = {
        "good_asset": "asset_selection_good",
        "bad_asset": "asset_selection_bad",
        "good_candidate": "candidate_selection_good",
        "bad_candidate": "candidate_selection_bad",
        "good_output": "v3_output_00000000000000001001",
        "bad_output": "v3_output_00000000000000001002",
    }

    def packaged(asset_id: str, candidate_id: str, output_id: str) -> PackagedAsset:
        return base_asset.model_copy(
            update={
                "asset_id": asset_id,
                "metadata": {
                    **dict(base_asset.metadata or {}),
                    "selected_candidate_id": candidate_id,
                    "candidate_metadata": {
                        **dict((base_asset.metadata or {}).get("candidate_metadata") or {}),
                        "candidate_id": candidate_id,
                        "output_id": output_id,
                    },
                },
            }
        )

    package = {
        "review_evidence_receipt_status": "complete",
        "review_evidence_receipt_errors": [],
        "inspections": [
            {
                "inspection_id": "inspection_selection_good",
                "output_id": ids["good_output"],
                "asset_id": ids["good_asset"],
                "mode": "vision_model",
                "verification_state": "verified",
                "status": "warning",
                "evidence": {"provider_pixel_result_certified": True},
                "detected_issues": [],
            },
            {
                "inspection_id": "inspection_selection_bad",
                "output_id": ids["bad_output"],
                "asset_id": ids["bad_asset"],
                "mode": "vision_model",
                "verification_state": "verified",
                "status": "fail_final",
                "evidence": {"provider_pixel_result_certified": True},
                "detected_issues": [{"code": "visible_text_artifact"}],
            },
        ],
    }
    updated = base_result.model_copy(
        update={
            "asset_pack": base_result.asset_pack.model_copy(
                update={
                    "assets": [
                        packaged(ids["good_asset"], ids["good_candidate"], ids["good_output"]),
                        packaged(ids["bad_asset"], ids["bad_candidate"], ids["bad_output"]),
                    ]
                }
            ),
            "metadata": {**dict(base_result.metadata), "post_generation_review_package": package},
        }
    )
    record.generation_result = updated
    record.status = ProductJobStatusValue.GENERATED
    service.job_store.save(record)
    return created.job_id, ids


@pytest.mark.parametrize(
    ("selection", "expected_selected"),
    [
        ({}, "good"),
        ({"selected_asset_ids": ["asset_selection_good"]}, "good"),
        (
            {
                "selected_asset_ids": ["asset_selection_good"],
                "selected_candidate_ids": ["candidate_selection_good"],
            },
            "good",
        ),
    ],
)
def test_formal_selection_defaults_to_and_accepts_only_eligible_output(tmp_path, selection, expected_selected) -> None:
    service = _service(tmp_path)
    job_id, ids = _store_mixed_review_selection_job(service, tmp_path)

    response = service.select_result(job_id, selection)

    assert response.selected_result.metadata["selection_status"] == "selected"
    assert response.selected_result.selected_asset_ids == [ids[f"{expected_selected}_asset"]]
    assert response.selected_result.selected_candidate_ids == [ids[f"{expected_selected}_candidate"]]


@pytest.mark.parametrize(
    "selection",
    [
        {"selected_asset_ids": ["asset_selection_bad"]},
        {"selected_asset_ids": ["asset_selection_good", "asset_selection_bad"]},
        {"selected_asset_ids": ["asset_selection_unknown"]},
    ],
)
def test_formal_selection_rejects_ineligible_mixed_and_unknown_ids_atomically(tmp_path, selection) -> None:
    service = _service(tmp_path)
    job_id, _ids = _store_mixed_review_selection_job(service, tmp_path)

    response = service.select_result(job_id, selection)
    record = service.job_store.get(job_id)

    assert response.selected_result.metadata["selection_status"] == "ineligible_selection_rejected"
    assert response.status == ProductJobStatusValue.GENERATED
    assert record is not None and record.status == ProductJobStatusValue.GENERATED
    assert record.selected_result is None
    assert response.selected_result.selected_asset_ids == []


def test_unreviewed_explicit_candidate_browsing_remains_non_delivery_selection(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    candidate_id = record.generation_result.asset_pack.assets[0].metadata["selected_candidate_id"]

    response = service.select_result(created.job_id, {"selected_candidate_ids": [candidate_id]})

    assert response.selected_result.metadata["selection_status"] == "selected"
    assert response.job_status.metadata["final_delivery"]["final_delivery_status"] == "not_evaluated"


def test_unreviewed_candidate_browsing_rejects_unknown_ids(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})

    response = service.select_result(created.job_id, {"selected_candidate_ids": ["candidate_missing"]})
    record = service.job_store.get(created.job_id)

    assert response.selected_result.metadata["selection_status"] == "ineligible_selection_rejected"
    assert response.selected_result.selected_candidate_ids == []
    assert record is not None and record.selected_result is None


def test_legacy_no_review_empty_default_selection_is_rejected_without_mutation(tmp_path) -> None:
    service = _service(tmp_path)
    job_id, _ids = _store_mixed_review_selection_job(service, tmp_path)
    record = service.job_store.get(job_id)
    assert record is not None and record.generation_result is not None
    result = record.generation_result.model_copy(deep=True)
    result.asset_pack = result.asset_pack.model_copy(update={"assets": []})
    result.metadata.pop("post_generation_review_package", None)
    record.generation_result = result
    service.job_store.save(record)

    response = service.select_result(job_id, {})

    assert response.selected_result.metadata["selection_status"] == "ineligible_selection_rejected"
    assert response.selected_result.metadata["reason"] == "no_matching_asset"
    assert response.selected_result.selected_asset_ids == []
    persisted = service.job_store.get(job_id)
    assert persisted is not None
    assert persisted.status == ProductJobStatusValue.GENERATED
    assert persisted.selected_result is None


def test_doc96_unreviewed_retry_cannot_replace_reviewed_initial_output(tmp_path) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None

    package = {
        "review_attempts": [
            {
                "stage": "initial",
                "attempt_index": 0,
                "output_ids": ["reviewed_initial"],
                "statuses": ["fail_retryable"],
                "issue_codes": ["identity_drift"],
                "inspections": [
                    {
                        "output_id": "reviewed_initial",
                        "asset_id": "same_role",
                        "status": "fail_retryable",
                        "detected_issues": [{"code": "identity_drift"}],
                        "score_card": {
                            "same_person_readability": 0.76,
                            "prompt_owned_channel_obedience": 0.86,
                            "human_realism": 0.78,
                            "commercial_finish": 0.82,
                        },
                    }
                ],
            },
            {
                "stage": "final_retry",
                "attempt_index": 1,
                "output_ids": ["unreviewed_retry"],
                "statuses": ["manual_review"],
                "issue_codes": ["provider_error"],
                "inspections": [
                    {
                        "output_id": "unreviewed_retry",
                        "asset_id": "same_role",
                        "status": "manual_review",
                        "detected_issues": [{"code": "provider_error"}],
                        "score_card": {"overall": 0.90},
                    }
                ],
            },
        ]
    }
    candidate = record.generation_result.model_copy(
        update={"metadata": {**dict(record.generation_result.metadata), "post_generation_review_package": package}}
    )

    preferred = service._apply_reviewed_delivery_preference(candidate)  # noqa: SLF001
    preference = preferred.metadata["reviewed_delivery_preference"]

    assert preference["preferred_output_ids"] == ["reviewed_initial"]
    retry = next(item for item in preference["ranked_outputs"] if item["output_id"] == "unreviewed_retry")
    assert retry["review_unavailable"] is True
    assert "review_unavailable" in retry["hard_gate_failures"]
    delivery, eligible_output_ids, _eligible_asset_ids = service._public_final_delivery_projection(preferred)  # noqa: SLF001
    assert eligible_output_ids == set()
    assert delivery["automatic_delivery_available"] is False
    assert delivery["final_delivery_output_count"] == 0


@pytest.mark.parametrize("retry_status", ["manual_review", "fail_retryable"])
def test_delivery_eligible_initial_role_beats_pending_retry_with_new_asset_ids(tmp_path, retry_status: str) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None

    def inspection(output_id: str, asset_id: str, candidate_id: str, status: str, score: float) -> dict:
        return {
            "inspection_id": f"inspection_{output_id}",
            "output_id": output_id,
            "asset_id": asset_id,
            "candidate_id": candidate_id,
            "mode": "vision_model",
            "verification_state": "verified",
            "evidence": {"provider_pixel_result_certified": True},
            "status": status,
            "detected_issues": ([{"code": "visible_text_artifact"}] if status == "fail_retryable" else []),
            "score_card": {"overall": score},
        }

    def attempt(stage: str, attempt_index: int, outputs: list[tuple[str, str, str, str, float]]) -> dict:
        rows = [inspection(*output) for output in outputs]
        plans: dict[str, dict] = {}
        digests: dict[str, str] = {}
        for row in rows:
            output_id = row["output_id"]
            plan = ReviewEvidencePlan.model_validate(
                {
                    "contract_version": "review_evidence_plan_v1",
                    "plan_id": f"plan_{output_id}",
                    "job_id": created.job_id,
                    "output_id": output_id,
                    "review_mode": "real_pixel",
                    "channels": {
                        "product_truth": {"applicability": "not_applicable", "evidence_state": "not_applicable"},
                        "person_identity": {"applicability": "not_applicable", "evidence_state": "not_applicable"},
                        "prompt_semantics": {
                            "applicability": "required",
                            "evidence_state": "available",
                            "evidence_ids": ["prompt_contract"],
                            "source_type": "prompt_contract",
                        },
                        "selected_output": {
                            "applicability": "required",
                            "evidence_state": "available",
                            "evidence_ids": [output_id],
                        },
                    },
                    "source_binding_digest": f"binding_{output_id}",
                    "review_plan_digest": "pending",
                }
            ).model_dump(mode="json")
            plan["review_plan_digest"] = review_plan_digest(plan)
            plans[output_id] = plan
            digests[output_id] = plan["review_plan_digest"]
        return {
            "stage": stage,
            "attempt_index": attempt_index,
            "output_ids": [row["output_id"] for row in rows],
            "statuses": [row["status"] for row in rows],
            "issue_codes": sorted({issue["code"] for row in rows for issue in row["detected_issues"]}),
            "review_evidence_receipt_status": "complete",
            "review_evidence_receipt_errors": [],
            "resolutions": [
                {
                    "resolution_id": f"resolution_{row['output_id']}",
                    "job_id": created.job_id,
                    "output_id": row["output_id"],
                    "asset_id": row["asset_id"],
                    "candidate_id": row["candidate_id"],
                    "status": "ready",
                }
                for row in rows
            ],
            "review_evidence_plans": plans,
            "review_evidence_plan_digests": digests,
            "doc276_face_integrity_required_output_ids": [],
            "inspections": rows,
        }

    package = {
        "review_attempts": [
            attempt(
                "initial",
                0,
                [
                    ("deliverable_initial", "hero_asset_old", "candidate_hero_old", "pass", 0.10),
                    ("failed_sibling", "context_asset_old", "candidate_context_old", "fail_retryable", 0.10),
                ],
            ),
            attempt(
                "final_retry",
                1,
                [
                    ("pending_retry", "hero_asset_new", "candidate_hero_new", retry_status, 1.0),
                    ("new_sibling", "context_asset_new", "candidate_context_new", "pass", 1.0),
                ],
            ),
        ]
    }
    candidate = record.generation_result.model_copy(
        update={
            "metadata": {
                **dict(record.generation_result.metadata),
                "post_generation_review_package": package,
                "specialized_role_execution": {
                    "roles": [
                        {
                            "role_key": "hero",
                            "candidate_id": "candidate_hero_new",
                            "previous_candidate_ids": ["candidate_hero_old"],
                        },
                        {
                            "role_key": "context",
                            "candidate_id": "candidate_context_new",
                            "previous_candidate_ids": ["candidate_context_old"],
                        },
                    ]
                },
            }
        }
    )

    preferred = service._apply_reviewed_delivery_preference(candidate)  # noqa: SLF001 - preference regression

    assert set(preferred.metadata["reviewed_delivery_preference"]["preferred_output_ids"]) == {
        "deliverable_initial",
        "new_sibling",
    }


def test_unreviewed_browse_selection_does_not_apply_brand_memory(tmp_path, monkeypatch) -> None:
    service = _service(tmp_path)
    created = _create_general_job(service)
    service.generate_job(created.job_id, {"quality_mode": "standard", "metadata": {}})
    record = service.job_store.get(created.job_id)
    assert record is not None and record.generation_result is not None
    asset = record.generation_result.asset_pack.assets[0]
    candidate_id = asset.metadata["selected_candidate_id"]
    result = record.generation_result.model_copy(deep=True)
    result.asset_pack.brand_memory_update = MemoryUpdate(
        memory_update_id="memory_unreviewed_browse",
        brand_id="brand_unreviewed_browse",
        action="propose",
        accepted_asset_ids=[asset.asset_id],
        new_reference_assets=[
            ReferenceAsset(
                asset_id="ref_unreviewed_browse",
                asset_type="accepted_generated_candidate",
                source="v3_generation_loop",
                metadata={"candidate_id": candidate_id, "asset_id": asset.asset_id},
            )
        ],
    )
    record.generation_result = result
    service.job_store.save(record)
    applied: list[MemoryUpdate] = []
    monkeypatch.setattr(
        service.brand_profile_service,
        "apply_memory_update",
        lambda update: applied.append(update) or object(),
    )

    response = service.select_result(
        created.job_id,
        {"selected_candidate_ids": [candidate_id], "apply_memory_update": True},
    )

    assert response.selected_result.metadata["selection_status"] == "selected"
    assert response.job_status.metadata["final_delivery"]["final_delivery_status"] == "not_evaluated"
    assert response.selected_result.memory_update_applied is False
    assert response.selected_result.memory_update_id is None
    assert applied == []


def test_product_api_provider_unavailable_does_not_retry(tmp_path) -> None:
    service = _service(
        tmp_path,
        output_resolver=_StaticReadyResolver(_ready_resolution(tmp_path)),
        vision_inspector=VisionOutputInspector(vision_provider=_StaticVisionProvider({}, available=False)),
    )
    created = _create_general_job(service)

    generated = service.generate_job_with_continuation(
        created.job_id,
        {
            "quality_mode": "standard",
        },
        continuation=GenerateContinuation(
            job_id=created.job_id,
            vision_inspection_mode="vision_model",
            max_visual_retry_attempts=1,
        ),
    )

    retry_summary = generated.metadata["visual_auto_retry"]
    review = generated.metadata["post_generation_review"]

    assert review["inspections"][0]["status"] == "manual_review"
    assert review["inspections"][0]["detected_issues"][0]["code"] == "vision_provider_unavailable"
    assert retry_summary["executed_count"] == 0
    assert generated.metadata["final_delivery"] == {
        "final_delivery_status": "withheld_manual_confirmation",
        "automatic_delivery_available": False,
        "manual_confirmation_required": True,
        "reviewed_output_count": 0,
        "final_delivery_output_count": 0,
        "delivery_gate_applies": True,
    }
    assert generated.asset_series == []
    assert generated.candidates == []
