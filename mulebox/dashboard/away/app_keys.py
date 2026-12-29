"""What the page's server keeps for its routes (server.py, jobs.py)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from aiohttp import web

from mulebox.dashboard.away.door import Door
from mulebox.dashboard.away.facts import Facts
from mulebox.dashboard.away.feed import Feed
from mulebox.dashboard.away.relay_look import RelayLook

if TYPE_CHECKING:
    from mulebox.dashboard.away.relay import Relay

FEED, FACTS, DOOR = (web.AppKey("feed", Feed), web.AppKey("facts", Facts), web.AppKey("door", Door))
LOOK = web.AppKey("look", RelayLook)
RELAY: web.AppKey[Relay] = web.AppKey("relay", Any)
PROVE, SEEN = web.AppKey("prove", Callable), web.AppKey("seen", dict)
