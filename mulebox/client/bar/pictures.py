"""The small picture at a menu row's end (option B of design-system/m31/tray-2.html), one place for every
desktop: an open ring is an estimate from the job's usual time, a filled pie a count the job itself
reported, a dashed ring neither. They go in eighths, and only a runner's own total fills one. Each
name is a drawing of tools/tray_icons.py; the words beside it always say the same."""

from __future__ import annotations

from typing import Any

from mulebox.common.status import number

PARTS = 8
UNKNOWN, WAITING, PASSED, FAILED, STOPPED = (
    "circle-dashed", "clock", "circle-check", "circle-x", "circle-slash")
NEEDS = {"failed": FAILED, "ask": "bot", "paused": "pause"}
RINGS = [f"ring-{part}" for part in range(PARTS)]
PIES = [f"pie-{part}" for part in range(PARTS + 1)]
ALL = [*NEEDS.values(), PASSED, STOPPED, UNKNOWN, WAITING, *RINGS, *PIES]


def _part(done: float, whole: float, most: int) -> int:
    """How many eighths; whatever an older node or a kept fact says, one there is a drawing for."""
    return max(0, min(most, int(done * PARTS / whole))) if whole > 0 else 0


def running(job: dict[str, Any], now: float) -> str:
    """How far a running job is, as words.running says it."""
    if count := job.get("count"):
        most = PARTS if count["source"] == "counter" else PARTS - 1
        return PIES[_part(count["done"], count["total"], most)]
    usual = number(job["usual_s"])
    if job["started_at"] is None or not usual or usual < 0:
        return UNKNOWN
    return RINGS[_part(now - job["started_at"], usual, PARTS - 1)]


def result(job: dict[str, Any]) -> str:
    """How a job ended; one that was cancelled or lost neither passed nor failed. Never no picture, as a
    row that loses its own while the menu is open would be drawn anew under the pointer."""
    if job["outcome"] == "passed":
        return PASSED
    return FAILED if job["outcome"] in ("failed", "timed_out", "stopped") else STOPPED
