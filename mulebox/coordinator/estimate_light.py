"""When a waiting light job starts (start_estimate.py, light_place.py): it takes no slot, so the
line is not played for it. It starts when its node's light place comes free, one after another."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import light_place, light_runs, light_state, queue, sizes, workers

Starts = dict[str, tuple[float | None, str | None]]  # job -> start (None: not known), who it is after


def starts(conn: sqlite3.Connection, rows: list[dict[str, Any]], nodes: list[Any],
           lengths: dict[str, float | None], now: float) -> Starts:
    """The rows that will start in a light place, in line order; every other row is left out and
    played against the slots. `nodes`: start_estimate.Node."""
    chosen = light_state.choices(conn)
    names, held = set(chosen["jobs"]), light_state.places(conn)
    memory: dict[str, float | None] = {}  # what a job starting now could hold
    free: dict[str, tuple[float | None, str | None]] = {}
    for node in nodes:
        if (node.name in chosen["nodes"] and light_place.can(node.offers) and not node.out
                and node.projects is None and not light_place.left_on(conn, node.name)
                and not queue.held_slots(conn, node.name) and not queue.boosted_on(conn, node.name)):
            entry = held.get(node.name)
            memory[node.name] = sizes.memory_left(conn, workers.get(conn, node.name) or {})
            free[node.name] = (now, None) if entry is None else (
                max(now, entry["started_at"] + entry["usual_s"]) if entry.get("usual_s") else None,
                entry["job_id"])
    out: Starts = {}
    if not names or not free:
        return out
    by_name = {node.name: node for node in nodes}
    for row in rows:
        if (row["kind"] not in ("job", "runner") or row.get("boost") or row.get("paused")
                or light_state.name_of(row) not in names):
            continue
        verdict = light_runs.judge(conn, row)
        if not verdict["light"]:
            continue
        mine = [name for name in free if row.get("pinned_worker") in (None, name)
                and (row["kind"] != "job" or set(row["needs"]) <= by_name[name].offers)
                and memory[name] is not None and verdict["memory"] <= memory[name]
                and not (by_name[name].dev and row.get("pinned_worker") != name)]
        if not mine:
            continue
        name = min(mine, key=lambda n: (free[n][0] is None, free[n][0] or 0.0))
        out[row["job_id"]] = free[name]
        start, length = free[name][0], lengths.get(row["job_id"])
        free[name] = (None if start is None or length is None else start + length, row["job_id"])
    return out
