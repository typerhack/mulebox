"""A snapshot sent through the relay so that a drop costs only what had not arrived (design.md,
Speed, Transfers; the node's side is coordinator/resume.py).

The first try sends the whole file from 0. When the connection drops, the client asks the node
where to go on (the same stream with nothing to send, at the file's end: the node answers
`resume_at`, or takes the upload when all of it had arrived) and sends the rest, waiting a little
longer each time, at most TRIES drops in all. A gateway from before resuming refuses the stream
before anything is sent; then the snapshot goes the old way, whole. A delta (only the files
that changed, client/delta.py) goes the same way, as `rpc-upload-delta-resume`.
"""

from __future__ import annotations

import sys
import time
from contextlib import nullcontext
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import node_count
from mulebox.client.transfer_progress import Progress
from mulebox.common import ssh, units
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message
from mulebox.common.relay_call import RelayRefused

TRIES = 6
MOST_CALLS = 4 * TRIES  # however the node answers, never more than this
WAIT_MOST_S = 20.0
OP = "rpc-upload-resume"
DELTA_OP = "rpc-upload-delta-resume"


class UploadError(MuleboxError):
    error_code = "remote.session"


def send(remote: Any, job_id: str, path: Path, sha256: str,
         sleep: Callable[[float], None] = time.sleep, digest: str | None = None) -> Message:
    """Send `path` as `job_id`'s snapshot through `remote` (client/remote.py), or with `digest`
    as its delta; the reply."""
    size = path.stat().st_size
    offset, drops, stuck, best = 0, 0, 0, 0
    named = [job_id, sha256] if digest is None else [job_id, sha256, digest]
    op, old = (OP, "rpc-upload") if digest is None else (DELTA_OP, "rpc-upload-delta")
    progress = Progress("upload" if digest is None else "delta", size)
    for call in range(MOST_CALLS):
        argv = [remote.program, op, *named, str(size), str(offset)]
        sending = offset < size  # at the file's end it only asks where the node stands
        if sending:
            progress.at(offset, resumed=call > 0 and drops > 0)
        try:
            with node_count.watching(remote, job_id, progress) if sending else nullcontext():
                reply = remote.send_file_from(argv, path, offset, progress if sending else None)
        except RelayRefused as exc:
            if exc.error_code == "remote.not_allowed" and call == 0:
                return remote.send_file([remote.program, old, *named], path)
            if exc.error_code != "request.conflict":
                raise
            # The node still reads the stream that dropped (through the relay it can take a
            # while to end): a drop like any other, asked again a little later, never the whole
            # snapshot sent again (seen 2026-12-20).
            drops += 1
            if drops >= TRIES:
                raise
            wait = min(2.0 ** drops, WAIT_MOST_S)
            print(f"mulebox: the node still reads the stream that dropped; asking again in "
                  f"{wait:.0f} s", file=sys.stderr)
            sleep(wait)
            offset = size
            continue
        except ssh.SSHUnavailable:
            drops += 1
            if drops >= TRIES:
                raise
            wait = min(2.0 ** drops, WAIT_MOST_S)
            progress.pause()
            print(f"mulebox: the upload's connection dropped; asking the node where to go on "
                  f"in {wait:.0f} s", file=sys.stderr)
            sleep(wait)
            offset = size  # nothing sent: the node says where it stands
            continue
        at = reply.body.get("resume_at")
        if at is None:
            progress.at(size)
            progress.finish()
            return reply
        if not isinstance(at, int) or isinstance(at, bool) or not 0 <= at <= size:
            raise UploadError(f"the node gave a resume point outside the snapshot: {at!r}")
        stuck = stuck + 1 if at <= best and at == offset else 0  # resume points only go on
        best = max(best, at)
        if stuck >= TRIES:
            raise UploadError(f"the upload makes no progress past {units.size(at)}")
        if 0 < at < size and offset == size:
            print(f"mulebox: resuming the upload at {units.size(at)} of {units.size(size)}",
                  file=sys.stderr)
        offset = at
    raise UploadError(f"the upload did not finish in {MOST_CALLS} tries")
