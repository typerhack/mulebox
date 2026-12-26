"""The `board` streams: a dev machine's own dashboard page told of every change from away
(design.md, The dashboard from away), as `queue_watch` tells a desktop's bar.

`live`: one `board_ok` with everything at once, then one with `queue` or `machines` within a second or two
of a change in it, and `loads`, the nodes' readings, every LOADS_S for the page's graphs, which also
says the node still answers. Nothing is asked again and again over the relay: the dev machine sends one
request and reads.

`log`: a job's log from `offset` as it is written, `ended` with the last of it. Not `watch`, which is
for who waits on the job: that one renews the job's lease and counts its result as told, so a page
left open would keep a job nobody follows, and an agent would never hear how its own went.

Each ends when the reader closes its end, and by itself after MAX_S: the reader opens another, which
the gateway lets in with the projects the device has then, and an upgraded node answers with its
new code. A device revoked, or away mode turned off, ends it at once (the gateway's session).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, BinaryIO

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import api, board_api, clients, remote_views, reservations
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.lineio import write_message
from mulebox.coordinator.principal import Principal
from mulebox.coordinator.queue_watch import waiter
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store

LOOK_S = 1.0
LOG_LOOK_S = 0.5
LOG_BEAT_S = 5.0
LOADS_S = 5.0
MAX_S = 300.0


ACTIONS = ("live", "log")


def board_watch(store: Store, staging: Staging, msg: Message, stdin: BinaryIO, stdout: BinaryIO, *,
                caller: Principal, cluster_slots: int = 1, clock: Callable[[], float] = time.time,
                sleep: Callable[[float], None] = time.sleep, max_s: float = MAX_S) -> int:
    clients.heard(store, msg.body, clock())
    wait = waiter(stdin, sleep)
    if msg.body.get("action") == "log":
        return _log(store, staging, msg, wait, stdout, clock, max_s)
    started = clock()
    seen: dict[str, str] = {}
    sent: float | None = None
    while (now := clock()) - started < max_s:
        req = Request(store, staging, msg, now, cluster_slots, None, caller)
        marks, parts = board_api.live(req)
        out: dict[str, Any] = {name: parts[name] for name in marks if marks[name] != seen.get(name)}
        if sent is None or now - sent >= LOADS_S:
            out["loads"], sent = parts["loads"], now
        if out:
            reply = Message(MessageType.BOARD_OK, msg.request_id, {"action": "live", "now": now, **out})
            write_message(stdout, remote_views.shape(caller, reply))
            seen = marks
        if wait(LOOK_S):
            break
    return 0


def _log(store: Store, staging: Staging, msg: Message, wait: Callable[[float], bool], stdout: BinaryIO,
         clock: Callable[[], float], max_s: float) -> int:
    job_id, offset = v.job_id(msg.body), v.integer(msg.body, "offset", low=0)
    started, spoke = clock(), None
    while (now := clock()) - started < max_s:
        with store.read() as conn:  # state before log: finished means the log is complete
            job = st.require_job(conn, job_id)
        chunk = api.log_chunk_body(staging, job, offset)
        if reservations.takes_late_log(job, now):  # its last step is still to come
            chunk = {**chunk, "eof": False}
        came = chunk["next_offset"] > offset
        if came or chunk["eof"] or spoke is None or now - spoke >= LOG_BEAT_S:
            write_message(stdout, Message(MessageType.BOARD_OK, msg.request_id, {
                "action": "log", "chunk": chunk, "ended": chunk["eof"]}))
            offset, spoke = chunk["next_offset"], now
        if chunk["eof"]:
            break
        if not came and wait(LOG_LOOK_S):
            break
    return 0
