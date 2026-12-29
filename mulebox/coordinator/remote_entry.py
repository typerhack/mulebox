"""The coordinator's remote entry (design.md, The gateway as built): where the gateway passes on a
request from a device away from home, with the device's identity.

A Unix socket of the node's user, in a folder only the gateway's group may open
(`/var/lib/mulebox-remote`, made by the one-time sudo step: owner the node's user, group
`mulebox-gateway`, mode 2750); on Linux the peer's user is checked too (SO_PEERCRED). One
connection per request, in the frames of mulebox-remote/1 (common/remote_frames.py): an `Open`
header with the stream (`rpc`, `rpc-upload`, ...), its words, and the device's name, key,
projects and queued-jobs limit, as the gateway's devices table has them; then the input. The
request runs through the same handlers `mulebox rpc` runs over SSH (rpc.py), as the `device`
principal (principal.py; `far-worker` for a node in another place), which checks it again; the output goes back, then `Exit`.

The coordinator's service starts it (daemon.py) when that folder exists, or, for trying remote
access out with the gateway's store under the node's own user (`~/.mulebox/gateway`), in
`~/.mulebox/remote-entry/` (mode 0700). Anything running as the node's user can open the socket
too, and gains nothing: it can run `mulebox rpc` as the owner already.
"""

from __future__ import annotations

import io
import json
import os
import pwd
import socket
import struct
import sys
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mulebox.common import dashboard_address, remote_frames
from mulebox.common.config import NodeConfig
from mulebox.common.log import get_logger
from mulebox.common.remote_frames import ERR, EXIT, OPEN, FrameError, FrameInput, FrameOutput
from mulebox.coordinator import principal, rpc
from mulebox.coordinator.node import open_local

_log = get_logger(__name__)
SYSTEM_DIR = Path("/var/lib/mulebox-remote")
SOCKET = "entry.sock"
GATEWAY_USER = "mulebox-gateway"
VERSION = 1
NODE_VERSION = 2  # a node in another place: an entry from before them refuses it
# The streams a device may open from away, with their number of words (allow.rs, OPS).
OPS = {"rpc": 0, "rpc-upload": 2, "rpc-upload-plan": 1, "rpc-upload-delta": 3,
       "rpc-upload-resume": 4, "rpc-upload-delta-resume": 5, "rpc-download-files": 1,
       "rpc-download-resume": 2}
# The streams a node in another place may open (allow.rs, NODE_OPS): a worker's.
NODE_OPS = {"rpc": 0, "rpc-download": 1, "rpc-upload-files": 2}
MAX_AT_ONCE = 32
DRAIN_S = 5.0


class Refused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def socket_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path | None:
    """Where the entry listens here, or None where remote access is not set up."""
    env = os.environ if env is None else env
    if env.get("MULEBOX_REMOTE_ENTRY"):
        return Path(env["MULEBOX_REMOTE_ENTRY"])
    try:
        if SYSTEM_DIR.is_dir() and SYSTEM_DIR.stat().st_uid == os.getuid():
            return SYSTEM_DIR / SOCKET
    except OSError:
        pass
    mine = (home or _home()) / ".mulebox"
    if (mine / "gateway").is_dir():
        folder = mine / "remote-entry"
        folder.mkdir(mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        return folder / SOCKET
    return None


def _home() -> Path:
    return Path.home()  # the tests give their own (tests/conftest.py)


def allowed_users() -> set[int]:
    """Who may connect: the gateway's user and the node's own (trying it out, and the tests)."""
    users = {os.getuid()}
    try:
        users.add(pwd.getpwnam(GATEWAY_USER).pw_uid)
    except KeyError:
        pass
    return users


def peer_user(conn: socket.socket) -> int | None:
    """The connecting process's user, where the system says (Linux); None elsewhere."""
    option = getattr(socket, "SO_PEERCRED", None)
    if option is None:
        return None
    raw = conn.getsockopt(socket.SOL_SOCKET, option, struct.calcsize("3i"))
    return struct.unpack("3i", raw)[1]


def header(body: bytes) -> tuple[str, list[str], principal.Principal]:
    """The request's stream, words and caller, from its `Open` frame."""
    try:
        said = json.loads(body)
    except ValueError:
        said = None
    far = isinstance(said, dict) and said.get("v") == NODE_VERSION and said.get("role") == "node"
    if not isinstance(said, dict) or not (far or (
            said.get("v") == VERSION and said.get("role", "device") == "device")):
        raise Refused("remote.request_invalid", "the gateway's header is not one this node reads")
    op, args = said.get("op"), said.get("args")
    ops = NODE_OPS if far else OPS
    if op not in ops or not isinstance(args, list) or len(args) != ops[op] or not all(
            isinstance(a, str) and a and len(a) <= 128 for a in args):
        raise Refused("remote.not_allowed", f"`{op}` with those words is not open from away")
    name, projects, queued = said.get("device"), said.get("projects"), said.get("queued_jobs")
    if not (isinstance(name, str) and name and isinstance(projects, list)
            and all(isinstance(p, str) for p in projects) and isinstance(queued, int)):
        raise Refused("remote.request_invalid", "the gateway's header names no device")
    key = said.get("fingerprint")
    key = key if isinstance(key, str) and key else None
    if far:
        return op, args, principal.far_worker(name, frozenset(projects), key)
    compose = said.get("compose_projects") or []  # a gateway before 1.94.0 sends none
    if not (isinstance(compose, list) and all(isinstance(p, str) for p in compose)):
        raise Refused("remote.request_invalid", "the gateway's header is not one this node reads")
    can = said.get("features")  # what the gateway can beside its first versions; those send none
    can = can if isinstance(can, list) else []
    return op, args, principal.device(name, frozenset(projects), queued, frozenset(compose), key,
                                      principal.REMOTE_PAGE in can, principal.ASKS in can)


def _run(op: str, args: list[str], caller: principal.Principal, node: NodeConfig,
         streams: tuple[Any, Any, Any]) -> int:
    stdin, stdout, stderr = streams
    store, staging = open_local(node)
    try:
        if op == "rpc":
            return rpc.run_rpc(store, staging, stdin, stdout, stderr, cluster_slots=node.slots,
                               dashboard=dashboard_address.where(node.dashboard), caller=caller)
        if op == "rpc-download":
            return rpc.run_download(store, staging, *args, stdout, stderr, caller=caller)
        if op == "rpc-upload-files":
            return rpc.run_upload_files(store, staging, *args, stdin, stdout, stderr,
                                        caller=caller)
        if op == "rpc-upload":
            return rpc.run_upload(store, staging, *args, stdin, stdout, stderr, caller=caller)
        if op == "rpc-upload-resume":
            return rpc.run_upload_resume(store, staging, *args, stdin, stdout, stderr,
                                         caller=caller)
        if op == "rpc-upload-delta-resume":
            return rpc.run_upload_delta_resume(store, staging, *args, stdin, stdout, stderr,
                                               caller=caller)
        if op == "rpc-download-resume":
            return rpc.run_download(store, staging, args[0], stdout, stderr, caller=caller,
                                    offset=args[1])
        if op == "rpc-upload-plan":
            return rpc.run_upload_plan(store, staging, *args, stdin, stdout, stderr, caller=caller)
        if op == "rpc-upload-delta":
            return rpc.run_upload_delta(store, staging, *args, stdin, stdout, stderr,
                                        caller=caller)
        return rpc.run_download(store, staging, args[0], stdout, stderr, kept=True,
                                caller=caller)
    finally:
        store.close()


def _ending(code: int, output: FrameOutput, request: bytes) -> dict[str, Any]:
    """The `Exit`: the code, a refusal's own code read off the reply, and the project."""
    end: dict[str, Any] = {"code": code}
    try:
        reply = json.loads(bytes(output.head).split(b"\n", 1)[0] or b"{}")
        if reply.get("type") == "error":
            end["error"] = reply["body"].get("error_code")
            end["message"] = reply["body"].get("message")
    except (ValueError, AttributeError, KeyError):
        pass
    try:
        project = json.loads(request.split(b"\n", 1)[0] or b"{}").get("body", {}).get("project")
        if isinstance(project, str):
            end["project"] = project
    except (ValueError, AttributeError):
        pass
    return end


class _Seen(FrameInput):
    """The input, its first line kept for the `Exit` (the project a request names)."""

    def __init__(self, conn: socket.socket) -> None:
        super().__init__(conn)
        self.first = bytearray()

    def readinto(self, buffer: Any) -> int:
        size = super().readinto(buffer)
        if len(self.first) < 64 * 1024:
            self.first.extend(bytes(buffer[:size])[:64 * 1024 - len(self.first)])
        return size


def handle(conn: socket.socket, node: NodeConfig) -> None:
    """One request, start to `Exit`."""
    sender = remote_frames.Sender(conn)
    try:
        frame = remote_frames.read(conn)
        if frame is None or frame[0] != OPEN:
            raise Refused("remote.request_invalid", "a request starts with its header")
        op, args, caller = header(frame[1])
        source = _Seen(conn)
        output = FrameOutput(sender)
        stdout = io.BufferedWriter(output, 64 * 1024)
        stderr = io.TextIOWrapper(io.BufferedWriter(FrameOutput(sender, ERR)), "utf-8",
                                  line_buffering=True)
        code = _run(op, args, caller, node, (io.BufferedReader(source, 64 * 1024), stdout,
                                             stderr))
        stdout.flush()
        stderr.flush()
        sender.send_json(EXIT, _ending(code, output, bytes(source.first)))
    except Refused as exc:
        _say(sender, {"code": 4, "error": exc.code, "message": str(exc)})
    except (FrameError, ValueError) as exc:
        _say(sender, {"code": 4, "error": "remote.request_invalid", "message": str(exc)})
    except OSError:
        pass  # the gateway went away: nobody to tell
    except Exception:  # noqa: BLE001 - one request must never stop the entry
        _log.exception("the remote entry failed on a request")
        _say(sender, {"code": 4, "error": "node.internal", "message": "the node failed on it"})
    finally:
        _close(conn)


def _close(conn: socket.socket) -> None:
    """Closes after the gateway read the end: input left unread would make the system reset the
    connection (Linux), and the `Exit` sent last could be lost with it."""
    try:
        conn.shutdown(socket.SHUT_WR)
        conn.settimeout(DRAIN_S)
        while conn.recv(64 * 1024):
            pass
    except OSError:
        pass
    finally:
        conn.close()


def _say(sender: remote_frames.Sender, end: dict[str, Any]) -> None:
    try:
        sender.send_json(EXIT, end)
    except OSError:
        pass


def serve(path: Path, node: NodeConfig, stop: threading.Event) -> None:
    """Listens at `path` until `stop` is set; each request in a thread of its own. Never takes
    the place of an entry that answers there, and at its end removes only its own socket, so a
    second one started by mistake (a test on the node, say) cannot cut the service's."""
    if _answers(path):
        _log.error("a remote entry already listens at %s; this one does not start", path)
        return
    path.unlink(missing_ok=True)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    os.chmod(path, 0o660)
    mine = os.stat(path).st_ino
    listener.listen(16)
    listener.settimeout(1.0)
    users, slots = allowed_users(), threading.BoundedSemaphore(MAX_AT_ONCE)
    _log.info("remote entry listens at %s", path)
    try:
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            conn.settimeout(None)
            who = peer_user(conn)
            if (who is not None and who not in users) or not slots.acquire(blocking=False):
                conn.close()
                continue
            threading.Thread(target=_handled, args=(conn, node, slots), daemon=True).start()
    finally:
        listener.close()
        try:
            if os.stat(path).st_ino == mine:
                path.unlink()
        except OSError:
            pass


def _answers(path: Path) -> bool:
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(1.0)
    try:
        probe.connect(str(path))
    except OSError:
        return False
    finally:
        probe.close()
    return True


def _handled(conn: socket.socket, node: NodeConfig, slots: threading.BoundedSemaphore) -> None:
    try:
        handle(conn, node)
    finally:
        slots.release()


def start(node: NodeConfig, stop: threading.Event) -> threading.Thread | None:
    """The entry in a thread of the coordinator's service, where remote access is set up."""
    path = socket_path()
    if path is None:
        return None
    try:
        thread = threading.Thread(target=serve, args=(path, node, stop), daemon=True,
                                  name="remote-entry")
        thread.start()
    except OSError as exc:
        print(f"mulebox: the remote entry could not start: {exc}", file=sys.stderr)
        return None
    return thread
