"""Time the search boundary without reading ahead, buffering, or retrying requests."""
import asyncio
import logging
import re
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders

logger = logging.getLogger(__name__)
_SEARCH = "/api/v2/prompt-cases/search"
_V2_METRIC = re.compile(r"v2_[a-z]+;dur=[0-9]+(?:\.[0-9]+)?")


class CaseSearchTiming:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != _SEARCH:
            return await self.app(scope, receive, send)

        start = perf_counter()
        state = scope.setdefault("state", {})
        state["case_search_id"] = uuid4().hex
        state["case_search_phases"] = phases = {}
        reading = received = None
        size = 0
        disconnected = reported = False

        # Clock drift while waiting for the first receive distinguishes a
        # blocked loop from an async network/worker wait. Overlaps gw_pre.
        loop = asyncio.get_running_loop()
        due = loop.time() + .1
        max_lag = 0.

        def sample():
            nonlocal due, max_lag, timer
            now = loop.time()
            max_lag = max(max_lag, now - due)
            due = now + .1
            timer = loop.call_at(due, sample)

        timer = loop.call_at(due, sample)

        def stop_sampling():
            if not timer.cancelled():
                timer.cancel()
                phases["gw_loop_lag"] = max(max_lag, loop.time() - due) * 1000

        async def measured_receive():
            nonlocal reading, received, size, disconnected
            if reading is None:
                reading = perf_counter()
                stop_sampling()
            event = await receive()
            if event["type"] == "http.request":
                size += len(event.get("body", b""))
                if not event.get("more_body"):
                    received = perf_counter()
            elif event["type"] == "http.disconnect":
                disconnected = True
            return event

        def report(status, headers=None):
            nonlocal reported
            stop_sampling()
            reported = True
            end = perf_counter()
            first = reading if reading is not None else end
            last = received if received is not None else end
            rid = state.get("developer_request_id") or state["case_search_id"]
            metrics = [
                f"gw_pre;dur={(first - start) * 1000:.1f}",
                f"gw_body;dur={(last - first) * 1000:.1f}",
                f"gw_forward;dur={(end - last) * 1000:.1f}",
                f"gw_total;dur={(end - start) * 1000:.1f}",
            ]
            if "case_search_setup_ms" in state:
                metrics.append(f"gw_setup;dur={state['case_search_setup_ms']:.1f}")
            if phases:
                # Network timings are a breakdown of account verification, not
                # extra work. Simultaneous readers can share the same lookup.
                accounted = sum(phases.get(k, 0.) for k in ("gw_key", "gw_account", "gw_usage"))
                metrics.append(f"gw_route;dur={max(0., (first - start) * 1000 - accounted):.1f}")
                metrics.extend(f"{key};dur={duration:.1f}" for key, duration in phases.items())
            if headers is not None:
                # Forward only the service's numeric timings. Never log arbitrary headers.
                metrics.extend(v.strip() for v in headers.get("server-timing", "").split(",")
                               if _V2_METRIC.fullmatch(v.strip()))
                headers["X-Request-ID"] = rid
                headers["Server-Timing"] = ", ".join(metrics)
            level = logging.WARNING if end - start >= 2 or status >= 500 or disconnected else logging.INFO
            logger.log(level, "v2_search request_id=%s status=%d bytes=%d complete=%s %s",
                       rid, status, size, received is not None, ", ".join(metrics))

        async def measured_send(event):
            if event["type"] == "http.response.start":
                report(499 if disconnected else event["status"], MutableHeaders(scope=event))
            await send(event)

        try:
            await self.app(scope, measured_receive, measured_send)
        finally:
            if not reported:
                report(499 if disconnected else 500)
