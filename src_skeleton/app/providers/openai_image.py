from __future__ import annotations

import asyncio
import base64
from contextvars import ContextVar
import inspect
import json
import math
import re
import threading
import time
from contextlib import ExitStack
from collections import deque
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

import httpx

from app.config import openai_sdk_client_kwargs, settings
from app.schemas import CostEstimate, ImageGenerationRequest, ImageGenerationResult
from app.providers.base import (
    ProviderCapabilities,
    ProviderCapabilityMismatchError,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderRuntimeError,
    current_image_execution,
)
from app.services.asset_planning import reference_image_paths
from app.services.provider_reference import (
    prepare_provider_reference_image,
    prepare_provider_reference_images,
    prepare_square_b64_reference_edit_images,
)
from app.storage import media_store


class _CrossLoopAsyncLock:
    def __init__(self) -> None:
        self._lock = threading.Lock()

    async def __aenter__(self):
        await asyncio.to_thread(self._lock.acquire)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._lock.release()
        return False


class _CrossLoopAsyncSemaphore:
    """A cancellation-safe semaphore shared by asyncio loops in this process."""

    def __init__(self, value: int) -> None:
        self._semaphore = threading.BoundedSemaphore(max(1, int(value)))

    async def __aenter__(self):
        while not self._semaphore.acquire(blocking=False):
            await asyncio.sleep(0.05)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._semaphore.release()
        return False


_OPENAI_IMAGE_MAX_CONCURRENT_REQUESTS = 5
_openai_image_generation_semaphore = _CrossLoopAsyncSemaphore(
    _OPENAI_IMAGE_MAX_CONCURRENT_REQUESTS
)
_GATEWAY_MANAGED_FAILOVER_MINIMUM_TIMEOUT_SECONDS = 660.0
_TRANSPORT_RETRY_SCHEMA_VERSION = "v3_provider_transport_retry_v1"
_OPENAI_DIRECT_TRANSPORT_MAX_ATTEMPTS = 3


class _ImageEditCapabilityCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, tuple[str, float, str | None]] = {}

    def state(self, key: str) -> tuple[str, str | None]:
        now = time.monotonic()
        ttl = max(60.0, float(settings.openai_image_input_fidelity_cache_ttl_seconds))
        with self._lock:
            state, checked_at, reason = self._states.get(key, ("unknown", 0.0, None))
            if state == "unsupported" and now - checked_at >= ttl:
                self._states.pop(key, None)
                return "unknown", None
            return state, reason

    def note(self, key: str, state: str, reason: str | None = None) -> None:
        with self._lock:
            self._states[key] = (state, time.monotonic(), reason)

    def reset(self) -> None:
        with self._lock:
            self._states.clear()


_image_edit_capability_cache = _ImageEditCapabilityCache()


class _OpenAIImageRateLimiter:
    def __init__(self) -> None:
        self._lock = _CrossLoopAsyncLock()
        self._request_times: deque[float] = deque()
        self._output_times: deque[float] = deque()
        self._cooldown_until = 0.0
        self._cooldown_reason = ""
        self._edit_cooldown_until = 0.0
        self._edit_cooldown_reason = ""

    async def acquire(
        self,
        *,
        output_units: int,
        model: str,
        trace_id: str | None = None,
        operation: str = "generate",
    ) -> dict:
        output_units = max(1, int(output_units))
        timeout = max(0.0, float(settings.openai_image_local_queue_timeout_seconds))
        deadline = time.monotonic() + timeout if timeout else None
        total_wait = 0.0
        while True:
            async with self._lock:
                now = time.monotonic()
                self._prune(now)
                wait_seconds, reason = self._wait_seconds(now, output_units, operation=operation)
                if wait_seconds <= 0:
                    self._request_times.append(now)
                    for _ in range(output_units):
                        self._output_times.append(now)
                    return {
                        "local_wait_seconds": round(total_wait, 3),
                        "local_requests_per_minute": self._request_limit(),
                        "local_outputs_per_minute": self._output_limit(output_units),
                    }
            if deadline is not None and time.monotonic() + wait_seconds > deadline:
                raise ProviderRateLimitError(
                    "OpenAI image local rate guard is cooling down.",
                    provider="openai_gpt_image",
                    detail={
                        "rate_limit_scope": reason,
                        "model": model,
                        "trace_id": trace_id,
                        "retry_after_seconds": math.ceil(wait_seconds),
                        "local_queue_timeout_seconds": timeout,
                        "cooldown_reason": self._cooldown_reason,
                        "image_edit_cooldown_reason": self._edit_cooldown_reason,
                    },
                )
            sleep_for = min(max(wait_seconds, 0.1), 15.0)
            total_wait += sleep_for
            await asyncio.sleep(sleep_for)

    def note_upstream_image_quota_limit(self, *, retry_after_seconds: float | None, reason: str) -> int:
        fallback_cooldown = max(1.0, float(settings.openai_image_upstream_cooldown_seconds))
        requested = retry_after_seconds if retry_after_seconds and retry_after_seconds > 0 else fallback_cooldown
        cooldown = min(max(requested, fallback_cooldown), max(1.0, float(settings.openai_image_max_retry_after_seconds)))
        now = time.monotonic()
        self._cooldown_until = max(self._cooldown_until, now + cooldown)
        self._cooldown_reason = reason[:500]
        return math.ceil(cooldown)

    def note_transient_image_edit_failure(self, *, retry_after_seconds: float | None, reason: str) -> int:
        configured = max(0.0, float(settings.openai_image_edit_transient_cooldown_seconds))
        requested = retry_after_seconds if retry_after_seconds and retry_after_seconds > 0 else configured
        cooldown = min(max(0.0, requested), max(0.0, float(settings.openai_image_max_retry_after_seconds)))
        now = time.monotonic()
        self._edit_cooldown_until = max(self._edit_cooldown_until, now + cooldown)
        self._edit_cooldown_reason = reason[:500]
        return math.ceil(cooldown)

    def note_image_edit_success(self) -> None:
        self._edit_cooldown_until = 0.0
        self._edit_cooldown_reason = ""

    def reset(self) -> None:
        self._request_times.clear()
        self._output_times.clear()
        self._cooldown_until = 0.0
        self._cooldown_reason = ""
        self._edit_cooldown_until = 0.0
        self._edit_cooldown_reason = ""

    def _wait_seconds(self, now: float, output_units: int, *, operation: str) -> tuple[float, str]:
        wait_seconds = 0.0
        reason = "local_openai_image_rate_limit"
        if self._cooldown_until > now:
            wait_seconds = max(wait_seconds, self._cooldown_until - now)
            reason = "upstream_openai_image_rate_limit_cooldown"
        if operation == "image_edit" and self._edit_cooldown_until > now:
            wait_seconds = max(wait_seconds, self._edit_cooldown_until - now)
            reason = "upstream_openai_image_edit_transient_cooldown"
        request_limit = self._request_limit()
        if len(self._request_times) >= request_limit:
            wait_seconds = max(wait_seconds, 60.0 - (now - self._request_times[0]))
            reason = "local_openai_image_requests_per_minute"
        output_limit = self._output_limit(output_units)
        if len(self._output_times) + output_units > output_limit:
            wait_seconds = max(wait_seconds, 60.0 - (now - self._output_times[0]))
            reason = "local_openai_image_outputs_per_minute"
        return max(0.0, wait_seconds), reason

    def _prune(self, now: float) -> None:
        threshold = now - 60.0
        while self._request_times and self._request_times[0] <= threshold:
            self._request_times.popleft()
        while self._output_times and self._output_times[0] <= threshold:
            self._output_times.popleft()

    def _request_limit(self) -> int:
        return max(1, int(settings.openai_image_local_max_requests_per_minute))

    def _output_limit(self, output_units: int) -> int:
        return max(output_units, int(settings.openai_image_local_max_outputs_per_minute))


_openai_image_rate_limiter = _OpenAIImageRateLimiter()


class OpenAIGPTImageProvider:
    name = "openai_gpt_image"
    transport_retry_owner = "openai_image_provider"
    _STANDARD_TRANSPORT_PROFILE = "openai_standard"
    _GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE = "generation_only_square_b64"
    _SQUARE_B64_REFERENCE_EDIT_TRANSPORT_PROFILE = "square_b64_reference_edit"
    _OFFICIAL_MAX_REFERENCE_IMAGES = 16

    def __init__(self, model: str | None = None):
        self.model = model
        self._transport_attempt_context: ContextVar[dict[str, object] | None] = ContextVar(
            f"openai_transport_attempt_state_{id(self)}",
            default=None,
        )
        self._transport_attempt_history_fallback: list[dict[str, object]] = []
        self._transport_max_attempts_fallback = _OPENAI_DIRECT_TRANSPORT_MAX_ATTEMPTS

    @property
    def _transport_attempt_history(self) -> list[dict[str, object]]:
        state = self._transport_attempt_context.get()
        if isinstance(state, dict):
            return state.setdefault("history", [])
        return self._transport_attempt_history_fallback

    @_transport_attempt_history.setter
    def _transport_attempt_history(self, value: list[dict[str, object]]) -> None:
        state = self._transport_attempt_context.get()
        if isinstance(state, dict):
            state["history"] = value
        else:
            self._transport_attempt_history_fallback = value

    @property
    def _transport_max_attempts(self) -> int:
        state = self._transport_attempt_context.get()
        if isinstance(state, dict):
            return int(state.get("max_attempts") or _OPENAI_DIRECT_TRANSPORT_MAX_ATTEMPTS)
        return self._transport_max_attempts_fallback

    @_transport_max_attempts.setter
    def _transport_max_attempts(self, value: int) -> None:
        state = self._transport_attempt_context.get()
        if isinstance(state, dict):
            state["max_attempts"] = int(value)
        else:
            self._transport_max_attempts_fallback = int(value)

    def _image_attempt_limit(self) -> int:
        if current_image_execution() or self._uses_gateway_managed_failover():
            return 1
        return _OPENAI_DIRECT_TRANSPORT_MAX_ATTEMPTS

    def _image_post_kwargs(self, plan, *, image_edit: bool = False):
        kwargs = self._image_kwargs(plan, image_edit=image_edit)
        if key := current_image_execution():
            kwargs["extra_headers"] = {"X-Client-Request-Id": key}
        return kwargs

    def _begin_transport_attempt_tracking(self) -> None:
        self._transport_attempt_context.set(
            {
                "history": [],
                "max_attempts": self._image_attempt_limit(),
            }
        )

    async def capabilities(self) -> ProviderCapabilities:
        configured = bool(settings.openai_api_key)
        square_b64_transport = self._uses_square_b64_transport()
        image_edit_generation_only_square = self._uses_generation_only_square_b64_transport(image_edit=True)
        image_edit_square_b64_transport = self._uses_square_b64_transport(image_edit=True)
        reference_capacity = self.reference_image_capacity()
        official_sizes = [
            "auto",
            "1024x1024",
            "1024x1536",
            "1536x1024",
            "2048x2048",
            "2048x1152",
            "3840x2160",
            "2160x3840",
            "custom_dimensions",
        ]
        official_custom_size = {
            "min_width": 16,
            "min_height": 16,
            "max_width": 3840,
            "max_height": 3840,
            "edge_multiple": 16,
            "min_pixels": 655360,
            "max_pixels": 8294400,
            "max_aspect_ratio": 3,
        }
        if self._model().lower() != "gpt-image-2":
            official_sizes = ["auto", "1024x1024", "1024x1536", "1536x1024"]
            official_custom_size = None
        return ProviderCapabilities(
            provider=self.name,
            configured=configured,
            models=[self._model()],
            operations=["generate"] if image_edit_generation_only_square else ["generate", "edit", "image_reference", "image_edit"],
            advanced_asset_roles=[] if image_edit_generation_only_square else [
                "style_reference",
                "subject_reference",
                "logo_overlay",
                "portrait_identity",
                "background_reference",
                "composition_reference",
            ],
            model_capabilities=[
                {
                    "id": self._model(),
                    "capabilities": ["text_to_image"] if image_edit_generation_only_square else ["text_to_image", "image_reference", "image_edit"],
                    "advanced_asset_roles": [] if image_edit_generation_only_square else [
                        "style_reference",
                        "subject_reference",
                        "logo_overlay",
                        "portrait_identity",
                        "background_reference",
                        "composition_reference",
                    ],
                }
            ],
            limits={
                "max_batch": 10,
                "max_reference_images": reference_capacity,
                "reference_capacity_source": self.reference_image_capacity_source(),
                "formats": ["png"] if square_b64_transport else ["png", "jpeg", "webp"],
                "sizes": ["1024x1024"] if square_b64_transport else official_sizes,
                "custom_size": official_custom_size,
                "qualities": [] if square_b64_transport else ["auto", "low", "medium", "high"],
                "transport_profile": self._transport_profile(),
                "image_edit_transport_profile": self._transport_profile(image_edit=True),
                "image_edit_formats": ["png"] if image_edit_square_b64_transport else ["png", "jpeg", "webp"],
                "image_edit_sizes": (
                    ["1024x1024"]
                    if image_edit_square_b64_transport
                    else official_sizes
                ),
                "backgrounds": ["auto", "opaque", "transparent"],
                "moderation": ["auto", "low"],
                "output_compression": {"min": 0, "max": 100, "formats": ["jpeg", "webp"]},
                "input_fidelity": {
                    "values": ["high", "low"],
                    "gpt_image_2": "native_high_without_request_field",
                },
                "local_max_requests_per_minute": settings.openai_image_local_max_requests_per_minute,
                "local_max_outputs_per_minute": settings.openai_image_local_max_outputs_per_minute,
                "local_queue_timeout_seconds": settings.openai_image_local_queue_timeout_seconds,
                "upstream_cooldown_seconds": settings.openai_image_upstream_cooldown_seconds,
                "request_timeout_seconds": settings.openai_image_request_timeout_seconds,
                "image_edit_request_timeout_seconds": settings.openai_image_edit_request_timeout_seconds,
                "high_resolution_timeout_seconds": settings.openai_image_high_resolution_timeout_seconds,
                # The raw per-operation values above remain useful for ordinary
                # OpenAI-compatible deployments.  Expose the effective values
                # separately so an operator can see when a gateway-owned
                # failover budget overrides them for the actual SDK client.
                **self._runtime_transport_summary(image_edit=False),
                "effective_image_edit_client_timeout_seconds": self._client_timeout_seconds(image_edit=True),
                "image_edit_transient_cooldown_seconds": settings.openai_image_edit_transient_cooldown_seconds,
            },
            reason=None if configured else "OPENAI_API_KEY is not configured.",
        )

    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResult:
        if not settings.openai_api_key:
            raise ProviderNotConfiguredError("OPENAI_API_KEY is not configured.", provider=self.name)
        try:
            from openai import AsyncOpenAI
        except ModuleNotFoundError as exc:
            raise ProviderNotConfiguredError("The openai package is not installed.", provider=self.name) from exc

        plan = request.prompt_plan
        prompt = self._render_prompt(plan)
        output_count = plan.count
        outputs = []
        asset_plan = request.asset_plan or (plan.variables.get("asset_plan") if getattr(plan, "variables", None) else None)
        reference_capacity = self.reference_image_capacity()
        # The standard GPT Image 2 edit contract accepts up to sixteen input
        # images.  Read one extra standard-route item so an over-capacity
        # request fails closed instead of being silently truncated.  Legacy
        # constrained transports keep their larger extraction window so the
        # capability error reports the full caller-owned reference set.
        reference_limit = max(1, reference_capacity)
        if self._transport_profile(image_edit=True) == self._STANDARD_TRANSPORT_PROFILE:
            reference_limit += 1
        else:
            reference_limit = max(reference_limit, int(getattr(settings, "max_asset_upload_count", 6) or 6))
        reference_paths = reference_image_paths(asset_plan, max_images=reference_limit)
        repair_canvas = self._identity_repair_canvas_path(plan)
        if repair_canvas is not None:
            reference_paths = [repair_canvas, *reference_paths]
        repair_mask = self._identity_repair_mask_path(plan)
        self._assert_reference_transport_supported(len(reference_paths))
        timeout_seconds = self._client_timeout_seconds(image_edit=bool(reference_paths), plan=plan)
        transport_client = self._gateway_managed_transport_client(timeout_seconds=timeout_seconds)
        client = AsyncOpenAI(
            **openai_sdk_client_kwargs(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                timeout=timeout_seconds,
                max_retries=self._sdk_max_retries(),
                http_client=transport_client,
            )
        )
        # Keep retry diagnostics local to this async request so concurrent
        # users cannot overwrite one another's transport audit.
        self._begin_transport_attempt_tracking()
        try:
            async with _openai_image_generation_semaphore:
                for index in range(output_count):
                    if reference_paths:
                        outputs.extend(
                            await self._generate_one_with_references(
                                client,
                                prompt,
                                plan,
                                reference_paths,
                                index=index,
                                mask_path=repair_mask,
                            )
                        )
                    else:
                        outputs.extend(await self._generate_one(client, prompt, plan, index=index))
                    if len(outputs) >= output_count:
                        break
        finally:
            await self._close_async_client(client, transport_client=transport_client)
        outputs = outputs[:output_count]
        return ImageGenerationResult(
            provider=self.name,
            model=self._model(),
            outputs=outputs,
            raw_response_summary={
                "output_count": len(outputs),
                "requests": output_count,
                "gateway_managed_failover": self._uses_gateway_managed_failover(),
                "sdk_max_retries": self._sdk_max_retries(),
                "client_timeout_seconds": self._client_timeout_seconds(image_edit=bool(reference_paths), plan=plan),
                "transport_retry": self._transport_retry_summary(),
            },
        )

    async def _generate_one(self, client, prompt: str, plan, *, index: int) -> list[dict]:
        max_attempts = self._image_attempt_limit()
        self._transport_max_attempts = max(self._transport_max_attempts, max_attempts)
        operation_timeout = self._client_timeout_seconds(image_edit=False, plan=plan)
        operation_deadline = time.monotonic() + operation_timeout
        last_error: Exception | None = None
        success_attempt = 0
        success_started_at = time.monotonic()
        success_request_started = False
        for attempt in range(1, max_attempts + 1):
            attempt_started_at = time.monotonic()
            request_started = False
            rate_guard = None
            try:
                remaining_timeout = operation_deadline - time.monotonic()
                if remaining_timeout <= 0:
                    raise TimeoutError(f"OpenAI image generation operation exceeded {operation_timeout:.1f}s")
                rate_guard = await _openai_image_rate_limiter.acquire(
                    output_units=1,
                    model=self._model(),
                    operation="generate",
                )
                remaining_timeout = operation_deadline - time.monotonic()
                if remaining_timeout <= 0:
                    raise TimeoutError(f"OpenAI image generation operation exceeded {operation_timeout:.1f}s")
                kwargs = self._image_post_kwargs(plan)
                request_started = True
                response = await self._call_with_timeout(
                    client.images.generate(
                        model=self._model(),
                        prompt=prompt,
                        n=1,
                        **kwargs,
                    ),
                    image_edit=False,
                    plan=plan,
                    timeout_seconds=max(0.1, remaining_timeout),
                )
                success_attempt = attempt
                success_started_at = attempt_started_at
                success_request_started = request_started
                break
            except ProviderRateLimitError:
                raise
            except Exception as exc:
                last_error = exc
                if self._is_image_quota_limit_error(exc):
                    retry_after = self._retry_after_seconds_from_exception(exc)
                    cooldown = _openai_image_rate_limiter.note_upstream_image_quota_limit(
                        retry_after_seconds=retry_after,
                        reason=str(exc),
                    )
                    raise ProviderRateLimitError(
                        "OpenAI image quota is rate limited; local cooldown is active.",
                        provider=self.name,
                        detail={
                            "error_type": type(exc).__name__,
                            "message": str(exc),
                            "request_index": index,
                            "attempts": attempt,
                            "retryable": True,
                            "rate_limit_scope": "openai_image_input_images_per_minute",
                            "retry_after_seconds": cooldown,
                            "upstream_retry_after_seconds": retry_after,
                            "local_rate_guard": rate_guard,
                            **self._transport_terminal_fields(
                                self._record_transport_attempt(
                                    exc=exc,
                                    image_edit=False,
                                    output_index=index,
                                    attempt=attempt,
                                    attempt_started_at=attempt_started_at,
                                    request_started=request_started,
                                    retryable=False,
                                    terminal=True,
                                )
                            ),
                        },
                    ) from exc
                operation_timeout_exhausted = (
                    isinstance(exc, (asyncio.TimeoutError, TimeoutError))
                    and time.monotonic() >= operation_deadline
                )
                retryable = self._is_retryable_error(exc) and not operation_timeout_exhausted
                terminal = attempt >= max_attempts or not retryable or operation_timeout_exhausted
                outcome = self._record_transport_attempt(
                    exc=exc,
                    image_edit=False,
                    output_index=index,
                    attempt=attempt,
                    attempt_started_at=attempt_started_at,
                    request_started=request_started,
                    retryable=retryable,
                    terminal=terminal,
                    operation_timeout_exhausted=operation_timeout_exhausted,
                )
                if terminal:
                    error_cls = ProviderRateLimitError if self._is_concurrency_limit_error(exc) else ProviderRuntimeError
                    raise error_cls(
                        "OpenAI image generation failed.",
                        provider=self.name,
                        detail={
                            "error_type": type(exc).__name__,
                            "message": str(exc),
                            "request_index": index,
                            "attempts": attempt,
                            "retryable": retryable,
                            "operation_timeout_exhausted": operation_timeout_exhausted,
                            "operation_timeout_seconds": operation_timeout,
                            "runtime_transport": self._runtime_transport_summary(image_edit=False, plan=plan),
                            "upstream_concurrency_limited": self._is_concurrency_limit_error(exc),
                            "upstream_image_quota_limited": self._is_image_quota_limit_error(exc),
                            **self._transport_terminal_fields(outcome),
                            **self._upstream_error_evidence(exc),
                        },
                    ) from exc
                await asyncio.sleep(self._retry_delay_seconds(exc, attempt))
        else:
            raise ProviderRuntimeError(
                "OpenAI image generation failed.",
                provider=self.name,
                detail={"error_type": type(last_error).__name__, "message": str(last_error), "request_index": index},
            )
        try:
            outputs = self._outputs_from_response(response, plan, request_index=index)
        except ProviderRuntimeError as exc:
            outcome = self._record_transport_attempt(
                exc=exc,
                image_edit=False,
                output_index=index,
                attempt=success_attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=True,
            )
            detail = dict(getattr(exc, "detail", {}) or {})
            detail.update(self._transport_terminal_fields(outcome))
            raise ProviderRuntimeError(str(exc), provider=self.name, detail=detail) from exc
        if not outputs:
            self._record_transport_attempt(
                exc=None,
                image_edit=False,
                output_index=index,
                attempt=success_attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=True,
                failure_code="empty_provider_output",
                request_state="terminal_failed",
            )
        else:
            self._record_transport_attempt(
                exc=None,
                image_edit=False,
                output_index=index,
                attempt=success_attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=False,
                status="succeeded",
            )
        return outputs

    async def _generate_one_with_references(
        self,
        client,
        prompt: str,
        plan,
        reference_paths: list,
        *,
        index: int,
        mask_path=None,
    ) -> list[dict]:
        max_attempts = self._image_attempt_limit()
        self._transport_max_attempts = max(self._transport_max_attempts, max_attempts)
        fidelity_compatibility_replay_used = False
        last_error: Exception | None = None
        transient_retry_count = 0
        requested_fidelity = self._requested_input_fidelity(plan)
        fidelity_required = self._input_fidelity_is_required(plan)
        capability_key = self._input_fidelity_capability_key()
        support_state, cached_reason = _image_edit_capability_cache.state(capability_key)
        reference_paths = self._provider_reference_paths(reference_paths, image_edit=True)
        native_high_fidelity = self._uses_native_high_fidelity(image_edit=True)
        transport_fidelity = (
            requested_fidelity
            if not native_high_fidelity
            and support_state != "unsupported"
            and self._supports_input_fidelity(image_edit=True)
            else None
        )
        applied_fidelity = "native_high" if native_high_fidelity else transport_fidelity
        fidelity_fallback_reason = cached_reason if transport_fidelity is None and requested_fidelity and not native_high_fidelity else None
        if fidelity_required and not native_high_fidelity and (
            support_state == "unsupported" or not self._supports_input_fidelity(image_edit=True)
        ):
            raise ProviderCapabilityMismatchError(
                "This request requires native high-fidelity reference conditioning, but the configured image transport cannot provide it.",
                provider=self.name,
                detail={
                    "transport_profile": self._transport_profile(image_edit=True),
                    "input_fidelity_requested": requested_fidelity,
                    "input_fidelity_required": True,
                    "input_fidelity_support_state": support_state,
                },
            )
        if requested_fidelity and not native_high_fidelity and not self._supports_input_fidelity(image_edit=True):
            fidelity_fallback_reason = (
                f"Configured OpenAI image transport profile {self._transport_profile(image_edit=True)} does not accept input_fidelity."
            )
        operation_timeout = self._client_timeout_seconds(image_edit=True, plan=plan)
        operation_deadline = time.monotonic() + operation_timeout
        # ``max_attempts`` can grow by exactly one for the optional
        # input-fidelity capability negotiation below.  A ``while`` loop keeps
        # that one replay observable; ``range`` would snapshot the old bound.
        attempt = 0
        success_started_at = time.monotonic()
        success_request_started = False
        while attempt < max_attempts:
            attempt += 1
            attempt_started_at = time.monotonic()
            rate_guard = None
            request_started = False
            try:
                remaining_timeout = operation_deadline - time.monotonic()
                if remaining_timeout <= 0:
                    raise TimeoutError(f"OpenAI image edit operation exceeded {operation_timeout:.1f}s")
                # OpenAI image rate limits count input images separately for
                # reference/edit requests. Use the existing local guard with at
                # least the number of input images as the consumed unit.
                rate_guard = await _openai_image_rate_limiter.acquire(
                    output_units=max(1, len(reference_paths)),
                    model=self._model(),
                    operation="image_edit",
                )
                remaining_timeout = operation_deadline - time.monotonic()
                if remaining_timeout <= 0:
                    raise TimeoutError(f"OpenAI image edit operation exceeded {operation_timeout:.1f}s")
                with ExitStack() as stack:
                    image_files = [stack.enter_context(path.open("rb")) for path in reference_paths]
                    image_payload = self._image_edit_payload(image_files)
                    kwargs = self._image_post_kwargs(plan, image_edit=True)
                    if transport_fidelity:
                        kwargs["input_fidelity"] = transport_fidelity
                    if mask_path is not None:
                        kwargs["mask"] = stack.enter_context(mask_path.open("rb"))
                    request_started = True
                    response = await self._call_with_timeout(
                        client.images.edit(
                            model=self._model(),
                            image=image_payload,
                            prompt=prompt,
                            n=1,
                            **kwargs,
                        ),
                        image_edit=True,
                        plan=plan,
                        timeout_seconds=max(0.1, remaining_timeout),
                    )
                _openai_image_rate_limiter.note_image_edit_success()
                success_started_at = attempt_started_at
                success_request_started = request_started
                break
            except ProviderRateLimitError:
                raise
            except Exception as exc:
                last_error = exc
                # A claimed request may not negotiate by sending a different body.
                if (transport_fidelity and not current_image_execution()
                        and self._is_input_fidelity_unsupported_error(exc)):
                    fidelity_fallback_reason = str(exc)[:240]
                    _image_edit_capability_cache.note(
                        capability_key,
                        "unsupported",
                        fidelity_fallback_reason,
                    )
                    if fidelity_required:
                        raise ProviderCapabilityMismatchError(
                            "The image transport rejected required high-fidelity reference conditioning.",
                            provider=self.name,
                            detail={
                                "input_fidelity_requested": requested_fidelity,
                                "input_fidelity_required": True,
                                "transport_profile": self._transport_profile(image_edit=True),
                                "message": fidelity_fallback_reason,
                            },
                        ) from exc
                    # Gateway-managed routing owns resilience retry and must
                    # remain one incoming request for transport failures.
                    # This is different: the gateway has explicitly accepted
                    # the request and rejected only an optional SDK parameter.
                    # Permit one recorded capability-negotiation replay
                    # without ``input_fidelity`` so compatible transports do
                    # not turn an optional enhancement into a hard failure.
                    # It never opens generic 4xx/5xx/network retries.
                    if self._uses_gateway_managed_failover() and not fidelity_compatibility_replay_used:
                        max_attempts += 1
                        self._transport_max_attempts = max(self._transport_max_attempts, max_attempts)
                        fidelity_compatibility_replay_used = True
                    transport_fidelity = None
                    applied_fidelity = None
                    self._record_transport_attempt(
                        exc=exc,
                        image_edit=True,
                        output_index=index,
                        attempt=attempt,
                        attempt_started_at=attempt_started_at,
                        request_started=request_started,
                        retryable=True,
                        terminal=False,
                        failure_code="input_fidelity_unsupported",
                        request_state="terminal_failed",
                    )
                    continue
                if self._is_image_quota_limit_error(exc):
                    retry_after = self._retry_after_seconds_from_exception(exc)
                    cooldown = _openai_image_rate_limiter.note_upstream_image_quota_limit(
                        retry_after_seconds=retry_after,
                        reason=str(exc),
                    )
                    raise ProviderRateLimitError(
                        "OpenAI image quota is rate limited; local cooldown is active.",
                        provider=self.name,
                        detail={
                            "error_type": type(exc).__name__,
                            "message": str(exc),
                            "request_index": index,
                            "attempts": attempt,
                            "retryable": True,
                            "rate_limit_scope": "openai_image_input_images_per_minute",
                            "retry_after_seconds": cooldown,
                            "upstream_retry_after_seconds": retry_after,
                            "local_rate_guard": rate_guard,
                            "reference_image_count": len(reference_paths),
                            **self._transport_terminal_fields(
                                self._record_transport_attempt(
                                    exc=exc,
                                    image_edit=True,
                                    output_index=index,
                                    attempt=attempt,
                                    attempt_started_at=attempt_started_at,
                                    request_started=request_started,
                                    retryable=False,
                                    terminal=True,
                                )
                            ),
                        },
                    ) from exc
                transient_image_edit = self._is_transient_image_edit_error(exc)
                operation_timeout_exhausted = isinstance(exc, (asyncio.TimeoutError, TimeoutError)) and time.monotonic() >= operation_deadline
                retryable = (self._is_retryable_error(exc) or transient_image_edit) and not operation_timeout_exhausted
                terminal = attempt >= max_attempts or not retryable or operation_timeout_exhausted
                outcome = self._record_transport_attempt(
                    exc=exc,
                    image_edit=True,
                    output_index=index,
                    attempt=attempt,
                    attempt_started_at=attempt_started_at,
                    request_started=request_started,
                    retryable=retryable,
                    terminal=terminal,
                    operation_timeout_exhausted=operation_timeout_exhausted,
                )
                if terminal:
                    error_cls = ProviderRateLimitError if self._is_concurrency_limit_error(exc) else ProviderRuntimeError
                    raise error_cls(
                        "OpenAI image reference generation failed.",
                        provider=self.name,
                        detail={
                            "error_type": type(exc).__name__,
                            "message": str(exc),
                            "request_index": index,
                            "attempts": attempt,
                            "retryable": retryable,
                            "transient_image_edit_failure": transient_image_edit,
                            "operation_timeout_exhausted": operation_timeout_exhausted,
                            "operation_timeout_seconds": operation_timeout,
                            "runtime_transport": self._runtime_transport_summary(image_edit=True, plan=plan),
                            "reference_image_count": len(reference_paths),
                            "upstream_concurrency_limited": self._is_concurrency_limit_error(exc),
                            "upstream_image_quota_limited": self._is_image_quota_limit_error(exc),
                            "status_code": self._status_code_from_exception(exc),
                            "gateway_base_url": self._is_openai_compatible_gateway(),
                            **self._transport_terminal_fields(outcome),
                            **self._upstream_error_evidence(exc),
                        },
                    ) from exc
                if transient_image_edit:
                    transient_retry_count += 1
                    retry_after = self._retry_after_seconds_from_exception(exc)
                    _openai_image_rate_limiter.note_transient_image_edit_failure(
                        retry_after_seconds=retry_after,
                        reason=str(exc),
                    )
                    continue
                await asyncio.sleep(self._retry_delay_seconds(exc, attempt))
        else:
            raise ProviderRuntimeError(
                "OpenAI image reference generation failed.",
                provider=self.name,
                detail={"error_type": type(last_error).__name__, "message": str(last_error), "request_index": index},
            )
        if native_high_fidelity:
            support_state = "native_high"
            applied_fidelity = "native_high"
            fidelity_fallback_reason = None
        elif transport_fidelity:
            _image_edit_capability_cache.note(capability_key, "supported")
            support_state = "supported"
        else:
            support_state, cached_reason = _image_edit_capability_cache.state(capability_key)
            fidelity_fallback_reason = fidelity_fallback_reason or cached_reason
        try:
            outputs = self._outputs_from_response(response, plan, request_index=index)
        except ProviderRuntimeError as exc:
            outcome = self._record_transport_attempt(
                exc=exc,
                image_edit=True,
                output_index=index,
                attempt=attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=True,
            )
            detail = dict(getattr(exc, "detail", {}) or {})
            detail.update(self._transport_terminal_fields(outcome))
            raise ProviderRuntimeError(str(exc), provider=self.name, detail=detail) from exc
        if not outputs:
            self._record_transport_attempt(
                exc=None,
                image_edit=True,
                output_index=index,
                attempt=attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=True,
                failure_code="empty_provider_output",
                request_state="terminal_failed",
            )
        else:
            self._record_transport_attempt(
                exc=None,
                image_edit=True,
                output_index=index,
                attempt=attempt,
                attempt_started_at=success_started_at,
                request_started=success_request_started,
                retryable=False,
                terminal=False,
                status="succeeded",
            )
        for output in outputs:
            output["reference_image_count"] = len(reference_paths)
            output["api_operation"] = "images.edit"
            output["image_edit_transient_retries"] = transient_retry_count
            output["input_fidelity_requested"] = requested_fidelity
            output["input_fidelity_required"] = fidelity_required
            output["input_fidelity_applied"] = applied_fidelity
            output["input_fidelity_support_state"] = support_state
            output["input_fidelity_fallback_reason"] = fidelity_fallback_reason
            output["identity_local_repair"] = mask_path is not None
        return outputs

    def _transport_retry_summary(self) -> dict[str, object]:
        attempts = [dict(item) for item in self._transport_attempt_history]
        fresh_requests = sum(
            1 for item in attempts if item.get("fresh_upstream_request") is True
        )
        return {
            "schema_version": _TRANSPORT_RETRY_SCHEMA_VERSION,
            "owner": self.transport_retry_owner,
            "max_attempts": max(1, int(self._transport_max_attempts)),
            "fresh_upstream_requests": fresh_requests,
            "attempts": attempts,
        }

    def _record_transport_attempt(
        self,
        *,
        exc: Exception | None,
        image_edit: bool,
        output_index: int,
        attempt: int,
        attempt_started_at: float,
        request_started: bool,
        retryable: bool,
        terminal: bool,
        operation_timeout_exhausted: bool = False,
        status: str = "failed",
        failure_code: str | None = None,
        request_state: str | None = None,
    ) -> dict[str, object]:
        outcome = self._transport_attempt_outcome(
            exc=exc,
            image_edit=image_edit,
            output_index=output_index,
            attempt=attempt,
            attempt_started_at=attempt_started_at,
            request_started=request_started,
            retryable=retryable,
            terminal=terminal,
            operation_timeout_exhausted=operation_timeout_exhausted,
            status=status,
            failure_code=failure_code,
            request_state=request_state,
        )
        self._transport_attempt_history.append(outcome)
        return outcome

    def _transport_attempt_outcome(
        self,
        *,
        exc: Exception | None,
        image_edit: bool,
        output_index: int,
        attempt: int,
        attempt_started_at: float,
        request_started: bool,
        retryable: bool,
        terminal: bool,
        operation_timeout_exhausted: bool,
        status: str,
        failure_code: str | None,
        request_state: str | None,
    ) -> dict[str, object]:
        elapsed_ms = max(0.0, round((time.monotonic() - attempt_started_at) * 1000, 3))
        if status == "succeeded":
            request_state = "pixels_received"
            retryability = "never"
            failure_code = None
            status_code = None
            retry_after = None
        else:
            request_state = request_state or self._transport_request_state(
                exc,
                request_started=request_started,
            )
            status_code = self._status_code_from_exception(exc) if exc is not None else None
            retry_after = self._retry_after_seconds_from_exception(exc) if exc is not None else None
            if retry_after is not None:
                retry_after = min(
                    max(0.0, float(retry_after)),
                    max(0.0, float(settings.openai_image_max_retry_after_seconds)),
                )
            if request_state == "not_started":
                retryability = "never"
            elif request_state == "accepted_unknown":
                retryability = (
                    "status_required"
                    if operation_timeout_exhausted or terminal
                    else "immediate_transient"
                    if retryable
                    else "status_required"
                )
            elif retryable:
                retryability = "exhausted" if terminal else "immediate_transient"
            else:
                retryability = "never"
            if not failure_code and exc is not None:
                evidence = self._upstream_error_evidence(exc)
                failure_code = str(evidence.get("upstream_code") or "").strip() or None
            if not failure_code:
                if operation_timeout_exhausted or isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
                    failure_code = "provider_timeout"
                elif request_state == "accepted_unknown":
                    failure_code = "provider_transport_ambiguous"
                elif retryable:
                    failure_code = "provider_transient"
                else:
                    failure_code = "provider_terminal_failure"
        return {
            "schema_version": _TRANSPORT_RETRY_SCHEMA_VERSION,
            "phase": "image_edit" if image_edit else "image_generation",
            "output_index": max(0, int(output_index)),
            "attempt": max(0, int(attempt)),
            "status": status,
            "request_state": request_state,
            "retryability": retryability,
            "failure_code": failure_code,
            "status_code": status_code,
            "retry_after_seconds": retry_after,
            "elapsed_ms": elapsed_ms,
            "fresh_upstream_request": bool(request_started),
            "explicit_failure": request_state == "terminal_failed",
            "acceptance_unknown": request_state == "accepted_unknown",
        }

    @staticmethod
    def _transport_request_state(
        exc: Exception | None,
        *,
        request_started: bool,
    ) -> str:
        if not request_started:
            return "not_started"
        if exc is not None and isinstance(
            exc,
            (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException, httpx.TransportError),
        ):
            return "accepted_unknown"
        return "terminal_failed"

    def _transport_terminal_fields(self, outcome: dict[str, object]) -> dict[str, object]:
        return {
            "transport_retry_owner": self.transport_retry_owner,
            "transport_retry_terminal": True,
            "transport_retry_exhausted": True,
            "transport_outcome": dict(outcome),
            "transport_attempts": [dict(item) for item in self._transport_attempt_history],
            "fresh_upstream_requests": sum(
                1
                for item in self._transport_attempt_history
                if item.get("fresh_upstream_request") is True
            ),
        }

    def _requested_input_fidelity(self, plan) -> str | None:
        variables = getattr(plan, "variables", None)
        value = variables.get("input_fidelity") if isinstance(variables, dict) else None
        normalized = str(value or "").strip().lower()
        return normalized if normalized in {"high", "low"} else None

    def _input_fidelity_is_required(self, plan) -> bool:
        variables = getattr(plan, "variables", None)
        return bool(variables.get("input_fidelity_required")) if isinstance(variables, dict) else False

    def _input_fidelity_capability_key(self) -> str:
        return "|".join(
            [
                str(settings.openai_base_url or "https://api.openai.com/v1").rstrip("/").lower(),
                self.name,
                self._model().lower(),
                self._transport_profile(image_edit=True),
            ]
        )

    def _is_input_fidelity_unsupported_error(self, exc: Exception) -> bool:
        if self._status_code_from_exception(exc) != 400:
            return False
        message = str(exc).lower().replace("-", "_")
        if "input_fidelity" not in message and "input fidelity" not in message:
            return False
        markers = (
            "unsupported",
            "not supported",
            "unknown parameter",
            "unrecognized",
            "unexpected",
            "extra_forbidden",
            "not permitted",
        )
        return any(marker in message for marker in markers)

    def _identity_repair_canvas_path(self, plan):
        variables = getattr(plan, "variables", None)
        value = variables.get("identity_repair_canvas_path") if isinstance(variables, dict) else None
        if not value:
            return None
        from pathlib import Path

        path = Path(str(value))
        return path if path.exists() and path.is_file() else None

    def _identity_repair_mask_path(self, plan):
        variables = getattr(plan, "variables", None)
        value = variables.get("identity_repair_mask_path") if isinstance(variables, dict) else None
        if not value:
            return None
        from pathlib import Path

        path = Path(str(value))
        return path if path.exists() and path.is_file() else None

    async def edit(self, request: ImageGenerationRequest) -> ImageGenerationResult:
        if not settings.openai_api_key:
            raise ProviderNotConfiguredError("OPENAI_API_KEY is not configured.", provider=self.name)
        self._assert_reference_transport_supported(1)
        if not request.source_output_id:
            raise ProviderRuntimeError(
                "OpenAI image edit requires a stored source output image.",
                provider=self.name,
                detail={"missing": "source_output_id"},
            )
        source = media_store.find_output_file(request.source_output_id)
        if not source:
            raise ProviderRuntimeError(
                "OpenAI image edit source file was not found.",
                provider=self.name,
                detail={"source_output_id": request.source_output_id},
            )
        source_path, source_format, source_job_id = source
        try:
            from openai import AsyncOpenAI
        except ModuleNotFoundError as exc:
            raise ProviderNotConfiguredError("The openai package is not installed.", provider=self.name) from exc

        plan = request.prompt_plan
        timeout_seconds = self._client_timeout_seconds(image_edit=True, plan=plan)
        transport_client = self._gateway_managed_transport_client(timeout_seconds=timeout_seconds)
        client = AsyncOpenAI(
            **openai_sdk_client_kwargs(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                timeout=timeout_seconds,
                max_retries=self._sdk_max_retries(),
                http_client=transport_client,
            )
        )
        prompt = self._render_prompt(plan)
        self._begin_transport_attempt_tracking()
        try:
            async with _openai_image_generation_semaphore:
                outputs = await self._generate_one_with_references(client, prompt, plan, [source_path], index=0)
        finally:
            await self._close_async_client(client, transport_client=transport_client)
        outputs = outputs[:1]
        return ImageGenerationResult(
            provider=self.name,
            model=self._model(),
            outputs=outputs,
            raw_response_summary={
                "output_count": len(outputs),
                "requests": 1,
                "api_style": "images.edit",
                "gateway_managed_failover": self._uses_gateway_managed_failover(),
                "sdk_max_retries": self._sdk_max_retries(),
                "client_timeout_seconds": self._client_timeout_seconds(image_edit=True, plan=plan),
                "source_output_id": request.source_output_id,
                "source_job_id": source_job_id,
                "source_output_format": source_format,
                "reference_image_count": 1,
                "transport_retry": self._transport_retry_summary(),
            },
        )

    async def estimate_cost(self, request: ImageGenerationRequest) -> CostEstimate:
        return CostEstimate(
            provider=self.name,
            model=self._model(),
            estimated_cost=0.0,
            detail={
                "note": "Use the OpenAI image generation calculator for production cost estimates.",
                "count": request.prompt_plan.count,
                "quality": request.prompt_plan.quality,
                "size": request.prompt_plan.size,
            },
        )

    def _render_prompt(self, plan) -> str:
        generation_prompt = plan.variables.get("generation_prompt") if getattr(plan, "variables", None) else None
        if generation_prompt:
            return generation_prompt
        parts = [
            f"Main subject: {plan.main_subject}",
            f"Scene: {plan.scene or ''}",
            f"Style: {plan.style or ''}",
            f"Composition: {plan.composition or ''}",
            f"Brand constraints: {', '.join(plan.brand_constraints)}",
            f"Required text: {plan.text}",
            f"Avoid: {', '.join(plan.negative_constraints)}",
        ]
        return "\n".join(p for p in parts if p.strip())

    def _parse_size(self, size: str) -> tuple[int | None, int | None]:
        try:
            normalized = str(size).strip().lower().replace("\u00d7", "x").replace(" ", "")
            width, height = normalized.split("x", 1)
            return int(width), int(height)
        except (AttributeError, ValueError):
            return None, None

    def _image_kwargs(self, plan, *, image_edit: bool = False) -> dict[str, object]:
        requested_format = str(getattr(plan, "output_format", "png") or "png").strip().lower()
        if requested_format not in {"png", "jpeg", "webp"}:
            raise ProviderCapabilityMismatchError(
                "OpenAI image output_format must be png, jpeg, or webp.",
                provider=self.name,
                detail={"output_format": requested_format},
            )
        background = str(getattr(plan, "background", "") or "").strip().lower() or None
        transparent = bool(getattr(plan, "transparent_background", False))
        if transparent:
            if background is not None and background != "transparent":
                raise ProviderCapabilityMismatchError(
                    "transparent_background conflicts with the requested background.",
                    provider=self.name,
                    detail={"background": background, "transparent_background": True},
                )
            background = "transparent"
        if background not in {"transparent", "opaque", "auto", None}:
            raise ProviderCapabilityMismatchError(
                "OpenAI image background must be auto, opaque, or transparent.",
                provider=self.name,
                detail={"background": background},
            )
        if background == "transparent" and requested_format == "jpeg":
            raise ProviderCapabilityMismatchError(
                "Transparent backgrounds require png or webp output.",
                provider=self.name,
                detail={"background": background, "output_format": requested_format},
            )
        moderation = str(getattr(plan, "moderation", "") or "").strip().lower() or None
        if moderation not in {"auto", "low", None}:
            raise ProviderCapabilityMismatchError(
                "OpenAI image moderation must be auto or low.",
                provider=self.name,
                detail={"moderation": moderation},
            )
        compression = getattr(plan, "output_compression", None)
        if compression is not None:
            try:
                compression = int(compression)
            except (TypeError, ValueError):
                raise ProviderCapabilityMismatchError(
                    "OpenAI output_compression must be an integer from 0 to 100.",
                    provider=self.name,
                    detail={"output_compression": compression},
                ) from None
            if not 0 <= compression <= 100 or requested_format not in {"jpeg", "webp"}:
                raise ProviderCapabilityMismatchError(
                    "output_compression is supported only for jpeg or webp output from 0 to 100.",
                    provider=self.name,
                    detail={"output_compression": compression, "output_format": requested_format},
                )
        if self._uses_square_b64_transport(image_edit=image_edit):
            requested_size = str(self._model_supported_size_or_auto(getattr(plan, "size", None), image_edit=image_edit) or "")
            if requested_size and requested_size not in {"auto", "1024x1024"}:
                raise ProviderCapabilityMismatchError(
                    "Configured OpenAI image transport only supports 1024x1024 images.",
                    provider=self.name,
                    detail={
                        "transport_profile": self._transport_profile(image_edit=image_edit),
                        "requested_size": requested_size,
                        "supported_sizes": ["1024x1024"],
                    },
                )
            unsupported = {
                "output_format": requested_format != "png",
                "background": background is not None,
                "moderation": moderation is not None,
                "output_compression": compression is not None,
            }
            if any(unsupported.values()):
                raise ProviderCapabilityMismatchError(
                    "The configured square image transport cannot carry the requested official output options.",
                    provider=self.name,
                    detail={
                        "transport_profile": self._transport_profile(image_edit=image_edit),
                        "unsupported_options": [key for key, present in unsupported.items() if present],
                    },
                )
            return {"size": "1024x1024", "response_format": "b64_json"}
        normalized_size = self._validated_official_size(
            self._model_supported_size_or_auto(getattr(plan, "size", None), image_edit=image_edit)
        )
        kwargs = {
            "quality": str(getattr(plan, "quality", "auto") or "auto").strip().lower(),
            "output_format": requested_format,
        }
        if kwargs["quality"] not in {"low", "medium", "high", "auto"}:
            raise ProviderCapabilityMismatchError(
                "OpenAI image quality must be low, medium, high, or auto.",
                provider=self.name,
                detail={"quality": kwargs["quality"]},
            )
        if normalized_size:
            kwargs["size"] = normalized_size
        if background is not None:
            kwargs["background"] = background
        if moderation is not None:
            kwargs["moderation"] = moderation
        if compression is not None:
            kwargs["output_compression"] = compression
        return kwargs

    def _model_supported_size_or_auto(self, value: object, *, image_edit: bool = False) -> str | None:
        """Adapt well-formed unsupported canvases, without weakening wire validation.

        The request/plan remains intact: native default is a transport choice,
        never a claim that the requested aspect ratio was satisfied.
        """
        normalized = str(value or "").strip().lower().replace("×", "x").replace(" ", "")
        if not normalized or normalized == "auto":
            return normalized or None
        if not re.fullmatch(r"[1-9]\d{0,5}x[1-9]\d{0,5}", normalized):
            # Preserve the strict malformed-input failure at the existing guard.
            return self._validated_official_size(value)
        if self._uses_square_b64_transport(image_edit=image_edit):
            return normalized if normalized == "1024x1024" else "auto"
        if self._model().lower() != "gpt-image-2":
            return normalized if normalized in {"1024x1024", "1024x1536", "1536x1024"} else "auto"
        try:
            return self._validated_official_size(normalized)
        except ProviderCapabilityMismatchError:
            return "auto"

    def _validated_official_size(self, value: object) -> str | None:
        normalized = str(value or "").strip().lower().replace("\u00d7", "x").replace(" ", "")
        if not normalized or normalized == "auto":
            return "auto" if normalized == "auto" else None
        width, height = self._parse_size(normalized)
        if width is None or height is None:
            raise ProviderCapabilityMismatchError(
                "OpenAI image size must be auto or WIDTHxHEIGHT.",
                provider=self.name,
                detail={"size": value},
            )
        if (
            width < 16
            or height < 16
            or width > 3840
            or height > 3840
            or width % 16
            or height % 16
            or width * height < 655360
            or width * height > 8294400
            or max(width / height, height / width) > 3
        ):
            raise ProviderCapabilityMismatchError(
                "OpenAI image size is outside the gpt-image-2 custom size limits.",
                provider=self.name,
                detail={
                    "size": f"{width}x{height}",
                    "limits": {
                        "max_edge": 3840,
                        "edge_multiple": 16,
                        "min_pixels": 655360,
                        "max_pixels": 8294400,
                        "max_aspect_ratio": 3,
                    },
                },
            )
        return f"{width}x{height}"

    def _transport_profile(self, *, image_edit: bool = False) -> str:
        configured = (
            str(getattr(settings, "openai_image_edit_transport_profile", "") or "").strip().lower()
            if image_edit
            else ""
        )
        if not configured:
            configured = str(getattr(settings, "openai_image_transport_profile", "") or "").strip().lower()
        if configured in {
            self._GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE,
            self._SQUARE_B64_REFERENCE_EDIT_TRANSPORT_PROFILE,
        }:
            return configured
        return self._STANDARD_TRANSPORT_PROFILE

    def reference_image_capacity(self) -> int:
        """Return the certified input cardinality for the active edit route."""

        profile = self._transport_profile(image_edit=True)
        if profile == self._GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE:
            return 0
        override = getattr(settings, "openai_image_edit_max_reference_images", None)
        if override is not None:
            try:
                value = int(override)
            except (TypeError, ValueError):
                return 0
            return value if 1 <= value <= self._OFFICIAL_MAX_REFERENCE_IMAGES else 0
        if profile == self._SQUARE_B64_REFERENCE_EDIT_TRANSPORT_PROFILE:
            # This constrained envelope is certified by the singular-file
            # request contract. Operators must explicitly certify a larger
            # cardinality for a gateway before widening this claim.
            return 1
        return self._OFFICIAL_MAX_REFERENCE_IMAGES

    def reference_image_capacity_source(self) -> str:
        profile = self._transport_profile(image_edit=True)
        override = getattr(settings, "openai_image_edit_max_reference_images", None)
        if profile == self._GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE:
            return "generation_only"
        if override is not None:
            return "invalid_override" if self.reference_image_capacity() == 0 else "operator_override"
        return "profile_default"

    def _uses_square_b64_transport(self, *, image_edit: bool = False) -> bool:
        return self._transport_profile(image_edit=image_edit) in {
            self._GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE,
            self._SQUARE_B64_REFERENCE_EDIT_TRANSPORT_PROFILE,
        }

    def _uses_generation_only_square_b64_transport(self, *, image_edit: bool = False) -> bool:
        return self._transport_profile(image_edit=image_edit) == self._GENERATION_ONLY_SQUARE_B64_TRANSPORT_PROFILE

    def _supports_input_fidelity(self, *, image_edit: bool = False) -> bool:
        return not self._uses_square_b64_transport(image_edit=image_edit) and not self._uses_native_high_fidelity(
            image_edit=image_edit
        )

    def _uses_native_high_fidelity(self, *, image_edit: bool = False) -> bool:
        return (
            self._model().strip().lower() == "gpt-image-2"
            and not self._uses_square_b64_transport(image_edit=image_edit)
        )

    def _assert_reference_transport_supported(self, reference_image_count: int) -> None:
        if reference_image_count and self._uses_generation_only_square_b64_transport(image_edit=True):
            raise ProviderCapabilityMismatchError(
                "Configured OpenAI image transport supports text-to-image generation only and cannot preserve uploaded or selected image references.",
                provider=self.name,
                detail={
                    "transport_profile": self._transport_profile(image_edit=True),
                    "reference_image_count": reference_image_count,
                    "unsupported_operation": "image_reference",
                },
            )
        maximum_reference_images = self.reference_image_capacity()
        if reference_image_count > maximum_reference_images:
            raise ProviderCapabilityMismatchError(
                "Configured OpenAI image transport cannot carry every required reference image.",
                provider=self.name,
                detail={
                    "transport_profile": self._transport_profile(image_edit=True),
                    "reference_image_count": reference_image_count,
                    "maximum_reference_images": maximum_reference_images,
                    "unsupported_operation": "image_reference",
                },
            )

    def _outputs_from_response(self, response, plan, *, request_index: int) -> list[dict]:
        outputs: list[dict] = []
        # Native-auto transport does not establish actual output dimensions.
        # Keep the original request on the plan, but do not label returned
        # bytes with unsupported requested dimensions.
        width, height = self._parse_size(self._model_supported_size_or_auto(plan.size))
        for item in getattr(response, "data", []) or []:
            item_data = item if isinstance(item, dict) else {}
            if not item_data and hasattr(item, "model_dump"):
                item_data = item.model_dump(exclude_none=True) or {}
            b64_json = getattr(item, "b64_json", None) or item_data.get("b64_json")
            source = "b64_json"
            if not b64_json:
                url = getattr(item, "url", None) or item_data.get("url")
                if url:
                    b64_json = self._download_url_as_b64(str(url))
                    source = "url"
            if not b64_json:
                keys = sorted(item_data.keys())
                raise ProviderRuntimeError(
                    "OpenAI response did not include image bytes.",
                    provider=self.name,
                    detail={"response_item_keys": keys, "request_index": request_index},
                )
            outputs.append(
                {
                    "b64_json": b64_json,
                    "mime_type": f"image/{plan.output_format}",
                    "format": plan.output_format,
                    "width": width,
                    "height": height,
                    "request_index": request_index,
                    "api_response_source": source,
                }
            )
        return outputs

    def _download_url_as_b64(self, url: str) -> str:
        normalized_url = str(url or "").strip()
        data_url_prefix = "data:image/"
        if normalized_url.lower().startswith(data_url_prefix):
            try:
                _, encoded = normalized_url.split(",", 1)
            except ValueError as exc:
                raise ProviderRuntimeError(
                    "OpenAI image data URL was malformed.",
                    provider=self.name,
                    detail={"url_present": True},
                ) from exc
            return encoded.strip()
        request_url = self._absolute_image_url(normalized_url)
        headers = self._download_headers_for_url(request_url)
        max_attempts = 3
        last_error: Exception | None = None
        content_type = ""
        content = b""
        for attempt in range(1, max_attempts + 1):
            try:
                timeout = httpx.Timeout(240.0, connect=20.0, read=240.0, write=30.0, pool=30.0)
                with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                    response = client.get(request_url, headers=headers) if headers else client.get(request_url)
                    response.raise_for_status()
                    content_type = str(response.headers.get("content-type") or "").lower()
                    content = response.content
                break
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt >= max_attempts:
                    break
                time.sleep(float(attempt * 2))
            except Exception as exc:
                last_error = exc
                break
        if last_error is not None and not content:
            raise ProviderRuntimeError(
                "OpenAI image URL could not be downloaded.",
                provider=self.name,
                detail={
                    "error_type": type(last_error).__name__,
                    "message": str(last_error)[:500],
                    "attempts": max_attempts,
                    "read_timeout_seconds": 240,
                },
            ) from last_error
        if not content:
            raise ProviderRuntimeError(
                "OpenAI image URL returned empty content.",
                provider=self.name,
                detail={"url_present": True},
            )
        if content_type and not (content_type.startswith("image/") or "octet-stream" in content_type):
            raise ProviderRuntimeError(
                "OpenAI image URL returned non-image content.",
                provider=self.name,
                detail={"content_type": content_type[:120]},
            )
        if len(content) > 64 * 1024 * 1024:
            raise ProviderRuntimeError(
                "OpenAI image URL returned an unexpectedly large file.",
                provider=self.name,
                detail={"size_bytes": len(content)},
            )
        return base64.b64encode(content).decode("ascii")

    def _absolute_image_url(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme in {"http", "https"}:
            return url
        base_url = str(settings.openai_base_url or "https://api.openai.com/v1").strip() or "https://api.openai.com/v1"
        parsed_base = urlparse(base_url)
        if url.startswith("/") and parsed_base.scheme and parsed_base.netloc:
            return f"{parsed_base.scheme}://{parsed_base.netloc}{url}"
        return urljoin(base_url.rstrip("/") + "/", url)

    def _download_headers_for_url(self, url: str) -> dict[str, str]:
        if not settings.openai_api_key:
            return {}
        parsed_url = urlparse(url)
        base_url = str(settings.openai_base_url or "https://api.openai.com/v1").strip() or "https://api.openai.com/v1"
        parsed_base = urlparse(base_url)
        if parsed_url.netloc and parsed_base.netloc and parsed_url.netloc.lower() == parsed_base.netloc.lower():
            return {"Authorization": f"Bearer {settings.openai_api_key}"}
        return {}

    def _is_retryable_error(self, exc: Exception) -> bool:
        if isinstance(
            exc,
            (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException, httpx.TransportError),
        ):
            return True
        status_code = self._status_code_from_exception(exc)
        if status_code in {408, 429, 500, 502, 503, 504}:
            return True
        message = str(exc).lower()
        # A gateway's textual reply to an image request is a semantic/request
        # classification failure, not evidence that the same request will work
        # on retry. Surface it immediately so callers can inspect the gateway
        # detail instead of multiplying a deterministic 400 into long waits.
        if "upstream_text_reply" in message:
            return False
        retryable_markers = [
            "bad_response_status_code",
            "openai_error",
            "upstream_error",
            "temporarily unavailable",
            "concurrency limit exceeded",
            "rate_limit_error",
            "timeout",
            "timed out",
            "connection error",
            "bad gateway",
            "service unavailable",
            "gateway timeout",
            "gateway time-out",
            "504 gateway time-out",
            "nginx/",
            "rate limit reached",
            "input-images per min",
            "input images per min",
        ]
        return any(marker in message for marker in retryable_markers)

    def _is_transient_image_edit_error(self, exc: Exception) -> bool:
        if isinstance(
            exc,
            (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException, httpx.TransportError),
        ):
            return True
        status_code = self._status_code_from_exception(exc)
        message = str(exc).lower()
        if status_code in {408, 429, 500, 502, 503, 504}:
            return True
        if status_code == 403:
            return self._is_openai_compatible_gateway() or any(
                marker in message
                for marker in [
                    "upstream",
                    "provider",
                    "account",
                    "schedulable",
                    "aicodexvip",
                    "404token",
                    "temporarily",
                    "cooldown",
                ]
            )
        return any(
            marker in message
            for marker in [
                "bad_response_status_code",
                "openai_error",
                "internal_server_error",
                "upstream_error",
                "upstream 403",
                "upstream 500",
                "transport",
                "connection error",
                "timeout",
                "timed out",
                "gateway time-out",
                "504 gateway time-out",
                "nginx/",
            ]
        )

    def _status_code_from_exception(self, exc: Exception) -> int | None:
        status_code = getattr(exc, "status_code", None)
        if status_code is not None:
            try:
                return int(status_code)
            except (TypeError, ValueError):
                return None
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)
        if status_code is None:
            detail = getattr(exc, "detail", None)
            status_code = detail.get("status_code") if isinstance(detail, dict) else None
        try:
            return int(status_code) if status_code is not None else None
        except (TypeError, ValueError):
            return None

    def _upstream_error_evidence(self, exc: Exception) -> dict[str, object]:
        """Keep only structured upstream failure facts in private retry evidence."""

        payload = self._structured_error_body(exc)
        error = payload.get("error") if isinstance(payload.get("error"), dict) else payload
        evidence: dict[str, object] = {}
        status_code = self._status_code_from_exception(exc)
        if status_code is not None:
            evidence["status_code"] = status_code
        upstream_code = self._safe_upstream_error_token(
            error.get("code") if isinstance(error, dict) else None
        ) or self._safe_upstream_error_token(getattr(exc, "code", None))
        if upstream_code:
            evidence["upstream_code"] = upstream_code
        upstream_type = self._safe_upstream_error_token(
            error.get("type") if isinstance(error, dict) else None
        )
        if upstream_type:
            evidence["upstream_error_type"] = upstream_type
        request_id = self._safe_upstream_request_id(
            getattr(exc, "request_id", None)
            or (error.get("request_id") if isinstance(error, dict) else None)
            or self._request_id_from_exception_headers(exc)
        )
        if request_id:
            evidence["upstream_request_id"] = request_id
        return evidence

    @staticmethod
    def _structured_error_body(exc: Exception) -> dict[str, object]:
        body = getattr(exc, "body", None)
        if isinstance(body, dict):
            return dict(body)
        for candidate in (body, getattr(getattr(exc, "response", None), "body", None)):
            if isinstance(candidate, (bytes, bytearray)):
                try:
                    candidate = bytes(candidate).decode("utf-8")
                except UnicodeDecodeError:
                    continue
            if not isinstance(candidate, str):
                continue
            try:
                parsed = json.loads(candidate)
            except (TypeError, ValueError):
                continue
            if isinstance(parsed, dict):
                return dict(parsed)
        response = getattr(exc, "response", None)
        response_json = getattr(response, "json", None)
        if callable(response_json):
            try:
                parsed = response_json()
            except Exception:
                parsed = None
            if isinstance(parsed, dict):
                return dict(parsed)
        return {}

    @staticmethod
    def _safe_upstream_error_token(value: object) -> str:
        text = str(value or "").strip().lower()
        if not text or len(text) > 120:
            return ""
        return text if all(character.isalnum() or character in {"_", "-", "."} for character in text) else ""

    @staticmethod
    def _safe_upstream_request_id(value: object) -> str:
        text = str(value or "").strip()
        if not text or len(text) > 180:
            return ""
        return text if all(character.isalnum() or character in {"_", "-", "."} for character in text) else ""

    def _request_id_from_exception_headers(self, exc: Exception) -> str:
        headers = self._headers_from_exception(exc)
        if not headers:
            return ""
        for key in ("x-request-id", "request-id", "x-amzn-requestid"):
            try:
                value = headers.get(key)
            except AttributeError:
                return ""
            if value:
                return str(value)
        return ""

    def _is_openai_compatible_gateway(self) -> bool:
        base_url = str(settings.openai_base_url or "").strip().lower()
        if not base_url:
            return False
        parsed = urlparse(base_url)
        host = parsed.netloc.lower()
        if not host:
            return False
        return host not in {"api.openai.com", "api.openai.com:443"}

    def _is_concurrency_limit_error(self, exc: Exception) -> bool:
        message = str(exc).lower()
        return "concurrency limit exceeded" in message or ("rate_limit_error" in message and "429" in message)

    def _is_image_quota_limit_error(self, exc: Exception) -> bool:
        message = str(exc).lower()
        markers = [
            "input-images per min",
            "input images per min",
            "rate limit reached for gpt-image",
            "rate limit reached for gpt_image",
            "gpt-image-2-codex",
        ]
        return any(marker in message for marker in markers)

    def _retry_delay_seconds(self, exc: Exception, attempt: int) -> float:
        retry_after = self._retry_after_seconds_from_exception(exc)
        if retry_after is not None:
            return min(retry_after, settings.openai_image_max_retry_after_seconds)
        if self._is_image_quota_limit_error(exc):
            return min(settings.openai_image_upstream_cooldown_seconds, settings.openai_image_max_retry_after_seconds)
        if self._is_concurrency_limit_error(exc):
            return min(12.0 * attempt, 60.0)
        return 1.5 * attempt

    def _retry_after_seconds_from_exception(self, exc: Exception) -> float | None:
        headers = self._headers_from_exception(exc)
        retry_after = None
        if headers:
            try:
                retry_after = headers.get("retry-after") or headers.get("Retry-After")
            except AttributeError:
                retry_after = None
        parsed = self._parse_retry_after(retry_after)
        if parsed is not None:
            return parsed
        message = str(exc)
        for pattern in [
            r"retry[- ]after[:= ]+([0-9]+(?:\.[0-9]+)?)",
            r"try again in ([0-9]+(?:\.[0-9]+)?)s",
            r"try again in ([0-9]+(?:\.[0-9]+)?) seconds",
        ]:
            match = re.search(pattern, message, flags=re.IGNORECASE)
            if match:
                return max(0.0, float(match.group(1)))
        return None

    def _headers_from_exception(self, exc: Exception):
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        if headers:
            return headers
        return getattr(exc, "headers", None)

    def _parse_retry_after(self, value) -> float | None:
        if value is None:
            return None
        raw = str(value).strip()
        if not raw:
            return None
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return None
        return max(0.0, parsed.timestamp() - time.time())

    def _client_timeout_seconds(self, *, image_edit: bool, plan=None) -> float:
        value = (
            settings.openai_image_edit_request_timeout_seconds
            if image_edit
            else settings.openai_image_request_timeout_seconds
        )
        high_resolution = self._is_high_resolution_plan(plan)
        if self._uses_gateway_managed_failover():
            # The managed deadline covers every line transition plus the
            # gateway's terminal-response margin. Do not cap it with the
            # historical per-line client timeout or a later line will be
            # canceled before it receives its own bounded attempt. Do not
            # reserve this margin by shortening the SDK deadline: that makes
            # the SDK itself cancel a still-valid gateway request early.
            value = settings.openai_image_gateway_managed_failover_timeout_seconds
            if high_resolution:
                value = max(float(value), float(settings.openai_image_high_resolution_timeout_seconds))
            return max(_GATEWAY_MANAGED_FAILOVER_MINIMUM_TIMEOUT_SECONDS, float(value))
        if high_resolution:
            value = max(float(value), float(settings.openai_image_high_resolution_timeout_seconds))
        return max(30.0, float(value))

    @staticmethod
    def _is_high_resolution_plan(plan) -> bool:
        if plan is None:
            return False
        if str(getattr(plan, "quality", "") or "").strip().lower() == "high":
            return True
        variables = getattr(plan, "variables", None)
        values = [
            getattr(plan, "size", None),
            *(value for value in (variables or {}).values() if isinstance(value, (str, int, float))),
        ]
        for value in values:
            normalized = str(value or "").strip().lower().replace(" ", "")
            if normalized in {"2k", "4k"}:
                return True
            if "x" not in normalized:
                continue
            try:
                width_text, height_text = normalized.split("x", 1)
                if max(int(width_text), int(height_text)) >= 2048:
                    return True
            except ValueError:
                continue
        return False

    def _sdk_max_retries(self) -> int:
        # OpenAI's SDK otherwise retries retryable transport/status failures
        # by default. For an image gateway that owns line failover, that would
        # turn one V3 attempt into an invisible second gateway request. Image
        # retry is deliberately never an SDK configuration knob: V3's explicit
        # retry owner or the gateway must remain the only retry authority.
        return 0

    def _runtime_transport_summary(self, *, image_edit: bool, plan=None) -> dict[str, object]:
        """Return safe-to-persist runtime facts for generation audit records.

        A gateway can distinguish its own 5xx from a downstream cancellation
        only when V3 records the timeout actually handed to AsyncOpenAI.  These
        fields intentionally exclude credentials, URLs and user prompt data.
        """

        return {
            "gateway_managed_failover": self._uses_gateway_managed_failover(),
            "gateway_managed_failover_timeout_seconds": float(
                settings.openai_image_gateway_managed_failover_timeout_seconds
            ),
            "effective_client_timeout_seconds": self._client_timeout_seconds(image_edit=image_edit, plan=plan),
            "sdk_max_retries": self._sdk_max_retries(),
            "environment_proxy_bypassed": self._bypasses_environment_proxy(),
            "operation": "image_edit" if image_edit else "image_generate",
        }

    def _uses_gateway_managed_failover(self) -> bool:
        return bool(getattr(settings, "openai_image_gateway_managed_failover", False))

    def _bypasses_environment_proxy(self) -> bool:
        return self._uses_gateway_managed_failover() and bool(
            getattr(settings, "openai_image_gateway_managed_failover_bypass_env_proxy", True)
        )

    def _gateway_managed_transport_client(self, *, timeout_seconds: float):
        """Use a direct image-gateway transport when its own router owns retry.

        `httpx` trusts HTTP_PROXY/HTTPS_PROXY by default.  A local desktop
        proxy can silently impose a shorter read timeout, cancel a valid
        gateway line-switch sequence, and make the gateway report a misleading
        client-side 499.  Keep the bypass scoped to the explicit managed
        gateway contract and leave an opt-out for deployments that require a
        proxy route.
        """

        if not self._bypasses_environment_proxy():
            return None
        try:
            import httpx
        except ModuleNotFoundError as exc:
            raise ProviderNotConfiguredError(
                "The httpx package is required for direct gateway image transport.",
                provider=self.name,
            ) from exc
        return httpx.AsyncClient(timeout=timeout_seconds, trust_env=False)

    async def _call_with_timeout(self, awaitable, *, image_edit: bool, plan=None, timeout_seconds: float | None = None):
        timeout = self._client_timeout_seconds(image_edit=image_edit, plan=plan) if timeout_seconds is None else timeout_seconds
        return await asyncio.wait_for(awaitable, timeout=timeout)

    async def _close_async_client(self, client, *, transport_client=None) -> None:
        try:
            for method_name in ("close", "aclose"):
                close = getattr(client, method_name, None)
                if close is None:
                    continue
                result = close()
                if inspect.isawaitable(result):
                    await result
                break
        finally:
            # OpenAI closes a supplied httpx client itself.  A second close is
            # idempotent, and also closes it for lightweight test doubles that
            # implement only the OpenAI surface.
            if transport_client is not None:
                close = getattr(transport_client, "aclose", None) or getattr(transport_client, "close", None)
                if close is not None:
                    result = close()
                    if inspect.isawaitable(result):
                        await result

    def _provider_reference_paths(self, reference_paths: list, *, image_edit: bool = False) -> list:
        if image_edit and self._uses_square_b64_transport(image_edit=True):
            return prepare_square_b64_reference_edit_images(reference_paths)
        return prepare_provider_reference_images(reference_paths)

    def _provider_reference_path(self, path):
        return prepare_provider_reference_image(path)

    def _image_edit_payload(self, image_files: list):
        if len(image_files) == 1 and self._uses_square_b64_transport(image_edit=True):
            return image_files[0]
        return image_files

    def _model(self) -> str:
        return self.model or settings.openai_image_model
