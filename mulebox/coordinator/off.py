"""What a coordinator whose machine is off answers (common/off_mark.py; design.md, Turning mulebox
off). Requests are answered by a process of their own over ssh, service or not, so without this a
job would be taken and never run. What would wait for ever is refused with `node.off`; reading,
cancelling, and the results of jobs that other nodes still run go on. No node gets a job meanwhile:
`stopped` is asked wherever one could start."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import off_mark
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import holds
from mulebox.coordinator.errors import Conflict

# Requests that put something in line, with the actions that do (None: every one of them).
_NEW: dict[MessageType, frozenset[str] | None] = {
    MessageType.SUBMIT: None,
    MessageType.HOLD: frozenset({"make"}),
    MessageType.UPGRADE: frozenset({"queue", "release"}),
}


def check(msg: Message) -> None:
    """Raise for a request that would only wait here."""
    if msg.type not in _NEW:
        return
    actions = _NEW[msg.type]
    if actions is not None and msg.body.get("action") not in actions:
        return
    if (mark := off_mark.read()) is not None:
        raise Conflict(f"on the node with the queue mulebox is {off_mark.describe(mark)}; "
                       "nothing was put in line", error_code="node.off")


def stopped(conn: sqlite3.Connection, now: float) -> bool:
    """Whether no new job may start on any node: this machine is off, or a drain."""
    return holds.draining(conn, now) or off_mark.read() is not None


def reason() -> str | None:
    """Why a job waits, while the queue is off."""
    mark = off_mark.read()
    return None if mark is None else (f"on the node with the queue mulebox is "
                                      f"{off_mark.describe(mark)}; for the owner: `mulebox on` there "
                                      "lets it start")


def field() -> dict[str, Any]:
    """`off` in a queue reply: for `mulebox status`."""
    mark = off_mark.read()
    return {} if mark is None else {"off": {k: mark.get(k) for k in ("state", "since", "by", "why")}}
