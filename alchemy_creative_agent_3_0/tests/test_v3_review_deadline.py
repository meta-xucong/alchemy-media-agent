"""Bounded read-only review, including cancellation and peer recovery."""
import asyncio
import json
import time

import httpx
import pytest

from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_inspector import (
    VisionOutputInspector, _vision_provider_timeout_seconds,
)
from alchemy_creative_agent_3_0.app.shared_capabilities.visual_cluster.vision_provider import (
    OpenAIVisionInspectionProvider, VisionInspectionProviderError,
)
from alchemy_creative_agent_3_0.tests.test_v3_post_generation_vision_review import _ready_resolution


@pytest.fixture
def reviewer(monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_API_KEY", "offline")
    monkeypatch.setenv("LLM_GATEWAY_BASE_URL", "https://review.invalid/v1")
    return OpenAIVisionInspectionProvider()


def test_legacy_http_limits_cannot_multiply_the_default_review_window(monkeypatch, reviewer):
    for old_limit, expected in ((300, 90), (120, 90), (30, 30)):
        monkeypatch.setenv("V3_VISION_INSPECTION_TIMEOUT_SECONDS", str(old_limit))
        assert _vision_provider_timeout_seconds({}) == reviewer._timeout({}) == expected


@pytest.mark.parametrize("success_at", [0, 1, 2, None])
def test_stalled_requests_close_before_failover_within_a_single_budget(tmp_path, monkeypatch, reviewer, success_at):
    sequence = []
    active = set()

    async def inspect(*, model, **kwargs):
        assert not active
        sequence.append(model)
        active.add(model)
        try:
            if len(sequence) - 1 == success_at:
                return '{"status":"pass","confidence":0.99}'
            # Individual reads keep succeeding; the overall response never arrives.
            for _ in range(250):
                await asyncio.sleep(.01)
            pytest.fail("a per-read timeout alone did not stop the stalled request")
        finally:
            active.remove(model)

    monkeypatch.setattr(reviewer, "_inspect_with_chat_completions", inspect)
    monkeypatch.setattr(reviewer, "_inspect_with_anthropic_messages", inspect)
    output = _ready_resolution(tmp_path)
    start = time.monotonic()
    report = VisionOutputInspector(vision_provider=reviewer).inspect(output, metadata={
        "vision_inspection_mode": "vision_model", "vision_inspection_timeout_seconds": .6,
    })
    assert time.monotonic() - start < 1.2
    assert not active and not report.retryable
    assert sequence == list(reviewer.model_chain[:3 if success_at is None else success_at + 1])
    route = report.evidence["vision_route_receipt"]
    assert route["review_budget_ms"] == 600
    assert 0 <= route["preparation_ms"] <= route["review_elapsed_ms"]
    attempts = route["model_attempts"]
    assert 0 < attempts[0]["timeout_ms"] < 400
    assert len(attempts) == len(sequence)
    for attempt in (attempts if success_at is None else attempts[:-1]):
        assert attempt["failure_class"] == "timeout"
    if success_at is not None:
        assert report.status == "pass" and route["selected_model"] == reviewer.model_chain[success_at]
    else:
        assert report.status == "manual_review" and report.verification_state == "verification_failed"
        assert report.evidence["provider_worker_stopped"]
        assert report.evidence["provider_timeout_seconds"] == .6
        # Early cancellation returns unused time. Only elapsed time, not a
        # previous upper bound, can be subtracted from the next route's share.
        spent = 0
        for attempt in attempts:
            assert spent + attempt["timeout_ms"] <= 600
            spent += attempt["elapsed_ms"]


def test_peer_recovery_cannot_restart_expired_window(tmp_path, monkeypatch, reviewer):
    async def unavailable(**kwargs):
        raise httpx.HTTPStatusError("busy", request=httpx.Request("POST", "https://review.invalid"),
                                    response=httpx.Response(503))

    monkeypatch.setattr(reviewer, "_inspect_with_chat_completions", unavailable)
    monkeypatch.setattr(reviewer, "_inspect_with_anthropic_messages", unavailable)
    with pytest.raises(VisionInspectionProviderError) as failure:
        reviewer.inspect(_ready_resolution(tmp_path), metadata={"vision_inspection_timeout_seconds": 2})
    route = failure.value.vision_route_receipt
    assert reviewer.for_batch_recovery(route, reviewer.model_chain[0]) is not None
    assert reviewer.for_batch_recovery({**route, "expires_at": time.time() - 1}, reviewer.model_chain[0]) is None


def test_real_async_clients_close_slow_body_and_keep_identical_image_on_fallback(tmp_path, monkeypatch, reviewer):
    # Exercise SDK parsing and HTTP cleanup without opening a socket.
    import openai

    calls = []
    order = []

    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                yield b" "
                await asyncio.sleep(.02)

        async def aclose(self):
            order.append("closed")

    async def reply(request):
        body = json.loads(request.content)
        if body["model"] == "offline-warmup":
            return httpx.Response(200, json={"status": "completed", "output": []})
        calls.append(body)
        order.append(body["model"])
        if len(calls) == 1:
            return httpx.Response(200, headers={"content-type": "application/json"}, stream=SlowBody())
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": '{"status":"pass","confidence":0.95}'}],
        })

    original = httpx.AsyncClient.__init__

    def offline(client, *args, **kw):
        kw.update(transport=httpx.MockTransport(reply), trust_env=False)
        original(client, *args, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", offline)
    output = _ready_resolution(tmp_path)

    async def from_loop():
        # Import the SDK's lazy response resources off the short test clock.
        # The actual production budget also includes initialization.
        async with openai.AsyncOpenAI(api_key="offline", base_url="https://review.invalid/v1") as client:
            await client.responses.create(model="offline-warmup", input="warmup")
        return reviewer.inspect(output, metadata={"vision_inspection_timeout_seconds": 3})

    result = asyncio.run(from_loop())
    assert order == [reviewer.model_chain[0], "closed", reviewer.model_chain[1]]
    primary = calls[0]["input"][0]["content"][1]["image_url"].split(",", 1)[1]
    assert primary == calls[1]["messages"][0]["content"][1]["source"]["data"]
    assert result["status"] == "pass"
    assert result["_vision_route_receipt"]["model_attempts"][0]["failure_class"] == "timeout"
