"""`shards:` on a job: named groups that run side by side as jobs of their own and come back as
one result (docs/design.md, One job across slots).

    jobs:
      test:
        shards:
          unit: pytest tests/unit
          api: pytest tests/api

Each shard is sent as a job named `<job>:<shard>`, with the group's id and, for every shard but
the first, a folder of its own on the node (`folder`). The first shard uses the branch's folder,
so a group of two costs one folder more than a plain job.
"""

from __future__ import annotations

import re

from mulebox.common.config_reader import Reader
from mulebox.common.ids import is_valid_id, new_id

KEY = "shards"
MIN_SHARDS, MAX_SHARDS = 2, 16
SEPARATOR = ":"  # `test:unit`, a shard's job name
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,19}")
GROUP_PREFIX = "grp"

Shards = tuple[tuple[str, str], ...]  # (name, command), in the file's order


def name_problem(name: object) -> str | None:
    """Why `name` cannot name a shard, or None."""
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        return "names must be 1 to 20 lowercase letters, digits and '-', starting with a letter or digit"
    return None


def from_config(entry: Reader) -> Shards:
    """The job's `shards:`, or () when it has none."""
    if KEY not in entry.data:
        return ()
    table = entry.table(KEY)
    found = []
    for name in table.data:
        if problem := name_problem(name):
            table.fail_at(entry.prefix + KEY, f"{problem}, got {name!r}")
        found.append((name, table.text(name)))
    if not MIN_SHARDS <= len(found) <= MAX_SHARDS:
        entry.fail(KEY, f"must name {MIN_SHARDS} to {MAX_SHARDS} shards, got {len(found)}")
    return tuple(found)


def joined(shards: Shards) -> str:
    """The shards as one script, one after another, for anything that reads the job as a single
    command (the contract, `doctor`): run that way, it does what the shards do, only slower."""
    return "\n".join(command for _, command in shards)


def job_name(job: str, shard: str) -> str:
    return f"{job}{SEPARATOR}{shard}"


def folder_of(shards: Shards, shard: str) -> str | None:
    """The folder a shard runs in on a node: None, the branch's own, for the first."""
    return None if shards and shards[0][0] == shard else shard


def new_group() -> str:
    return new_id(GROUP_PREFIX)


def is_group_id(value: object) -> bool:
    return isinstance(value, str) and is_valid_id(value, GROUP_PREFIX)
