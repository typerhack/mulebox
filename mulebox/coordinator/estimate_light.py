"""When a waiting light job starts (start_estimate.py, light_place.py): it takes no slot, so the
line is not played for it. It starts when its node's light place comes free, one after another."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import light_place, light_state, queue, quick_place

Starts = dict[str, tuple[float | None, str | None]]  # job -> start (None: not known), who it is after


def starts(conn: sqlite3.Connection, rows: list[dict[str, Any]], nodes: list[Any],
           lengths: dict[str, float | None], now: float) -> Starts:
    """The rows that will start in a light place, in line order; every other row is left out and
    played against the slots. `nodes`: start_estimate.Node."""
    chosen = light_state.choices(conn)
    slots, held = set(chosen["slots"]), light_state.places(conn)
    spots: dict[str, quick_place.Spot] = {}
    free: dict[str, tuple[float | None, str | None]] = {}
    for node in nodes:
        if (node.name not in chosen["off"] and light_place.can(node.offers) and not node.out
                and node.projects is None and not light_place.left_on(conn, node.name)
                and not queue.held_slots(conn, node.name) and not queue.boosted_on(conn, node.name)):
            spot = quick_place.spot(conn, node.name, set(node.offers), set(), node.dev)
            if light_place.keeps_room(conn, rows, spot):
                continue  # the place opens once the big job there has started: not known when
            entry, spots[node.name] = held.get(node.name), spot
            free[node.name] = (now, None) if entry is None else (
                max(now, entry["started_at"] + entry["usual_s"]) if entry.get("usual_s") else None,
                entry["job_id"])
    out: Starts = {}
    if not free:
        return out
    for row in rows:
        if row.get("paused"):
            continue
        mine = [name for name in free if spots[name].runs(row)]
        verdict = light_place.fitting(conn, row, slots, max(
            (spots[name].memory or 0.0 for name in mine), default=None))
        if verdict is None:
            continue
        mine = [name for name in mine if verdict["memory"] <= (spots[name].memory or 0.0)]
        if not mine:
            continue
        name = min(mine, key=lambda n: (free[n][0] is None, free[n][0] or 0.0))
        out[row["job_id"]] = free[name]
        start, length = free[name][0], lengths.get(row["job_id"])
        free[name] = (None if start is None or length is None else start + length, row["job_id"])
    return out
