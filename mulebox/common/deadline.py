"""One deadline for a piece of work made of several calls, each with a limit of its own.

A caller with a budget (a runner's started hook, whose GitHub time limit is running) hands one
Deadline to everything it calls, and each call takes the smaller of its own limit and what is
left, so the whole never runs past the budget however many calls, retries and listings it
makes. With no budget (None) every call keeps its own limit.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class Deadline:
    def __init__(self, seconds: float | None, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.at = None if seconds is None else clock() + seconds

    @property
    def bounded(self) -> bool:
        return self.at is not None

    def left(self, cap: float) -> float:
        """Seconds a call may take: `cap`, or less when the deadline is nearer (can be <= 0)."""
        return cap if self.at is None else min(cap, self.at - self._clock())

    def passed(self) -> bool:
        return self.at is not None and self._clock() >= self.at


UNBOUNDED = Deadline(None)
