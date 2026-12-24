"""When each waiting job starts and ends, and what would change it (design.md, When a waiting job
starts, M16.13).

The line is played forward slot by slot, as the coordinator would grant it: each slot of a node is
free when its running job is due to end (its start plus its usual length, or now when past it); a
waiting row, in line order, takes the first slot to come free on a node that could run it and
holds it for its usual length. A row with no usual length ends nothing that can be known, and the
rows that could only start after it get no start: `unknown_ahead` names who. A hold or an
upgrade on a node takes its slots (a hold's all for 0) until it ends; a boosted job, in a quick
place or not, keeps the node from new jobs. Holds waiting in line are left out. Sizes, the quick
place, the cluster's limit and branch locks are not played: an estimate is about, never a promise.
On a node of known size a row also waits until its size fits beside what still runs there, and
no row behind it starts there first (estimate_room.py).

`play` is pure (tests drive it); `read` builds its input from the store in one read transaction.
"""

from __future__ import annotations

import logging
import math
import sqlite3
from dataclasses import dataclass, field, replace
from typing import Any

from mulebox.common.job_size import Budget, Size
from mulebox.coordinator import (beside, estimate_light, estimate_room, estimate_where, far_nodes, health, holds, line,
                                 picks, placement, project_pause,
                                 run_limits, sizes, usual, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator.queue import HOLD_KIND
from mulebox.coordinator.store import ACTIVE_STATES

_log = logging.getLogger(__name__)
MAX_UNKNOWN = 3  # job ids named in `unknown_ahead`
FAR_S = 15 * 60  # a start this far off gets its choices said (the skill, the CLI)
Held = set[str] | frozenset[str]  # projects paused or held: their jobs start only when let go
_ACTIVE = "state IN ({})".format(", ".join(f"'{s.value}'" for s in ACTIVE_STATES))


@dataclass
class Slot:
    free_at: float | None  # None: when it comes free is not known
    blocker: str | None = None  # the job it waits for when that is not known
    size: Size | None = None  # the size of the job holding it, None for a slot's share


@dataclass
class Node:
    name: str
    offers: frozenset[str]
    slots: list[Slot]
    dev: bool = False  # takes only the jobs sent to it
    budget: Budget | None = None  # its size, when it reported one (sizes.py)
    floor: float = 0.0  # no row starts here before the last one placed (estimate_room.py)
    projects: frozenset[str] | None = None  # the only ones a node in another place may run
    out: bool = False  # resting, paused, or silent too long for a job to be left to it
    wait_s: float = placement.FAR_WAIT_S  # how long a row is left to those before it
    before: frozenset[str] | None = None  # the nodes a row is left to first; None: home's, if far
    floor_by: str | None = None  # the row whose start is not known, when `floor` is infinite

    def copy(self) -> Node:
        return replace(self, slots=[replace(s) for s in self.slots])


@dataclass
class Guess:
    start: float | None = None
    end: float | None = None
    unknown_ahead: list[str] = field(default_factory=list)
    why_none: str | None = None  # paused, no node
    node: str | None = None  # where it would most likely run

    def body(self, now: float) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.start is not None:
            out["start_s"] = round(max(0.0, self.start - now))
        if self.end is not None:
            out["end_s"] = round(max(0.0, self.end - now))
        if self.unknown_ahead:
            out["unknown_ahead"] = self.unknown_ahead[:MAX_UNKNOWN]
        if self.why_none:
            out["none"] = self.why_none
        return out


def _nodes_for(row: dict[str, Any], nodes: list[Node]) -> list[Node]:
    pinned = row.get("pinned_worker")
    if row["kind"] != "job" or pinned:
        return [n for n in nodes if n.name == pinned
                and (row["kind"] != "job" or set(row["needs"]) <= n.offers)]
    return [n for n in nodes if not n.dev and set(row["needs"]) <= n.offers
            and (n.projects is None or row["project"] in n.projects)]


def _placed(fit: list[Node], row: dict[str, Any], now: float
            ) -> tuple[Node, Slot, float | None, list[str]] | None:
    """Where and when the row's size fits first among `fit` (estimate_room.py)."""
    found = _earliest(fit)
    return None if found is None else estimate_room.place(fit, *found, row, now)


def _sent_to(fit: list[Node], row: dict[str, Any], now: float) -> tuple[list[Node], float]:
    """`fit` as the order of nodes narrows it, with the time they take the row (estimate_where)."""
    if row["kind"] != "job" or row.get("pinned_worker") or len(fit) < 2:
        return fit, now
    return estimate_where.narrow(fit, row, lambda nodes: (
        found[2] if (found := _placed(nodes, row, now)) else None), now)


def _earliest(nodes: list[Node]) -> tuple[Node, Slot] | None:
    """The slot to come free first among `nodes`; one not known only when no slot is known."""
    best: tuple[Node, Slot] | None = None
    for node in nodes:
        for slot in node.slots:
            if best is None or _sooner(slot, best[1]):
                best = (node, slot)
    return best


def _sooner(a: Slot, b: Slot) -> bool:
    if a.free_at is None:
        return False
    return b.free_at is None or a.free_at < b.free_at


def _stopped(row: dict[str, Any], on_hold: Held, paused: Held) -> bool:
    """Paused itself, of a paused project, or an agent job of a held one (reservations.py)."""
    return bool(row.get("paused")) or row["project"] in paused or (
        row["kind"] == "job" and row["project"] in on_hold)


def play(nodes: list[Node], rows: list[dict[str, Any]], lengths: dict[str, float | None],
         now: float, on_hold: Held = frozenset(),
         paused: Held = frozenset()) -> dict[str, Guess]:
    """Each waiting row's start and end, in line order, on copies of `nodes`. A hold waiting
    in line is left out: it has no length to play."""
    nodes = [n.copy() for n in nodes]
    out: dict[str, Guess] = {}
    for row in rows:
        if row["kind"] == HOLD_KIND:
            continue
        guess = out[row["job_id"]] = Guess()
        if _stopped(row, on_hold, paused):
            guess.why_none = "paused"
            continue
        fit, not_before = _sent_to(_nodes_for(row, nodes), row, now)
        found = _earliest(fit)
        if found is None:
            guess.why_none = "no node that could run it is up"
            continue
        node, slot = found
        length = lengths.get(row["job_id"])
        whole = row["kind"] == "upgrade" or bool(row.get("boost"))
        if row["kind"] == "upgrade":
            taken = node.slots
            start, blockers = _start(taken, now)
        else:
            node, slot, start, blockers = estimate_room.place(fit, node, slot, row, now)
            taken = [slot]
        if start is None:
            guess.unknown_ahead = blockers
            _hold(node, taken, None, row["job_id"], whole)
            if node.budget is not None:  # it keeps the node's room, for a time not known
                node.floor, node.floor_by = math.inf, row["job_id"]
            continue
        guess.start = start = max(start, not_before)
        guess.node = node.name
        guess.end = start + length if length is not None else None
        _hold(node, taken, guess.end, row["job_id"], whole)
        node.floor = max(node.floor, start)
        slot.size = row.get("size") or None
    return out


def _start(slots: list[Slot], now: float) -> tuple[float | None, list[str]]:
    """When all of `slots` are free, or None and the jobs that make it unknown."""
    blockers = [s.blocker for s in slots if s.free_at is None and s.blocker]
    if any(s.free_at is None for s in slots):
        return None, list(dict.fromkeys(blockers))
    return max(now, *(s.free_at for s in slots if s.free_at is not None)), []


def _hold(node: Node, taken: list[Slot], end: float | None, job_id: str, whole: bool) -> None:
    """The row holds its slots to `end`; a boosted row or an upgrade keeps the node to itself."""
    for slot in node.slots if whole else taken:
        if end is None:
            slot.free_at, slot.blocker = None, job_id
        elif slot.free_at is not None:
            slot.free_at = max(slot.free_at, end)


def boosted_start(nodes: list[Node], job: dict[str, Any], now: float) -> float | None:
    """The start `job` would get boosted: first in line, so the first slot to come free on a
    node that could run it as the nodes are now (boosted jobs go before others, the coordinator's
    order). As a job ahead keeps none of it, one look at the nodes, whatever the line's length."""
    found = _earliest(_nodes_for(job, nodes))
    if found is None or found[1].free_at is None:
        return None
    return max(now, found[1].free_at)


def choices(nodes: list[Node], job: dict[str, Any], guess: Guess,
            now: float) -> list[dict[str, Any]]:
    """What would bring `job` forward, each with the start it would give when known."""
    out: list[dict[str, Any]] = []
    if job["kind"] in ("job", "runner") and not job.get("boost") and guess.why_none is None:
        start = boosted_start(nodes, job, now)
        if start is not None and (guess.start is None or start < guess.start - 60):
            out.append({"kind": "boost", "start_s": round(max(0.0, start - now))})
    if job["kind"] == "job" and job.get("pinned_worker"):
        for node in nodes:
            if (node.name != job["pinned_worker"] and set(job["needs"]) <= node.offers
                    and (node.projects is None or job["project"] in node.projects)
                    and any(s.free_at is not None and s.free_at <= now for s in node.slots)):
                out.append({"kind": "elsewhere", "node": node.name, "start_s": 0})
    if job["kind"] == "runner":
        out.append({"kind": "github"})
    return out


def likely_cancelled(job: dict[str, Any], guess: Guess) -> bool:
    """A GitHub run whose estimated end passes its time limit, counted from when it was sent."""
    limit = job.get("github_timeout_min")
    if job["kind"] != "runner" or not limit or guess.end is None:
        return False
    return guess.end - job["created_at"] > limit * 60


def read_nodes(conn: sqlite3.Connection, now: float, cluster_slots: int) -> list[Node]:
    """The nodes as the line sees them: a slot of a node offline, draining or resting is never
    free; a running job's slot is free at its start plus its usual length; a hold takes its
    slots, or the node for 0, with no known end; an upgrade installing takes the node."""
    active = st.select_jobs(conn, f"{_ACTIVE} AND worker IS NOT NULL")
    placed = beside.placed(conn)  # a job beside the slots holds none, but its boost counts
    known = usual.lengths(conn, active)
    far = far_nodes.allowed(conn)
    nodes = []
    listed = workers.listing(conn)
    orders = placement.orders(conn, listed, frozenset(far))
    steps = {s.worker: (s, order) for order in orders.values() for s in order.steps}
    for row in listed:
        step, order = steps.get(row["worker"], (placement.Step(row["worker"], 0.0), None))
        up = (workers.is_online(row, now) and not row.get("draining")
              and not health.resting(row))
        total = row["slots"] or cluster_slots
        mine = [r for r in active if r["worker"] == row["worker"]]
        node = Node(row["worker"], frozenset(health.offers(row)),
                    [Slot(now if up else None) for _ in range(total)], workers.is_dev(row),
                    sizes.budget_of(row), projects=far.get(row["worker"]),
                    out=bool(health.resting(row) or placement.gone(row, now)
                             or row.get("draining")),
                    wait_s=step.wait_s, before=(
                        frozenset(placement.ahead(orders, step.worker, step.far))
                        if order is not None and (order.chosen or step.far) else None))
        if up:
            _take(node, [r for r in mine if r["job_id"] not in placed], known, now)
        else:
            for slot, r in zip(node.slots, mine):
                slot.blocker = r["job_id"]
        for boosted in (r for r in mine if r.get("boost")):
            _hold(node, [], _running_slot(boosted, known.get(boosted["job_id"]), now).free_at,
                  boosted["job_id"], whole=True)
        nodes.append(node)
    return nodes


def _take(node: Node, mine: list[dict[str, Any]], known: dict[str, float | None],
          now: float) -> None:
    """The node's running work takes its slots: an upgrade or a hold of 0 all of them."""
    free = iter(node.slots)
    for job in mine:
        slot = _running_slot(job, None if job["kind"] == HOLD_KIND else
                             known.get(job["job_id"]), now)
        whole = job["kind"] == "upgrade" or (
            job["kind"] == HOLD_KIND and not job.get("hold_slots"))
        count = len(node.slots) if whole else int(job.get("hold_slots") or 0) or 1
        taken = node.slots if whole else [s for _, s in zip(range(count), free)]
        _hold(node, taken, slot.free_at, job["job_id"], whole)
        for each in taken if job["kind"] in ("job", "runner") else []:
            each.size = job.get("size") or None


def _running_slot(job: dict[str, Any], length: float | None, now: float) -> Slot:
    """A job still starting (claimed, its run not begun) counts from now."""
    if length is None:
        return Slot(None, job["job_id"])
    return Slot(max(now, (job.get("started_at") or now) + length))


def with_picks(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows with the node picked for each to go to first (`prefer`, picks.py)."""
    found = picks.preferred(conn)
    return [{**row, "prefer": found[row["job_id"]][0],
             "prefer_since": found[row["job_id"]][1]} if row["job_id"] in found else row
            for row in rows]


def lengths_of(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, float | None]:
    """Usual lengths for the waiting rows, from at least `usual.MIN_RUNS` runs (upgrades: their
    node's own figure); None says not known."""
    out = usual.lengths(conn, rows)
    counts = usual.recent(conn, rows)
    for row in rows:
        if row["kind"] != "upgrade" and len(counts.get(row["job_id"]) or []) < usual.MIN_RUNS:
            out[row["job_id"]] = None
    return out


def estimates(conn: sqlite3.Connection, order: line.Line, now: float, cluster_slots: int,
              on_hold: Held, paused: Held = frozenset()) -> dict[str, dict[str, Any]]:
    """`estimate` for every waiting row, keyed by job id (status and queue replies)."""
    nodes = read_nodes(conn, now, cluster_slots)
    rows = with_picks(conn, [run_limits.attach(conn, row) for row in order.rows])
    lengths = lengths_of(conn, rows)
    guesses = play(nodes, rows, lengths, now, on_hold, paused)
    # A light job that starts beside the slots before a slot is its takes none (light_place.py).
    light = {job_id: found for job_id, found in estimate_light.starts(
        conn, [r for r in rows if not _stopped(r, on_hold, paused)], nodes, lengths, now).items()
        if guesses[job_id].start is None or (found[0] is not None
                                             and found[0] <= guesses[job_id].start)}
    if light:
        guesses = play(nodes, [r for r in rows if r["job_id"] not in light], lengths, now,
                       on_hold, paused)
    for job_id, (start, after) in light.items():
        length = lengths.get(job_id)
        guesses[job_id] = Guess(start, None if start is None or length is None else start + length,
                                [after] if start is None and after else [])
    out = {}
    for row in rows:
        guess = guesses.get(row["job_id"])
        if guess is None:  # a hold waiting in line
            continue
        body = guess.body(now)
        if guess.node and row["kind"] == "job" and sum(not n.dev for n in nodes) > 1:
            body["node"] = guess.node
        far = guess.start is None or guess.start - now >= FAR_S
        if far and guess.why_none is None:
            if found := choices(nodes, row, guess, now):
                body["choices"] = found
        if likely_cancelled(row, guess):
            body["likely_cancelled"] = True
        out[row["job_id"]] = body
    return out


def starts_on(conn: sqlite3.Connection, names: set[str], now: float) -> dict[str, float | None]:
    """When each waiting job would start with the nodes `names` alone; None when not known. A
    failure reads as nothing known (node_choice.py then waits its full wait)."""
    try:
        nodes = [n for n in read_nodes(conn, now, 1) if n.name in names]
        rows = with_picks(conn, [run_limits.attach(conn, r) for r in line.read(conn, now).rows])
        found = play(nodes, rows, lengths_of(conn, rows), now, holds.held(conn, now),
                     set(project_pause.paused(conn, now)))
    except Exception:  # noqa: BLE001 - a claim goes on without an estimate
        _log.exception("the start estimate failed for a claim")
        return {}
    return {job_id: guess.start for job_id, guess in found.items()}


def for_line(conn: sqlite3.Connection, order: line.Line, now: float,
             cluster_slots: int) -> dict[str, dict[str, Any]]:
    """`estimate` for each waiting row of `order`; nothing when no row waits. An estimate is
    about, never needed: one that fails is logged and left out, so `status` and `queue` answer."""
    if not order.rows:
        return {}
    try:
        return estimates(conn, order, now, cluster_slots, holds.held(conn, now),
                         set(project_pause.paused(conn, now)))
    except Exception:  # noqa: BLE001 - a reply without an estimate beats no reply
        _log.exception("the start estimate failed; replies go without it")
        return {}


def field_of(found: dict[str, dict[str, Any]], job: dict[str, Any]) -> dict[str, Any]:
    """`{"estimate": ...}` for a waiting job that has one, else nothing (a reply's field)."""
    body = found.get(job["job_id"])
    return {"estimate": body} if body else {}
