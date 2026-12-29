"""Changes to remote access from the dashboard's Remote access page (M27.10 part 2): the limits
for each device and the projects a device may use from away, compose ones included. The gateway
decides what raises exposure and needs the owner's 2FA code (exposure.rs: a raised limit, an
added project); one that lowers it passes with none. The page sends the code it was given, never
keeps it, and the gateway's refusal (`remote.code_needed`, `remote.code_wrong`, a lock-out) comes
back as it said it, with 409.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from aiohttp import web

from mulebox.dashboard import cancel, remote_route

_log = logging.getLogger(__name__)
LIMITS = ("sessions", "uploads", "upload_bytes", "watches", "queued_jobs")
CODE = re.compile(r"\d{6}")
MOST_PROJECTS = 200
# How a refusal leaves things (trial.rs, lock.rs): whether the lock was put back as it was and how it stands
# now, or `shut` when it is shut and only its line in the audit log is missing.
SAID = ("put_back", "away", "always", "until", "shut")


def done(reply: dict[str, Any], what: str) -> web.Response:
    """The gateway's reply, or its refusal as 409 with its own words."""
    if reply.get("ok") is False:
        return web.json_response({key: reply.get(key) for key in ("error", "message", *SAID) if key in reply
                                  or key in ("error", "message")}, status=409)
    _log.info("remote access: %s from the dashboard", what)
    return web.json_response(reply)


async def said_of(request: web.Request, shape: str) -> dict[str, Any]:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not isinstance(said, dict):
        raise web.HTTPBadRequest(text=shape)
    return said


def code_of(said: dict[str, Any], shape: str) -> dict[str, str]:
    code = said.get("code")
    if code in (None, ""):
        return {}
    if not isinstance(code, str) or not CODE.fullmatch(code):
        raise web.HTTPBadRequest(text=shape)
    return {"code": code}


def _names(listed: Any, shape: str) -> list[str]:
    ok = (isinstance(listed, list) and len(listed) <= MOST_PROJECTS
          and all(isinstance(n, str) and n.strip() == n and 0 < len(n) <= 200 for n in listed))
    if not ok:
        raise web.HTTPBadRequest(text=shape)
    return list(dict.fromkeys(listed))


async def limits(request: web.Request) -> web.Response:
    shape = 'send {"set": {"uploads": 2, ...}, "code": "123456" when raising one}\n'
    said = await said_of(request, shape)
    change = said.get("set")
    if (not isinstance(change, dict) or not change or set(change) - set(LIMITS)
            or not all(type(v) is int and v >= 0 for v in change.values())):
        raise web.HTTPBadRequest(text=shape)
    reply = await asyncio.to_thread(remote_route.ask, "limits", set=change,
                                    **code_of(said, shape))
    return done(reply, f"limits set to {change}")


async def projects(request: web.Request) -> web.Response:
    shape = ('send {"name": device, "set": [project, ...]} or {"name", "compose": [...]}, with '
             '"code": "123456" when adding one\n')
    said = await said_of(request, shape)
    name = said.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise web.HTTPBadRequest(text=shape)
    kinds = [key for key in ("set", "compose") if key in said]
    if len(kinds) != 1:
        raise web.HTTPBadRequest(text=shape)
    listed = _names(said[kinds[0]], shape)
    reply = await asyncio.to_thread(remote_route.ask, "projects", name=name,
                                    **{kinds[0]: listed}, **code_of(said, shape))
    return done(reply, f"{name}'s {'compose ' if kinds[0] == 'compose' else ''}projects set")
