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


@pytest.mark.parametrize("prefs,loc", [
    ({"target_count": 0}, ("target_count",)),
    ({"requested_image_count": 2}, ("requested_image_count",)),
    ({"count": 1, "images_per_style": 3}, ("images_per_style",)),
    ({"output": {"count": 0}}, ("output", "count")),
])
def test_image_message_checks_inside_preferences(prefs, loc):
    with pytest.raises(ValidationError) as exc:
        MessageRequest(text="demo", target="image", preferences=prefs)
    assert exc.value.errors()[0]["loc"] == ("preferences", *loc)
    assert MessageRequest(text="demo", preferences=prefs).target == "auto"


def test_image_message_preserves_valid_legacy_count_and_other_preferences():
    from app.services.session_service import message_image_request
    message = MessageRequest(text="a", target="image", preferences={"count": "2", "theme": "light"})
    assert message_image_request("session", message).count == 2
    assert message.preferences["count"] == "2"


@pytest.mark.parametrize("payload,loc", [
    ({"metadata":{"target_count":0}}, ("metadata","target_count")),
    ({"auto_generate":{"metadata":{"images_per_style":1}}}, ("auto_generate","metadata","images_per_style")),
    ({"metadata":{"requested_image_size":"1152x1536"},
      "auto_generate":{"image_options":{"size":"1024x1024"}}}, ("auto_generate","image_options","size")),
    ({"metadata":{"requested_image_size":"3:4"},
      "image_options":{"size":"1536x1152"}}, ("image_options","size")),
    ({"auto_generate":{"metadata":{"requested_image_size":"1024x1024"},
                       "image_options":{"size":"2048x2048"}}}, ("auto_generate","image_options","size")),
    ({"image_options":{"size":False}}, ("image_options","size")),
])
def test_v3_cross_field_rejection_before_admission(payload,loc):
    from app.generation_inputs import check_v3_request
    snapshot = deepcopy(payload)
    with pytest.raises(HTTPException) as exc:
        check_v3_request(payload)
    assert exc.value.status_code == 422 and exc.value.detail[0]["loc"] == ["body", *loc]
    assert payload == snapshot


@pytest.mark.parametrize("plan,render", [("1152 × 1536", "1152x1536"), ("3:4", "1152x1536"),
                                         ("9:16", "864x1536"), ("1:1", "1024 by 1024"), (None, "1024x1024")])
def test_v3_compatible_typed_sizes_do_not_rewrite_the_order(plan,render):
    from app.generation_inputs import check_v3_request
    payload = {"metadata":{"requested_image_size":plan}, "auto_generate":{"image_options":{"size":render}}}
    snapshot = deepcopy(payload)
    check_v3_request(payload)
    assert payload == snapshot


def test_v3_separate_render_does_not_overwrite_a_saved_size():
    from types import SimpleNamespace
    from alchemy_creative_agent_3_0.app.product_api.contracts import GenerateJobRequest
    from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService
    calls = []
    service = SimpleNamespace(job_store=SimpleNamespace(save=calls.append))
    record = SimpleNamespace(request=SimpleNamespace(metadata={"requested_image_size":"1152x1536"}),
                             generation_result=None)
    options = GenerateJobRequest(image_options={"size":"1024x1024"})
    with pytest.raises(ValueError, match="image_size_conflict"):
        V3ProductApiService._bind_generate_image_options(service, record, options)
    assert not calls and record.request.metadata == {"requested_image_size":"1152x1536"}


def test_v3_background_rejects_size_conflict_before_saving_or_queuing(monkeypatch):
    from types import SimpleNamespace
    from app import main
    from alchemy_creative_agent_3_0.app.product_api.service import V3ProductApiService, ProductJobStatusValue
    metadata = {"requested_image_size":"1152x1536", "project_id":"project1","veyra_user_id":101}
    record = SimpleNamespace(job_id="job1", request=SimpleNamespace(metadata=metadata), status=ProductJobStatusValue.PLANNED,
                             generation_result=None, background_generation_request=None)
    def forbidden(*args, **kwargs):
        pytest.fail("Conflict leaked to storage or background executor")
    service = V3ProductApiService()
    monkeypatch.setattr(service, "job_store", SimpleNamespace(get=lambda _:record, save=forbidden))
    monkeypatch.setattr(service, "_blocked_planning_reentry_requires_explicit_resume", lambda *_:False)
    monkeypatch.setattr(main, "v3_route_handlers", SimpleNamespace(
        service=service, project_service=SimpleNamespace(project_lists_job=lambda *_: True)))
    monkeypatch.setattr(main, "_v3_generation_executor", SimpleNamespace(submit=forbidden))
    monkeypatch.setattr(main, "_v3_background_generation_timeout_plan", lambda *_:(60, "test"))
    with pytest.raises(HTTPException) as error:
        main._start_v3_project_generation_background("project1", "job1", {
            "metadata":{"veyra_user_id":101}, "image_options":{"size":"1024x1024"},
        })
    assert error.value.status_code == 422
    assert error.value.detail[0]["loc"] == ["body","image_options","size"]
    assert record.background_generation_request is None and "project1:job1" not in main._v3_background_generation_jobs
