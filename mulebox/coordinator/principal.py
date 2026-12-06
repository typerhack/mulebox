"""Who sent a request, and what that caller may do: one check before any handler runs.

docs/design.md, Remote access through a relay, What a device may do (M27.2). The caller is known
from how it reached the node, never from what its message says:

- `owner`: the node's own user over SSH, as every client command arrives today. It may do
  anything; the check passes everything.
- `worker`: a worker's key, through the ssh gate, which names the worker from its authorized_keys
  line (worker_keys.py). It may send only a worker's requests, and only as itself: a `worker`
  field must be its own name, and a message about a job (an upgrade of it included) only about a
  job it holds.
- `lan-device`: a dev machine at home on its key of mulebox's own, through the ssh gate, which
  names the device from its authorized_keys line (device_keys.py, M27.12). Everything an agent
  and the CLI do there day to day (jobs, the queue's controls, holds, project folders, reads,
  asking for space), never the owner's (node settings, draining or removing a node, answering
  an ask, upgrades) or a worker's. Its jobs carry its name as their `client`, whatever the
  message says (`stamp`), and only its own jobs' files go up or come back through it.
- `device`: a dev machine away from home, through the gateway (M27.6). Only job operations, and
  only reading what changes nothing for others. Listed here so the list is in one place.

Every list denies what it does not name. design.md, A key of mulebox's own, has the table.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.store import Store
from mulebox.coordinator.worker_keys import WORKER_MESSAGES

OWNER_ROLE, WORKER_ROLE, DEVICE_ROLE = "owner", "worker", "device"
LAN_DEVICE_ROLE = "lan-device"

DEVICE_MESSAGES = frozenset({
    MessageType.SUBMIT, MessageType.STATUS, MessageType.WATCH, MessageType.LOGS,
    MessageType.CANCEL, MessageType.JOB_OK, MessageType.TAKE, MessageType.GROUP,
    MessageType.QUEUE, MessageType.HISTORY, MessageType.PROJECTS, MessageType.MACHINES,
    MessageType.STATS, MessageType.USAGE, MessageType.STORAGE, MessageType.ASKS,
})
LAN_DEVICE_MESSAGES = DEVICE_MESSAGES | frozenset({
    MessageType.HEARTBEAT, MessageType.REACH, MessageType.JOB_CONTROL, MessageType.HOLD,
    MessageType.QUEUE_RULES, MessageType.PROJECT_PAUSE, MessageType.PROJECT_ORDER,
    MessageType.STORAGE_KEEP, MessageType.MACHINE, MessageType.NODE_SETTINGS,
})
# Messages a role may send with only some actions; any other action is refused.
_ACTIONS = {
    (DEVICE_ROLE, MessageType.ASKS): frozenset({"read", "ask"}),  # never answer an ask
    (LAN_DEVICE_ROLE, MessageType.ASKS): frozenset({"read", "ask"}),
    (LAN_DEVICE_ROLE, MessageType.MACHINE): frozenset({"check"}),  # not drain, resume, remove
}
_DEFAULT_ACTION = {MessageType.ASKS: "read"}
_ROLE_MESSAGES = {WORKER_ROLE: WORKER_MESSAGES, DEVICE_ROLE: DEVICE_MESSAGES,
                  LAN_DEVICE_ROLE: LAN_DEVICE_MESSAGES}
# What a lan device reads of a node's settings: the node's name only, no change.
_SETTINGS_READ = frozenset({"worker", "dev_machine"})
_REFUSED_CODES = {WORKER_ROLE: "worker.key_refused", LAN_DEVICE_ROLE: "device.key_refused"}
# A worker's messages about one job: the job (or runner slot) must be its own.
_ABOUT_A_JOB = frozenset({
    MessageType.HEARTBEAT, MessageType.JOB_UPDATE, MessageType.LOG_CHUNK, MessageType.STEPS,
    MessageType.RESULT, MessageType.TAKEN, MessageType.ACQUIRE, MessageType.RELEASE,
})


@dataclass(frozen=True)
class Principal:
    role: str
    name: str | None = None

    def __str__(self) -> str:
        return self.role if self.name is None else f"{self.role} {self.name}"


OWNER = Principal(OWNER_ROLE)


def worker(name: str) -> Principal:
    return Principal(WORKER_ROLE, name)


def lan_device(name: str) -> Principal:
    return Principal(LAN_DEVICE_ROLE, name)


def refused(principal: Principal, what: str) -> BadRequest:
    code = _REFUSED_CODES.get(principal.role, "request.invalid")
    fix = ("for the owner: this takes the owner's own ssh login, which mulebox's owner commands "
           "(`mulebox machine drain|resume|remove|config`, `mulebox storage approve`) use by "
           "themselves") if principal.role == LAN_DEVICE_ROLE else None
    return BadRequest(f"{principal} may not {what}", error_code=code, fix=fix)


def check(store: Store, principal: Principal, msg: Message) -> None:
    """Raise unless `principal` may send `msg`, as it is."""
    if principal.role == OWNER_ROLE:
        return
    allowed = _ROLE_MESSAGES.get(principal.role, frozenset())
    if msg.type not in allowed:
        raise refused(principal, f"send {msg.type}")
    actions = _ACTIONS.get((principal.role, msg.type))
    if actions is not None:
        action = msg.body.get("action", _DEFAULT_ACTION.get(msg.type))
        if action not in actions:
            raise refused(principal, f"send {msg.type} with action {action!r}")
    if principal.role == WORKER_ROLE:
        _as_itself(store, principal, msg)
    elif principal.role == LAN_DEVICE_ROLE:
        _as_a_device(principal, msg)


def _as_a_device(principal: Principal, msg: Message) -> None:
    if msg.type is MessageType.HEARTBEAT and msg.body.get("lease") != "client":
        raise refused(principal, "send a worker's heartbeat")
    if msg.type is MessageType.NODE_SETTINGS and not set(msg.body) <= _SETTINGS_READ:
        raise refused(principal, "change a node's settings")


def stamp(principal: Principal, msg: Message) -> Message:
    """`msg` with the caller's name where it names its dev machine: a lan device is the name on
    its key line, never what its message says."""
    if principal.role != LAN_DEVICE_ROLE:
        return msg
    body = dict(msg.body)
    if msg.type in (MessageType.SUBMIT, MessageType.HOLD) and "client" in body:
        body["client"] = principal.name
    said = body.get("dev_machine")
    if isinstance(said, dict):
        body["dev_machine"] = {**said, "client": principal.name}
    return replace(msg, body=body)


def _as_itself(store: Store, principal: Principal, msg: Message) -> None:
    said = msg.body.get("worker")
    if said is not None and said != principal.name:
        raise refused(principal, f"speak for worker {said!r}")
    if msg.type in _ABOUT_A_JOB or msg.type is MessageType.UPGRADE:
        check_job(store, principal, msg.body.get("job_id"))
    elif msg.type is MessageType.ORDER_DONE:
        with store.read() as conn:
            row = conn.execute("SELECT worker FROM project_orders WHERE order_id = ?",
                               (msg.body.get("order_id"),)).fetchone()
        if row is not None and row["worker"] != principal.name:
            raise refused(principal, "answer another node's order")


def holder(job: dict[str, Any]) -> str | None:
    """The worker a job is with: the one running it, else the one it is pinned to."""
    return job.get("worker") or job.get("pinned_worker")


def check_job(store: Store, principal: Principal, job_id: Any) -> None:
    """Raise unless a worker `principal` holds the job, or a lan device sent it (the owner holds
    every job)."""
    if principal.role == OWNER_ROLE:
        return
    if not isinstance(job_id, str):
        return  # the handler refuses a missing or odd id itself
    with store.read() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    if job is None:
        return
    if principal.role == LAN_DEVICE_ROLE:
        if job["client"] != principal.name:
            raise refused(principal, f"act on job {job_id}, which another dev machine sent")
    elif principal.role != WORKER_ROLE or holder(dict(job)) != principal.name:
        raise refused(principal, f"act on job {job_id}, which it does not hold")

