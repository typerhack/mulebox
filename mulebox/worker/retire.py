"""A retired project's cleanup on this node (design.md, Retired projects; M33.4).

The coordinator hands it out as a project order (`action: retire`, coordinator/retire_cleanup.py)
to a worker that announces `project-retire` (common/retire_feature.py). What goes is what a job
makes again: the project home (every branch folder, the newest too, the repository mirror and
its state), its own package caches and its job folders. Images, the shared browsers and
toolchains stay. Every removal is the one `project reset --caches` makes (project_work.py,
project_disk.py, caches.py), through safepath inside the node's roots.

Checked again here before anything goes: a job of the project running on this node, or one kept
for a rerun (names that differ only in case too: a case-insensitive disk shares their folders),
makes the order answer `SKIPPED`, and the coordinator sends it again later. Right before each
removal the worker asks the coordinator whether its order is still the one in force (`retire`,
action `current`): a project brought back meanwhile keeps what is left, and the order answers
`SKIPPED`, which the coordinator records as cancelled. While an order runs the node claims no
job (orders.py), so none starts in a folder being removed.
"""

from __future__ import annotations

from collections.abc import Callable, Collection

from mulebox.common import units
from mulebox.common.config import NodeConfig
from mulebox.common.tree_size import size_of
from mulebox.worker import caches, project_disk, project_work
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths

SKIPPED = 3  # coordinator/retire_cleanup.SKIPPED
Say = Callable[[str], None]


def _size(path) -> int:
    return size_of(path) if path.exists() else 0


def run(node: NodeConfig, paths: NodePaths, project: str, busy: Collection[str],
        say: Say, still: Callable[[], bool] = lambda: True) -> tuple[int, int]:
    """(exit code, bytes freed): 0 when its files went, `SKIPPED` while a job of it is here or
    once `still` says the order is no longer the one in force (the project is back)."""
    if project.casefold() in {name.casefold() for name in busy}:
        say(f"{project}: a job of it is on this node; its files stay until that ended")
        return SKIPPED, 0
    home, packages = paths.project_home(project), paths.packages_dir(project)
    jobs = paths.project_dir(project)
    before = {"its folder": _size(home), "its package caches": _size(packages),
              "its job folders": _size(jobs)}
    steps = ((home, lambda: project_disk.remove_project(
                 paths, project, project_work.reclaimer(node, paths))),
             (packages, lambda: caches.clear(paths, project, Docker())),
             (jobs, lambda: project_disk.remove_path(
                 jobs, paths, project_work.reclaimer(node, paths))))
    freed = 0
    for (what, size), (path, remove) in zip(before.items(), steps):
        if not path.exists():
            continue
        if not still():  # asked right before each removal: brought back meanwhile
            say(f"{project}: brought back while it was being removed; the rest stays")
            return SKIPPED, freed
        remove()
        freed += size
        if size:
            say(f"{project}: removed {what}, {units.size(size)}")
    say(f"{project}: retired here, {units.size(freed)} freed; images stay; a new job "
        "starts cold")
    return 0, freed
