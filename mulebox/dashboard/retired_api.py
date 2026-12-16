"""Retired projects on the dashboard (M33.4; option A of docs/design-system/m33/retired.html,
with a page of its own; the node's side: coordinator/retire_api.py).

    GET  /api/retired?before=            every retirement in force, past ones a page at a
                                         time (`next_before`), the projects retired now, and
                                         the rule that retires by itself with every project
                                         due next
    GET  /api/retired/preview?project=   what retiring it would remove and keep, what holds it
    POST /api/retired/retire  {"project", "reason"?}
    POST /api/retired/back    {"project"}
    POST /api/retired/keep    {"project"}: "Keep it", its clock for retiring by itself restarts
    POST /api/retired/auto    {"days": 0|15|30|60, "include_kept": bool}

Reading comes from the dashboard's read-only store. The rest needs the controls on and is
protected like them (cancel.check); it goes through the canceller's `mulebox rpc` as the
`retire` request, so every rule (what holds a project, the generation of its cleanup) stays in
the coordinator. The dashboard is the owner's: a retirement from here needs no code.
"""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.dashboard import cancel, controls, keys

_log = get_logger(__name__)
_ACTIONS = {"retire": "retire", "back": "back", "keep": "keep", "auto": "auto"}


async def listing(request: web.Request) -> web.Response:
    app = request.app
    said = request.query.get("before", "")
    if said and not said.isdigit():
        raise web.HTTPBadRequest(text="before takes the next_before of the page before\n")
    body = await asyncio.to_thread(app[keys.DATA].retired, app[keys.CLOCK](),
                                   int(said) if said else None)
    return web.json_response({**body, "editable": cancel.offered(request)})


async def preview(request: web.Request) -> web.Response:
    project = request.query.get("project", "")
    if not project:
        raise web.HTTPBadRequest(text="name the project: ?project=<name>\n")
    app = request.app
    found = await asyncio.to_thread(app[keys.DATA].retire_preview, project, app[keys.CLOCK]())
    if found is None:
        raise web.HTTPNotFound(text=f"no project {project} has run here\n")
    return web.json_response(found)


def _body(said: Any, action: str) -> dict[str, Any]:
    said = said if isinstance(said, dict) else {}
    if action == "auto":
        days = said.get("days")
        if not isinstance(days, int) or isinstance(days, bool):
            raise web.HTTPBadRequest(text="send {\"days\": 0|15|30|60, \"include_kept\": bool}\n")
        return {"days": days, "include_kept": said.get("include_kept") is True}
    project = said.get("project")
    if not isinstance(project, str) or not project:
        raise web.HTTPBadRequest(text="send {\"project\": name}\n")
    reason = said.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise web.HTTPBadRequest(text="reason must be text\n")
    return {"project": project, **({"why": reason.strip()[:300]}
                                   if action == "retire" and reason and reason.strip() else {})}


def _post(action: str):
    async def handle(request: web.Request) -> web.Response:
        cancel.check(request)
        try:
            said = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="send JSON\n") from None
        body = {"action": _ACTIONS[action], **_body(said, action),
                "by": {"person": "the dashboard", "machine": str(request.remote or "")[:80]}}
        try:
            reply = await request.app[keys.CANCELLER].send(message(MessageType.RETIRE, **body))
        except CoordinatorError as exc:
            raise controls.refused(exc, "project") from None
        _log.info("retired: %s %s from the dashboard by %s", action, body.get("project", ""),
                  request.remote)
        return web.json_response(reply.body)
    return handle


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/retired", listing)
    app.router.add_get("/api/retired/preview", preview)
    if editable:
        for action in _ACTIONS:
            app.router.add_post(f"/api/retired/{action}", _post(action))
