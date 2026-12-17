"""Executor that runs a job in a slot of its own under `mulebox.slice`, through the root service
mulebox-slices (design.md, A boost that reaches every part of a job, M16.14).

The third executor beside systemd.py and darwin_exec.py, with their interface. On a Linux node it
wraps SystemdExecutor: a job is run here only when the agent opened a slot for it (`open_slot`,
before the job's containers are named with `--cgroup-parent`, agent_slots.py), and the spec
carries it (`RunSpec.slot`); any other job, and every job while slices are off or the service is
missing (slices_state.py), takes today's user unit.

- `start`: the service's `start` (kind `job`), with the environment in a sealed memfd
  (slices_env.py), never in a unit's properties, and `out.log` opened by the worker for append
  as stdout and stderr. The unit is `mulebox-job-<ULID>.service` in `mulebox-<ULID>.slice`. The
  command goes as it is: systemd expands no `$` and no `%` in these units, so nothing is doubled
  as systemd.py doubles `$` for `systemd-run`.
- `poll`: `systemctl show` of the system unit, which needs no privilege; read as systemd.py reads
  it. A failed unit stays loaded until the slot is closed after the job's cleanup.
- `stop`: the unit's processes run as the owner, so the worker signals them itself, SIGTERM then
  SIGKILL after STOP_GRACE_S, as the unit's `KillMode=control-group` would; the slice and its
  containers stay for the cleanup, which removes containers by label as today (and a kept job's
  stay). Only processes it cannot signal (a `sudo`) leave it to `close`.
- `freeze`, `prioritize`: `freeze` and `level` of the slot, so a boost or a pause reaches every
  part of the job at once.
- `close_slot` after the cleanup, and `sweep`, which closes the slots no job or runner round the
  worker holds (a crash's, or a close that failed), and the slots of listening runners no longer
  registered; a registered runner's slot is never closed by it.

`start_unit` is shared with the GitHub runners' units (runners/runner_slices.py).
"""

from __future__ import annotations

import math
import os
import signal
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mulebox.common import ids
from mulebox.common.log import get_logger
from mulebox.worker import cgroups, slices_env
from mulebox.worker.executor import STOP_GRACE_S, ExecutorError, RunSpec
from mulebox.worker.slices_client import SlicesError
from mulebox.worker.slices_state import SliceState
from mulebox.worker.systemd import (SHOW_PROPERTIES, Runner, SystemdExecutor, default_runner,
                                    exit_from_props, parse_show)

LOG = get_logger("worker.slice_exec")
JOB_UNIT = "mulebox-job-"
MAX_RUNTIME_S = 7 * 24 * 3600  # the service's limit
_STEP_S = 0.1


def unit_of(slot: str) -> str:
    return f"{JOB_UNIT}{slot}"


def slot_of_name(name: str) -> str | None:
    """The slot of a slot unit's name, `mulebox-job-<ULID>`; None for any other name (a user
    unit is `mulebox-job-job-<ULID>`)."""
    rest = name.removeprefix(JOB_UNIT)
    return rest if rest != name and ids.is_ulid(rest) else None


def runtime_s(timeout_s: float | None) -> int | None:
    if timeout_s is None:
        return None
    return min(MAX_RUNTIME_S, max(1, math.ceil(timeout_s)))


def group_pids(group: Path) -> list[int]:
    try:
        return [int(p) for p in (group / "cgroup.procs").read_text(encoding="ascii").split()]
    except (OSError, ValueError):
        return []


def end_group(group: Path, grace_s: float = STOP_GRACE_S,
              kill: Callable[[int, int], None] | None = None) -> bool:
    """SIGTERM every process in `group`, SIGKILL what is left after `grace_s`; whether it
    emptied."""
    kill = kill or os.kill
    for sig, wait_s in ((signal.SIGTERM, grace_s), (signal.SIGKILL, 2.0)):
        for pid in group_pids(group):
            try:
                kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
        end = time.monotonic() + wait_s
        while group_pids(group):
            if time.monotonic() >= end:
                break
            time.sleep(_STEP_S)
        else:
            return True
    return not group_pids(group)


def job_slots(units: list[dict[str, Any]]) -> list[str]:
    """The slots among the service's units (`list`) holding an agent job's unit: at a worker's
    start every one is a crash's. A bare slice may be an isolated runner's round, whose container
    outlives the worker (runners/place_handover.py): the sweep decides those."""
    return sorted({u["slot"] for u in units if ids.is_ulid(u.get("slot"))
                   and str(u.get("unit") or "").startswith(JOB_UNIT)})


def stale_slots(units: list[dict[str, Any]], held: Collection[str],
                runners: Collection[str] | None) -> list[str]:
    """The slots to close: a ULID slot (a job's or a round's) not in `held`, and a listening
    runner's slot whose runner is not in `runners` (no longer registered); None leaves runners'
    slots alone."""
    slots = {u.get("slot") for u in units if isinstance(u.get("slot"), str)}
    rounds = [s for s in slots if ids.is_ulid(s) and s not in held]
    gone = [s for s in slots if not ids.is_ulid(s) and runners is not None and s not in runners]
    return sorted(rounds + gone)


def start_unit(slices: SliceState, slot: str, kind: str, argv: list[str], cwd: str,
               env: dict[str, str], log_path: Path, timeout_s: float | None = None, *,
               memfd: Callable[[bytes], int] = slices_env.sealed_memfd,
               environ: Callable[[dict[str, str]], dict[str, str]] = slices_env.job_environment
               ) -> str:
    """Start a unit of `kind` in the open `slot`, its environment in a sealed memfd and its output
    appended to `log_path`; the unit's name, without `.service`."""
    data = slices_env.encode(environ(dict(env)))
    try:
        fd = memfd(data)
    except OSError as exc:
        raise ExecutorError(f"cannot hold the environment of slot {slot}: {exc}") from exc
    try:
        with open(log_path, "ab") as log:
            answer = slices.client.start(slot, kind, argv, cwd, runtime_s(timeout_s),
                                         (fd, log.fileno(), log.fileno()))
    except SlicesError as exc:
        slices.lost(exc)
        raise ExecutorError(f"mulebox-slices could not start {kind} in slot {slot}: {exc}") from exc
    except OSError as exc:
        raise ExecutorError(f"cannot start {kind} in slot {slot}: {exc}") from exc
    finally:
        os.close(fd)
    return str(answer.get("unit") or "").removesuffix(".service")


@dataclass
class SliceHandle:
    name: str  # the unit, `mulebox-job-<ULID>`
    slot: str
    exit_code: int | None = None
    timed_out: bool = False


class SliceExecutor:
    def __init__(self, fallback: SystemdExecutor, slices: SliceState,
                 runner: Runner = default_runner,
                 memfd: Callable[[bytes], int] = slices_env.sealed_memfd,
                 environ: Callable[[dict[str, str]], dict[str, str]] = slices_env.job_environment,
                 cgroup_root: Path = cgroups.ROOT) -> None:
        self.fallback, self.slices, self._run = fallback, slices, runner
        self._memfd, self._environ, self.root = memfd, environ, cgroup_root

    # -- slots ------------------------------------------------------------------------
    def open_slot(self, slot: str) -> bool:
        """Make the slot's slice, at the normal level; False (logged) when it cannot be."""
        try:
            self.slices.client.open(slot)
        except SlicesError as exc:
            LOG.warning("could not open a slot for %s, so it runs as before: %s", slot, exc)
            self.slices.lost(exc)
            return False
        return True

    def close_slot(self, slot: str) -> None:
        """Stop what is left in the slot and its slice; a failure is logged, the sweep retries."""
        try:
            self.slices.client.close(slot)
        except SlicesError as exc:
            LOG.warning("could not close slot %s (the sweep tries again): %s", slot, exc)
            self.slices.lost(exc)

    def sweep(self, held: Callable[[], Collection[str]],
              runners: Callable[[], Collection[str]] | None = None) -> list[str]:
        """Close the slots `stale_slots` names; the slots closed. `held` and `runners` are asked
        after the listing, so a slot opened during it is held already (its holder is written
        before its slot is opened)."""
        try:
            units = self.slices.client.list()
        except SlicesError as exc:
            self.slices.lost(exc)
            return []
        closed = stale_slots(units, held(), runners() if runners is not None else None)
        for slot in closed:
            self.close_slot(slot)
        return closed

    def slotted(self, handle: Any) -> bool:
        return isinstance(handle, SliceHandle)

    # -- the executor -----------------------------------------------------------------
    def start(self, spec: RunSpec) -> Any:
        if spec.slot is None:
            return self.fallback.start(spec)
        unit = start_unit(self.slices, spec.slot, "job", list(spec.argv), str(spec.cwd),
                          dict(spec.env), spec.log_path, spec.timeout_s, memfd=self._memfd,
                          environ=self._environ)
        return SliceHandle(unit or unit_of(spec.slot), spec.slot)

    def poll(self, handle: Any) -> int | None:
        if not isinstance(handle, SliceHandle):
            return self.fallback.poll(handle)
        if handle.exit_code is not None:
            return handle.exit_code
        proc = self._run(["systemctl", "show", f"{handle.name}.service",
                          *(f"--property={p}" for p in SHOW_PROPERTIES)])
        if proc.returncode != 0:
            raise ExecutorError(f"systemctl show {handle.name} failed: "
                                f"{(proc.stderr or '').strip()}")
        code, timed_out = exit_from_props(parse_show(proc.stdout))
        if code is not None:
            handle.exit_code, handle.timed_out = code, timed_out
        return code

    def timed_out(self, handle: Any) -> bool:
        if isinstance(handle, SliceHandle):
            return handle.timed_out
        return self.fallback.timed_out(handle)

    def stop(self, handle: Any) -> None:
        if not isinstance(handle, SliceHandle):
            self.fallback.stop(handle)
            return
        if not end_group(cgroups.slot_unit_group(handle.slot, self.root)):
            LOG.warning("%s kept processes this user cannot stop; closing its slot", handle.name)
            self.close_slot(handle.slot)
        if handle.exit_code is None:
            handle.exit_code = 143

    def freeze(self, handle: Any, on: bool) -> None:
        if not isinstance(handle, SliceHandle):
            self.fallback.freeze(handle, on)
            return
        try:
            self.slices.client.freeze(handle.slot, on)
        except SlicesError as exc:
            self.slices.lost(exc)
            raise ExecutorError(f"could not {'pause' if on else 'resume'} {handle.name}: "
                                f"{exc}") from exc

    def prioritize(self, handle: Any, on: bool) -> None:
        """The slot's level: its whole slice boosted, or back to normal."""
        if not isinstance(handle, SliceHandle):
            self.fallback.prioritize(handle, on)
            return
        try:
            self.slices.client.level(handle.slot, on)
        except SlicesError as exc:
            self.slices.lost(exc)
            raise ExecutorError(f"could not set the level of {handle.name}: {exc}") from exc

    def list_orphans(self) -> list[str]:
        """Today's orphan user units, and every job slot's unit (none is held at a start)."""
        found = self.fallback.list_orphans()
        try:
            units = self.slices.client.list()
        except SlicesError as exc:
            self.slices.lost(exc)
            units = []
        return [*found, *(unit_of(slot) for slot in job_slots(units))]

    def kill(self, name: str) -> None:
        slot = slot_of_name(name)
        if slot is None:
            self.fallback.kill(name)
        else:
            self.close_slot(slot)

    def systemctl(self, *args: str) -> Any:
        return self.fallback.systemctl(*args)
