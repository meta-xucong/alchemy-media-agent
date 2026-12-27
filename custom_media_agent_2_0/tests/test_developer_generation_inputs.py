"""Admission must not turn invalid instructions into chargeable images."""
import pytest
from pydantic import ValidationError

from app.schemas import CreateCreativeRunRequest, CreateRevisionRunRequest, CreateImageJobRequest


def creative(value):
    return CreateCreativeRunRequest(user_prompt="sample", output={"count": value}).output["count"]


def revision(value):
    return CreateRevisionRunRequest(feedback="test", output={"count": value}).output["count"]


def low_level(value):
    request = CreateImageJobRequest(prompt_plan={
        "plan_id": "p", "mode": "batch", "prompt": "test", "provider_parameters": {"count": value},
    })
    return request.prompt_plan.provider_parameters["count"]


@pytest.mark.parametrize("make", [creative, revision, low_level])
@pytest.mark.parametrize("bad", [None, 0, -1, 2.7, False, True, "bogus", "0", "2.7", 9, [], {}])
def test_invalid_explicit_count_is_never_rewritten(make, bad):
    with pytest.raises(ValidationError) as exc:
        make(bad)
    assert exc.value.errors()[0]["loc"][-1] == "count"


@pytest.mark.parametrize("make", [creative, revision, low_level])
def test_valid_numeric_legacy_strings_and_both_bounds(make):
    assert int(make("2")) == 2
    assert make(1) == 1 and make(8) == 8


def test_defaults_and_mcp_pixel_preset_still_valid():
    assert CreateCreativeRunRequest(user_prompt="sample").output == {"count": 1}
    assert CreateRevisionRunRequest().output == {"count": 1}
    for ratio in ("1152x1536", "3:4", "auto"):
        assert CreateCreativeRunRequest(user_prompt="test", output={"aspect_ratio":ratio}).output["aspect_ratio"] == ratio


@pytest.mark.parametrize("extra", [{"count": 0}, {"target_count": 2}, {"output": {"requested_image_count": 2}},
                                    {"aspect_ratio": "3:4"}, {"output": {"ratio": "3:4"}},
                                    {"output": {"size": "1024x1024", "aspect_ratio": "3:4"}}])
def test_misplaced_or_conflicting_options_are_rejected(extra):
    with pytest.raises(ValidationError):
        CreateCreativeRunRequest(user_prompt="test", **extra)
