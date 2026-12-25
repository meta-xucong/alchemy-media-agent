"""Request-local laps for catalog search only. No input data or model state is retained."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

_active = ContextVar("case_search_laps", default=None)


def mark(stage: str) -> None:
    laps = _active.get()
    if laps is not None:
        laps.append((stage, perf_counter()))


@contextmanager
def trace_search(response):
    laps = [("start", perf_counter())]
    token = _active.set(laps)
    try:
        yield
    finally:
        _active.reset(token)
        durations = {}
        for (_, start), (stage, end) in zip(laps, laps[1:]):
            durations[stage] = durations.get(stage, 0.) + end - start
        durations["total"] = perf_counter() - laps[0][1]
        response.headers["Server-Timing"] = ", ".join(
            f"v2_{stage};dur={seconds * 1000:.1f}" for stage, seconds in durations.items()
        )
