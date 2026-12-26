"""One fetch of what a project keeps fresh (data_store.py): by the node beside its jobs
(agent_data.py), or inside a run that found no copy it may use (data_commands.py).

The command writes into an empty folder of its own beside the copies, which becomes the newest copy
with one rename once the command passed and its files are on the disk. So a fetch cut off, a failed
one or a power cut leaves the copy before as it was. One runs per entry at a time, held by a lock; one
whose lock file is gone was removed with its project, and changes nothing any more.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from signal import SIGKILL, SIGTERM
from typing import IO

from mulebox.common import private_file
from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_id
from mulebox.common.redact import Redactor, secret_values
from mulebox.common.safepath import ensure_dir
from mulebox.common.tree_size import size_of
from mulebox.worker.data_store import Copy, Entry
from mulebox.worker.executor import group_alive, signal_group
from mulebox.worker.paths import NodePaths

VARIABLE = "MULEBOX_DATA_DIR"
STOP_S = 5.0  # under the executor's own grace, which ends this program
WHY_CHARS = 300
BEAT_S = 30.0


class FetchFailed(MuleboxError):
    error_code = "data.fetch"


def fetch(paths: NodePaths, entry: Entry, remove: Callable[[Path], None], limit_s: float,
          env: Mapping[str, str], enough: Callable[[Entry], bool] = lambda _: False,
          beat: Callable[[float], None] = lambda _: None) -> Copy | None:
    """The newest copy, a new one unless `enough` says, once no other fetch runs, that what is
    there will do (None: with no copy yet, for a try that is to wait). `beat` hears every BEAT_S how long
    it has been, so a run that waits for a quiet download does not look stuck."""
    end = time.monotonic() + limit_s
    with (entry.folder / "lock").open("a") as lock:
        _hold(lock.fileno(), end, beat)
        if enough(entry):
            return entry.newest()
        try:
            copy = _run(paths, entry, remove, end, env, lock, beat)
        except (MuleboxError, OSError) as exc:
            if _still(entry, lock):
                tries = int(entry.failures().get("tries", 0)) + 1
                private_file.write(entry.folder / "failed.json", json.dumps(
                    {"tries": tries, "at": time.time(), "why": Redactor(secret_values(env)).redact(str(exc))[:WHY_CHARS]}) + "\n")
            raise exc if isinstance(exc, MuleboxError) else FetchFailed(str(exc)) from exc
        (entry.folder / "failed.json").unlink(missing_ok=True)
        for old in entry.outdated(time.time()):
            remove(old.path)
        return copy


def _hold(fd: int, end: float, beat: Callable[[float], None]) -> None:
    began = said = time.monotonic()
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= end:
                raise FetchFailed("another fetch of it is still going") from None
            time.sleep(0.5)
            if time.monotonic() - said >= BEAT_S:
                said = time.monotonic()
                beat(said - began)


def _still(entry: Entry, lock: IO[str]) -> bool:
    """Whether this fetch's entry is the one there now: not removed, nor made anew since."""
    try:
        return os.path.samestat(os.fstat(lock.fileno()), (entry.folder / "lock").lstat())
    except OSError:
        return False


def _run(paths: NodePaths, entry: Entry, remove: Callable[[Path], None], end: float,
         env: Mapping[str, str], lock: IO[str], beat: Callable[[float], None]) -> Copy:
    if not _still(entry, lock):
        raise FetchFailed("it was removed from this node meanwhile")
    for left in entry.folder.glob("incoming-*"):
        remove(left)
    incoming = ensure_dir(entry.folder / f"incoming-{new_id('job')}", paths.roots)
    incoming.chmod(0o755)  # a container's user reads it
    log, began = entry.folder / "last.log", time.time()
    try:
        with log.open("wb") as out:
            proc = subprocess.Popen(["bash", "-e", "-o", "pipefail", "-c", entry.source.fetch],
                                    cwd=incoming, env={**env, VARIABLE: str(incoming)},
                                    stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, start_new_session=True)
            code = _wait(proc, end, beat)
        if code != 0:
            raise FetchFailed(("it took too long and was stopped" if code is None else
                               f"it failed (exit {code})") + _last(log))
        if not any(incoming.iterdir()):
            raise FetchFailed(f"it passed and wrote nothing into ${VARIABLE}")
        _to_disk(incoming)
        if not _still(entry, lock):
            raise FetchFailed("it was removed from this node meanwhile")
        copies, newest = ensure_dir(entry.folder / "copies", paths.roots), entry.newest()
        stamp = max(int(time.time() * 1000), int(newest.at * 1000) + 1 if newest else 0)
        private_file.write(entry.folder / "last.json", json.dumps(
            {"stamp": stamp, "size": size_of(incoming), "took_s": round(time.time() - began, 1)}) + "\n")
        os.rename(incoming, copies / str(stamp))
        _flush(copies)
        return Copy(copies / str(stamp), stamp / 1000)
    except BaseException:
        if os.path.lexists(incoming):
            try:
                remove(incoming)
            except (MuleboxError, OSError):
                pass  # the next fetch removes it first
        raise


def _to_disk(folder: Path) -> None:
    """A power cut must not leave a named copy with its files half there. Linux's sync waits for
    them; a Mac's returns before, so each is flushed there."""
    os.sync()
    if sys.platform != "darwin":
        return
    for here, _, files in os.walk(folder):
        for name in files:
            _flush(Path(here) / name)
        _flush(Path(here))


def _flush(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return  # a link, or another user's
    try:
        if sys.platform == "darwin":
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        else:
            os.fsync(fd)
    except OSError:
        pass  # not a kind of file that can be
    finally:
        os.close(fd)


def _wait(proc: subprocess.Popen, end: float, beat: Callable[[float], None]) -> int | None:
    """Its exit code; None when it was stopped at `end`. Told to end first, so a `docker run` in it
    stops its container; a stopped worker or run does the same."""
    began = time.monotonic()
    try:
        while True:
            left = max(0.0, end - time.monotonic())
            try:
                return proc.wait(min(left, BEAT_S))
            except subprocess.TimeoutExpired:
                if left <= BEAT_S:
                    raise
                beat(time.monotonic() - began)
    except BaseException as exc:
        for sig in (SIGTERM, SIGKILL):
            signal_group(proc.pid, sig)
            if _gone(proc):
                break
        if isinstance(exc, subprocess.TimeoutExpired):
            return None
        raise


def _gone(proc: subprocess.Popen) -> bool:
    """All it started, not the shell alone."""
    until = time.monotonic() + STOP_S
    while time.monotonic() < until:
        proc.poll()
        if not group_alive(proc.pid):
            return True
        time.sleep(0.05)
    return False


def _last(log: Path) -> str:
    lines = [line.strip() for line in
             log.read_bytes()[-4000:].decode("utf-8", "replace").splitlines() if line.strip()]
    return f": {lines[-1]}" if lines else ""
