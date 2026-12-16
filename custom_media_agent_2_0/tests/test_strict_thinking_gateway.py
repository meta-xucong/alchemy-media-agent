from dataclasses import replace
import json

import httpx
import pytest

from app.services import claude_orchestrator as c, uploaded_assets

ORDER = ["claude-sonnet-5-5", "kimi-k3", "gpt-6.1-sol"]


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
    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", lambda key: (key.encode(), "image/png"))
    return tmp_path


@pytest.mark.parametrize("statuses", [[200], [503, 200], [429, 502, 200], [503, 503, 503], [503, 401], [400],
                                      [403], ["timeout", "invalid", 200], ["refusal"], [503, "refusal"]])
def test_image_stage_preserves_both_references_and_order(monkeypatch, workspace, statuses):
    calls = []

    async def post(self, url, *, headers, json):
        status = statuses[len(calls)]
        calls.append(json)
        if status == "timeout":
            raise httpx.ReadTimeout("test")
        content = "broken" if status == "invalid" else '{"ok":true}'
        reply = {"content": [{"type": "text", "text": content}]} if len(calls) == 1 else {
            "choices": [{"message": {"content": content}}]}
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
        blocks = json.dumps(body["messages"])
        assert blocks.index("b25l") < blocks.index("dHdv")


def test_missing_required_image_never_downgrades_to_text(monkeypatch, workspace):
    monkeypatch.setattr(uploaded_assets, "read_uploaded_asset_content", lambda key: None)
    monkeypatch.setattr(httpx.AsyncClient, "post", lambda *args, **kwargs: pytest.fail("lost required pixels"))
    with pytest.raises(c.ClaudeInvocationError, match="multimodal_required_unavailable"):
        c._invoke_checkpoint_stage_with_micro(command=[], workspace=workspace, stage_name="intent",
                                              prompt="test", micro_prompt="shorter", trace=[], schema={})

@pytest.mark.parametrize("file_tools", [True, False])
@pytest.mark.parametrize("failures", [0, 1, 2, 3])
def test_legacy_single_decision_mode_uses_complete_route(tmp_path, monkeypatch, file_tools, failures):
    from types import SimpleNamespace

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
        if failures:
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
    monkeypatch.setattr(c, "_invoke_openai_compatible_stage_json", backup)
    try:
        result = c._invoke_claude_file_mode(request=SimpleNamespace(), fallback=None,
                                            candidate_cases=[], candidate_case_details=[])
    except c.ClaudeInvocationError:
        result = None
    assert calls == ORDER[:failures + 1]
    assert bool(result) == (failures < 3)
