"""Whose program is at the other end of a connection from this machine (Linux). A browser is often
started with the address in its arguments, which every user can read while it starts, so a pass could be
used by another user first: `/open` takes it only from this user's own programs."""

from __future__ import annotations

import os
import socket
import struct
from pathlib import Path

TABLE = Path("/proc/net/tcp")


def _hex(address: tuple[str, int]) -> str:
    [number] = struct.unpack("=I", socket.inet_aton(address[0]))
    return f"{number:08X}:{address[1]:04X}"


def another_users(peer: tuple[str, int], here: tuple[str, int], table: Path = TABLE,
                  uid: int | None = None) -> bool:
    """Whether another user's program made the connection from `peer` to `here`; False where the system
    keeps no such table (macOS, where a browser gets its address with no arguments)."""
    try:
        rows = table.read_text().splitlines()[1:]
    except OSError:
        return False
    want = [_hex(peer), _hex(here)]
    for row in rows:
        words = row.split()
        if words[1:3] == want:
            return int(words[7]) != (os.getuid() if uid is None else uid)
    return True  # the table has every connection there is
