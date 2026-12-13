"""Smart or standard CI, the owner's switch (M34.7, design.md, Smart or standard).

Smart is the default: CI's question (passed.py) is answered, so the jobs equal to a verified
pass may be skipped. Standard is today's behaviour: every question gets no, so every CI job runs,
and nothing is recorded. A node default (`project` "") and a setting per project, the project's
own winning; the switch lives on the node, so it takes effect at once with no workflow edit.
Every switch is kept with who made it (`by`, as the client said; `origin`, where it came from).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.gate_answers import MODE_TABLES as TABLES  # noqa: F401 - the schema
from mulebox.coordinator.principal import OWNER_ROLE, origin

SMART, STANDARD = "smart", "standard"
MODES = (SMART, STANDARD)
NODE = ""  # the node's default
MAX_CHANGES = 10



def _row(conn: sqlite3.Connection, project: str) -> sqlite3.Row | None:
    return conn.execute("SELECT mode FROM gate_modes WHERE project = ?", (project,)).fetchone()


def mode_for(conn: sqlite3.Connection, project: str) -> tuple[str, str]:
    """(smart or standard, where that comes from: `project`, `node default` or `default`)."""
    own = _row(conn, project) if project else None
    if own is not None:
        return own[0], "project"
    node = _row(conn, NODE)
    if node is not None:
        return node[0], "node default"
    return SMART, "default"


def _set(conn: sqlite3.Connection, project: str, mode: str | None, by: Any, came: str,
         now: float) -> None:
    said = json.dumps(by, sort_keys=True) if by else None
    if mode is None:
        conn.execute("DELETE FROM gate_modes WHERE project = ?", (project,))
    else:
        conn.execute("INSERT OR REPLACE INTO gate_modes (project, mode, by, origin, at) "
                     "VALUES (?, ?, ?, ?, ?)", (project, mode, said, came, now))
    conn.execute("INSERT INTO gate_mode_changes (project, mode, by, origin, at) VALUES "
                 "(?, ?, ?, ?, ?)", (project, mode, said, came, now))


def changes(conn: sqlite3.Connection, project: str) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT project, mode, by, origin, at FROM gate_mode_changes WHERE "
                        "project IN (?, ?) ORDER BY seq DESC LIMIT ?",
                        (project, NODE, MAX_CHANGES)).fetchall()
    return [{"project": r[0] or None, "mode": r[1], "by": json.loads(r[2]) if r[2] else None,
             "origin": r[3], "at": r[4]} for r in rows]


def handle(req: Request) -> Message:
    """`action`: read, smart, standard, or clear (the project goes back to the node's default);
    `project`, or `default: true` for the node's default."""
    body = req.body
    action = v.text(body, "action", "read")
    if action not in ("read", "clear", *MODES):
        raise BadRequest("action must be read, smart, standard or clear")
    node = v.flag(body, "default")
    project = NODE if node else v.text(body, "project")
    if node and action == "clear":
        raise BadRequest("the node's default cannot be cleared; set it to smart or standard")
    if node and action != "read" and req.caller.role != OWNER_ROLE:
        raise BadRequest("the node's default is the owner's to change: switch this project "
                        "instead, or ask the owner", error_code="gate.owner_only")
    by = body.get("by") if isinstance(body.get("by"), dict) else None
    with req.store.write() as conn:
        if action != "read":
            _set(conn, project, None if action == "clear" else action, by, origin(req.caller),
                 req.now)
        mode, came = mode_for(conn, project)
        found = {"project": project or None, "mode": mode, "from": came,
                 "changes": changes(conn, project)}
    return req.reply(MessageType.GATE_OK, found)
