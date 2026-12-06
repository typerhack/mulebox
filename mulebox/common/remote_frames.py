"""The frames of `mulebox-remote/1` (crates/mulebox-remote, frames.rs), as the coordinator's
remote entry reads and writes them on its Unix socket: a kind byte, a 4-byte big-endian length,
and at most 256 KB. A request's input arrives as `Data` frames ended by `End`; its output leaves
as `Data`, what it says on stderr as `Err`, and its end as `Exit`.

`FrameInput` and `FrameOutput` make the socket look like the stdin and stdout `mulebox rpc...`
has over SSH, so the same handlers run unchanged.
"""

from __future__ import annotations

import io
import json
import socket
import struct
import threading
from typing import Any

OPEN, DATA, END, EXIT, ERR = 1, 2, 3, 4, 5
KINDS = frozenset({1, 2, 3, 4, 5, 6, 7, 8})
MAX_FRAME = 256 * 1024
_HEAD = struct.Struct(">BI")


class FrameError(Exception):
    """A frame that breaks the protocol."""


def _exact(sock: socket.socket, size: int) -> bytes | None:
    """`size` bytes, or None if the stream ends before the first."""
    parts, got = [], 0
    while got < size:
        chunk = sock.recv(size - got)
        if not chunk:
            if got == 0:
                return None
            raise FrameError("the stream ended inside a frame")
        parts.append(chunk)
        got += len(chunk)
    return b"".join(parts)


def read(sock: socket.socket) -> tuple[int, bytes] | None:
    """The next frame's kind and body; None at the end of the stream."""
    head = _exact(sock, _HEAD.size)
    if head is None:
        return None
    kind, size = _HEAD.unpack(head)
    if kind not in KINDS or size > MAX_FRAME:
        raise FrameError("an unknown frame kind or a frame over its limit")
    body = _exact(sock, size) if size else b""
    if body is None:
        raise FrameError("the stream ended inside a frame")
    return kind, body


class Sender:
    """Writes frames, whole, from any thread."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.lock = threading.Lock()

    def send(self, kind: int, body: bytes = b"") -> None:
        with self.lock:
            for start in range(0, max(len(body), 1), MAX_FRAME):
                part = body[start:start + MAX_FRAME]
                self.sock.sendall(_HEAD.pack(kind, len(part)) + part)

    def send_json(self, kind: int, value: dict[str, Any]) -> None:
        self.send(kind, json.dumps(value, separators=(",", ":")).encode())


class FrameInput(io.RawIOBase):
    """The request's input: `Data` frames until `End` (or the gateway hanging up)."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.pending = b""
        self.ended = False

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        while not self.pending and not self.ended:
            frame = read(self.sock)
            if frame is None or frame[0] == END:
                self.ended = True
            elif frame[0] == DATA:
                self.pending = frame[1]
            else:
                raise FrameError("a frame a request's input does not have")
        size = min(len(buffer), len(self.pending))
        buffer[:size] = self.pending[:size]
        self.pending = self.pending[size:]
        return size


class FrameOutput(io.RawIOBase):
    """The request's stdout (`Data`) or stderr (`Err`)."""

    def __init__(self, sender: Sender, kind: int = DATA) -> None:
        self.sender = sender
        self.kind = kind
        self.head = bytearray()  # the start of the output, for the refusal's code

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        data = bytes(data)
        if len(self.head) < 64 * 1024:
            self.head.extend(data[:64 * 1024 - len(self.head)])
        if data:
            self.sender.send(self.kind, data)
        return len(data)
