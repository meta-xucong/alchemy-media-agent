"""Lifespan-owned wakeups. Product stores, never these tasks, own execution."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)


def retry_wallet_error(error: Exception, *, resuming: bool) -> bool:
    """Only a first, temporary wallet failure permits an unattended continuation."""
    if resuming or getattr(error, "code", None) != "veyra_auth_error":
        return False
    reason = getattr(error, "reason", "unknown")
    return (reason in {"unknown", "transport_error", "response_non_json", "response_invalid_shape",
                       "response_missing_data", "upstream_http_408", "upstream_http_429"}
            or reason.startswith("upstream_http_5"))


class RecoveryTasks:
    """Coalesce notifications and bound simultaneous continuations per application."""

    def __init__(self):
        self.tasks: dict[tuple[str, str], asyncio.Task] = {}
        self._loop = None

    def start(self, concurrency: int) -> None:
        self._loop = asyncio.get_running_loop()
        self._slots = asyncio.Semaphore(max(1, concurrency))

    def notify_from_worker(self, product: str, identifier: str, advance: Callable[[str], Awaitable[bool]]) -> None:
        """Return a worker-thread notification to the owning lifespan."""
        loop = self._loop
        if loop is None:
            return

        def notify():
            if self._loop is loop:
                self.watch(product, identifier, advance, immediate=True)

        try:
            loop.call_soon_threadsafe(notify)
        except RuntimeError:
            if not loop.is_closed():
                raise

    def watch(self, product: str, identifier: str, advance: Callable[[str], Awaitable[bool]], *,
              immediate: bool = False) -> None:
        key = (product, identifier)
        if self._loop is None or self._loop is not asyncio.get_running_loop() or key in self.tasks:
            return

        async def run():
            delay = 0 if immediate else 3
            try:
                while True:
                    await asyncio.sleep(delay)
                    try:
                        async with self._slots:
                            if not await advance(identifier):
                                return
                    except sqlite3.OperationalError as exc:
                        if not any(word in str(exc).lower() for word in ("busy", "locked")):
                            raise
                    delay = min(30, max(3, delay * 2))
            except Exception:
                logger.exception("Stopped unattended recovery for %s %s", *key)
            finally:
                self.tasks.pop(key, None)

        self.tasks[key] = self._loop.create_task(run(), name=f"recover-{product}-{identifier}")

    async def close(self) -> None:
        self._loop = None
        pending = list(self.tasks.values())
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        self.tasks.clear()
