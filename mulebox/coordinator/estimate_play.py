"""The line played in its order, for the start estimate (start_estimate.py; design.md, When a
waiting job starts).

`play` is pure: each waiting row, in line order, takes the first slot to come free for it. It knows
nothing of project folders or light places. The claim's own question, when a job left to other
nodes would start there (node_choice.py), is answered by it alone; what people are told is played by
time (estimate_time.py), which places its rows with `Placing` too.
"""

from __future__ import annotations

import math
from typing import Any

from mulebox.coordinator import estimate_room, groups
from mulebox.coordinator.estimate_parts import (Folder, Folders, Guess, Held, Light, Node, Plan,
                                                all_free, earliest, hold, nodes_for, sent_to,
                                                stopped)

HOLD_KIND = "hold"  # queue.HOLD_KIND
Row = dict[str, Any]


def play(nodes: list[Node], rows: list[Row], lengths: dict[str, float | None], now: float,
         on_hold: Held = frozenset(), paused: Held = frozenset()) -> dict[str, Guess]:
    """Each waiting row's start and end, on copies of `nodes`. A hold waiting in line is left
    out: it has no length to play."""
    line = Placing([n.copy() for n in nodes], lengths, now)
    for row in line.playable(rows, on_hold, paused):
        plan = line.plan(row)
        if plan is None:
            line.out[row["job_id"]].why_none = NO_NODE
        else:
            line.put(row, plan)
    return line.out


NO_NODE = "no node that could run it is up"


class Placing:
    """The nodes as rows take their places on them, and each row's guess."""

    def __init__(self, nodes: list[Node], lengths: dict[str, float | None], now: float,
                 light: Light | None = None) -> None:
        self.nodes, self.lengths, self.now = nodes, lengths, now
        self.light = light or Light()
        self.folders: Folders = {}  # kept, never asked here
        self.out: dict[str, Guess] = {}

    def playable(self, rows: list[Row], on_hold: Held, paused: Held) -> list[Row]:
        """The rows to play, each with an empty guess; one that is stopped says so."""
        found = []
        for row in rows:
            if row["kind"] == HOLD_KIND:
                continue
            guess = self.out[row["job_id"]] = Guess()
            if stopped(row, on_hold, paused):
                guess.why_none = "paused"
            else:
                found.append(row)
        return found

    def plan(self, row: Row) -> Plan | None:
        """Where the row would start with everything placed so far; None with no node for it."""
        fit, not_before = sent_to(nodes_for(row, self.nodes), row, self.now)
        found = earliest(fit)
        if found is None:
            return None
        node, slot = found
        if row["kind"] == "upgrade":
            start, blockers = all_free(node.slots, self.now)
        else:
            node, slot, start, blockers = estimate_room.place(fit, node, slot, row, self.now)
        if start is not None:
            start = max(start, not_before)
        return Plan(start, blockers, node, slot)

    def put(self, row: Row, plan: Plan) -> None:
        """The row takes the slot, or the light place, of its plan."""
        job_id, length = row["job_id"], self.lengths.get(row["job_id"])
        guess = self.out[job_id]
        guess.start, guess.unknown_ahead, guess.after = plan.start, plan.blockers, plan.after
        guess.end = None if plan.start is None or length is None else plan.start + length
        if row["kind"] == "job":
            unknown = plan.blockers[0] if plan.start is None and plan.blockers else job_id
            self.folders[groups.folder_key(row)] = Folder(
                job_id, guess.end, unknown if guess.end is None else None)
        guess.late = plan.late if plan.after is None else None
        node, slot = plan.node, plan.slot
        if plan.place is not None:
            self.light.free[plan.place] = (guess.end, job_id)
            if node is not None and row.get("boost"):  # nothing starts beside it
                hold(node, [], guess.end, job_id, whole=True)
            return
        assert node is not None and slot is not None
        upgrade = row["kind"] == "upgrade"
        hold(node, node.slots if upgrade else [slot], guess.end, job_id,
             whole=upgrade or bool(row.get("boost")))
        if plan.start is None:
            if node.budget is not None:  # it keeps the node's room, for a time not known
                node.floor, node.floor_by = math.inf, job_id
            return
        guess.node = node.name
        node.floor = max(node.floor, plan.start)
        slot.size = row.get("size") or None
