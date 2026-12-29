"""What the page's server keeps for its routes (server.py, jobs.py)."""

from __future__ import annotations

from collections.abc import Callable

from aiohttp import web

from mulebox.dashboard.away.door import Door
from mulebox.dashboard.away.facts import Facts
from mulebox.dashboard.away.feed import Feed
from mulebox.dashboard.away.relay_look import RelayLook

FEED, FACTS, DOOR = (web.AppKey("feed", Feed), web.AppKey("facts", Facts), web.AppKey("door", Door))
RELAY = web.AppKey("relay", RelayLook)
PROVE, SEEN = web.AppKey("prove", Callable), web.AppKey("seen", dict)
