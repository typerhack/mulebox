"""Wire protocol between client, coordinator and worker, and the job state machine.

Every message is one JSON object on one line (UTF-8, sorted keys, trailing newline):

    {"body": {...}, "request_id": "req-...", "type": "submit", "v": 1}

Envelope fields are exactly `v`, `type`, `request_id` and `body`. `request_id` is an
opaque non-empty string chosen by the sender; replies carry the same id. Body fields
listed in REQUIRED_FIELDS must be present; any other body field is optional and passed
through untouched. A peer speaking a different `v` is rejected with an upgrade hint.

See docs/interfaces.md (protocol.py) and docs/design.md (Job lifecycle, Connections).
"""

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from mulebox.common import upgrade
from mulebox.common.errors import MuleboxError

PROTOCOL_VERSION = 1
MAX_LINE_BYTES = 1 << 20  # 1 MiB per message line, newline included; readers enforce it


class ProtocolError(MuleboxError):
    """A message or state change that breaks the protocol."""

    error_code = "node.protocol"


class JobState(StrEnum):
    UPLOADING = "uploading"
    QUEUED = "queued"
    STARTING = "starting"
    RUNNING = "running"
    CLEANING = "cleaning"
    FINISHED = "finished"


class Outcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    INTERRUPTED = "interrupted"


def _build_transitions() -> dict[JobState, frozenset[JobState]]:
    forward = {
        JobState.UPLOADING: JobState.QUEUED,
        JobState.QUEUED: JobState.STARTING,
        JobState.STARTING: JobState.RUNNING,
        JobState.RUNNING: JobState.CLEANING,
        JobState.CLEANING: JobState.FINISHED,
    }
    table = {}
    for state, nxt in forward.items():
        # Cancel and failure paths: any non-finished state may jump to cleaning or
        # finished. No state transitions to itself.
        table[state] = frozenset({nxt, JobState.CLEANING, JobState.FINISHED} - {state})
    table[JobState.FINISHED] = frozenset()
    return table


ALLOWED_TRANSITIONS: dict[JobState, frozenset[JobState]] = _build_transitions()


def check_transition(old: JobState, new: JobState) -> None:
    """Raise ProtocolError unless a job may move from `old` to `new`."""
    for name, value in (("old", old), ("new", new)):
        if not isinstance(value, JobState):
            raise ProtocolError(f"{name} state must be a JobState, got {value!r}")
    if new not in ALLOWED_TRANSITIONS[old]:
        if old is JobState.FINISHED:
            raise ProtocolError(f"job is finished; cannot move to {new}")
        allowed = ", ".join(sorted(ALLOWED_TRANSITIONS[old]))
        raise ProtocolError(f"invalid job state transition {old} -> {new} (allowed: {allowed})")


class MessageType(StrEnum):
    SUBMIT = "submit"
    SUBMIT_OK = "submit_ok"
    UPLOAD_DONE = "upload_done"
    STATUS = "status"
    STATUS_OK = "status_ok"
    UPLOAD_PLAN_OK = "upload_plan_ok"
    CANCEL = "cancel"
    JOB_OK = "job_ok"
    HEARTBEAT = "heartbeat"
    CLAIM = "claim"
    CLAIM_OK = "claim_ok"
    CLAIM_NONE = "claim_none"
    AHEAD = "ahead"
    AHEAD_OK = "ahead_ok"
    JOB_UPDATE = "job_update"
    LOG_CHUNK = "log_chunk"
    RESULT = "result"
    STEPS = "steps"
    ERROR = "error"
    QUEUE = "queue"
    QUEUE_OK = "queue_ok"
    QUEUE_WATCH = "queue_watch"
    BOARD = "board"
    BOARD_OK = "board_ok"
    PERMISSION = "permission"
    PERMISSION_OK = "permission_ok"
    REMOTE_READ = "remote_read"  # these six: the gateway's own, never the coordinator's (M36)
    REMOTE_READ_OK = "remote_read_ok"
    REMOTE_CHANGE = "remote_change"
    REMOTE_CHANGE_OK = "remote_change_ok"
    RELAYS = "relays"  # which relays this machine uses, a token for each it has none for (M36.4)
    RELAYS_OK = "relays_ok"
    PROJECTS = "projects"
    PROJECTS_OK = "projects_ok"
    MACHINES = "machines"
    MACHINES_OK = "machines_ok"
    REACH = "reach"
    REACH_OK = "reach_ok"
    LOGS = "logs"
    WATCH = "watch"
    RESERVE = "reserve"
    ACQUIRE = "acquire"
    RELEASE = "release"
    RUNNER_JOBS = "runner_jobs"
    DRAIN = "drain"
    DRAIN_OK = "drain_ok"
    MACHINE = "machine"
    MACHINE_OK = "machine_ok"
    TAKEN = "taken"
    TAKE = "take"
    TAKE_OK = "take_ok"
    JOB_CONTROL = "job_control"
    UPGRADE = "upgrade"
    HOLD = "hold"
    PROJECT_PAUSE = "project_pause"
    PROJECT_PAUSE_OK = "project_pause_ok"
    QUEUE_RULES = "queue_rules"
    QUEUE_RULES_OK = "queue_rules_ok"
    STATS = "stats"
    HISTORY = "history"
    HISTORY_OK = "history_ok"
    GROUP = "group"
    GROUP_OK = "group_ok"
    STATS_OK = "stats_ok"
    USAGE = "usage"
    USAGE_OK = "usage_ok"
    NODE_SETTINGS = "node_settings"
    NODE_SETTINGS_OK = "node_settings_ok"
    PROJECT_ORDER = "project_order"
    PROJECT_ORDER_OK = "project_order_ok"
    ORDER_DONE = "order_done"
    ORDER_DONE_OK = "order_done_ok"
    STORAGE = "storage"
    STORAGE_OK = "storage_ok"
    STORAGE_KEEP = "storage_keep"
    STORAGE_KEEP_OK = "storage_keep_ok"
    ASKS = "asks"
    ASKS_OK = "asks_ok"
    PASSED = "passed"
    PASSED_OK = "passed_ok"
    GATE = "gate"
    GATE_OK = "gate_ok"
    JOIN = "join"
    JOIN_OK = "join_ok"
    GH_QUEUE = "gh_queue"
    GH_QUEUE_OK = "gh_queue_ok"
    RETIRE = "retire"
    RETIRE_OK = "retire_ok"
    MIRRORS = "mirrors"
    MIRRORS_OK = "mirrors_ok"
    LIGHT = "light"
    LIGHT_OK = "light_ok"
    DATA = "data"
    DATA_OK = "data_ok"
    PLACEMENT = "placement"
    PLACEMENT_OK = "placement_ok"
    NODE_PICK = "node_pick"
    NODE_PICK_OK = "node_pick_ok"
    UPGRADE_OK = "upgrade_ok"  # `upgrade` action `release_check`: whether one may be asked (M27.20)


REQUIRED_FIELDS: dict[MessageType, frozenset[str]] = {
    # client -> coordinator: create (or, by idempotency_key, find) a job.
    MessageType.SUBMIT: frozenset(
        {"project", "job", "argv", "idempotency_key", "fingerprint", "base_commit", "client"}
    ),
    # coordinator -> client: the job exists; state is `uploading` (or later on a repeat).
    MessageType.SUBMIT_OK: frozenset({"job_id", "state"}),
    # client -> coordinator: snapshot upload complete; the job may be queued.
    MessageType.UPLOAD_DONE: frozenset({"job_id", "fingerprint"}),
    MessageType.STATUS: frozenset({"job_id"}),
    # client -> coordinator: did exactly these files pass the full job? (coordinator/passed.py)
    MessageType.PASSED: frozenset({"project", "job", "argv", "tree"}),
    MessageType.PASSED_OK: frozenset({"passed", "why"}),
    # client -> coordinator: read or switch smart or standard CI (coordinator/gate_mode.py).
    MessageType.GATE: frozenset(),
    MessageType.JOIN: frozenset(),
    MessageType.JOIN_OK: frozenset({"jobs", "days"}),
    MessageType.GATE_OK: frozenset({"mode", "from"}),
    # client -> coordinator: retire a project, bring it back, list them (coordinator/retire_api.py).
    MessageType.RETIRE: frozenset(),
    MessageType.RETIRE_OK: frozenset({"features"}),
    # client -> coordinator: read or change where images are pulled from (image_sources.py).
    MessageType.MIRRORS: frozenset(),
    MessageType.MIRRORS_OK: frozenset({"node"}),
    MessageType.LIGHT: frozenset(),
    MessageType.LIGHT_OK: frozenset({"nodes", "jobs"}),
    MessageType.DATA: frozenset({"action", "project", "name"}),
    MessageType.DATA_OK: frozenset({"off"}),
    # client -> coordinator: read or change the order of nodes (coordinator/placement_api.py).
    MessageType.PLACEMENT: frozenset(),
    MessageType.PLACEMENT_OK: frozenset({"systems"}),
    # client -> coordinator: the node of one waiting job (coordinator/node_pick.py).
    MessageType.NODE_PICK: frozenset({"job_id", "action"}),
    MessageType.NODE_PICK_OK: frozenset({"job_id"}),
    MessageType.UPGRADE_OK: frozenset({"can"}),
    # worker -> coordinator: the GitHub jobs queued for its runners (coordinator/gh_waiting.py).
    MessageType.GH_QUEUE: frozenset({"worker", "jobs"}),
    MessageType.GH_QUEUE_OK: frozenset({"features"}),
    # client -> coordinator: the agent says a long job is fine (attendance.py).
    MessageType.JOB_OK: frozenset({"job_id"}),
    # client -> coordinator: can the machine connect to these registries? (`mulebox doctor`)
    MessageType.REACH: frozenset({"hosts"}),
    MessageType.REACH_OK: frozenset({"hosts"}),
    # `outcome` is added once the state is `finished`.
    MessageType.STATUS_OK: frozenset({"job_id", "state"}),
    MessageType.UPLOAD_PLAN_OK: frozenset({"need"}),
    MessageType.CANCEL: frozenset({"job_id"}),
    # client or worker -> coordinator: renew a lease (`lease` names which one).
    MessageType.HEARTBEAT: frozenset({"job_id", "lease"}),
    # worker -> coordinator: ask for the oldest job this worker can run.
    MessageType.CLAIM: frozenset({"worker", "capabilities", "free_slots"}),
    MessageType.CLAIM_OK: frozenset(
        {"job_id", "attempt_id", "project", "argv", "fingerprint", "base_commit", "timeout_min"}
    ),
    MessageType.CLAIM_NONE: frozenset(),
    # worker -> coordinator: how its downloads for waiting jobs go (`going`, `done`), and which jobs
    # it downloads for next (coordinator/ahead_api.py); only after a claim's reply said `ahead`.
    MessageType.AHEAD: frozenset({"worker"}),
    MessageType.AHEAD_OK: frozenset({"jobs", "stop"}),
    # worker -> coordinator: what a project order (coordinator/project_orders.py) printed.
    MessageType.ORDER_DONE: frozenset({"order_id"}),
    # worker -> coordinator: the job moved to a new state.
    MessageType.JOB_UPDATE: frozenset({"job_id", "state"}),
    MessageType.LOG_CHUNK: frozenset({"job_id", "offset", "data"}),
    MessageType.RESULT: frozenset({"job_id", "outcome", "exit_code", "duration_s"}),
    # worker -> coordinator: rows of the job's stages (docs/interfaces-m4.md, Job steps).
    MessageType.STEPS: frozenset({"job_id", "steps"}),
    # any side: a request failed. `code` is a short machine-readable word.
    MessageType.ERROR: frozenset({"code", "message"}),
    # client -> coordinator: list running, waiting and recent jobs.
    MessageType.QUEUE: frozenset(),
    MessageType.QUEUE_OK: frozenset({"jobs"}),
    # client -> coordinator: a queue_ok for a desktop's bar, and one more each time it changes
    # (coordinator/queue_watch.py); sent only once a `queue` reply's `features` named queue-watch.
    MessageType.QUEUE_WATCH: frozenset(),
    # a dev machine away -> coordinator: what its own dashboard page shows, `action` live, log, job or
    # history (coordinator/board_api.py).
    MessageType.BOARD: frozenset({"action"}),
    MessageType.BOARD_OK: frozenset({"action"}),
    # its questions to the owner, `action` ask, read, list, wait, decline or look (permission_api.py)
    MessageType.PERMISSION: frozenset({"action"}),
    MessageType.PERMISSION_OK: frozenset(),
    MessageType.REMOTE_READ: frozenset(),
    MessageType.REMOTE_READ_OK: frozenset({"features", "device", "may"}),
    MessageType.REMOTE_CHANGE: frozenset({"change"}),
    MessageType.REMOTE_CHANGE_OK: frozenset({"change", "changed", "ends"}),
    MessageType.RELAYS: frozenset({"have"}),
    MessageType.RELAYS_OK: frozenset({"features", "relays"}),
    MessageType.PROJECTS: frozenset(),
    MessageType.PROJECTS_OK: frozenset({"projects"}),
    # client -> coordinator: what the machines offer, for `mulebox doctor`.
    MessageType.MACHINES: frozenset(),
    # client -> coordinator: `seconds` of no new jobs (0 ends it); the reply lists `running`.
    MessageType.DRAIN: frozenset({"seconds"}),
    MessageType.DRAIN_OK: frozenset({"running"}),
    MessageType.MACHINES_OK: frozenset({"version", "workers"}),
    # client -> coordinator: `action` drain, resume or remove one worker (machine_api.py).
    MessageType.MACHINE: frozenset({"worker", "action"}),
    MessageType.MACHINE_OK: frozenset({"worker", "action", "running"}),
    # worker -> coordinator: bytes of a file `mulebox run --take` asked for (coordinator/taken.py).
    MessageType.TAKEN: frozenset({"job_id", "index", "offset", "data"}),
    # client -> coordinator: bytes of that file from `offset`; replied with take_ok.
    MessageType.TAKE: frozenset({"job_id", "index", "offset"}),
    MessageType.TAKE_OK: frozenset({"data", "size", "eof"}),
    # client -> coordinator: `action` pause, resume, first, boost or normal on one job
    # (coordinator/job_control.py); replied with status_ok.
    MessageType.JOB_CONTROL: frozenset({"job_id", "action"}),
    # machine -> coordinator: `action` queue (worker, version), turn or done (job_id) of an
    # upgrade waiting in line (coordinator/upgrades.py); replied with status_ok.
    MessageType.UPGRADE: frozenset({"action"}),
    # client -> coordinator: `action` make (node, slots, for_s, next), turn or release (job_id)
    # of a hold on a node (coordinator/node_hold.py); replied with status_ok.
    MessageType.HOLD: frozenset({"action"}),
    # client -> coordinator: pause, resume (projects, minutes) or list (project_pause.py).
    MessageType.PROJECT_PAUSE: frozenset({"action"}),
    MessageType.PROJECT_PAUSE_OK: frozenset({"paused"}),
    # client -> coordinator: `project reset|clean` on every node, or `group` to read its answers.
    MessageType.PROJECT_ORDER: frozenset(),
    MessageType.PROJECT_ORDER_OK: frozenset({"group"}),
    MessageType.ORDER_DONE_OK: frozenset(),
    # client -> coordinator: what mulebox holds on each node, and keep marks (storage.py).
    MessageType.STORAGE: frozenset(),
    MessageType.STORAGE_OK: frozenset({"nodes", "keeps"}),
    MessageType.STORAGE_KEEP: frozenset({"project"}),
    MessageType.STORAGE_KEEP_OK: frozenset({"keeps"}),
    # client -> coordinator: agents asking for more space, the answer, the settings history and
    # the Agents option (coordinator/asks_api.py).
    MessageType.ASKS: frozenset(),
    MessageType.ASKS_OK: frozenset({"asks", "changes", "agents"}),
    # client -> coordinator: `action` get, set (`rules`, a partial change) or reset of the
    # order rules (coordinator/line_rules.py).
    MessageType.QUEUE_RULES: frozenset(),
    MessageType.QUEUE_RULES_OK: frozenset({"rules"}),
    # client -> coordinator: job minutes in a range (coordinator/stats.py).
    MessageType.STATS: frozenset(),
    MessageType.STATS_OK: frozenset({"total", "by", "days"}),
    # client -> coordinator: finished jobs, filtered, newest first (coordinator/history_api.py).
    MessageType.HISTORY: frozenset(),
    MessageType.HISTORY_OK: frozenset({"jobs"}),
    # client -> coordinator: a sharded job's shards, in the file's order (coordinator/groups.py).
    MessageType.GROUP: frozenset({"group"}),
    MessageType.GROUP_OK: frozenset({"group", "jobs"}),
    # client -> coordinator: what jobs really used, or one run (coordinator/usage_report.py).
    MessageType.USAGE: frozenset(),
    MessageType.USAGE_OK: frozenset({"machines"}),
    # client -> coordinator: read a node's settings, or ask for `slots` and `priority` (or
    # `cancel` a waiting change); replied with node_settings_ok (coordinator/node_settings.py).
    MessageType.NODE_SETTINGS: frozenset({"worker"}),
    MessageType.NODE_SETTINGS_OK: frozenset({"worker", "current", "pending", "suggested"}),
    # client -> coordinator: log bytes from `offset`; replied with one log_chunk.
    MessageType.LOGS: frozenset({"job_id", "offset"}),
    # client -> coordinator: stream log_chunk / status_ok until a final result.
    MessageType.WATCH: frozenset({"job_id", "offset"}),
    # runner hook -> coordinator: reserve a slot on `worker` for one GitHub Actions job;
    # replied with submit_ok (docs/interfaces-m3.md, Wire messages).
    MessageType.RESERVE: frozenset(
        {"worker", "repository", "job", "run_id", "run_attempt", "runner"}
    ),
    # runner hook -> coordinator: take the slot if it is free; replied with status_ok.
    MessageType.ACQUIRE: frozenset({"job_id"}),
    # runner hook or worker -> coordinator: end a reservation with `outcome`.
    MessageType.RELEASE: frozenset({"job_id", "outcome"}),
    # worker -> coordinator: unfinished reservations pinned to `worker`; replied queue_ok.
    MessageType.RUNNER_JOBS: frozenset({"worker"}),
}

# Body fields whose values are checked against an enum wherever they appear.
_ENUM_FIELDS: dict[str, type[StrEnum]] = {"state": JobState, "outcome": Outcome}
_ENVELOPE_FIELDS = frozenset({"v", "type", "request_id", "body"})


@dataclass(frozen=True)
class Message:
    type: MessageType
    request_id: str
    body: dict[str, Any] = field(default_factory=dict)
    v: int = PROTOCOL_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.type, MessageType):
            object.__setattr__(self, "type", _parse_type(self.type))
        _validate(self)


def _parse_type(value: object) -> MessageType:
    if not isinstance(value, str):
        raise ProtocolError(f"message field 'type' must be a string, got {type(value).__name__}")
    try:
        return MessageType(value)
    except ValueError:
        raise ProtocolError(f"unknown message type {value!r}") from None


def _check_version(v: object) -> None:
    if not isinstance(v, int) or isinstance(v, bool):
        raise ProtocolError(f"message field 'v' must be an integer, got {type(v).__name__}")
    if v != PROTOCOL_VERSION:
        side = "this side" if v > PROTOCOL_VERSION else "the other side"
        raise ProtocolError(
            f"protocol version mismatch: received v={v}, this mulebox speaks "
            f"v={PROTOCOL_VERSION}; upgrade mulebox on {side} so both sides match (a dev machine: "
            f"{upgrade.EITHER}; a node: `mulebox setup <host>` from the dev machine)"
        )


def _validate(msg: Message) -> None:
    _check_version(msg.v)
    if not isinstance(msg.request_id, str) or not msg.request_id:
        raise ProtocolError("message field 'request_id' must be a non-empty string")
    if not isinstance(msg.body, dict):
        raise ProtocolError(f"message field 'body' must be an object, got {type(msg.body).__name__}")
    missing = REQUIRED_FIELDS[msg.type] - msg.body.keys()
    if missing:
        names = ", ".join(sorted(missing))
        raise ProtocolError(f"{msg.type} message is missing required body field(s): {names}")
    for name, enum in _ENUM_FIELDS.items():
        if name in msg.body:
            value = msg.body[name]
            if not isinstance(value, str) or value not in enum._value2member_map_:
                allowed = ", ".join(m.value for m in enum)
                raise ProtocolError(
                    f"{msg.type} body field '{name}' must be one of {allowed}; got {value!r}"
                )


def encode(msg: Message) -> bytes:
    """Serialize `msg` as one compact JSON line (sorted keys, UTF-8, trailing newline)."""
    _validate(msg)  # the body dict is mutable; re-check before sending
    envelope = {"v": msg.v, "type": msg.type.value, "request_id": msg.request_id, "body": msg.body}
    try:
        text = json.dumps(
            envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        data = text.encode("utf-8")
    except (TypeError, ValueError) as exc:  # UnicodeEncodeError is a ValueError
        raise ProtocolError(f"cannot encode {msg.type} message: {exc}") from None
    return data + b"\n"


def decode(line: bytes | str) -> Message:
    """Parse and validate one protocol line. Raises ProtocolError on any problem."""
    if isinstance(line, (bytes, bytearray)):
        try:
            line = bytes(line).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ProtocolError(f"message is not valid UTF-8: {exc}") from None
    elif not isinstance(line, str):
        raise ProtocolError(f"message must be bytes or str, got {type(line).__name__}")
    if not line.strip():
        raise ProtocolError("empty message")
    if "\n" in line.rstrip("\r\n"):
        raise ProtocolError("message must be a single line")
    try:
        data = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"message is not valid JSON: {exc}") from None
    except RecursionError:
        raise ProtocolError("message is not valid JSON: nested too deeply") from None
    if not isinstance(data, dict):
        raise ProtocolError(f"message must be a JSON object, got {type(data).__name__}")
    missing = _ENVELOPE_FIELDS - data.keys()
    if missing:
        raise ProtocolError(f"message is missing envelope field(s): {', '.join(sorted(missing))}")
    extra = data.keys() - _ENVELOPE_FIELDS
    if extra:
        raise ProtocolError(f"message has unknown envelope field(s): {', '.join(sorted(extra))}")
    # Version first: a newer peer may send types this side does not know yet.
    _check_version(data["v"])
    return Message(
        type=_parse_type(data["type"]),
        request_id=data["request_id"],
        body=data["body"],
        v=data["v"],
    )
