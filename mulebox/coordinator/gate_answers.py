"""Every answer to CI's question whether its files passed (coordinator/passed.py, M34.4), kept
so watch-only mode can show what CI would have skipped (M34.5) and Statistics the time saved
(M34.6)."""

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


def record(conn: sqlite3.Connection, fields: dict[str, Any], found: dict[str, Any],
           now: float) -> None:
    conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, job_id, run_url, "
                 "asked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (fields["project"], fields["job"], fields["tree"], int(found["passed"]),
                  found["why"], found["job_id"], fields.get("run_url"), now))
