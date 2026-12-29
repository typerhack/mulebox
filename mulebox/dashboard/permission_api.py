"""A dev machine's question to the owner, answered on the node's dashboard, and what was changed from
away (design.md, M36.5):

    GET  /api/permission?id=ask-...   the question as it stands
    POST /api/permission              {"id", "answer": "allow", "code": "123456"} or "not_now"
    POST /api/permission/take         {"fingerprint", "kind", "project"}: a permission taken back (no code)
    POST /api/permission/seen         {"ids": [...]}: changes from away the owner has seen

An answer names the question and nothing else: whose it is and what it is about come from the
coordinator's table, what is allowed from the gateway's, and the gateway alone checks the code
(permission.rs, `allow`). Both dashboards have the first two (dashboard/away/permission.py)."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common import away_allow
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import permission_asks
from mulebox.coordinator.errors import BadRequest
from mulebox.dashboard import access_news, cancel, keys, remote_change, remote_route
from mulebox.dashboard.away.permission import body_of

_log = get_logger(__name__)
TAKE = 'send {"fingerprint": ..., "kind": "compose" or "project", "project": ...}\n'


def _refused(reply: dict[str, Any]) -> web.Response:
    return web.json_response({"error": reply.get("error"), "message": reply.get("message")}, status=409)


async def _standing(request: web.Request, ask: str, fresh: bool = False) -> tuple[dict[str, Any], str]:
    """The question by the gateway's table, and its device's key. The gateway is asked anew only for an
    answer (`fresh`), as each ask runs a program (and sudo): a page that reads takes what the notices
    have (`DashboardData.access`), and for a question nobody asked nothing is started."""
    data, now = request.app[keys.DATA], request.app[keys.CLOCK]()

    def go() -> tuple[dict[str, Any], str]:
        with data.store.read() as conn:
            row = permission_asks.get(conn, ask)
        if not fresh:
            access = data.access() or {"ok": False}
        else:
            access = remote_route.ask("news") if remote_route.installed() else {"ok": False}
        if access.get("ok") is False:
            raise web.HTTPServiceUnavailable(text=f"{access.get('message') or 'the gateway does not answer'}\n")
        with data.store.read() as conn:  # again: the gateway may have taken seconds
            row = permission_asks.get(conn, ask)
            one = permission_asks.view(row, access_news.of(access, row["device_key"]), now)
            return access_news.with_known(conn, one), row["device_key"]

    try:
        return await asyncio.to_thread(go)
    except BadRequest as exc:
        raise web.HTTPNotFound(text=f"{exc}\n") from None


async def read(request: web.Request) -> web.Response:
    ask = request.query.get("id", "")
    if not away_allow.ASK_ID.fullmatch(ask):
        raise web.HTTPNotFound(text="no such question\n")
    return web.json_response((await _standing(request, ask))[0])


async def _tell(request: web.Request, action: str, **body: Any) -> None:
    try:
        await request.app[keys.CANCELLER].send(message(MessageType.PERMISSION, action=action, **body))
    except CoordinatorError as exc:
        raise web.HTTPBadGateway(text=f"{exc}\n") from None


async def answer(request: web.Request) -> web.Response:
    cancel.check(request)
    ask, said, code = await body_of(request)
    one, key = await _standing(request, ask, fresh=True)
    if one["state"] != permission_asks.WAITING:
        return web.json_response(one)
    if said == "not_now":
        await _tell(request, "decline", ask=ask, by=f"the dashboard, from {request.remote or 'an unknown address'}")
        return web.json_response({**one, "state": permission_asks.DECLINED,
                                  "until": request.app[keys.CLOCK]() + permission_asks.KEEP_S})
    reply = await asyncio.to_thread(remote_route.ask, "allow", fingerprint=key, kind=one["kind"],
                                    project=one["about"], **({"code": code} if code else {}))
    if reply.get("ok") is False:
        return _refused(reply)
    _log.info("%s of %s allowed for %s from the dashboard by %s", one["kind"], one["about"], one["device"],
              request.remote)
    request.app[keys.DATA].access_changed()
    try:
        await _tell(request, "answered", ask=ask)
    except (web.HTTPBadGateway, OSError) as exc:  # the yes stands; a command that waits looks by itself
        _log.warning("the coordinator was not told of the answer: %s", exc)
    return web.json_response({**one, "state": permission_asks.ALLOWED})


async def take(request: web.Request) -> web.Response:
    cancel.check(request)
    said = await _json(request)
    if set(said) != {"fingerprint", "kind", "project"} or said["kind"] not in permission_asks.KINDS or not all(
            isinstance(value, str) and 0 < len(value) <= 200 for value in said.values()):
        raise web.HTTPBadRequest(text=TAKE)
    reply = await asyncio.to_thread(remote_route.ask, "take", **said)
    request.app[keys.DATA].access_changed()
    return remote_change.done(reply, f"{said['kind']} of {said['project']} taken back")


async def seen(request: web.Request) -> web.Response:
    cancel.check(request)
    ids = (await _json(request)).get("ids")
    if not isinstance(ids, list) or not 0 < len(ids) <= 50 or not all(isinstance(i, str) and i for i in ids):
        raise web.HTTPBadRequest(text='send {"ids": [...]}\n')
    await _tell(request, "seen", ids=ids)
    return web.json_response({"seen": len(ids)})


async def _json(request: web.Request) -> dict[str, Any]:
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not isinstance(said, dict):
        raise web.HTTPBadRequest(text="send JSON\n")
    return said


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/permission", read)
    if editable:
        app.router.add_post("/api/permission", answer)
        app.router.add_post("/api/permission/take", take)
        app.router.add_post("/api/permission/seen", seen)
