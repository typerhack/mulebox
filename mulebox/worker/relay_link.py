"""The worker's link through the relay, for a node in another place (design.md, Nodes in other
places; M27.11, step 3): `mulebox-link call`, which holds the session, in place of ssh. What it
needs, the node's key, its certificate and the relay's address, is in `~/.mulebox/far/`, apart
from `~/.mulebox/remote/`, where the same user's dev machine would keep its own pairing.

A call costs a trip over the internet and a snapshot may take minutes on a home line, so:
- the worker asks for work every CLAIM_EVERY_S, at once when a job ended, and sends a job's log
  every LOG_EVERY_S, not twice a second as on the LAN (`Pace`);
- a snapshot is downloaded beside the loop (`expect`), as heartbeats must go on within the lease;
  `fetch_snapshot` then takes the file. A job that ends first stops its download (`drop`).
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mulebox.common import protocol, relay_call, relay_files, rust_bins
from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_id
from mulebox.common.protocol import Message
from mulebox.worker.link import DOWNLOAD_TIMEOUT_S, RPC_TIMEOUT_S, LinkError, protocol_line_cap

CLAIM_EVERY_S = 5.0
LOG_EVERY_S = 2.0
REFUSED_FOR_S = 600.0  # a node at its limit of uploads is let in again within this, or never
REFUSED_WAIT_S = 10.0
SNAPSHOT_TIMEOUT_S = 6 * 3600.0  # the held session ends a line that is dead; this, one stuck
FOLDER = "far"


def folder(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".mulebox" / FOLDER


@dataclass
class _Download:
    """One claim's snapshot; its fields change under the link's lock."""
    path: Path
    proc: subprocess.Popen[bytes] | None = None
    whole: bool = False
    dropped: bool = False


class RelayLink:
    far = True

    def __init__(self, creds: Path, staging: Path, program: str | None = None) -> None:
        self.creds = creds
        self.staging = staging / "relay"
        self.program = program or rust_bins.find("mulebox-link")
        self._lock = threading.Lock()
        self._loads: dict[str, _Download] = {}
        for left in self.staging.glob("*.part"):  # an earlier worker's
            left.unlink(missing_ok=True)

    def _command(self, op: str, *words: str) -> list[str]:
        return [self.program, "call", "--dir", str(self.creds), op, *words]

    def _failed(self, what: str, stderr: bytes, code: int) -> LinkError:
        """The link's own words; a refusal, not a line that is down, is its `__cause__`."""
        try:
            relay_call.raise_said(stderr, LinkError, code)
        except MuleboxError as exc:
            relay_files.doubt(self.creds, exc.error_code)
            failed = LinkError(f"{what}: {exc}", error_code=exc.error_code)
            failed.__cause__ = exc
            return failed
        said = stderr.decode("utf-8", errors="replace").strip()
        return LinkError(f"{what}: {said[-500:] or f'exit {code}'}")

    def _run(self, op: str, *words: str, data: bytes | None = None, source: Path | None = None,
             timeout_s: float = RPC_TIMEOUT_S) -> bytes:
        stream = open(source, "rb") if source is not None else None
        try:
            done = subprocess.run(self._command(op, *words), capture_output=True, check=False,
                                  timeout=timeout_s, **({"stdin": stream} if stream is not None
                                                        else {"input": data or b""}))
        except (OSError, subprocess.SubprocessError) as exc:
            raise LinkError(f"`{op}` through the relay did not run: {exc}") from exc
        finally:
            if stream is not None:
                stream.close()
        if done.returncode != 0 and not done.stdout:
            raise self._failed(f"`{op}` through the relay", done.stderr, done.returncode)
        return done.stdout

    def _message(self, out: bytes) -> Message:
        line = out.split(b"\n", 1)[0]
        if len(line) > protocol_line_cap():
            raise LinkError("coordinator reply exceeds the line cap")
        try:
            return protocol.decode(line)
        except protocol.ProtocolError as exc:
            raise LinkError(f"bad reply through the relay: {exc}") from exc

    def call(self, msg: Message) -> Message:
        return self._message(self._run("rpc", data=protocol.encode(msg)))

    def upload_files(self, job_id: str, source: Path, sha256: str) -> Message:
        """LinkError for a line that is down, which the agent tries again. A refusal by the gateway
        is waited out for a while, as other uploads may end, then raised as one: a pack over the
        owner's limit would otherwise be sent for ever, holding the job's slot."""
        end = time.monotonic() + REFUSED_FOR_S
        while True:
            try:
                return self._message(self._run("rpc-upload-files", job_id, sha256, source=source,
                                               timeout_s=DOWNLOAD_TIMEOUT_S))
            except LinkError as exc:
                if not isinstance(exc.__cause__, relay_call.RelayRefused):
                    raise
                if time.monotonic() >= end:
                    raise exc.__cause__ from None
            time.sleep(REFUSED_WAIT_S)

    def renew(self, held_until: int) -> dict[str, Any]:
        """The gateway's answer on this node's certificate (cert_keeper.py)."""
        out = self._run("renew", str(held_until))
        try:
            reply = json.loads(out)
        except ValueError as exc:
            raise LinkError(f"bad reply on the certificate: {exc}") from exc
        if not isinstance(reply, dict):
            raise LinkError("bad reply on the certificate")
        return reply

    # -- a job's snapshot ---------------------------------------------------------------
    def expect(self, job_id: str) -> Callable[[], None]:
        """Called by the loop as it claims a job: what downloads its snapshot, for a thread
        beside the loop. `drop`, at any moment from now on, makes it stop and leave nothing."""
        load = _Download(self.staging / f"{job_id}-{new_id('dl')}.part")
        with self._lock:
            self._loads[job_id] = load
        return lambda: self._load(job_id, load)

    def _load(self, job_id: str, load: _Download) -> None:
        self.staging.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with self._lock:
                if load.dropped:
                    raise LinkError(f"the snapshot of {job_id} is not wanted any more")
                fd = os.open(load.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as out:
                    proc = load.proc = subprocess.Popen(
                        self._command("rpc-download", job_id), stdin=subprocess.DEVNULL,
                        stdout=out, stderr=subprocess.PIPE)
            try:
                _, stderr = proc.communicate(timeout=SNAPSHOT_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            if proc.returncode != 0:
                raise self._failed(f"the snapshot of {job_id}", stderr, proc.returncode)
            with self._lock:
                load.whole = not load.dropped
        except (OSError, subprocess.SubprocessError) as exc:
            raise LinkError(f"the snapshot of {job_id} did not come: {exc}") from exc
        finally:
            if not load.whole:
                load.path.unlink(missing_ok=True)

    def fetch_snapshot(self, job_id: str, dest: Path) -> None:
        with self._lock:
            load = self._loads.get(job_id)
        if load is None or not load.whole:
            self.expect(job_id)()
            load = self._loads[job_id]
        try:
            os.replace(load.path, dest)
        except OSError as exc:
            raise LinkError(f"cannot take the snapshot of {job_id}: {exc}") from exc

    def drop(self, job_id: str) -> None:
        """The job is over: its download stops, or never starts, and its file goes."""
        with self._lock:
            load = self._loads.pop(job_id, None)
            if load is None:
                return
            load.dropped = True
            if load.proc is not None:
                load.proc.kill()  # nothing when it ended already
        load.path.unlink(missing_ok=True)


class Pace:
    """When a worker may ask again: always on the LAN, spaced out through the relay."""

    def __init__(self, link: object) -> None:
        self.far = bool(getattr(link, "far", False))
        self._last: dict[str, tuple[float, object]] = {}

    def due(self, what: str, now: float, every_s: float, state: object = None) -> bool:
        """True when `every_s` passed since the last time, or `state` changed since."""
        if not self.far:
            return True
        last = self._last.get(what)
        if last is not None and 0 <= now - last[0] < every_s and last[1] == state:
            return False
        self._last[what] = (now, state)
        return True

    def forget(self, what: str) -> None:
        self._last.pop(what, None)
