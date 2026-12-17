"""Slices on a node, as the coordinator, the client and the dashboard hear of them (design.md, A
boost that reaches every part of a job, M16.14).

A worker whose jobs each run in a slice of their own under `mulebox.slice` (the root service
mulebox-slices, worker/slices_client.py) announces `CAPABILITY`, and says in its machine report
how slices stand (`slices`: `setting`, `state`, `why`, `version`, `weight`). A running job's
activity says how far a boost reaches (`boost_reach`): `full` when the job's slice holds all of
it, `partial` with `boost_outside` the count of its containers outside that slice, `best-effort`
without a slice (slices off, no service, a macOS node), where a boost raises each part where it
sits, as before.
"""

from __future__ import annotations

from typing import Any

CAPABILITY = "job-slices"
PARENT = "mulebox.slice"
FULL, PARTIAL, BEST_EFFORT = "full", "partial", "best-effort"
REACHES = (FULL, PARTIAL, BEST_EFFORT)
ON, OFF, UNAVAILABLE = "on", "off", "unavailable"


def slice_name(slot: str) -> str:
    """A job slot's slice, a direct child of `mulebox.slice` (crates/mulebox-slices names.rs):
    systemd reads every dash in a slice's name as a level, so the slot is a bare ULID."""
    return f"mulebox-{slot}.slice"


def _escaped(text: str) -> str:
    """systemd's escaping of a unit name's part, for what a runner's name may hold."""
    return text.replace("-", "\\x2d")


def runner_slice_name(runner: str) -> str:
    """A listening runner's permanent slice, one level under `mulebox.slice` (names.rs)."""
    return f"mulebox-{_escaped(f'runner-{runner}')}.slice"


def listen_unit(runner: str) -> str:
    """A listening runner's system unit in that slice."""
    return f"mulebox-listen-{_escaped(runner)}.service"


def run_unit(slot: str) -> str:
    """A `jit` or `--once` round's system unit in the slot of its grant."""
    return f"mulebox-run-{slot}.service"


def reach(outside: Any) -> str:
    """`boost_reach` from the count of the job's containers outside its slice; None (no slice,
    or not read) is best-effort."""
    if not isinstance(outside, int) or isinstance(outside, bool) or outside < 0:
        return BEST_EFFORT
    return FULL if outside == 0 else PARTIAL


def reach_fields(activity: dict[str, Any]) -> dict[str, Any]:
    """`boost_reach` and `boost_outside` of a job's reported activity, each null when absent or
    not one (an older worker sends neither)."""
    reach_ = activity.get("boost_reach")
    count = activity.get("boost_outside")
    ok = isinstance(count, int) and not isinstance(count, bool) and count >= 0
    return {"boost_reach": reach_ if reach_ in REACHES else None,
            "boost_outside": count if ok else None}


def report(setting: bool, state: str, weight: int, why: str | None = None,
           version: str | None = None) -> dict[str, Any]:
    """The `slices` field of a worker's machine report; `why` only when unavailable."""
    return {"setting": bool(setting), "state": state,
            "why": why if state == UNAVAILABLE else None, "version": version, "weight": weight}


def clean(value: Any) -> dict[str, Any] | None:
    """A reported `slices` field with exactly its keys and their types, or None when absent or
    not one (an older worker sends none)."""
    if not isinstance(value, dict):
        return None
    state, weight = value.get("state"), value.get("weight")
    why, version = value.get("why"), value.get("version")
    if state not in (ON, OFF, UNAVAILABLE) or not isinstance(value.get("setting"), bool):
        return None
    if isinstance(weight, bool) or not isinstance(weight, int):
        return None
    return {"setting": value["setting"], "state": state,
            "why": why[:200] if isinstance(why, str) else None,
            "version": version[:64] if isinstance(version, str) else None, "weight": weight}
