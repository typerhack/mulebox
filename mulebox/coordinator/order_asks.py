"""An agent's suggestion to change a system's order of nodes, and the owner's answer (design.md,
Where jobs go; M27.11, step 5). The `placement` request's `suggest`, `approve` and `decline`.

One suggestion per system, the last one made, kept in `meta` until another takes its place, so the
agent hears what became of it (`suggested` in the request's answer): `waiting`, `approved`,
`applied`, `declined`, or `overtaken` once the order it was made from changed. Under the Agents
option (setting_asks.py) "ask", as installed, it waits for the owner; "allow" applies it at once,
but never one that sends more source away from home: that takes the owner's code, so it waits.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import systems
from mulebox.coordinator import far_nodes, pause_notes, placement, workers
from mulebox.coordinator.errors import BadRequest, Conflict
from mulebox.coordinator.placement import Order

WAITING, APPROVED, APPLIED, DECLINED, OVERTAKEN = (
    "waiting", "approved", "applied", "declined", "overtaken")
DECLINED_S = 7 * 86400.0  # how long the same suggestion is not taken again
_KEY = "order-suggestion:"


def plain(order: Order) -> list[list[Any]]:
    return [[s.worker, s.wait_s] for s in order.steps]


def read(conn: sqlite3.Connection, system: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_KEY + system,)).fetchone()
    return None if row is None else json.loads(row[0])


def write(conn: sqlite3.Connection, system: str, found: dict[str, Any]) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_KEY + system, json.dumps(found, sort_keys=True)))


def keep(conn: sqlite3.Connection, old: Order, new: Order, body: dict[str, Any], origin: str,
         now: float) -> dict[str, Any]:
    """Keep the change from `old` to `new` as a suggestion that waits."""
    by, why = pause_notes.clean_by(body.get("by")), pause_notes.clean_why(body.get("why"))
    if not why:
        raise BadRequest("say why, in a sentence your user reads", error_code="node.why_needed")
    if plain(old) == plain(new):
        raise BadRequest(f"that is the order {old.system} jobs go by already")
    had = read(conn, old.system)
    if had and had["state"] == DECLINED and now - had["answered_at"] < DECLINED_S \
            and (had["base"], had["steps"]) == (plain(old), plain(new)):
        raise BadRequest("your user declined this change; do not ask again unless they bring it up")
    found = {"system": old.system, "state": WAITING, "base": plain(old), "steps": plain(new),
             "why": why, "by": by, "origin": origin, "at": now}
    write(conn, old.system, found)
    return found


def to_answer(conn: sqlite3.Connection, system: str, order: Order, at: Any) -> dict[str, Any]:
    """The suggestion that waits, made `at`, for the order as it is now; Conflict otherwise."""
    found = read(conn, system)
    if found is None or found["state"] != WAITING:
        raise Conflict(f"no suggestion for {system} jobs waits for an answer")
    if at is not None and at != found["at"]:
        raise Conflict("another change was suggested since; look at it again")
    if found["base"] != plain(order):
        raise Conflict("the order changed since this was suggested, so it no longer fits")
    return found


def answered(conn: sqlite3.Connection, found: dict[str, Any], state: str, now: float) -> None:
    write(conn, found["system"], {**found, "state": state, "answered_at": now})


def shown(conn: sqlite3.Connection, orders: dict[str, Order]) -> dict[str, dict[str, Any]]:
    """The last suggestion of each system, with whether approving it takes the code."""
    out = {}
    for system, order in orders.items():
        if (found := read(conn, system)) is None:
            continue
        if found["state"] == WAITING and found["base"] != plain(order):
            found = {**found, "state": OVERTAKEN}
        far = {s.worker for s in order.steps if s.far}
        found["steps"] = [{"node": n, "wait_s": w, "far": n in far} for n, w in found["steps"]]
        if found["state"] == WAITING:
            new = Order(system, tuple(placement.Step(s["node"], s["wait_s"], s["far"])
                                      for s in found["steps"]))
            found["code"] = bool(placement.loosens(order, new))
        out[system] = found
    return out


def live(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """For the dashboard's machines panel: the suggestions that wait for the owner."""
    if not any(read(conn, system) for system in systems.SYSTEMS):
        return []
    orders = placement.orders(conn, workers.listing(conn), frozenset(far_nodes.allowed(conn)))
    return [{**found, "now": [{"node": s.worker, "wait_s": s.wait_s, "far": s.far}
                              for s in orders[system].steps]}
            for system, found in shown(conn, orders).items() if found["state"] == WAITING]
