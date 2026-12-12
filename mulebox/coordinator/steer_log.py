"""Every steering of a job, with where it came from (M16.13, the owner's decision 2026-12-10).

The dashboard stays sign-in free and acts as the owner, and any program on a dev machine can
reach it (design.md, Who may boost), so what it did is at least visible later: each `pause`,
`resume`, `first`, `up`, `down`, `last`, `boost`, `normal`, `cancel` and hold release that changed
something keeps a row: the job, the action, its origin (`dashboard`, `owner` for the owner's ssh
login, or `device <name>` for a dev machine's key; principal.origin), who asked when the client
said (`detail.by`: the agent and session, the dev machine; pause_notes.clean_by) and when. A
waiting row moved or boosted says by whom from its last such row (`last_moves`, line_why.py). `mulebox status`
and its `--json` (`steered`) show a job's. A change of the order rules or a project's level keeps
a row too, under the target `order_rules` with what was asked (`detail`); `queue_rules` replies
give the last ones (`history`), and `mulebox queue rules` says the latest.

A table of its own, made with IF NOT EXISTS beside the others and no new schema version, so the
mulebox before an upgrade still opens the store if the upgrade goes back (migrate.py).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

TABLE = """
CREATE TABLE IF NOT EXISTS steer_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    action TEXT NOT NULL,
    origin TEXT NOT NULL,
    at REAL NOT NULL,
    detail TEXT
)
"""
INDEX = "CREATE INDEX IF NOT EXISTS steer_log_job ON steer_log (job_id, seq)"
KEEP = 20000
SHOWN = 20
ORDER_RULES = "order_rules"  # the target of a change of the order rules, in place of a job


def record(conn: sqlite3.Connection, job_id: str, action: str, origin: str, at: float,
           detail: Any = None) -> None:
    conn.execute("INSERT INTO steer_log (job_id, action, origin, at, detail) VALUES "
                 "(?, ?, ?, ?, ?)", (job_id, action, origin, at,
                                     None if detail is None else json.dumps(detail,
                                                                            sort_keys=True)))
    conn.execute("DELETE FROM steer_log WHERE seq <= (SELECT MAX(seq) FROM steer_log) - ?",
                 (KEEP,))


MOVES = ("first", "up", "down", "last", "boost")


def last_moves(conn: sqlite3.Connection, job_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Each job's latest move or boost: `action`, `origin` and `by` (empty when not said)."""
    if not job_ids:
        return {}
    marks = ", ".join("?" * len(job_ids))
    rows = conn.execute(
        f"SELECT job_id, action, origin, detail FROM steer_log WHERE seq IN (SELECT MAX(seq) "
        f"FROM steer_log WHERE job_id IN ({marks}) AND action IN ({', '.join('?' * len(MOVES))}) "
        f"GROUP BY job_id)", (*job_ids, *MOVES)).fetchall()
    found = {}
    for row in rows:
        try:
            detail = json.loads(row["detail"]) if row["detail"] else {}
        except ValueError:
            detail = {}
        by = detail.get("by") if isinstance(detail, dict) else None
        found[row["job_id"]] = {"action": row["action"], "origin": row["origin"],
                                "by": by if isinstance(by, dict) else {}}
    return found


def of(conn: sqlite3.Connection, job_id: str) -> list[dict[str, Any]]:
    """A job's last steerings, oldest first."""
    rows = conn.execute("SELECT action, origin, at, detail FROM steer_log WHERE job_id = ? "
                        "ORDER BY seq DESC LIMIT ?", (job_id, SHOWN)).fetchall()
    return [{"action": r["action"], "origin": r["origin"], "at": r["at"],
             **({"detail": json.loads(r["detail"])} if r["detail"] else {})}
            for r in reversed(rows)]
