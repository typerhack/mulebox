"""How far an archive or a compressed list from elsewhere may unpack: one budget for all readers.

A snapshot is capped at 1 GiB as it arrives (coordinator/staging.py), but gzip packs a run of
zeros a thousand to one, so a small upload could unpack to more than a node's disk, or keep a
reader hashing for hours (docs/design.md, Remote access through a relay, M27.2). Every place that
reads such an archive (the node's manifest and delta rebuild, the worker's extraction, `mulebox
fetch`) counts its entries and bytes here, and stops at the first one past the budget, before it
is read. The limits sit far above a real project's snapshot, which leaves out what a build makes.
"""

from __future__ import annotations

import tarfile
import zlib
from typing import BinaryIO

from mulebox.common import units
from mulebox.common.errors import MuleboxError

MAX_BYTES = 8 << 30  # a snapshot, a kept-files pack or a toolchain, unpacked
MAX_MEMBERS = 500_000
MAX_LIST_BYTES = 64 << 20  # a file list (manifest) once unpacked
_GZIP = 16 + zlib.MAX_WBITS  # zlib's window bits for a gzip header


class UnpackLimit(MuleboxError):
    """An archive or list would unpack to more than its budget."""

    error_code = "request.too_large"


class Budget:
    """Counts what one archive unpacks to; `take` raises at the first entry past a limit."""

    def __init__(self, what: str, max_bytes: int | None = None,
                 max_members: int | None = None) -> None:
        self.what = what
        self.max_bytes = MAX_BYTES if max_bytes is None else max_bytes
        self.max_members = MAX_MEMBERS if max_members is None else max_members
        self.members = 0
        self.bytes = 0

    def take(self, member: tarfile.TarInfo) -> None:
        self.members += 1
        if self.members > self.max_members:
            raise UnpackLimit(f"{self.what} holds more than {self.max_members} entries",
                              fix="leave generated folders out of the snapshot (.gitignore)")
        if member.isfile():
            self.bytes += max(0, member.size)
            if self.bytes > self.max_bytes:
                raise UnpackLimit(
                    f"{self.what} unpacks to more than {units.size(self.max_bytes)}",
                    fix="leave generated folders out of the snapshot (.gitignore)")


def gunzip(data: bytes, what: str, max_bytes: int | None = None) -> bytes:
    """`data` unpacked from gzip, refused once it passes `max_bytes`; ValueError if broken."""
    max_bytes = MAX_LIST_BYTES if max_bytes is None else max_bytes
    unpacker = zlib.decompressobj(_GZIP)
    try:
        out = unpacker.decompress(data, max_bytes + 1)
    except zlib.error as exc:
        raise ValueError(f"not gzip: {exc}") from None
    if len(out) > max_bytes or unpacker.unconsumed_tail:
        raise UnpackLimit(f"{what} unpacks to more than {units.size(max_bytes)}")
    if not unpacker.eof:
        raise ValueError("gzip data ends early")
    return out


def read_capped(stream: BinaryIO, what: str, max_bytes: int) -> bytes:
    """All of `stream`, refused once it passes `max_bytes`."""
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise UnpackLimit(f"{what} is larger than {units.size(max_bytes)}")
    return data
