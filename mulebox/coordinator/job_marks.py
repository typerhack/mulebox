"""Two facts about a job kept beside its row, in a table of their own (M16.13, steer_rules.py):

- `sender`: who sent it, from the key it came through (principal.py), never from the message:
  `device <name>` for a dev machine's key, at home or from away. No row, or no sender, for the
  owner's jobs, GitHub runs and upgrades, which no key may steer.
- `lifted_at`: when it was first boosted or moved ahead (`boost`, `first`, `up`), for the count
  of lifts in a row of its project.

A table and not new columns of `jobs`: an older mulebox ignores a table it does not know, so the
store keeps its schema version, and the version before an upgrade still opens it when the upgrade
goes back by itself (design.md, Upgrades on trial). A new column would raise the version, which
a mulebox before 1.109.13 refuses (migrate.SchemaTooNew); later ones open a store whose
`readable_from` allows them (M23.13).
"""

from __future__ import annotations

import sqlite3

TABLE = """
CREATE TABLE IF NOT EXISTS job_marks (
    job_id TEXT PRIMARY KEY,
    sender TEXT,
    lifted_at REAL
)
"""
INDEX = "CREATE INDEX IF NOT EXISTS job_marks_sender ON job_marks (sender)"  # a bar asks each change


def set_sender(conn: sqlite3.Connection, job_id: str, sender: str | None) -> None:
    if sender is None:
        return
    conn.execute("INSERT INTO job_marks (job_id, sender) VALUES (?, ?) ON CONFLICT (job_id) "
                 "DO UPDATE SET sender = excluded.sender", (job_id, sender))


def sender(conn: sqlite3.Connection, job_id: str) -> str | None:
    row = conn.execute("SELECT sender FROM job_marks WHERE job_id = ?", (job_id,)).fetchone()
    return row[0] if row else None


def lifted_at(conn: sqlite3.Connection, job_id: str) -> float | None:
    row = conn.execute("SELECT lifted_at FROM job_marks WHERE job_id = ?", (job_id,)).fetchone()
    return row[0] if row else None


def lift(conn: sqlite3.Connection, job_id: str, now: float) -> None:
    """Mark the job lifted at `now`, the first time only."""
    conn.execute("INSERT INTO job_marks (job_id, lifted_at) VALUES (?, ?) ON CONFLICT (job_id) "
                 "DO UPDATE SET lifted_at = COALESCE(lifted_at, excluded.lifted_at)",
                 (job_id, now))
