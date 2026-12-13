"""Where a waiting row fits on a node of known size, for the start estimate (start_estimate.py,
M16.13; design.md, Job sizes).

On a node that reported its cores and memory, a free slot is not enough: the row starts at the
first time a slot is free and its size fits beside what still runs there then, each running
job counted at its own size, or at a slot's share when it has none (common/job_size.py). As the
coordinator keeps a node's room for the first job in line that does not fit yet (sizes.py), no
row behind it starts on that node before it: the node's `floor`.
"""

from __future__ import annotations

import math
from typing import Any, Protocol

from mulebox.common import job_size
from mulebox.common.job_size import Budget, Size


class SlotLike(Protocol):
    free_at: float | None
    blocker: str | None
    size: Size | None


def earliest(slots: list[Any], budget: Budget | None, size: Size | None, now: float,
             floor: float = 0.0, floor_by: str | None = None
             ) -> tuple[Any | None, float | None, list[str]]:
    """(the slot to take, when, and the jobs that make it unknown): the first known time at or
    after `floor` when a slot is free and `size` fits beside the slots still busy then. With no
    budget only slots count. (None, None, blockers) when no known time will do; an infinite
    floor (a row ahead kept the room for a time not known) names that row."""
    if math.isinf(floor):
        return None, None, [floor_by] if floor_by else []
    times = sorted({max(now, floor, s.free_at) for s in slots if s.free_at is not None})
    for at in times:
        free = [s for s in slots if s.free_at is not None and s.free_at <= at]
        if not free:
            continue
        busy = [s.size for s in slots if s.free_at is None or s.free_at > at]
        if budget is None or job_size.fits(budget, busy, size):
            return free[0], at, []
    blockers = [s.blocker for s in slots if s.free_at is None and s.blocker]
    return None, None, list(dict.fromkeys(blockers))


def place(fit: list[Any], node: Any, slot: Any, row: dict[str, Any],
          now: float) -> tuple[Any, Any, float | None, list[str]]:
    """(node, slot, start, blockers) where the row's size fits first among `fit`; when no time is
    known, the `node` and `slot` the slots alone gave, and the jobs that make it unknown."""
    size = row.get("size") or None
    best: tuple[Any, Any, float] | None = None
    blockers: list[str] = []
    able = [each for each in fit if each.budget is None or each.budget.holds(size)]
    for each in able:
        found, at, unknown = earliest(each.slots, each.budget, size, now, each.floor,
                                      getattr(each, "floor_by", None))
        blockers += unknown
        if found is not None and at is not None and (best is None or at < best[2]):
            best = (each, found, at)
    if best is None:
        if able and not any(each is node for each in able):  # never one it cannot fit on
            node = able[0]
            slot = next((s for s in node.slots if s.free_at is None), node.slots[0])
        named = list(dict.fromkeys(blockers)) or ([slot.blocker] if slot.blocker else [])
        return node, slot, None, named
    return best[0], best[1], best[2], []
