"""Which way the page's server reaches the node (design.md, The relay, switched from the dev machine): picked
anew for its connections, as the machine may come home or leave while a page is open. At home it is this
machine's own ssh, away the relay and nothing else: a code typed on the page must not fall back
to ssh, where the node's user would see it (facts.py)."""

from __future__ import annotations

import copy
import os
import threading
import time
from collections.abc import Callable
from typing import Any

from mulebox.client import route
from mulebox.client.remote import Remote
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message

FRESH_S = 20.0  # looking costs up to 2 s, so several asks in a row share one look


class Way:
    """client/remote.py's Remote, whose route is looked at again before it is used."""

    def __init__(self, config: ClientConfig, clock: Callable[[], float] = time.monotonic,
                 remote: Remote | None = None) -> None:
        self.remote, self._clock = remote or Remote(config), clock
        self._at: float | None = None
        self._one = threading.Lock()

    def pick(self) -> route.Route:
        """The way now. Blocks for a moment: never on the event loop."""
        with self._one:
            now = self._clock()
            forced = (os.environ.get(route.ENV) or "auto").strip().lower() != "auto"
            if forced or (self._at is not None and now - self._at < FRESH_S):
                return self.remote.route
            route.answers_at_home.cache_clear()
            target = self.remote.target
            self.remote.route = (route.SSH if route.answers_at_home(target)
                                 else route.choose(target, {**os.environ, route.ENV: "relay"}))
            self._at = now
            return self.remote.route

    def forget(self) -> None:
        """The next one looks again."""
        with self._one:
            self._at = None

    def call(self, msg: Message) -> Message:
        self.pick()
        return self.remote.call(msg)

    def call_away(self, msg: Message) -> Message:
        """Through the relay or not at all, by the very way that was looked at: over ssh a code would reach
        the node's own user, who is never to see one. `remote` may be given another way at any moment, by
        a page's stream beside this; a route that may change to ssh by itself (`auto`) counts as ssh."""
        self.pick()
        fixed = copy.copy(self.remote)
        if not fixed.route.relay or fixed.route.auto:
            raise MuleboxError("remote access is read and changed from here through the relay alone; at "
                               "home open the node's own dashboard", error_code="remote.not_allowed")
        return fixed.call(msg)

    def open_stream(self, msg: Message) -> Any:
        self.forget()  # the stream before it ended: the machine may be somewhere else
        self.pick()
        return self.remote.open_stream(msg)
