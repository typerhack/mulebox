"""When each waiting job starts and ends, and what would change it (design.md, When a waiting job
starts, M16.13).

The line is played forward slot by slot, as the coordinator would grant it: each slot of a node is
free when its running job is due to end (its start plus its usual length, or now when past it); a
waiting row, in line order, takes the first slot to come free on a node that could run it and
holds it for its usual length. A row with no usual length ends nothing that can be known, and the
rows that could only start after it get no start: `unknown_ahead` names who. A hold or an
upgrade on a node takes its slots (a hold's all for 0) until it ends; a boosted job, in a quick
place or not, keeps the node from new jobs. Holds waiting in line are left out. Sizes, the quick
place for a waiting job and the cluster's limit are not played: an estimate is about, never a
promise.
On a node of known size a row also waits until its size fits beside what still runs there, and
no row behind it starts there first (estimate_room.py). A project's folder holds one job at a
time: a row whose folder is held waits for that job's end, and rows behind it may start meanwhile
(estimate_time.py). A claim's own question (`starts_on`) is played without folders, as they are asked
of the job before it (queue.py), and never differs for what people are told.

`play` is pure (tests drive it); `read_nodes`, estimate_folder.py and estimate_light.py build its
input from the store in one read transaction.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from mulebox.coordinator import (ahead, beside, estimate_folder, estimate_light, far_nodes, health, holds,
                                 line, picks, placement, project_pause, run_limits, sizes, usual,
                                 workers)
from mulebox.coordinator import store as st
from mulebox.coordinator.estimate_choices import choices, likely_cancelled
from mulebox.coordinator.estimate_parts import Guess, Held, Node, Slot, hold, stopped
from mulebox.coordinator.estimate_play import play
from mulebox.coordinator.estimate_time import by_time
from mulebox.coordinator.queue import HOLD_KIND
from mulebox.coordinator.store import ACTIVE_STATES

__all__ = ["Guess", "Node", "Slot", "by_time", "choices", "estimates", "field_of", "for_line", "lengths_of",
           "likely_cancelled", "play", "read_nodes", "starts_on", "with_picks"]
_log = logging.getLogger(__name__)
FAR_S = 15 * 60  # a start this far off gets its choices said (the skill, the CLI)
_ACTIVE = "state IN ({})".format(", ".join(f"'{s.value}'" for s in ACTIVE_STATES))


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
            until = _running_slot(boosted, known.get(boosted["job_id"]), now).free_at
            hold(node, [], until, boosted["job_id"], whole=True, late=until == now)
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
        hold(node, taken, slot.free_at, job["job_id"], whole, late=slot.free_at == now)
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
    folders = estimate_folder.read(conn, now)
    light = estimate_light.read(conn, [r for r in rows if not stopped(r, on_hold, paused)], nodes,
                                now)
    guesses = by_time(nodes, rows, lengths, now, on_hold, paused, folders, light)
    out = {}
    getting = ahead.for_rows(conn, rows)
    for row in rows:
        if (getting.get(row["job_id"]) or {}).get("state") in (ahead.DOWNLOADING, ahead.TURN):
            continue  # when a download ends is not known, so neither is its start
        guess = guesses.get(row["job_id"])
        if guess is None:  # a hold waiting in line
            continue
        body = guess.body(now)
        if guess.node and row["kind"] == "job" and sum(not n.dev for n in nodes) > 1:
            body["node"] = guess.node
        far = guess.start is None or guess.start - now >= FAR_S
        if far and guess.why_none is None:
            if found := choices(nodes, row, guess, now, folders):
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
