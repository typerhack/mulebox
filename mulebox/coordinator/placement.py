"""Where jobs go: one order of nodes per system (design.md, Nodes in other places, Where jobs go;
M27.11, step 4). A job goes to the first node in its system's order that can run it; a later node
takes it when those before it cannot start it within that node's wait (node_choice.py).

- The owner's order is kept per system (`placement`, a table an older mulebox ignores). A node it
  does not name comes after the nodes of its kind it does: one at home after the last home node,
  one in another place at the end. One that is gone is passed over.
- A step is kept with whether its node was at home then. A name that comes back as the other kind
  has no place of its own any more: a home node paired again elsewhere starts at the end.
- With none set, the order is made from the nodes' `priority` (preferred, normal, fallback), then
  the nodes in other places. Home nodes of one priority then stay equals, as before the order:
  the branch's node or the one with more room goes first.
- Wait: `HOME_WAIT_S` between home nodes, `FAR_WAIT_S` before a node in another place.
- `loosens` says whether a change sends more source away from home, which takes the 2FA code
  (placement_api.py).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from mulebox.common import node_settings as ns
from mulebox.common import systems

HOME_WAIT_S = 30.0
FAR_WAIT_S = 300.0
MAX_WAIT_S = 24 * 3600.0
TABLE = """
CREATE TABLE IF NOT EXISTS placement (
    system TEXT PRIMARY KEY,
    steps TEXT NOT NULL,
    by TEXT,
    at REAL NOT NULL
)
"""


@dataclass(frozen=True)
class Step:
    worker: str
    wait_s: float  # how long a job is left to the nodes before this one
    far: bool = False


@dataclass(frozen=True)
class Order:
    system: str
    steps: tuple[Step, ...]
    chosen: bool = False  # the owner's; else made from the priorities

    def before(self, worker: str) -> tuple[Step, ...]:
        names = [s.worker for s in self.steps]
        return self.steps[:names.index(worker)] if worker in names else ()

    def step(self, worker: str) -> Step | None:
        return next((s for s in self.steps if s.worker == worker), None)


Kept = list[tuple[str, float, bool]]  # the owner's steps: node, wait, in another place


def gone(row: dict[str, Any], now: float, wait_s: float = FAR_WAIT_S) -> bool:
    """Whether a home node has been silent too long to leave a job to; a restart, an upgrade or a
    short network gap is no reason to send work away."""
    return now - (row.get("last_seen") or now) > wait_s


def saved(conn: sqlite3.Connection, system: str) -> Kept | None:
    row = conn.execute("SELECT steps FROM placement WHERE system = ?", (system,)).fetchone()
    return None if row is None else [
        # 1.168.0 kept no kind: such a node is taken as one at home, so a far one starts last
        (str(step[0]), float(step[1]), bool(step[2]) if len(step) > 2 else False)
        for step in json.loads(row["steps"])]


def save(conn: sqlite3.Connection, system: str, steps: Kept | None,
         by: str | None, now: float) -> None:
    if steps is None:
        conn.execute("DELETE FROM placement WHERE system = ?", (system,))
    else:
        conn.execute("INSERT OR REPLACE INTO placement (system, steps, by, at) VALUES (?, ?, ?, ?)",
                     (system, json.dumps(steps), by, now))


def system_of(row: dict[str, Any]) -> str:
    """A `workers` row's system; one too old to say counts as systems.inferred has it."""
    return systems.MACOS if systems.MACOS in systems.inferred(row["capabilities"]) \
        else systems.LINUX


def resolve(system: str, rows: list[dict[str, Any]], far: set[str] | frozenset[str],
            kept: Kept | None) -> Order:
    """The order in force for `system`, over the `workers` rows known now."""
    mine = {r["worker"]: r for r in rows if system_of(r) == system}

    def rank(name: str) -> tuple[bool, int, str]:
        return (name in far, -ns.rank((mine[name].get("settings") or {}).get("priority")), name)

    def step(name: str, wait: float | None = None) -> Step:
        is_far = name in far
        return Step(name, (FAR_WAIT_S if is_far else HOME_WAIT_S) if wait is None else wait, is_far)
    steps = [step(name, wait) for name, wait, was_far in kept or []
             if name in mine and was_far == (name in far)]
    named = {s.worker for s in steps}
    for name in sorted(set(mine) - named, key=rank):
        at = len(steps)
        if name not in far:
            at = max((i + 1 for i, s in enumerate(steps) if not s.far), default=0)
        steps.insert(at, step(name))
    return Order(system, tuple(steps), kept is not None)


def orders(conn: sqlite3.Connection, rows: list[dict[str, Any]],
           far: set[str] | frozenset[str]) -> dict[str, Order]:
    return {system: resolve(system, rows, far, saved(conn, system)) for system in systems.SYSTEMS}


def ahead(found: dict[str, Order], worker: str, far: bool) -> set[str]:
    """The nodes a job is left to before `worker` takes it: those before it in its order and, for
    a node in another place, home's nodes of the other systems, for a job that runs on any."""
    order = next((o for o in found.values() if o.step(worker)), None)
    if order is None:
        return set()
    names = {s.worker for s in order.before(worker)}
    if far:
        names |= {s.worker for o in found.values() if o is not order for s in o.steps if not s.far}
    return names


def loosens(old: Order, new: Order) -> list[str]:
    """The nodes in other places that `new` would send more jobs to than `old`: moved ahead of
    a home node, waiting less, or with a home node behind them left waiting longer."""
    out = []
    for step in (s for s in new.steps if s.far):
        was = old.step(step.worker)
        if was is None:
            continue  # known to neither before: resolve puts it last by itself
        home_before = {s.worker for s in old.before(step.worker) if not s.far}
        home_now = {s.worker for s in new.before(step.worker) if not s.far}
        after = [s for s in new.steps if not s.far and s.worker not in home_now]
        slower = any((o := old.step(s.worker)) is not None and s.wait_s > o.wait_s for s in after)
        if home_before - home_now or step.wait_s < was.wait_s or slower:
            out.append(step.worker)
    return out
