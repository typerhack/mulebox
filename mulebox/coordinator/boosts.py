"""How many boosted jobs a node runs at once (M16.16, design.md, How many boosts at once).

A boost gives a job the node first: while any boosted job runs there, the node starts no job
that is not boosted (queue.py, reservations.py). The node's `boosts` setting (1 by default, at
most its slots; common/node_settings.py) is how many boosted jobs may run side by side:
- under it, a waiting boosted job starts beside the running ones, if a slot and its size fit;
- at it, boosting another running job takes the boost from the oldest other (job_control.py),
  so the count stays at the limit; with 1 that is M16.9's rule.
Boosted jobs share the node's CPU equally between themselves (one weight for every boost). A
GitHub run counts as one boost, as it holds one slot.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import workers

_RUNNING = "state IN ('starting', 'running', 'cleaning') AND kind IN ('job', 'runner')"


def limit(conn: sqlite3.Connection, worker: str) -> int:
    """The node's `boosts`, never more than its slots, never less than 1."""
    known = workers.get(conn, worker) or {}
    settings = known.get("settings") or {}
    asked = settings.get("boosts") or 1
    slots = settings.get("slots") or known.get("slots") or asked
    return max(1, min(int(asked), int(slots)))


def running(conn: sqlite3.Connection, worker: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {_RUNNING} AND worker = ? AND boost = 1",
                        (worker,)).fetchone()[0]


def blocks(conn: sqlite3.Connection, worker: str, job: dict[str, Any] | None = None) -> bool:
    """Whether a boost on `worker` keeps `job` (or, with none, any job) from starting there:
    some boost runs, and `job` is not a boosted one with room under the limit."""
    count = running(conn, worker)
    if not count:
        return False
    return job is None or not job.get("boost") or count >= limit(conn, worker)


def to_take(conn: sqlite3.Connection, others: list[Any], worker: str) -> list[Any]:
    """Of the other running boosted jobs on `worker` (oldest first), the ones that lose their
    boost when one more is boosted: the oldest, so the count stays at the limit."""
    over = len(others) + 1 - limit(conn, worker)
    return others[:over] if over > 0 else []
