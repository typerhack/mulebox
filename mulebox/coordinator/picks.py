"""The nodes picked for jobs, as kept (node_pick.py has the rules and the request), and what the
owner lets agents pick. No import of the store, which makes these tables."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.protocol import JobState

TABLE = """
CREATE TABLE IF NOT EXISTS node_picks (
    job_id TEXT PRIMARY KEY,
    node TEXT NOT NULL,
    only INTEGER NOT NULL,
    state TEXT NOT NULL,
    why TEXT,
    by TEXT NOT NULL,
    origin TEXT NOT NULL,
    at REAL NOT NULL,
    left_at REAL
)
"""
IN_FORCE, WAITING, DECLINED = "in_force", "waiting", "declined"
LEVELS = ("never", "ask", "allow")  # from the tightest
_KEY = "agent_nodes"  # in `meta`


def level(conn: sqlite3.Connection) -> dict[str, Any]:
    """`{"level", "never": [nodes no agent picks]}`."""
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_KEY,)).fetchone()
    found = json.loads(row[0]) if row else {}
    return {"level": found.get("level", "allow"), "never": found.get("never", [])}


def set_level(conn: sqlite3.Connection, value: dict[str, Any]) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_KEY, json.dumps(value)))


def looser(old: dict[str, Any], new: dict[str, Any]) -> bool:
    return (LEVELS.index(new["level"]) > LEVELS.index(old["level"])
            or bool(set(old["never"]) - set(new["never"])))


def write(conn: sqlite3.Connection, job_id: str, pick: dict[str, Any]) -> None:
    """Keep the pick in place of any before it; one in force for a node alone pins the job there,
    and with any other the job goes by the order (or to the preferred node first)."""
    conn.execute("INSERT OR REPLACE INTO node_picks (job_id, node, only, state, why, by, origin, "
                 "at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (job_id, pick["node"], int(pick["only"]), pick["state"], pick["why"],
                  json.dumps(pick["by"], sort_keys=True), pick["origin"], pick["at"]))
    pin(conn, job_id, pick["node"] if pick["only"] and pick["state"] == IN_FORCE else None)


def pin(conn: sqlite3.Connection, job_id: str, node: str | None) -> None:
    conn.execute("UPDATE jobs SET pinned_worker = ? WHERE job_id = ?", (node, job_id))


def drop(conn: sqlite3.Connection, job_id: str) -> None:
    conn.execute("DELETE FROM node_picks WHERE job_id = ?", (job_id,))
    pin(conn, job_id, None)


def _row(row: sqlite3.Row) -> dict[str, Any]:
    return {**{k: row[k] for k in ("node", "state", "why", "origin", "at")},
            "only": bool(row["only"]), "by": json.loads(row["by"])}


def of(conn: sqlite3.Connection, job_ids: list[str]) -> dict[str, dict[str, Any]]:
    marks = ", ".join("?" * len(job_ids))
    return {row["job_id"]: _row(row) for row in conn.execute(
        f"SELECT * FROM node_picks WHERE job_id IN ({marks})", job_ids)}


def field(picks: dict[str, dict[str, Any]], job_id: str) -> dict[str, Any]:
    return {"pick": picks[job_id]} if job_id in picks else {}


def preferred(conn: sqlite3.Connection) -> dict[str, tuple[str, float | None]]:
    """Each waiting job with a node it goes to first, and since when others leave it there."""
    return {row["job_id"]: (row["node"], row["left_at"]) for row in conn.execute(
        "SELECT p.job_id, p.node, p.left_at FROM node_picks p JOIN jobs j ON j.job_id = p.job_id "
        "WHERE p.only = 0 AND p.state = ? AND j.state = ?", (IN_FORCE, JobState.QUEUED.value))}


def leave(conn: sqlite3.Connection, job_id: str, now: float) -> None:
    """The first time a node leaves the job to the one picked for it: its wait counts from here,
    once for the job whichever nodes look at it after."""
    conn.execute("UPDATE node_picks SET left_at = ? WHERE job_id = ? AND left_at IS NULL",
                 (now, job_id))
