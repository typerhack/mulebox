"""What this mulebox shows the same to everybody (M31.6): the logo (logo.py) and whether the icon in a
desktop's bar has the number of running jobs beside it. Each is one JSON row under `meta` with when
and by whom it was last changed; every change is in the settings history. Nothing there until the
first change."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator import setting_changes
from mulebox.coordinator.principal import Principal, dev_key

COUNT = "show_count"


def current(conn: sqlite3.Connection, key: str) -> dict[str, Any] | None:
    """`{key, "at", "by"}`, or None while nobody changed it."""
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def change(conn: sqlite3.Connection, key: str, value: Any, by: str, now: float) -> dict[str, Any]:
    before = current(conn, key)
    if before and before[key] == value:
        return before
    # `at` always moves on, so a page can tell a newer change from an answer that came late.
    said = {key: value, "at": max(now, before["at"] + 0.001) if before else now, "by": by}
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, json.dumps(said)))
    setting_changes.record(conn, node=None, setting=key, old=before and before[key], new=value,
                           how=key, at=now, by=by)
    return said


def count(conn: sqlite3.Connection) -> bool:
    """Whether the icons show how many jobs run; off until somebody turns it on."""
    found = current(conn, COUNT)
    return bool(found and found[COUNT])


def set_count(conn: sqlite3.Connection, on: bool, by: str, agent: str | None, caller: Principal,
              now: float) -> bool:
    """`by` as the owner's command or the dashboard said it. A dev machine's key is named by its
    own name, never by what the message says of itself; `agent` is who ran the command there."""
    if dev_key(caller):
        by = f"{agent[:80] if agent else '`mulebox tray count`'} on {caller.name}"
    if on != count(conn):
        change(conn, COUNT, on, by, now)
    return on
