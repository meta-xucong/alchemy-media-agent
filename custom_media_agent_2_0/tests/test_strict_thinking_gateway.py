from dataclasses import replace
import base64
import io
import json
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from app.services import claude_orchestrator as c, uploaded_assets

ORDER = ["gpt-6.3-astra", "claude-sonnet-5-5", "kimi-k3"]


def _png(key):
    buf = io.BytesIO()
    Image.new("RGB", (20, 12), "red" if key == "one" else "blue").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "settings", replace(
        c.settings, llm_gateway_api_key="offline", llm_gateway_base_url="https://test.invalid/v1",
        claude_orchestrator_model="kimi-k3", claude_orchestrator_multimodal_model="doubao-vision",
        claude_orchestrator_fallback_models=("gpt-6.1-sol",), claude_orchestrator_fallback_max_models_per_stage=1,
        claude_checkpoint_max_stage_retries=0,
    ))
    c._write_json(tmp_path / "context.json", {"request": {"assets": ["one", {"asset_id": "two"}]}})
    c._write_json(tmp_path / "uploaded_assets.json", [{"asset_id": "one"}, {"asset_id": "two"}])
    c._write_json(tmp_path / "claude_source_selection.json", {
        "model": "kimi-k3", "multimodal_requested": True, "reason": "provider_input_images_required"})
    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", lambda key: (_png(key), "image/png"))
    return tmp_path


def test_dedicated_astra_failure_cannot_reenter_shared_pool(monkeypatch, workspace):
    monkeypatch.setattr(c, "settings", replace(c.settings, llm_gateway_base_url="https://aiself.vip/v1"))
    seen = []

    async def post(self, url, *, headers, json):
        seen.append(json)
        status = [503, 429, 200][len(seen)-1]
        return httpx.Response(status, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": '{"ok":true}'}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    result, _ = c._invoke_checkpoint_stage_with_micro(
        command=[], workspace=workspace, stage_name="intent", prompt="JSON", micro_prompt="JSON",
        trace=[], schema={"type": "object", "required": ["ok"]})
    assert result["ok"]
    assert [body["model"] for body in seen] == [
        "gpt-6.3-astra-alchemy-structured", "claude-sonnet-5-5-alchemy-structured", "kimi-k3"]
    assert [x["image_url"] for x in seen[0]["input"][0]["content"][1:]] == [
        x["image_url"]["url"] for x in seen[2]["messages"][1]["content"][1:]]


@pytest.mark.parametrize("statuses", [[200], [503, 200], [429, 502, 200], [503, 503, 503], [503, 401], [400],
                                      [403], ["timeout", "invalid", 200], ["refusal"], [503, "refusal"],
                                      ["upstream", 200], ["upstream", 503, 200]])
def test_image_stage_preserves_both_references_and_order(monkeypatch, workspace, statuses):
    calls = []

    async def post(self, url, *, headers, json):
        status = statuses[len(calls)]
        calls.append(json)
        if status == "timeout":
            raise httpx.ReadTimeout("test")
        content = "broken" if status == "invalid" else '{"ok":true}'
        assert url.endswith(("/v1/responses", "/v1/messages", "/v1/chat/completions")[len(calls)-1])
        if status == "upstream":
            return httpx.Response(400, request=httpx.Request("POST", url), json={"error": {
                "type": "upstream_error", "message": "The request could not be processed. Please check the request parameters."}})
        if len(calls) == 1:
            assert not json["store"] and json["input"][0]["content"][1]["type"] == "input_image"
            reply = {"status": "completed", "output": [{"type": "message", "content": [
                {"type": "refusal" if status == "refusal" else "output_text", "text": content}]}]}
        else:
            reply = ({"content": [{"type": "text", "text": content}]} if len(calls) == 2
                     else {"choices": [{"message": {"content": content}}]})
        if status == "refusal":
            reply.update(stop_reason="refusal", choices=[{"message": {"refusal": "no"}}])
        return httpx.Response(status if isinstance(status, int) else 200, json=reply, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    try:
        result, _ = c._invoke_checkpoint_stage_with_micro(
            command=[], workspace=workspace, stage_name="intent", prompt="test",
            micro_prompt="compact", trace=[], schema={"type": "object", "required": ["ok"]})
    except c.ClaudeInvocationError:
        result = None
    assert [body["model"] for body in calls] == ORDER[:len(statuses)]
    assert bool(result) == (statuses[-1] == 200)
    for body in calls:
        blocks = json.dumps(body.get("input") or body["messages"])
        one, two = (base64.b64encode(_png(key)).decode() for key in ("one", "two"))
        assert blocks.index(one) < blocks.index(two)


def test_large_upload_is_prepared_once_per_operation_and_never_replaces_original(monkeypatch, workspace):
    originals = {}
    for key, color in (("one", "red"), ("two", "navy")):
        buf = io.BytesIO()
        Image.new("RGB", (1254, 1254), color).save(buf, format="PNG", compress_level=0)
        originals[key] = buf.getvalue()
    reads, requests = [], []

    def read(key):
        reads.append(key)
        return originals[key], "image/png"

    async def post(self, url, *, headers, json):
        requests.append(json)
        status = [429, 503, 200][(len(requests) - 1) % 3]
        return httpx.Response(status, json={"choices": [{"message": {"content": '{"ok":true}'}}]},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", read)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    for _ in range(2):
        result, _ = c._invoke_checkpoint_stage_with_micro(
            command=[], workspace=workspace, stage_name="intent", prompt="test",
            micro_prompt="compact", trace=[], schema={"type": "object", "required": ["ok"]})
        assert result["ok"]
    assert reads == ["one", "two"] * 2
    assert [req["model"] for req in requests] == ORDER * 2
    assert all(len(json.dumps(req)) < 1100000 for req in requests)
    images = [item["source"]["data"] for item in requests[1]["messages"][0]["content"][1:]]
    assert len(images) == 2 and images[0] != images[1]
    assert all(all(encoded in json.dumps(req) for encoded in images) for req in requests)
    assert all(len(data) > 4000000 for data in originals.values())


def test_visual_checkpoint_reuses_only_this_operation_and_rechecks_binding(monkeypatch, workspace):
    reads = []

    def read(key):
        reads.append(key)
        return _png(key), "image/png"

    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", read)
    with c._image_scope():
        initial = c._stage_images(workspace)
        with c._image_scope():
            assert all(a is b for a, b in zip(initial, c._stage_images(workspace), strict=True))
        c._write_json(workspace / "uploaded_assets.json", [{"asset_id": "one"}])
        with pytest.raises(c.ClaudeInvocationError, match="missing_binding"):
            c._stage_images(workspace)
    assert reads == ["one", "two"]
    assert c._stage_cache.get() is None


def test_visual_stage_budget_includes_preparation(monkeypatch, workspace):
    monkeypatch.setattr(c, "settings", replace(c.settings, claude_orchestrator_fallback_stage_timeout_seconds=90))
    assert c._relay_reserve(180) == 60
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(c, "time", SimpleNamespace(perf_counter=lambda: clock.now))
    read = uploaded_assets.read_uploaded_asset_content

    def slow(key):
        clock.now += 3
        return read(key)

    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", slow)
    monkeypatch.setattr(httpx.AsyncClient, "post", lambda *a, **kw: pytest.fail("expired request sent"))
    with pytest.raises(c.ClaudeInvocationError, match="timeout"):
        c._invoke_gateway_stage_json(workspace=workspace, stage_name="intent", prompt="test",
                                     schema={}, model=ORDER[0], timeout_seconds=2)


@pytest.mark.parametrize("missing", [None, (b"corrupt" * 100000, "image/png")])
def test_missing_required_image_never_downgrades_to_text(monkeypatch, workspace, missing):
    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", lambda key: missing)
    monkeypatch.setattr(httpx.AsyncClient, "post", lambda *args, **kwargs: pytest.fail("lost required pixels"))
    with pytest.raises(c.ClaudeInvocationError, match="multimodal_required_unavailable"):
        c._invoke_checkpoint_stage_with_micro(command=[], workspace=workspace, stage_name="intent",
                                              prompt="test", micro_prompt="shorter", trace=[], schema={})


@pytest.mark.parametrize("file_tools", [True, False])
@pytest.mark.parametrize("failures", [0, 1, 2, 3])
def test_legacy_single_decision_mode_uses_complete_route(tmp_path, monkeypatch, file_tools, failures):

    monkeypatch.setattr(c, "settings", replace(c.settings, llm_gateway_base_url="https://test.invalid/v1",
                        llm_gateway_api_key="offline", claude_orchestrator_model="kimi-k3",
                        claude_orchestrator_fallback_max_models_per_stage=1))
    monkeypatch.setattr(c, "_build_workspace", lambda **kwargs: tmp_path)
    monkeypatch.setattr(c, "_resolve_claude_command", lambda: ["fake-claude"])
    monkeypatch.setattr(c, "_uses_file_tools", lambda: file_tools)
    monkeypatch.setattr(c, "_build_inline_json_prompt", lambda _: "legacy request")
    monkeypatch.setattr(c, "_claude_focal_guidance", lambda *args: "")
    calls = []

    def primary(*args, **kwargs):
        calls.append(c._claude_code_primary_model())
        if len(calls) <= failures:
            raise c.ClaudeInvocationError("claude_connection_error")
        return {"accepted": True}

    def backup(**kwargs):
        calls.append(kwargs["model"])
        if len(calls) <= failures:
            raise c.ClaudeInvocationError("openai_fallback_timeout", retryable=True)
        return {"accepted": True}

    if file_tools:
        monkeypatch.setattr(c, "_invoke_legacy_primary", primary)
    else:
        monkeypatch.setattr(c, "_invoke_claude_inline_json", primary)
    monkeypatch.setattr(c, "_invoke_gateway_stage_json", backup)
    try:
        result = c._invoke_claude_file_mode(request=SimpleNamespace(), fallback=None,
                                            candidate_cases=[], candidate_case_details=[])
    except c.ClaudeInvocationError:
        result = None
    assert calls == ORDER[:failures + 1]
    assert bool(result) == (failures < 3)
