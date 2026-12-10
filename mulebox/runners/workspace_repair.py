"""A runner's workspace given back after every run, and checked before one starts (M16.10).

A GitHub runner checks a repository out in its `_work` folder, and a workflow's Compose
containers bind-mount that checkout and often write in it as root. The workflow's own last step
usually removes those files; a run cancelled on GitHub (its `timeout-minutes`, or by hand) never
gets to it, and its containers may still be writing when the runner gives up. Every later run of
that runner then fails at checkout with EACCES, as the runner's user cannot remove them, until
someone deletes them with sudo.

So both job hooks (hooks.py) call `repair` for the runner, the completed hook before it releases
the slot, and the started hook once the slot is granted, before the checkout, for every run
recorded as not yet proven clean (run_window.py), in this order:

1. a helper of an earlier hook (step 4) is proven gone: the one named in the run record first
   (its name is written there before it starts, so with none named none can run), then any
   with this runner's label. A named one not proven gone raises reclaim.HelperStayed, as it
   may still be changing files; Docker not answering with none named is said, and goes on;
2. the runs' containers are removed, running or stopped, with their anonymous volumes, each
   named in the log: those Compose started from this runner's `_work` and that are a run's by
   their own environment or their creation time (run_containers.py). A container started from
   there outside every run, such as the owner's own stack, is never removed, only counted; one
   created in the doubtful time after a crashed run is never removed either, and named. Removal
   is checked by listing again; if any of the runs' containers is still there, or a doubtful
   one, or Docker does not answer, nothing is given back, as a container left would write as
   root again, and the runs stay recorded for the next hook. Only once none is left are they
   forgotten;
3. the entries under `_work` the runner's user does not own are counted;
4. if there are any, a throwaway container gives them back (worker/reclaim.py: no sudo, the mount
   proven a real folder inside the runners root by safepath, files with more than one name left
   as they are, as another name can be outside it), and they are counted again.

The started hook does all of it within START_BUDGET_S, one deadline for every docker call, retry
and count (common/deadline.py), as GitHub's own time limit is running: what it does not finish it
says, and leaves to the completed hook; the helper gets what is left less GONE_RESERVE_S, kept to
remove it on a timeout. Each step says what it did in the run's log on GitHub, which mulebox's
own log of the run follows (live_log.py). Nothing here deletes a file. An isolated runner has no
`_work` on the node (place.py). A failure never fails the run, but for a helper that may still
be changing files (hooks.py).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.common.deadline import Deadline
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.runners import reservation_file, run_containers, run_window
from mulebox.runners.run_window import Record
from mulebox.worker import reclaim
from mulebox.worker.docker import Docker, DockerError, DockerMissing, call_timeout
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.workspace_repair")
WORK = "_work"
EXAMPLES = 3
START_BUDGET_S = 60.0  # the started hook's, before the checkout
MIN_HELPER_S = 10.0  # less left than this: the helper is not started
GONE_RESERVE_S = 10.0  # kept from the helper's time, to remove it on a timeout and see it gone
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
    while stack and found.whole:
        folder = stack.pop()
        try:
            entries = os.scandir(folder)
        except OSError:
            continue
        try:
            with entries:
                _scan(entries, work, uid, deadline, found, stack)
        except OSError:
            continue
    return found


def _scan(entries: Iterator[os.DirEntry[str]], work: Path, uid: int, deadline: float | None,
          found: Foreign, stack: list[Path]) -> None:
    """One folder's entries, the time checked before each."""
    for entry in entries:
        if deadline is not None and time.monotonic() > deadline:
            found.whole = False
            return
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


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _owned(count: int) -> str:
    return f"{_plural(count, 'file')} {'is' if count == 1 else 'are'} owned by another user"


# What step 1 leaves: no Docker here, Docker not answering, a container of the run still
# there, a doubtful one there, or nothing of the run left.
MISSING, UNKNOWN, STAYED, DOUBT, CLEAR = "missing", "unknown", "stayed", "doubtful", "clear"
_WHY = {UNKNOWN: "Docker does not answer in time",
        STAYED: "a container of the run that wrote them is still there",
        DOUBT: "a container that may be the run's is still there"}


def _containers(docker: Docker, paths: NodePaths, runner: str, record: Record,
                deadline: Deadline, say: Say) -> str:
    """Step 1: an earlier hook's helper, then the run's containers."""
    try:
        _no_helper(docker, paths, runner, record, deadline, say)
        found = run_containers.containers(docker, paths.runners, runner, record.windows(),
                                          time.time(), deadline)
    except DockerMissing:
        return MISSING
    except reclaim.HelperStayed:
        raise
    except DockerError as exc:
        LOG.info("cannot list the containers of runner %s: %s", runner, exc)
        return UNKNOWN
    if found.others:
        say(f"left alone {_plural(found.others, 'container')} started from this runner's "
            "workspace outside a run of it (the owner's, or from before mulebox kept a record)")
    state, found = _removed(docker, paths, runner, record, deadline, say, found)
    if state == CLEAR and found.doubtful:
        doubt = run_containers.names(found.doubtful)
        say(f"left alone {_plural(len(found.doubtful), 'container')} started from this "
            f"runner's workspace after a run of it that never ended cleanly, before this one: "
            f"{doubt}. It may be that run's, so it is not removed; if it is not yours, remove it "
            f"(`docker rm --force --volumes <name>`) ({TROUBLE})")
        return DOUBT
    return state


def _no_helper(docker: Docker, paths: NodePaths, runner: str, record: Record,
               deadline: Deadline, say: Say) -> None:
    """An earlier hook's helper proven gone. Its name is kept in the record before it is
    started, so the record is the proof: a named one must be seen gone (HelperStayed if not,
    even when Docker cannot list), and with none named none can be running. The label lookup
    is extra evidence when Docker answers; when it does not, that is said, and the run goes on."""
    if record.helper:
        reclaim.gone(docker, record.helper, deadline)  # HelperStayed: the name stays kept
        run_window.helper_left(paths, runner, None)
    try:
        reclaim.leftover(docker, runner, deadline)
    except reclaim.HelperStayed as exc:
        run_window.helper_left(paths, runner, exc.name)
        raise
    except DockerMissing:
        raise
    except DockerError as exc:
        say(f"WARNING: Docker does not answer ({exc}); no helper of this runner is recorded as "
            "started, so none can be changing files, and the run goes on")


def _removed(docker: Docker, paths: NodePaths, runner: str, record: Record,
             deadline: Deadline, say: Say,
             found: run_containers.Found) -> tuple[str, run_containers.Found]:
    """Remove the runs' containers, then judge by the whole new listing: a run's container
    listed now (one that stayed, or a new one) means STAYED, and its doubtful ones count."""
    if not found.ids:
        return CLEAR, found
    what = f"{_plural(len(found.ids), 'container')} a run of this runner left"
    try:
        docker.run("rm", "--force", "--volumes", *[c.id for c in found.ids],
                   timeout_s=call_timeout(deadline))
        left = run_containers.containers(docker, paths.runners, runner, record.windows(),
                                         time.time(), deadline)
    except DockerError as exc:
        say(f"could not remove the {what} ({run_containers.names(found.ids)}): {exc}")
        return STAYED, found
    if left.ids:
        say(f"{_plural(len(left.ids), 'container')} of a run of this runner still there after "
            f"removing: {run_containers.names(left.ids)}")
        return STAYED, left
    say(f"removed the {what}, with their anonymous volumes, before checking its files: "
        f"{run_containers.names(found.ids)}")
    return CLEAR, left


def repair(paths: NodePaths, runner: str, worker: str, say: Say, *,
           docker: Docker | None = None, uid: int | None = None,
           budget_s: float | None = None) -> int:
    """Give the runner's workspace back to its user; the number of entries given back.
    `budget_s`: seconds the whole may take. reclaim.HelperStayed when a helper giving files
    back could not be proven gone: the caller must not go on as if the workspace were ready."""
    work = reservation_file.runner_dir(paths, runner) / WORK  # UnsafePath for a bad name
    if not work.is_dir() or work.is_symlink():
        return 0
    docker = docker or Docker()
    deadline = Deadline(budget_s)
    record = run_window.read(paths, runner)
    docker_state = _containers(docker, paths, runner, record, deadline, say)
    if docker_state in (CLEAR, DOUBT) and record.pending:
        cleared = record.pending if docker_state == CLEAR else ()
        run_window.cleared(paths, runner, cleared)  # kept while a doubtful one is there
    uid = os.getuid() if uid is None else uid
    found = foreign_files(work, uid, deadline.at)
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
        say(f"{what}; not given back, as {_WHY[docker_state]}. The next hook tries again "
            f"({TROUBLE})")
        return 0
    timeout = deadline.left(reclaim.TIMEOUT_S) - (GONE_RESERVE_S if deadline.bounded else 0)
    if timeout < MIN_HELPER_S:
        say(f"{what}; not given back yet, to leave the run its time: the job-completed hook "
            "does it")
        return 0
    try:
        reclaim.reclaim_runner_dir(docker, paths, work, worker, timeout, runner=runner,
                                   deadline=deadline,
                                   named=lambda name: run_window.helper_left(paths, runner, name))
    except reclaim.HelperStayed:
        raise  # its name stays in the record, for the next hook
    except DockerError as exc:  # it ran to its end, or was proven gone after a timeout
        run_window.helper_left(paths, runner, None)
        LOG.warning("could not give back %s: %s", work, exc)
        say(f"{what}; giving them back failed: {exc}. The next hook tries again ({TROUBLE})")
        return 0
    except (MuleboxError, OSError) as exc:
        LOG.warning("could not give back %s: %s", work, exc)
        say(f"{what}; giving them back failed: {exc}. The next hook tries again ({TROUBLE})")
        return 0
    run_window.helper_left(paths, runner, None)
    return _given(work, uid, found, what, say, deadline)


def _given(work: Path, uid: int, found: Foreign, what: str, say: Say,
           deadline: Deadline) -> int:
    after = foreign_files(work, uid, deadline.at)
    given = max(0, found.count - after.count)
    tail = ""
    if after.linked:
        tail += (f"; {_plural(after.linked, 'file')} with more than one name kept their owner "
                 "(another name can be outside the workspace); their folders are the runner's, "
                 "so a checkout can still remove them")
    other = after.count - after.linked
    if other > 0:
        tail += f"; {_plural(other, 'file')} could not be given back"
    if not after.whole:
        tail += "; the count after was cut short by the time limit"
    say(f"{what}; gave {_plural(given, 'file')} back to the runner's user, no sudo needed{tail}")
    return given
