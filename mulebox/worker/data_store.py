"""What a project keeps fresh on this node (design.md, Data a project keeps fresh; M16.23).

    <cache>/packages/<project>/data/.lock                  held for a moment by who changes the list
                                   /.gone-<id>/            being removed
                                   /<key>/spec.json       the command, how often, how old at most
                                          /used           its time: when a run last asked for it
                                          /failed.json    tries since the last copy, when and why
                                          /copies/<ms>/   whole copies, newest last; the older ones for their readers
                                          /incoming-<id>/ a fetch in progress
                                          /last.log       what the last fetch printed
                                          /last.json      the newest copy's size and how long it took

`<key>` is the name and a hash of the command: a changed command starts with no copy, and two branches
with different ones do not take each other's.

Beside the project's package caches, so what removes those (retiring it, `project reset --caches`,
`cache clear`) takes the copies and the schedule with them: with no spec.json nothing is fetched. A run
that asks again writes it anew. What no run asked for in UNUSED_S goes too, sooner once another command took its name.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from mulebox.common import private_file
from mulebox.common.data_config import DataSource
from mulebox.common.ids import new_id
from mulebox.common.safepath import confirm_dir, ensure_dir
from mulebox.worker import project_disk, reclaim
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths

READ_S = 4 * 3600.0  # a copy stays this long after a newer one came: a run may still read it
UNUSED_S, REPLACED_S = 14 * 86400.0, 2 * 86400.0
RETRY_S, RETRY_MOST_S = 600.0, 7200.0  # after a failure, doubled with each


@dataclass(frozen=True)
class Copy:
    path: Path
    at: float  # when its fetch ended


@dataclass(frozen=True)
class Entry:
    project: str
    source: DataSource
    folder: Path

    def copies(self) -> list[Copy]:
        """Whole copies, oldest first."""
        base = self.folder / "copies"
        try:
            names = [p.name for p in base.iterdir() if p.name.isdigit() and p.is_dir()
                     and not p.is_symlink()]
        except OSError:
            return []
        return [Copy(base / name, int(name) / 1000) for name in sorted(names, key=int)]

    def newest(self) -> Copy | None:
        return (self.copies() or [None])[-1]

    def outdated(self, now: float) -> list[Copy]:
        """Copies no run still reads: a newer one came READ_S ago."""
        found = self.copies()
        return [old for old, newer in zip(found, found[1:]) if now - newer.at >= READ_S]

    def failures(self) -> dict[str, Any]:
        """`{"tries", "at", "why"}` since the last copy, or empty."""
        try:
            said = json.loads((self.folder / "failed.json").read_text(encoding="utf-8"))
            return {"tries": int(said["tries"]), "at": float(said["at"]), "why": str(said["why"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def used_at(self) -> float:
        try:
            return (self.folder / "used").stat().st_mtime
        except OSError:
            return 0.0

    def due_at(self) -> float:
        """When the node should fetch it: a try that failed is made again, later each time."""
        copy, failed = self.newest(), self.failures()
        due = copy.at + self.source.every_s if copy else 0.0
        if failed:
            wait = min(RETRY_MOST_S, RETRY_S * 2 ** min(failed["tries"] - 1, 6))
            due = max(due, failed["at"] + wait)
        return due


def key_of(source: DataSource) -> str:
    return f"{source.name}@{hashlib.sha256(source.fetch.encode()).hexdigest()[:8]}"


def _base(paths: NodePaths, project: str) -> Path:
    return paths.packages_dir(project) / "data"


@contextmanager
def _list_lock(paths: NodePaths, project: str) -> Iterator[None]:
    """Held for a moment, never during a fetch: two runs that ask at once, a removal and a run."""
    base = ensure_dir(_base(paths, project), paths.roots)
    fd = os.open(base / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        yield


def register(paths: NodePaths, project: str, source: DataSource, now: float | None = None) -> Entry:
    """The entry, made or brought up to date, and marked as used now."""
    with _list_lock(paths, project):
        folder = ensure_dir(_base(paths, project) / key_of(source), paths.roots)
        confirm_dir(folder, paths.roots)  # a job can have put a link in its place
        text = json.dumps(asdict(source), sort_keys=True) + "\n"
        spec = folder / "spec.json"
        if spec.is_symlink() or not spec.is_file() or spec.read_text(encoding="utf-8") != text:
            private_file.write(spec, text)
        used = folder / "used"
        used.touch()
        if now is not None:
            os.utime(used, (now, now))
    return Entry(project, source, folder)


def read(paths: NodePaths, project: str, key: str) -> Entry | None:
    try:
        folder = _base(paths, project) / key
        confirm_dir(folder, paths.roots)
        source = DataSource(**json.loads((folder / "spec.json").read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001 - half made, removed meanwhile, or not ours: no entry
        return None
    return Entry(project, source, folder) if key_of(source) == key else None


def entries(paths: NodePaths) -> list[Entry]:
    """Every project's, on this node."""
    base = paths.cache / "packages"
    found = []
    for home in sorted(base.iterdir()) if base.is_dir() else ():
        data = home / "data"
        if home.is_symlink() or data.is_symlink() or not data.is_dir():
            continue
        found += [read(paths, home.name, one.name) for one in sorted(data.iterdir())]
    return [entry for entry in found if entry is not None]


def unused(found: list[Entry], now: float) -> list[Entry]:
    """Those no run needs any more."""
    last: dict[tuple[str, str], float] = {}
    for one in found:
        name = (one.project, one.source.name)
        last[name] = max(last.get(name, 0.0), one.used_at())
    return [one for one in found if now - one.used_at() > (
        UNUSED_S if one.used_at() >= last[one.project, one.source.name] else REPLACED_S)]


def remove_unused(paths: NodePaths, worker: str, now: float, docker: Docker | None = None) -> list[str]:
    """Take away what no run needs, asked again under the lock: a run may have come meanwhile."""
    gone = []
    for one in unused(entries(paths), now):
        with _list_lock(paths, one.project):
            if one in unused(entries(paths), now) and one.folder.is_dir():
                one.folder.rename(one.folder.with_name(f".gone-{new_id('job')}"))
                gone.append(f"{one.folder.name} of {one.project}")
    base = paths.cache / "packages"
    for left in base.glob("*/data/.gone-*") if base.is_dir() else ():
        remover(paths, left.parent.parent.name, worker, docker)(left)
    return gone


def remover(paths: NodePaths, project: str, worker: str,
            docker: Docker | None = None) -> Callable[[Path], None]:
    """Removes a folder of the project's data, a container root's files too."""
    def give_back(_: Path) -> None:
        reclaim.reclaim_cache(docker or Docker(), paths, project, new_id("job"), worker)

    return lambda path: project_disk.remove_path(path, paths, give_back)


def newest_of(found: list[Entry]) -> list[Entry]:
    """One per project and name: the command a run asked with last."""
    last: dict[tuple[str, str], Entry] = {}
    for one in sorted(found, key=Entry.used_at):
        last[one.project, one.source.name] = one
    return sorted(last.values(), key=lambda one: (one.project, one.source.name))


def said(entry: Entry) -> dict[str, Any]:
    """For `mulebox data list` and the coordinator (common/fresh_data.py), times as clock times."""
    copy, failed, facts = entry.newest(), entry.failures(), {}
    try:
        facts = json.loads((entry.folder / "last.json").read_text(encoding="utf-8"))
        facts = facts if copy and facts["stamp"] == int(copy.path.name) else {}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"project": entry.project, "name": entry.source.name, "key": entry.folder.name,
            "fetch": entry.source.fetch, "every_s": entry.source.every_s,
            "max_age_s": entry.source.max_age_s, "copy_at": copy.at if copy else None,
            "path": str(copy.path) if copy else None, "size": facts.get("size"),
            "took_s": facts.get("took_s"), "due_at": entry.due_at(), "used_at": entry.used_at(),
            "failed": failed or None}
