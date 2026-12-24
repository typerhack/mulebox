"""One extra place per node for one quick job, beside its slots (docs/design.md, Order modes
and the quick lane; M16.11).

While the quick lane and its place are in force (line_rules.Rules.place), a node whose own
slots are all taken may still start one quick job (quick_lane.py) that is small (no size, or one
within a slot's share of the node's budget) and that its really free memory holds. Never on a node
with a hold, beside a boosted job, nor when the first row in line it could run is a big job, whose
room is kept; a free slot held back by the cluster's limit opens nothing either. A job in the
place holds no slot and no share of the budget (queue.active_count, active_on, sizes.running
leave it out); an upgrade and a hold still wait for it. The cost is one small job more than the
slots, for under a minute.

The place goes in line order among the quick rows that fit it: a worker's claim takes an agent
job only when no GitHub run's slot pinned to it that fits is ahead in the lane, and a GitHub
run's grant takes it when no other such run is ahead. A run does not wait for an agent job ahead,
as a worker older than the place never asks for it. Agent jobs need the worker's part: it claims
with no free slot only when the coordinator announced the place in a claim's reply, and gets the
job with `place: "quick"`. Who holds a place is kept with the attempt that took it
(quick_lane.take_place), so the same job back in line and started again is counted as any job.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mulebox.common.job_size import Budget, Size
from mulebox.coordinator import light_state, line, quick_lane, sizes, workers

PLACE = "quick"  # claim_ok's `place` for a job in the quick place


@dataclass(frozen=True)
class Spot:
    """One node as its place sees it: what it may run and what it has left."""

    worker: str
    have: set[str]
    on_hold: set[str]
    budget: Budget | None
    memory: float | None  # really free for jobs (sizes.memory_left); None: not known
    dev: bool = False  # in dev mode: it takes only jobs sent to it by name

    def runs(self, row: dict[str, Any]) -> bool:
        """A row this node could start, now or once it has room: its needs met, not paused
        nor of a paused or held project, not sent `--on` another node (a node in dev mode:
        sent to it), and a size the node can ever give (line.runnable_on)."""
        return (line.runnable_on(row, self.worker, self.have, self.on_hold)
                and row["pinned_worker"] in ((self.worker,) if self.dev else (None, self.worker))
                and (row["kind"] == "job" or (not row["paused"]
                                              and row["project"] not in self.on_hold))
                and (self.budget is None or self.budget.holds(row.get("size") or None)))

    def fits(self, row: dict[str, Any]) -> bool:
        """A row the place can take: one this node may start, small (no size, or one within a
        slot's share), that the node's really free memory holds. No memory known: none."""
        size = row.get("size") or None
        if not self.runs(row) or not small(self.budget, size):
            return False
        return (self.budget is not None and self.memory is not None
                and self.budget.of(size)["memory"] <= self.memory)


def spot(conn: sqlite3.Connection, worker: str, have: set[str], on_hold: set[str],
         dev: bool = False) -> Spot:
    known = workers.get(conn, worker) or {}
    budget = sizes.budget_of(known)
    return Spot(worker, have, on_hold, budget, sizes.memory_left(conn, known) if known else None,
                dev)


def open_on(conn: sqlite3.Connection, order: line.Line, place: Spot) -> bool:
    """Whether the node's quick place is in force and free, and no room is kept on it for a
    big job: the first row in line it could run (one it could ever hold) is not one beyond a
    slot's share."""
    if not order.rules.place() or place.worker in quick_lane.places(conn):
        return False
    first_here = next((row for row in order.rows if place.runs(row)), None)
    return first_here is None or small(place.budget, first_here.get("size") or None)


def small(budget: Budget | None, size: Size | None) -> bool:
    """No size, or one within a slot's share of the node (a node of unknown size: no size)."""
    if not size:
        return True
    if budget is None:
        return False
    share, wanted = budget.share(), budget.of(size)
    return wanted["cores"] <= share["cores"] and wanted["memory"] <= share["memory"]


def first(conn: sqlite3.Connection, order: line.Line,
          runnable: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    """The first quick row in line that `runnable` says the node could run in its place; never a
    job someone said always takes a slot (light_state.py)."""
    slots = set(light_state.choices(conn)["slots"])
    return next((row for row in order.rows if order.quick(row) and runnable(row)
                 and light_state.name_of(row) not in slots), None)


def for_claim(conn: sqlite3.Connection, order: line.Line, place: Spot,
              may_take: Callable[[dict[str, Any]], bool],
              blocked: Callable[[dict[str, Any]], bool]) -> dict[str, Any] | None:
    """The agent job the node takes into its quick place, or None. The caller has checked
    that its slots are full and that no hold or boosted job is on it."""
    if not open_on(conn, order, place):
        return None
    row = first(conn, order, lambda r: place.fits(r) and (r["kind"] == "runner" or may_take(r)))
    if row is None or row["kind"] != "job" or blocked(row):
        return None  # a GitHub run's slot that fits is first: its grant takes the place
    return row


def for_grant(conn: sqlite3.Connection, job: dict[str, Any], order: line.Line,
              place: Spot) -> bool:
    """Whether a GitHub run's slot, with no slot of its node free, takes the quick place: the
    first quick run there that fits it. The caller has checked holds and boosts."""
    if not open_on(conn, order, place):
        return False
    row = first(conn, order, lambda r: r["kind"] == "runner" and place.fits(r))
    return row is not None and row["job_id"] == job["job_id"]


def take(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    """`job`, just started, holds its node's place; returned as claim_ok's base."""
    quick_lane.take_place(conn, job)
    return {**job, "place": PLACE}


def passing(conn: sqlite3.Connection, order: line.Line, job: dict[str, Any], place: Spot) -> None:
    """A quick job starting in a slot marks the long rows it passed that this node could have
    started there (`Spot.runs`: not sent elsewhere, not too big for it), and an upgrade of
    this node; each of them goes first among its level from now on."""
    if order.lane is None:
        return
    mine = [row for row in order.passed_by(job) if place.runs(row) or (
        row["kind"] == "upgrade" and row["pinned_worker"] == place.worker)]
    quick_lane.mark_passed(conn, mine, job["job_id"])
