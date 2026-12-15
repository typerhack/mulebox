"""Smart or standard CI on the dashboard (M34.7, the owner's pick: option A of
docs/design-system/m34/smart-ci.html; the node's side: coordinator/gate_mode.py).

    GET  /api/gate    the node default, every project CI asked about or set, each with its mode,
                      where that comes from, its own setting's maker, whether its CI asks and what
                      the node answered this week, and the recent switches
    POST /api/gate    {"project": name | "default": true, "mode": "smart" | "standard" | "default"}
                      switches it ("default" gives a project back to the node default); the `gate`
                      request `mulebox gate on|off|clear` sends, through the canceller's
                      `mulebox rpc`, so its rules stay in the coordinator

A project is listed once its CI asked the node (`mulebox passed`) or it has a setting of its own:
the node cannot tell which other projects have CI. Reading comes from the read-only store.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError
from mulebox.common.log import get_logger
from mulebox.coordinator import gate_mode
from mulebox.dashboard import cancel, controls, keys

_log = get_logger(__name__)
WEEK_S = 7 * 86400
CHANGES = 20
_WIRE = {"smart": "smart", "standard": "standard", "default": "clear"}


def _maker(raw: Any) -> Any:
    return json.loads(raw) if isinstance(raw, str) and raw else None


def body(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    """What the window shows (the module's docstring)."""
    mode, came = gate_mode.mode_for(conn, gate_mode.NODE)
    own = {row[0]: {"mode": row[1], "by": _maker(row[2]), "origin": row[3], "at": row[4]}
           for row in conn.execute("SELECT project, mode, by, origin, at FROM gate_modes")}
    asked = {row[0]: {"last_asked": row[1], "asked_week": row[2] or 0, "skipped_week": row[3] or 0}
             for row in conn.execute(
                 "SELECT project, MAX(asked_at), SUM(asked_at >= ?), SUM(asked_at >= ? AND passed) "
                 "FROM gate_answers GROUP BY project", (now - WEEK_S, now - WEEK_S))}
    names = sorted((set(own) | set(asked)) - {gate_mode.NODE})
    projects = []
    for name in names:
        found, where = gate_mode.mode_for(conn, name)
        projects.append({"project": name, "mode": found, "from": where,
                         "own": own.get(name), **asked.get(name, {"last_asked": None})})
    changes = [{"project": row[0] or None, "mode": row[1], "by": _maker(row[2]),
                "origin": row[3], "at": row[4]}
               for row in conn.execute("SELECT project, mode, by, origin, at FROM "
                                       "gate_mode_changes ORDER BY seq DESC LIMIT ?", (CHANGES,))]
    node = own.get(gate_mode.NODE)
    return {"default": {"mode": mode, "from": came, **({"by": node["by"], "at": node["at"]}
                                                        if node else {})},
            "projects": projects, "changes": changes, "now": now}


async def read(request: web.Request) -> web.Response:
    data = request.app[keys.DATA]

    def go() -> dict[str, Any]:
        with data.store.read() as conn:
            return body(conn, request.app[keys.CLOCK]())

    return web.json_response(await asyncio.to_thread(go))


async def switch(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="send {\"project\": ..., \"mode\": ...} as JSON\n") from None
    said = said if isinstance(said, dict) else {}
    mode = said.get("mode")
    wire = _WIRE.get(mode) if isinstance(mode, str) else None
    node = said.get("default") is True
    project = said.get("project")
    one = node != (isinstance(project, str) and bool(project))  # exactly one target
    if wire is None or not one or ("project" in said and node) or (node and wire == "clear"):
        raise web.HTTPBadRequest(text="send {\"project\": name, \"mode\": smart|standard|default} "
                                      "or {\"default\": true, \"mode\": smart|standard}\n")
    wanted = {"action": wire, **({"default": True} if node else {"project": project}),
              "by": {"person": "the dashboard", "machine": str(request.remote or "")[:80]}}
    try:
        reply = await request.app[keys.CANCELLER].gate(wanted)
    except CoordinatorError as exc:
        raise controls.refused(exc, "switch") from None
    _log.info("gate %s: %s from the dashboard by %s", "default" if node else project, wire,
              request.remote)
    return web.json_response(reply.body)


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/gate", read)
    if editable:
        app.router.add_post("/api/gate", switch)
