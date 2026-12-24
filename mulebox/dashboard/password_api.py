"""The dashboard's password from its Settings (M35.1; design.md, The dashboard's password, from the
dashboard).

    GET  /api/password            whether one is set, who may open the page without one, how many
                                  browsers are signed in, and what this page may do
    POST /api/password            {"password", "code"}: set one; {"password", "current" | "code"}:
                                  change it. Every other sign-in ends, this browser stays in
    POST /api/password/remove     {"current" | "code"}
    POST /api/password/sign-out   end every other sign-in; no proof, as it opens nothing up
    POST /api/password/not-now    hide an agent's ask

Setting the first one takes the owner's 2FA code, checked by the gateway (coordinator/
code_check.py), so nobody passing an open dashboard can lock the owner out. A wrong current
password counts with the sign-in page's wrong tries. Refused is 409 with `error`, `message` and,
while no try is taken, `wait_s`. What was done goes into the settings history, never the password.
"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import code_check
from mulebox.coordinator.errors import BadRequest
from mulebox.dashboard import cancel, keys, login, password, remote_route, signin
from mulebox.dashboard.remote_change import CODE
from mulebox.dashboard.session import LanAccess

_log = get_logger(__name__)
SHAPE = 'send {"password": "...", "code": "123456"} or {"password": "...", "current": "..."}\n'


class Refused(Exception):
    def __init__(self, error: str, text: str, wait_s: float = 0.0) -> None:
        super().__init__(text)
        self.error, self.wait_s = error, wait_s


MEANWHILE = Refused("dashboard.password_changed", "The password was changed meanwhile, on the "
                    "node or in another browser. Nothing was changed here.")


def has_code() -> bool:
    """Whether this node can check the owner's 2FA code, out of its jobs' reach."""
    if not remote_route.installed():
        return False
    said = remote_route.ask("list")
    return bool(said.get("ok", True) and said.get("protected")
                and said.get("two_factor") == "set")


def _view(request: web.Request, code: bool) -> dict[str, Any]:
    access = request.app.get(keys.LAN)
    if access is None:
        return {"lan": False, "set": False, "editable": False}
    access.refresh()
    address, port = access.listen
    signed_in = access.sessions.count() if access.password_hash is not None else 0
    here = login.sign_in_needed(request)  # this browser is one of them
    return {"lan": True, "set": access.password_hash is not None, "code": code,
            "url": f"{'https' if access.tls else 'http'}://{address}:{port}",
            "range": str(access.network), "tls": access.tls, "signed_in": signed_in,
            "others": signed_in - (1 if here else 0), "here": here,
            "min": password.MIN_LENGTH, "max": password.MAX_LENGTH,
            "editable": cancel.offered(request) and access.directory is not None}


async def _answer(request: web.Request, **more: Any) -> web.Response:
    code = await asyncio.to_thread(has_code) if keys.LAN in request.app else False
    return web.json_response({**_view(request, code), **more})


async def read(request: web.Request) -> web.Response:
    return await _answer(request)


async def _said(request: web.Request) -> tuple[LanAccess, dict[str, Any]]:
    cancel.check(request)
    access = request.app.get(keys.LAN)
    if access is None or access.directory is None:
        raise web.HTTPNotFound(text="this dashboard is not served to the network\n")
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not isinstance(said, dict) or not all(isinstance(value, str) for value in said.values()):
        raise web.HTTPBadRequest(text=SHAPE)
    access.refresh()
    return access, said


def _waits(access: LanAccess, who: str) -> None:
    wait = access.limiter.retry_after(who)
    if wait > 0:
        raise Refused("dashboard.password_wait",
                      f"Too many wrong tries. Try again in {math.ceil(wait)} s.", wait)


async def _prove(request: web.Request, access: LanAccess, said: dict[str, Any], what: str) -> None:
    """The owner's code, or the password in force; else Refused. Called holding `hashing`."""
    who = request.remote or ""
    if said.get("current") and access.password_hash is not None:
        _waits(access, who)
        if not await asyncio.to_thread(password.verify, said["current"], access.password_hash):
            access.limiter.failed(who)
            _log.warning("a wrong current password from %s", who)
            raise Refused("dashboard.password_wrong", "Wrong password. Nothing was changed.",
                          access.limiter.retry_after(who))
        access.limiter.succeeded(who)
        return
    code = said.get("code", "")
    if not CODE.fullmatch(code):
        raise Refused("remote.code_needed", "Type the six digits your authenticator app shows.")
    try:
        await asyncio.to_thread(code_check.confirm, code, what,
                                f"the dashboard, from {who or 'an unknown address'}",
                                asker=f"dashboard {who}")
    except BadRequest as exc:
        raise Refused(exc.error_code or "remote.internal", str(exc)) from None


async def _record(request: web.Request, what: str) -> None:
    """Into the settings history, answering an agent's ask. Best effort: the change stands."""
    try:
        await request.app[keys.CANCELLER].send(message(
            MessageType.ASKS, action="password_answer", what=what,
            by=f"the dashboard, from {request.remote or 'an unknown address'}"))
    except (CoordinatorError, OSError) as exc:
        _log.warning("the settings history did not take the password's change: %s", exc)


def _no(refused: Refused) -> web.Response:
    return web.json_response({"error": refused.error, "message": str(refused),
                              "wait_s": math.ceil(refused.wait_s)}, status=409)


async def save(request: web.Request) -> web.Response:
    access, said = await _said(request)
    new = said.get("password", "")
    if problem := password.check_new(new):
        return _no(Refused("dashboard.password_short", f"{problem[0].upper()}{problem[1:]}."))
    on_lan = login.on_lan(request)
    async with access.hashing:
        held = access.password_hash
        first = held is None
        try:
            await _prove(request, access, said,
                         f"{'setting' if first else 'changing'} the dashboard's password")
        except Refused as refused:
            return _no(refused)
        try:
            stored = await asyncio.to_thread(signin.turn_on, access.directory, new,
                                             access.configured, held)
        except signin.ChangedMeanwhile:
            return _no(MEANWHILE)
        ended = access.replace_password(stored)
        response = web.json_response({"done": "set" if first else "changed",
                                      "ended": max(0, ended - (0 if first or not on_lan else 1))})
        if on_lan:  # before anything is awaited: a change after this one ends it again
            login.sign_in(request, response)
    _log.info("dashboard password %s by %s", "set" if first else "changed", request.remote)
    await _record(request, "set" if first else "changed")
    return response


async def remove(request: web.Request) -> web.Response:
    access, said = await _said(request)
    async with access.hashing:
        held = access.password_hash
        if held is None:
            return web.json_response({"done": "removed", "ended": 0})
        try:
            await _prove(request, access, said, "removing the dashboard's password")
        except Refused as refused:
            return _no(refused)
        try:
            await asyncio.to_thread(signin.turn_off, access.directory, access.configured, held)
        except signin.ChangedMeanwhile:
            return _no(MEANWHILE)
        ended = access.replace_password(None)
    _log.warning("dashboard password removed by %s: any device in %s may open the dashboard",
                 request.remote, access.network)
    await _record(request, "removed")
    return web.json_response({"done": "removed", "ended": ended})


async def sign_out(request: web.Request) -> web.Response:
    access, _ = await _said(request)
    mine = request.cookies.get(login.COOKIE) if login.on_lan(request) else None
    ended = access.sessions.end_others(mine)
    _log.info("%d dashboard sign-ins ended by %s", ended, request.remote)
    return web.json_response({"done": "signed_out", "ended": ended})


async def not_now(request: web.Request) -> web.Response:
    cancel.check(request)
    await _record(request, "not_now")
    return web.json_response({"done": "not_now"})


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/password", read)
    if editable:
        app.router.add_post("/api/password", save)
        app.router.add_post("/api/password/remove", remove)
        app.router.add_post("/api/password/sign-out", sign_out)
        app.router.add_post("/api/password/not-now", not_now)
