"""git for the node's checkout copies (mirror.py), run the one safe way: no prompt, no config of
the user's or the system's, a time limit after which git and its helpers are killed as one
group, and a private repository's token only in the environment of that one git.

The token is never an argument (`ps` shows those) nor written in a configuration file: git reads
it from `GIT_CONFIG_COUNT` as the same `http.<url>.extraheader` actions/checkout sets, and only
for `https://github.com/`. git prints no header, and its output is redacted of the token anyway.
"""

from __future__ import annotations

import base64
import os
import signal
import subprocess
import threading
import time
from collections.abc import Sequence
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.common.redact import Redactor

OUTPUT_CHARS = 400
POLL_S = 0.25  # how soon a cancel is seen
# A fetch that moves less than 1 KB/s for a minute is given up by git itself, well before its
# time limit, so a dead line costs a job a minute and not the whole limit.
LOW_SPEED = ("http.lowSpeedLimit=1000", "http.lowSpeedTime=60")


class MirrorError(MuleboxError):
    """The node's copy of a repository could not be made, read or brought up to date."""

    error_code = "runner.failed"  # common/error_codes.py


def env(token: str | None) -> dict[str, str]:
    """The environment of one git: no prompt, no user or system config, the token if any."""
    out = {k: v for k, v in os.environ.items()
           if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR")}
    out.update({"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true", "SSH_ASKPASS": "true",
                "GCM_INTERACTIVE": "never", "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_LFS_SKIP_SMUDGE": "1"})
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        out.update({"GIT_CONFIG_COUNT": "1",
                    "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                    "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}"})
    return out


def run(args: Sequence[str], *, cwd: Path | None = None, token: str | None = None,
        timeout_s: float = 60.0, keep: Sequence[int] = (),
        cancel: threading.Event | None = None) -> str:
    """`git <args>`; its output, or MirrorError naming what it printed last. Over `timeout_s`,
    or once `cancel` is set, the whole group (git, git-remote-https, index-pack) is killed.
    `keep`: descriptors git inherits, such as the copy's fetch lock (mirror_lock.py), so the
    lock lasts as long as git does."""
    if cancel is not None and cancel.is_set():
        raise MirrorError(f"git {args[0]} given up before it started")
    argv = ["git", *(a for pair in LOW_SPEED for a in ("-c", pair)), *args]
    secrets = [token] if token else []
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=env(token), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                errors="replace", start_new_session=True, pass_fds=tuple(keep))
    except OSError as exc:
        raise MirrorError(f"cannot run git: {exc.strerror}") from None
    end = time.monotonic() + timeout_s
    while True:
        try:
            out, _ = proc.communicate(timeout=max(0.05, min(POLL_S, end - time.monotonic())))
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                _kill(proc)
                raise MirrorError(f"git {args[0]} given up and stopped") from None
            if time.monotonic() >= end:
                _kill(proc)
                raise MirrorError(f"git {args[0]} did not finish within {int(timeout_s)} s"
                                  ) from None
    if proc.returncode != 0:
        last = Redactor(secrets).redact((out or "").strip())[-OUTPUT_CHARS:]
        raise MirrorError(f"git {args[0]} failed: {last or f'exit {proc.returncode}'}")
    return out or ""


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        proc.kill()
    proc.communicate()
