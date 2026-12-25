"""The files each full check sent, kept on this dev machine (M34.10, design.md, Testing only what
changed), so a related run can count the change from the branch's last full run.

Only a job that another one `narrows` is kept, whole and by name: no `--from-stage`, no
`--fewer-tests`, no shard. A record holds paths, git modes and git object ids, never a file's content,
in a folder only the owner reads. The node cannot do this: about half of all full checks run on files
that are no commit, and it keeps no list of them. What a record is worth is the node's word: `latest`
asks how that job ended. A record that cannot be written or read is as if there were none.
"""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import json
import os
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Outcome

FOLDER = "~/.mulebox/full-runs"
KEEP = 3  # per job and branch: the newest may be cancelled, or still run
KEEP_S = 30 * 86400.0
_SUFFIX = ".json.gz"

Entries = dict[str, tuple[str, str]]  # path -> (git mode, git object id)


@dataclass(frozen=True)
class FullRun:
    job_id: str
    passed: bool
    files: Entries


def _folder() -> Path:
    return Path(os.path.expanduser(FOLDER))


def _key(project: str, job: str, branch: str) -> str:
    return hashlib.sha256("\0".join((project, job, branch)).encode(
        "utf-8", errors="surrogateescape")).hexdigest()[:16]


def _newest_first(pattern: str) -> list[Path]:
    """The records still in date; one another agent removes meanwhile is passed over."""
    found = []
    for path in _folder().glob(pattern):
        with contextlib.suppress(FileNotFoundError):
            found.append((path.stat().st_mtime, path))
    return [path for at, path in sorted(found, reverse=True) if at > time.time() - KEEP_S]


def _drop_old() -> None:
    for path in _folder().glob("*"):
        with contextlib.suppress(FileNotFoundError):
            if path.stat().st_mtime < time.time() - KEEP_S:
                path.unlink()


def narrowed_by(project: Any, job: str) -> str | None:
    """The job of the project that narrows `job`, if one does."""
    return next((name for name, options in project.job_options.items()
                 if options.narrows == job), None)


def remember(project: Any, job: str, branch: str, job_id: str, files: Entries) -> None:
    related = narrowed_by(project, job)
    if related is None or branch in ("", "HEAD") or not files or not job_id.isascii() \
            or not job_id.replace("-", "").isalnum():
        return
    key = _key(project.project, job, branch)
    data = json.dumps({"related": related, "files": files}).encode()
    try:
        folder = _folder()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / f"{key}-{job_id}{_SUFFIX}"
        half = path.with_suffix(f".{os.getpid()}")
        with os.fdopen(os.open(half, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as out:
            out.write(gzip.compress(data, 1))
        os.replace(half, path)
        for old in _newest_first(f"{key}-*{_SUFFIX}")[KEEP:]:
            old.unlink(missing_ok=True)
        _drop_old()
    except OSError:
        return  # the next related run counts from the merge base, as without a record


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(gzip.decompress(path.read_bytes()))
        return {"related": str(data["related"]),
                "files": {str(name): (str(mode), str(oid))
                          for name, (mode, oid) in data["files"].items()}}
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError):
        return None


def tested(result: dict[str, Any]) -> bool:
    """Whether a job's end says something about its files: it passed, or it failed after some of
    its tests ran. One that failed before (its setup, lint ahead of the tests) tested nothing."""
    if result.get("state", "finished") != "finished":
        return False
    if result.get("outcome") == Outcome.PASSED:
        return True
    ran = (result.get("tests") or {}).get("ran")
    return (result.get("outcome") == Outcome.FAILED and result.get("exit_code") is not None
            and isinstance(ran, int) and ran > 0)


def latest(project: str, job: str, branch: str, ask: Callable[[str], dict[str, Any]]
           ) -> FullRun | None:
    """The branch's newest full run that tested its files; `ask` gives a job's state from the node."""
    if branch in ("", "HEAD"):
        return None
    key = _key(project, job, branch)
    try:
        _drop_old()
        paths = _newest_first(f"{key}-*{_SUFFIX}")
    except OSError:
        return None
    for path in paths:
        job_id = path.name[len(key) + 1:-len(_SUFFIX)]
        try:
            result = ask(job_id)
        except MuleboxError:
            continue  # the node does not know it any more, or cannot say
        if tested(result) and (found := _read(path)) is not None:
            return FullRun(job_id, result["outcome"] == Outcome.PASSED, found["files"])
    return None


def after_failure(job_id: str, result: dict[str, Any]) -> str | None:
    """What to run next, for a full check of this machine that failed on its files."""
    if not tested(result) or result.get("outcome") == Outcome.PASSED:
        return None
    try:
        path = next(_folder().glob(f"*-{job_id}{_SUFFIX}"), None)
    except (OSError, ValueError):
        return None
    found = _read(path) if path is not None else None
    if found is None:
        return None
    return (f"once fixed, `mulebox check {found['related']}` runs only the tests your fix reaches, "
            "counted from this run; the full job once more when you are done")
