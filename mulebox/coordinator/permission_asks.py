"""What a dev machine away from home asks the owner to allow (design.md, A permission asked for where
the person is, M36.5): a small table of questions, one for a device, a kind and a project.

A question is only words for the owner's page. It gives no right: what a device may do is the
gateway's table, which every request of the device brings with it (`Principal.projects`, `compose`)
and the node's dashboard asks for itself, so a state here is worked out from that each time and never
the other way round. The device is the one of the certificate, its key the one a row belongs to, and
the text is made from its name and a project name checked like one in `.mulebox.yml`: nothing the
device wrote is shown.

A question ends KEEP_S after it was last asked, and one the owner declined is refused as long.
A device has at most MOST that wait or were declined; past that its refusals are the plain ones.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from mulebox.common.config_reader import NAME_RE
from mulebox.coordinator.errors import BadRequest

TABLE = """CREATE TABLE IF NOT EXISTS permission_asks (
    ask_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    device_key TEXT NOT NULL,
    device TEXT NOT NULL,
    project TEXT NOT NULL,
    first_asked REAL NOT NULL,
    last_asked REAL NOT NULL,
    times INTEGER NOT NULL DEFAULT 1,
    waited_at REAL,
    woken_at REAL,
    declined_at REAL,
    declined_by TEXT,
    answered_at REAL
)"""
COMPOSE, PROJECT = KINDS = ("compose", "project")
KEEP_S = 7 * 86400.0
FORGET_S = 30 * 86400.0
MOST = 5
MAX_NAME = 100
WAITS_S = 75.0  # a command that waits says so every few seconds; one quiet this long gave up
SEEN, MOST_SEEN = "access_seen", 300
WAITING, ALLOWED, DECLINED, TAKEN_BACK, ENDED = ("waiting", "allowed", "declined", "taken_back", "ended")


@dataclass(frozen=True)
class May:
    """What one device may do now, as the gateway's table has it."""

    key: str
    name: str
    projects: Collection[str] = ()
    compose: Collection[str] = ()

    def has(self, kind: str, project: str) -> bool:
        return project in (self.compose if kind == COMPOSE else self.projects)


def checked(kind: Any, project: Any) -> tuple[str, str]:
    if kind not in KINDS:
        raise BadRequest(f"field 'kind' must be one of {', '.join(KINDS)}")
    if not isinstance(project, str) or len(project) > MAX_NAME or not NAME_RE.fullmatch(project):
        raise BadRequest(f"a project's name has letters, digits, '.', '_' and '-', {MAX_NAME} at most")
    return kind, project


def state(row: Any, may: May | None, now: float) -> str:
    """`may`: None when the device is trusted no more."""
    if may is not None and may.has(row["kind"], row["project"]):
        return ALLOWED
    if row["answered_at"] is not None:
        return TAKEN_BACK
    if row["declined_at"] is not None:
        return DECLINED if now < row["declined_at"] + KEEP_S else ENDED
    return WAITING if may is not None and now < row["last_asked"] + KEEP_S else ENDED


def view(row: Any, may: May | None, now: float) -> dict[str, Any]:
    """`about` is the project: a field called `project` would be taken out of what a device reads,
    as the project is not on its list (remote_views.py)."""
    ended = row["declined_at"] if row["declined_at"] is not None else row["last_asked"]
    return {"id": row["ask_id"], "kind": row["kind"], "about": row["project"], "device": row["device"],
            "state": state(row, may, now), "first_asked": row["first_asked"],
            "last_asked": row["last_asked"], "until": ended + KEEP_S,
            "job_waits": row["waited_at"] is not None and now - row["waited_at"] < WAITS_S}


def _of(conn: sqlite3.Connection, key: str) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM permission_asks WHERE device_key = ? ORDER BY first_asked",
                        (key,)).fetchall()


def get(conn: sqlite3.Connection, ask_id: Any, key: str | None = None) -> sqlite3.Row:
    """One question; with `key`, only that device's: another's is not told from one never asked."""
    row = conn.execute("SELECT * FROM permission_asks WHERE ask_id = ?",
                       (ask_id,)).fetchone() if isinstance(ask_id, str) else None
    if row is None or (key is not None and row["device_key"] != key):
        raise BadRequest("there is no such question", error_code="remote.ask_unknown")
    return row


def ask(conn: sqlite3.Connection, may: May, kind: str, project: str, now: float) -> dict[str, Any] | None:
    """The question for this, a new one or the one that waits; one declined comes back as that. None
    when the device has too many already."""
    conn.execute("DELETE FROM permission_asks WHERE last_asked < ?", (now - FORGET_S,))
    rows = _of(conn, may.key)
    same = [row for row in rows if (row["kind"], row["project"]) == (kind, project)]
    last = same[-1] if same else None
    held = state(last, may, now) if last is not None else ENDED
    if held in (DECLINED, ALLOWED):
        return view(last, may, now)
    if held == WAITING:
        conn.execute("UPDATE permission_asks SET last_asked = ?, times = times + 1, device = ? "
                     "WHERE ask_id = ?", (now, may.name, last["ask_id"]))
        return view(get(conn, last["ask_id"]), may, now)
    if sum(state(row, may, now) in (WAITING, DECLINED) for row in rows) >= MOST:
        return None
    ask_id = f"ask-{secrets.token_hex(6)}"
    conn.execute("INSERT INTO permission_asks (ask_id, kind, device_key, device, project, first_asked, "
                 "last_asked) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (ask_id, kind, may.key, may.name, project, now, now))
    return view(get(conn, ask_id), may, now)


def waiting(conn: sqlite3.Connection, devices: Collection[May], now: float) -> list[dict[str, Any]]:
    """The questions of `devices` that wait for an answer, oldest first."""
    found = [view(row, may, now) for may in devices for row in _of(conn, may.key)]
    return sorted((one for one in found if one["state"] == WAITING), key=lambda one: one["first_asked"])


def settle(conn: sqlite3.Connection, may: May, now: float) -> None:
    """Close the device's questions that the gateway's table has answered since, wherever the owner
    said yes, and let a command that waits for one look again."""
    done = [row["ask_id"] for row in _of(conn, may.key)
            if row["answered_at"] is None and may.has(row["kind"], row["project"])]
    for ask_id in done:
        answered(conn, ask_id, now)


def unsettled(conn: sqlite3.Connection, may: May) -> bool:
    """Whether `settle` has anything to write: asked at each request of a device, so only read."""
    return any(row["answered_at"] is None and may.has(row["kind"], row["project"])
               for row in _of(conn, may.key))


def answered(conn: sqlite3.Connection, ask_id: str, now: float) -> None:
    conn.execute("UPDATE permission_asks SET answered_at = ?, woken_at = ? WHERE ask_id = ?",
                 (now, now, ask_id))


def decline(conn: sqlite3.Connection, ask_id: str, by: str, now: float) -> None:
    conn.execute("UPDATE permission_asks SET declined_at = ?, declined_by = ?, woken_at = ? "
                 "WHERE ask_id = ? AND answered_at IS NULL AND declined_at IS NULL",
                 (now, by[:200], now, ask_id))


def wake(conn: sqlite3.Connection, key: str | None, now: float) -> None:
    """Whoever waits looks again; `key` None: every device's."""
    conn.execute("UPDATE permission_asks SET woken_at = ? WHERE answered_at IS NULL AND "
                 "(? IS NULL OR device_key = ?)", (now, key, key))


def waits(conn: sqlite3.Connection, ask_id: str, now: float | None) -> None:
    """A command waits for the answer; `now` None: it went away."""
    conn.execute("UPDATE permission_asks SET waited_at = ? WHERE ask_id = ?", (now, ask_id))


def seen(conn: sqlite3.Connection) -> list[str]:
    """The changes from away that the owner has seen on the dashboard (dashboard/access_news.py)."""
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (SEEN,)).fetchone()
    return json.loads(row[0]) if row else []


def mark_seen(conn: sqlite3.Connection, ids: list[str]) -> None:
    kept = list(dict.fromkeys([*seen(conn), *ids]))[-MOST_SEEN:]
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (SEEN, json.dumps(kept)))
