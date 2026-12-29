"""The `queue_watch` stream: a desktop's bar told of every change, in place of its asking every 5 s
(M31.2; design.md, mulebox in the desktop's bar).

One `queue_ok` (bar.py) at once, then another within a second or two of a change, and at least every
EVERY_S, so the reader knows the node still answers. Between them the loop costs one look a second at
SQLite's `data_version`, and a few small reads (bar.changes) when another process wrote.

It ends when the reader closes its end, and by itself after MAX_S: the reader opens another, so a
node that was upgraded meanwhile answers with its new code. It holds no lease and no job.
"""

from __future__ import annotations

import os
import select
import time
from collections.abc import Callable
from typing import Any, BinaryIO

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import bar, clients, off, remote_views
from mulebox.coordinator import validate as v
from mulebox.coordinator.lineio import write_message
from mulebox.coordinator.principal import Principal
from mulebox.coordinator.store import Store

LOOK_S = 1.0
EVERY_S = 30.0
ANYWAY_S = 5.0  # a node goes offline, and a pause ends, with nobody writing
AWAY_S = 60.0  # how often the gateway is asked for away mode, which runs a program
MAX_S = 600.0


def waiter(stdin: BinaryIO, sleep: Callable[[float], None]) -> Callable[[float], bool]:
    """`wait(seconds)`: True once the reader closed its end. What it sends is not read into anything."""
    try:
        fd = stdin.fileno()
    except (OSError, ValueError, AttributeError):  # a test's stream: it only sleeps
        return lambda seconds: bool(sleep(seconds))

    def wait(seconds: float) -> bool:
        ready, _, _ = select.select([fd], [], [], seconds)
        return bool(ready) and not os.read(fd, 65536)
    return wait


def queue_watch(store: Store, msg: Message, stdin: BinaryIO, stdout: BinaryIO, *, caller: Principal,
                dashboard: dict[str, Any] | None = None, cluster_slots: int = 1,
                clock: Callable[[], float] = time.time,
                sleep: Callable[[float], None] = time.sleep, max_s: float = MAX_S) -> int:
    clients.heard(store, msg.body, clock())
    client, wait = v.text(msg.body, "client", None), waiter(stdin, sleep)
    started = clock()
    seen: Any = None
    version, looked, sent, asked = None, 0.0, 0.0, 0.0
    marked: Any = None
    away: dict[str, Any] = {}
    while (now := clock()) - started < max_s:
        with store.read() as conn:
            written = conn.execute("PRAGMA data_version").fetchone()[0]
            found, mark = seen, off.field()  # a file, which no `data_version` tells of
            if written != version or mark != marked or now - looked >= ANYWAY_S:
                version, marked, looked, found = written, mark, now, (mark, bar.changes(conn, now))
        if found != seen or now - sent >= EVERY_S:
            if now - asked >= AWAY_S:
                away, asked = bar.away_until(caller), now
            with store.read() as conn:
                body = bar.body(conn, now, caller=caller, client=client, dashboard=dashboard,
                                cluster_slots=cluster_slots, away=away)
            write_message(stdout, remote_views.shape(caller, Message(MessageType.QUEUE_OK,
                                                                     msg.request_id, body)))
            seen, sent = found, now
        if wait(LOOK_S):
            break
    return 0
