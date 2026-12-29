"""The relay on the VPS as the user's own ssh finds it: whether it runs and until when (client/relay_switch.py).
The one way this page's server asks it, for the page's switch (relay.py) and for a page that hears nothing
from the node (design.md, Relay off, or node not reachable?): the relay's own 404 cannot tell a stopped
relay from a node that is not connected. With several relays each is asked on its own VPS, all at once (`each`);
what is said of them together is then of those this machine uses: off only when all of them are.

For a page with nothing to show at most once a minute, and only while the server has no way to the node;
the switch asks anew when it is opened, and what it hears serves both. After an act `forget` has the next one ask at once. A VPS
nobody named, or that does not answer, is "not known" (None), and the page then says both reasons."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from mulebox.client import relay_switch, relays
from mulebox.common import ssh
from mulebox.common.errors import MuleboxError

ASK_EVERY_S = 60.0
WAIT_S = 6.0  # how long an answer to the page waits for the VPS's; a later one is in the next answer
CODES = frozenset({"remote.away_off", "relay.unreachable", "relay.refused"})  # that a relay which is off gives
UNKNOWN = {"state": "unknown", "until": None, "nodes": None}


def vps(relay: str | None = None) -> str | None:
    """The VPS named in a terminal (away.json), its name checked again before ssh gets it."""
    try:
        found = relays.vps(None, relay or relays.mine())
        if found:
            ssh.check_target(found)
    except (MuleboxError, OSError):
        return None
    return found


def ask() -> dict[str, Any]:
    """`state` (`on`, `off`, `unknown`), `until` and `nodes`; with several relays `each` by its id. Blocking."""
    there = relays.here()
    if len(there) < 2:
        return _one(None)
    with ThreadPoolExecutor(max_workers=len(there)) as pool:
        each = dict(zip(there, pool.map(_one, there), strict=True))
    states = {each[one]["state"] for one in relays.used_here()}
    whole = "on" if "on" in states else "off" if states == {"off"} else "unknown"
    return {**each[there[0]], "state": whole, "each": each}


def _one(relay: str | None) -> dict[str, Any]:
    target = vps(relay)
    try:
        found = relay_switch.look(target) if target else {}
    except (MuleboxError, OSError):
        found = {}
    return {key: found.get(key, none) for key, none in UNKNOWN.items()}


class RelayLook:
    def __init__(self, asks: Callable[[], dict[str, Any]] = ask,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._asks, self._clock = asks, clock
        self._asked = 0.0
        self._task: asyncio.Task[dict[str, Any]] | None = None

    def forget(self) -> None:
        """What was heard, or is being asked, is from before an act: the next one asks anew."""
        self._task = None

    def _ask(self, every_s: float) -> asyncio.Task[dict[str, Any]]:
        now = self._clock()
        if self._task is None or (self._task.done() and now - self._asked >= every_s):
            self._asked = now
            self._task = asyncio.create_task(asyncio.to_thread(self._asks), name="relay")
        return self._task

    async def now(self) -> dict[str, Any]:
        """Asked now, or with the one who is asking already."""
        return dict(await asyncio.shield(self._ask(0.0)))

    async def state(self, code: str | None) -> str | None:
        """`on` or `off`, for a feed that failed with `code`; None when it is not known."""
        if code not in CODES:
            self.forget()  # the next failure asks anew
            return None
        task = self._ask(ASK_EVERY_S)
        done, _ = await asyncio.wait({task}, timeout=WAIT_S)
        found = task.result()["state"] if done and task.exception() is None else None
        return found if found in ("on", "off") else None
