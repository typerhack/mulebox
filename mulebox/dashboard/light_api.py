"""Light jobs on the dashboard (M16.18; the node's side: coordinator/light_api.py).

    GET  /api/light   each node's light place, the named jobs with what their runs say, the jobs
                      that would fit, the last changes with who made them, and `version`
    POST /api/light   {"nodes": [...], "jobs": [{project, job, kind, workflow}], "base": version}
                      replaces both lists; refused (409) when they changed since `base`

A change is the owner's on the dashboard, as with the Docker mirrors (mirrors_api.py).
"""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import light_api
from mulebox.dashboard import cancel, controls, keys
from mulebox.dashboard.mirrors_api import BY

_log = get_logger(__name__)


async def read(request: web.Request) -> web.Response:
    data = request.app[keys.DATA]

    def go() -> dict[str, Any]:
        with data.store.read() as conn:
            return light_api.view(conn, request.app[keys.CLOCK]())

    return web.json_response(await asyncio.to_thread(go))


async def change(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not (isinstance(said, dict) and isinstance(said.get("nodes"), list)
            and isinstance(said.get("jobs"), list) and isinstance(said.get("base"), str)):
        raise web.HTTPBadRequest(text='send {"nodes": [name], "jobs": [{project, job, kind, '
                                      'workflow}], "base": version}\n')
    asked = {"action": "set", "nodes": said["nodes"], "jobs": said["jobs"], "base": said["base"],
             "by": {"person": BY, "machine": str(request.remote or "")[:80]}}
    try:
        reply = await request.app[keys.CANCELLER].send(message(MessageType.LIGHT, **asked))
    except CoordinatorError as exc:
        raise controls.refused(exc, "change") from None
    _log.info("light jobs changed from the dashboard by %s", request.remote)
    return web.json_response(reply.body)


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/light", read)
    if editable:
        app.router.add_post("/api/light", change)
