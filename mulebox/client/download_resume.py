"""`mulebox fetch` through the relay, so that a drop costs only what had not arrived (design.md,
Speed, Transfers; the node's side is coordinator/files.py, `send_from`).

`rpc-download-resume <job> <offset>` answers one line, `{"size", "sha256"}` of the job's pack,
then its bytes from `offset`. The client appends them to the file, and after a drop asks again
from where the file ends, waiting a little longer each time, at most TRIES drops. At the end the
whole file must have the size and sha256 the node named, else it is removed. A gateway from
before resuming refuses the stream before anything is sent; the pack then comes the old way. A
stream that brings no byte for STALL_S is ended and counted as a drop, so a stuck node or link
cannot hold `fetch` for ever.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import node_count
from mulebox.client.transfer_progress import Progress
from mulebox.common import relay_call, ssh, units
from mulebox.common.errors import MuleboxError
from mulebox.common.relay_call import RelayRefused

OP = "rpc-download-resume"
TRIES = 6
MOST_CALLS = 4 * TRIES
WAIT_MOST_S = 20.0
STALL_S = 120.0
_LOOK_S = 2.0
_HEAD_MOST = 512
_READ = 1 << 20


class DownloadError(MuleboxError):
    error_code = "remote.session"


def fetch(remote: Any, job_id: str, dest: Path,
          sleep: Callable[[float], None] = time.sleep) -> None:
    """The pack of `job_id` into `dest` (made new), through `remote` (client/remote.py)."""
    dest.open("xb").close()
    named: tuple[int, str] | None = None
    drops = 0
    progress = Progress("download", None)
    try:
        for call in range(MOST_CALLS):
            have = dest.stat().st_size
            try:
                with node_count.telling(remote, job_id, progress):
                    head = _call(remote, [remote.program, OP, job_id, str(have)], dest, progress)
            except RelayRefused as exc:
                if exc.error_code == "remote.not_allowed" and call == 0:
                    dest.unlink()
                    remote.download_whole(job_id, dest)
                    return
                raise
            except ssh.SSHUnavailable:
                head = None
            if head is not None:
                if named is not None and head != named:
                    raise DownloadError(f"the files of {job_id} changed on the node meanwhile")
                named = head
                if dest.stat().st_size >= named[0]:
                    _check(dest, *named)
                    progress.finish()
                    return
            drops += 1
            if drops >= TRIES:
                raise DownloadError(f"the download of {job_id} dropped {drops} times; "
                                    "`mulebox fetch` again goes on")
            wait = min(2.0 ** drops, WAIT_MOST_S)
            got = dest.stat().st_size
            done = f" at {units.size(got)}" + (f" of {units.size(named[0])}" if named else "")
            progress.pause()
            print(f"mulebox: the download's connection dropped{done}; resuming in {wait:.0f} s",
                  file=sys.stderr)
            sleep(wait)
        raise DownloadError(f"the download of {job_id} did not finish in {MOST_CALLS} tries")
    except BaseException:
        dest.unlink(missing_ok=True)
        raise


def _call(remote: Any, argv: list[str], dest: Path,
          progress: Progress | None = None) -> tuple[int, str] | None:
    """One stream: its head (size, sha256) once read, the bytes after it appended to `dest`,
    each counted on `progress`. None when it ended before the head; SSHUnavailable or
    RelayRefused as the link said."""
    command = remote.route.command(argv)
    with tempfile.TemporaryFile() as err, dest.open("ab") as out:
        try:
            proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=err)
        except OSError as exc:
            raise ssh.cannot_start(exc) from exc
        watch = _Watch(proc)
        try:
            assert proc.stdout is not None
            head = _head(proc.stdout.readline(_HEAD_MOST))
            watch.saw()
            if head is not None and progress is not None:
                progress.sized(head[0])
                have = out.tell()
                progress.at(have, resumed=have > 0)
            if head is not None:
                while chunk := proc.stdout.read1(_READ):
                    out.write(chunk)
                    watch.saw()
                    if progress is not None:
                        progress.advance(len(chunk))
            code = proc.wait()
        finally:
            watch.stop()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if watch.fired:
            raise ssh.SSHUnavailable("the download stalled")
        err.seek(0)
        said = err.read()
    if code != 0:
        relay_call.raise_said(said, ssh.SSHUnavailable, code)
        last = said.decode("utf-8", "replace").strip().splitlines()
        raise MuleboxError((last[-1] if last else f"exit {code}")
                           .removeprefix("mulebox: error ").split(": ", 1)[-1],
                           error_code="job.no_files")
    return head


class _Watch:
    """Ends `proc` once STALL_S pass with no byte from it."""

    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        self.fired = False
        self._proc = proc
        self._seen = time.monotonic()
        self._done = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def saw(self) -> None:
        self._seen = time.monotonic()

    def stop(self) -> None:
        self._done.set()

    def _run(self) -> None:
        while not self._done.wait(_LOOK_S):
            if time.monotonic() - self._seen > STALL_S:
                self.fired = True
                self._proc.kill()
                return


def _head(line: bytes) -> tuple[int, str] | None:
    if not line.endswith(b"\n"):
        return None
    try:
        said = json.loads(line)
        size, sha256 = said["size"], said["sha256"]
    except (ValueError, KeyError, TypeError):
        raise DownloadError("the node's answer to a download is not one this mulebox reads")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0 or not (
            isinstance(sha256, str) and len(sha256) == 64):
        raise DownloadError("the node named no size and sha256 for the download")
    return size, sha256


def _check(dest: Path, size: int, sha256: str) -> None:
    if dest.stat().st_size != size:
        raise DownloadError(f"the download is {dest.stat().st_size} bytes, not {size}")
    with dest.open("rb") as whole:
        if hashlib.file_digest(whole, "sha256").hexdigest() != sha256:
            raise DownloadError("the downloaded files do not match the node's sha256")
