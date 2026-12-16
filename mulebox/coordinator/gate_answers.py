"""Every answer to CI's question whether its files passed (coordinator/passed.py, M34.4), kept
for the time Statistics say CI saved (M34.6), with the runner row that asked (`asked_by`, M33.14)
for History's smart-CI line (smart_answers.py).

`asked_by` is certain or empty, never guessed: the row whose reservation key the question named
(the host runner's own GitHub values, client/passed_commands.py, or the key the node gave an
isolated runner's round, runners/place_gate.py), when that row is a runner of the same run
address, holding its slot now, on the asking worker when a worker asks. A question that named a
key no such row has gets "" (a job on a runner this node does not reserve); a question that named
none (an older mulebox, or no GitHub job) gets NULL.
"""

from __future__ import annotations

import sqlite3
from typing import Any

TABLE = """CREATE TABLE IF NOT EXISTS gate_answers (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    job TEXT NOT NULL,
    tree TEXT NOT NULL,
    passed INTEGER NOT NULL,
    why TEXT NOT NULL,
    job_id TEXT,
    run_url TEXT,
    asked_at REAL NOT NULL
)"""


# Smart or standard CI (gate_mode.py), here with the answers so migrate.py imports no handler.
MODE_TABLES = ("""CREATE TABLE IF NOT EXISTS gate_modes (
    project TEXT PRIMARY KEY,
    mode TEXT NOT NULL,
    by TEXT,
    origin TEXT,
    at REAL NOT NULL
)""", """CREATE TABLE IF NOT EXISTS gate_mode_changes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    mode TEXT,
    by TEXT,
    origin TEXT,
    at REAL NOT NULL
)""")


_HOLDING = ("starting", "running", "cleaning")


def asker(conn: sqlite3.Connection, fields: dict[str, Any], worker: str | None) -> str | None:
    """The job id of the runner row that asked, "" when the key named none that fits, None when
    the question named no key."""
    key = fields.get("reservation")
    if not key:
        return None
    row = conn.execute("SELECT job_id, kind, run_url, state, pinned_worker FROM jobs "
                       "WHERE idempotency_key = ?", (key,)).fetchone()
    fits = (row is not None and row["kind"] == "runner" and fields.get("run_url")
            and row["run_url"] == fields["run_url"] and row["state"] in _HOLDING
            and (worker is None or row["pinned_worker"] == worker))
    return row["job_id"] if fits else ""


def record(conn: sqlite3.Connection, fields: dict[str, Any], found: dict[str, Any],
           now: float, asked_by: str | None = None) -> None:
    """Keep the answer; a yes with the job's usual length now (`usual_s`, null with no
    history), so the time it saved stays what it was when later runs change the usual."""
    from mulebox.coordinator import usual  # usual -> store

    typical = usual.usual(conn, fields["project"], fields["job"], fields["argv"]) \
        if found["passed"] else None
    conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, job_id, run_url, "
                 "asked_at, usual_s, asked_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (fields["project"], fields["job"], fields["tree"], int(found["passed"]),
                  found["why"], found["job_id"], fields.get("run_url"), now,
                  typical["job_s"] if typical else None, asked_by))
