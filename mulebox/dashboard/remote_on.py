"""Remote access turned on from the node's dashboard, at home (design.md, Always connected, and on from
the dashboard, M36.2). The gateway checks the owner's 2FA code and does it all (crates/mulebox-gateway,
trial.rs); the page only asks:

    POST /api/remote/probe   whether the relay that is set answers: no code, nothing opened
    POST /api/remote/on      {"seconds": n} or {"always": true}, "code", and "anyway": true to open the lock
                             with the relay off. Else the gateway waits for its line to the relay, and
                             puts the lock back as it was when it does not come
    POST /api/remote/relay   {"url", "token", "seconds" or "always", "code"}: a relay with the home's token
                             (`mulebox relay home add` on its VPS), and on, in one go; in the place of the one
                             there is, or with "add": true (and a "name") beside it (M36.4)
    POST /api/remote/relay-name     {"relay", "name"}
    POST /api/remote/relay-remove   {"relay"}: with its token, and from every machine that uses it: no code
    POST /api/remote/device-relays  {"name": a device or node, "set": [its relay, its backup], "code" when the
                             relay it is given is on}

`on` takes "url", and `device-relays` "urls" by id: the address the page showed beside each relay's name before it
asked the code. The gateway refuses when the relay is at another now, as a name is changed with no code.

`probe`, `on` and away-off take "relay", an id of `GET /api/remote`, and without one mean the first there is.
The home token is taken over HTTPS or from this machine alone, where `mulebox dashboard open` ends: over plain
HTTP anybody on the network could read it on its way (`sealed`). The page then has no field for it, and
the request is refused before its body is read. The token goes to the gateway on its stdin and is in no answer, address or log line; the page never gets
it back. These routes are the node's alone: the page a dev machine serves away from home has none.
"""

from __future__ import annotations

import asyncio
import ipaddress
from typing import Any

from aiohttp import web

from mulebox.common import relay_files
from mulebox.dashboard import remote_change, remote_route

LINE_WAIT_S = 20  # how long the gateway waits for its line before it puts the lock back
SHORTEST_S, LONGEST_S = 300, 7 * 86_400
RELAY_ID = relay_files.ID
PLAIN = ("this page came over plain HTTP, where anybody on the network could read the home token: open it with "
         "`mulebox dashboard open` on a dev machine, which goes through ssh, or over HTTPS")
_LENGTH = '"seconds": 300 to 604800, or "always": true'
_ON = f'send {{{_LENGTH}, "code": "123456", "anyway": true with the relay off}}\n'
_PROBE = 'send {"relay": its id, or nothing for the first}\n'
OFF = _PROBE
_NAME = 'send {"relay": its id, "name": a name, or null for its address}\n'
_REMOVE = 'send {"relay": its id}\n'
_USES = 'send {"name": the device, "set": [the id of its relay, of its backup], "code": "123456" when it needs one}\n'
_RELAY = f'send {{"url": the relay\'s address, "token": its home token, {_LENGTH}, "code": "123456"}}\n'


def length(said: dict[str, Any], shape: str) -> dict[str, Any]:
    """How long the lock opens: exactly one of the two."""
    always, seconds = said.get("always"), said.get("seconds")
    if always is True and seconds is None:
        return {"always": True}
    if always in (None, False) and type(seconds) is int and SHORTEST_S <= seconds <= LONGEST_S:
        return {"seconds": seconds}
    raise web.HTTPBadRequest(text=shape)


def relay_of(said: dict[str, Any], shape: str) -> dict[str, str]:
    """The relay a request is about, by its id."""
    found = said.get("relay")
    if found is None:
        return {}
    if not isinstance(found, str) or not RELAY_ID.fullmatch(found):
        raise web.HTTPBadRequest(text=shape)
    return {"relay": found}


def _shown(url: Any, shape: str) -> str:
    if not isinstance(url, str) or not 0 < len(url) <= 300:
        raise web.HTTPBadRequest(text=shape)
    return url


def sealed(request: web.Request) -> bool:
    """Whether nobody on the network reads what this page sends: HTTPS, or a connection from this machine
    itself, as the ssh tunnel of `mulebox dashboard open` makes."""
    if request.secure:
        return True
    try:
        return ipaddress.ip_address(request.remote or "").is_loopback
    except ValueError:
        return False


async def probe(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _PROBE)
    reply = await asyncio.to_thread(remote_route.ask, "relay_probe", **relay_of(said, _PROBE))
    return remote_change.done(reply, "the relay asked")


async def turn_on(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _ON)
    how, code = length(said, _ON), {**relay_of(said, _ON), **remote_change.code_of(said, _ON)}
    if "url" in said:
        code["url"] = _shown(said["url"], _ON)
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
    if not sealed(request):
        refused = web.json_response({"error": "remote.not_allowed", "message": PLAIN}, status=403)
        refused.force_close()  # the rest of the body is not waited for
        return refused
    said = await remote_change.said_of(request, _RELAY)
    url, token = _text(said, "url"), _text(said, "token")
    if "://" not in url:
        url = f"wss://{url}"
    add, name = said.get("add") is True, said.get("name")
    command, more = ("relay_add", {"name": _text(said, "name")} if name else {}) if add else ("relay_set", {})
    reply = await asyncio.to_thread(remote_route.ask, command, url=url, token=token, wait_s=LINE_WAIT_S, **more,
                                    **length(said, _RELAY), **remote_change.code_of(said, _RELAY))
    return remote_change.done(reply, "a relay set and turned on")


def one_relay(said: dict[str, Any], shape: str) -> dict[str, str]:
    found = relay_of(said, shape)
    if not found:
        raise web.HTTPBadRequest(text=shape)
    return found


async def rename(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _NAME)
    name = said.get("name")
    if name is not None and (not isinstance(name, str) or len(name) > 300):
        raise web.HTTPBadRequest(text=_NAME)
    given = {"name": name.strip()} if name and name.strip() else {}  # none: its address again
    return remote_change.done(await asyncio.to_thread(
        remote_route.ask, "relay_name", **one_relay(said, _NAME), **given), "a relay named")


async def remove(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _REMOVE)
    return remote_change.done(await asyncio.to_thread(
        remote_route.ask, "relay_forget", **one_relay(said, _REMOVE)), "a relay removed")


async def uses(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, _USES)
    name, listed = said.get("name"), said.get("set")
    if (not isinstance(name, str) or not 0 < len(name) <= 200 or not isinstance(listed, list)
            or len(listed) > relay_files.MOST
            or not all(isinstance(one, str) and RELAY_ID.fullmatch(one) for one in listed)):
        raise web.HTTPBadRequest(text=_USES)
    urls = said.get("urls", {})
    if not isinstance(urls, dict) or set(urls) - set(listed):
        raise web.HTTPBadRequest(text=_USES)
    shown = {"urls": {one: _shown(url, _USES) for one, url in urls.items()}} if urls else {}
    return remote_change.done(await asyncio.to_thread(
        remote_route.ask, "device_relays", name=name, set=listed, **shown, **remote_change.code_of(said, _USES)),
        f"{name}'s relays set")


def add_routes(app: web.Application) -> None:
    app.router.add_post("/api/remote/probe", probe)
    app.router.add_post("/api/remote/on", turn_on)
    app.router.add_post("/api/remote/relay", relay)
    app.router.add_post("/api/remote/relay-name", rename)
    app.router.add_post("/api/remote/relay-remove", remove)
    app.router.add_post("/api/remote/device-relays", uses)
