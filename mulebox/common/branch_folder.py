"""The folder name of a branch in a project's folder on a node (design.md, Project folders):
the branch's own name made safe for a folder, and a hash, so `a/b` and `a-b` stay apart. One
rule for the worker that makes the folders (worker/project_home.py) and the coordinator that
names them back (coordinator/storage.py).

A shard of a job other than the first runs in a folder of its own beside the branch's,
`<slug>@<shard>` (design.md, One job across slots). It belongs to its branch: it is kept,
slimmed and removed with it, so the rules compare `base(name)` with the branch's slug. A slug
never holds `@`, so the split is unambiguous.
"""

from __future__ import annotations

import hashlib
import re

NO_BRANCH = "detached"
SHARD_MARK = "@"
_NOT_A_NAME = re.compile(r"[^A-Za-z0-9._-]+")
SHARD_NAME = re.compile(r"[a-z0-9-]{1,20}")


def slug(branch: str | None) -> str:
    """A folder name for `branch`."""
    if not branch:
        return NO_BRANCH
    name = _NOT_A_NAME.sub("-", branch).strip("-.") or "branch"
    return f"{name[:60]}-{hashlib.sha256(branch.encode()).hexdigest()[:8]}"


def folder(branch: str | None, shard: str | None = None) -> str:
    """The folder name a job of `branch` runs in: the branch's own, or for `shard` (a claim's
    `folder`) one beside it. A shard name of any other shape is refused, as it becomes a path."""
    if shard is None:
        return slug(branch)
    if not isinstance(shard, str) or not SHARD_NAME.fullmatch(shard):
        raise ValueError(f"not a shard name: {shard!r}")
    return f"{slug(branch)}{SHARD_MARK}{shard}"


def base(name: str) -> str:
    """The branch's folder name for a folder name, a shard's or the branch's own."""
    return name.split(SHARD_MARK, 1)[0]


def shard_of(name: str) -> str | None:
    """The shard a folder name is for, or None for a branch's own folder."""
    return name.split(SHARD_MARK, 1)[1] if SHARD_MARK in name else None
