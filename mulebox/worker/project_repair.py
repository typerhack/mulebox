"""A project's home that git cannot use is made again (docs/design.md, Sudden power loss).

A power cut while git writes can leave an empty object, a torn index or a stale lock in a
branch's worktree or in the project's repository, and then every job of that branch fails on
it. A project home is a cache the next job sets up again, so the job's files go in once more:
first after removing the branch's worktree, then, if git still fails, after removing the whole
project folder. The job's log says what was made again and why.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from mulebox.common.log import get_logger
from mulebox.worker import project_disk, project_home
from mulebox.worker.paths import NodePaths
from mulebox.worker.workspace import WorkspaceError

LOG = get_logger("worker.repair")
Note = Callable[[str], None]


def prepare(paths: NodePaths, project: str, branch: str | None, job_id: str, snapshot: Path,
            reclaim: project_disk.Reclaim, note: Note,
            first: Callable[[], project_home.Synced] | None = None,
            shard: str | None = None, fresh: tuple[str, ...] = ()) -> project_home.Synced:
    """project_home.prepare, with the job's folder (the branch's or its shard's) and then the
    project's made again on a git failure. `first` is the first attempt, when the caller makes
    it its own way."""
    def again() -> project_home.Synced:
        return project_home.prepare(paths, project, branch, job_id, snapshot, shard, fresh)
    attempt = first or again
    try:
        return attempt()
    except WorkspaceError as exc:
        _made_again(note, "this branch's folder", exc)
    name = project_home.folder(branch, shard)
    try:
        if (paths.project_home(project) / "trees" / name).exists():
            project_disk.remove_worktree(paths, project, name, reclaim)
        return again()
    except WorkspaceError as exc:
        _made_again(note, "the project's folder, every branch", exc)
    project_disk.remove_project(paths, project, reclaim)
    return again()


def _made_again(note: Note, what: str, exc: WorkspaceError) -> None:
    LOG.warning("git failed in a project home, making %s again: %s", what, exc)
    note(f"mulebox: git could not use {what} on the node (a power cut can leave it so), so it "
         f"is made again and setup runs again: {exc}\n")
