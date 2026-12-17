import base64
import json

import httpx
import pytest

from alchemy_creative_agent_3_0.app.project_mode import ecommerce_view_activation as views
from alchemy_creative_agent_3_0.app.project_mode.source_evidence import SourceAnalysisFailure

MODELS = ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
PROFILE = {"evidence_state": "observed", "subject_kind": "object_or_product",
           "view_kind": "front", "affordances": ["object_front_presentation"]}


@pytest.mark.parametrize("statuses,success", [
    ([200], True), ([503, 200], True), ([429, 502, 200], True),
    ([0, 422], False), ([401], False), ([403], False), ([400], False),
    ([0, 503, 429], False), (["invalid", 200], True), (["refusal"], False),
])
def test_ecommerce_reference_at_transport_boundary(vision_png, monkeypatch, statuses, success):
    for k, v in {"LLM_GATEWAY_API_KEY": "offline", "LLM_GATEWAY_BASE_URL": "https://gateway.invalid/v1",
                 "V3_LLM_BRAIN_MODEL": "kimi-k3", "ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_MODEL": "gpt-6.1-sol",
                 "ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_API_KEY": "obsolete",
                 "ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_BASE_URL": "https://legacy.invalid"}.items():
        monkeypatch.setenv(k, v)
    sent = []

    async def post(self, url, *, json, headers, **kwargs):
        status = statuses[len(sent)]
        sent.append((url, json, headers))
        if status == 0:
            raise httpx.ReadTimeout("offline")
        if status == "refusal":
            response = {"output": [{"type": "message", "content": [{"type": "refusal"}]}]}
        else:
            text = "{}" if status == "invalid" else encoded
            response = ({"status": "completed", "output": [{"type": "message", "content": [
                            {"type": "output_text", "text": text}]}]} if len(sent) == 1 else
                        {"content": [{"type": "text", "text": text}]} if len(sent) == 2 else
                        {"choices": [{"message": {"content": text}}]})
        return httpx.Response(status if isinstance(status, int) else 200, json=response,
                              request=httpx.Request("POST", url))

    encoded = json.dumps(PROFILE)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    source = views._configured_production_analyzer()
    assert source is not None
    try:
        result = source.analyze(project_id="secret-id", entries=[{"mime_type": "image/png", "analysis_bytes": vision_png()}])
    except SourceAnalysisFailure:
        result = None
    assert [body["model"] for _, body, _ in sent] == MODELS[:len(statuses)]
    assert (result == [PROFILE]) is success
    for index, (url, body, headers) in enumerate(sent):
        assert url == "https://gateway.invalid/v1/" + ("responses", "messages", "chat/completions")[index]
        assert headers["authorization"] == "Bearer offline"
        assert "temperature" not in body
        assert "secret-id" not in json.dumps(body)
        assert base64.b64encode(vision_png()).decode() in json.dumps(body)
        if index == 0:
            assert "max_output_tokens" in body and not body["store"] and "input" in body

@pytest.mark.parametrize("route", ["general", "body", "cross_view"])
def test_other_visual_decisions_reuse_all_pixels_until_valid(vision_png, monkeypatch, route):
    from alchemy_creative_agent_3_0.app.project_mode.source_evidence import OpenAICompatibleGeneralSourceSelectionBrain
    from alchemy_creative_agent_3_0.app.visual_assets import body_proportion_evidence_profile as body
    from alchemy_creative_agent_3_0.app.product_api import body_cross_view_review_provider as cross

    calls = []
    replies = []
    def once(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise httpx.ConnectError("offline")
        if len(calls) == 2:
            return "{}"
        return json.dumps(replies[0])

    monkeypatch.setattr("alchemy_creative_agent_3_0.app.structured_vision._request_once", once)
    config = dict(api_key="offline", base_url="https://gateway.invalid/v1", model="kimi-k3")
    if route == "general":
        expected_pixels = 2
        replies.append({"state": "prompt_only", "output_selections": []})
        result = OpenAICompatibleGeneralSourceSelectionBrain(**config).select(
            command_direction="Select references", requested_output_count=1, maximum_sources=2,
            entries=[{"candidate_handle": c * 64, "analysis_bytes": vision_png(ord(c)), "mime_type": "image/png"}
                     for c in "ab"])
    elif route == "body":
        expected_pixels = 5
        fields = body.build_body_morphology_analysis_response_schema()["properties"]
        replies.append({key: prop["enum"][0] for key, prop in fields.items()})
        result = body.OpenAICompatibleBodySourceAnalysisTransport(**config, profile_version="v2").analyze(
            [body.BodySourceImagePayload(content=vision_png(n), mime_type="image/png") for n in range(5)],
            instructions="analyze", timeout_seconds=30)
    else:
        expected_pixels = 3
        replies.append({"dimensions": {key: "pass" for key in cross.BODY_CROSS_VIEW_DIMENSIONS}, "issue_codes": []})
        result = cross.OpenAICompatibleBodyCrossViewReviewTransport(**config).review(
            [cross.BodyCrossViewImagePayload(slot_key=key, output_id="private", content=vision_png(ord(key[0])),
                                             mime_type="image/png") for key in ("front", "side", "rear")],
            instructions="review", response_schema=cross.build_body_cross_view_review_response_schema(),
            timeout_seconds=30)
    assert result == replies[0]
    assert [call["model"] for call in calls] == MODELS
    assert all(call["content"] == calls[0]["content"] for call in calls)
    assert str(calls[0]["content"]).count("data:image/png;base64,") == expected_pixels
    assert "private" not in str(calls[0]["content"])
    total = 120 if route == "general" else 30
    assert 0 < calls[0]["timeout"] <= total / 3 and 0 < calls[1]["timeout"] <= total / 2
