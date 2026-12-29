"""The small picture at a menu row's end (option B of design-system/m31/tray-2.html), one place for every
desktop: an open ring is an estimate from the job's usual time, a filled pie a count the job itself
reported, a dashed ring neither. They go in eighths, and only a runner's own total fills one. Each
name is a drawing of tools/tray_icons.py; the words beside it always say the same."""

from __future__ import annotations

from typing import Any

from mulebox.client.bar import words
from mulebox.common.status import number

PARTS = 8
UNKNOWN, WAITING, PASSED, FAILED, STOPPED = (
    "circle-dashed", "clock", "circle-check", "circle-x", "circle-slash")
NEEDS = {"failed": FAILED, "ask": "bot", "paused": "pause"}
# What a row does, always the same drawing for one thing; grey, as colour is for how something is.
BOARD, STOP, MORE, HOLD, GO, HIDE, TYPED, AGAIN, OFF = (
    "layout-dashboard", "circle-stop", "ellipsis", "pause", "play", "eye-off", "terminal", "rotate-cw", "power")
HISTORY = "history"
RELAY = "route"
RINGS = [f"ring-{part}" for part in range(PARTS)]
PIES = [f"pie-{part}" for part in range(PARTS + 1)]
ALL = [*NEEDS.values(), BOARD, STOP, MORE, GO, HIDE, TYPED, AGAIN, OFF, HISTORY, RELAY, PASSED, STOPPED, UNKNOWN, WAITING, *RINGS, *PIES]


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


def upgrade(said: dict[str, Any], now: float) -> int | None:
    """How many eighths of the icon's logo an upgrade fills; None while there is none."""
    job = words.upgrading(said)
    if job is None:
        return None
    ran = 0.0 if job["started_at"] is None else (said["at"] if said["old"] else now) - job["started_at"]
    return _part(ran, number(job["usual_s"]) or 0, PARTS - 1)


def result(job: dict[str, Any]) -> str:
    """How a job ended; one that was cancelled or lost neither passed nor failed. Never no picture, as a
    row that loses its own while the menu is open would be drawn anew under the pointer."""
    if job["outcome"] == "passed":
        return PASSED
    return FAILED if job["outcome"] in ("failed", "timed_out", "stopped") else STOPPED
