"""The light places and the waiting jobs that could take one, for the start estimate
(estimate_play.py, light_place.py): a light job that starts there takes no slot."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import light_place, light_state, queue, quick_place
from mulebox.coordinator.estimate_parts import Light, Node


def read(conn: sqlite3.Connection, rows: list[dict[str, Any]], nodes: list[Node],
         now: float) -> Light:
    """When each node's light place is free, and the places each light row of `rows` could take."""
    chosen = light_state.choices(conn)
    slots, held = set(chosen["slots"]), light_state.places(conn)
    spots: dict[str, quick_place.Spot] = {}
    out = Light()
    free = out.free
    for node in nodes:
        entry = held.get(node.name)
        if entry is not None:  # an upgrade waits for it, whether the place is open or not
            free[node.name] = (max(now, entry["started_at"] + entry["usual_s"])
                               if entry.get("usual_s") else None, entry["job_id"])
        if (node.name not in chosen["off"] and light_place.can(node.offers) and not node.out
                and node.projects is None and not light_place.left_on(conn, node.name)
                and not queue.held_slots(conn, node.name) and not queue.boosted_on(conn, node.name)):
            spot = quick_place.spot(conn, node.name, set(node.offers), set(), node.dev)
            if light_place.keeps_room(conn, rows, spot):
                continue  # the place opens once the big job there has started: not known when
            spots[node.name] = spot
            free.setdefault(node.name, (now, None))
    if not spots:
        return out
    for row in rows:
        if row.get("paused"):
            continue
        mine = [name for name in spots if spots[name].runs(row)]
        verdict = light_place.fitting(conn, row, slots, max(
            (spots[name].memory or 0.0 for name in mine), default=None))
        if verdict is None:
            continue
        mine = [name for name in mine if verdict["memory"] <= (spots[name].memory or 0.0)]
        if mine:
            out.able[row["job_id"]] = mine
    return out
