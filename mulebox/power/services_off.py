"""A node's services stopped and started again: the worker, the GitHub runners, the dashboard, the
coordinator (services/base.py; systemd or launchd), and what a stopped worker may leave.

`SERVICES` are user services of mulebox's own; nothing of its owner's is named here. The two system
services, mulebox-slices and mulebox-gateway, belong to root and stay."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.command import CommandError
from mulebox.common.errors import MuleboxError
from mulebox.power.steps import PowerError, Steps
from mulebox.runners import jit_host, layout, place_idle, reservation_file
from mulebox.services.base import MISSING, RUNNING, SERVICES, SETTLE_S, settled_state
from mulebox.worker.paths import NodePaths

STOP_WAIT_S = 330.0  # past a runner's own limit, 5 minutes, and a worker's, 90 s
STOP_ORDER = ("worker", "dashboard", "coordinator")  # the runners after the worker


class NodeServices:
    def __init__(self, manager: Any, paths: NodePaths, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.manager, self.paths, self.sleep, self.clock = manager, paths, sleep, clock

    # --- what is there --------------------------------------------------------------------

    def runners(self) -> list[Path]:
        return layout.runner_folders(self.paths)

    def on(self) -> dict[str, list[str]]:
        """What its owner has on now: the services and the runners with a service of their own."""
        return {"services": [n for n in SERVICES if self.manager.is_on(n)],
                "runners": [f.name for f in self.runners() if self.manager.runner_on(f.name)]}

    def worker_runs(self) -> bool:
        return self.manager.state("worker") == RUNNING

    # --- off ------------------------------------------------------------------------------

    def stop(self, steps: Steps, let_go: Callable[[str], None]) -> None:
        """Everything that is on now, whether or not it was when `off` began. `let_go` releases the slot of a
        GitHub run that was cut off, by its job id."""
        self._service_off(steps, "worker")
        for folder in self.runners():  # a stopped worker leaves one that has a run to the next worker
            if not place_idle.isolated(folder):
                continue
            up = place_idle.up(folder) is not False  # not known counts as up: it must be seen gone
            if up or layout.is_busy(folder):
                steps.do(f"runner {folder.name}", lambda f=folder: self._isolated_off(f, let_go),
                         f"stopped runner {folder.name}" if up else None)
        runners = [f.name for f in [*self.runners(), *jit_host.folders(self.paths)]]
        self.stop_runners(steps, runners)
        self._rounds(steps, runners)
        for name in STOP_ORDER[1:]:
            self._service_off(steps, name)

    def _isolated_off(self, folder: Path, let_go: Callable[[str], None]) -> None:
        """Its container, then the slot of its run, which the stopped worker can no longer release."""
        place_idle.remove(folder)
        if (job_id := reservation_file.read(self.paths, folder.name)) is not None:
            let_go(job_id)
        reservation_file.remove(self.paths, folder.name)

    def stop_runners(self, steps: Steps, names: list[str]) -> None:
        for name in names:
            if self.manager.runner_on(name):
                steps.do(f"runner {name}", lambda n=name: self._stopped(
                    lambda: self.manager.runner_stop(n), lambda: self.manager.runner_on(n)),
                    f"stopped runner {name}")

    def _service_off(self, steps: Steps, name: str) -> None:
        if self.manager.is_on(name):
            steps.do(name, lambda: self._stopped(lambda: self.manager.stop(name),
                                                 lambda: self.manager.is_on(name)),
                     f"stopped {name}")

    def _stopped(self, stop: Callable[[], None], still: Callable[[], bool]) -> None:
        """Stop it and see it gone. The service manager goes on with a stop that takes longer than
        a command may, such as a worker that ends its jobs: that is waited for, not an error."""
        try:
            stop()
        except CommandError:
            end = self.clock() + STOP_WAIT_S
            while still() and self.clock() < end:
                self.sleep(1.0)
        if still():
            raise PowerError("it still runs, or would start again")

    def _rounds(self, steps: Steps, names: list[str]) -> None:
        """What the worker ran that is no service of its own: a runner's `--once` round, and slots
        at mulebox-slices, which root would otherwise go on running."""
        if hasattr(self.manager, "once_stop"):
            for name in names:
                if self.manager.once_state(name)[0]:
                    steps.do(f"runner {name}'s round", lambda n=name: self.manager.once_stop(n),
                             f"stopped runner {name}'s round")
        slices = getattr(self.manager, "slices", None)
        if slices is not None and slices.exists():
            steps.do("the jobs' slices", lambda: close_slots(slices), None)

    # --- on -------------------------------------------------------------------------------

    def start(self, steps: Steps, was: dict[str, Any]) -> None:
        """What `was` on, and nothing else, in start order."""
        for name in SERVICES:
            if name in (was.get("services") or ()):
                ran = self.manager.state(name) == RUNNING  # an earlier `on` started it
                steps.do(name, lambda n=name: self._service_on(n), None if ran else f"started {name}")
        there = {f.name: f for f in self.runners()}
        for name in was.get("runners") or ():
            if name not in there:
                steps.say(f"runner {name} was removed meanwhile; nothing to start")
            elif self.manager.runner_state(name) != RUNNING:  # enabled is not enough: it may have failed
                steps.do(f"runner {name}", lambda n=name: self._runner_on(n, there[n]),
                         f"started runner {name}")

    def _service_on(self, name: str) -> None:
        if self.manager.state(name) == MISSING:
            raise PowerError("it is not installed on this node; `mulebox setup` puts it back")
        if self.manager.state(name) != RUNNING:
            self.manager.start(name)
        if settled_state(self.manager, name, sleep=self.sleep, clock=self.clock) != RUNNING:
            raise PowerError(f"it does not stay up: mulebox service logs {name}")


    def _runner_on(self, name: str, folder: Path) -> None:
        self.manager.runner_start(name, folder)
        end = self.clock() + SETTLE_S
        ran = False
        while self.clock() < end:  # it must stay: one that ends at once is restarted, and ends again
            if self.manager.runner_state(name) == RUNNING:
                if ran:
                    return
                ran = True
            else:
                ran = False
            self.sleep(1.0)
        raise PowerError(f"it does not stay up; its log is in {folder}/_diag")


def close_slots(path: Path) -> None:
    """Every slot mulebox-slices still has open for this owner; the worker, stopped by now, was the
    only one to use them."""
    from mulebox.worker.slices_client import SlicesClient, SlicesError

    client = SlicesClient(path)
    try:
        for slot in sorted({str(u["slot"]) for u in client.list() if u.get("slot")}):
            try:
                client.close(slot)
            except SlicesError as exc:  # a mulebox-slices before 1.220.7: it ended by itself meanwhile
                if "NoSuchUnit" not in str(exc):
                    raise
    except SlicesError as exc:
        if exc.service_code != "slices.not_owner":  # another owner's service: nothing of ours in it
            raise MuleboxError(str(exc)) from exc
    finally:
        client.close_connection()
