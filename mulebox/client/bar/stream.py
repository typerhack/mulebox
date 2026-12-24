"""The node's `queue_watch`, read in a thread so the bar can go on looking at its own clock and reader
(M31.2). Closing it ends its ssh, and with it the node's side."""

from __future__ import annotations

import queue  # its Empty
import threading
from typing import Any

from mulebox.client.remote import Remote, decode_line
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MAX_LINE_BYTES, Message, MessageType

_LIMIT = MAX_LINE_BYTES + 3


class Stream:
    def __init__(self, remote: Remote, msg: Message) -> None:
        self._duplex = remote.open_stream(msg)
        self._told = threading.Condition()
        self._newest: dict[str, Any] | None = None  # only the last: an unread one is out of date
        self._ended = False
        self._thread = threading.Thread(target=self._read, daemon=True, name="queue-watch")
        self._thread.start()

    def _read(self) -> None:
        try:
            while line := self._duplex.readline(_LIMIT):
                if not line.endswith(b"\n"):
                    break  # half a line of a connection that dropped
                reply = decode_line(line)
                if reply.type is MessageType.QUEUE_OK and isinstance(reply.body.get("bar"), dict):
                    with self._told:
                        self._newest = reply.body
                        self._told.notify()
        except (MuleboxError, OSError, ValueError):
            pass  # ended either way: the next ask says what is wrong
        with self._told:
            self._ended = True
            self._told.notify()

    def next(self, timeout_s: float) -> dict[str, Any] | None:
        """The newest reply that came, None once the stream ended; raises queue.Empty when nothing
        came in time."""
        with self._told:
            self._told.wait_for(lambda: self._newest is not None or self._ended, timeout_s)
            body, self._newest = self._newest, None
            if body is None and not self._ended:
                raise queue.Empty
            return body

    def close(self) -> None:
        self._duplex.close()
        self._thread.join(timeout=1.0)
