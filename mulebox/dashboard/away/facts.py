"""What a page asks for one at a time from away: a job, its log, the history, and a cancel. Each is
one request over the relay, made because a person looks at it, and sent off the event loop.

A job's page asks this server again every few seconds (web/src/features/job/useJob.ts). That does not
reach the node: the stream says when the job's row changed (feed.py), and only then, or for a job
still going when the last answer is FRESH_S old, is it asked anew.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from mulebox.client.remote import CoordinatorError, Remote, decode_line, request
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MAX_LINE_BYTES, MessageType
from mulebox.dashboard.away.feed import SILENT_S, Feed

FRESH_S = 60.0
KEEP = 32
LOG_ROOM = 64  # chunks of a log read ahead of a slow page
_LIMIT = MAX_LINE_BYTES + 3


class Facts:
    def __init__(self, remote: Remote, feed: Feed, clock: Callable[[], float] = time.monotonic) -> None:
        self.remote, self.feed, self.clock = remote, feed, clock
        self._jobs: dict[str, tuple[str | None, float, dict[str, Any]]] = {}

    async def _ask(self, kind: MessageType, **body: Any) -> dict[str, Any]:
        return (await asyncio.to_thread(self.remote.call, request(kind, **body))).body

    async def job(self, job_id: str) -> dict[str, Any]:
        mark, had = self.feed.job_mark(job_id), self._jobs.get(job_id)
        if had and had[0] == mark and self.clock() - had[1] < FRESH_S:
            return had[2]
        job = (await self._ask(MessageType.BOARD, action="job", job_id=job_id))["job"]
        self._jobs.pop(job_id, None)
        self._jobs[job_id] = (mark, self.clock(), job)
        while len(self._jobs) > KEEP:
            del self._jobs[next(iter(self._jobs))]
        return job

    def forget(self, job_id: str) -> None:
        self._jobs.pop(job_id, None)

    async def history(self, query: dict[str, Any]) -> dict[str, Any]:
        return (await self._ask(MessageType.BOARD, action="history", **query))["history"]

    async def cancel(self, job_id: str) -> dict[str, Any]:
        """As `mulebox cancel` from here: the node takes it only for a job this dev machine sent."""
        return await self._ask(MessageType.CANCEL, job_id=job_id)

    async def remote_access(self) -> dict[str, Any]:
        """This dev machine's own remote access, as the gateway on the node says it."""
        return await self._ask_gateway(MessageType.REMOTE_READ)

    async def change_remote(self, change: dict[str, str]) -> dict[str, Any]:
        """One change of it (remote.py), which the gateway checks and answers itself."""
        return await self._ask_gateway(MessageType.REMOTE_CHANGE, **change)

    async def _ask_gateway(self, kind: MessageType, **body: Any) -> dict[str, Any]:
        """Through the relay or not at all: over ssh a code would reach the node's own user, who is
        never to see one. A route that may change to ssh by itself (`auto`) counts as ssh."""
        route = self.remote.route
        if not route.relay or route.auto:
            raise MuleboxError("remote access is read and changed from here through the relay alone; at "
                               "home open the node's own dashboard", error_code="remote.not_allowed")
        return await self._ask(kind, **body)

    async def permission(self, action: str, **body: str) -> dict[str, Any]:
        """This dev machine's own questions to the owner (permission.py)."""
        return await self._ask(MessageType.PERMISSION, action=action, **body)

    async def log(self, job_id: str, offset: int) -> AsyncIterator[dict[str, Any]]:
        """The job's log from `offset`, a chunk as each is written, to its end (`eof`); a chunk with
        no `data` says the node still answers. The node ends a stream every few minutes; the next
        goes on where it was."""
        while True:
            async with contextlib.aclosing(self._log_once(job_id, offset)) as chunks:
                async for chunk in chunks:
                    offset = chunk["next_offset"]
                    yield chunk
                    if chunk["eof"]:
                        return

    async def _log_once(self, job_id: str, offset: int) -> AsyncIterator[dict[str, Any]]:
        loop = asyncio.get_running_loop()
        room, gone = threading.Semaphore(LOG_ROOM), threading.Event()
        chunks: asyncio.Queue[dict[str, Any] | Exception | None] = asyncio.Queue()
        stream = await asyncio.to_thread(self.remote.open_stream, request(
            MessageType.BOARD, action="log", job_id=job_id, offset=offset))

        def read() -> None:
            last: Exception | None = None
            try:
                while (line := stream.readline(_LIMIT)).endswith(b"\n"):
                    chunk = decode_line(line).body["chunk"]
                    while not room.acquire(timeout=1.0):  # a page slower than the log
                        if gone.is_set():
                            return
                    loop.call_soon_threadsafe(chunks.put_nowait, chunk)
                stream.finish()
            except Exception as exc:  # noqa: BLE001 - raised to the page's own reader
                last = exc
            try:
                loop.call_soon_threadsafe(chunks.put_nowait, last)
            except RuntimeError:
                pass  # the server stopped meanwhile

        threading.Thread(target=read, daemon=True, name="log").start()
        heard = False
        try:
            while (item := await asyncio.wait_for(chunks.get(), SILENT_S)) is not None:
                if isinstance(item, Exception):
                    raise item
                room.release()
                heard = True
                yield item
            if not heard:
                raise CoordinatorError("the node ended the log's stream with nothing in it")
        finally:
            gone.set()
            threading.Thread(target=stream.close, daemon=True).start()
