from __future__ import annotations

from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from alchemy_creative_agent_3_0.app.project_mode import InMemoryProjectStore, V3ProjectModeService
from alchemy_creative_agent_3_0.app.project_mode.store import PersistentProjectStore
import alchemy_creative_agent_3_0.app.project_mode.service as project_mode_service_module
from alchemy_creative_agent_3_0.app.product_api.contracts import (
    CreateCreativeJobRequest,
    ProductJobStatusValue,
)
from alchemy_creative_agent_3_0.app.product_api.route_handlers import V3ProductRouteHandlers
from alchemy_creative_agent_3_0.app.product_api.service import ProductJobRecord, V3ProductApiService
from alchemy_creative_agent_3_0.tests.test_v3_doc263_ecommerce_ui_recovery_browser import (
    DESKTOP_HTML,
    DESKTOP_JS,
    MOBILE_HTML,
    MOBILE_JS,
    _browser_page,
)
from app import main as app_main


def _service() -> V3ProjectModeService:
    return V3ProjectModeService(
        product_service=V3ProductApiService(),
        project_store=InMemoryProjectStore(),
    )


def test_workbench_same_selection_replays_terminal_planning_without_opening_another() -> None:
    service = _service()
    project = service.create_project({"user_goal": "A blue poster"}, project_id="project_wb_example").project
    again = service.create_project({"user_goal": "A blue poster"}, project_id=project.project_id).project
    assert again.project_id == project.project_id
    request = {"user_input": "A blue poster", "template_id": "general_template"}
    key = "12345678-1234-4123-a123-1234567890ab"
    started = service.begin_project_planning_operation(project.project_id, request, submission_id=key)
    replayed = service.begin_project_planning_operation(project.project_id, request, submission_id=key)
    assert replayed == {**started, "workbench_replayed": True}
    with pytest.raises(ValueError, match="workbench_submission_conflict"):
        service.begin_project_planning_operation(project.project_id, {**request, "user_input": "A red poster"}, submission_id=key)
    service.fail_project_planning_operation(project.project_id, started["operation_id"], failure_code="planning_unavailable")
    terminal = service.begin_project_planning_operation(project.project_id, request, submission_id=key)
    assert terminal["operation_id"] == started["operation_id"]
    assert terminal["terminal"] and terminal["workbench_replayed"]


def test_doc277_pending_planning_is_project_durable_and_idempotent() -> None:
    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
        }
    ).project
    payload = {
        "user_input": "Create one clean commercial portrait.",
        "template_id": "general_template",
        "metadata": {"require_real_images": True, "requested_image_count": 1},
    }

    first = service.begin_project_planning_operation(project.project_id, payload)
    replay = service.begin_project_planning_operation(project.project_id, payload)
    with pytest.raises(ValueError, match="workbench_project_planning_in_progress"):
        service.begin_project_planning_operation(
            project.project_id,
            {**payload, "user_input": "Create a different commercial portrait."},
        )

    assert first["state"] == "planning"
    assert first["pending"] is True
    assert first["terminal"] is False
    assert replay == {**first, "workbench_replayed": True}
    response = service.get_project(project.project_id)
    assert response.metadata["current_operation"] == first
    assert response.project.job_ids == []


def test_doc277_planning_completion_binds_one_job_and_failure_is_safe_terminal() -> None:
    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
        }
    ).project
    operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
        },
    )

    completed = service.complete_project_planning_operation(
        project.project_id,
        operation["operation_id"],
        job_id="job_doc277",
    )
    assert completed["job_id"] == "job_doc277"
    assert "current_operation" not in service.get_project(project.project_id).metadata

    next_operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create another clean commercial portrait.",
            "template_id": "general_template",
        },
    )
    failed = service.fail_project_planning_operation(
        project.project_id,
        next_operation["operation_id"],
        failure_code="planning_unavailable",
    )
    assert failed == {
        "operation_id": next_operation["operation_id"],
        "state": "planning_failed",
        "terminal": True,
        "pending": False,
        "next_actions": [{"id": "review_project_request"}],
    }
    assert service.get_project(project.project_id).metadata["current_operation"] == failed


def test_doc277_operation_lookup_returns_its_bound_job_not_the_project_tail() -> None:
    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create a visual set.",
            "primary_template_id": "general_template",
        }
    ).project
    project.job_ids.append("job_previous_one_image")
    service.project_store.save_project(project)

    operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create two fresh images.",
            "template_id": "general_template",
            "metadata": {"requested_image_count": 2},
        },
    )
    current_project = service.project_store.get_project(project.project_id)
    current_project.job_ids.append("job_current_two_images")
    service.project_store.save_project(current_project)
    service.complete_project_planning_operation(
        project.project_id,
        operation["operation_id"],
        job_id="job_current_two_images",
    )

    resolved = service.get_project_planning_operation(
        project.project_id,
        operation["operation_id"],
    )

    assert resolved == {
        "operation_id": operation["operation_id"],
        "state": "completed",
        "terminal": True,
        "pending": False,
        "job_id": "job_current_two_images",
        "next_actions": [],
    }

    next_operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create another image.",
            "template_id": "general_template",
        },
    )
    assert service.get_project_planning_operation(
        project.project_id,
        operation["operation_id"],
    ) == resolved
    assert next_operation["operation_id"] != operation["operation_id"]


def test_doc277_operation_lookup_is_exposed_for_the_exact_project_operation(monkeypatch) -> None:
    handlers = V3ProductRouteHandlers(
        service=V3ProductApiService(),
        project_store=InMemoryProjectStore(),
    )
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    client = TestClient(app_main.app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create two images."},
    ).json()["project"]["project_id"]
    operation = handlers.begin_project_planning_operation(
        project_id,
        {
            "user_input": "Create two images.",
            "template_id": "general_template",
        },
    )

    pending = client.get(
        f"/api/v3/creative-agent/projects/{project_id}/planning-operations/{operation['operation_id']}"
    )
    assert pending.status_code == 200
    assert pending.json()["state"] == "planning"
    assert pending.json()["operation_id"] == operation["operation_id"]

    project = handlers.project_service.project_store.get_project(project_id)
    project.job_ids.append("job_exact_operation")
    handlers.project_service.project_store.save_project(project)
    handlers.project_service.complete_project_planning_operation(
        project_id,
        operation["operation_id"],
        job_id="job_exact_operation",
    )
    path = f"/api/v3/creative-agent/projects/{project_id}/planning-operations/{operation['operation_id']}"
    assert client.get(path).status_code == 404  # a project list alone cannot prove the task
    handlers.service.job_store.save(ProductJobRecord(
        request=CreateCreativeJobRequest(user_input="Create two images.", metadata={"project_id": project_id}),
        status=ProductJobStatusValue.PLANNED, job_id_value="job_exact_operation",
    ))
    completed = client.get(path)
    assert completed.status_code == 200
    assert completed.json()["state"] == "completed"
    assert completed.json()["job_id"] == "job_exact_operation"


def test_doc277_terminal_job_overrides_stale_planning_projection() -> None:
    """A terminal Job must not leave the project UI stuck in planning."""

    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
        }
    ).project
    operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
        },
    )
    job_id = "job_doc277_terminal_projection"
    current_project = service.project_store.get_project(project.project_id)
    job_created_at = datetime.now(timezone.utc) + timedelta(seconds=1)
    service.product_service.job_store.save(
        ProductJobRecord(
            request=CreateCreativeJobRequest(
                user_input="Create one clean commercial portrait.",
                metadata={"project_id": project.project_id},
            ),
            status=ProductJobStatusValue.BLOCKED,
            job_id_value=job_id,
            created_at=job_created_at.astimezone(timezone.utc).isoformat(),
        )
    )
    current_project.job_ids.append(job_id)
    service.project_store.save_project(current_project)

    response = service.get_project(project.project_id)

    assert response.project.job_ids == [job_id]
    assert response.metadata["current_operation"] == {
        "state": "failed_no_delivery",
        "terminal": True,
        "pending": False,
        "next_actions": [{"id": "continue"}],
    }


def test_doc277_restart_closes_pending_operation_without_replaying_or_creating_a_job() -> None:
    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
        }
    ).project
    operation = service.begin_project_planning_operation(
        project.project_id,
        {
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
        },
    )

    assert service.close_interrupted_project_planning_operations() == 1
    response = service.get_project(project.project_id)
    assert response.project.job_ids == []
    assert response.metadata["current_operation"] == {
        "operation_id": operation["operation_id"],
        "state": "planning_failed",
        "terminal": True,
        "pending": False,
        "next_actions": [{"id": "review_project_request"}],
    }


def test_doc277_restart_recovery_closes_pending_operation_beyond_public_project_list_limit() -> None:
    service = _service()
    interrupted = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
        }
    ).project
    operation = service.begin_project_planning_operation(
        interrupted.project_id,
        {
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
        },
    )
    for index in range(100):
        service.create_project(
            {
                "user_goal": f"Later project {index}.",
                "primary_template_id": "general_template",
            }
        )

    assert len(service.list_projects(limit=100).projects) == 100
    assert service.close_interrupted_project_planning_operations() == 1
    response = service.get_project(interrupted.project_id)
    assert response.project.job_ids == []
    assert response.metadata["current_operation"] == {
        "operation_id": operation["operation_id"],
        "state": "planning_failed",
        "terminal": True,
        "pending": False,
        "next_actions": [{"id": "review_project_request"}],
    }


def test_doc277_browser_cannot_forge_a_current_planning_operation() -> None:
    service = _service()
    project = service.create_project(
        {
            "user_goal": "Create one clean commercial portrait.",
            "primary_template_id": "general_template",
            "metadata": {
                "doc277_planning_current_operation": {
                    "operation_id": "forged",
                    "state": "planning",
                    "terminal": False,
                    "pending": True,
                }
            },
        }
    ).project

    assert "current_operation" not in service.get_project(project.project_id).metadata


@pytest.mark.parametrize("identical", [True, False])
def test_workers_admit_only_one_new_plan(tmp_path, identical):
    workers = [V3ProjectModeService(product_service=V3ProductApiService(),
                                    project_store=PersistentProjectStore(tmp_path)) for _ in range(2)]
    project = workers[0].create_project({"user_goal": "Studio product"}).project
    barrier = Barrier(2)

    def submit(i):
        barrier.wait(timeout=10)
        try:
            return workers[i].begin_project_planning_operation(
                project.project_id, {"template_id": "general_template", "user_input": "Studio product"},
                submission_id="a" if identical or i == 0 else "b",
            )
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(submit, range(2)))
    accepted = [item for item in results if isinstance(item, dict) and not item.get("workbench_replayed")]
    assert len(accepted) == 1, results
    if identical:
        assert {**accepted[0], "workbench_replayed": True} in results
    else:
        assert "workbench_project_planning_in_progress" in results


@pytest.mark.parametrize("template", ["general_template", "ecommerce_template"])
def test_two_tabs_do_not_share_an_operation_or_restart_planning(monkeypatch, template):
    handlers = V3ProductRouteHandlers(service=V3ProductApiService(), project_store=InMemoryProjectStore())
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    started = []
    monkeypatch.setattr(app_main, "_start_v3_project_planning_background",
                        lambda *args: started.append(args) or True)
    client = TestClient(app_main.app)
    project = handlers.project_service.create_project({"user_goal": "Studio product", "primary_template_id": template}).project
    path = f"/api/v3/creative-agent/projects/{project.project_id}/jobs"
    a = {"Idempotency-Key": "12345678-1234-4123-a123-1234567890ab"}
    b = {"Idempotency-Key": "12345678-1234-4123-a123-1234567890ac"}
    first = {"template_id": template, "user_input": "Study A", "auto_generate": {"quality_mode": "standard"}}
    submit = client.post(path, json=first, headers=a)
    assert submit.status_code == 200, submit.text
    replay = client.post(path, json=first, headers=a)
    assert replay.json()["metadata"]["current_operation"] == submit.json()["metadata"]["current_operation"]
    assert not replay.json()["metadata"]["background_planning_started"]
    for body, headers, code in (
        (dict(first, user_input="Study B"), b, "workbench_project_planning_in_progress"),
        (first, b, "workbench_project_planning_in_progress"),
        (dict(first, user_input="Study C"), {}, "workbench_project_planning_in_progress"),
        (dict(first, auto_generate={"quality_mode": "strict"}), a, "workbench_submission_conflict"),
        (dict(first, user_input="Study D"), a, "workbench_submission_conflict"),
    ):
        conflict = client.post(path, json=body, headers=headers)
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["detail"]["code"] == code
    assert len(started) == 1


@pytest.mark.parametrize("terminal", [ProductJobStatusValue.GENERATED, ProductJobStatusValue.FAILED])
def test_general_auto_generation_handoff_rejects_a_second_submission_until_terminal(tmp_path, monkeypatch, terminal):
    from alchemy_creative_agent_3_0.app.product_api.service import PersistentProductJobStore

    def handlers():
        return V3ProductRouteHandlers(
            service=V3ProductApiService(job_store=PersistentProductJobStore(tmp_path / "jobs")),
            project_store=PersistentProjectStore(tmp_path / "projects"),
        )

    host = handlers()
    project_service = host.project_service
    project_id = project_service.create_project({
        "user_goal": "Studio product", "primary_template_id": "general_template",
    }).project.project_id
    queued = []
    monkeypatch.setattr(app_main, "v3_route_handlers", host)
    monkeypatch.setattr(app_main._v3_planning_executor, "submit", lambda fn, *args: queued.append((fn, args)))
    client = TestClient(app_main.app)
    path = f"/api/v3/creative-agent/projects/{project_id}/jobs"
    a = {"Idempotency-Key": "12345678-1234-4123-a123-1234567890ab"}
    b = {"Idempotency-Key": "12345678-1234-4123-a123-1234567890ac"}
    body = {"template_id": "general_template", "user_input": "Create two more studio shots",
            "auto_generate": {"metadata": {"require_real_images": True, "requested_image_count": 2}}}
    assert client.post(path, json=body, headers=a).status_code == 200

    def fake_plan(pid, payload):
        record = ProductJobRecord(
            request=CreateCreativeJobRequest(user_input=body["user_input"], metadata={**payload["metadata"], "project_id": pid}),
            status=ProductJobStatusValue.PLANNED, job_id_value="job_planned_handoff",
        )
        host.service.job_store.save(record)
        project = project_service.project_store.get_project(pid)
        project.job_ids.append(record.job_id)
        project_service.project_store.save_project(project)
        return {"job_id": record.job_id, "status": record.status}

    handoff_checked = []

    def check_other_worker(pid, jid, auto_payload):
        with monkeypatch.context() as remote:
            remote.setattr(app_main, "v3_route_handlers", handlers())
            for status in (ProductJobStatusValue.PLANNED, ProductJobStatusValue.GENERATING,
                           ProductJobStatusValue.FINALIZING):
                record = host.service.job_store.get(jid)
                record.status = status
                host.service.job_store.save(record)
                blocked = client.post(path, json=body, headers=b)
                assert blocked.status_code == 409, blocked.text
                assert blocked.json()["detail"]["code"] == "workbench_project_planning_in_progress"
            replay = client.post(path, json=body, headers=a)
            assert replay.status_code == 200 and replay.json()["job_id"] == jid
            assert not replay.json()["metadata"]["background_planning_started"]
            handoff_checked.append(jid)
        return True

    monkeypatch.setattr(host, "post_project_job", fake_plan)
    monkeypatch.setattr(app_main, "_start_v3_project_generation_background", check_other_worker)
    run, args = queued.pop()
    run(*args)
    assert handoff_checked == ["job_planned_handoff"]
    assert not queued
    record = host.service.job_store.get("job_planned_handoff")
    record.status = terminal
    host.service.job_store.save(record)
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers())
    next_result = client.post(path, json=body, headers=b)
    assert next_result.status_code == 200, next_result.text
    assert next_result.json()["metadata"]["background_planning_started"]
    assert len(queued) == 1


def test_doc277_http_planning_returns_promptly_and_coalesces_one_background_start(monkeypatch) -> None:
    handlers = V3ProductRouteHandlers(
        service=V3ProductApiService(),
        project_store=InMemoryProjectStore(),
    )
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    queued: list[tuple[object, tuple[object, ...]]] = []
    monkeypatch.setattr(
        app_main._v3_planning_executor,
        "submit",
        lambda fn, *args: queued.append((fn, args)),
    )

    client = TestClient(app_main.app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean commercial portrait."},
    ).json()["project"]["project_id"]
    payload = {
        "user_input": "Create one clean commercial portrait.",
        "template_id": "general_template",
        "auto_generate": {"quality_mode": "standard", "metadata": {"require_real_images": True}},
    }
    first = client.post(f"/api/v3/creative-agent/projects/{project_id}/jobs", json=payload)
    replay = client.post(f"/api/v3/creative-agent/projects/{project_id}/jobs", json=payload)

    assert first.status_code == 200
    assert replay.status_code == 200
    assert first.json()["status"] == "planning"
    assert replay.json()["status"] == "planning"
    assert replay.json()["metadata"]["background_planning_started"] is False
    assert client.post(f"/api/v3/creative-agent/projects/{project_id}/jobs",
                       json=dict(payload, user_input="Other")).status_code == 409
    assert first.json()["metadata"]["current_operation"] == replay.json()["metadata"]["current_operation"]
    assert len(queued) == 1
    operation_id = first.json()["metadata"]["current_operation"]["operation_id"]
    with app_main._v3_background_planning_operations_lock:
        app_main._v3_background_planning_operations.pop(f"{project_id}:{operation_id}", None)


def test_doc277_background_planning_failure_closes_without_creating_a_job(monkeypatch) -> None:
    handlers = V3ProductRouteHandlers(
        service=V3ProductApiService(),
        project_store=InMemoryProjectStore(),
    )
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    queued: list[tuple[object, tuple[object, ...]]] = []
    monkeypatch.setattr(
        app_main._v3_planning_executor,
        "submit",
        lambda fn, *args: queued.append((fn, args)),
    )
    monkeypatch.setattr(
        handlers,
        "post_project_job",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("planner unavailable")),
    )

    client = TestClient(app_main.app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean commercial portrait."},
    ).json()["project"]["project_id"]
    response = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
            "auto_generate": {"quality_mode": "standard", "metadata": {"require_real_images": True}},
        },
    )
    assert response.status_code == 200
    assert len(queued) == 1

    worker, arguments = queued.pop()
    worker(*arguments)

    project = client.get(f"/api/v3/creative-agent/projects/{project_id}").json()
    operation = project["metadata"]["current_operation"]
    assert operation["state"] == "planning_failed"
    assert operation["next_actions"] == [{"id": "review_project_request"}]
    assert project["project"]["job_ids"] == []


def test_doc277_profile_contract_failure_keeps_its_runtime_reason_code():
    response = {"metadata": {"generation_lifecycle_failure": {
        "failure_code": "remote_creative_brain_task_profile_invalid",
        "reason_code": "remote_creative_brain_task_profile_invalid",
    }}}
    assert app_main._v3_blocked_planning_failure_code(response, job_id="job_profile_failure") == "remote_creative_brain_task_profile_invalid"


def test_doc277_background_brain_failure_preserves_job_bound_terminal_projection(monkeypatch) -> None:
    # This lifecycle test exercises diagnostic projection only. Replace the
    # existing identity digest machinery so this focused test does not perform
    # integrity-digest work unrelated to its assertion.
    monkeypatch.setattr(project_mode_service_module, "stable_id", lambda *parts: "_".join(map(str, parts)))
    monkeypatch.setattr(V3ProjectModeService, "_doc277_digest", staticmethod(lambda _value: ""))
    handlers = V3ProductRouteHandlers(
        service=V3ProductApiService(),
        project_store=InMemoryProjectStore(),
    )
    monkeypatch.setattr(handlers.service.output_store, "list_by_job", lambda _job_id: [])
    monkeypatch.setattr(app_main, "v3_route_handlers", handlers)
    queued: list[tuple[object, tuple[object, ...]]] = []
    monkeypatch.setattr(
        app_main._v3_planning_executor,
        "submit",
        lambda fn, *args: queued.append((fn, args)),
    )
    job_id = "job_doc277_remote_brain_unavailable"

    def blocked_job(project_id: str, _payload: dict) -> dict:
        handlers.service.job_store.save(ProductJobRecord(
            request=CreateCreativeJobRequest(user_input=_payload["user_input"], metadata={"project_id": project_id}),
            status=ProductJobStatusValue.BLOCKED, job_id_value=job_id,
        ))
        project = handlers.project_service.project_store.get_project(project_id)
        project.job_ids.append(job_id)
        handlers.project_service.project_store.save_project(project)
        return {
            "job_id": job_id,
            "status": "blocked",
            "metadata": {
                "generation_lifecycle_failure": {
                    "schema_version": "v3_generation_lifecycle_failure_v1",
                    "status": "blocked",
                    "failure_family": "remote_creative_brain",
                    "failure_code": "remote_brain_unavailable",
                    "reason_code": "remote_brain_unavailable",
                    "provider_request_started": False,
                    "remote_creative_brain_outcome": {
                        "schema_version": "v3_remote_creative_brain_outcome_v1",
                        "state": "blocked",
                        "reason_code": "remote_brain_unavailable",
                        "outcome_class": "remote_provider_error",
                        "llm_used": False,
                        "fallback_used": True,
                        "remote_provider_available": True,
                        "remote_provider_availability_reason": "configured",
                        "remote_brain_request_started": True,
                        "remote_brain_request_acceptance": "dispatched",
                        "remote_error_class": "timeout",
                        "remote_brain_stage": "plan",
                        "remote_http_status_code": 503,
                        "remote_provider_transport_kind": "timeout",
                        "prompt_validation": [
                            {"attempt": 1, "action": "retry", "output_index": 2, "field": "prompt",
                             "reason": "empty", "detail": "must-not-be-persisted"},
                            {"attempt": 2, "action": "blocked", "field": "finalizer_response"},
                            {"attempt": 2, "action": "blocked", "field": "must-not-be-persisted"},
                        ],
                        "provider_api_key": "must-not-be-persisted",
                        "raw_provider_body": "must-not-be-persisted",
                        "user_prompt": "must-not-be-persisted",
                    },
                },
            },
        }

    monkeypatch.setattr(handlers, "post_project_job", blocked_job)

    client = TestClient(app_main.app)
    project_id = client.post(
        "/api/v3/creative-agent/projects",
        json={"user_goal": "Create one clean commercial portrait."},
    ).json()["project"]["project_id"]
    response = client.post(
        f"/api/v3/creative-agent/projects/{project_id}/jobs",
        json={
            "user_input": "Create one clean commercial portrait.",
            "template_id": "general_template",
            "auto_generate": {"quality_mode": "standard", "metadata": {"require_real_images": True}},
        },
    )
    assert response.status_code == 200
    assert len(queued) == 1

    worker, arguments = queued.pop()
    worker(*arguments)

    project = client.get(f"/api/v3/creative-agent/projects/{project_id}").json()
    operation = project["metadata"]["current_operation"]
    assert operation["state"] == "planning_failed"
    assert operation["job_id"] == job_id
    assert operation["failure_code"] == "remote_brain_unavailable"
    assert project["project"]["job_ids"] == [job_id]
    detail_response = client.get(
        f"/api/v3/creative-agent/projects/{project_id}/planning-operations/{operation['operation_id']}"
    )
    assert detail_response.status_code == 200
    operation_detail = detail_response.json()
    assert operation_detail["job_id"] == job_id
    assert "failure_diagnostics" not in operation_detail
    assert "prompt_validation" not in operation_detail
    expected_diagnostics = {
        "schema_version": "v3_project_planning_failure_diagnostics_v1",
        "prompt_validation": [
            {"attempt": 1, "action": "retry", "output_index": 2, "field": "prompt", "reason": "empty"},
            {"attempt": 2, "action": "blocked", "field": "finalizer_response"},
        ],
        "outcome_class": "remote_provider_error",
        "llm_used": False,
        "fallback_used": True,
        "remote_provider_available": True,
        "remote_provider_availability_reason": "configured",
        "remote_brain_request_started": True,
        "remote_brain_request_acceptance": "dispatched",
        "remote_error_class": "timeout",
        "remote_brain_stage": "plan",
        "remote_http_status_code": 503,
        "remote_provider_transport_kind": "timeout",
    }
    failed_records = handlers.project_service.project_store.list_private_records(
        project_id,
        "doc277_project_planning_operations",
    )
    assert any(
        item.get("record_kind") == "failed"
        and item.get("job_id") == job_id
        and item.get("failure_code") == "remote_brain_unavailable"
        and item.get("failure_diagnostics") == expected_diagnostics
        for item in failed_records
    )
    assert all(
        "provider_api_key" not in item.get("failure_diagnostics", {})
        and "raw_provider_body" not in item.get("failure_diagnostics", {})
        and "user_prompt" not in item.get("failure_diagnostics", {})
        for item in failed_records
        if item.get("record_kind") == "failed"
    )
    with app_main._v3_background_planning_operations_lock:
        app_main._v3_background_planning_operations.pop(
            f"{project_id}:{operation['operation_id']}",
            None,
        )


def _planning_failed_project() -> dict:
    return {
        "project_id": "doc277-project",
        "title": "Planning failure",
        "user_goal": "Create one clean commercial portrait.",
        "short_summary": "Create one clean commercial portrait.",
        "primary_template_id": "general_template",
        "job_ids": [],
        "metadata": {
            "current_operation": {
                "operation_id": "doc277-operation",
                "state": "planning_failed",
                "terminal": True,
                "pending": False,
                "next_actions": [{"id": "review_project_request"}],
            }
        },
    }


def test_doc277_desktop_terminal_planning_never_shows_preparing_or_retries() -> None:
    project = _planning_failed_project()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = _browser_page(browser, html_path=DESKTOP_HTML, script_path=DESKTOP_JS)
            page.evaluate(
                """
                (project) => {
                  v3State.currentProject = project;
                  v3State.currentJob = { job_id: "stale-job", status: "planned" };
                  v3State.selectedScenario = "general_creative";
                  v3State.templateCatalogStatus = "ready";
                  v3State.templates = [{ template_id: "general_template", project_can_create_jobs: true }];
                  document.querySelector("#v3ProjectNextActions").addEventListener("click", handleV3ProjectActionClick);
                  renderV3ProjectNextActions();
                }
                """,
                project,
            )
            text = page.locator("#v3ProjectNextActions").inner_text()
            assert "本次规划未完成" in text
            assert "正在准备生成" not in page.locator("body").inner_text()
            assert page.locator("[data-v3-project-action='review_project_request']").count() == 1
            assert page.locator("[data-v3-project-action='start_first_generation']").count() == 0

            page.locator("[data-v3-project-action='review_project_request']").click()
            assert page.evaluate("window.__doc263Requests.filter((item) => item.method === 'POST').length") == 0
        finally:
            browser.close()


def test_doc277_mobile_terminal_planning_never_shows_preparing_or_retries() -> None:
    project = _planning_failed_project()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = _browser_page(browser, html_path=MOBILE_HTML, script_path=MOBILE_JS)
            page.evaluate(
                """
                (project) => {
                  ensureMobileLayers();
                  setupMobileV3Adapter();
                  mobileV3State.currentProject = project;
                  mobileV3State.projects = [project];
                  mobileV3State.currentJob = { job_id: "stale-job", status: "planned" };
                  mobileV3State.selectedTemplate = "general_template";
                  renderMobileV3ProjectCurrentOperation(project);
                  openMobileSurface("v3-project-detail");
                }
                """,
                project,
            )
            text = page.locator("#mobileV3ProjectCurrentOperation").inner_text()
            assert "本次规划未完成" in text
            assert "正在准备生成" not in page.locator("body").inner_text()
            assert page.locator("[data-mobile-v3-project-action='review_project_request']").count() == 1

            page.locator("[data-mobile-v3-project-action='review_project_request']").click()
            assert page.evaluate("window.__doc263Requests.filter((item) => item.method === 'POST').length") == 0
        finally:
            browser.close()


def test_doc277_brain_failure_projection_has_specific_desktop_and_mobile_copy() -> None:
    project = _planning_failed_project()
    project["job_ids"] = ["job_doc277_remote_brain_unavailable"]
    project["metadata"]["current_operation"].update(
        {
            "job_id": "job_doc277_remote_brain_unavailable",
            "failure_code": "remote_brain_unavailable",
        }
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            desktop = _browser_page(browser, html_path=DESKTOP_HTML, script_path=DESKTOP_JS)
            desktop.evaluate(
                """
                (project) => {
                  v3State.currentProject = project;
                  v3State.currentJob = null;
                  v3State.selectedScenario = 'general_creative';
                  v3State.templateCatalogStatus = 'ready';
                  v3State.templates = [{ template_id: 'general_template', project_can_create_jobs: true }];
                  renderV3ProjectNextActions();
                }
                """,
                project,
            )
            assert "共享创意大脑暂时不可用" in desktop.locator("#v3ProjectNextActions").inner_text()

            mobile = _browser_page(browser, html_path=MOBILE_HTML, script_path=MOBILE_JS)
            mobile.evaluate(
                """
                (project) => {
                  ensureMobileLayers();
                  setupMobileV3Adapter();
                  mobileV3State.currentProject = project;
                  mobileV3State.projects = [project];
                  mobileV3State.currentJob = null;
                  mobileV3State.selectedTemplate = 'general_template';
                  renderMobileV3ProjectCurrentOperation(project);
                }
                """,
                project,
            )
            assert "共享创意大脑暂时不可用" in mobile.locator("#mobileV3ProjectCurrentOperation").inner_text()
        finally:
            browser.close()
