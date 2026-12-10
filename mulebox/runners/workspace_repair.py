"""A runner's workspace given back after every run, and checked before one starts (M16.10).

A GitHub runner checks a repository out in its `_work` folder, and a workflow's Compose
containers bind-mount that checkout and often write in it as root. The workflow's own last step
usually removes those files; a run cancelled on GitHub (its `timeout-minutes`, or by hand) never
gets to it, and its containers may still be writing when the runner gives up. Every later run of
that runner then fails at checkout with EACCES, as the runner's user cannot remove them, until
someone deletes them with sudo.

So both job hooks (hooks.py) call `repair` for the runner, the completed hook before it releases
the slot with the run that just ended, and the started hook once the slot is granted with the
run before it (run_window.py), in this order:

1. the run's containers are removed, running or stopped, with their anonymous volumes: those
   Compose started from this runner's `_work` (their working-folder label) and created while
   that run went on. A container started from there outside every run, such as the owner's own
   stack, is never removed, only counted and said. Removal is checked by listing again; if any
   of the run's containers is still there, or Docker does not answer, nothing is given back, as
   a container left would write as root again: the next hook tries again;
2. the entries under `_work` the runner's user does not own are counted;
3. if there are any, a throwaway container gives them back (worker/reclaim.py: no sudo, the mount
   proven a real folder inside the runners root by safepath, files with more than one name left
   as they are, as another name can be outside it), and they are counted again.

The started hook works within START_BUDGET_S, as GitHub's own time limit is running: what it
does not finish it says, and leaves to the completed hook. Each step says what it did in the
run's log on GitHub, which mulebox's own log of the run follows (live_log.py). Nothing here
deletes a file. An isolated runner has no `_work` on the node (place.py). A failure never fails
the run: it is said, and the next hook tries again.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.runners import reservation_file, run_window
from mulebox.runners.run_window import Window
from mulebox.worker import reclaim
from mulebox.worker.docker import CALL_TIMEOUT_S, Docker, DockerError, DockerMissing
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.workspace_repair")
WORK = "_work"
EXAMPLES = 3
START_BUDGET_S = 60.0  # the started hook's, before the checkout
MIN_HELPER_S = 10.0  # less left than this: the helper is not started
Say = Callable[[str], None]
TROUBLE = "docs/troubleshooting.md, checkout fails with EACCES"


@dataclass
class Foreign:
    """Entries under `_work` owned by another user: how many, the first few found, how many of
    them are files with more than one name (kept as they are), and whether the count is whole."""

    count: int = 0
    examples: list[str] = field(default_factory=list)
    linked: int = 0
    whole: bool = True


def foreign_files(work: Path, uid: int, deadline: float | None = None) -> Foreign:
    """Every entry under `work` (folders too) whose owner is not `uid`, never through a link.
    A folder that cannot be listed is still counted when it is foreign, and skipped inside."""
    found = Foreign()
    stack = [work]
    while stack:
        if deadline is not None and time.monotonic() > deadline:
            found.whole = False
            break
        folder = stack.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if info.st_uid != uid:
                found.count += 1
                found.linked += int(not is_dir and info.st_nlink > 1)
                if len(found.examples) < EXAMPLES:
                    found.examples.append(os.path.relpath(entry.path, work))
            if is_dir:
                stack.append(Path(entry.path))
    return found


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _owned(count: int) -> str:
    return f"{_plural(count, 'file')} {'is' if count == 1 else 'are'} owned by another user"


# What step 1 leaves: no Docker here, Docker not answering, a container of the run still
# there, or nothing of the run left.
MISSING, UNKNOWN, STAYED, CLEAR = "missing", "unknown", "stayed", "clear"


class _Budget:
    def __init__(self, seconds: float | None) -> None:
        self.deadline = None if seconds is None else time.monotonic() + seconds

    def left(self, cap: float) -> float:
        return cap if self.deadline is None else min(cap, self.deadline - time.monotonic())


def _containers(docker: Docker, paths: NodePaths, runner: str, window: Window | None,
                budget: _Budget, say: Say) -> str:
    """Step 1."""
    try:
        found = run_window.containers(docker, paths.runners, runner, window, time.time())
    except DockerMissing:
        return MISSING
    except DockerError as exc:
        LOG.info("cannot list the containers of runner %s: %s", runner, exc)
        return UNKNOWN
    if found.others:
        say(f"left alone {_plural(found.others, 'container')} started from this runner's "
            "workspace outside a run of it (the owner's, or from before mulebox kept a record)")
    if not found.ids:
        return CLEAR
    try:
        docker.run("rm", "--force", "--volumes", *found.ids,
                   timeout_s=max(1.0, budget.left(CALL_TIMEOUT_S)))
        left = run_window.containers(docker, paths.runners, runner, window, time.time())
        stayed = set(found.ids) & set(left.ids)
    except DockerError as exc:
        say(f"could not remove the {_plural(len(found.ids), 'container')} a run of this runner "
            f"left: {exc}")
        return STAYED
    if stayed:
        say(f"{_plural(len(stayed), 'container')} a run of this runner left could not be removed")
        return STAYED
    say(f"removed {_plural(len(found.ids), 'container')} a run of this runner left, with their "
        "anonymous volumes, before checking its files")
    return CLEAR


def repair(paths: NodePaths, runner: str, worker: str, say: Say, *,
           window: Window | None = None, docker: Docker | None = None,
           uid: int | None = None, budget_s: float | None = None) -> int:
    """Give the runner's workspace back to its user; the number of entries given back.
    `window`: the run whose containers may be removed; `budget_s`: seconds it may take."""
    work = reservation_file.runner_dir(paths, runner) / WORK  # UnsafePath for a bad name
    if not work.is_dir() or work.is_symlink():
        return 0
    docker = docker or Docker()
    budget = _Budget(budget_s)
    docker_state = _containers(docker, paths, runner, window, budget, say)
    uid = os.getuid() if uid is None else uid
    found = foreign_files(work, uid, budget.deadline)
    if not found.count:
        return 0
    such = ", ".join(found.examples)
    what = (f"in this runner's workspace {_owned(found.count)}"
            f"{'' if found.whole else ' at least'} (such as {such}), left by containers")
    if docker_state == MISSING:
        say(f"{what}; there is no Docker here to give them back. Remove them, or the next "
            f"checkout fails with EACCES ({TROUBLE})")
        return 0
    if docker_state != CLEAR:
        why = "Docker does not answer" if docker_state == UNKNOWN else \
            "a container of the run that wrote them is still there"
        say(f"{what}; not given back, as {why}. The next hook tries again ({TROUBLE})")
        return 0
    timeout = budget.left(reclaim.TIMEOUT_S)
    if timeout < MIN_HELPER_S:
        say(f"{what}; not given back yet, to leave the run its time: the job-completed hook "
            "does it")
        return 0
    try:
        reclaim.reclaim_runner_dir(docker, paths, work, worker, timeout)
    except (MuleboxError, OSError) as exc:
        LOG.warning("could not give back %s: %s", work, exc)
        say(f"{what}; giving them back failed: {exc}. The next hook tries again ({TROUBLE})")
        return 0
    return _given(work, uid, found, what, say)


def _given(work: Path, uid: int, found: Foreign, what: str, say: Say) -> int:
    after = foreign_files(work, uid)
    given = max(0, found.count - after.count)
    tail = ""
    if after.linked:
        tail += (f"; {_plural(after.linked, 'file')} with more than one name kept their owner "
                 "(another name can be outside the workspace); their folders are the runner's, "
                 "so a checkout can still remove them")
    other = after.count - after.linked
    if other > 0:
        tail += f"; {_plural(other, 'file')} could not be given back"
    say(f"{what}; gave {_plural(given, 'file')} back to the runner's user, no sudo needed{tail}")
    return given
