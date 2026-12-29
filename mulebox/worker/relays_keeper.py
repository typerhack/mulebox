"""A node in another place keeps up with which relays it uses (design.md, Several relays): beside the worker's
loop it asks the gateway once a day, and sooner when a relay refused it or its backup took over
(common/relay_files.py says when). The next request reads what is written here. A node that was left with no
relay keeps the one it had: the gateway refuses it there, and `mulebox remote add-node` gives it another."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from mulebox.common import relay_files
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import Message, MessageType
from mulebox.common.ids import new_id
from mulebox.worker import background

LOG = get_logger("worker.relays")
LOOK_S = 60.0


class Asking(Protocol):
    creds: Path

    def call(self, msg: Message) -> Message: ...


class RelaysKeeper:
    def __init__(self, link: Asking, wall: Callable[[], float] = time.time) -> None:
        self.link, self.wall = link, wall
        self._task: background.Task | None = None
        self._next = 0.0

    def tick(self, now: float) -> None:
        if self._task is not None:
            if not self._task.done:
                return
            if self._task.error is not None:
                LOG.info("the relays of this node were not asked (again in an hour): %s", self._task.error)
            self._task = None
        if now < self._next:
            return
        self._next = now + LOOK_S
        if relay_files.due(self.link.creds, self.wall()):
            self._task = background.start_thread(self.check)

    def check(self) -> None:
        folder, now = self.link.creds, self.wall()
        with relay_files.alone(folder):
            relay_files.asked(folder, now, relay_files.RETRY_S)
            reply = self.link.call(Message(MessageType.RELAYS, new_id("req"), {"have": relay_files.hashes(folder)}))
            if reply.type is not MessageType.RELAYS_OK:
                raise MuleboxError("the gateway knows one relay")
            told = reply.body["relays"]
            if not told:
                raise MuleboxError("the gateway gave this node no relay")
            changed = relay_files.keep(folder, told)
            relay_files.asked(folder, now)
        if changed:
            LOG.info("this node uses other relays now: %s", ", ".join(r["name"] for r in relay_files.held(folder)))
