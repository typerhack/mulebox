"""A job's environment for a unit of mulebox-slices, and the sealed memfd that carries it
(design.md, A boost that reaches every part of a job, The service: no secret in a unit's
properties).

A system unit's `Environment=` and command line are readable by every local user, so the job's
environment never goes there: the worker writes it to a memfd, sealed against every change
(write, grow, shrink and the seals themselves), passed as the unit's stdin, and the service's
launcher (`mulebox-slices exec-env`) runs the job with exactly its entries, `NAME=value` each
ended by a NUL. The launcher starts from an empty environment, so what a user unit had from the
owner's user manager comes from here: the worker's own environment (itself a user unit's: HOME,
USER, LOGNAME, LANG, PATH, XDG_RUNTIME_DIR and the session bus while the owner's manager runs)
less what systemd gives the worker's own unit alone (INVOCATION_ID, NOTIFY_SOCKET and the
like), the account's HOME, USER, LOGNAME and SHELL where it lacks them, XDG_RUNTIME_DIR and
DBUS_SESSION_BUS_ADDRESS when the owner's runtime folder has them, then the job's own values
over all of it (runspec.py: `[job_env]`, PATH with the tool path of tool_path.py, toolchains).
"""

from __future__ import annotations

import os
import pwd
import re
from collections.abc import Mapping
from pathlib import Path

from mulebox.common import disclaim
from mulebox.worker.executor import ExecutorError

MAX_NAMES = 512  # as the launcher counts them (crates/mulebox-slices protocol.rs)
MAX_BYTES = 512 * 1024
RUN_USER = Path("/run/user")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# What systemd gives the worker's own unit, never a job's.
_UNIT_OWN = frozenset({"INVOCATION_ID", "JOURNAL_STREAM", "NOTIFY_SOCKET", "MANAGERPID",
                       "SYSTEMD_EXEC_PID", "MAINPID", "RUNTIME_DIRECTORY", "STATE_DIRECTORY",
                       "CACHE_DIRECTORY", "LOGS_DIRECTORY", "CONFIGURATION_DIRECTORY",
                       "CREDENTIALS_DIRECTORY", "EXIT_CODE", "EXIT_STATUS", "SERVICE_RESULT",
                       "MEMORY_PRESSURE_WATCH", "MEMORY_PRESSURE_WRITE",
                       disclaim.SERVICE_ENV})
_UNIT_OWN_PREFIXES = ("LISTEN_", "WATCHDOG_", "MONITOR_", "TRIGGER_")


def _inherited(environ: Mapping[str, str]) -> dict[str, str]:
    out = {}
    for name, value in environ.items():
        if name in _UNIT_OWN or name.startswith(_UNIT_OWN_PREFIXES) or not _NAME.fullmatch(name):
            continue
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            continue  # the launcher reads UTF-8 only; a value of the worker's own is left out
        if "\0" not in value:
            out[name] = value
    return out


def _account(uid: int) -> dict[str, str]:
    try:
        entry = pwd.getpwuid(uid)
    except KeyError:
        return {}
    return {"HOME": entry.pw_dir, "USER": entry.pw_name, "LOGNAME": entry.pw_name,
            "SHELL": entry.pw_shell or "/bin/sh"}


def _session(uid: int, run_user: Path) -> dict[str, str]:
    runtime = run_user / str(uid)
    if not runtime.is_dir():
        return {}
    found = {"XDG_RUNTIME_DIR": str(runtime)}
    if (runtime / "bus").exists():
        found["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    return found


def job_environment(job_env: Mapping[str, str], environ: Mapping[str, str] = os.environ,
                    uid: int | None = None, run_user: Path = RUN_USER) -> dict[str, str]:
    """Everything the job's unit gets, in the order of this module's note."""
    uid = os.getuid() if uid is None else uid
    env = {**_account(uid), **_session(uid, run_user), **_inherited(environ)}
    for name, value in job_env.items():
        if not _NAME.fullmatch(name) or "\0" in value:
            raise ExecutorError(f"invalid environment variable {name!r}")
        env[name] = value
    return env


def encode(env: Mapping[str, str]) -> bytes:
    """`NAME=value` entries each ended by a NUL, checked as the launcher will check them."""
    if len(env) > MAX_NAMES:
        raise ExecutorError(f"the job's environment has {len(env)} names; at most {MAX_NAMES}")
    try:
        data = b"".join(f"{name}={value}".encode("utf-8") + b"\0" for name, value in env.items())
    except UnicodeEncodeError as exc:
        raise ExecutorError(f"the job's environment is not UTF-8: {exc}") from exc
    if len(data) > MAX_BYTES:
        raise ExecutorError(f"the job's environment is {len(data)} bytes; at most {MAX_BYTES}")
    return data


def sealed_memfd(data: bytes) -> int:
    """A memfd holding `data`, at its start, with every seal; the caller closes it. Linux only."""
    import fcntl

    fd = os.memfd_create("mulebox-env", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.lseek(fd, 0, os.SEEK_SET)
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                    | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
    except BaseException:
        os.close(fd)
        raise
    return fd
