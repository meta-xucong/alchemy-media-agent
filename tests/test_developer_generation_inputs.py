"""Public request validation only. No providers, projects or wallet writes."""
from copy import deepcopy
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas import CreateImageJobRequest, MessageRequest
from app.services.alchemy_lab import ExplorationRequest


@pytest.mark.parametrize("count", [0, 2])
def test_foreign_count_cannot_disappear_into_defaults(count):
    from app.generation_inputs import check_v3_request
    for model, body, path in [
        (CreateImageJobRequest, {"session_id":"s", "prompt":"a", "output":{"count":count}}, ("output","count")),
        (CreateImageJobRequest, {"session_id":"s", "prompt":"a", "target_count":count}, ("target_count",)),
        (MessageRequest, {"text":"a", "target":"image", "count":count}, ("count",)),
        (ExplorationRequest, {"idea":"a", "count":count}, ("count",)),
        (ExplorationRequest, {"idea":"a", "output":{"count":count}}, ("output","count")),
    ]:
        with pytest.raises(ValidationError) as exc:
            model.model_validate(body)
        assert exc.value.errors()[0]["loc"] == path
    for payload in ({"output":{"count":count}}, {"auto_generate":{"image_options":{"count":count}}}):
        with pytest.raises(HTTPException) as exc:
            check_v3_request(payload)
        assert exc.value.status_code == 422
    assert MessageRequest(text="advice", count=count).target == "auto"
    assert MessageRequest(text="a", target="image", preferences={"count":2}).preferences["count"] == 2


@pytest.mark.parametrize("factory,field,limit", [
    (lambda **kw: CreateImageJobRequest(session_id="s", prompt="a", **kw), "count", 10),
    (lambda **kw: ExplorationRequest(idea="a", **kw), "images_per_style", 4),
    (lambda **kw: ExplorationRequest(idea="a", **kw), "target_count", 12),
])
def test_public_quantities(factory, field, limit):
    assert getattr(factory(**{field:str(limit)}), field) == limit
    for bad in (None, 0, -1, 1.5, True, False, "bogus", limit+1):
        with pytest.raises(ValidationError):
            factory(**{field:bad})


@pytest.mark.parametrize("bad", [None, 0, -1, True, False, 2.7, "bad"])
@pytest.mark.parametrize("auto", [True, False])
def test_v3_declines_invalid_count_before_admission(bad, auto):
    from app.generation_inputs import check_v3_request
    payload = {"metadata":{"requested_image_count":bad}}
    if auto:
        payload = {"auto_generate":payload}
    with pytest.raises(HTTPException) as exc:
        check_v3_request(payload)
    assert exc.value.status_code == 422
    assert exc.value.detail[0]["loc"][-1] == "requested_image_count"


def test_v3_normal_and_conflicting_intent():
    from app.generation_inputs import check_v3_request
    check_v3_request({"auto_generate":{"count":1}})
    for count in ("2", 2):
        payload = {"metadata":{"requested_image_count":count},
                   "auto_generate":{"metadata":{"requested_image_count":2,"requested_image_size":"1152x1536"}}}
        snapshot = deepcopy(payload)
        check_v3_request(payload)
        assert payload == snapshot  # original receipt hash remains valid
    for bad in ({"metadata":{"requested_image_count":1},"auto_generate":{"metadata":{"requested_image_count":2}}},
                {"metadata":{"requested_image_size":"1152x1536"},"auto_generate":{"metadata":{"requested_image_size":"1024x1024"}}},
                {"auto_generate":{"metadata":[]}}, {"metadata":{"count":0}},
                {"auto_generate":{"count":False}}, {"auto_generate":{"count":1,"metadata":{"requested_image_count":2}}}):
        with pytest.raises(HTTPException):
            check_v3_request(bad)
