"""Whether the relay on the VPS runs, for the page that hears nothing from the node (design.md, Relay off,
or node not reachable?). The relay's own 404 cannot tell a stopped relay from a node that is not connected,
so the VPS is asked over the user's ssh, as `mulebox away status` does. Only while the page's server has
no way to the node, and at most once a minute; a VPS nobody named, or that does not answer, is "not known"
(None), and the page then says both reasons."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from mulebox.client import away
from mulebox.common.errors import MuleboxError

ASK_EVERY_S = 60.0
WAIT_S = 6.0  # how long an answer to the page waits for the VPS's; a later one is in the next answer
CODES = frozenset({"remote.away_off", "relay.unreachable", "relay.refused"})  # that a relay which is off gives


def ask() -> str | None:
    """`on`, `off`, or None when it is not known. Blocking."""
    try:
        target = away.vps(None)
        found = away.relay_state(target) if target else None
    except (MuleboxError, OSError):
        return None
    return found if found in ("on", "off") else None


class RelayLook:
    def __init__(self, asks: Callable[[], str | None] = ask,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._asks, self._clock = asks, clock
        self._asked: float | None = None
        self._task: asyncio.Task[str | None] | None = None

    async def state(self, code: str | None) -> str | None:
        """What the VPS says, for a feed that failed with `code`."""
        if code not in CODES:
            self._asked = None  # the next failure asks anew
            return None
        now = self._clock()
        if self._task is None or (self._task.done()
                                  and (self._asked is None or now - self._asked >= ASK_EVERY_S)):
            self._asked = now
            self._task = asyncio.create_task(asyncio.to_thread(self._asks), name="relay")
        done, _ = await asyncio.wait({self._task}, timeout=WAIT_S)
        return self._task.result() if done and self._task.exception() is None else None
