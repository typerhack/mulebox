"""The owner's two-factor codes, from the dashboard's Settings (M35.3; design.md, 2FA without a
relay).

    GET  /api/two-factor          {"state": "on" | "off" | "key" | "cannot" | "unknown",
                                   "since", "key_until", "why"}
    POST /api/two-factor/begin    {"key"}: the new secret as text and as a QR code's rows
    POST /api/two-factor/finish   {"key", "code"}: kept, once the app's first code came back

`key` is the one-time key `mulebox 2fa setup --on-page` showed the owner at the end of the sudo
step: without it the gateway shows nothing, so an open dashboard cannot turn 2FA on for someone
passing by, nor for a job. The secret goes out in that one answer, never into a log or a cache.
Refused is 409 with the gateway's `error` and `message`. Turning 2FA off is not here.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from aiohttp import web

from mulebox.dashboard import cancel, login, remote_route
from mulebox.dashboard.remote_change import CODE, done

SHAPE = 'send {"key": "ABCD-..."}, and to finish "code": "123456" too\n'
MOST_KEY = 64


def view() -> dict[str, Any]:
    if sys.platform != "linux":
        return {"state": "cannot"}
    said = remote_route.ask("list") if remote_route.installed() else {}
    if said.get("ok") is False:  # set up here, and not read: never said to be off
        return {"state": "unknown", "why": said.get("message")}
    if not said.get("protected"):  # none, or the store for trying out, which jobs can read
        return {"state": "off"}
    if said.get("two_factor") == "set":
        return {"state": "on", "since": said.get("two_factor_since")}
    until = said.get("two_factor_key_until")
    return {"state": "key", "key_until": until} if until else {"state": "off"}


async def read(request: web.Request) -> web.Response:
    return web.json_response({**await asyncio.to_thread(view),
                              "editable": cancel.offered(request),
                              "plain": login.on_lan(request) and request.scheme != "https"})


async def _ask(request: web.Request, command: str, fields: tuple[str, ...]) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not isinstance(said, dict) or not all(isinstance(said.get(f), str) for f in fields):
        raise web.HTTPBadRequest(text=SHAPE)
    if len(said["key"]) > MOST_KEY or ("code" in fields and not CODE.fullmatch(said["code"])):
        raise web.HTTPBadRequest(text=SHAPE)
    reply = await asyncio.to_thread(remote_route.ask, command, **{f: said[f] for f in fields})
    if reply.get("error") == "remote.request_invalid" and "unknown command" in str(
            reply.get("message")):
        reply = {"ok": False, "error": "node.too_old", "message": "The node's gateway is older "
                 "than its mulebox. `mulebox setup` upgrades it."}
    answer = done(reply, command)
    answer.headers["Cache-Control"] = "no-store"
    return answer


async def begin(request: web.Request) -> web.Response:
    return await _ask(request, "two_factor_begin", ("key",))


async def finish(request: web.Request) -> web.Response:
    return await _ask(request, "two_factor_finish", ("key", "code"))


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/two-factor", read)
    if editable:
        app.router.add_post("/api/two-factor/begin", begin)
        app.router.add_post("/api/two-factor/finish", finish)
