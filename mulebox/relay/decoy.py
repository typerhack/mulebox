"""A decoy beside the relay's state (design.md, A decoy on the VPS): a file only root reads, with a
device token that no device has. Whoever shows it at the relay took it from this VPS, and the
gateway at home, which knows its hash, then tells the owner. It has nothing real in it, and what it
looks like is for whoever breaks in: a token of a device, kept for a rainy day.

Each home has a token of its own, as the relay takes a hash from one home only. Install makes the
first with no home; `relay home add` gives it to the home it adds, its hash in one line with the
home's token. A token stays as long as its home does: across installs, uninstall without `--purge`
and a new token for the home. Removed, a home takes its decoy with it: its gateway may still list
that hash, and the relay would refuse it from the next home.

The token is made as the file is written, and is in no plan, no line said and no command: only its
hash leaves the file. The relay's folder is its user's, not root's, so everything there is taken for
that user's work: only a plain file of root's own is read, through one descriptor that follows no
link, and what was not read so is never put back. The folder itself stands in one of root's, so
nobody can put another in its place."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
from pathlib import Path

from mulebox.relay import apply, docker, inspect, paths
from mulebox.relay.errors import RelayError
from mulebox.relay.plan import Plan, Step
from mulebox.relay.system import System

FILE = "device-backup.json"
MODE = 0o600
OWNER = 0  # root's own
MOST = 65_536  # bytes: more is none of ours
TOKEN = re.compile(r"mbd1_[0-9a-f]{64}")
WHY = ("a token no device has, made as it is written and read by root alone: it lies nowhere but on this "
       "VPS, and the dashboard says when somebody uses it")


def step(plan: Plan, system: System, name: str, docker_path: str | None, image: str) -> None:
    """The step that makes the file, where there is none. Without root it cannot be seen: said, and
    done only if it is missing."""
    folder = docker.volume_folder(system, docker_path) if docker_path else paths.STATE
    try:
        if folder and _read(system.layout.at(f"{folder}/{FILE}")):
            return
        why = WHY
    except PermissionError:
        why = f"{WHY}; made only if there is none"
    if docker_path and not folder:
        why += f"; in Docker's volume {docker.VOLUME}"
    plan.steps.append(Step("decoy", f"{folder}/{FILE}" if folder else FILE, name, MODE,
                           argv=(docker_path, image) if docker_path else (), maybe=True, why=why))


def make(step: Step, system: System) -> object:
    """Carries the step out; what was there before, to put back."""
    if step.argv:
        # Docker gives a volume the image's folder, its owner and mode, only while it is empty, at
        # the first run: that run comes before the first file.
        apply.command(system, docker.tool_argv(*step.argv, "home", "list", "--json"))
    here = _place(system, step.argv[0] if step.argv else None)
    had = _plain(here)
    before = apply.Before(here, had is not None, body=had or b"", mode=MODE)
    if not _read(here):
        _write(here, f"wss://{step.text}", [{"token": _token()}])
    return before


def hashes(system: System, homes: list[str]) -> dict[str, str]:
    """Each home's hash, for its gateway; a home with none yet is given one. Empty where there is no
    file: the relay was installed before mulebox made one, and `relay install` makes it."""
    here = _here(system)
    rows = _read(here) if here else []
    if not rows:
        return {}
    changed, found = False, {}
    for home in homes:
        row = next((r for r in rows if r.get("home") == home), None)
        if row is None:
            row = next((r for r in rows if "home" not in r), None)
            if row is None:
                rows.append(row := {"token": _token()})
            row["home"], changed = home, True
        found[home] = hashlib.sha256(row["token"].encode()).hexdigest()
    if changed:
        _write(here, _relay(here), rows)
    return found


def forget(system: System, home: str) -> None:
    """The home is gone, and its token with it. The next one gets a new one."""
    here = _here(system)
    rows = _read(here) if here else []
    if any(r.get("home") == home for r in rows):
        kept = [r for r in rows if r.get("home") != home]
        _write(here, _relay(here), kept or [{"token": _token()}])


def _token() -> str:
    return "mbd1_" + secrets.token_hex(32)


def _place(system: System, docker_path: str | None) -> Path:
    folder = docker.volume_folder(system, docker_path) if docker_path else paths.STATE
    if folder is None:
        raise RelayError(f"Docker's volume {docker.VOLUME} could not be found",
                         error_code="relay.docker", fix=docker.FIX)
    return system.layout.at(f"{folder}/{FILE}")


def _here(system: System) -> Path | None:
    record = inspect.installed(system) or {}
    try:
        return _place(system, (record.get("docker_path") or docker.DOCKERS[0])
                      if record.get("docker") else None)
    except RelayError:
        return None


def _plain(here: Path) -> bytes | None:
    """What is in it, when it is a plain file of root's that nobody else reads; else None, so that it
    is made again."""
    try:
        fd = os.open(here, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except PermissionError:
        raise
    except OSError:
        return None
    try:
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode) or found.st_mode & 0o077 or found.st_uid != OWNER:
            return None
        with os.fdopen(os.dup(fd), "rb") as file:
            return file.read(MOST)
    finally:
        os.close(fd)


def _load(here: Path) -> dict:
    try:
        value = json.loads(_plain(here) or b"{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _read(here: Path) -> list[dict]:
    rows = _load(here).get("devices")
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get("token"), str)
            and TOKEN.fullmatch(r["token"])] if isinstance(rows, list) else []


def _relay(here: Path) -> str:
    return str(_load(here).get("relay", ""))


def _write(here: Path, relay: str, rows: list[dict]) -> None:
    apply.write(here, json.dumps({"relay": relay, "devices": rows}, indent=2) + "\n", MODE)
