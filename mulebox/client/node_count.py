"""What the node holds of an upload through the relay, asked while it moves (M27.21, part 2).

The client counts what the link took, which runs ahead of the node by the system's socket
buffers (client/transfer_progress.py). While an upload streams, `watching` asks the job's
`status` every POLL_S on a call of its own (the relay carries it beside the upload) and gives
the node's count (`transfer`, coordinator/transfers.py) to the progress. A node before 1.152.0
says no `transfer`; after MISSES answers without one the asking stops, and the link's count
stays.

A fetch goes the other way: the node's count runs ahead of what arrived, by the gateway's and the
relay's buffers, so `telling` gives the node the client's own count instead, as `seen` in a
`status` request every POLL_S and once more at the end (coordinator/transfers.py `seen`). A node
before 1.153.2 leaves the field alone; after MISSES failed requests the telling stops.
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator
from typing import Any

from mulebox.client.transfer_progress import Progress
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

FIRST_S = 3.0
POLL_S = 5.0
LAST_S = 5.0  # how long the end waits for the last count to be told, apart from POLL_S
MISSES = 3


@contextlib.contextmanager
def watching(remote: Any, job_id: str, progress: Progress) -> Iterator[None]:
    """Feed `progress` with the node's count while the block runs."""
    stop = threading.Event()
    asker = threading.Thread(target=_ask, args=(remote, job_id, progress, stop), daemon=True)
    asker.start()
    try:
        yield
    finally:
        stop.set()


def _ask(remote: Any, job_id: str, progress: Progress, stop: threading.Event) -> None:
    from mulebox.client.remote import request  # remote.py imports the uploads that use this

    misses = 0
    wait = FIRST_S
    while not stop.wait(wait) and misses < MISSES:
        wait = POLL_S
        try:
            body = remote.call(request(MessageType.STATUS, job_id=job_id)).body
        except (MuleboxError, OSError):
            misses += 1
            continue
        moving = body.get("transfer")
        if (isinstance(moving, dict) and moving.get("kind") == progress.kind
                and moving.get("state") == "moving" and isinstance(moving.get("bytes"), int)):
            misses = 0
            if not stop.is_set():
                progress.confirmed(moving["bytes"])
        else:
            misses += 1


@contextlib.contextmanager
def telling(remote: Any, job_id: str, progress: Progress) -> Iterator[None]:
    """Tell the node what of a fetch has arrived while the block runs, and once at its end."""
    stop = threading.Event()
    teller = threading.Thread(target=_tell, args=(remote, job_id, progress, stop), daemon=True)
    teller.start()
    try:
        yield
    finally:
        stop.set()
        teller.join(timeout=LAST_S)


def _tell(remote: Any, job_id: str, progress: Progress, stop: threading.Event) -> None:
    from mulebox.client.remote import request

    misses = 0
    wait = FIRST_S
    while misses < MISSES:
        last = stop.wait(wait)
        wait = POLL_S
        seen = {"kind": "download", "bytes": progress.done, "bytes_s": progress.speed()}
        try:
            remote.call(request(MessageType.STATUS, job_id=job_id, seen=seen))
            misses = 0
        except Exception:  # noqa: BLE001 - a count is a nicety: never the reason a fetch fails
            misses += 1
        if last:
            return
