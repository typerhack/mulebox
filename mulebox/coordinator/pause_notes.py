"""Who paused what, and why (design.md, Pauses say who and why).

A pause of a project, of a machine (drain) or of one job keeps a note beside it: who asked (an
agent and its session, or a person), from which dev machine and project, the reason, and when.
Every reason a waiting job gives, `mulebox project paused`, `machine list` and the dashboard read
it from here, so a pause is never silent. Kept in `meta` with the project pauses
(project_pause.py), so no schema change; a note goes when its pause is lifted.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.pause_text import describe, who  # noqa: F401 - read here by the coordinator

KINDS = ("project", "machine", "job")
MAX_WHY = 200
_PREFIX = "pause-note:"


def _key(kind: str, target: str) -> str:
    return f"{_PREFIX}{kind}:{target}"


def clean_by(by: Any) -> dict[str, str]:
    """The `by` of a request, kept to known short text fields."""
    if not isinstance(by, dict):
        return {}
    return {k: str(by[k])[:80] for k in ("agent", "session", "machine", "from", "person")
            if isinstance(by.get(k), str) and by[k].strip()}


def clean_why(why: Any) -> str | None:
    if not isinstance(why, str) or not why.strip():
        return None
    return " ".join(why.split())[:MAX_WHY]


def write(conn: sqlite3.Connection, kind: str, target: str, by: Any, why: Any,
          now: float, **more: Any) -> dict[str, Any]:
    note = {"by": clean_by(by), "why": clean_why(why), "at": now, **more}
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_key(kind, target), json.dumps(note)))
    return note


def drop(conn: sqlite3.Connection, kind: str, target: str) -> None:
    conn.execute("DELETE FROM meta WHERE key = ?", (_key(kind, target),))


def read(conn: sqlite3.Connection, kind: str, target: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_key(kind, target),)).fetchone()
    if row is None:
        return None
    try:
        note = json.loads(row["value"])
    except ValueError:
        return None
    return note if isinstance(note, dict) else None


def every(conn: sqlite3.Connection, kind: str) -> dict[str, dict[str, Any]]:
    """Target -> note, for one kind."""
    rows = conn.execute("SELECT key, value FROM meta WHERE key LIKE ?", (f"{_PREFIX}{kind}:%",))
    found = {}
    for row in rows:
        try:
            note = json.loads(row["value"])
        except ValueError:
            continue
        if isinstance(note, dict):
            found[row["key"][len(_PREFIX) + len(kind) + 1:]] = note
    return found
