"""GitHub jobs waiting in GitHub's own queue for a node's runners (M16.12, design.md, The `--once`
build, 3. Waiting rows), kept in a table of their own so the store keeps its schema version.

A worker sends its whole list each round (`gh_queue`, runners/gh_watch.py). A job missing from two
of a node's lists in a row leaves that node's report; a node silent for STALE_S counts as having
none. One job reported by two nodes is one row. Watch only for now: the rows are shown (`mulebox
queue`, `github_waiting` in its `--json`), never granted, so nothing here touches the line.
The request is gh_queue.py's.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

STALE_S = 60.0
TABLE = """
CREATE TABLE IF NOT EXISTS gh_waiting (
    gh_job_id INTEGER NOT NULL,
    worker TEXT NOT NULL,
    job TEXT NOT NULL,
    seen_at REAL NOT NULL,
    misses INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (gh_job_id, worker)
)
"""


def report(conn: sqlite3.Connection, worker: str, jobs: list[dict[str, Any]], now: float) -> None:
    """A node's whole list: seen jobs kept, missing ones counted, gone after two misses."""
    seen = {job["gh_job_id"] for job in jobs}
    for job in jobs:
        conn.execute("INSERT INTO gh_waiting (gh_job_id, worker, job, seen_at, misses) "
                     "VALUES (?, ?, ?, ?, 0) ON CONFLICT (gh_job_id, worker) DO UPDATE SET "
                     "job = excluded.job, seen_at = excluded.seen_at, misses = 0",
                     (job["gh_job_id"], worker, json.dumps(job, sort_keys=True), now))
    for (gh_job_id,) in conn.execute("SELECT gh_job_id FROM gh_waiting WHERE worker = ?",
                                     (worker,)).fetchall():
        if gh_job_id not in seen:
            conn.execute("UPDATE gh_waiting SET misses = misses + 1, seen_at = ? "
                         "WHERE gh_job_id = ? AND worker = ?", (now, gh_job_id, worker))
    conn.execute("DELETE FROM gh_waiting WHERE worker = ? AND misses >= 2", (worker,))


def listing(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """One row per job some node reports now, oldest first, with the nodes that report it."""
    rows: dict[int, dict[str, Any]] = {}
    for row in conn.execute("SELECT gh_job_id, worker, job FROM gh_waiting "
                            "WHERE seen_at >= ?", (now - STALE_S,)).fetchall():
        job = rows.setdefault(row[0], {**json.loads(row[2]), "workers": []})
        job["workers"].append(row[1])
    return sorted(rows.values(), key=lambda job: (job.get("created_at") or "", job["gh_job_id"]))
