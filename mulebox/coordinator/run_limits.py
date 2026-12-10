"""A GitHub run's own `timeout-minutes`, as its runner's hook read it (M16.12), kept beside the
reservation's row in a table of its own.

The hook sends it with `reserve` (runners/job_timeout.py) when it could read it; `github_clock`
on a waiting reservation names it (views.py). A table and not a column of `jobs`: an older
mulebox ignores a table it does not know, so the store keeps its schema version, and the version
before an upgrade still opens it when the upgrade goes back by itself (design.md, Upgrades on
trial). One row per reservation, written once; no row means unknown.
"""

from __future__ import annotations

import sqlite3
from typing import Any

TABLE = """
CREATE TABLE IF NOT EXISTS run_limits (
    job_id TEXT PRIMARY KEY,
    timeout_min INTEGER NOT NULL
)
"""
KEY = "github_timeout_min"  # the field on the wire and on a job dict that carries it


def save(conn: sqlite3.Connection, job_id: str, minutes: int | None) -> None:
    if minutes is not None:
        conn.execute("INSERT OR IGNORE INTO run_limits (job_id, timeout_min) VALUES (?, ?)",
                     (job_id, minutes))


def of(conn: sqlite3.Connection, job_id: str) -> int | None:
    row = conn.execute("SELECT timeout_min FROM run_limits WHERE job_id = ?",
                       (job_id,)).fetchone()
    return row[0] if row else None


def attach(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    """`job` with its limit, for a waiting reservation, the only row that says it."""
    if job.get("kind") != "runner" or job.get("state") != "queued":
        return job
    return {**job, KEY: of(conn, job["job_id"])}
