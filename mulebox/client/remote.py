"""The client's connection to the coordinator: `mulebox rpc` over ssh (interfaces-m1.md).

- `call(msg)`: one request line on stdin, one reply line on stdout. Every request but a
  submit carries `dev_machine` (client/dev_machine.py), so the node knows this machine's mulebox.
- `upload(job_id, path, sha256)`: `rpc-upload <job_id> <sha256>` with the tar.gz streamed
  on stdin; the reply is `status_ok`.
- `watch(job_id, offset, lease, log)`: the request line, then a heartbeat line every 20 s on
  the still-open stdin; yields `log_chunk` / `status_ok` messages and finally the `result`.

An `error` reply raises CoordinatorError (its `code` kept); a reply that is not protocol
raises ProtocolError; connection failures raise `common.ssh.SSHUnavailable`.
"""

from __future__ import annotations

import subprocess
import threading
from dataclasses import replace
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from mulebox.client import dev_machine, download_resume, relay_sync, route, sshio, upload_resume
from mulebox.client.transfer_progress import Progress
from mulebox.common import device_ssh, error_codes, relay_call, relay_files, ssh, ssh_mux, units
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_id
from mulebox.common.protocol import (
    MAX_LINE_BYTES,
    Message,
    MessageType,
    ProtocolError,
    decode,
    encode,
)

HEARTBEAT_S = 20.0
CALL_TIMEOUT_S = 120.0
DOWNLOAD_TIMEOUT_S = 1800.0  # `mulebox fetch` of a 200 MB pack over a slow link
PROJECT_TIMEOUT_S = 600.0
_READ_LIMIT = MAX_LINE_BYTES + 3  # one byte over the cap (plus CRLF) is enough to tell


class CoordinatorError(MuleboxError):
    """The coordinator answered with an `error` reply or broke the protocol. `code` is the
    wire code; `error_code` and `fix` the ones a person or agent acts on (error_codes.py)."""

    error_code = "node.protocol"

    def __init__(self, message: str, code: str = "protocol", **said: Any) -> None:
        super().__init__(message, **said)
        self.code = code


def refusal(body: dict[str, Any]) -> CoordinatorError:
    """The error an `error` reply stands for. A coordinator older than 1.44 sends only the
    wire code, read as the code it stands for, with that code's fix."""
    code = str(body.get("code", "internal"))
    said, fix, asks = body.get("error_code"), body.get("fix"), body.get("ask")
    error_code = (said if isinstance(said, str) and said in error_codes.CODES
                  else error_codes.FROM_WIRE.get(code, "node.refused"))
    return CoordinatorError(f"coordinator: {body.get('message', '')} ({code})", code,
                            error_code=error_code,
                            fix=fix if isinstance(fix, str) and fix.strip() else None,
                            ask=asks if isinstance(asks, dict) else None)


class StreamEnded(CoordinatorError):
    """A watch stream stopped before its result; reconnecting gets the rest."""


def request(type_: MessageType, /, **body: Any) -> Message:
    """A request; any body field name works, `kind` and `type_` too (`mulebox stats --kind`)."""
    return Message(type_, new_id("req"), body)


def remote_program(remote_bin: str) -> str:
    """`~/x` is sent as `x`: ssh starts in the home folder and shlex.join would quote `~`."""
    return remote_bin[2:] if remote_bin.startswith("~/") else remote_bin


class Remote:
    """The coordinator, over this dev machine's device key when it has one (device_config.py),
    else over the user's own ssh login; `owner=True` always over the user's own login, for the
    owner's requests a device key may not send (coordinator/principal.py). Away from home, a
    paired dev machine's requests go through the relay instead (client/route.py); the owner's
    never do."""

    def __init__(self, config: ClientConfig, heartbeat_s: float = HEARTBEAT_S, *,
                 owner: bool = False) -> None:
        self.config = config
        self.target = config.coordinator
        self.program = remote_program(config.remote_bin)
        self.connect_timeout_s = config.connect_timeout_s
        self.heartbeat_s = heartbeat_s
        self.call_timeout_s = CALL_TIMEOUT_S
        self.project_code: str | None = None  # `--code`: adds the project from away (M27.14)
        self.here = config.here
        if self.here:  # on a node's own desktop (node_here.py)
            # never on a connection the owner's own login holds open: that has the owner's rights
            self.options = [*ssh_mux.OWN_CONNECTION, *ssh.key_options(config.node_key)]
            self.route = route.HERE if self.here == "coordinator" else route.SSH
            return
        self.options = ([] if owner else
                        device_ssh.options(config.device_key, config.coordinator))
        self.owner = owner
        self.route = route.SSH if owner else route.choose(config.coordinator)

    def dropped(self) -> None:
        """A connection dropped: the next goes by the way that answers now (route.again)."""
        if not self.here and not self.owner:
            self.route = route.again(self.route, self.target)

    def _at_home_after_all(self, exc: ssh.SSHUnavailable) -> bool:
        """The relay failed with nothing sent: ssh from now on, if it answers (retry_at_home)."""
        if not route.retry_at_home(self.route, self.target, getattr(exc, "error_code", None)):
            return False
        self.route = route.SSH
        return True

    def call(self, msg: Message) -> Message:
        try:
            reply = self._call(msg)
        except relay_call.RelayRefused as exc:
            relay_files.doubt(route.remote_dir(), exc.error_code)
            raise
        except ssh.SSHUnavailable as exc:
            relay_files.doubt(route.remote_dir(), getattr(exc, "error_code", None))
            if not self._at_home_after_all(exc):
                if not self.here and self.owner:
                    raise route.home_only(exc, self.target) from exc
                raise
            reply = self._call(msg)
        if not self.here and not self.owner:
            relay_sync.beside(self, self.config)
        return reply

    def ask_gateway(self, msg: Message) -> Message:
        """`msg` to the gateway itself, which answers it from away alone: through the relay or not at all."""
        if not self.route.relay:
            raise relay_call.RelayRefused("the gateway answers this through the relay alone")
        return self._call(msg)

    def _call(self, msg: Message) -> Message:
        if msg.type != MessageType.SUBMIT:  # a submit says it in its own fields
            msg = self._signed(msg)
        elif self.project_code and self.route.relay:  # for the gateway, which takes it off
            msg = replace(msg, body={**msg.body, "project_code": self.project_code.strip()})
        argv = [self.program, "rpc"]
        result = ssh.run_remote(
            self.target,
            argv,
            stdin=encode(msg),
            timeout_s=self.call_timeout_s,
            connect_timeout_s=self.connect_timeout_s,
            check=False,
            options=self.options,
            command=self.route.command(argv),
        )
        return self._reply(argv, msg, result)

    def _signed(self, msg: Message) -> Message:
        """With what this dev machine says of itself; a node is none, and is not to be listed so."""
        if self.here:
            return msg
        return replace(msg, body={**msg.body, dev_machine.FIELD: dev_machine.said()})

    def version(self) -> str:
        """`mulebox version` on the machine: the one question every mulebox can answer."""
        argv = [self.program, "version"]
        result = ssh.run_remote(self.target, argv, timeout_s=CALL_TIMEOUT_S,
                                connect_timeout_s=self.connect_timeout_s, check=False,
                                options=self.options, command=self.route.command(argv))
        sshio.check_exit(self.target, argv, result.exit_code, result.stderr)
        return result.stdout.decode("utf-8", errors="replace").strip()

    def upload(self, job_id: str, path: Path, sha256: str) -> Message:
        if self.route.relay:  # a drop through the relay resumes, not starts again
            return upload_resume.send(self, job_id, path, sha256)
        return self._send_file([self.program, "rpc-upload", job_id, sha256], path)

    def send_file(self, argv: list[str], path: Path) -> Message:
        return self._send_file(argv, path)

    def send_file_from(self, argv: list[str], path: Path, offset: int,
                       progress: Progress | None = None) -> Message:
        """`path` from byte `offset`, through the route as it is, counted on `progress`."""
        return self._send_file_once(argv, path, offset, progress)

    def upload_plan(self, job_id: str, path: Path) -> Message:
        return self._send_file([self.program, "rpc-upload-plan", job_id], path)

    def upload_delta(self, job_id: str, path: Path, sha256: str, digest: str) -> Message:
        if self.route.relay:  # a drop through the relay resumes, not starts again
            return upload_resume.send(self, job_id, path, sha256, digest=digest)
        return self._send_file([self.program, "rpc-upload-delta", job_id, sha256, digest], path)

    def project_home(self, *args: str) -> ssh.RemoteResult:
        """`mulebox project-home` on the machine; removing a folder can take minutes."""
        argv = [self.program, "project-home", *args]
        result = ssh.run_remote(self.target, argv, timeout_s=PROJECT_TIMEOUT_S,
                                connect_timeout_s=self.connect_timeout_s, check=False,
                                options=self.options, command=self.route.command(argv))
        sshio.check_exit(self.target, argv, result.exit_code, result.stderr)
        return result

    def download_files(self, job_id: str, dest: Path) -> None:
        """The files `job_id` kept, to `dest`; through the relay, resuming after a drop."""
        if self.route.relay:
            download_resume.fetch(self, job_id, dest)
            return
        self.download_whole(job_id, dest)

    def download_whole(self, job_id: str, dest: Path) -> None:
        argv = [self.program, "rpc-download-files", job_id]
        command = (self.route.command(argv)
                   or ssh.ssh_command(self.target, argv, self.connect_timeout_s, self.options))
        with open(dest, "xb") as out:
            try:
                proc = subprocess.run(command, stdout=out, stderr=subprocess.PIPE,
                                      stdin=subprocess.DEVNULL, timeout=DOWNLOAD_TIMEOUT_S)
            except subprocess.TimeoutExpired as exc:
                raise CoordinatorError(f"fetching the files of {job_id} took over "
                                       f"{DOWNLOAD_TIMEOUT_S:.0f} s") from exc
            except OSError as exc:
                raise ssh.cannot_start(exc) from exc
        if self.route.relay and proc.returncode != 0:
            relay_call.raise_said(proc.stderr, ssh.SSHUnavailable, proc.returncode)  # the link's own failure
        if proc.returncode == 255:
            sshio.check_exit(self.target, argv, 255, proc.stderr)
        if proc.returncode != 0:
            said = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
            raise CoordinatorError((said[-1] if said else f"exit {proc.returncode}")
                                   .removeprefix("mulebox: error ").split(": ", 1)[-1],
                                   "not_found", error_code="job.no_files")

    def _send_file(self, argv: list[str], path: Path) -> Message:
        try:
            return self._send_file_once(argv, path)
        except ssh.SSHUnavailable as exc:
            if not self._at_home_after_all(exc):
                raise
            return self._send_file_once(argv, path)

    def _send_file_once(self, argv: list[str], path: Path, offset: int = 0,
                        progress: Progress | None = None) -> Message:
        result = sshio.run_with_file(
            self.target, argv, path, connect_timeout_s=self.connect_timeout_s,
            options=self.options, command=self.route.command(argv), offset=offset,
            progress=progress,
        )
        return self._reply(argv, None, result)

    def open_stream(self, msg: Message) -> sshio.Duplex:
        """`msg` sent; its reply lines are the caller's, who closes it (client/bar/stream.py). Never on
        a shared connection, as one that outlives a sleep answers nothing."""
        argv = [self.program, "rpc"]
        stream = sshio.Duplex(self.target, argv, connect_timeout_s=self.connect_timeout_s,
                              options=[*ssh_mux.OWN_CONNECTION, *self.options],
                              command=self.route.command(argv))
        stream.write(encode(self._signed(msg)))
        return stream

    def watch(self, job_id: str, offset: int = 0, lease: bool = True,
              log: bool = True) -> Iterator[Message]:
        options = {} if log else {"log": False}
        msg = request(MessageType.WATCH, job_id=job_id, offset=offset, lease=lease, **options)
        return self._watch(msg, job_id)

    def _watch(self, msg: Message, job_id: str) -> Iterator[Message]:
        argv = [self.program, "rpc"]
        stream = sshio.Duplex(
            self.target, argv, connect_timeout_s=self.connect_timeout_s,
            options=self.options, command=self.route.command(argv),
        )
        stop = threading.Event()
        beats = threading.Thread(target=self._beat, args=(stream, job_id, stop), daemon=True)
        try:
            stream.write(encode(msg))
            beats.start()
            while True:
                line = stream.readline(_READ_LIMIT)
                if not line or (len(line) < _READ_LIMIT and not line.endswith(b"\n")):
                    break  # the end, or half a line from a connection that dropped
                reply = decode_line(line)
                yield reply
                if reply.type is MessageType.RESULT:
                    return
            stop.set()
            stream.finish()  # raises SSHUnavailable / RemoteError for a failed exit
            raise StreamEnded(f"the watch stream for {job_id} ended without a result")
        finally:
            stop.set()
            stream.close()

    def _beat(self, stream: sshio.Duplex, job_id: str, stop: threading.Event) -> None:
        while not stop.wait(self.heartbeat_s):
            line = encode(request(MessageType.HEARTBEAT, job_id=job_id, lease="client"))
            if not stream.write(line):
                return

    def _reply(self, argv: list[str], msg: Message | None, result: ssh.RemoteResult) -> Message:
        reply = read_reply(result.stdout, msg)
        if reply is None:
            sshio.check_exit(self.target, argv, result.exit_code, result.stderr)
            raise CoordinatorError(f"`{argv[1]}` on {self.target} gave no reply")
        return reply


def read_reply(stdout: bytes, msg: Message | None) -> Message | None:
    """The reply in the output of `mulebox rpc`, None when it wrote none. Raises like `call`."""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        return None
    reply = decode_line(lines[0])
    if msg is not None and reply.request_id != msg.request_id:
        raise CoordinatorError(
            f"reply to {msg.type} has request id {reply.request_id!r}, "
            f"expected {msg.request_id!r}"
        )
    return reply


def decode_line(line: bytes) -> Message:
    if len(line) > MAX_LINE_BYTES + 2:  # + line break
        raise CoordinatorError(
            f"the coordinator sent a line over the {units.size(MAX_LINE_BYTES)} protocol limit")
    try:
        reply = decode(line)
    except ProtocolError as exc:
        raise CoordinatorError(f"bad reply from the coordinator: {exc}") from exc
    if reply.type is MessageType.ERROR:
        raise refusal(reply.body)
    return reply
