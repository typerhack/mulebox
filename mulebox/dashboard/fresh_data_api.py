"""Data projects keep fresh, on the dashboard's Settings (M16.23; coordinator/fresh_data.py).

    POST /api/fresh-data   {"action": "fetch", "node", "project", "name"} or
                           {"action": "off"|"on", "project", "name"}

What there is comes with the machines the page already hears of as they change: each row's
`fresh_data`, and `data_off` beside them (machines.py).
"""

from __future__ import annotations

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.dashboard import cancel, controls, keys
from mulebox.dashboard.mirrors_api import BY

_log = get_logger(__name__)
FIELDS = ("action", "node", "project", "name")


async def change(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    asked = {key: said[key] for key in FIELDS if key in said} if isinstance(said, dict) else {}
    if not (all(isinstance(value, str) and value for value in asked.values())
            and {"action", "project", "name"} <= set(asked)
            and (asked["action"] != "fetch" or "node" in asked)):
        raise web.HTTPBadRequest(text='send {"action": "fetch"|"off"|"on", "project", "name"}, '
                                      'and "node" to fetch\n')
    try:
        reply = await request.app[keys.CANCELLER].send(message(MessageType.DATA, **asked, by=BY))
    except CoordinatorError as exc:
        raise controls.refused(exc, "change") from None
    _log.info("data %s/%s: %s from the dashboard by %s", asked["project"], asked["name"],
              asked["action"], request.remote)
    return web.json_response(reply.body)


def add_routes(app: web.Application, editable: bool) -> None:
    if editable:
        app.router.add_post("/api/fresh-data", change)
