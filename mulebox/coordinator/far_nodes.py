"""The owner's nodes in other places, by name (design.md, Nodes in other places; M27.11).

A far node speaks through the gateway, which names it from its certificate; a home node is known by
its ssh key or runs beside the coordinator. Both land in `workers` by name, and a job belongs to
the worker its row names, so one name must never be both: a far node paired under a home node's
name would hold that node's jobs. The first request of a far node takes its name here, and is
refused when a home node has it; a home node's key is refused a name taken here.

What it says of itself is never taken for more than its own work (a broken-into node says what
it likes): its slots and jobs are left out of the home nodes' (`home_jobs`, workers.cluster_limit),
no home node leaves a job to it (node_choice.py), and a job it claimed is marked in `far_jobs` for
good, so its pass is no proof for CI (passed.py) and no baseline for a home run's tests
(test_proof.py), also after the node is removed.

Whether a node is far is known only from how it reached the coordinator, never from what it says.

A table of its own, which an older mulebox ignores (migrate.py), so the store keeps its version.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator.errors import BadRequest

TABLE = """
CREATE TABLE IF NOT EXISTS far_nodes (
    worker TEXT PRIMARY KEY,
    fingerprint TEXT,
    since REAL NOT NULL,
    projects TEXT NOT NULL DEFAULT '[]'
)
"""
JOBS_TABLE = "CREATE TABLE IF NOT EXISTS far_jobs (job_id TEXT PRIMARY KEY)"
# How long a node has left a job without a break (node_choice.py): one in another place to home
# (`whom` HOME), any node to the one picked for the job (`whom` its name).
WAITS_TABLE = """
CREATE TABLE IF NOT EXISTS far_waits (
    job_id TEXT NOT NULL,
    worker TEXT NOT NULL,
    whom TEXT NOT NULL,
    since REAL NOT NULL,
    seen REAL NOT NULL,
    PRIMARY KEY (job_id, worker, whom)
)
"""
HOME = ""
WAIT_GAP_S = 60.0  # not on offer for longer (paused, back in line, the node full): counted anew
MAX_SLOTS = 64
MAX_LOG = 512 << 20  # bytes of one job's log: home's disk keeps it
# An SQL condition on `jobs`: held by a home node.
HOME_JOB = "job_id NOT IN (SELECT job_id FROM far_jobs)"


def is_far(conn: sqlite3.Connection, worker: str) -> bool:
    return conn.execute("SELECT 1 FROM far_nodes WHERE worker = ?",
                        (worker,)).fetchone() is not None


def taken_at_home(conn: sqlite3.Connection, worker: str) -> bool:
    """Whether a node that is not far has this name."""
    return not is_far(conn, worker) and conn.execute(
        "SELECT 1 FROM workers WHERE worker = ?", (worker,)).fetchone() is not None


def refuse_home_name(conn: sqlite3.Connection, worker: str) -> None:
    if taken_at_home(conn, worker):
        raise BadRequest(f"a node at home is called {worker} already",
                         error_code="remote.node_name")


def enter(conn: sqlite3.Connection, worker: str, fingerprint: str | None,
          projects: frozenset[str], now: float) -> None:
    """Take `worker` as a far node's name, before its row in `workers` is made, with the projects
    the owner lets it run, as the gateway says them with each claim."""
    refuse_home_name(conn, worker)
    conn.execute("INSERT INTO far_nodes (worker, fingerprint, since, projects) "
                 "VALUES (?, ?, ?, ?) ON CONFLICT (worker) DO UPDATE SET "
                 "fingerprint = excluded.fingerprint, projects = excluded.projects",
                 (worker, fingerprint, now, json.dumps(sorted(projects))))


def allowed(conn: sqlite3.Connection) -> dict[str, frozenset[str]]:
    """Each far node with its projects, as of its last claim."""
    return {row["worker"]: frozenset(json.loads(row["projects"]))
            for row in conn.execute("SELECT worker, projects FROM far_nodes")}


def for_project(conn: sqlite3.Connection, rows: list[dict[str, Any]], project: str | None
                ) -> list[dict[str, Any]]:
    """The `workers` rows a job of `project` may go to: every home node, and the far nodes
    allowed it."""
    far = allowed(conn)
    return [r for r in rows if r["worker"] not in far or project in far[r["worker"]]]


def claimed(conn: sqlite3.Connection, job_id: str) -> None:
    conn.execute("INSERT OR IGNORE INTO far_jobs (job_id) VALUES (?)", (job_id,))


def ran_far(conn: sqlite3.Connection, job_id: str) -> bool:
    return conn.execute("SELECT 1 FROM far_jobs WHERE job_id = ?",
                        (job_id,)).fetchone() is not None


def waited(conn: sqlite3.Connection, job_id: str, worker: str, whom: str, now: float) -> float:
    """Seconds `worker` has been leaving the job to `whom`, as `left` noted it."""
    row = conn.execute("SELECT since FROM far_waits WHERE job_id = ? AND worker = ? AND whom = ? "
                       "AND seen >= ?", (job_id, worker, whom, now - WAIT_GAP_S)).fetchone()
    return 0.0 if row is None else now - row["since"]


def left(conn: sqlite3.Connection, job_id: str, worker: str, whom: str, now: float) -> None:
    conn.execute("DELETE FROM far_waits WHERE seen < ?", (now - WAIT_GAP_S,))
    conn.execute("INSERT INTO far_waits (job_id, worker, whom, since, seen) VALUES (?, ?, ?, ?, ?) "
                 "ON CONFLICT (job_id, worker, whom) DO UPDATE SET seen = excluded.seen",
                 (job_id, worker, whom, now, now))


def forget(conn: sqlite3.Connection, worker: str) -> None:
    conn.execute("DELETE FROM far_nodes WHERE worker = ?", (worker,))
