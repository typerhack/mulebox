"""Why a job went to the node it runs on, one line kept as the node takes it (node_choice.py says
it): `placed` in `status`. A table of its own, which an older mulebox ignores."""

from __future__ import annotations

import sqlite3
from typing import Any

TABLE = "CREATE TABLE IF NOT EXISTS job_places (job_id TEXT PRIMARY KEY, why TEXT NOT NULL)"


def write(conn: sqlite3.Connection, job_id: str, why: str | None) -> None:
    """Nothing to say (one node, or the only one named for it) leaves no line, an old one goes."""
    conn.execute("DELETE FROM job_places WHERE job_id = ?", (job_id,))
    if why:
        conn.execute("INSERT INTO job_places (job_id, why) VALUES (?, ?)", (job_id, why))


def field(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    if not job.get("worker"):
        return {}
    row = conn.execute("SELECT why FROM job_places WHERE job_id = ?", (job["job_id"],)).fetchone()
    return {} if row is None else {"placed": {"node": job["worker"], "why": row["why"]}}
