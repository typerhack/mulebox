"""An agent asks the owner to set the dashboard's password (M35.1; design.md, The dashboard's
password, from the dashboard). The agent's ask is only a notice on the dashboard that opens the
form; the owner types the password there, and the agent reads back what was done, never the
password. One ask at a time, the latest, kept under `meta`.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator import setting_changes
from mulebox.coordinator.errors import BadRequest

KEY = "password_ask"
SETTING = "dashboard_password"
ANSWERS = ("set", "changed", "removed", "not_now")
SHOWN_S = 7 * 86400.0
MAX_TEXT = 500


def last(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (KEY,)).fetchone()
    return json.loads(row[0]) if row else None


def _keep(conn: sqlite3.Connection, ask: dict[str, Any]) -> dict[str, Any]:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (KEY, json.dumps(ask)))
    return ask


def ask(conn: sqlite3.Connection, reason: str, who: str, now: float) -> dict[str, Any]:
    reason = " ".join(reason.split())
    if not reason:
        raise BadRequest("say why, in a sentence the user reads")
    return _keep(conn, {"reason": reason[:MAX_TEXT], "who": who[:200], "asked_at": now,
                        "state": "waiting"})


def waiting(conn: sqlite3.Connection, now: float) -> dict[str, Any] | None:
    """What the dashboard shows; an ask nobody answered for a week is let go."""
    found = last(conn)
    return found if found and found["state"] == "waiting" and found["asked_at"] > now - SHOWN_S else None


def answer(conn: sqlite3.Connection, what: str, by: str, now: float) -> None:
    """What the owner did on the dashboard, or on the node's command line."""
    if what not in ANSWERS:
        raise BadRequest(f"what: one of {', '.join(ANSWERS)}")
    found = last(conn)
    if found and found["state"] == "waiting":
        _keep(conn, {**found, "state": what, "answered_at": now})
    if what != "not_now":
        setting_changes.record(conn, node=None, setting=SETTING,
                               old=None if what == "set" else "on",
                               new=None if what == "removed" else "on",
                               how="password", at=now, by=by)
