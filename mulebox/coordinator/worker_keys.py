"""Keys of workers on other machines, and what such a key may do (docs/install.md, More machines).

`mulebox setup <worker> --worker-of <coordinator>` makes a key on the worker and hands its public
half to `mulebox authorize-worker <name>` here. That writes one line into ~/.ssh/authorized_keys:

    command="<home>/.mulebox/bin/mulebox ssh-gate --worker <name>",restrict ssh-ed25519 AAAA... mulebox-worker:<name>

`restrict` turns off forwarding, a terminal and the like; `command=` means the key never gets a
shell: whatever it asks for, ssh runs `mulebox ssh-gate`, which reads the request from
SSH_ORIGINAL_COMMAND and allows only `mulebox rpc`, `mulebox rpc-download <job-id>` and
`mulebox rpc-upload-files <job-id> <sha256>` (a job's kept files, files.py), and over
`rpc` only the requests a worker sends (WORKER_MESSAGES). Clients keep their own keys.

This is setup, not a job: it is the one file mulebox writes outside its roots, and it only ever
replaces the line that carries its own `mulebox-worker:<name>` marker. The line's command names
the worker (`ssh-gate --worker <name>`), so the gate knows which worker a key is (principal.py);
`refresh` adds the name to lines made before that, from their marker.
"""

from __future__ import annotations

import os
import re
import shlex
import tempfile
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.common.ids import is_valid_id
from mulebox.common.protocol import MessageType

MARKER = "mulebox-worker:"
WORKER_MESSAGES = frozenset({
    MessageType.CLAIM, MessageType.JOB_UPDATE, MessageType.LOG_CHUNK, MessageType.STEPS,
    MessageType.RESULT, MessageType.HEARTBEAT, MessageType.QUEUE, MessageType.RESERVE,
    MessageType.ACQUIRE, MessageType.RELEASE, MessageType.RUNNER_JOBS, MessageType.TAKEN,
    MessageType.UPGRADE, MessageType.ORDER_DONE,
})
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
_KEY_TYPES = ("ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
              "ecdsa-sha2-nistp521", "ssh-rsa")
_BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_OLD_LINE = re.compile(r'command="[^"]* ssh-gate",restrict \S+ \S+ ' + MARKER + r"(?P<name>\S+)")


class GateRefused(MuleboxError):
    """A worker key asked for something it may not do."""

    error_code = "worker.key_refused"


def gate_command(original: str | None) -> tuple[str, str | None]:
    """SSH_ORIGINAL_COMMAND -> ("rpc", None), ("rpc-download", job_id) or ("rpc-upload-files",
    "job_id sha256"); else GateRefused."""
    try:
        words = shlex.split(original or "")
    except ValueError as exc:
        raise GateRefused(f"cannot read the command: {exc}") from exc
    if not words or Path(words[0]).name != "mulebox":
        raise GateRefused("a worker key runs only mulebox")
    if words[1:] == ["rpc"]:
        return "rpc", None
    if len(words) == 3 and words[1] == "rpc-download" and is_valid_id(words[2], "job"):
        return "rpc-download", words[2]
    if len(words) == 4 and words[1] == "rpc-upload-files" and is_valid_id(words[2], "job") \
            and _SHA256.fullmatch(words[3]):  # a job's kept files (files.py)
        return "rpc-upload-files", f"{words[2]} {words[3]}"
    raise GateRefused("a worker key runs only `mulebox rpc`, `mulebox rpc-download <job>` and "
                      "`mulebox rpc-upload-files <job> <sha256>`")


def key_line(name: str, public_key: str, gate: str) -> str:
    if not _NAME.fullmatch(name):
        raise GateRefused(f"bad worker name {name!r}", error_code="worker.key_invalid",
                          fix="name it with letters, digits, dots, dashes and underscores")
    parts = public_key.strip().split()
    if len(parts) < 2 or parts[0] not in _KEY_TYPES or not _BASE64.fullmatch(parts[1]) \
            or "\n" in public_key.strip():
        raise GateRefused("not one ssh public key line (ssh-ed25519 AAAA...)",
                          error_code="worker.key_invalid")
    return (f'command="{gate} ssh-gate --worker {name}",restrict {parts[0]} {parts[1]} '
            f'{MARKER}{name}')


def authorize(name: str, public_key: str, home: Path) -> Path:
    """Add the worker's key to `home`/.ssh/authorized_keys, replacing its earlier one."""
    line = key_line(name, public_key, str(home / ".mulebox" / "bin" / "mulebox"))
    folder = home / ".ssh"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / "authorized_keys"
    kept = [old for old in _lines(path) if not old.endswith(f" {MARKER}{name}")]
    _write(path, [*kept, line])
    return path


def refresh(home: Path) -> int:
    """Name the worker in every worker key line from before the gate knew it (1.61.0), from
    its marker, so the gate binds each key to its worker; the number of lines changed."""
    path = home / ".ssh" / "authorized_keys"
    lines = _lines(path)
    fixed = [_with_name(line) for line in lines]
    changed = sum(new != old for new, old in zip(fixed, lines))
    if changed:
        _write(path, fixed)
    return changed


def _with_name(line: str) -> str:
    """A worker key line with `--worker <name>` in its command; any other line as it is."""
    match = _OLD_LINE.fullmatch(line)
    if match is None or not _NAME.fullmatch(match["name"]):
        return line
    return line.replace(" ssh-gate\",", f" ssh-gate --worker {match['name']}\",", 1)


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def _write(path: Path, lines: list[str]) -> None:
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".authorized_keys.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write("".join(f"{line}\n" for line in lines))
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def deauthorize(name: str, home: Path) -> bool:
    """Take the worker's key off; False if it had none here."""
    path = home / ".ssh" / "authorized_keys"
    lines = _lines(path)
    kept = [line for line in lines if not line.endswith(f" {MARKER}{name}")]
    if len(kept) == len(lines):
        return False
    _write(path, kept)
    return True
