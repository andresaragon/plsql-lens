"""Time guard shared by the parser performance tests (Linux/macOS only)."""

from __future__ import annotations

import signal
from collections.abc import Callable
from typing import Any, TypeVar

LIMIT_S = 2.0  # the parse budget of the robustness suite
T = TypeVar("T")


class _Hang(BaseException):
    """Not an ``Exception``, so the code under test cannot swallow it."""


def _on_alarm(_signum: int, _frame: Any) -> None:
    raise _Hang


def run_within_limit(fn: Callable[[], T], limit_s: float = LIMIT_S) -> T:
    previous = signal.signal(signal.SIGALRM, _on_alarm)
    signal.setitimer(signal.ITIMER_REAL, limit_s)
    try:
        return fn()
    except _Hang:
        raise AssertionError(f"did not finish within {limit_s} s") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
