"""Entry points `mulebox rpc`, `rpc-upload` and `rpc-download` (stdin/stdout).

- `rpc`: reads exactly one request line (cap MAX_LINE_BYTES) and writes one reply line;
  `watch`, `queue_watch` and a live `board` stream instead (watch.py, queue_watch.py, board_watch.py).
- `rpc-upload <job_id> <sha256>`: tar.gz bytes on stdin, one reply line on stdout.
- `rpc-upload-resume <job_id> <sha256> <size> <offset>`: as rpc-upload, resuming after a drop.
- `rpc-upload-plan <job_id>`: a file list on stdin, one reply line saying what to send.
- `rpc-upload-delta <job_id> <sha256> <digest>`: tar.gz of those files on stdin, one reply line.
- `rpc-download <job_id>`: tar.gz bytes on stdout; errors only on stderr.
- `rpc-upload-files <job_id> <sha256>`: a job's kept files (tar.gz) from its worker, one reply line.
- `rpc-download-files <job_id>`: those files on stdout, for `mulebox fetch`; errors only on stderr.

Nothing here ever prints a traceback on stdout: every failure becomes an `error` reply.
Exit codes: 0 when the reply is not an error; 4 (protocol/remote error) when it is, and
the error is repeated on stderr for callers that only see stderr.
"""

import time
from collections.abc import Callable
from typing import Any, BinaryIO, TextIO

from mulebox.common import dashboard_address
from mulebox.common.ids import new_id
from mulebox.common.log import get_logger
from mulebox.common.protocol import Message, MessageType, ProtocolError, decode
from mulebox.coordinator import api, delta, files, permission_api, principal, remote_views, resume, uploads
from mulebox.coordinator.context import error_message, error_reply
from mulebox.coordinator.board_watch import ACTIONS as BOARD_STREAMS
from mulebox.coordinator.board_watch import board_watch
from mulebox.coordinator.errors import BadRequest, CoordinatorError
from mulebox.coordinator.lineio import note_error, read_line, write_message
from mulebox.coordinator.principal import FAR_WORKER_ROLE, OWNER, Principal
from mulebox.coordinator.queue_watch import queue_watch
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store
from mulebox.coordinator.views import status_body
from mulebox.coordinator.watch import POLL_S, watch

_log = get_logger(__name__)
EXIT_OK = 0
EXIT_PROTOCOL = 4


def run_rpc(store: Store, staging: Staging, stdin: BinaryIO, stdout: BinaryIO,
            stderr: TextIO | None = None, *, clock: Callable[[], float] = time.time,
            sleep: Callable[[float], None] = time.sleep, poll_s: float = POLL_S,
            cluster_slots: int = 1, dashboard: dict[str, Any] | None = None,
            caller: Principal = OWNER) -> int:
    """Answer one request from `stdin` on `stdout`; return the exit code. A request `caller`
    may not send, as it is, is refused (principal.py)."""
    request_id = "unknown"
    try:
        line = read_line(stdin)
        if line is None:
            raise BadRequest("no request line on stdin")
        msg = decode(line)
        request_id = msg.request_id
        permission_api.settle(store, caller, clock())
        principal.check(store, caller, msg, dashboard_address.at_node(dashboard), clock())
        msg = principal.stamp(caller, msg)
        if msg.type is MessageType.WATCH:
            return watch(store, staging, msg, stdin, stdout, clock=clock, sleep=sleep,
                         poll_s=poll_s, cluster_slots=cluster_slots)
        if msg.type is MessageType.QUEUE_WATCH:
            return queue_watch(store, msg, stdin, stdout, caller=caller, dashboard=dashboard,
                               cluster_slots=cluster_slots, clock=clock, sleep=sleep)
        if msg.type is MessageType.BOARD and msg.body.get("action") in BOARD_STREAMS:
            return board_watch(store, staging, msg, stdin, stdout, caller=caller,
                               cluster_slots=cluster_slots, clock=clock, sleep=sleep)
        if msg.type is MessageType.PERMISSION and msg.body.get("action") == "wait":
            return permission_api.wait(store, msg, stdout, caller=caller, clock=clock, sleep=sleep)
        reply = remote_views.shape(caller, api.handle(store, staging, msg, clock(),
                                                      cluster_slots=cluster_slots,
                                                      dashboard=dashboard, caller=caller))
    except CoordinatorError as exc:
        reply = error_reply(request_id, exc)
    except ProtocolError as exc:
        reply = error_message(request_id, "bad_request", str(exc))
    except (BrokenPipeError, ConnectionResetError):
        return EXIT_PROTOCOL  # the caller went away mid-stream; nobody to tell
    except Exception as exc:  # noqa: BLE001
        _log.exception("internal error in rpc")
        reply = error_message(request_id, "internal", f"internal error: {type(exc).__name__}")
    return _send_reply(stdout, stderr, reply)


def run_upload(store: Store, staging: Staging, job_id: str, sha256: str, stdin: BinaryIO,
               stdout: BinaryIO, stderr: TextIO | None = None, *,
               clock: Callable[[], float] = time.time, caller: Principal = OWNER) -> int:
    """Receive a snapshot for `job_id`; reply status_ok (state `queued`) or error. A device
    sends only for a job it sent."""
    def receive() -> dict[str, Any]:
        principal.check_job(store, caller, job_id, sending=True)
        return status_body(*uploads.accept_upload(store, staging, job_id, sha256, stdin, clock()))
    return _answer(receive, "rpc-upload", stdout, stderr)


def run_upload_resume(store: Store, staging: Staging, job_id: str, sha256: str, size: str,
                      offset: str, stdin: BinaryIO, stdout: BinaryIO,
                      stderr: TextIO | None = None, *, clock: Callable[[], float] = time.time,
                      caller: Principal = OWNER) -> int:
    """Receive a snapshot that resumes after a drop (coordinator/resume.py)."""
    def receive() -> dict[str, Any]:
        principal.check_job(store, caller, job_id, sending=True)
        return resume.accept(store, staging, job_id, sha256, size, offset, stdin, clock(),
                             device=caller.name)
    return _answer(receive, "rpc-upload-resume", stdout, stderr)


def run_upload_delta_resume(store: Store, staging: Staging, job_id: str, sha256: str,
                            digest: str, size: str, offset: str, stdin: BinaryIO,
                            stdout: BinaryIO, stderr: TextIO | None = None, *,
                            clock: Callable[[], float] = time.time,
                            caller: Principal = OWNER) -> int:
    """Receive a delta that resumes after a drop (coordinator/resume.py)."""
    def receive() -> dict[str, Any]:
        principal.check_job(store, caller, job_id, sending=True)
        return resume.accept(store, staging, job_id, sha256, size, offset, stdin, clock(),
                             digest=digest, device=caller.name)
    return _answer(receive, "rpc-upload-delta-resume", stdout, stderr)


def run_upload_plan(store: Store, staging: Staging, job_id: str, stdin: BinaryIO,
                    stdout: BinaryIO, stderr: TextIO | None = None, *,
                    caller: Principal = OWNER) -> int:
    """Read the client's file list; reply which files it has to send."""
    def plan() -> dict[str, Any]:
        principal.check_job(store, caller, job_id, sending=True)
        return delta.plan(store, staging, job_id, stdin)
    return _answer(plan, "rpc-upload-plan", stdout, stderr, MessageType.UPLOAD_PLAN_OK)


def run_upload_delta(store: Store, staging: Staging, job_id: str, sha256: str, digest: str,
                     stdin: BinaryIO, stdout: BinaryIO, stderr: TextIO | None = None, *,
                     clock: Callable[[], float] = time.time, caller: Principal = OWNER) -> int:
    """Receive the changed files for `job_id`; reply as `run_upload` does."""
    def receive() -> dict[str, Any]:
        principal.check_job(store, caller, job_id, sending=True)
        return status_body(*delta.accept(store, staging, job_id, sha256, digest, stdin, clock()))
    return _answer(receive, "rpc-upload-delta", stdout, stderr)


def _answer(work: Callable[[], dict[str, Any]], name: str, stdout: BinaryIO,
            stderr: TextIO | None, kind: MessageType = MessageType.STATUS_OK) -> int:
    request_id = new_id("req")
    try:
        reply = Message(kind, request_id, work())
    except CoordinatorError as exc:
        reply = error_reply(request_id, exc)
    except Exception as exc:  # noqa: BLE001
        _log.exception("internal error in %s", name)
        reply = error_message(request_id, "internal", f"internal error: {type(exc).__name__}")
    return _send_reply(stdout, stderr, reply)


def run_upload_files(store: Store, staging: Staging, job_id: str, sha256: str, stdin: BinaryIO,
                     stdout: BinaryIO, stderr: TextIO | None = None, *,
                     caller: Principal = OWNER) -> int:
    """Receive the files `job_id` kept (files.py); reply with their size. A worker sends
    only for a job it holds."""
    def receive() -> dict[str, Any]:
        principal.check_job(store, caller, job_id)
        return files.receive(store, staging, job_id, sha256, stdin)
    return _answer(receive, "rpc-upload-files", stdout, stderr)


def run_download(store: Store, staging: Staging, job_id: str, stdout: BinaryIO,
                 stderr: TextIO | None = None, *, kept: bool = False,
                 caller: Principal = OWNER, offset: str | None = None) -> int:
    """Write the snapshot of `job_id` to `stdout`, or with `kept` the files it kept; on failure
    only stderr and exit 4. A worker gets only the snapshot of a job it holds, a device only the
    files of a job it sent. With `offset`, the files from there on after a line with their whole
    size and sha256 (`rpc-download-resume`, files.send_from)."""
    try:
        principal.check_job(store, caller, job_id, fetching=kept or offset is not None,
                            snapshot=not kept and offset is None)
        if offset is not None:
            files.send_from(store, staging, job_id, offset, stdout, device=caller.name)
        elif kept:
            files.send(store, staging, job_id, stdout)
        else:
            uploads.send_snapshot(store, staging, job_id, stdout,
                                  far=caller.name if caller.role == FAR_WORKER_ROLE else None)
        stdout.flush()
        return EXIT_OK
    except CoordinatorError as exc:
        reply = error_reply("download", exc)
    except (BrokenPipeError, ConnectionResetError):
        return EXIT_PROTOCOL
    except Exception as exc:  # noqa: BLE001
        _log.exception("internal error in rpc-download")
        reply = error_message("download", "internal", f"internal error: {type(exc).__name__}")
    note_error(stderr, reply)
    return EXIT_PROTOCOL


def _send_reply(stdout: BinaryIO, stderr: TextIO | None, reply: Message) -> int:
    try:
        write_message(stdout, reply)
    except (BrokenPipeError, ConnectionResetError):
        return EXIT_PROTOCOL
    note_error(stderr, reply)
    return EXIT_PROTOCOL if reply.type is MessageType.ERROR else EXIT_OK
