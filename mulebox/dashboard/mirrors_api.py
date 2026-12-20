"""Docker mirrors on the dashboard (M16.17, the owner's pick: option B of
docs/design-system/m16/mirrors.html; the node's side: coordinator/image_sources.py).

    GET  /api/mirrors   every node's list (Docker Hub alone until changed), each project's own
                        list, the projects that have sent a job (to give one its own list), each
                        list's latest changes with who made them and from where, and the rules a
                        source is checked by (common/image_sources.py), so the page says the same
    POST /api/mirrors   {"project": name | "", "sources": [...] | null, "base": [...]} replaces
                        that list, the `set` of `mulebox mirrors set`; null takes a project's own
                        list away (or gives every node Docker Hub alone again), the `clear`.
                        `project` is exactly "" for every node's list, else a name with nothing
                        blank around it. `base` is the list the change was made from: the
                        coordinator refuses the change (409) when the list changed since, so an
                        agent's change made meanwhile is never overwritten unseen. Sent through
                        the canceller's `mulebox rpc`, so every rule stays in the coordinator

A change is the owner's on the dashboard (the owner's decision, 2026-12-20): the dashboard is
the owner's LAN tool, and the coordinator records its origin as `dashboard`. Reading comes from
the read-only store.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common import image_sources as sources
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import image_sources, line_rules, retired
from mulebox.dashboard import cancel, controls, keys

_log = get_logger(__name__)
CHANGES = 20  # per list
BY = "the dashboard"


def _lists(conn: sqlite3.Connection) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for (project,) in conn.execute("SELECT project FROM image_sources WHERE project != ?",
                                   (image_sources.NODE,)):
        own = image_sources.own(conn, project)
        if own:
            found[project] = own
    return dict(sorted(found.items()))


def _changes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT project, sources, by, origin, at FROM (SELECT *, ROW_NUMBER() OVER "
        "(PARTITION BY project ORDER BY seq DESC) AS nth FROM image_source_changes) "
        "WHERE nth <= ? ORDER BY seq DESC", (CHANGES,)).fetchall()
    out = []
    for project, text, by, came, at in rows:
        try:
            listed, maker = (json.loads(text) if text else None), (json.loads(by) if by else None)
        except ValueError:
            continue
        out.append({"project": project or None, "sources": listed, "by": maker,
                    "origin": came, "at": at})
    return out


def body(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    """What the Settings window's Docker mirrors category shows (the module's docstring)."""
    node = image_sources.own(conn, image_sources.NODE)
    gone = retired.names(conn)  # a retired project is offered no list, as in the Order window
    known = sorted((entry for entry in line_rules.project_activity(conn, now)
                    if entry["name"] not in gone), key=lambda entry: -(entry["last_run"] or 0))
    return {"node": node or list(sources.DEFAULT), "node_set": node is not None,
            "projects": _lists(conn), "known": [entry["name"] for entry in known],
            "changes": _changes(conn), "hub": sources.HUB, "max": sources.MAX_SOURCES,
            "max_length": sources.MAX_LENGTH, "now": now}


async def read(request: web.Request) -> web.Response:
    data = request.app[keys.DATA]

    def go() -> dict[str, Any]:
        with data.store.read() as conn:
            return body(conn, request.app[keys.CLOCK]())

    return web.json_response(await asyncio.to_thread(go))


def wanted(said: Any) -> dict[str, Any]:
    """The `mirrors` request for a POST's body; HTTPBadRequest for one that is not a change."""
    shape = ("send {\"project\": name or \"\" for every node, \"sources\": [source, ...] or null, "
             "\"base\": [source, ...]}\n")
    if not isinstance(said, dict):
        raise web.HTTPBadRequest(text=shape)
    project, base = said.get("project"), said.get("base", ...)
    if not isinstance(project, str) or project.strip() != project:  # "  " never means every node
        raise web.HTTPBadRequest(text=shape)
    if base is not ... and not (isinstance(base, list) and all(isinstance(s, str) for s in base)):
        raise web.HTTPBadRequest(text=shape)
    listed = said.get("sources", ...)
    if listed is ... or (listed is not None and not (
            isinstance(listed, list) and listed and all(isinstance(s, str) for s in listed))):
        raise web.HTTPBadRequest(text=shape)
    return {**({"project": project} if project else {}), **({} if base is ... else {"base": base}),
            **({"action": "clear"} if listed is None else {"action": "set", "sources": listed})}


async def change(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="send the change as JSON\n") from None
    asked = {**wanted(said), "by": {"person": BY, "machine": str(request.remote or "")[:80]}}
    try:
        reply = await request.app[keys.CANCELLER].send(message(MessageType.MIRRORS, **asked))
    except CoordinatorError as exc:
        raise controls.refused(exc, "change") from None
    _log.info("mirrors %s: %s from the dashboard by %s", asked.get("project", "every node"),
              asked["action"], request.remote)
    return web.json_response(reply.body)


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/mirrors", read)
    if editable:
        app.router.add_post("/api/mirrors", change)
