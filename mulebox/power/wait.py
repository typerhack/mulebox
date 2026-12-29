"""The wait of `mulebox off` for what a node still runs: its jobs as the coordinator, or where that could
not be told the worker itself, says them, and the GitHub runs its runners hold, always looked for here.

A runner that listens could take a run of GitHub's at any moment, so each is stopped as soon as it is
idle, before the wait ends; one that has a run gets to its end. What cannot be known is never taken
for nothing: only `--now` goes on then."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from mulebox.common import off_mark
from mulebox.power import queue_link
from mulebox.power.steps import PowerError, Say, Steps
from mulebox.runners import jit_files, jit_host, layout, place_idle, reservation_file, supervise
from mulebox.worker import agent_off

if TYPE_CHECKING:
    from mulebox.power.machine import Machine

ASK_EVERY_S = 2.0
STAND_S = 45.0  # how long the worker may take to end the isolated runners that stand by
WORKER_SAYS_S = 30.0  # how long a worker may take to say what it runs


def busy_runners(m: Machine) -> dict[str, Path] | None:
    """Name -> folder of the runners here that have a run of GitHub's, just-in-time ones included;
    None when the processes cannot be listed. A just-in-time runner is made for a run, so it counts
    until it is through; the worker, while it runs, ends one that got none."""
    assert m.services is not None
    if (lines := supervise.ps_commands()) is None:
        return None
    tended, paths = m.services.worker_runs(), m.services.paths

    def busy(folder: Path) -> bool | None:
        if place_idle.isolated(folder):
            return place_idle.on_a_run(folder, tended)
        if supervise.runner_alive_ps(folder, lambda: lines) or supervise.runner_alive(folder):
            return True
        return tended and layout.is_busy(folder)  # with no worker, a crash may have left the file
    said = {f: busy(f) for f in m.services.runners()}
    if None in said.values():
        return None
    found = {f.name: f for f, runs in said.items() if runs}
    for folder in jit_host.folders(paths):
        if not (folder / jit_files.DONE).exists() and (tended or busy(folder)):
            found[folder.name] = folder
    return found


def running(m: Machine, mark: off_mark.Mark) -> dict[str, str] | None:
    """What runs here -> how a line names it; None when it is not known now."""
    assert m.services is not None and m.queue is not None
    runners = busy_runners(m)
    if runners is None:
        return None
    works, found = m.services.worker_runs(), {}
    if not mark.get("untold"):
        if (rows := m.queue.rows()) is None:
            return None
        # A worker that is stopped runs no job any more; a runner's run may go on without it.
        found = {job_id: queue_link.named(row) for job_id, row in queue_link.running(rows, m.node.name).items()
                 if works or row.get("kind") == queue_link.RUNNER}
    elif works:
        said = agent_off.read(m.services.paths)
        if said is None or said.get("at", 0) < mark["since"]:
            return None
        found = {job_id: f"{job_id} ({project})" for job_id, project in said["jobs"].items()}
    for name, folder in runners.items():
        if reservation_file.read(m.services.paths, name) not in found and \
                jit_files.grant_of(folder) not in found:
            found[name] = f"the GitHub run on runner {name}"
    return found


def standing_by(m: Machine) -> bool:
    """Whether an isolated runner without a run is still up. The worker ends those once it sees the mark
    (runners/place_keeper.py), so that none takes a run between the wait and the stop."""
    assert m.services is not None
    return m.services.worker_runs() and any(
        place_idle.isolated(f) and place_idle.up(f) is not False for f in m.services.runners())


def rest_idle(m: Machine, mark: off_mark.Mark, say: Say) -> None:
    """Stop the runners that listen and have no run; `resting` in the mark, for an `off` undone."""
    assert m.services is not None
    if (busy := busy_runners(m)) is None:
        return
    idle = [f.name for f in m.services.runners() if f.name not in busy and m.services.manager.runner_on(f.name)]
    if idle:
        mark["resting"] = sorted({*mark.get("resting", []), *idle})
        off_mark.write(mark)
        m.services.stop_runners(Steps(say), idle)  # one that fails is stopped again after the wait


def let_end(m: Machine, mark: off_mark.Mark, say: Say, now: bool) -> None:
    until, told = m.clock() + WORKER_SAYS_S, None
    stand_until: float | None = None
    while True:
        if not now:
            rest_idle(m, mark, say)
        found = running(m, mark)
        if found is None:
            if now:
                say("what runs here could not be read; it is stopped as it is")
                return
            if m.clock() >= until:
                raise PowerError("what runs on this node could not be read, so its end cannot be "
                                 "waited for; `mulebox off --now` does not wait")
            m.sleep(ASK_EVERY_S)
            continue
        until = m.clock() + WORKER_SAYS_S
        if now:
            for name in found.values():
                say(f"not waited for, ends interrupted: {name}")
            return
        if told is None and found:
            say(f"waiting for {len(found)} to end: {', '.join(found.values())}")
            say("Ctrl-C stops waiting and leaves mulebox on; `mulebox off --now` does not wait")
        for job_id in [k for k in told or {} if k not in found]:
            rows = (m.queue.rows() if m.queue and not mark.get("untold") else None) or []
            say(f"{told[job_id]}: {queue_link.outcome(rows, job_id)}"
                + (f"; {len(found)} left" if found else ""))
        told = found
        if not found:
            stand_until = stand_until or m.clock() + STAND_S
            if m.clock() >= stand_until or not standing_by(m):
                return  # one that is still up is ended with the worker (services_off.py)
        else:
            stand_until = None
        m.sleep(ASK_EVERY_S)
