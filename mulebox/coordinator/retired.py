"""Retired projects: the record (design.md, Retired projects; M33.4).

A retirement is a row of its own in `retirements` (schema 47), apart from the project list,
which is still worked out from the jobs (projects.py). Its id is its generation: the per-node
cleanup (retire_cleanup.py) belongs to one generation, so a cleanup of an earlier retirement
never touches a project brought back. A project is retired while it has a row with no end.

- `take` adds the row; the caller checked first, in the same write transaction, that nothing
  holds the project (retire_checks.py).
- `end` brings it back: by hand (`unretire`, the dashboard's Bring back) or by a new job
  (`on_new_job`, called by store.insert_job in the transaction that adds the job). Every
  cleanup of the generation not under way yet (pending, or handed and not started) is
  cancelled at once.
- Reads (`names`, `current`, `listing`) never end a retirement.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

TABLES = ("""CREATE TABLE IF NOT EXISTS retirements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    why TEXT,
    by TEXT,
    origin TEXT NOT NULL,
    at REAL NOT NULL,
    files TEXT NOT NULL DEFAULT '[]',
    files_bytes INTEGER NOT NULL DEFAULT 0,
    snapshot_bytes INTEGER NOT NULL DEFAULT 0,
    left_here TEXT NOT NULL DEFAULT '[]',
    ended_at REAL,
    ended_how TEXT,
    ended_job TEXT,
    ended_origin TEXT
)""", """CREATE TABLE IF NOT EXISTS retire_cleanups (
    retirement INTEGER NOT NULL,
    worker TEXT NOT NULL,
    state TEXT NOT NULL,
    order_id TEXT,
    freed INTEGER,
    at REAL,
    error TEXT,
    PRIMARY KEY (retirement, worker)
)""", "CREATE INDEX IF NOT EXISTS retirements_project ON retirements (project, ended_at)")
BY_HAND, BY_JOB = "hand", "job"
BRINGS_BACK = ("job", "runner")  # the kinds whose new row brings a project back
MAX_FILES = 5000  # job ids of removed kept files kept in one record
SHOWN = 200


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    found = dict(row)
    for name, empty in (("by", None), ("files", []), ("left_here", [])):
        try:
            found[name] = json.loads(found[name]) if found[name] else empty
        except ValueError:
            found[name] = empty
    return found


def current(conn: sqlite3.Connection, project: str) -> dict[str, Any] | None:
    """The project's retirement in force, or None."""
    return _row(conn.execute("SELECT * FROM retirements WHERE project = ? AND ended_at IS NULL "
                             "ORDER BY id DESC LIMIT 1", (project,)).fetchone())


def names(conn: sqlite3.Connection) -> set[str]:
    """Every project retired now."""
    return {row[0] for row in conn.execute(
        "SELECT DISTINCT project FROM retirements WHERE ended_at IS NULL")}


def take(conn: sqlite3.Connection, project: str, *, why: str | None, by: Any, origin: str,
         now: float, files: list[str], files_bytes: int, snapshot_bytes: int,
         left: list[dict[str, Any]] | None = None) -> int:
    """Add the retirement; its id, the generation. `files`, `files_bytes` and
    `snapshot_bytes` are what the coordinator really removed; `left` what it could not."""
    said = json.dumps(by, sort_keys=True) if isinstance(by, dict) and by else None
    conn.execute("DELETE FROM data_off WHERE project = ?", (project,))  # its data goes (fresh_data.py)
    cursor = conn.execute(
        "INSERT INTO retirements (project, why, by, origin, at, files, files_bytes, "
        "snapshot_bytes, left_here) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (project, (why or "").strip()[:300] or None, said, origin, now,
         json.dumps(files[:MAX_FILES]), files_bytes, snapshot_bytes, json.dumps(left or [])))
    return int(cursor.lastrowid)


def by_id(conn: sqlite3.Connection, retirement: int) -> dict[str, Any] | None:
    return _row(conn.execute("SELECT * FROM retirements WHERE id = ?", (retirement,)).fetchone())


def removed_here(conn: sqlite3.Connection, retirement: int, gone: dict[str, Any]) -> None:
    """Record a later try at the coordinator's files: what went is added, `left` replaced."""
    row = by_id(conn, retirement)
    if row is None:
        return
    conn.execute("UPDATE retirements SET files = ?, files_bytes = files_bytes + ?, "
                 "snapshot_bytes = snapshot_bytes + ?, left_here = ? WHERE id = ?",
                 (json.dumps((row["files"] + gone["files"])[:MAX_FILES]), gone["files_bytes"],
                  gone["snapshot_bytes"], json.dumps(gone["left"]), retirement))


def end(conn: sqlite3.Connection, project: str, now: float, *, how: str, origin: str,
        job_id: str | None = None) -> dict[str, Any] | None:
    """Bring `project` back; the retirement that ended, or None when it was not retired. The
    cleanups of its generation not handed out yet are cancelled in this transaction."""
    found = current(conn, project)
    if found is None:
        return None
    conn.execute("UPDATE retirements SET ended_at = ?, ended_how = ?, ended_job = ?, "
                 "ended_origin = ? WHERE id = ?", (now, how, job_id, origin, found["id"]))
    conn.execute("UPDATE retire_cleanups SET state = 'cancelled', at = ? WHERE retirement = ? "
                 "AND state IN ('pending', 'handed')", (now, found["id"]))
    return _row(conn.execute("SELECT * FROM retirements WHERE id = ?", (found["id"],)).fetchone())


def on_new_job(conn: sqlite3.Connection, job: dict[str, Any]) -> None:
    """A new job or GitHub run of a retired project brings it back (store.insert_job)."""
    if job.get("kind", "job") in BRINGS_BACK and job.get("project"):
        end(conn, str(job["project"]), float(job.get("created_at") or 0.0), how=BY_JOB,
            origin=f"job {job['job_id']}", job_id=job["job_id"])


def brought_back(conn: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    """The retirement this job ended, for its submit's answer (`brought_back`), or None."""
    row = _row(conn.execute("SELECT * FROM retirements WHERE ended_job = ?",
                            (job_id,)).fetchone())
    if row is None:
        return None
    return {"project": row["project"], "retired_at": row["at"], "generation": row["id"],
            "starts_cold": True}


def page(conn: sqlite3.Connection, ended: bool = False, project: str | None = None,
         before: int | None = None) -> tuple[list[dict[str, Any]], int | None]:
    """Retirements, newest first, and the `before` of the next page (None at the end). The
    first page holds every retirement in force, however many (a pending cleanup is never out
    of sight); with `ended` the past ones follow, `SHOWN` a page, older ones by `before`."""
    scope, params = ("AND project = ?", (project,)) if project else ("", ())
    rows = [] if before is not None else conn.execute(
        f"SELECT * FROM retirements WHERE ended_at IS NULL {scope} ORDER BY id DESC",
        params).fetchall()
    after = None
    if ended:
        older = ("AND id < ?", (before,)) if before is not None else ("", ())
        past = conn.execute(
            f"SELECT * FROM retirements WHERE ended_at IS NOT NULL {scope} {older[0]} "
            "ORDER BY id DESC LIMIT ?", (*params, *older[1], SHOWN + 1)).fetchall()
        if len(past) > SHOWN:
            past, after = past[:SHOWN], past[SHOWN - 1]["id"]
        rows = sorted([*rows, *past], key=lambda row: -row["id"])
    return [found for found in (_row(row) for row in rows) if found is not None], after


def totals(conn: sqlite3.Connection) -> dict[str, int]:
    """Every retirement, however many pages: how many, how many in force, and bytes freed (the
    coordinator's own and each node's done cleanup)."""
    count, in_force, here = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(ended_at IS NULL), 0), "
        "COALESCE(SUM(snapshot_bytes + files_bytes), 0) FROM retirements").fetchone()
    nodes = conn.execute("SELECT COALESCE(SUM(freed), 0) FROM retire_cleanups WHERE "
                         "state = 'done'").fetchone()[0]
    return {"retirements": int(count), "in_force": int(in_force), "freed": int(here + nodes)}


def listing(conn: sqlite3.Connection, ended: bool = False,
            project: str | None = None) -> list[dict[str, Any]]:
    """The first page (`page`)."""
    return page(conn, ended, project)[0]


def files_removed(conn: sqlite3.Connection, project: str, job_id: str) -> float | None:
    """When `job_id`'s kept files were removed by retiring its project, or None."""
    for row in conn.execute("SELECT at, files FROM retirements WHERE project = ? AND files != "
                            "'[]' ORDER BY id DESC", (project,)):
        try:
            if job_id in json.loads(row["files"]):
                return float(row["at"])
        except ValueError:
            continue
    return None
