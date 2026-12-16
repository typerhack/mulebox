"""Where the node's CPU went, by kind and by control group (M16.14, docs/design.md, Usage: job
CPU that adds up).

Measured 2026-12-16: an isolated job alone on the node read 6.0 cores as job CPU while the machine
read 7.8. The code alone does not say where the rest went, so each round splits the node's CPU
in cores over the span since the last reading:

- `kinds`: `/proc/stat`'s columns. `user`, `nice` and `system` are what tasks ran; `iowait` is idle
  time with a disk read pending (counted busy by activity.py's machine figure); `irq`, `softirq`
  and `steal` are spent on no task's account, so never charged to any control group.
- `groups`: each top control group (`user.slice`, `system.slice`, `init.scope`, and
  `mulebox.slice` once there is one), from its `cpu.stat`. Read whole every round, or there is
  no split: a top group missing would put its time in `outside`.
- `outside`: task time no top group holds (kernel threads in the root group).
- `busiest`: the leaf groups that used most, such as `system.slice/docker.service` (dockerd
  carrying a container's output) beside `system.slice/docker-<id>.scope` (the container), so a
  drill names where the cores went. Found breadth-first, every LEAVES_S only, within a budget of
  groups and of time (cgroup_leaves.py), so the job loop is never held; `busiest_partial` when
  the walk was cut, `busiest_span_s` the span it covers.

Linux's unified hierarchy (cgroup v2) only: on cgroup v1, off Linux, or with a tree that cannot be
read whole, None. None for the first reading too. Never decides anything.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mulebox.common.proc import PROC, USER_HZ
from mulebox.worker import cgroup_leaves
from mulebox.worker.cgroups import ROOT, cpu_seconds

KINDS = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")
_TASKS = ("user", "nice", "system")
_SHOWN = ("user", "nice", "system", "iowait", "irq", "softirq", "steal")
BUSIEST = 8
MIN_CORES = 0.05  # a leaf under this is left out of `busiest`
MAX_SPAN_S = 60.0  # a longer span (no job ran between) gives no split, only a new start
LEAVES_S = 30.0  # the leaves are walked this often, the top groups every round
MAX_LEAF_SPAN_S = 120.0

Counts = dict[str, float]


def kinds(text: str) -> Counts | None:
    """Seconds of each kind of the whole node, from the `cpu ` line of /proc/stat."""
    for line in text.splitlines():
        name, _, rest = line.partition(" ")
        if name == "cpu":
            values = [int(v) for v in rest.split()[:len(KINDS)] if v.isdigit()]
            if len(values) < 5:
                return None
            return {kind: value / USER_HZ for kind, value in zip(KINDS, values)}
    return None


def tops(root: Path = ROOT) -> Counts | None:
    """CPU seconds of each top group, or None unless every one was read: no cgroup v2 there
    (`cgroup.controllers`), a folder that cannot be listed, or a group with no `cpu.stat`."""
    if not (root / "cgroup.controllers").is_file():
        return None
    found: Counts = {}
    try:
        with os.scandir(root) as entries:
            groups = [entry.name for entry in entries if entry.is_dir(follow_symlinks=False)]
    except OSError:
        return None
    for name in groups:
        used = cpu_seconds(root / name)
        if used is None:
            return None
        found[name] = used
    return found


def _rate(now: Counts, before: Counts, span: float) -> Counts:
    return {name: round(max(0.0, value - before[name]) / span, 2)
            for name, value in now.items() if name in before}


def split(now: tuple[Counts, Counts], before: tuple[Counts, Counts],
          span: float) -> dict[str, Any] | None:
    """Kinds and top groups in cores over `span` seconds between two readings."""
    if span <= 0:
        return None
    kinds_now = _rate(now[0], before[0], span)
    groups = _rate(now[1], before[1], span)
    tasks = sum(kinds_now.get(kind, 0.0) for kind in _TASKS)
    busy = sum(kinds_now.get(kind, 0.0) for kind in _SHOWN)
    return {"span_s": round(span, 1), "busy": round(busy, 2),
            "kinds": {kind: kinds_now[kind] for kind in _SHOWN if kind in kinds_now},
            "groups": dict(sorted(groups.items())),
            "outside": round(max(0.0, tasks - sum(groups.values())), 2)}


def busiest(now: Counts, before: Counts, span: float) -> list[dict[str, Any]]:
    leaves = _rate(now, before, span)
    found = sorted(((n, c) for n, c in leaves.items() if c >= MIN_CORES), key=lambda i: -i[1])
    return [{"group": name, "cores": cores} for name, cores in found[:BUSIEST]]


def line(found: dict[str, Any]) -> str:
    """The split in one log line."""
    kinds_text = " ".join(f"{k} {v:.2f}" for k, v in found["kinds"].items() if v)
    groups = " ".join(f"{k} {v:.2f}" for k, v in found["groups"].items() if v)
    leaves = " ".join(f"{b['group']} {b['cores']:.2f}" for b in found.get("busiest") or [])
    cut = " (walk cut short)" if found.get("busiest_partial") else ""
    return (f"cpu split over {found['span_s']:.0f} s: busy {found['busy']:.2f} cores; "
            f"kinds: {kinds_text or 'none'}; groups: {groups or 'none'}; "
            f"outside groups {found['outside']:.2f}; busiest{cut}: {leaves or 'none'}")


class CpuSplit:
    """The last split, taken when the machine meter samples (activity.py `MachineMeter`)."""

    def __init__(self, proc: Path = PROC, root: Path = ROOT,
                 leaves: Any = cgroup_leaves.walk) -> None:
        self._proc, self._root, self._walk = proc, root, leaves
        self._last: tuple[Counts, Counts] | None = None
        self._at = 0.0
        self._leaves: tuple[Counts, float] | None = None  # the last walk and when
        self._busiest: dict[str, Any] = {}
        self.value: dict[str, Any] | None = None

    def update(self, now: float) -> None:
        try:
            found = kinds((self._proc / "stat").read_text(encoding="ascii", errors="replace"))
        except OSError:
            found = None
        groups = tops(self._root) if found is not None else None
        if found is None or groups is None:
            self._last, self._leaves, self._busiest, self.value = None, None, {}, None
            return
        last = self._last
        fresh = last is not None and 0 < now - self._at <= MAX_SPAN_S
        self.value = split((found, groups), last, now - self._at) if fresh and last else None
        self._last, self._at = (found, groups), now
        self._step_leaves(now)
        if self.value is not None:
            self.value.update(self._busiest)

    def _step_leaves(self, now: float) -> None:
        if self._leaves is not None and now - self._leaves[1] < LEAVES_S:
            return
        leaves, partial = self._walk(self._root)
        before = self._leaves
        if before is not None and 0 < now - before[1] <= MAX_LEAF_SPAN_S:
            span = now - before[1]
            self._busiest = {"busiest": busiest(leaves, before[0], span),
                             "busiest_span_s": round(span, 1), "busiest_partial": partial}
        else:
            self._busiest = {}
        self._leaves = (leaves, now)
