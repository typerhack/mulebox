"""What an agent's session knows of mulebox's rules, so that the CLI itself tells it what is new.

A running agent keeps the rules it read at its start: it missed new commands and met problems long
fixed. So this dev machine remembers, per agent session (actor.py), which contract schema it last
read, and a job command ends with one line on stderr when the session never read the contract, or
read an older one. The same way it hears, once per version, that this mulebox is older than
the node's. Nothing is said to a person, who has no session.

A subagent has its parent's session id, and nothing in its environment tells the two apart, so
its parent's reading counts for it; the project's own rules tell it to read the contract itself.

One small file, `~/.mulebox/sessions.json`, written by rename under a lock that is never waited for
long. It is only a reminder: whatever goes wrong here costs a line, never a command.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any, TextIO

from mulebox.client import actor, contract, report
from mulebox.common import upgrade
from mulebox.common.versions import compare
from mulebox.version import get_version

FILE = "~/.mulebox/sessions.json"
KEEP_S = 30 * 86400.0
AGAIN_S = 30 * 60.0  # the rules changed and it still did not read them: said again after this
LOCK_TRIES, LOCK_WAIT_S = 5, 0.01
FIRST = "run `mulebox contract` first: this project's jobs and rules for agents"
CHANGED = ("mulebox's rules changed since you read them: `mulebox contract --new` prints what "
           "is new")

Entry = dict[str, Any]  # at, schema (the last read), told (when), told_schema, told_node
_node_version: str | None = None  # what a reply of this command said


def saw_node(version: Any) -> None:
    """The node's mulebox, from a reply; a node that does not say it is not compared."""
    global _node_version
    if isinstance(version, str):
        _node_version = version


def _path() -> Path:
    return Path(os.path.expanduser(FILE))


def _load(path: Path) -> dict[str, Entry]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


@contextlib.contextmanager
def _locked(path: Path) -> Iterator[bool]:
    """Whether this process holds the file; another that does is waited for only a moment."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w", encoding="utf-8") as lock:
        mine = False
        for _ in range(LOCK_TRIES):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                mine = True
                break
            except OSError:
                time.sleep(LOCK_WAIT_S)
        yield mine


def _change(session: str, now: float, change: Callable[[Entry], None]) -> bool:
    """Apply `change` to the session's entry, and drop the old ones; whether it was kept."""
    path = _path()
    try:
        with _locked(path) as mine:
            if not mine:
                return False
            entries = {name: entry for name, entry in _load(path).items()
                       if _number(entry.get("at")) > now - KEEP_S}
            entry = entries.setdefault(session, {})
            change(entry)
            entry["at"] = now
            half = path.with_suffix(f".{os.getpid()}")
            half.write_text(json.dumps(entries), encoding="utf-8")
            os.replace(half, path)
            return True
    except (OSError, TypeError, ValueError):
        return False


def _number(value: Any) -> float:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def last_read(env: Mapping[str, str] | None = None) -> int | None:
    """The schema this session last read; None for no session, or one that read nothing."""
    session = actor.session(os.environ if env is None else env)
    schema = _load(_path()).get(session, {}).get("schema") if session else None
    return schema if isinstance(schema, int) else None


def was_read(env: Mapping[str, str] | None = None, now: float | None = None) -> None:
    """This session read the rules as they are now."""
    if session := actor.session(os.environ if env is None else env):
        _change(session, time.time() if now is None else now,
                lambda entry: entry.update(schema=contract.SCHEMA))


def _rules_line(entry: Entry, now: float) -> str | None:
    """What to say of the rules, noted in `entry` as said."""
    read = entry.get("schema")
    if isinstance(read, int):
        said = entry.get("told_schema") == contract.SCHEMA
        if read >= contract.SCHEMA or (said and now - _number(entry.get("told")) < AGAIN_S):
            return None
    elif "told" in entry:
        return None
    entry.update(told=now, told_schema=contract.SCHEMA)
    return CHANGED if isinstance(read, int) else FIRST


def _node_line(entry: Entry) -> str | None:
    """This mulebox is older than the node's: for the user, once per version of the node."""
    here = get_version()
    if compare(here, _node_version) != -1 or entry.get("told_node") == _node_version:
        return None
    entry["told_node"] = _node_version
    return (f"tell your user: this mulebox ({here}) is older than the node's ({_node_version}); "
            f"to upgrade it: {upgrade.command()}")


def _lines(entry: Entry, now: float) -> list[str]:
    return [line for line in (_rules_line(entry, now), _node_line(entry)) if line]


def tell(err: TextIO, env: Mapping[str, str] | None = None, now: float | None = None) -> None:
    """The end of a job command: what this session does not know yet, each once."""
    session = actor.session(os.environ if env is None else env)
    if not session:
        return
    now = time.time() if now is None else now
    if not _lines(dict(_load(_path()).get(session, {})), now):
        return  # the common case: one small read, no lock
    lines: list[str] = []
    if _change(session, now, lambda entry: lines.extend(_lines(entry, now))):
        for line in lines:  # not kept: silent, else every command would say it
            report.status(err, line)
