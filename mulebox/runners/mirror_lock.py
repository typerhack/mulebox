"""The locks of a checkout copy (mirror.py), as files beside it in its owner folder, each opened
through a descriptor of that folder after safepath proved no symlink on the way:

- `fetch` (exclusive): one git writes into the copy at a time, a make included. The descriptor
  is handed to that git (mirror_git.run's `keep`), so the lock lasts as long as git and its
  helpers do, even when the worker that started it is gone: a new worker never starts a
  second fetch beside one it cannot see.
- `use` (shared while a container starts with the copy, exclusive to retire it or to put a new
  one in place): a container's generation label and its mount are always the same copy, as no
  copy is renamed between reading its generation and Docker's mount of it (mirror_mount.Mount).
"""

from __future__ import annotations

import fcntl
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from mulebox.common.safepath import open_dir
from mulebox.runners.mirror_git import MirrorError
from mulebox.worker.paths import NodePaths

KINDS = ("fetch", "use")


def name(copy: Path, kind: str) -> str:
    if kind not in KINDS:
        raise ValueError(kind)
    return f".{copy.name}.{kind}"


def take(paths: NodePaths, copy: Path, kind: str, *, shared: bool = False,
         wait_s: float = 0.0, cancel: threading.Event | None = None) -> int:
    """The lock's descriptor, once held; MirrorError when another holds it past `wait_s` (or
    `cancel` is set). The caller closes it (`give`)."""
    folder = open_dir(copy.parent, paths.roots)
    try:
        fd = os.open(name(copy, kind), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=folder)
    finally:
        os.close(folder)
    end = time.monotonic() + wait_s
    try:
        while True:
            try:
                fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                if time.monotonic() >= end or (cancel is not None and cancel.is_set()):
                    raise MirrorError(f"the copy is busy ({kind}): another git or a starting "
                                      "container holds it") from None
                time.sleep(0.1)
    except BaseException:
        os.close(fd)
        raise


def give(fd: int | None) -> None:
    if fd is not None:
        os.close(fd)


@contextmanager
def held(paths: NodePaths, copy: Path, kind: str, *, shared: bool = False,
         wait_s: float = 0.0, cancel: threading.Event | None = None) -> Iterator[int]:
    fd = take(paths, copy, kind, shared=shared, wait_s=wait_s, cancel=cancel)
    try:
        yield fd
    finally:
        give(fd)
