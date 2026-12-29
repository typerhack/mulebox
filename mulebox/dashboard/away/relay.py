"""The relay on the VPS, shown and switched on this dev machine's own page (design.md, The relay, switched
from the dev machine, M36.2): over the user's own ssh, as `mulebox away` does (client/relay_switch.py), so
it works while the relay is off and the node out of reach, which is when it is needed.

    GET  /api/relay   the relay (on, off, until when), and at home the node's lock too
    POST /api/relay   {"act": "on", "seconds": n | "always": true, "code": at home, to open the lock as well,
                       "url": the address the page showed beside the relay's name}
                      {"act": "off", "lock": true to shut the node's lock first}

- The page never names the VPS: that is away.json's, written in a terminal alone, and its name is checked
  again before ssh gets it. A page that could name it could have ssh dial anywhere.
- Starting asks no code, as there is nobody to check one while the relay is off, and the relay alone opens
  nothing. At home the lock can be opened with it, which takes the owner's code, checked by the gateway.
- A start for a time is refused while nodes in other places keep the relay on (`remote.relay_held`), as no time
  stops it then; the page offers the start with no end.
- With several relays (M36.4) each act takes "relay", an id: the VPS behind it is looked up here. `GET` then has
  `relays`, one row each, those this machine uses first; the rest of the answer is of its own relay.
- One act at a time, each a line in the server's log, a code in none.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from aiohttp import web

from mulebox.client import away, relay_switch, relays, remote_pair
from mulebox.common import relay_files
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

    def _target(self, relay: str | None = None) -> str:
        found = relay_look.vps(relay)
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
        said = self._asked() if home else None
        rows, own = relays.rows(said) if said else [], relays.mine()
        if rows:
            relays.heard(rows)
        row = next((r for r in rows if r["id"] == own), rows[0] if rows else None)
        around: dict[str, Any] = {"node": self.config.coordinator, "vps": relay_look.vps() is not None, "home": home,
                                  "lock": _lock(said, row) if said and row else None}
        there = {str(r["id"] or relays.FIRST): r for r in rows}
        ids = list(dict.fromkeys([*(i for i in relays.here() if not there or i in there), *there]))
        if len(ids) > 1:
            names, used = relays.names(), relays.used_here()
            around["relays"] = [
                {"id": one, "name": names.get(one) or str(there.get(one, {}).get("name") or one),
                 "host": there.get(one, {}).get("host"), "url": there.get(one, {}).get("url"),
                 "vps": relay_look.vps(one) is not None,
                 "use": "own" if one == used[0] else "backup" if one in used else None,
                 "lock": _lock(said, there[one]) if said and one in there else None} for one in ids]
        return around

    def _asked(self) -> dict[str, Any] | None:
        """The node's locks, at home; None when the gateway does not say."""
        try:
            return remote_pair.ask(self.config, {"command": "away_status"})
        except MuleboxError:
            return None

    def turn_on(self, seconds: int | None, code: str | None, relay: str | None = None,
                shown: str | None = None) -> dict[str, Any]:
        target = self._target(relay)
        if code is not None:
            if not self.home():
                raise remote_pair.error("the node's lock opens only at home", "remote.not_allowed")
            done = away.turn_on(self.config, target, seconds, code, None, _log.info, always=seconds is None,
                                relay=_id(relay), shown=shown)
            return {"on": True, "until": done["until"], "connected": done["connected"]}
        until = None if seconds is None else int(time.time()) + seconds
        relay_switch.start(target, until, must_end=True)
        return {"on": True, "until": until, "connected": None}

    def shut_lock(self, relay: str | None = None) -> None:
        """At home that relay's alone; from away the gateway shuts those of every relay this machine uses."""
        remote_pair.ask(self.config, {"command": "away_off", **({"relay": relay} if relay else {})})

    def turn_off(self, relay: str | None = None) -> dict[str, Any]:
        relay_switch.stop(self._target(relay))
        return {"on": False}


def _id(relay: str | None) -> str | None:
    """As `mulebox away on` sends it: the first relay goes without one, as an older gateway knows no ids."""
    relay = relay or relays.mine()
    return None if relay == relays.FIRST else relay


def _lock(said: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    service = row.get("service") or {}
    return {"on": bool(row.get("away")), "always": bool(row.get("always")), "until": row.get("until"),
            "connected": bool(service.get("connected")), "can_always": away.ALWAYS in (said.get("features") or [])}


def add_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/relay", _read)
    router.add_post("/api/relay", _switch)


async def _read(request: web.Request) -> web.Response:
    relay, around = await asyncio.gather(request.app[LOOK].now(), asyncio.to_thread(request.app[RELAY].around))
    each = relay.pop("each", {})
    for row in around.get("relays", []):
        row["relay"] = each.get(row["id"]) or dict(relay_look.UNKNOWN)
    return web.json_response({**around, "relay": relay})


def checked(said: Any) -> dict[str, Any]:
    """One of the two acts, with its own fields and no other."""
    bad = web.HTTPBadRequest(text=_SHAPE)
    if not isinstance(said, dict):
        raise bad
    fields = set(said) - {"act", "relay"}
    if "relay" in said and not (isinstance(said["relay"], str) and relay_files.ID.fullmatch(said["relay"])):
        raise bad
    if said.get("act") == "off":
        if fields - {"lock"} or not isinstance(said.get("lock", False), bool):
            raise bad
        return said
    seconds, code = said.get("seconds"), said.get("code")
    one = ("always" in said and said["always"] is True) != (
        type(seconds) is int and SHORTEST_S <= seconds <= LONGEST_S)
    if said.get("act") != "on" or fields - {"seconds", "always", "code", "url"} or not one or (
            "always" in said and "seconds" in said):
        raise bad
    if "url" in said and not (isinstance(said["url"], str) and len(said["url"]) <= 300):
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
        done = await asyncio.to_thread(relay.turn_on, said.get("seconds"), said.get("code"),
                                       said.get("relay"), said.get("url"))
        request.app[FEED].hurry()
        return done
    if said.get("lock"):  # before the relay: after it nothing reaches the node from away
        if await asyncio.to_thread(relay.home):
            await asyncio.to_thread(relay.shut_lock, said.get("relay"))
        else:
            await request.app[FACTS].change_remote({"change": "lock"})
    return await asyncio.to_thread(relay.turn_off, said.get("relay"))
