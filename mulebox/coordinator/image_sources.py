"""Where the node's jobs pull Docker images from (M16.17; design.md, Docker mirrors).

One ordered list for every node (`project` ""), Docker Hub alone until someone changes it, and
optionally one per project, which goes first (common/image_sources.py). The owner changes them
from the dashboard or the CLI, and so may an agent on a dev machine (the owner's decision,
2026-12-19); a device from away may not (principal.py). Every change is kept with who made it
(`by`, as the client said; `origin`, where it came from). A claimed job carries its project's
order as `image_sources` (worker_api.py), only when it is not Docker Hub alone, so a node with
no mirror sees no change.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import image_sources as sources
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict
from mulebox.coordinator.image_source_tables import TABLES  # noqa: F401 - the schema
from mulebox.coordinator.principal import origin

NODE = ""  # the list for every node
MAX_CHANGES = 20
ACTIONS = ("read", "set", "add", "remove", "move", "clear")


def own(conn: sqlite3.Connection, project: str) -> list[str] | None:
    """The list kept for `project` (NODE: every node's), or None when there is none."""
    row = conn.execute("SELECT sources FROM image_sources WHERE project = ?",
                       (project,)).fetchone()
    try:
        found = json.loads(row[0]) if row is not None else None
    except ValueError:
        return None
    return [s for s in found if isinstance(s, str)] if isinstance(found, list) else None


def for_project(conn: sqlite3.Connection, project: str) -> list[str]:
    """A job's order: the project's own list, then the node's (common/image_sources.resolve)."""
    return sources.resolve(own(conn, project) if project else None, own(conn, NODE))


def claim_fields(conn: sqlite3.Connection, project: str) -> dict[str, Any]:
    order = for_project(conn, project)
    return {} if order == list(sources.DEFAULT) else {"image_sources": order}


def _changed(current: list[str], action: str, body: dict[str, Any]) -> list[str] | None:
    """The list after `action`; None to remove a project's own list."""
    if action == "clear":
        return None
    if action == "set":
        return sources.clean(v.strings(body, "sources", non_empty=True))
    entry = sources.normalize(v.text(body, "source"))
    rest = [s for s in current if s != entry]
    if action == "remove":
        if entry not in current:
            raise sources.SourceError(f"{entry} is not in the list")
        return sources.clean(rest)
    at = v.integer(body, "at", len(rest) + 1 if action == "add" else 1, low=1)
    if action == "move" and entry not in current:
        raise sources.SourceError(f"{entry} is not in the list; add it first")
    if action == "add" and entry in current:
        raise sources.SourceError(f"{entry} is already in the list; move it instead")
    rest.insert(min(at, len(rest) + 1) - 1, entry)
    return sources.clean(rest)


def _save(conn: sqlite3.Connection, project: str, found: list[str] | None, by: Any,
          came: str, now: float) -> None:
    said = json.dumps(by, sort_keys=True) if by else None
    text = json.dumps(found) if found is not None else None
    if found is None:
        conn.execute("DELETE FROM image_sources WHERE project = ?", (project,))
    else:
        conn.execute("INSERT OR REPLACE INTO image_sources (project, sources, by, origin, at) "
                     "VALUES (?, ?, ?, ?, ?)", (project, text, said, came, now))
    conn.execute("INSERT INTO image_source_changes (project, sources, by, origin, at) VALUES "
                 "(?, ?, ?, ?, ?)", (project, text, said, came, now))


def changes(conn: sqlite3.Connection, project: str) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT project, sources, by, origin, at FROM image_source_changes "
                        "WHERE project IN (?, ?) ORDER BY seq DESC LIMIT ?",
                        (project, NODE, MAX_CHANGES)).fetchall()
    return [{"project": r[0] or None, "sources": json.loads(r[1]) if r[1] else None,
             "by": json.loads(r[2]) if r[2] else None, "origin": r[3], "at": r[4]}
            for r in rows]


def view(conn: sqlite3.Connection, project: str) -> dict[str, Any]:
    node = own(conn, NODE)
    found = {"node": node or list(sources.DEFAULT), "node_set": node is not None,
             "changes": changes(conn, project)}
    if project:
        found |= {"project": project, "own": own(conn, project),
                  "order": for_project(conn, project)}
    return found


def _check_base(conn: sqlite3.Connection, project: str, current: list[str], body: dict[str, Any]) -> None:
    """With `base`, the list the change was made from (the dashboard's), refuse it when the list
    changed since, so a change made meanwhile (an agent's, a terminal's) is never overwritten
    unseen. Without it (the CLI's) the change applies to the list as it is."""
    if "base" not in body:
        return
    base = body["base"]
    if not isinstance(base, list) or not all(isinstance(s, str) for s in base):
        raise BadRequest("field 'base' must be a list of sources")
    if list(base) != current:
        last = changes(conn, project)
        who = next((c for c in last if (c["project"] or NODE) == project), None)
        maker = (who or {}).get("by") or {}
        name = maker.get("agent") or maker.get("person") or maker.get("machine") or "someone"
        whose = f"{project}'s list" if project else "every node's list"
        raise Conflict(f"{whose} was changed meanwhile by {name}; look again and make the "
                       "change on the list as it is now")


def handle(req: Request) -> Message:
    """`action`: read, set (`sources`, the whole list), add (`source`, `at` from 1, default the
    end), remove, move (`source`, `at`), or clear (a project's own list goes; the node's goes
    back to Docker Hub alone). `project` for a project's list, none for every node's; `base`,
    optional, the list a change was made from (refused when the list changed since)."""
    body = req.body
    action = v.text(body, "action", "read")
    if action not in ACTIONS:
        raise BadRequest(f"action must be one of {', '.join(ACTIONS)}")
    project = v.text(body, "project", NODE) or NODE
    if project != project.strip():
        raise BadRequest("field 'project' must be a project's name, with no spaces around it")
    by = body.get("by") if isinstance(body.get("by"), dict) else None
    with req.store.write() as conn:
        if action != "read":
            current = own(conn, project) or ([] if project else list(sources.DEFAULT))
            _check_base(conn, project, current, body)
            try:
                found = _changed(current, action, body)
            except sources.SourceError as exc:
                raise BadRequest(str(exc), error_code="mirrors.invalid") from None
            _save(conn, project, found, by, origin(req.caller), req.now)
        reply = view(conn, project)
    return req.reply(MessageType.MIRRORS_OK, reply)
