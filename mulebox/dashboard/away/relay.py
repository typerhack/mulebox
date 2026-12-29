"""The relay on the VPS, shown and switched on this dev machine's own page (design.md, The relay, switched
from the dev machine, M36.2): over the user's own ssh, as `mulebox away` does (client/relay_switch.py), so
it works while the relay is off and the node out of reach, which is when it is needed.

    GET  /api/relay   the relay (on, off, until when), and at home the node's lock too
    POST /api/relay   {"act": "on", "seconds": n | "always": true, "code": at home, to open the lock as well}
                      {"act": "off", "lock": true to shut the node's lock first}

- The page never names the VPS: that is away.json's, written in a terminal alone, and its name is checked
  again before ssh gets it. A page that could name it could have ssh dial anywhere.
- Starting asks no code, as there is nobody to check one while the relay is off, and the relay alone opens
  nothing. At home the lock can be opened with it, which takes the owner's code, checked by the gateway.
- One act at a time, each a line in the server's log, a code in none.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from aiohttp import web

from mulebox.client import away, relay_switch, remote_pair
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.dashboard.away import relay_look
from mulebox.dashboard.away.app_keys import FACTS, FEED, LOOK, RELAY
from mulebox.dashboard.away.jobs import from_the_page
from mulebox.dashboard.away.way import Way
from mulebox.dashboard.remote_change import CODE
from mulebox.dashboard.remote_on import LONGEST_S, SHORTEST_S

_log = get_logger(__name__)
_MOST = 1024
_SHAPE = ('send {"act": "on", "seconds": 300 to 604800 or "always": true, "code": "123456" at home} or '
          '{"act": "off", "lock": true or false}\n')
NO_VPS = ("this dev machine does not know the relay's VPS yet: run `mulebox away status --vps <its ssh name>` "
          "once in a terminal here")


class Relay:
    """The relay and, at home, the lock. Its methods block: they run off the event loop."""

    def __init__(self, config: ClientConfig, way: Way) -> None:
        self.config, self.way, self.busy = config, way, asyncio.Lock()

    def _target(self) -> str:
        found = relay_look.vps()
        if found is None:
            raise remote_pair.error(NO_VPS, "remote.vps_unknown")
        return found

    def home(self) -> bool:
        try:
            return not self.way.pick().relay
        except MuleboxError:
            return False

    def around(self) -> dict[str, Any]:
        """What stands beside the relay: which node, whether this machine is at home, the lock there."""
        home = self.home()
        return {"node": self.config.coordinator, "vps": relay_look.vps() is not None, "home": home,
                "lock": self._lock() if home else None}

    def _lock(self) -> dict[str, Any] | None:
        """The node's own lock, at home; None when the gateway does not say."""
        try:
            said = remote_pair.ask(self.config, {"command": "away_status"})
        except MuleboxError:
            return None
        service = said.get("service") or {}
        return {"on": bool(said.get("away")), "always": bool(said.get("always")), "until": said.get("until"),
                "connected": bool(service.get("connected")),
                "can_always": away.ALWAYS in (said.get("features") or [])}

    def turn_on(self, seconds: int | None, code: str | None) -> dict[str, Any]:
        target = self._target()
        if code is not None:
            if not self.home():
                raise remote_pair.error("the node's lock opens only at home", "remote.not_allowed")
            done = away.turn_on(self.config, target, seconds, code, None, _log.info, always=seconds is None)
            return {"on": True, "until": done["until"], "connected": done["connected"]}
        until = None if seconds is None else int(time.time()) + seconds
        relay_switch.start(target, until)
        return {"on": True, "until": until, "connected": None}

    def shut_lock(self) -> None:
        remote_pair.ask(self.config, {"command": "away_off"})

    def turn_off(self) -> dict[str, Any]:
        relay_switch.stop(self._target())
        return {"on": False}


def add_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/relay", _read)
    router.add_post("/api/relay", _switch)


async def _read(request: web.Request) -> web.Response:
    relay, around = await asyncio.gather(request.app[LOOK].now(), asyncio.to_thread(request.app[RELAY].around))
    return web.json_response({**around, "relay": relay})


def checked(said: Any) -> dict[str, Any]:
    """One of the two acts, with its own fields and no other."""
    bad = web.HTTPBadRequest(text=_SHAPE)
    if not isinstance(said, dict):
        raise bad
    fields = set(said) - {"act"}
    if said.get("act") == "off":
        if fields - {"lock"} or not isinstance(said.get("lock", False), bool):
            raise bad
        return said
    seconds, code = said.get("seconds"), said.get("code")
    one = ("always" in said and said["always"] is True) != (
        type(seconds) is int and SHORTEST_S <= seconds <= LONGEST_S)
    if said.get("act") != "on" or fields - {"seconds", "always", "code"} or not one or (
            "always" in said and "seconds" in said):
        raise bad
    if "code" in said and not (isinstance(code, str) and CODE.fullmatch(code)):
        raise web.HTTPBadRequest(text="a code is six digits\n")
    return said


async def _switch(request: web.Request) -> web.Response:
    from_the_page(request)
    if (request.content_length or 0) > _MOST:
        raise web.HTTPBadRequest(text=_SHAPE)
    try:
        said = checked(await request.json())
    except ValueError:
        raise web.HTTPBadRequest(text=_SHAPE) from None
    relay = request.app[RELAY]
    if relay.busy.locked():
        return web.json_response({"error": "busy", "message": "the relay is being switched already; "
                                  "wait for that to end"}, status=409)
    async with relay.busy:
        try:
            done = await _done(request, relay, said)
        except MuleboxError as exc:
            _log.warning("the relay, %s from the page: refused (%s)", said["act"], exc.error_code)
            return web.json_response({"error": exc.error_code, "message": str(exc),
                                      "fix": exc.fix}, status=409)
        finally:
            request.app[LOOK].forget()
    _log.info("the relay turned %s from the page%s", said["act"],
              ", the node's lock shut first" if said.get("lock") else "")
    return web.json_response(done)


async def _done(request: web.Request, relay: Relay, said: dict[str, Any]) -> dict[str, Any]:
    if said["act"] == "on":
        done = await asyncio.to_thread(relay.turn_on, said.get("seconds"), said.get("code"))
        request.app[FEED].hurry()
        return done
    if said.get("lock"):  # before the relay: after it nothing reaches the node from away
        if await asyncio.to_thread(relay.home):
            await asyncio.to_thread(relay.shut_lock)
        else:
            await request.app[FACTS].change_remote({"change": "lock"})
    return await asyncio.to_thread(relay.turn_off)
