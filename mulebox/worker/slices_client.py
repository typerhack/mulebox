"""The worker's side of the root service mulebox-slices (design.md, A boost that reaches every
part of a job, The service; crates/mulebox-slices/src/protocol.rs).

One JSON object a line each way, `v` and `op` in each request, on `/run/mulebox-slices/socket`.
`start` passes three files with its line (`SCM_RIGHTS`): the job's environment as a sealed
memfd (slices_env.py), its stdout and its stderr, opened for append by the worker, so root never
opens a path of the owner's. Answers are `{"ok": true, ...}` or `{"ok": false, "code":
"slices.<name>", "message": ...}`; a refusal becomes a SlicesError whose code the operator can
look up (common/error_codes.py): the service's own where it says what to do, `slices.refused`
for the rest (a request mulebox should never have sent), the service's code kept in the message.

One connection, kept open and used under a lock (pause and boost run beside the loop). Each
answer must come within TIMEOUT_S. A connection lost (the service restarted, or upgraded) is
made again once and the request sent again; failing that, or with no answer in time,
`slices.unavailable`.
"""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError

SOCKET = Path("/run/mulebox-slices/socket")
PROTOCOL = 1
TIMEOUT_S = 10.0
MAX_ANSWER = 1024 * 1024
# The service's codes kept as they are: each says something the owner can act on.
OWN_CODES = frozenset({"slices.not_owner", "slices.protocol", "slices.too_many",
                       "slices.systemd", "slices.busy", "slices.no_slot"})
_SAME = {"slices.rate_limited": "slices.busy"}

Connect = Callable[[Path, float], socket.socket]


class SlicesError(MuleboxError):
    """mulebox-slices refused a request; `service_code` is its own code."""

    error_code = "slices.refused"  # common/error_codes.py

    def __init__(self, message: str, service_code: str | None = None,
                 error_code: str | None = None) -> None:
        super().__init__(message, error_code=error_code)
        self.service_code = service_code


class SlicesUnavailable(SlicesError):
    """No service to ask: no socket, nobody listening, or the connection lost twice."""

    error_code = "slices.unavailable"


def refusal(answer: dict[str, Any]) -> SlicesError:
    """The error for a refused answer."""
    code = str(answer.get("code") or "")
    message = str(answer.get("message") or "refused")[:500]
    mapped = _SAME.get(code, code)
    if mapped in OWN_CODES:
        return SlicesError(f"mulebox-slices: {message}", code, mapped)
    return SlicesError(f"mulebox-slices refused it ({code or 'no code'}): {message}", code)


def default_connect(path: Path, timeout_s: float) -> socket.socket:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout_s)
    try:
        sock.connect(str(path))
    except OSError:
        sock.close()
        raise
    return sock


class SlicesClient:
    def __init__(self, path: Path = SOCKET, timeout_s: float = TIMEOUT_S,
                 connect: Connect = default_connect) -> None:
        self.path, self.timeout_s, self._connect = Path(path), timeout_s, connect
        self._sock: socket.socket | None = None
        self._buffer = b""
        self._lock = threading.Lock()

    # -- requests ---------------------------------------------------------------------
    def hello(self) -> dict[str, Any]:
        return self.ask({"op": "hello"})

    def open(self, slot: str, level: str = "normal") -> dict[str, Any]:
        return self.ask({"op": "open", "slot": slot, "level": level})

    def start(self, slot: str, kind: str, argv: Sequence[str], cwd: str, runtime_s: int | None,
              files: Sequence[int]) -> dict[str, Any]:
        """`files`: the environment's memfd, stdout and stderr, in that order."""
        return self.ask({"op": "start", "slot": slot, "kind": kind, "argv": list(argv),
                         "cwd": cwd, "runtime_s": runtime_s}, files)

    def level(self, slot: str, boosted: bool) -> dict[str, Any]:
        return self.ask({"op": "level", "slot": slot, "level": "boosted" if boosted else "normal"})

    def share(self, weight: int) -> dict[str, Any]:
        return self.ask({"op": "share", "weight": weight})

    def freeze(self, slot: str, on: bool) -> dict[str, Any]:
        return self.ask({"op": "freeze", "slot": slot, "on": on})

    def close(self, slot: str) -> dict[str, Any]:
        return self.ask({"op": "close", "slot": slot})

    def list(self) -> list[dict[str, Any]]:
        units = self.ask({"op": "list"}).get("units")
        return [u for u in units if isinstance(u, dict)] if isinstance(units, list) else []

    # -- the connection ---------------------------------------------------------------
    def ask(self, request: dict[str, Any], files: Sequence[int] = ()) -> dict[str, Any]:
        """The answer to one request; SlicesError when refused, SlicesUnavailable when there is
        no service to answer."""
        line = (json.dumps({"v": PROTOCOL, **request}, separators=(",", ":")) + "\n").encode()
        with self._lock:
            try:
                answer = self._exchange(line, files)
            except TimeoutError as exc:  # a service that hangs is not asked twice
                self._drop()
                raise SlicesUnavailable(f"mulebox-slices at {self.path} gave no answer within "
                                        f"{self.timeout_s:.0f} s") from exc
            except (OSError, EOFError):
                self._drop()  # a service restarted between two requests: once more
                try:
                    answer = self._exchange(line, files)
                except (OSError, EOFError) as exc:
                    self._drop()
                    raise SlicesUnavailable(f"mulebox-slices at {self.path} does not answer: "
                                            f"{exc or 'the connection closed'}") from exc
        if answer.get("ok") is not True:
            raise refusal(answer)
        return answer

    def close_connection(self) -> None:
        with self._lock:
            self._drop()

    def _drop(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock, self._buffer = None, b""

    def _exchange(self, line: bytes, files: Sequence[int]) -> dict[str, Any]:
        if self._sock is None:
            self._sock = self._connect(self.path, self.timeout_s)
            self._buffer = b""
        if files:
            sent = socket.send_fds(self._sock, [line], list(files))
            if sent < len(line):
                self._sock.sendall(line[sent:])
        else:
            self._sock.sendall(line)
        return self._read_answer()

    def _read_answer(self) -> dict[str, Any]:
        assert self._sock is not None
        while b"\n" not in self._buffer:
            if len(self._buffer) > MAX_ANSWER:
                raise OSError("an answer over 1 MiB")
            chunk = self._sock.recv(65536)
            if not chunk:
                raise EOFError("the service closed the connection")
            self._buffer += chunk
        raw, _, self._buffer = self._buffer.partition(b"\n")
        try:
            answer = json.loads(raw)
        except ValueError as exc:
            raise OSError(f"an answer that is not JSON: {exc}") from exc
        if not isinstance(answer, dict):
            raise OSError("an answer that is not an object")
        return answer
