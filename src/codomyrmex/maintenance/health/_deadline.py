"""Bound the wait for synchronous callbacks without overlapping a timed-out run."""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import Future
from contextvars import copy_context
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

_T = TypeVar("_T")


class DeadlineExceeded(TimeoutError):
    """The runner stopped waiting. A callback may still be running."""


class DeadlineRunner:
    """Permit at most one live callback per registered name."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[str] = set()

    def run(self, name: str, callback: Callable[[], _T], seconds: float) -> _T:
        if not math.isfinite(seconds) or seconds <= 0:
            raise DeadlineExceeded("Timeout must be finite and positive")
        result: Future[_T] = Future()
        context = copy_context()
        deadline = time.monotonic() + seconds

        def invoke() -> None:
            try:
                result.set_result(context.run(callback))
            except BaseException as exc:
                result.set_exception(exc)
            finally:
                with self._lock:
                    self._running.remove(name)

        worker = threading.Thread(target=invoke, daemon=True)
        with self._lock:
            if name in self._running:
                raise DeadlineExceeded(f"{name} is still running")
            self._running.add(name)
            try:
                worker.start()
            except BaseException:
                self._running.remove(name)
                raise
        worker.join(max(0.0, deadline - time.monotonic()))
        if worker.is_alive():
            raise DeadlineExceeded(f"{name} timed out after {seconds:g} seconds")
        return result.result()
