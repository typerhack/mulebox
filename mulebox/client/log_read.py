"""Reading a finished job's log from the node: whole, or only its end for the failure summary."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.client import summary
from mulebox.client.remote import request
from mulebox.common.protocol import MessageType


def read(remote: Any, job_id: str, offset: int, sink: Callable[[dict], None]) -> None:
    while True:
        reply = remote.call(request(MessageType.LOGS, job_id=job_id, offset=offset))
        sink(reply.body)
        next_offset = reply.body.get("next_offset", offset)
        if reply.body.get("eof", True) or next_offset == offset:
            return
        offset = next_offset


def tail_of(remote: Any, job_id: str, body: dict[str, Any]) -> summary.LogTail:
    """The end of the log, as much as a summary looks at; `body` is the job's status."""
    tail = summary.LogTail()
    size = body.get("log_size")
    start = max(0, size - summary.TAIL_BYTES) if isinstance(size, int) else 0
    tail.cut = start > 0
    read(remote, job_id, start, lambda chunk: tail.feed(chunk.get("data") or ""))
    return tail
