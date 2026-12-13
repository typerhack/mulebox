"""A node's settings that can be changed from afar: `slots`, `priority`, `dev`, the owner's
reserve and the storage
settings of common/storage_policy.py (design.md, Node settings). The rules live here once, for node.toml's reader, the coordinator and the worker.

- `slots`: 1 to 64 jobs at once.
- `priority`: `preferred`, `normal` (the default) or `fallback`; a node takes a job only when no
  node ranked above it could take it now (coordinator/node_choice.py).
- `dev`: a node in dev mode, being set up or tried out, takes only the jobs sent to it by name:
  `--on <node>`, its own GitHub runners' slots and its own upgrade (coordinator/queue.py). No
  other node waits for it. Off by default; `mulebox setup --dev` starts a node with it on.
- `keep_cores`, `keep_memory`: cores and memory the node keeps for its owner, left out of the
  budget sized jobs share (common/job_size.py); 0 by default.
- `boosts`: how many boosted jobs may run at once, 1 (the default) up to the node's slots
  (M16.16): past it, boosting a running job takes the boost from the oldest other; under it, a
  waiting boosted job starts beside the running ones (coordinator/boosts.py).
- `suggest_slots`: about 4 cores and 6 GB of memory a job, at least 1. Shown beside the value,
  never applied by itself.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import job_size, storage_policy, units
MIN_SLOTS, MAX_SLOTS = 1, 64
PRIORITIES = ("preferred", "normal", "fallback")  # best first
DEFAULT_PRIORITY = "normal"
RESERVE = ("keep_cores", "keep_memory")  # room kept for the node's owner (common/job_size.py)
EDITABLE = ("slots", "priority", "dev", "boosts", *RESERVE, *storage_policy.FIELDS)
# For a report from before a setting.
DEFAULTS = {"priority": DEFAULT_PRIORITY, "dev": False, "boosts": 1, "keep_cores": 0, "keep_memory": "0GB",
            **storage_policy.DEFAULTS}
CORES_PER_JOB = 4
GB_PER_JOB = 6
GB = 1_000_000_000  # decimal, as every size shown (common/units.py)


def rank(priority: str | None) -> int:
    """Higher is preferred; an unknown or missing value counts as `normal`."""
    name = priority if priority in PRIORITIES else DEFAULT_PRIORITY
    return len(PRIORITIES) - PRIORITIES.index(name)


def check_slots(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"slots must be a whole number, got {value!r}")
    if not MIN_SLOTS <= value <= MAX_SLOTS:
        raise ValueError(f"slots must be from {MIN_SLOTS} to {MAX_SLOTS}, got {value}")
    return value


def check_priority(value: Any) -> str:
    if value not in PRIORITIES:
        raise ValueError(f"priority must be one of {', '.join(PRIORITIES)}, got {value!r}")
    return value


def check_boosts(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"boosts must be a whole number, got {value!r}")
    if not MIN_SLOTS <= value <= MAX_SLOTS:
        raise ValueError(f"boosts must be from {MIN_SLOTS} to the node's slots, got {value}")
    return value


def check_dev(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"dev must be true or false, got {value!r}")
    return value


def checked(changes: Any) -> dict[str, Any]:
    """Only the editable settings, each valid; ValueError naming the first that is not."""
    if not isinstance(changes, dict):
        raise ValueError("settings must be a mapping")
    unknown = sorted(set(changes) - set(EDITABLE))
    if unknown:
        raise ValueError(f"{unknown[0]!r} cannot be changed from afar; only "
                         f"{', '.join(EDITABLE)} can (the rest is in the node's node.toml)")
    out: dict[str, Any] = {}
    if "slots" in changes:
        out["slots"] = check_slots(changes["slots"])
    if "priority" in changes:
        out["priority"] = check_priority(changes["priority"])
    if "dev" in changes:
        out["dev"] = check_dev(changes["dev"])
    if "boosts" in changes:
        out["boosts"] = check_boosts(changes["boosts"])
        if "slots" in out and out["boosts"] > out["slots"]:
            raise ValueError(f"boosts must be at most the node's slots ({out['slots']}), "
                             f"got {out['boosts']}")
    if "keep_cores" in changes:
        out["keep_cores"] = job_size.check_keep_cores(changes["keep_cores"])
    if "keep_memory" in changes:
        out["keep_memory"] = job_size.check_keep_memory(changes["keep_memory"])
    for name in storage_policy.FIELDS:
        if name in changes:
            out[name] = storage_policy.check(name, changes[name])
    return out


def suggest_slots(cores: int | None, memory_bytes: int | None) -> dict[str, Any] | None:
    """`{slots, reason}` from a machine's logical cores and memory, or None without both."""
    if not cores or not memory_bytes:
        return None
    memory_gb = memory_bytes / GB
    slots = max(MIN_SLOTS, min(cores // CORES_PER_JOB, int(memory_gb // GB_PER_JOB), MAX_SLOTS))
    return {"slots": slots,
            "reason": f"{cores} cores and {units.size(memory_bytes)} of memory, at about "
                      f"{CORES_PER_JOB} cores and {GB_PER_JOB} GB a job"}
