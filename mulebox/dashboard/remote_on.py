"""Remote access turned on from the node's dashboard, at home (design.md, Always connected, and on from
the dashboard, M36.2). The gateway checks the owner's 2FA code and does it all (crates/mulebox-gateway,
trial.rs); the page only asks:

    POST /api/remote/probe   whether the relay that is set answers: no code, nothing opened
    POST /api/remote/on      {"seconds": n} or {"always": true}, "code", and "anyway": true to open the lock
                             with the relay off. Else the gateway waits for its line to the relay, and
                             puts the lock back as it was when it does not come
    POST /api/remote/relay   {"url", "token", "seconds" or "always", "code"}: a relay with the home's token
                             (`mulebox relay home add` on its VPS), and on, in one go

The token goes to the gateway on its stdin and is in no answer, address or log line; the page never gets
it back. These routes are the node's alone: the page a dev machine serves away from home has none.
"""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.dashboard import remote_change, remote_route

LINE_WAIT_S = 20  # how long the gateway waits for its line before it puts the lock back
SHORTEST_S, LONGEST_S = 300, 7 * 86_400
_LENGTH = '"seconds": 300 to 604800, or "always": true'
_ON = f'send {{{_LENGTH}, "code": "123456", "anyway": true with the relay off}}\n'
_RELAY = f'send {{"url": the relay\'s address, "token": its home token, {_LENGTH}, "code": "123456"}}\n'


def length(said: dict[str, Any], shape: str) -> dict[str, Any]:
    """How long the lock opens: exactly one of the two."""
    always, seconds = said.get("always"), said.get("seconds")
    if always is True and seconds is None:
        return {"always": True}
    if always in (None, False) and type(seconds) is int and SHORTEST_S <= seconds <= LONGEST_S:
        return {"seconds": seconds}
    raise web.HTTPBadRequest(text=shape)


async def probe(request: web.Request) -> web.Response:
    await remote_change.said_of(request, "send {}\n")
    return remote_change.done(await asyncio.to_thread(remote_route.ask, "relay_probe"), "the relay asked")


async def turn_on(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _ON)
    how, code = length(said, _ON), remote_change.code_of(said, _ON)
    wait = {} if said.get("anyway") is True else {"wait_s": LINE_WAIT_S}
    if "always" in how:
        command, how, what = "always_on", {}, "always connected"
    else:
        command, what = "away_on", f"on for {how['seconds']} s"
    return remote_change.done(await asyncio.to_thread(remote_route.ask, command, **how, **code, **wait), what)


def _text(said: dict[str, Any], key: str) -> str:
    found = said.get(key)
    if not isinstance(found, str) or not 0 < len(found.strip()) <= 300:
        raise web.HTTPBadRequest(text=_RELAY)
    return found.strip()


async def relay(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _RELAY)
    url, token = _text(said, "url"), _text(said, "token")
    if "://" not in url:
        url = f"wss://{url}"
    reply = await asyncio.to_thread(remote_route.ask, "relay_set", url=url, token=token, wait_s=LINE_WAIT_S,
                                    **length(said, _RELAY), **remote_change.code_of(said, _RELAY))
    return remote_change.done(reply, "a relay set and turned on")


def add_routes(app: web.Application) -> None:
    app.router.add_post("/api/remote/probe", probe)
    app.router.add_post("/api/remote/on", turn_on)
    app.router.add_post("/api/remote/relay", relay)
