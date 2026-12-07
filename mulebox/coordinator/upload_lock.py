"""One taker of a job's upload at a time, across the node's processes (each ssh or remote stream
is one): a lock file per job and kind in the staging's `locks/` folder, removed with the job's
upload (staging.remove_upload). uploads.accept_upload takes `upload`, coordinator/resume.py
`resume` for its streams.
"""

from __future__ import annotations

import fcntl
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager

from mulebox.coordinator.errors import Conflict
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.validate import check_job_id

KINDS = ("upload", "resume")
_MODE = 0o640


@contextmanager
def held(staging: Staging, job_id: str, kind: str = "upload",
         wait_s: float | None = None) -> Iterator[None]:
    """Waits for the lock, or `wait_s` and then Conflict."""
    check_job_id(job_id)
    if kind not in KINDS:
        raise ValueError(kind)
    with staging.folder(staging.locks_dir) as dir_fd:
        fd = os.open(f"{job_id}.{kind}", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                     _MODE, dir_fd=dir_fd)
    try:
        _flock(fd, wait_s)
        yield
    finally:
        os.close(fd)


def _flock(fd: int, wait_s: float | None) -> None:
    if wait_s is None:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    end = time.monotonic() + wait_s
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= end:
                raise Conflict("another stream is sending this job's upload now") from None
            time.sleep(0.2)
