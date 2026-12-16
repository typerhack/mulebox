"""Every project the coordinator has seen, worked out from its jobs.

There is no project table on purpose. What a project needs lives in its `.mulebox.yml`, and
which projects exist is already in the job history; a registry would be a second copy of
both, and could disagree with them. A retired project is a record of its own (retired.py), which
`listing` reads to leave it out.
"""

from __future__ import annotations

import sqlite3
from typing import Any

# With one MAX(), SQLite takes the bare columns from that row: the project's newest job.
_SQL = ("SELECT project, COUNT(*) AS jobs, MAX(seq), created_at AS last_run, kind, state, "
        "outcome FROM jobs GROUP BY project ORDER BY last_run DESC")


def branches(conn: sqlite3.Connection) -> dict[str, dict[str | None, float]]:
    """When each branch of each project last had a job."""
    found: dict[str, dict[str | None, float]] = {}
    for row in conn.execute("SELECT project, branch, MAX(created_at) AS last FROM jobs "
                            "GROUP BY project, branch"):
        found.setdefault(row["project"], {})[row["branch"]] = row["last"]
    return found


SHOWS = ("all", "only")  # `retired`: every project, or the retired ones; default without them


def listing(conn: sqlite3.Connection, gone: set[str] | None = None,
            show: str | None = None) -> list[dict[str, Any]]:
    """Every project, each marked `retired` when it is (retired.py); retired ones are left out
    unless `show` is `all`, and alone with `only`."""
    gone = gone or set()
    rows = [{"project": row["project"], "jobs": row["jobs"], "last_run": row["last_run"],
             "kind": row["kind"], "state": row["state"], "outcome": row["outcome"],
             "retired": row["project"] in gone}
            for row in conn.execute(_SQL)]
    if show == "all":
        return rows
    return [row for row in rows if row["retired"] == (show == "only")]
