"""What the line played by time (estimate_time.py) reads before it and says after it: the nodes each
row goes to, as the order of nodes and picks have it (estimate_where.py), read from the line played
in its order; and, of the rows no known time starts, who makes their start unknown."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mulebox.coordinator import groups
from mulebox.coordinator.estimate_parts import Guess, Plan, nodes_for, sent_to
from mulebox.coordinator.estimate_play import Placing, Row

Alike = tuple[Any, ...]  # what rows must share to start at the same moments
Lane = tuple[Alike, "groups.FolderKey | None"]


@dataclass
class Waiting:
    row: Row
    names: list[str]  # every node that could run it
    lane: Lane
    since: float


def unknown(line: Placing, left: dict[int, Waiting]) -> None:
    """The rows left, in line order: each names who makes its start unknown."""
    stuck: list[tuple[Waiting, list[str]]] = []
    first: dict[str, str] = {}  # node: the first row left that could run there
    seen: dict[str, str] = {}  # the same, those only waiting for a folder too
    for waiting in left.values():
        row, guess = waiting.row, line.out[waiting.row["job_id"]]
        folder = groups.held_by(row, line.folders)
        if folder is not None and folder.free_at is None:
            guess.unknown_ahead = [folder.blocker or folder.job_id]
            stuck.append((waiting, guess.unknown_ahead))
            for name in waiting.names:
                seen.setdefault(name, row["job_id"])
            continue
        plan = line.plan(row)
        assert plan is not None  # a node for it was found
        if plan.start is not None:  # a slot is free, its room kept for a row ahead
            plan.start = None
            by = first if any(n in first for n in waiting.names) else seen
            plan.blockers = list(dict.fromkeys(by[n] for n in waiting.names if n in by))
        for name in waiting.names:
            first.setdefault(name, row["job_id"])
        free, by = line.light.free.get(waiting.names[0], (0.0, None))
        if row["kind"] == "upgrade" and free is None and by:  # it waits for the light job too
            plan.blockers = list(dict.fromkeys([*plan.blockers, by]))
        if row["kind"] == "upgrade":  # it waits for the rows ahead, whatever slot is free
            behind = [b for w, found in stuck if waiting.names[0] in w.names for b in found]
            if behind:
                plan.blockers = list(dict.fromkeys(behind))
        elif plan.start is None and (places := waiting.lane[0][3]):
            holder = line.light.free[places[0]][1]
            plan = Plan(None, [holder] if holder else plan.blockers, place=places[0])
        line.put(row, plan)


def sent(line: Placing, rows: list[Row]) -> dict[str, tuple[list[str], float]]:
    """The nodes each row goes to and from when, where nodes have an order or a row a pick."""
    if not (any(n.projects is not None or n.before for n in line.nodes)
            or any(row.get("prefer") for row in rows)):
        return {}
    trial = Placing([n.copy() for n in line.nodes], line.lengths, line.now)
    out = {}
    for row in rows:
        fit, since = sent_to(nodes_for(row, trial.nodes), row, line.now)
        out[row["job_id"]] = ([n.name for n in fit], since)
        trial.out[row["job_id"]] = Guess()
        if (plan := trial.plan(row)) is not None:
            trial.put(row, plan)
    return out
