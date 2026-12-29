"""mulebox's own processes on this machine, from one `ps` listing: what they are, whose, and the
memory they hold. A process counts by the program it runs, never by a word somewhere in its line:
mulebox itself, its Rust programs, a runner in this node's runners folder, the Mac icon's script.

The memory is resident memory, in which what processes share is counted in each, so a sum is a
little too high, never too low."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any

from mulebox.common import command
from mulebox.common.errors import MuleboxError

PROGRAMS = {"mulebox-tray": "the bar icon", "mulebox-link": "the session through the relay",
            "mulebox-gateway": "mulebox-gateway", "mulebox-slices": "mulebox-slices",
            "mulebox-relay": "mulebox-relay"}
SYSTEM = frozenset({"mulebox-gateway", "mulebox-slices", "mulebox-relay"})  # root's to stop
FEED = "the feed of a desktop's bar"
NAMES = {("worker", "serve"): "worker", ("coordinator", "serve"): "coordinator",
         ("dashboard", "serve"): "dashboard", ("dashboard", "serve-away"): "the dashboard from away",
         ("status", "--bar"): FEED}
OPEN = ("dashboard", "open")
_PYTHON = re.compile(r"python[0-9.]*$", re.I)
TIMEOUT_S = 10


@dataclass(frozen=True)
class Process:
    pid: int
    uid: int
    memory: int  # bytes
    what: str
    words: tuple[str, ...] = ()  # of a `mulebox` command, after its name

    @property
    def system(self) -> bool:
        return self.what in SYSTEM

    def as_json(self) -> dict[str, Any]:
        return {"pid": self.pid, "what": self.what, "memory": self.memory, "system": self.system}


def _own(words: list[str]) -> list[str] | None:
    """What follows `mulebox` in a command line that runs it; None for any other program."""
    if PurePath(words[0]).name == "mulebox":
        return words[1:]
    if _PYTHON.search(PurePath(words[0]).name) and len(words) > 1:
        rest = [w for w in words[1:]]
        while rest and rest[0] in ("-I", "-u", "-E", "-s"):
            rest = rest[1:]
        if rest[:2] == ["-m", "mulebox"]:
            return rest[2:]
        if rest and PurePath(rest[0]).name == "mulebox":
            return rest[1:]
    return None


def _named(line: str, runners: str | None, home: Path) -> tuple[str, tuple[str, ...]] | None:
    words = line.split()
    if not words:
        return None
    if (own := _own(words)) is not None:
        return NAMES.get(tuple(own[:2]), " ".join(["mulebox", *own[:2]])), tuple(own)
    if (name := PurePath(words[0]).name) in PROGRAMS:
        return PROGRAMS[name], ()
    if f"{home}/.mulebox/tray/" in line and name in ("osascript", "mulebox"):
        return PROGRAMS["mulebox-tray"], ()
    if runners and f"{runners}/" in line:
        first = line.split(f"{runners}/", 1)[1].split("/", 1)[0].split()[0]
        return f"GitHub runner {first}", ()
    return None


def listing(runners: Path | None = None, home: Path | None = None,
            run: command.Runner | None = None, skip: Iterable[int] = ()) -> list[Process]:
    """This user's and root's; empty when `ps` cannot say. This very command is left out."""
    try:
        done = (run or (lambda argv: command.run(argv, timeout_s=TIMEOUT_S)))(
            ["ps", "-axww", "-o", "pid=,uid=,rss=,command="])
    except MuleboxError:
        return []
    mine, out = {os.getpid(), os.getppid(), *skip}, []
    for line in (done.stdout or "").splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4 or not all(p.isdigit() for p in parts[:3]):
            continue
        pid, uid, kib = (int(p) for p in parts[:3])
        found = _named(parts[3], str(runners) if runners else None, home or Path.home())
        if found is None or pid in mine:
            continue
        process = Process(pid, uid, kib * 1024, *found)
        if uid == os.getuid() or process.system:
            out.append(process)
    return out
