"""Uploads that resume after a drop (design.md, Speed, Transfers; M27.7): through the relay, a
connection lost halfway through a snapshot costs only what was not yet received.

`rpc-upload-resume <job> <sha256> <size> <offset>`, the snapshot's bytes from `offset` on stdin.
What arrives is appended to a partial file of that job and snapshot in the uploads folder
(`.<job>.resume-<sha256>.part`, so recovery.py removes it with the job's other temporary
uploads), synced to disk every CHUNK, and kept when the stream ends early. The reply:

- `{"job_id", "state": "uploading", "resume_at": n}` when `offset` is not where the partial file ends (n bytes are there), or
  when the stream ended before `size`: the client sends again from n. A client starts at 0 and
  is told where to go on, so it never has to guess what arrived.
- the job's status, as `rpc-upload` gives it, once all `size` bytes are there and their sha256
  is the one named: the file is then taken in as the job's upload (uploads.accept_upload).

`rpc-upload-delta-resume <job> <sha256> <digest> <size> <offset>` is the same for a delta (only
the files that changed, coordinator/delta.py): `sha256` is then the delta's own, and once all of
it is there it is rebuilt into the snapshot as `rpc-upload-delta` would. As the snapshot's own
sha256 is known only then, a retry to a job past uploading is answered with its status once the
job took a snapshot (only its own client uploads to it); one cancelled before any is a conflict.

One stream of a job at a time (a lock), and one partial file per job: a new snapshot drops the
one before, so a device cannot fill the disk with many. A partial file longer than `size`, or
whose bytes do not hash to the name, is started again from nothing. A job already taken with
this snapshot is answered with its status, as the reply that said so may have been lost. A
complete upload that is not taken in (a delta whose rebuild differs, say) is removed, so a retry
at its end cannot make the node do that work again for nothing sent. The
gateway holds the whole `size` to the device's upload limit (exec.rs), as it comes in several
streams; cancelling or ending the job removes its partial file (staging.remove_upload).
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
from collections.abc import Callable
from typing import Any, BinaryIO

from mulebox.common.protocol import JobState
from mulebox.coordinator import delta, transfers, upload_lock, uploads
from mulebox.coordinator.errors import BadRequest, TooLarge
from mulebox.coordinator.staging import UPLOAD_MAX_BYTES, Staging
from mulebox.coordinator.store import Store
from mulebox.coordinator.validate import check_job_id
from mulebox.coordinator.views import status_body

CHUNK = 4 << 20  # synced to disk at least this often
LOCK_WAIT_S = 15.0
_READ = 1 << 20
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MODE = 0o640
_OPEN = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC


def part_name(job_id: str, sha256: str) -> str:
    return f".{job_id}.resume-{sha256}.part"


def number(word: str, what: str, most: int) -> int:
    if not word.isdigit() or len(word) > 12 or int(word) > most:
        raise BadRequest(f"{what} must be a whole number from 0 to {most}")
    return int(word)


def accept(store: Store, staging: Staging, job_id: str, sha256: str, size_word: str,
           offset_word: str, stream: BinaryIO, now: float,
           digest: str | None = None, device: str | None = None) -> dict[str, Any]:
    """Take what `stream` sends from `offset`; the reply body (module docstring). With `digest`,
    what is sent is a delta, rebuilt against the project's last snapshot at the end. What has
    arrived is counted as it comes, for `status` and the dashboard (transfers.py)."""
    check_job_id(job_id)
    if not _SHA256.fullmatch(sha256) or (digest is not None and not _SHA256.fullmatch(digest)):
        raise BadRequest("sha256 must be 64 lowercase hex characters")
    size = number(size_word, "the size", UPLOAD_MAX_BYTES)
    offset = number(offset_word, "the offset", UPLOAD_MAX_BYTES)
    job = store.get_job(job_id)
    if job is not None and job["state"] != JobState.UPLOADING and (
            job.get("upload_sha256") is not None if digest is not None
            else job.get("upload_sha256") == sha256):
        return status_body(job)  # taken already, its reply lost on the way: say so again
    uploads.require_uploading(job, job_id)
    # One stream of the job at a time, whatever snapshot it names. A stream that dropped can
    # hold it a moment more, until the node sees its end: a retry waits LOCK_WAIT_S for that.
    with upload_lock.held(staging, job_id, "resume", LOCK_WAIT_S), \
            staging.folder(staging.uploads_dir) as dir_fd:
        _forget_others(dir_fd, job_id, sha256)
        return _take(store, staging, dir_fd, job_id, sha256, size, offset, stream, now, digest,
                     device)


def _take(store: Store, staging: Staging, dir_fd: int, job_id: str, sha256: str, size: int,
          offset: int, stream: BinaryIO, now: float, digest: str | None,
          device: str | None = None) -> dict[str, Any]:
    name = part_name(job_id, sha256)
    fd = os.open(name, _OPEN, _MODE, dir_fd=dir_fd)
    try:
        have = _usable(fd, size)
        if offset != have:
            return _resume_at(job_id, have)
        counter = transfers.Counter(store, job_id, "upload" if digest is None else "delta",
                                    device, size, have)
        try:
            have = _append(fd, stream, have, size, counter.at)
        finally:
            counter.end()
        if have < size:
            return _resume_at(job_id, have)  # the stream ended early: send the rest
        if _digest(fd) != sha256:
            os.ftruncate(fd, 0)
            raise BadRequest("the snapshot's bytes do not match its sha256; send it again")
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            with os.fdopen(os.dup(fd), "rb") as whole:
                if digest is None:
                    job, position = uploads.accept_upload(store, staging, job_id, sha256, whole,
                                                          now)
                else:
                    job, position = delta.accept(store, staging, job_id, sha256, digest, whole,
                                                 now)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):  # a cancel may have removed it
                os.unlink(name, dir_fd=dir_fd)  # not taken: a retry sends it again
            raise
        os.unlink(name, dir_fd=dir_fd)
    finally:
        os.close(fd)
    return status_body(job, position)


def _forget_others(dir_fd: int, job_id: str, sha256: str) -> None:
    """At most one partial snapshot per job: a new one drops the one before."""
    keep = part_name(job_id, sha256)
    for name in os.listdir(dir_fd):
        if name.startswith(f".{job_id}.resume-") and name.endswith(".part") and name != keep:
            os.unlink(name, dir_fd=dir_fd)


def _resume_at(job_id: str, have: int) -> dict[str, Any]:
    """A status reply (protocol.py asks job_id and state of one) saying where to go on."""
    return {"job_id": job_id, "state": "uploading", "resume_at": have}


def _usable(fd: int, size: int) -> int:
    have = os.fstat(fd).st_size
    if have > size:
        os.ftruncate(fd, 0)  # not this snapshot's: start again
        return 0
    return have


def _append(fd: int, stream: BinaryIO, have: int, size: int,
            seen: Callable[[int], None] = lambda have: None) -> int:
    os.lseek(fd, have, os.SEEK_SET)
    unsynced = 0
    try:
        # What has come so far, not a full _READ: a buffered stream's read() waits for all of
        # it, so a slow upload was counted (and synced) only once a megabyte had arrived.
        take = getattr(stream, "read1", stream.read)
        while chunk := take(_READ):
            if have + len(chunk) > size:
                raise TooLarge(f"more than the {size} bytes the upload named")
            view = memoryview(chunk)
            while view:
                view = view[os.write(fd, view):]
            have += len(chunk)
            seen(have)
            unsynced += len(chunk)
            if unsynced >= CHUNK:
                os.fsync(fd)
                unsynced = 0
    finally:
        os.fsync(fd)  # what arrived stays, also when the stream broke
    return have


def _digest(fd: int) -> str:
    os.lseek(fd, 0, os.SEEK_SET)
    digest = hashlib.sha256()
    while chunk := os.read(fd, _READ):
        digest.update(chunk)
    return digest.hexdigest()
