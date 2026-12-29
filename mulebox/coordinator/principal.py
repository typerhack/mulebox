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
  asking for space; steering and cancelling only the jobs it sent, steer_rules.py), never the owner's (node settings, draining or removing a node, answering
  an ask, upgrades) or a worker's. Its jobs carry its name as their `client`, whatever the
  message says (`stamp`), and only its own jobs' files go up or come back through it.
- `device`: a dev machine away from home, through the gateway and the remote entry (M27.6,
  remote_entry.py), which names it from its certificate, with the projects the gateway's table
  gives it. Only job operations of its projects, and reads filtered to them
  (remote_views.py); a job's files go up only for a job it sent, and its jobs waiting in line
  are counted against the gateway's limit. Its jobs run isolated and walled off from the home
  network, and an Apple or compose job is refused (away_jobs.py). The gateway checks the same list first
  (crates/mulebox-gateway, allow.rs).
- `far-worker`: a node of the owner's in another place, through the gateway and the remote entry
  (M27.11), named from its certificate, with the projects the owner lets it run. A worker's
  messages about jobs, as itself, on jobs it claimed: none of the GitHub runners', no upgrade, and
  no word on whether files passed. A claim gives it only jobs of its projects (queue.py), and its
  name is never a home node's (far_nodes.py).

Every list denies what it does not name. design.md, A key of mulebox's own, has the table.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Any

from mulebox.common import away_allow
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import away_jobs, far_nodes
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.store import Store
from mulebox.coordinator.worker_keys import WORKER_MESSAGES

OWNER_ROLE, WORKER_ROLE, DEVICE_ROLE = "owner", "worker", "device"
LAN_DEVICE_ROLE = "lan-device"
FAR_WORKER_ROLE = "far-worker"

DEVICE_MESSAGES = frozenset({
    MessageType.SUBMIT, MessageType.STATUS, MessageType.WATCH, MessageType.LOGS,
    MessageType.CANCEL, MessageType.JOB_OK, MessageType.TAKE, MessageType.GROUP,
    MessageType.HEARTBEAT, MessageType.QUEUE, MessageType.HISTORY, MessageType.PROJECTS,
    MessageType.MACHINES, MessageType.ASKS, MessageType.UPGRADE,
    MessageType.QUEUE_WATCH,  # a desktop's icon (queue_watch.py)
    MessageType.BOARD,  # its own dashboard page (board_api.py)
    MessageType.PERMISSION,  # its questions to the owner (permission_api.py)
})
# What the gateway answers a device itself (allow.rs, GATEWAY_MESSAGES; design.md, M36): remote access
# read and changed from away. No role may send them here: one that comes was passed on by mistake.
GATEWAY_MESSAGES = frozenset({MessageType.REMOTE_READ, MessageType.REMOTE_CHANGE, MessageType.RELAYS})
# The gateway says so in its header where it answers them (remote_page.rs, FEATURE).
REMOTE_PAGE = "remote-page-v1"
ASKS = "asks-v1"  # ... and where it passes on a device's questions (permission.rs, FEATURE)
# Reads a device from away gets once they are filtered to its projects; until then the LAN's only.
_LATER_FOR_DEVICES = frozenset({MessageType.STATS, MessageType.USAGE, MessageType.STORAGE})
# Upgrades are the owner's at home: a lan device key never asks one, though its list starts from
# the device's (design.md, Upgrading the node from away).
# At home the dashboard itself answers, so no key there asks `board`, and nothing is refused that the
# owner would allow for away.
LAN_DEVICE_MESSAGES = (DEVICE_MESSAGES - {MessageType.UPGRADE, MessageType.BOARD, MessageType.PERMISSION}) | _LATER_FOR_DEVICES | frozenset({
    MessageType.REACH, MessageType.JOB_CONTROL, MessageType.HOLD,
    MessageType.QUEUE_RULES, MessageType.PROJECT_PAUSE, MessageType.PROJECT_ORDER,
    MessageType.STORAGE_KEEP, MessageType.MACHINE, MessageType.NODE_SETTINGS, MessageType.PASSED,
    MessageType.GATE, MessageType.JOIN, MessageType.RETIRE, MessageType.MIRRORS, MessageType.LIGHT,
    MessageType.DATA,
    MessageType.PLACEMENT, MessageType.NODE_PICK,
})
# A worker's, less the GitHub runners', upgrades, `passed` and the queue (allow.rs, NODE_MESSAGES).
FAR_WORKER_MESSAGES = frozenset({
    MessageType.CLAIM, MessageType.JOB_UPDATE, MessageType.LOG_CHUNK, MessageType.STEPS,
    MessageType.RESULT, MessageType.HEARTBEAT, MessageType.TAKEN, MessageType.ORDER_DONE,
    MessageType.RETIRE,
})
# Messages a role may send with only some actions; any other action is refused.
_ACTIONS = {
    (DEVICE_ROLE, MessageType.ASKS): frozenset({"read", "ask"}),  # never answer an ask
    (LAN_DEVICE_ROLE, MessageType.ASKS): frozenset({"read", "ask", "password_ask",
                                                    "password_read", "show_count"}),
    (LAN_DEVICE_ROLE, MessageType.MACHINE): frozenset({"check"}),  # not drain, resume, remove
    (LAN_DEVICE_ROLE, MessageType.NODE_PICK): frozenset({"pick", "order"}),  # not answer one
    (LAN_DEVICE_ROLE, MessageType.PLACEMENT): frozenset({  # suggest, not answer
        "get", "set", "reset", "agents", "measure", "suggest"}),
    (WORKER_ROLE, MessageType.RETIRE): frozenset({"current"}),  # its cleanup order (M33.4)
    (WORKER_ROLE, MessageType.MACHINE): frozenset({"drain", "resume"}),  # itself, by `mulebox off` alone
    (FAR_WORKER_ROLE, MessageType.RETIRE): frozenset({"current"}),
    # a device from away asks a release with a code the gateway checked, and follows its own
    (DEVICE_ROLE, MessageType.UPGRADE): frozenset({"release_check", "release", "follow"}),
    (DEVICE_ROLE, MessageType.BOARD): frozenset({"live", "log", "job", "history"}),
    # its own questions; a yes is the gateway's, with the owner's code
    (DEVICE_ROLE, MessageType.PERMISSION): frozenset({"ask", "read", "list", "decline", "wait", "look"}),
}
# An action a person reads of when it is refused, in words.
_ACTION_WORDS = {"show_count": "change whether the icons show how many jobs run; that is changed at home"}
_DEFAULT_ACTION = {MessageType.ASKS: "read", MessageType.PLACEMENT: "get"}
_ROLE_MESSAGES = {WORKER_ROLE: WORKER_MESSAGES, DEVICE_ROLE: DEVICE_MESSAGES,
                  LAN_DEVICE_ROLE: LAN_DEVICE_MESSAGES, FAR_WORKER_ROLE: FAR_WORKER_MESSAGES}
# What a lan device reads of a node's settings: the node's name only, no change.
_SETTINGS_READ = frozenset({"worker", "dev_machine"})
_REFUSED_CODES = {WORKER_ROLE: "worker.key_refused", LAN_DEVICE_ROLE: "device.key_refused",
                  DEVICE_ROLE: "remote.not_allowed", FAR_WORKER_ROLE: "remote.not_allowed"}
# Jobs a device's message is about, by the body's `job_id`.
_DEVICE_JOB_MESSAGES = frozenset({
    MessageType.STATUS, MessageType.WATCH, MessageType.LOGS, MessageType.CANCEL,
    MessageType.JOB_OK, MessageType.TAKE, MessageType.HEARTBEAT,
    MessageType.BOARD,  # with `job` and `log`; the others name none
})
_WAITING = ("uploading", "queued")
# A worker's messages about one job: the job (or runner slot) must be its own.
_ABOUT_A_JOB = frozenset({
    MessageType.HEARTBEAT, MessageType.JOB_UPDATE, MessageType.LOG_CHUNK, MessageType.STEPS,
    MessageType.RESULT, MessageType.TAKEN, MessageType.ACQUIRE, MessageType.RELEASE,
})


@dataclass(frozen=True)
class Principal:
    role: str
    name: str | None = None
    projects: frozenset[str] | None = None  # a device from away, a far node: its projects
    max_queued: int | None = None  # ... and how many of its jobs may wait in line
    compose: frozenset[str] = frozenset()  # ... and whose compose jobs it may send (M27.8)
    key: str | None = None  # a device's key or certificate fingerprint, where it is known
    remote_page: bool = False  # a device whose gateway changes its permissions from away too (M36)
    asks: bool = False  # ... and passes on its questions to the owner (M36.5)

    def __str__(self) -> str:
        return self.role if self.name is None else f"{self.role} {self.name}"


OWNER = Principal(OWNER_ROLE)
# The dashboard, which runs `mulebox rpc --from-dashboard` on the node: the owner, named so what
# it does is recorded as the dashboard's (steer_log.py). A key's gate cannot say it.
DASHBOARD = Principal(OWNER_ROLE, "dashboard")


def worker(name: str) -> Principal:
    return Principal(WORKER_ROLE, name)


def lan_device(name: str, key: str | None = None) -> Principal:
    return Principal(LAN_DEVICE_ROLE, name, key=key)


def device(name: str, projects: frozenset[str], max_queued: int,
           compose: frozenset[str] = frozenset(), key: str | None = None,
           remote_page: bool = False, asks: bool = False) -> Principal:
    return Principal(DEVICE_ROLE, name, projects, max_queued, compose, key, remote_page, asks)


def far_worker(name: str, projects: frozenset[str], key: str | None = None) -> Principal:
    return Principal(FAR_WORKER_ROLE, name, projects, key=key)


# Said in replies by a coordinator that holds dev machine keys to the owner's rules (M16.13).
STEER_FEATURE = "steer-rules"


def dev_key(caller: Principal) -> bool:
    """Whether `caller` is a dev machine's key, at home or away: what an agent uses all day, held
    to the owner's rules on steering (steer_rules.py) and the order rules (line_rules.py)."""
    return caller.role in (LAN_DEVICE_ROLE, DEVICE_ROLE)


def identity(caller: Principal) -> str | None:
    """A dev machine's key as one name: its key's (or, from away, its certificate's) fingerprint,
    so a new key given an old name is another, and a key given a new name is the same; the
    device's name is for display only (`origin`). None when not a key or its fingerprint is not
    known."""
    if not dev_key(caller) or not caller.key:
        return None
    return f"key {caller.key}"


def origin(caller: Principal) -> str:
    """Where a request came from, for the records: `dashboard`, `owner` (the owner's ssh login
    or the node itself), `device <name>`, or the role and name."""
    if caller == DASHBOARD:
        return "dashboard"
    if caller.role == OWNER_ROLE:
        return "owner"
    if dev_key(caller):
        return f"device {caller.name}"
    return str(caller)


def code_asker(caller: Principal) -> str:
    """Whose wrong 2FA codes the gateway counts these as (code_check.py): the key, so one key's
    guesses lock out only its own."""
    return identity(caller) or str(caller)


def refused(principal: Principal, what: str, code: str | None = None) -> BadRequest:
    code = code or _REFUSED_CODES.get(principal.role, "request.invalid")
    fix = ("for the owner: this takes the owner's own ssh login, which mulebox's owner commands "
           "(`mulebox machine drain|resume|remove|config`, `mulebox storage approve`) use by "
           "themselves") if principal.role == LAN_DEVICE_ROLE else None
    return BadRequest(f"{principal} may not {what}", error_code=code, fix=fix)


def check(store: Store, principal: Principal, msg: Message, at_node: str | None = None,
          now: float | None = None) -> None:
    """Raise unless `principal` may send `msg`, as it is. `at_node`: the dashboard's address on the
    node, for a refusal that says where the owner allows it."""
    if principal.role == OWNER_ROLE:
        return
    allowed = _ROLE_MESSAGES.get(principal.role, frozenset())
    if msg.type not in allowed:
        raise refused(principal, f"send {msg.type}")
    actions = _ACTIONS.get((principal.role, msg.type))
    if actions is not None:
        action = msg.body.get("action", _DEFAULT_ACTION.get(msg.type))
        if action not in actions:
            raise refused(principal, _ACTION_WORDS.get(str(action))
                          or f"send {msg.type} with action {action!r}")
    if principal.role in (WORKER_ROLE, FAR_WORKER_ROLE):
        _as_itself(store, principal, msg)
    elif principal.role == LAN_DEVICE_ROLE:
        _as_a_device(principal, msg)
    elif principal.role == DEVICE_ROLE:
        _as_a_device(principal, msg)
        _from_away(store, principal, msg, at_node, time.time() if now is None else now)


def _from_away(store: Store, principal: Principal, msg: Message, at_node: str | None,
               now: float) -> None:
    """A device from away: only its projects, and no more of its jobs in line than its limit."""
    projects = principal.projects or frozenset()
    body = msg.body
    if msg.type is MessageType.SUBMIT:
        name = principal.name or "<device>"
        if body.get("project") not in projects:
            fix, ask = away_allow.use(str(body.get("project")), name, at_node)
            raise BadRequest(f"{principal} may not send jobs of project {body.get('project')!r}",
                             error_code="remote.project_not_allowed", fix=fix, ask=ask)
        if (cannot := away_jobs.refusal(body, body.get("project") in principal.compose, name,
                                        at_node, principal.remote_page)) is not None:
            from mulebox.coordinator import permission_api  # which imports this module

            raise permission_api.with_question(store, principal, cannot, body, at_node, now)
        with store.read() as conn:
            waiting = conn.execute("SELECT COUNT(*) FROM jobs WHERE client = ? AND state IN "
                                   "(?, ?)", (principal.name, *_WAITING)).fetchone()[0]
        if principal.max_queued is not None and waiting >= principal.max_queued:
            raise refused(principal, f"have more than {principal.max_queued} jobs waiting",
                          "remote.limit")
    elif msg.type in _DEVICE_JOB_MESSAGES:
        check_job(store, principal, body.get("job_id"))
    elif msg.type is MessageType.UPGRADE and body.get("action") == "follow":
        with store.read() as conn:
            row = conn.execute("SELECT fingerprint FROM jobs WHERE job_id = ? AND kind = "
                               "'upgrade'", (body.get("job_id"),)).fetchone()
        if row is not None and (not principal.key or row["fingerprint"] != principal.key):
            raise refused(principal, "follow an upgrade another key asked for")
    elif msg.type is MessageType.QUEUE and body.get("news_for") not in (None, *projects):
        raise refused(principal, f"read the news of project {body.get('news_for')!r}",
                      "remote.project_not_allowed")


def _as_a_device(principal: Principal, msg: Message) -> None:
    if msg.type is MessageType.HEARTBEAT and msg.body.get("lease") != "client":
        raise refused(principal, "send a worker's heartbeat")
    if msg.type is MessageType.NODE_SETTINGS and not set(msg.body) <= _SETTINGS_READ:
        raise refused(principal, "change a node's settings")


def stamp(principal: Principal, msg: Message) -> Message:
    """`msg` with the caller's name where it names its dev machine: a lan device is the name on
    its key line, a device from away the name its certificate has, never what its message says."""
    if principal.role in (WORKER_ROLE, FAR_WORKER_ROLE):  # a node is no dev machine, nor speaks for one
        return replace(msg, body={k: v for k, v in msg.body.items() if k != "dev_machine"})
    if principal.role not in (LAN_DEVICE_ROLE, DEVICE_ROLE):
        return msg
    body = dict(msg.body)
    if msg.type in (MessageType.SUBMIT, MessageType.HOLD) and (
            "client" in body or principal.role == DEVICE_ROLE):
        body["client"] = principal.name
    if msg.type is MessageType.SUBMIT and principal.role == DEVICE_ROLE:
        body = away_jobs.shaped(body)  # isolated and walled, no rerun (away_jobs.py)
    if msg.type is MessageType.UPGRADE and principal.role == DEVICE_ROLE:
        body.pop("first", None)  # first in line, as every upgrade is by default
        if body.get("action") == "release":  # whose it is, for `follow` (M27.20)
            body.update(client=principal.name, key=principal.key or "")
        else:
            body.pop("key", None)
    said = body.get("dev_machine")
    if isinstance(said, dict):
        body["dev_machine"] = {**said, "client": principal.name}
    return replace(msg, body=body)


def _as_itself(store: Store, principal: Principal, msg: Message) -> None:
    said = msg.body.get("worker")
    if said is not None and said != principal.name:
        raise refused(principal, f"speak for worker {said!r}")
    if principal.role == FAR_WORKER_ROLE:
        with store.read() as conn:
            far_nodes.refuse_home_name(conn, principal.name or "")
        if msg.type is MessageType.HEARTBEAT and msg.body.get("lease") != "worker":
            raise refused(principal, "send a dev machine's heartbeat")
    elif msg.type is MessageType.CLAIM:
        with store.read() as conn:
            if far_nodes.is_far(conn, principal.name or ""):
                raise BadRequest(f"a node in another place is called {principal.name} already",
                                 error_code="remote.node_name")
    if msg.type is MessageType.MACHINE and msg.body.get("off") is not True:
        raise refused(principal, "pause or resume a node")  # only what its own `mulebox off` does
    if msg.type is MessageType.UPGRADE and msg.body.get("action") == "release":
        raise refused(principal, "ask for an upgrade to a release")  # the owner's (M27.20)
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


def check_job(store: Store, principal: Principal, job_id: Any, *, sending: bool = False,
              fetching: bool = False, snapshot: bool = False) -> None:
    """Raise unless a worker `principal` holds the job, or a lan device sent it, or it is of a
    device's projects (and, `sending` its files or `fetching` the files it kept, the device sent
    it: a device stolen cannot read what jobs of the owner's other devices kept). The owner
    holds every job."""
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
    elif principal.role == DEVICE_ROLE:
        if job["project"] not in (principal.projects or ()):
            raise refused(principal, f"act on job {job_id}: its project is not on this device's list",
                          "remote.project_not_allowed")
        if (sending or fetching) and job["client"] != principal.name:
            what = "send the files of" if sending else "fetch the files kept by"
            raise refused(principal, f"{what} job {job_id}, which another dev machine sent")
    elif principal.role == FAR_WORKER_ROLE:
        # Only a job it claimed: one pinned to it and still in line may be of a project it is
        # not allowed. And never a home node's job, were it paired under that node's name.
        with store.read() as conn:
            far_nodes.refuse_home_name(conn, principal.name or "")
        if job["worker"] != principal.name:
            raise refused(principal, f"act on job {job_id}, which it did not claim")
        if snapshot and job["project"] not in (principal.projects or ()):  # taken off since
            raise refused(principal, f"have the files of project {job['project']!r}",
                          "remote.project_not_allowed")
    elif snapshot and principal.role == WORKER_ROLE and _downloads(store, principal, job_id):
        return  # it downloads for the job while it waits (ahead.py)
    elif principal.role != WORKER_ROLE or holder(dict(job)) != principal.name:
        raise refused(principal, f"act on job {job_id}, which it does not hold")


def _downloads(store: Store, principal: Principal, job_id: str) -> bool:
    from mulebox.coordinator import ahead  # ahead -> line -> context -> principal

    job = store.get_job(job_id)
    with store.read() as conn:
        return job is not None and ahead.fetching(conn, principal.name or "", job, time.time())
