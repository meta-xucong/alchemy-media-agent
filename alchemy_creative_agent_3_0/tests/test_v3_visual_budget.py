import asyncio
from io import BytesIO
import json
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from alchemy_creative_agent_3_0.app import structured_vision as vision
from alchemy_creative_agent_3_0.app.project_mode.source_evidence import (
    OpenAICompatibleSourceEvidenceAnalyzer, SourceAnalysisFailure,
)

PROFILE = {"evidence_state": "observed", "subject_kind": "object_or_product",
           "view_kind": "front", "affordances": ["object_front_presentation"]}
CONFIG = dict(api_key="offline", base_url="https://gateway.invalid/v1", model="kimi-k3")


def source():
    buf = BytesIO()
    Image.new("RGB", (1254, 1254), "darkorange").save(buf, "PNG", compress_level=0)
    return {"analysis_bytes": buf.getvalue(), "mime_type": "image/png"}


def test_photo_429_then_timeout_then_kimi_with_one_bound_preview(monkeypatch, caplog):
    caplog.set_level("INFO", logger=vision.__name__)
    entry = source()
    original = entry["analysis_bytes"]
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(vision, "time", SimpleNamespace(monotonic=lambda: clock.now))
    calls = []

    def once(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            clock.now += 4
            raise httpx.HTTPStatusError("busy", request=httpx.Request("POST", "https://gateway.invalid"),
                                        response=httpx.Response(429))
        if len(calls) == 2:
            clock.now += kwargs["timeout"]
            raise httpx.ReadTimeout("offline")
        clock.now += 49
        return json.dumps(PROFILE)

    monkeypatch.setattr(vision, "_request_once", once)
    result = OpenAICompatibleSourceEvidenceAnalyzer(**CONFIG).analyze(project_id="hidden", entries=[entry])
    assert result == [PROFILE]
    assert [c["timeout"] for c in calls] == [40, 58, 58]
    assert [c["model"] for c in calls] == ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]
    assert all(c["content"] is calls[0]["content"] for c in calls)
    assert len(json.dumps(calls[0]["content"])) < 530000
    assert entry["analysis_bytes"] is original
    assert "images=1 data_url_bytes=" in caplog.text and "status=429" in caplog.text
    assert "budget_ms=40000" in caplog.text and "base64" not in caplog.text and "hidden" not in caplog.text


def test_late_valid_reply_is_not_accepted(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(vision, "time", SimpleNamespace(monotonic=lambda: clock.now))
    calls = []

    def late(**kwargs):
        calls.append(kwargs["timeout"])
        clock.now += 6
        return json.dumps(PROFILE)

    monkeypatch.setattr(vision, "_request_once", late)
    with pytest.raises(SourceAnalysisFailure):
        OpenAICompatibleSourceEvidenceAnalyzer(**CONFIG, timeout_seconds=3).analyze(project_id="", entries=[source()])
    assert calls == [1]


def test_deployment_budget_override_is_respected(monkeypatch):
    from alchemy_creative_agent_3_0.app.project_mode import ecommerce_view_activation as activation

    monkeypatch.setattr(activation, "v3_vision_gateway", lambda: ("offline", "https://gateway.invalid", "kimi-k3"))
    key = "ALCHEMY_DOC270_ECOMMERCE_SOURCE_ANALYSIS_TIMEOUT_SECONDS"
    monkeypatch.delenv(key, raising=False)
    assert activation._configured_production_analyzer().timeout_seconds == 120
    monkeypatch.setenv(key, "24")
    assert activation._configured_production_analyzer().timeout_seconds == 24


def test_deadline_cancels_slow_stream_in_running_loop(monkeypatch):
    stopped = []

    async def slow(request):
        try:
            await asyncio.sleep(5)
        finally:
            stopped.append(True)

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(slow), **kw))
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: pytest.fail("unbounded sync transport"))

    async def run():
        with pytest.raises(TimeoutError):
            vision._request_once(**CONFIG, timeout=.3, protocol="openai", content=[], max_tokens=5, schema=None)

    asyncio.run(run())
    assert stopped == [True]


def test_bound_original_survives_general_selection_and_render_materialization(monkeypatch, tmp_path):
    from app.schemas import ImageGenerationRequest, ImagePromptPlan
    from alchemy_creative_agent_3_0.app.generation_router import bridge_primary
    from alchemy_creative_agent_3_0.app.project_mode.source_evidence import OpenAICompatibleGeneralSourceSelectionBrain

    entry = source()
    original = entry["analysis_bytes"]
    path = tmp_path / "source.png"
    path.write_bytes(original)
    handle = "c" * 64
    selected = {"state": "selected", "output_selections": [{"output_index": 1, "candidate_handles": [handle]}]}
    seen = []

    def once(**kwargs):
        seen.append(kwargs["content"])
        return json.dumps(selected)

    monkeypatch.setattr(vision, "_request_once", once)
    result = OpenAICompatibleGeneralSourceSelectionBrain(**CONFIG).select(
        command_direction="use uploaded photo", requested_output_count=1, maximum_sources=1,
        entries=[dict(entry, candidate_handle=handle)])
    assert result == selected and len(seen) == 1 and len(json.dumps(seen)) < len(original)
    plan = ImagePromptPlan(main_subject="test", variables={
        bridge_primary.CONTEXT: {"unit_id": "unit", "owner_id": "owner", "job_id": "job"},
        "generation_prompt": "use uploaded photo",
    })
    request = ImageGenerationRequest(prompt_plan=plan, asset_plan={
        "assets": [{"provider_input_mode": "reference_image", "provider_input_required": True,
                    "storage_path": str(path)}],
    })
    unit = bridge_primary._source_request(request)
    assert [ref.content for ref in unit.references] == [original]


def test_local_failure_and_expired_preparation_send_nothing(monkeypatch):
    monkeypatch.setattr(vision, "_request_once", lambda **kw: pytest.fail("should not send"))
    analyzer = OpenAICompatibleSourceEvidenceAnalyzer(**CONFIG, timeout_seconds=3)
    with pytest.raises(SourceAnalysisFailure):
        analyzer.analyze(project_id="", entries=[{"analysis_bytes": b"bad" * 200000, "mime_type": "image/png"}])
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(vision, "time", SimpleNamespace(monotonic=lambda: clock.now))
    original = vision.prepare_image

    def expensive(*args, **kwargs):
        clock.now += 4
        return original(*args, **kwargs)

    monkeypatch.setattr(vision, "prepare_image", expensive)
    with pytest.raises(SourceAnalysisFailure, match="source_analysis_timeout"):
        analyzer.analyze(project_id="", entries=[source()])
