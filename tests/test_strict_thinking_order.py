"""A legacy provider setting must never become the dispatch authority."""
import asyncio
import json
import sys
from types import SimpleNamespace

import httpx
import pytest

from app.config import settings
from app.services import alchemy_lab_llm, work_intensity
from alchemy_creative_agent_3_0.app.model_routing import build_v3_model_candidates
from custom_media_agent_2_0.app.services.model_routing import configured_fallback_models, visual_review_models

ORDER = ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
PROVIDER_400 = {"type": "upstream_error", "message": "The request could not be processed. Please check the request parameters."}


@pytest.mark.parametrize("base,expected", [
    ("https://aiself.vip/v1", "gpt-6.3-astra-alchemy-structured"),
    ("https://AISELF.vip/", "gpt-6.3-astra-alchemy-structured"),
    ("https://aiself.vip.example/v1", ORDER[0]),
    ("http://aiself.vip/v1", ORDER[0]),
    ("https://gateway.invalid/v1", ORDER[0]),
    (None, ORDER[0]),
])
def test_astra_route_is_only_an_aiself_wire_alias(base, expected):
    from render_bridge_primary.thinking_models import thinking_request_model, thinking_candidates
    from render_bridge_primary.thinking_responses import json_request
    assert thinking_candidates(None, base)[0] == ("openai", ORDER[0])
    assert thinking_request_model(ORDER[0], base) == expected
    for model in (*ORDER[1:], "gpt-image-2", "gpt-6.1-sol"):
        assert thinking_request_model(model, base) == model
    parts = [{"type": "text", "text": "JSON"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]
    actual = json_request(parts, base_url=base, max_tokens=4096, effort="medium")
    assert actual == {**json_request(parts, base_url=None, max_tokens=4096, effort="medium"), "model": expected}


def test_aiself_sdk_outlets_send_only_dedicated_astra(monkeypatch):
    from alchemy_creative_agent_3_0.app.llm_brain import providers as brain
    url = "https://aiself.vip/v1"
    for key, value in {"llm_gateway_api_key": "offline", "llm_gateway_base_url": url,
                       "llm_prompt_planning_enabled": True, "lab_llm_enabled": True}.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "offline")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", url)
    monkeypatch.setenv("V3_LLM_BRAIN_REMOTE_ENABLED", "true")
    seen = []

    def capture(self, request, **kwargs):
        body = json.loads(request.content)
        seen.append((str(request.url), body["model"]))
        return httpx.Response(200, request=request, json={"status": "completed", "output": [
            {"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": '{"main_subject":"menu","ok":true}', "annotations": []}]}]})

    async def capture_async(self, request, **kwargs):
        return capture(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", capture)
    monkeypatch.setattr(httpx.AsyncClient, "send", capture_async)
    _, p = asyncio.run(work_intensity.apply_work_intensity(
        work_intensity.ImagePromptPlan(main_subject="menu"), original_prompt="menu",
        work_intensity="balanced", provider_preference=None))
    _, lab = asyncio.run(alchemy_lab_llm.plan_lab_json(system_prompt="JSON", user_payload={}, image_paths=[]))
    v3 = brain.V3LLMBrainProvider().run(brain.BrainRunRequest(
        stage="plan", user_input="menu", template_id="general_template", requested_image_count=1))
    assert seen == [(url + "/responses", "gpt-6.3-astra-alchemy-structured")] * 3
    assert p["selected_model"] == lab["selected_model"] == v3[brain._TRANSPORT_RECEIPT_KEY]["selected_model"] == ORDER[0]


@pytest.mark.parametrize("error,advance", [
    (PROVIDER_400, True),
    ({**PROVIDER_400, "code": None, "param": ""}, True),
    ({**PROVIDER_400, "type": "invalid_request_error"}, False),
    ({**PROVIDER_400, "param": "input[0].content"}, False),
    ({**PROVIDER_400, "code": "context_length_exceeded"}, False),
    ({**PROVIDER_400, "message": "Invalid image format"}, False),
    ({**PROVIDER_400, "message": "Request refused by content policy"}, False),
    ({**PROVIDER_400, "refusal": "blocked"}, False),
    ({"message": PROVIDER_400["message"]}, False),
])
def test_provider_400_is_classified_before_switching_models(error, advance):
    from openai import BadRequestError
    from alchemy_creative_agent_3_0.app.llm_brain.providers import BrainProviderError, _is_model_failover_eligible
    from render_bridge_primary.thinking_models import retryable

    request = httpx.Request("POST", "https://gateway.invalid/v1/responses")
    response = httpx.Response(400, request=request, json={"error": error})
    sdk = BadRequestError("Bad Request", response=response, body=error)
    wrapped = BrainProviderError("remote brain provider failed")
    wrapped.__cause__ = sdk
    assert work_intensity._is_failover_eligible(sdk) is advance
    assert alchemy_lab_llm._is_failover_eligible(sdk) is advance
    assert _is_model_failover_eligible(wrapped) is advance
    assert retryable(httpx.HTTPStatusError("Bad Request", request=request, response=response)) is advance


@pytest.mark.parametrize("reader,invalid", [
    (work_intensity._response_text, work_intensity.LLMStructuredOutputError),
    (alchemy_lab_llm._response_text, alchemy_lab_llm.LabStructuredOutputError),
])
def test_astra_envelope_overrides_valid_looking_partial_text(reader, invalid):
    partial = '{"ok": true}'
    with pytest.raises(invalid):
        reader(SimpleNamespace(output_text=partial, status="incomplete"))
    with pytest.raises(PermissionError):
        reader(SimpleNamespace(output_text=partial, refusal="blocked"))
    with pytest.raises(PermissionError):
        reader(SimpleNamespace(output_text=partial, status="incomplete", incomplete_details={"reason": "content_filter"}))


def test_legacy_models_cannot_replace_or_reorder_thinking_slots(monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://gateway.invalid/v1")
    for key, value in dict(llm_gateway_base_url="https://gateway.invalid/v1", llm_gateway_api_key="offline",
                           default_llm_model="kimi-k3", backup_llm_model="deepseek-v4-pro",
                           lab_vision_provider="kimi", lab_vision_enabled=True).items():
        monkeypatch.setattr(settings, key, value)
    for route in (work_intensity._planner_candidates(),
                  alchemy_lab_llm._planner_candidates(image_paths=False),
                  alchemy_lab_llm._planner_candidates(image_paths=True)):
        assert [item["model"] for item in route] == ORDER
    assert [name for _, name in build_v3_model_candidates("gpt-6.1-sol", "deepseek-v4-pro")] == ORDER
    legacy = SimpleNamespace(claude_orchestrator_model="kimi-k3",
                             claude_orchestrator_multimodal_model="doubao-vision",
                             claude_orchestrator_fallback_models=["gpt-6.1-sol", "deepseek-v4-pro"])
    assert visual_review_models(legacy) == ORDER
    assert configured_fallback_models(legacy) == ORDER[1:]

@pytest.mark.parametrize("image", [True, False])
@pytest.mark.parametrize("outcome", ["ok", "timeout", "bad-json", "denied", "refusal", "auth", "all-down", "provider-400"])
def test_lab_gateway_transports(monkeypatch, tmp_path, outcome, image):
    for key, value in dict(llm_gateway_base_url="https://gateway.invalid/v1", llm_gateway_api_key="offline",
                           lab_vision_provider="kimi", lab_vision_enabled=True, lab_llm_enabled=True,
                           lab_kimi_api_key="not-in-use", default_llm_model="kimi-k3").items():
        monkeypatch.setattr(settings, key, value)
    seen = []
    path = tmp_path / "sample.png"
    import base64
    from PIL import Image

    Image.new("RGB", (16, 12), "blue").save(path)
    encoded = base64.b64encode(path.read_bytes()).decode()

    def record(body):
        seen.append(body["model"])
        assert (encoded in json.dumps(body)) is image

    async def messages(self, url, *, json, headers):
        record(json)
        assert headers["x-api-key"] == "offline"
        assert url == "https://gateway.invalid/v1/messages"
        request = httpx.Request("POST", url)
        if outcome in {"bad-json", "denied", "all-down"}:
            raise httpx.ReadTimeout("offline")
        if outcome == "bad-json":
            return httpx.Response(200, content=b"truncated", request=request)
        if outcome in {"auth", "denied"}:
            return httpx.Response(403, json={"error": {"code": "model_access_denied",
                                  "scope": "model" if outcome == "denied" else "gateway"}}, request=request)
        return httpx.Response(200, json={"content": [{"type": "refusal" if outcome == "refusal" else "text",
                                                      "text": '{"ok":true}'}]}, request=request)

    async def chat(**kwargs):
        record(kwargs)
        if outcome == "all-down":
            raise TimeoutError()
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok":true}'))])

    async def responses(**kwargs):
        record(kwargs)
        assert kwargs["model"] == ORDER[0] and "temperature" not in kwargs and not kwargs["store"]
        if outcome == "provider-400":
            request = httpx.Request("POST", "https://gateway.invalid/v1/responses")
            httpx.Response(400, request=request, json={"error": PROVIDER_400}).raise_for_status()
        if outcome in {"auth", "denied"}:
            request = httpx.Request("POST", "https://gateway.invalid/v1/responses")
            response = httpx.Response(403, json={"error": {"code": "model_access_denied",
                                      "scope": "model" if outcome == "denied" else "gateway"}}, request=request)
            response.raise_for_status()
        if outcome in {"timeout", "all-down"}:
            raise TimeoutError()
        if outcome == "refusal":
            return SimpleNamespace(output=[SimpleNamespace(type="refusal")])
        if outcome == "bad-json":
            return SimpleNamespace(output_text="broken")
        return SimpleNamespace(output_text='{"ok":true}')

    def client(**kwargs):
        assert kwargs["api_key"] == "offline" and kwargs["max_retries"] == 0
        assert kwargs["base_url"] == "https://gateway.invalid/v1"
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=chat)),
                               responses=SimpleNamespace(create=responses))

    monkeypatch.setattr(httpx.AsyncClient, "post", messages)
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=client))
    task = alchemy_lab_llm.plan_lab_json(system_prompt="JSON", user_payload={}, image_paths=[path] if image else [])
    if outcome in {"auth", "refusal", "all-down"}:
        with pytest.raises(alchemy_lab_llm.LabLLMError):
            asyncio.run(task)
    else:
        result, receipt = asyncio.run(task)
        assert result == {"ok": True}
        assert receipt["selected_model"] == seen[-1]
        assert [row["model"] for row in receipt["model_attempts"]] == seen
    assert seen == ORDER[:{"ok": 1, "timeout": 2, "provider-400": 2, "auth": 1, "refusal": 1}.get(outcome, 3)]
