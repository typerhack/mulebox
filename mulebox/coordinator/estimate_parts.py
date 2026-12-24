"""What the start estimate plays the line with (estimate_play.py, start_estimate.py): nodes and
their slots, folders, light places, and where a row may go."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any

from mulebox.common import job_size
from mulebox.common.job_size import Budget, Size
from mulebox.coordinator import estimate_room, estimate_where, groups, placement

MAX_UNKNOWN = 3  # job ids named in `unknown_ahead`
Held = set[str] | frozenset[str]  # projects paused or held: their jobs start only when let go


@dataclass
class Slot:
    free_at: float | None  # None: when it comes free is not known
    blocker: str | None = None  # the job it waits for when that is not known
    size: Size | None = None  # the size of the job holding it, None for a slot's share
    late: str | None = None  # its job, past its usual length: free at any moment, not yet


@dataclass
class Node:
    name: str
    offers: frozenset[str]
    slots: list[Slot]
    dev: bool = False  # takes only the jobs sent to it
    budget: Budget | None = None  # its size, when it reported one (sizes.py)
    floor: float = 0.0  # no row starts here before the last one placed (estimate_room.py)
    projects: frozenset[str] | None = None  # the only ones a node in another place may run
    out: bool = False  # resting, paused, or silent too long for a job to be left to it
    wait_s: float = placement.FAR_WAIT_S  # how long a row is left to those before it
    before: frozenset[str] | None = None  # the nodes a row is left to first; None: home's, if far
    floor_by: str | None = None  # the row whose start is not known, when `floor` is infinite
    # Until when a boosted job, an upgrade or a hold has the node to itself: no light place either.
    whole: Slot = field(default_factory=lambda: Slot(-math.inf))

    def copy(self) -> Node:
        return replace(self, slots=[replace(s) for s in self.slots], whole=replace(self.whole))


@dataclass
class Guess:
    start: float | None = None
    end: float | None = None
    unknown_ahead: list[str] = field(default_factory=list)
    why_none: str | None = None  # paused, no node
    node: str | None = None  # where it would most likely run
    after: str | None = None  # the job in its folder, when it is that one's end it waits for
    late: str | None = None  # the job past its usual length whose slot it waits for

    def body(self, now: float) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.start is not None:
            out["start_s"] = round(max(0.0, self.start - now))
        if self.end is not None:
            out["end_s"] = round(max(0.0, self.end - now))
        if self.after:
            out["after"] = self.after
        if self.late:
            out["late"] = self.late
        if self.unknown_ahead:
            out["unknown_ahead"] = self.unknown_ahead[:MAX_UNKNOWN]
        if self.why_none:
            out["none"] = self.why_none
        return out


@dataclass(frozen=True)
class Folder:
    """A folder a job holds (groups.py), or will before the row that asks."""
    job_id: str
    free_at: float | None  # None: when is not known
    blocker: str | None = None  # the job that makes it unknown
    late: bool = False  # its job ran past its usual length: it may end at any moment


Folders = dict[groups.FolderKey, Folder]


@dataclass
class Light:
    """The nodes' light places (estimate_light.py): when each is free (None: not known) and who is
    in it, and the places each light row could take."""
    free: dict[str, tuple[float | None, str | None]] = field(default_factory=dict)
    able: dict[str, list[str]] = field(default_factory=dict)

    def copy(self) -> Light:
        return Light(dict(self.free), self.able)


@dataclass
class Plan:
    """Where and when a row would start as things stand."""
    start: float | None
    blockers: list[str]
    node: Node | None = None
    slot: Slot | None = None
    place: str | None = None  # the node whose light place it takes, not a slot
    after: str | None = None  # Guess.after
    late: str | None = None  # Guess.late

    @property
    def at(self) -> float:
        return math.inf if self.start is None else self.start


def nodes_for(row: dict[str, Any], nodes: list[Node]) -> list[Node]:
    pinned = row.get("pinned_worker")
    if row["kind"] != "job" or pinned:
        return [n for n in nodes if n.name == pinned
                and (row["kind"] != "job" or set(row["needs"]) <= n.offers)]
    return [n for n in nodes if not n.dev and set(row["needs"]) <= n.offers
            and (n.projects is None or row["project"] in n.projects)]


def _placed(fit: list[Node], row: dict[str, Any], now: float
            ) -> tuple[Node, Slot, float | None, list[str]] | None:
    """Where and when the row's size fits first among `fit` (estimate_room.py)."""
    found = earliest(fit)
    return None if found is None else estimate_room.place(fit, *found, row, now)


def sent_to(fit: list[Node], row: dict[str, Any], now: float) -> tuple[list[Node], float]:
    """`fit` as the order of nodes narrows it, with the time they take the row (estimate_where)."""
    if row["kind"] != "job" or row.get("pinned_worker") or len(fit) < 2:
        return fit, now
    return estimate_where.narrow(fit, row, lambda nodes: (
        found[2] if (found := _placed(nodes, row, now)) else None), now)


def earliest(nodes: list[Node]) -> tuple[Node, Slot] | None:
    """The slot to come free first among `nodes`; one not known only when no slot is known."""
    best: tuple[Node, Slot] | None = None
    for node in nodes:
        for slot in node.slots:
            if best is None or _sooner(slot, best[1]):
                best = (node, slot)
    return best


def _sooner(a: Slot, b: Slot) -> bool:
    if a.free_at is None:
        return False
    return b.free_at is None or a.free_at < b.free_at


def stopped(row: dict[str, Any], on_hold: Held, paused: Held) -> bool:
    """Paused itself, of a paused project, or an agent job of a held one (reservations.py)."""
    return bool(row.get("paused")) or row["project"] in paused or (
        row["kind"] == "job" and row["project"] in on_hold)


def all_free(slots: list[Slot], now: float) -> tuple[float | None, list[str]]:
    """When all of `slots` are free, or None and the jobs that make it unknown."""
    blockers = [s.blocker for s in slots if s.free_at is None and s.blocker]
    if any(s.free_at is None for s in slots):
        return None, list(dict.fromkeys(blockers))
    return max(now, *(s.free_at for s in slots if s.free_at is not None)), []


def hold(node: Node, taken: list[Slot], end: float | None, job_id: str, whole: bool,
         late: bool = False) -> None:
    """The row holds its slots to `end`; a boosted row or an upgrade keeps the node to itself.
    `late`: it runs past its usual length, so `end` is now and any moment after."""
    for slot in [*node.slots, node.whole] if whole else taken:
        if end is None:
            slot.free_at, slot.blocker, slot.late = None, job_id, None
        elif slot.free_at is not None and slot.free_at <= end:
            slot.free_at, slot.late = end, job_id if late else None


def free_now(node: Node, at: float, now: float, ending: str | None = None
             ) -> tuple[list[Slot], list[Slot]]:
    """(the slots free at `at`, those of them not free yet: their job is past its usual length, and
    is counted done only after `now`). `ending`: a job whose end is waited for anyway."""
    free = [s for s in node.slots if s.free_at is not None and s.free_at <= at]
    return free, [s for s in free if s.late and s.late != ending and at <= now]


def fits(node: Node, size: Size | None, free: list[Slot]) -> bool:
    """Whether `size` fits on the node beside the jobs in every slot but `free`."""
    return node.budget is None or job_size.fits(
        node.budget, [s.size for s in node.slots if s not in free], size)


def ready(node: Node, size: Size | None, now: float) -> bool:
    """Whether a job of `size` could start on the node now, with no job there ending first."""
    free, late = free_now(node, now, now)
    real = [s for s in free if s not in late]
    return bool(real) and fits(node, size, real)
