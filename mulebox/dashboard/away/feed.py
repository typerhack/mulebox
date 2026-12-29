"""The node's `board` stream (coordinator/board_watch.py), one for all pages open here. The node says
what changed as it changes; nothing is asked in between.

It is open only while a page is: the first page opens it, and it closes LINGER_S after the last. When
it ends by itself (every few minutes, so the device's projects are read anew) the next is opened at once;
one that broke is tried again after a wait that grows. While it is down the pages' streams end, so
each says it is not connected, and `problem` says why.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from mulebox.client.remote import decode_line, request
from mulebox.client.route import Route
from mulebox.common.log import get_logger
from mulebox.common import status
from mulebox.common.protocol import MAX_LINE_BYTES, Message, MessageType
from mulebox.dashboard.events import EventBus
from mulebox.dashboard.machine_history import MachineHistory, entry
from mulebox.dashboard.standing import UPDATING, installs

_log = get_logger(__name__)
SILENT_S = 30.0  # the node speaks every 5 s; a stream quiet this long is dead
LINGER_S = 60.0
UPDATING_S = 900.0  # an update that was installing when the node was last heard is not believed longer
FIRST_WAIT_S, LONGEST_WAIT_S = 2.0, 60.0
HURRY_S = 120.0  # after the relay was started: the node comes within about a minute
FIRST_ANSWER_S = 15.0  # under the page's own 20 s of patience: how long a page that opens waits for the first facts
_LIMIT = MAX_LINE_BYTES + 3


Why = tuple[str, str | None]  # in words, and the error code when there is one


def _why(exc: Exception, home: bool = False) -> Why:
    code = getattr(exc, "error_code", None)
    if home and code in ("remote.not_allowed", "node.refused", "worker.key_refused"):
        return "you are at home, where the queue is on the node's own dashboard: `mulebox dashboard open`", code
    if code == "remote.not_allowed" or "unknown message type" in str(exc):
        return ("the node's mulebox is too old to show its dashboard away from home; upgrade it with "
                "`mulebox setup`, or `mulebox remote upgrade` from here"), "remote.gateway_old"
    return str(exc) or type(exc).__name__, code


class Opener(Protocol):
    @property
    def route(self) -> Route: ...
    def open_stream(self, msg: Message) -> Any: ...


class Feed:
    def __init__(self, remote: Opener, clock: Callable[[], float] = time.time) -> None:
        self.remote, self.clock, self.bus = remote, clock, EventBus()
        self.queue: dict[str, Any] | None = None
        self.machines: dict[str, Any] | None = None
        self.history = MachineHistory()
        self.connected = asyncio.Event()
        self.problem: str | None = None
        self.problem_code: str | None = None
        self._installing: float | None = None  # when the node last said that it installs an update
        self.ahead_s = 0.0  # the node's clock less this machine's
        self.last_viewer = clock()
        self._marks: dict[str, str] = {}  # each job's row, as it was last told
        self._viewers = 0
        self._task: asyncio.Task | None = None
        self._sooner, self._hurry_until = asyncio.Event(), 0.0
        self._stream: Any = None

    def job_mark(self, job_id: str) -> str | None:
        """Changes when what the node said of the job does; None for one not in the queue now."""
        return self._marks.get(job_id)

    def standing(self) -> str | None:
        """`updating` when the node was installing an update as it was last heard (standing.py)."""
        since = self._installing
        return UPDATING if since is not None and self.clock() - since < UPDATING_S else None

    async def join(self) -> bool:
        """A page opened: whether the facts are here, after waiting a while for the first."""
        self._viewers += 1
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="board")
        try:
            await asyncio.wait_for(self.connected.wait(), FIRST_ANSWER_S)
        except TimeoutError:
            return False
        return True

    def leave(self) -> None:
        self._viewers -= 1
        self.last_viewer = self.clock()

    @property
    def viewers(self) -> int:
        return self._viewers

    def hurry(self) -> None:
        """The relay was started here: tried again now, and every few seconds for a while."""
        self._hurry_until = self.clock() + HURRY_S
        self._sooner.set()

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._close()

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:  # ending it waits for the link: not on the loop
            threading.Thread(target=stream.close, daemon=True).start()

    async def _run(self) -> None:
        wait = FIRST_WAIT_S
        try:
            while self._viewers > 0 or self.clock() - self.last_viewer < LINGER_S:
                heard, why = await self._listen()
                if why is None and heard:
                    wait = FIRST_WAIT_S
                    continue  # it ended by itself: the next one, with the pages kept open
                self._lost(*(why or ("the node ended the connection", None)))
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._sooner.wait(), wait)
                self._sooner.clear()
                again = heard or self.clock() < self._hurry_until
                wait = FIRST_WAIT_S if again else min(wait * 2, LONGEST_WAIT_S)
        finally:
            self.connected.clear()
            self._close()

    async def _listen(self) -> tuple[bool, Why | None]:
        """One stream to its end: whether it said anything, and what went wrong."""
        loop, lines = asyncio.get_running_loop(), asyncio.Queue[dict[str, Any] | None]()
        failed: list[Why] = []

        def tell(body: dict[str, Any] | None) -> None:
            loop.call_soon_threadsafe(lines.put_nowait, body)

        def read() -> None:
            try:
                stream = self._stream = self.remote.open_stream(
                    request(MessageType.BOARD, action="live"))
                while (line := stream.readline(_LIMIT)).endswith(b"\n"):
                    tell(decode_line(line).body)
                stream.finish()
            except Exception as exc:  # noqa: BLE001 - whatever ends it is said on the page
                failed.append(_why(exc, home=not self.remote.route.relay))
            try:
                tell(None)
            except RuntimeError:
                pass  # the server stopped meanwhile

        threading.Thread(target=read, daemon=True, name="board").start()
        heard = False
        while True:
            try:
                body = await asyncio.wait_for(lines.get(), SILENT_S)
            except TimeoutError:
                self._close()
                return heard, ("the node has gone quiet", None)
            if body is None:
                self._close()
                return heard, failed[0] if failed else None
            if not self._viewers and self.clock() - self.last_viewer >= LINGER_S:
                self._close()
                return True, None
            heard = True
            self._take(body)

    def now(self) -> float:
        """The node's time, which every time it gives is in."""
        return self.clock() + self.ahead_s

    def queue_now(self) -> dict[str, Any]:
        """The queue for a page that opens: the last one told carries the elapsed times of then."""
        had = self.queue or {}
        rows = [job for name in status.SECTIONS for job in had.get(name) or ()]
        return {**had, **status.snapshot(rows, self.now(), had.get("fresh_since"))}

    def host(self) -> str | None:
        """The coordinator's own node, whose graphs a page shows first."""
        return next((row["name"] for row in (self.machines or {}).get("machines", ())
                     if row.get("host")), None)

    def _take(self, body: dict[str, Any]) -> None:
        if isinstance(now := body.get("now"), (int, float)):
            self.ahead_s = now - self.clock()
        if isinstance(found := body.get("queue"), dict):
            self.queue = found
            self._marks = {job["job_id"]: repr(job) for name in ("running", "queued", "recent")
                           for job in found.get(name) or ()}
            self.bus.publish("queue", found)
        if isinstance(found := body.get("machines"), dict):
            self.machines = {**found, "notices": []}
            self.bus.publish("machines", self.machines)
        self._installing = (self.clock() if installs((self.queue or {}).get("pauses") or (), self.host())
                            else None)
        if isinstance(loads := body.get("loads"), list):
            self.history.record(loads, self.now())
            for row in loads:
                if row.get("worker") == self.host():
                    self.bus.publish("metrics", entry(row))
        if self.queue is not None and self.machines is not None:
            self.problem = self.problem_code = None
            self.connected.set()

    def _lost(self, why: str, code: str | None) -> None:
        if self.problem != why:
            _log.warning("the node's stream ended: %s", why)
        self.problem, self.problem_code = why, code
        self.connected.clear()
        self.queue = self.machines = None  # what a page opening now would take for the present
        self.bus.end_all()
