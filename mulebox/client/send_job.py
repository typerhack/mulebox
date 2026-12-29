"""Sending a job: the `submit` request and the snapshot's upload, shared by a plain job
(submit.py) and the shards of a sharded one (shards.py)."""

from __future__ import annotations

from typing import Any, Protocol, TextIO

from mulebox.client import delta, node_where, report
from mulebox.client.remote import CoordinatorError, request
from mulebox.client.snapshot import Snapshot
from mulebox.common import away_allow
from mulebox.common.protocol import Message, MessageType


class Remote(Protocol):
    def call(self, msg: Message) -> Message: ...


def submit(remote: Any, body: dict[str, Any]) -> Message:
    """Send `body`; a job sent to a node that its coordinator did not keep is cancelled."""
    reply = remote.call(request(MessageType.SUBMIT, **body, **{away_allow.CAN: [away_allow.ASKS]}))
    for mark in node_where.MARKS:
        if body.get(mark) and reply.body.get(mark) != body[mark]:
            too_old(remote, reply.body["job_id"], f"--{mark}")
    return reply


def upload(remote: Any, job_id: str, reply: dict[str, Any], snap: Snapshot, err: TextIO) -> None:
    """The snapshot, when the job waits for it: only what changed when the node can take that."""
    if reply.get("state") == "uploading":
        if not delta.send(remote, job_id, snap, lambda m: report.status(err, m)):
            remote.upload(job_id, snap.path, snap.sha256)


def too_old(remote: Remote, job_id: str, flag: str) -> None:
    """A coordinator that did not echo `flag` ignored it: the job must not run without it."""
    remote.call(request(MessageType.CANCEL, job_id=job_id))
    raise CoordinatorError(f"the node's mulebox is too old for {flag}, so the job "
                           f"was cancelled. Upgrade it (docs/install.md), or run without {flag}.",
                           error_code="node.too_old",
                           fix=f"`mulebox setup <host>` upgrades the node; or run without {flag}")
