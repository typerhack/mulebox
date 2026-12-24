"""One extra place per node for one light job, beside its slots (docs/design.md, The light
place; M16.18).

Some jobs hold a slot for many minutes and use almost no cores, so others wait while the node
idles. A job or GitHub run whose own past runs say it is light (light_runs.py) starts in its
node's light place, also when a slot is free: a slot it does not need stays free for a job that
does. Nobody names jobs: mulebox decides, and a person only makes exceptions (light_state.py), a
node without the place or a job that always takes a slot.

It takes one job at a time, apart from the quick place, on a node whose jobs run in slices of
their own (so what it uses is known) and whose really free memory holds the most its last runs
held. Not on a node with a hold, beside a boosted job, or while room is kept there for a big
job. It goes in line order among the light rows that fit; a paused one, or one of a paused or
held project, is passed over. It takes no slot and none of the node's cores
(beside.py, sizes.running); an upgrade and a hold wait for it like for any job.

A run that turns out heavy is never stopped: it leaves the place and counts as a slot from then
on (`watch`, with each heartbeat), so nothing new starts until the node has room again. Agent
jobs need the worker's part, as the quick place does (worker/agent_place.py).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from mulebox.common import slices_feature
from mulebox.coordinator import (far_nodes, light_runs, light_state, line, quick_place,
                                 workers)
from mulebox.coordinator.quick_place import Spot

PLACE = "light"  # claim_ok's `place` for a job in the light place


def on(conn: sqlite3.Connection, worker: str) -> bool:
    """Whether `worker` can have the place and nobody switched it off."""
    known = workers.get(conn, worker)
    return (known is not None and can(set(known["capabilities"]))
            and worker not in light_state.choices(conn)["off"])


def can(have: set[str] | frozenset[str]) -> bool:
    """Whether a node can have the place: its jobs run in slices of their own."""
    return slices_feature.CAPABILITY in have


def nodes_on(conn: sqlite3.Connection) -> list[str]:
    """The nodes with a light place: every one that can have it and is not switched off. A node
    in another place has none."""
    off, far = light_state.choices(conn)["off"], far_nodes.allowed(conn)
    return [w["worker"] for w in workers.listing(conn) if w["worker"] not in off
            and w["worker"] not in far and can(set(w["capabilities"]))]


def left_on(conn: sqlite3.Connection, worker: str) -> bool:
    """Whether a run that left `worker`'s light place still runs there: the place stays its own
    until it ends, and with the slots full the node is one over them."""
    return worker in light_state.leavers(conn)


def _open(conn: sqlite3.Connection, order: line.Line, place: Spot) -> bool:
    if not on(conn, place.worker) or not can(place.have) or place.memory is None:
        return False
    if place.worker in light_state.places(conn) or left_on(conn, place.worker):
        return False
    return not keeps_room(conn, order.rows, place)


def keeps_room(conn: sqlite3.Connection, rows: list[dict[str, Any]], place: Spot) -> bool:
    """Whether the first row in line that needs a slot there is a big one: it waits for the node
    to empty. A light row its place cannot hold now needs a slot too."""
    slots = set(light_state.choices(conn)["slots"])
    for row in rows:
        if place.runs(row) and fitting(conn, row, slots, place.memory) is None:
            return not quick_place.small(place.budget, row.get("size") or None)
    return False


def fitting(conn: sqlite3.Connection, row: dict[str, Any], slots: set[light_state.Name],
            memory: float | None) -> dict[str, Any] | None:
    """The verdict of a light row whose runs' memory is free there, else None."""
    if memory is None or not light_state.may_be_light(row, slots):
        return None
    verdict = light_runs.judge(conn, row)
    return verdict if verdict["light"] and verdict["memory"] <= memory else None


def first(conn: sqlite3.Connection, order: line.Line, place: Spot,
          may_take: Callable[[dict[str, Any]], bool]
          ) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The first light row the node's place can take, with its verdict; None with none, or
    while the place is off, taken or shut."""
    if not _open(conn, order, place):
        return None
    slots = set(light_state.choices(conn)["slots"])
    for row in order.rows:
        # `may_take` last: it notes a job left for another node (node_choice.py), which only a
        # light one may be here.
        if (place.runs(row) and (verdict := fitting(conn, row, slots, place.memory))
                and may_take(row)):
            return row, verdict
    return None


def for_claim(conn: sqlite3.Connection, order: line.Line, place: Spot,
              may_take: Callable[[dict[str, Any]], bool],
              blocked: Callable[[dict[str, Any]], bool]
              ) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The agent job the node takes into its light place, with its verdict. The caller has
    checked that no hold or boosted job is on it."""
    found = first(conn, order, place, lambda r: r["kind"] == "runner" or may_take(r))
    if found is None or found[0]["kind"] != "job" or blocked(found[0]):
        return None  # a GitHub run that fits is first: its grant takes the place
    return found


def for_grant(conn: sqlite3.Connection, job: dict[str, Any], order: line.Line,
              place: Spot) -> dict[str, Any] | None:
    """The verdict of a GitHub run that takes its node's light place now, or None. A run does not
    wait for an agent job ahead: an older worker never asks for the place."""
    found = first(conn, order, place, lambda r: r["kind"] == "runner")
    return found[1] if found is not None and found[0]["job_id"] == job["job_id"] else None


def take(conn: sqlite3.Connection, job: dict[str, Any], verdict: dict[str, Any]) -> dict[str, Any]:
    """`job`, just started, holds its node's light place; returned as claim_ok's base."""
    light_state.take(conn, job, verdict)
    return {**job, "place": PLACE}


def watch(conn: sqlite3.Connection, job: dict[str, Any], usage: dict[str, Any] | None) -> None:
    """After a heartbeat's figures: a run that is not light after all leaves the place."""
    if not usage or not job.get("worker"):
        return
    entry = light_state.places(conn).get(job["worker"])
    if entry is None or entry["job_id"] != job["job_id"]:
        return
    # A runner supervisor that restarted counts from nothing again: what the run used before
    # still counts.
    before, base = (job.get("usage") or {}).get("cpu_s") or 0.0, entry.get("cpu_before") or 0.0
    if (usage.get("cpu_s") or 0.0) < before:
        base += before
        light_state.note(conn, job, cpu_before=round(base, 1))
    why = light_runs.heavy({**usage, "cpu_s": (usage.get("cpu_s") or 0.0) + base},
                           entry.get("usual_s"))
    if why is not None:
        light_state.leave(conn, job, why)


def turned(conn: sqlite3.Connection, worker: str) -> int:
    """The agent jobs on `worker` that left its light place and count as slots now. The worker
    still counts them beside its slots, so its word on free slots is too high by as many."""
    ids = [job_id for job_id, entry in light_state.left(conn).items() if entry["worker"] == worker]
    if not ids:
        return 0
    return conn.execute("SELECT COUNT(*) FROM jobs WHERE kind = 'job' AND job_id IN "
                        f"({', '.join('?' * len(ids))})", ids).fetchone()[0]
