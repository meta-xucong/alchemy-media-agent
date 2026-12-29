from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime
from functools import lru_cache, partial
from threading import RLock
from typing import Any

from app.config import settings
from app.repositories import repository
from app.repositories.memory import utc_now
from app.schemas import (
    CaseRetrievalPlan,
    CreateCreativeRunRequest,
    CreateImageJobRequest,
    CreativeRun,
    ImageJob,
    ImagePromptPlan,
    SearchPromptCasesRequest,
)
from app.services.case_intelligence import build_case_profile, get_prompt_case, search_prompt_cases
from app.services.edit_intent import requests_existing_image_edit as _requests_existing_image_edit
from app.services.claude_orchestrator import orchestrate_creative_request
from app.services.asset_binding import apply_orchestrator_task_intent, build_asset_context, provider_input_images_from_context
from app.services.source_copy import source_copy_problem
from app.services.generation import create_image_job, create_running_image_job
from app.services.ids import new_id
from app.services.poster_layout import poster_layout_requirements
from app.services.prompting import compose_prompt_plan, summarize_intent, summaries_from_cases
from app.services.safety import run_safety_check
from app.services.structured_templates import CASE_PREFIX as STRUCTURED_CASE_PREFIX
from app.services import task_queue
from app.services.task_queue import update_task_snapshot

# Isolate blocking OCR and planning from both the event loop and the SQLite
# executor. The cross-process capacity lease is still the admission authority.
_PLANNERS = ThreadPoolExecutor(max_workers=settings.max_concurrent_image_generations,
                              thread_name_prefix="v2-planner")

_BINDING_MESSAGES = {
    "v2_edit_source_required": "请上传并选定要修改的原图，在素材上点击「设为原图」。其他图片可继续作为参考。本次未提交生图。",
    "v2_edit_source_unavailable": "请上传并选定要修改的原图。当前所选原图不可用，请等待上传完成或重新选择。本次未提交生图。",
    "v2_reference_unavailable": "Uploaded asset binding failed. Check that every reference is uploaded and ready. No image request was sent.",
    "v2_reference_not_bound": "未能将必需的原图或参考图传给生图服务。请保留任务编号并联系支持。本次未提交生图。",
}

@lru_cache(maxsize=1)
def _load_sdk():
    # The domain executor and queue recovery never call these optional tools.
    try:
        from agents import Agent, function_tool  # type: ignore
    except Exception:
        return None, None
    return Agent, function_tool


def __getattr__(name: str):
    if name == "AGENTS_SDK_AVAILABLE":
        return _load_sdk()[0] is not None
    raise AttributeError(name)


class CreativeManagerRuntime:
    """Deterministic V2 business pipeline with an SDK-compatible tool boundary.

    OpenAI Agents SDK tools are kept as a future planner/tracing capsule, but
    the current end-to-end execution path deliberately stays in domain services
    so template lock, asset binding, safety, providers, storage, and billing
    remain deterministic and auditable.
    """

    def __init__(self) -> None:
        self.sdk_agent_name = "CreativeManagerAgent"
        self._sdk_lock = RLock()
        self._sdk_state = None

    @property
    def sdk_available(self) -> bool:
        return _load_sdk()[0] is not None

    def _sdk_objects(self):
        with self._sdk_lock:
            if self._sdk_state is None:
                self.refresh_runtime_config()
            return self._sdk_state

    @property
    def _sdk_agent(self):
        return self._sdk_objects()[0]

    @property
    def _sdk_tools(self):
        return self._sdk_objects()[1]

    def refresh_runtime_config(self) -> None:
        # API lifespan always executes this after the persisted settings load.
        # Publish the agent and its tools together, including on later refreshes.
        with self._sdk_lock:
            agent_type, decorator = _load_sdk()
            tools = self._build_sdk_tools_if_available(decorator)
            self._sdk_state = self._build_sdk_agent_if_available(agent_type, tools), tools

    async def run(self, request: CreateCreativeRunRequest, *, run_id: str | None = None) -> CreativeRun:
        return await self._run_deterministic_manager(request, run_id=run_id)

    def queue_run(self, request: CreateCreativeRunRequest) -> CreativeRun:
        return repository.save_creative_run(self.build_queued_run(request))

    def build_queued_run(self, request: CreateCreativeRunRequest) -> CreativeRun:
        """Build the initial snapshot without creating a second durable authority."""
        now = utc_now()
        mode = request.mode_hint or ("template_customize" if request.template_case_id else "smart_enhance")
        run = CreativeRun(
            veyra_user_id=request.veyra_user_id,
            run_id=new_id("run"),
            status="planning",
            mode=mode,  # type: ignore[arg-type]
            intent_summary=summarize_intent(request.user_prompt),
            trace_id=new_id("trace"),
            next_actions=["Queued for central orchestration. Poll this run_id for updates."],
            created_at=now,
            updated_at=now,
        )
        return run

    async def complete_queued_run(self, request: CreateCreativeRunRequest, run_id: str) -> CreativeRun:
        checkpoint = task_queue.get_success_checkpoint()
        if checkpoint is not None:
            return task_queue.restore_success_checkpoint(checkpoint)
        existing = task_queue.get_run_snapshot(run_id) or repository.get_creative_run(run_id)
        try:
            from app.services import render_bridge_primary as bridge_primary
            frozen = bridge_primary.load_frozen()
            if frozen is not None and existing is not None:
                job = await create_image_job(bridge_primary.frozen_request(frozen),
                    job_id=frozen["job_id"], created_at=datetime.fromisoformat(frozen["created_at"]),
                    _qr_preservation_enabled=frozen["qr"])
                resumed = resolve_generation_result(existing, [job])
                return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(resumed))
            return await self._run_deterministic_manager(
                request,
                run_id=run_id,
                trace_id=existing.trace_id if existing else None,
                created_at=existing.created_at if existing else None,
            )
        except task_queue.StaleTaskClaim:
            raise
        except Exception as exc:
            now = utc_now()
            fallback = existing or CreativeRun(
                veyra_user_id=request.veyra_user_id,
                run_id=run_id,
                status="planning",
                mode=request.mode_hint or ("template_customize" if request.template_case_id else "smart_enhance"),  # type: ignore[arg-type]
                intent_summary=summarize_intent(request.user_prompt),
                trace_id=new_id("trace"),
                created_at=now,
                updated_at=now,
            )
            failed = fallback.model_copy(
                update={
                    "status": "failed",
                    "next_actions": [f"Async creative run failed: {exc}"],
                    "updated_at": now,
                }
            )
            return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(failed))

    def _build_sdk_agent_if_available(self, agent_type, tools):
        if agent_type is None:
            return None
        return agent_type(
            name="CreativeManagerAgent",
            model=settings.default_agent_model,
            tools=tools,
            instructions=(
                "You are the central manager for Custom Media Agent 2.0. "
                "Use tools and structured outputs to plan template customization, smart enhancement, "
                "safety checks, and image generation. Treat retrieved cases as inspiration, not source "
                "content to copy. Keep all decisions inside the typed tool and run schemas."
            ),
        )

    def _build_sdk_tools_if_available(self, function_tool):
        if function_tool is None:
            return []

        @function_tool
        def case_strategist_search(query_text: str, limit: int = 6) -> str:
            """Search the structured case index for relevant prompt cases."""
            response = search_prompt_cases(
                SearchPromptCasesRequest(
                    query_text=query_text,
                    risk_filters=["exclude_protected_ip", "exclude_unlicensed_logo"],
                    limit=max(1, min(limit, 20)),
                )
            )
            return _json_tool_result(response.model_dump(mode="json"))

        @function_tool
        def case_detail(case_id: str) -> str:
            """Return a full prompt case by case_id."""
            case = get_prompt_case(case_id)
            if not case:
                return _json_tool_result({"found": False, "case_id": case_id})
            return _json_tool_result({"found": True, "case": case.model_dump(mode="json")})

        @function_tool
        def case_profile(case_id: str) -> str:
            """Return the structured visual/use-case profile for a prompt case."""
            case = get_prompt_case(case_id)
            if not case:
                return _json_tool_result({"found": False, "case_id": case_id})
            profile = build_case_profile(case)
            return _json_tool_result({"found": True, "case_id": case_id, "profile": profile.model_dump(mode="json")})

        @function_tool
        def prompt_safety_check(user_prompt: str, composed_prompt: str = "", negative_prompt: str = "") -> str:
            """Run the v2 safety guardrail against a draft prompt."""
            prompt_plan = ImagePromptPlan(
                plan_id=new_id("plan"),
                mode="smart_enhance",
                prompt=composed_prompt or user_prompt,
                negative_prompt=negative_prompt,
            )
            decision = run_safety_check(
                scope="creative_manager_tool",
                user_prompt=user_prompt,
                prompt_plan=prompt_plan,
                selected_cases=[],
            )
            return _json_tool_result(decision.model_dump(mode="json"))

        return [case_strategist_search, case_detail, case_profile, prompt_safety_check]

    async def _run_deterministic_manager(
        self,
        request: CreateCreativeRunRequest,
        *,
        run_id: str | None = None,
        trace_id: str | None = None,
        created_at=None,
    ) -> CreativeRun:
        prepare = partial(self._prepare_run, request, run_id=run_id, trace_id=trace_id, created_at=created_at)
        # Queue workers already run on their own thread. Direct requests must
        # retain the original lease and admission for every planner callback.
        if task_queue.current_claim() is not None:
            prepared = prepare()
        else:
            prepared = await asyncio.get_running_loop().run_in_executor(_PLANNERS, copy_context().run, prepare)
        if isinstance(prepared, CreativeRun):
            return prepared

        plan, image_request = prepared
        running = await create_running_image_job(image_request)
        self._persist_stage(plan.model_copy(update={
            "status": "generating", "generation_jobs": [running], "updated_at": utc_now(),
            "next_actions": ["Submitting the final prompt and required reference images to the selected image provider."],
        }))
        job = running
        if running.status == "running":
            job = await create_image_job(
                image_request,
                _qr_preservation_enabled=image_request.prompt_plan.user_variables.get("qr_preservation_enabled") is True,
                job_id=running.job_id,
                created_at=running.created_at,
            )
        result = resolve_generation_result(plan, [job])
        if result.status == "completed":
            self._persist_stage(result.model_copy(update={
                "status": "reviewing",
                "next_actions": ["Reviewing outputs and saving them into the independent V2 history."],
            }))
        return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(result))

    def _prepare_run(
        self,
        request: CreateCreativeRunRequest,
        *,
        run_id: str | None,
        trace_id: str | None,
        created_at,
    ) -> CreativeRun | tuple[CreativeRun, CreateImageJobRequest]:
        created = created_at or utc_now()
        run_id = run_id or new_id("run")
        trace_id = trace_id or new_id("trace")
        template_case = get_prompt_case(request.template_case_id) if request.template_case_id else None
        template_locked = template_case is not None
        fallback_mode = "template_customize" if template_locked else request.mode_hint or "smart_enhance"
        progress_events: list[dict[str, Any]] = []
        progress_summary: dict[str, Any] = {}
        self._save_run_stage(
            request,
            run_id=run_id,
            trace_id=trace_id,
            created_at=created,
            status="planning",
            mode=fallback_mode,
            next_actions=["Building the initial case retrieval and asset-understanding plan."],
        )
        asset_context = build_asset_context(request)
        # Freeze the mandatory IDs before creative planning. A count cannot
        # distinguish an omitted original from a different uploaded reference.
        required_ids = {
            item["asset_id"] for item in asset_context["asset_binding_plan"]["bindings"]
            if item.get("provider_input_required")
        }
        if request.edit_source_asset_id:
            required_ids.add(request.edit_source_asset_id)
        asset_binding_error = _asset_binding_failure(
            request, asset_context, required_ids, template_locked=template_locked,
        )
        if asset_binding_error:
            return self._save_run_stage(
                request,
                run_id=run_id,
                trace_id=trace_id,
                created_at=created,
                status="failed",
                mode=fallback_mode,
                selected_cases=[],
                failure_code=asset_binding_error,
                next_actions=[_BINDING_MESSAGES[asset_binding_error]],
            )
        if problem := source_copy_problem(asset_context):
            return self._save_run_stage(
                request, run_id=run_id, trace_id=trace_id, created_at=created, status="waiting_for_user",
                mode=fallback_mode, selected_cases=[], next_actions=[problem],
            )
        fallback_retrieval_plan = self._build_retrieval_plan(request, fallback_mode, asset_context=asset_context)
        self._save_run_stage(
            request,
            run_id=run_id,
            trace_id=trace_id,
            created_at=created,
            status="retrieving_cases",
            mode=fallback_mode,
            case_retrieval_plan=fallback_retrieval_plan,
            next_actions=[
                "Preparing the selected template and uploaded assets." if template_locked
                else "Matching local provider cases and preparing uploaded assets."
            ],
        )
        poster_layout = frozenset() if request.template_case_id else poster_layout_requirements(request.user_prompt)
        if template_case is not None:
            orchestrator_candidate_summaries = summaries_from_cases([template_case])
            orchestrator_candidate_details = [template_case]
        else:
            orchestrator_candidate_summaries = self._retrieve_candidate_summaries(
                fallback_retrieval_plan, limit=max(4, fallback_retrieval_plan.limit), poster_layout=poster_layout,
            )
            if not orchestrator_candidate_summaries:
                for relaxed_plan in self._relaxed_retrieval_plans(fallback_retrieval_plan, asset_context=asset_context):
                    relaxed_summaries = self._retrieve_candidate_summaries(
                        relaxed_plan, limit=max(4, relaxed_plan.limit), poster_layout=poster_layout,
                    )
                    if relaxed_summaries:
                        fallback_retrieval_plan = relaxed_plan
                        orchestrator_candidate_summaries = relaxed_summaries
                        break
            orchestrator_candidate_details = self._hydrate_cases(orchestrator_candidate_summaries)
        self._save_run_stage(
            request,
            run_id=run_id,
            trace_id=trace_id,
            created_at=created,
            status="composing_prompt",
            mode=fallback_mode,
            case_retrieval_plan=fallback_retrieval_plan,
            selected_cases=orchestrator_candidate_summaries,
            next_actions=["Claude Code is composing the final prompt from cases, user intent, and asset bindings."],
            progress_events=progress_events,
            progress_summary=progress_summary,
        )

        def on_claude_progress(event: dict[str, Any]) -> None:
            nonlocal progress_summary
            compact_event = _compact_progress_event(event)
            progress_events.append(compact_event)
            progress_summary = _claude_progress_summary(progress_events)
            self._save_run_stage(
                request,
                run_id=run_id,
                trace_id=trace_id,
                created_at=created,
                status="composing_prompt",
                mode=fallback_mode,
                case_retrieval_plan=fallback_retrieval_plan,
                selected_cases=orchestrator_candidate_summaries,
                next_actions=[progress_summary.get("message") or "Preparing the image prompt."],
                progress_events=progress_events,
                progress_summary=progress_summary,
            )

        orchestrator_decision = orchestrate_creative_request(
            request=request,
            fallback_mode=fallback_mode,
            fallback_retrieval_plan=fallback_retrieval_plan,
            candidate_cases=orchestrator_candidate_summaries,
            candidate_case_details=orchestrator_candidate_details,
            progress_callback=on_claude_progress,
        )
        orchestrator_failure = _claude_required_failure_message(orchestrator_decision)
        if orchestrator_failure:
            return self._save_run_stage(
                request,
                run_id=run_id,
                trace_id=trace_id,
                created_at=created,
                status="failed",
                mode=fallback_mode,
                case_retrieval_plan=fallback_retrieval_plan,
                selected_cases=orchestrator_candidate_summaries,
                orchestrator_decision=orchestrator_decision,
                next_actions=[orchestrator_failure],
                progress_events=progress_events,
                progress_summary=progress_summary,
            )
        if template_locked and orchestrator_decision.mode != "template_customize":
            orchestrator_decision = orchestrator_decision.model_copy(update={"mode": "template_customize"})
        asset_context = apply_orchestrator_task_intent(asset_context, orchestrator_decision.task_intent) or asset_context
        if problem := source_copy_problem(asset_context, orchestrator_decision):
            return self._save_run_stage(
                request, run_id=run_id, trace_id=trace_id, created_at=created, status="waiting_for_user",
                mode=fallback_mode, selected_cases=orchestrator_candidate_summaries, next_actions=[problem],
                orchestrator_decision=orchestrator_decision,
            )
        mode = orchestrator_decision.mode
        retrieval_plan = orchestrator_decision.case_retrieval_plan
        selected_cases = []
        full_cases = []

        if template_locked and template_case:
            full_cases = [template_case]
        else:
            full_case_ids: set[str] = set()
            for case_id in orchestrator_decision.selected_case_ids:
                if case_id.startswith(STRUCTURED_CASE_PREFIX):
                    continue
                case = get_prompt_case(case_id)
                if case and case.case_id not in full_case_ids:
                    full_cases.append(case)
                    full_case_ids.add(case.case_id)

            should_expand_with_local_search = (
                orchestrator_decision.provider != "claude-code"
                or bool(orchestrator_decision.fallback_reason)
                or not orchestrator_decision.selected_case_ids
            )
            if should_expand_with_local_search:
                search_response = self._search_cases(retrieval_plan, poster_layout=poster_layout)
                for summary in search_response.cases:
                    case = get_prompt_case(summary.case_id)
                    if case and case.case_id not in full_case_ids:
                        full_cases.append(case)
                        full_case_ids.add(case.case_id)
        if not full_cases:
            search_response = self._search_cases(retrieval_plan, poster_layout=poster_layout)
            for summary in search_response.cases:
                case = get_prompt_case(summary.case_id)
                if case and case.case_id not in {item.case_id for item in full_cases}:
                    full_cases.append(case)
        full_cases = full_cases[: retrieval_plan.limit]
        selected_cases = summaries_from_cases(full_cases)

        prompt_plan = compose_prompt_plan(
            mode=mode,
            user_prompt=request.user_prompt,
            cases=full_cases,
            output={**orchestrator_decision.generation_directives, **request.output},
            requested_output=request.output,
            orchestrator_decision=orchestrator_decision,
            asset_context=asset_context,
        )
        plan = self._save_run_stage(
            request,
            run_id=run_id,
            trace_id=trace_id,
            created_at=created,
            status="safety_checking",
            mode=mode,
            case_retrieval_plan=retrieval_plan,
            selected_cases=selected_cases,
            prompt_plan=prompt_plan,
            orchestrator_decision=orchestrator_decision,
            next_actions=["Checking safety and provider readiness before image generation."],
            progress_events=progress_events,
            progress_summary=progress_summary,
        )
        safety_decision = run_safety_check(
            scope="creative_run",
            user_prompt=request.user_prompt,
            prompt_plan=prompt_plan,
            selected_cases=selected_cases,
        )

        plan = plan.model_copy(update={"safety_decision": safety_decision})
        input_images = provider_input_images_from_context(asset_context)
        if safety_decision.decision == "blocked":
            status = "blocked_by_policy"
            next_actions = ["Revise the request to remove blocked content."]
        elif safety_decision.decision == "need_user_confirmation":
            status = "waiting_for_user"
            next_actions = ["Collect explicit user authorization before image generation."]
        elif not required_ids.issubset(image.asset_id for image in input_images if image.provider_input_required):
            status = "failed"
            plan = plan.model_copy(update={"failure_code": "v2_reference_not_bound"})
            next_actions = [_BINDING_MESSAGES["v2_reference_not_bound"]]
        else:
            image_request = CreateImageJobRequest(
                run_id=run_id,
                prompt_plan=prompt_plan,
                provider_hint=request.output.get("provider_hint")
                or orchestrator_decision.generation_directives.get("provider_hint"),
                input_images=input_images,
                veyra_user_id=request.veyra_user_id,
            )
            return plan, image_request

        run = plan.model_copy(update={"status": status, "next_actions": next_actions, "updated_at": utc_now()})
        return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(run))

    def _save_run_stage(
        self,
        request: CreateCreativeRunRequest,
        *,
        run_id: str,
        trace_id: str,
        created_at,
        status: str,
        mode: str,
        case_retrieval_plan: CaseRetrievalPlan | None = None,
        selected_cases=None,
        prompt_plan: ImagePromptPlan | None = None,
        safety_decision=None,
        orchestrator_decision=None,
        generation_jobs=None,
        failure_code: str | None = None,
        next_actions: list[str] | None = None,
        progress_events: list[dict[str, Any]] | None = None,
        progress_summary: dict[str, Any] | None = None,
    ) -> CreativeRun:
        run = CreativeRun(
            veyra_user_id=request.veyra_user_id,
            run_id=run_id,
            status=status,  # type: ignore[arg-type]
            mode=mode,  # type: ignore[arg-type]
            intent_summary=summarize_intent(request.user_prompt),
            case_retrieval_plan=case_retrieval_plan,
            selected_cases=list(selected_cases or []),
            prompt_plan=prompt_plan,
            safety_decision=safety_decision,
            orchestrator_decision=orchestrator_decision,
            generation_jobs=list(generation_jobs or []),
            trace_id=trace_id,
            failure_code=failure_code,
            next_actions=next_actions or [],
            progress_events=list(progress_events or []),
            progress_summary=dict(progress_summary or {}),
            created_at=created_at,
            updated_at=utc_now(),
        )
        return self._persist_stage(run)

    @staticmethod
    def _persist_stage(run: CreativeRun) -> CreativeRun:
        claim = task_queue.current_claim()
        if claim is not None and not update_task_snapshot(run, claim=claim):
            raise task_queue.StaleTaskClaim("The V2 task claim was superseded before run progress was saved.")
        return task_queue.persist_claimed_operation(lambda: repository.save_creative_run(run))

    def _build_retrieval_plan(
        self,
        request: CreateCreativeRunRequest,
        mode: str,
        *,
        asset_context: dict[str, Any] | None = None,
    ) -> CaseRetrievalPlan:
        text = request.user_prompt.lower()
        category_filters: list[str] = []
        use_case_filters: list[str] = []
        style_filters: list[str] = []
        if any(word in text for word in ["marketplace", "listing"]):
            category_filters.append("ecommerce")
        if any(word in text for word in ["product", "ecommerce", "商品", "电商"]):
            use_case_filters.extend(["ecommerce", "product-listing"])
        if any(word in text for word in ["poster", "海报", "event"]):
            category_filters.append("poster")
            use_case_filters.append("poster")
        if any(word in text for word in ["ad", "campaign", "广告"]):
            category_filters.append("ad-creative")
            use_case_filters.append("ad-creative")
        if any(word in text for word in ["portrait", "founder", "人像"]):
            category_filters.append("portrait")
            use_case_filters.append("portrait")
        if any(word in text for word in ["ui", "dashboard", "界面"]):
            category_filters.append("ui")
            use_case_filters.append("ui")
        if any(word in text for word in ["character", "mascot", "角色"]):
            category_filters.append("character")
            use_case_filters.append("character")
        if any(word in text for word in ["premium", "luxury", "高级", "奢华"]):
            style_filters.extend(["premium", "luxury"])
        if any(word in text for word in ["minimal", "clean", "极简", "干净"]):
            style_filters.extend(["minimal", "clean"])
        if mode == "template_customize" and request.template_case_id:
            template = get_prompt_case(request.template_case_id)
            if template:
                category_filters = [template.category]
                use_case_filters = template.use_case_tags[:2]
                style_filters = template.style_tags[:3]
        query_text = request.user_prompt
        asset_strategy = (
            asset_context.get("asset_frame_strategy")
            if isinstance(asset_context, dict) and isinstance(asset_context.get("asset_frame_strategy"), dict)
            else {}
        )
        hints = asset_strategy.get("retrieval_hints") if isinstance(asset_strategy.get("retrieval_hints"), dict) else {}
        if mode != "template_customize" and hints:
            query_terms = str(hints.get("query_terms") or "").strip()
            if query_terms:
                query_text = " ".join(part for part in [request.user_prompt, f"Uploaded asset intent: {query_terms}"] if part)
            category_filters.extend(str(item) for item in (hints.get("category_filters") or []) if item)
            use_case_filters.extend(str(item) for item in (hints.get("use_case_filters") or []) if item)
            style_filters.extend(str(item) for item in (hints.get("style_filters") or []) if item)
        return CaseRetrievalPlan(
            query_text=query_text,
            category_filters=_dedupe(category_filters),
            use_case_filters=_dedupe(use_case_filters),
            style_filters=_dedupe(style_filters),
            risk_filters=["exclude_protected_ip", "exclude_unlicensed_logo"],
            limit=6,
            diversity_level="medium",
        )

    def _retrieve_candidate_summaries(
        self, retrieval_plan: CaseRetrievalPlan, *, limit: int, poster_layout: frozenset[str],
    ):
        response = self._search_cases(retrieval_plan.model_copy(update={"limit": limit}), poster_layout=poster_layout)
        return response.cases

    def _relaxed_retrieval_plans(
        self,
        retrieval_plan: CaseRetrievalPlan,
        *,
        asset_context: dict[str, Any] | None = None,
    ) -> list[CaseRetrievalPlan]:
        plans: list[CaseRetrievalPlan] = []
        if retrieval_plan.style_filters:
            plans.append(retrieval_plan.model_copy(update={"style_filters": []}))
        asset_strategy = (
            asset_context.get("asset_frame_strategy")
            if isinstance(asset_context, dict) and isinstance(asset_context.get("asset_frame_strategy"), dict)
            else {}
        )
        fallback_query = self._asset_strategy_fallback_query(asset_strategy)
        if fallback_query:
            plans.append(
                retrieval_plan.model_copy(
                    update={
                        "query_text": fallback_query,
                        "style_filters": [],
                    }
                )
            )
            plans.append(
                retrieval_plan.model_copy(
                    update={
                        "query_text": fallback_query,
                        "category_filters": [],
                        "use_case_filters": [],
                        "style_filters": [],
                    }
                )
            )
        plans.append(
            retrieval_plan.model_copy(
                update={
                    "query_text": "",
                    "category_filters": [],
                    "use_case_filters": [],
                    "style_filters": [],
                }
            )
        )
        unique: list[CaseRetrievalPlan] = []
        seen: set[str] = set()
        for plan in plans:
            key = plan.model_dump_json()
            if key in seen:
                continue
            seen.add(key)
            unique.append(plan)
        return unique

    def _asset_strategy_fallback_query(self, asset_strategy: dict[str, Any]) -> str:
        mode = str(asset_strategy.get("mode") or "")
        if mode == "uploaded_frame_primary":
            return "poster commercial layout composition typography premium lighting polish"
        if asset_strategy.get("content_extraction"):
            return "poster menu commercial information hierarchy typography premium product food"
        if mode:
            return "commercial poster product visual premium composition"
        return ""

    def _hydrate_cases(self, summaries):
        cases = []
        for summary in summaries:
            case = get_prompt_case(summary.case_id)
            if case and case.case_id not in {item.case_id for item in cases}:
                cases.append(case)
        return cases

    def _search_cases(self, retrieval_plan: CaseRetrievalPlan, *, poster_layout: frozenset[str] = frozenset()):
        return search_prompt_cases(
            SearchPromptCasesRequest(
                query_text=retrieval_plan.query_text,
                category_filters=retrieval_plan.category_filters,
                style_filters=retrieval_plan.style_filters,
                use_case_filters=retrieval_plan.use_case_filters,
                risk_filters=retrieval_plan.risk_filters,
                limit=retrieval_plan.limit,
                diversity_level=retrieval_plan.diversity_level,
            ),
            poster_layout=poster_layout,
        )


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _json_tool_result(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _compact_progress_event(event: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "scope",
        "stage",
        "stage_label",
        "status",
        "provider",
        "model",
        "fallback_model",
        "timeout_seconds",
        "duration_ms",
        "failure_code",
        "attempt",
        "after_compression_retries",
        "created_at",
        "message",
    }
    compact: dict[str, Any] = {}
    for key in allowed:
        value = event.get(key)
        if value not in (None, "", []):
            compact[key] = value
    models = event.get("models")
    if isinstance(models, list) and models:
        compact["models"] = [str(item) for item in models[:5] if str(item).strip()]
    return compact


def _claude_progress_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    if not events:
        return {}
    last = events[-1]
    # Group fallback notifications describe routing, not model invocations.
    # Count each leaf attempt once, even if its observer event is delivered twice.
    unique_events: dict[tuple, dict[str, Any]] = {}
    for item in events:
        stage = str(item.get("stage") or "")
        if item.get("provider") == "claude-code-model-fallback" and stage.endswith(
            ("_model_fallback", "_model_fallback_after_compression")
        ):
            continue
        key = (stage, item.get("provider"), item.get("model"), item.get("attempt"), item.get("status"), item.get("created_at"))
        unique_events.setdefault(key, item)
    leaf_events = list(unique_events.values())
    completed_events = [
        item for item in leaf_events
        if item.get("status") in {"success", "missing_decision", "error", "failed"}
        and isinstance(item.get("duration_ms"), (int, float))
    ]
    elapsed_ms = _claude_progress_elapsed_ms(events, completed_events)
    finished_stage_count = sum(item.get("status") == "success" for item in leaf_events)
    started_events = [item for item in leaf_events if item.get("status") == "running"]
    retry_count = sum(
        "retry" in str(item.get("stage") or "") or bool(item.get("after_compression_retries"))
        for item in started_events
    )
    fallback_count = sum(item.get("provider") == "claude-code-model-fallback" for item in started_events)
    return {
        "scope": "claude_orchestration",
        "stage": last.get("stage"),
        "stage_label": last.get("stage_label"),
        "status": last.get("status"),
        "provider": last.get("provider"),
        "model": last.get("model"),
        "message": last.get("message") or "Preparing the image prompt.",
        "elapsed_ms": elapsed_ms,
        "last_duration_ms": last.get("duration_ms"),
        "finished_stage_count": finished_stage_count,
        "retry_count": retry_count,
        "fallback_count": fallback_count,
        "events_count": len(events),
        "updated_at": last.get("created_at") or utc_now().isoformat(),
    }


def _claude_progress_elapsed_ms(events: list[dict[str, Any]], completed_events: list[dict[str, Any]]) -> int:
    timestamps: list[datetime] = []
    for item in events:
        raw = str(item.get("created_at") or "").strip()
        if not raw:
            continue
        try:
            timestamps.append(datetime.fromisoformat(raw.replace("Z", "+00:00")))
        except ValueError:
            continue
    if len(timestamps) >= 2:
        return max(0, int((timestamps[-1] - timestamps[0]).total_seconds() * 1000))
    return int(sum(float(item.get("duration_ms") or 0) for item in completed_events))


def _asset_binding_failure(
    request: CreateCreativeRunRequest, asset_context: dict, required_ids: set[str], *, template_locked: bool,
) -> str | None:
    source = request.edit_source_asset_id
    if not source and (
        request.mode_hint == "revision" or _requests_existing_image_edit(request.user_prompt, template_locked=template_locked)
    ):
        return "v2_edit_source_required"

    # Only resolved uploads from this request can be an edit source. Never
    # promote the first available file or switch to a different reference.
    ready = {item["asset_id"] for item in asset_context.get("uploaded_assets", []) if item.get("status") == "ready"}
    if source and source not in ready:
        return "v2_edit_source_unavailable"
    plan = asset_context.get("asset_binding_plan") or {}
    if required_ids - ready or any(item.get("type") == "asset_missing" for item in plan.get("conflicts", [])):
        return "v2_reference_unavailable"
    if required_ids and not (plan.get("provider_input_plan") or {}).get("reference_image_count"):
        return "v2_reference_not_bound"
    return None


def _claude_required_failure_message(orchestrator_decision) -> str | None:
    if not settings.claude_orchestrator_enabled:
        return None
    if orchestrator_decision.provider == "claude-code" and not orchestrator_decision.fallback_reason:
        return None
    status = str(orchestrator_decision.invocation_status or "")
    reason = str(orchestrator_decision.fallback_reason or "")
    if "claude_multimodal_required_unavailable" in reason or "claude_reasoning_not_supported" in reason:
        return (
            "Multimodal orchestration is required for uploaded-image understanding, "
            "but the selected multimodal source is unavailable or rejected the request. "
            "Image generation was stopped instead of using a text-only fallback that cannot inspect uploaded images."
        )
    if status in {"checkpoint_fallback", "fallback"} and (
        reason.startswith("claude_") or reason.startswith("claude_checkpoint")
    ):
        return (
            "The planner did not produce a recoverable checkpointed decision. "
            "Image generation stopped to prevent a deterministic creative fallback."
        )
    return None


def resolve_generation_result(run: CreativeRun, jobs: list[ImageJob]) -> CreativeRun:
    """Derive the parent outcome from its children without advancing any of them."""
    failed = next((job for job in jobs if job.status == "failed"), None)
    if failed is not None:
        # Retryable queue failures must still reach the queue worker's retry policy.
        status, action = "failed", _image_job_failure_action(failed)
    elif any(job.status == "cancelled" for job in jobs):
        status, action = "cancelled", "Image generation was cancelled."
    elif any(job.status in {"queued", "running"} for job in jobs):
        status, action = "generating", "Waiting for the existing image task to finish."
    elif not jobs or any(
        job.status != "completed" or not job.outputs or job.run_id not in {None, run.run_id}
        or any(output.job_id != job.job_id for output in job.outputs) for job in jobs
    ):
        status, action = "failed", "No matching image delivery. Check the original task before starting another."
    elif any(output.review and output.review.analysis_mode == "vision_pending"
             for job in jobs for output in job.outputs):
        status, action = "reviewing", "Waiting for the review of the existing outputs."
    else:
        status, action = "completed", "Review generated outputs and select a favorite or request revisions."
    return run.model_copy(update={
        "status": status, "generation_jobs": jobs, "next_actions": [action],
        "prompt_plan": jobs[0].prompt_plan if jobs else run.prompt_plan, "updated_at": utc_now(),
    })


def _image_job_failure_action(job) -> str:
    error = job.error or {}
    message = str(error.get("message") or "").strip()
    if error.get("error_code") == "provider_not_configured":
        provider = job.provider_id or "selected provider"
        return f"{provider} is not configured: {message or 'missing API key'}. Configure the V2 provider key or switch to another configured V2 image model."
    if error.get("error_code") == "provider_rate_limit":
        return f"Image provider is rate limited: {message or 'please wait and retry'}."
    if message:
        return message
    return "Image provider failed before returning an output."
