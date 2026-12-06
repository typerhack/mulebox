"""A day's fresh start for the finished jobs the queue shows (docs/design.md, A fresh start each day).

The first time the coordinator's node is switched on in a day, the queue starts with no finished
jobs: those of earlier days belong to History. A second boot the same day keeps that day's jobs,
and a node that has been up since before midnight had no fresh start, so it shows the last ones
as before. Both come down to one rule: when the node booted today, only jobs that finished today
are shown. "Today" is the node's own local day. Only what the queue shows changes; the jobs, their
results and History stay as they are.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from mulebox.common.boot import boot_time

BOOT: Callable[[], float | None] = boot_time  # tests put their own boot here


def midnight(now: float) -> float:
    """The start of `now`'s local day."""
    day = time.localtime(now)
    return time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 0, 0, 0, 0, 0, -1))


def since(now: float, booted: float | None = None) -> float | None:
    """The time from which finished jobs are shown, or None to show the last ones whenever they ran."""
    booted = BOOT() if booted is None else booted
    if booted is None:
        return None
    start = midnight(now)
    return start if booted >= start else None
