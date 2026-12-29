"""What a coordinator whose machine is off answers (common/off_mark.py; design.md, Turning mulebox
off). Requests are answered by a process of their own over ssh, service or not, so without this a
job would be taken and never run. What would wait for ever is refused with `node.off`; reading,
cancelling, and the results of jobs that other nodes still run go on. No node gets a job meanwhile:
`stopped` is asked wherever one could start.

A GitHub run is not mulebox's to refuse once a runner took it: one that a node's runner has when that node
begins to turn off would wait for a slot for ever, and be lost with its runner. `leaving` gives it the
slot, so `off` waits for its end. A runner on another node asks for a slot (`reserve`) and is
refused; its hook waits and asks again (runners/hooks.py), as for a coordinator out of reach."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import off_mark
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import holds, pause_notes, workers
from mulebox.coordinator.errors import Conflict

# Requests that put something in line, with the actions that do (None: every one of them).
_NEW: dict[MessageType, frozenset[str] | None] = {
    MessageType.SUBMIT: None,
    MessageType.RESERVE: None,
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
        if msg.type is MessageType.RESERVE and (
                msg.body.get("grant") or _ends_here(mark, msg.body.get("worker"))):
            return  # a run that has its slot, or one this machine's `off` waits for
        raise Conflict(f"on the node with the queue mulebox is {off_mark.describe(mark)}; "
                       "nothing was put in line", error_code="node.off")


def stopped(conn: sqlite3.Connection, now: float) -> bool:
    """Whether no new job may start on any node: this machine is off, or a drain."""
    return holds.draining(conn, now) or off_mark.read() is not None


def _ends_here(mark: off_mark.Mark, worker: Any) -> bool:
    return mark.get("state") == off_mark.TURNING_OFF and mark.get("node") == worker


def leaving(conn: sqlite3.Connection, job: dict[str, Any], now: float) -> bool:
    """Whether the waiting reservation `job` is of a run that a runner took, on a node turning off."""
    from mulebox.coordinator import gh_rows  # which asks reservations.py, and that this module

    worker = job["pinned_worker"]
    if gh_rows.is_unbound(job) or holds.draining(conn, now):
        return False
    if (mark := off_mark.read()) is not None:
        return _ends_here(mark, worker)
    note = pause_notes.read(conn, "machine", worker) or {}
    return workers.is_draining(conn, worker) and note.get("off") is True


def reason() -> str | None:
    """Why a job waits, while the queue is off."""
    mark = off_mark.read()
    return None if mark is None else (f"on the node with the queue mulebox is "
                                      f"{off_mark.describe(mark)}; for the owner: `mulebox on` there "
                                      "lets it start")


def field() -> dict[str, Any]:
    """`off` in a queue reply: for `mulebox status` and a desktop's bar."""
    mark = off_mark.read()
    return {} if mark is None else {"off": {k: mark.get(k) for k in ("state", "since", "by", "why", "node")}}
