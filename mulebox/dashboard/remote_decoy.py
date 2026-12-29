"""The decoy on a relay's VPS (design.md, A decoy on the VPS; crates/mulebox-gateway/src/decoy.rs), changed
from the dashboard: its hash, for a relay added before there was one, which the gateway takes with the owner's code
alone, and its uses seen.

    POST /api/remote/decoy       {"relay", "hash", "code"}
    POST /api/remote/decoy-seen  {"relay", "through": the uses that were seen, "generation": the notice's}

What is shown of it comes with the relays (remote_relays.py). A hash is no secret; a token typed in its place is refused here and said nowhere."""

from __future__ import annotations

import asyncio
import re

from aiohttp import web

from mulebox.dashboard import keys, remote_change, remote_on, remote_route

HASH = re.compile(r"[0-9a-f]{64}")
GENERATION = re.compile(r"[0-9a-f]{1,64}")
_GIVE = 'send {"relay": its id, "hash": 64 hex digits, "code": "123456"}\n'
_SEEN = 'send {"relay": its id, "through": a number, "generation": as the notice has it}\n'


async def give(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _GIVE)
    found = said.get("hash")
    if not isinstance(found, str) or not HASH.fullmatch(found.strip()):
        raise web.HTTPBadRequest(text=_GIVE)
    reply = await asyncio.to_thread(remote_route.ask, "relay_decoy", decoy=found.strip(),
                                    **remote_on.one_relay(said, _GIVE), **remote_change.code_of(said, _GIVE))
    return remote_change.done(reply, "a relay's decoy set")


async def seen(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _SEEN)
    through = said.get("through")
    if type(through) is not int or not 0 < through < 2**53:
        raise web.HTTPBadRequest(text=_SEEN)
    # Which decoy the notice was about. A page or gateway from before it says none; the gateway decides then.
    of = said.get("generation")
    if of is not None and (not isinstance(of, str) or not GENERATION.fullmatch(of)):
        raise web.HTTPBadRequest(text=_SEEN)
    reply = await asyncio.to_thread(remote_route.ask, "decoy_seen", through=through,
                                    **({"generation": of} if of else {}),
                                    **remote_on.one_relay(said, _SEEN))
    request.app[keys.DATA].access_changed()  # the panel asks again
    return remote_change.done(reply, "a decoy's uses seen")


def add_routes(app: web.Application) -> None:
    app.router.add_post("/api/remote/decoy", give)
    app.router.add_post("/api/remote/decoy-seen", seen)
