"""The leaf control groups of the node and the CPU each used, for cpu_split.py's `busiest`
(M16.14). Breadth-first, so every top slice is reached before any is gone into deeply, and within
a budget of groups and of time, so a node with many units never holds the worker's job loop;
`partial` says the walk was cut. `scandir` knows a folder from its entry, so a walk stats no file.
"""

from __future__ import annotations

import os
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from mulebox.worker.cgroups import ROOT, cpu_seconds

MAX_DEPTH = 6  # user.slice/user-1000.slice/user@1000.service/app.slice/<unit> is five deep
MAX_GROUPS = 600
MAX_S = 0.05


def walk(root: Path = ROOT, max_groups: int = MAX_GROUPS, max_s: float = MAX_S,
         clock: Callable[[], float] = time.monotonic) -> tuple[dict[str, float], bool]:
    """(CPU seconds of each leaf group named by its path under `root`, whether cut short)."""
    leaves: dict[str, float] = {}
    queue: deque[tuple[Path, int]] = deque([(root, 0)])
    seen, until = 0, clock() + max_s
    while queue:
        if seen >= max_groups or clock() > until:
            return leaves, True
        group, depth = queue.popleft()
        seen += 1
        try:
            with os.scandir(group) as entries:
                children = [Path(e.path) for e in entries if e.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        if depth >= MAX_DEPTH:
            children = []
        queue.extend((child, depth + 1) for child in children)
        if depth > 0 and not children:
            used = cpu_seconds(group)
            if used is not None:
                leaves[group.relative_to(root).as_posix()] = used
    return leaves, False
