"""The worker's service manager for GitHub runners on a node with slices (design.md, A boost that
reaches every part of a job, M16.14 step 5).

It wraps the systemd user-unit manager (services/systemd.py) and takes over what a runner's run
needs while slots are used (runner_slices.py); everything else, and every runner while slots are
not used, goes to the user units as before. Only the worker uses it: the CLI's manager knows no
slots, and its `runner stop` closes a listening runner's slot too (services/systemd.py).

- A `jit` runner (runner_start of its folder) and a `--once` round (once_start): a system unit
  `mulebox-run-<ULID>.service` in the slot of the grant it serves, its slot named in the folder
  first (runner_slots.py). Its state, stop and pause read and steer that unit and slot.
- A listening runner: `mulebox-listen-<name>.service` in its permanent slice. `tend` moves each
  listening runner its owner has enabled between the two layouts, only while it is idle (no
  reservation, no job process): with slots usable, its user unit stopped (left enabled, so its
  owner's choice is kept) and its system unit started; with `slices` off in node.toml, back. A
  runner whose system unit stopped (run.sh ended: no `Restart=` there) is started again by the
  next `tend`. With slices on and the service gone, a running system unit is left alone and a
  stopped runner is started as a user unit, so it never sits idle.
- Pause and boost of a run in a slot: `freeze` and `level` of its slot, which holds the runner's
  processes; a host runner's workflow containers stay where Docker puts them (runner_meter.py
  counts them as out of the boost's reach).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.log import get_logger
from mulebox.common.slices_feature import listen_unit, run_unit
from mulebox.runners import jit_files, layout, runner_mode, runner_slots
from mulebox.runners.runner_slices import ACTIVE, RunnerSlots
from mulebox.runners.supervise import worker_pids
from mulebox.services.base import RUNNING, ServiceError
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.sliced")
TEND_S = 30.0


class SlicedServices:
    def __init__(self, base: Any, slots: RunnerSlots, paths: NodePaths,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.base, self.slots, self.paths, self.clock = base, slots, paths, clock
        self._tended_at: float | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.base, name)

    def _folder(self, name: str) -> Path:
        return layout.runner_dir(self.paths, name)

    def _round(self, name: str) -> str | None:
        folder = self._folder(name)
        return runner_slots.round_slot(folder) if folder.is_dir() else None

    def _start_round(self, folder: Path, grant: Any, argv: list[str]) -> bool:
        """A round in its grant's slot; False when slots are not used or it cannot open."""
        slot = runner_slots.grant_slot(grant)
        runner_slots.clear(self.paths, folder)  # one an older round left
        if slot is None or not self.slots.open_held(self.paths, folder, slot):
            return False
        try:
            self.slots.start(slot, "run", argv, folder)
        except ServiceError:
            self.slots.close(slot)
            runner_slots.clear(self.paths, folder)
            raise
        return True

    # -- a runner's own service ---------------------------------------------------------
    def runner_start(self, name: str, folder: Path) -> None:
        info = jit_files.info(folder)
        if info is not None and self._start_round(folder, info.get("grant"),
                                                  [str(folder / "run.sh")]):
            LOG.info("just-in-time runner %s runs in a slot of its own", name)
            return
        self.base.runner_start(name, folder)  # a listening runner moves when idle (`tend`)

    def runner_stop(self, name: str) -> None:
        slot = self._round(name)
        if slot is not None:
            self.slots.close(slot)
        elif self.slots.active(listen_unit(name)):
            self.slots.close(name)
        self.base.runner_stop(name)

    def runner_state(self, name: str) -> str:
        slot = self._round(name)
        unit = run_unit(slot) if slot is not None else listen_unit(name)
        return RUNNING if self.slots.active(unit) else self.base.runner_state(name)

    def runner_restart(self, name: str) -> None:
        if self.slots.active(listen_unit(name)):
            self.slots.close(name)
            self._listen(name, self._folder(name))
        else:
            self.base.runner_restart(name)

    def _slot_of_run(self, name: str) -> str | None:
        """The slot `name`'s run is steered by: its round's, or its permanent one's."""
        slot = self._round(name)
        if slot is not None:
            return slot
        return name if self.slots.active(listen_unit(name)) else None

    def runner_freeze(self, name: str, on: bool) -> None:
        slot = self._slot_of_run(name)
        if slot is None:
            self.base.runner_freeze(name, on)
        else:
            self.slots.freeze(slot, on)

    def runner_boost(self, name: str, on: bool) -> None:
        slot = self._slot_of_run(name)
        if slot is None:
            self.base.runner_boost(name, on)
        else:
            self.slots.level(slot, on)

    # -- `--once` rounds ----------------------------------------------------------------
    def once_start(self, name: str, folder: Path) -> None:
        grant = (jit_files.read(folder / jit_files.ONCE) or {}).get("grant")
        if not self._start_round(folder, grant, [str(folder / "run.sh"), "--once"]):
            self.base.once_start(name, folder)

    def once_state(self, name: str) -> tuple[bool, int | None]:
        slot = self._round(name)
        if slot is None:
            return self.base.once_state(name)
        state, status = self.slots.unit_state(run_unit(slot))
        if state in ACTIVE:
            return True, None
        return False, (status if state == "failed" else 0)

    def once_stop(self, name: str) -> None:
        slot = self._round(name)
        if slot is None:
            self.base.once_stop(name)
            return
        self.slots.close(slot)
        if self.once_state(name)[0]:
            raise ServiceError(f"{run_unit(slot)} still runs after a stop")
        runner_slots.clear(self.paths, self._folder(name))

    def round_done(self, name: str) -> None:
        """A round that ended gives back its slot (once_host.py); the sweep retries a failure."""
        if self._round(name) is not None:
            self.slots.close_held(self.paths, self._folder(name))

    # -- moving listening runners between layouts -----------------------------------------
    def _listen(self, name: str, folder: Path) -> bool:
        if not self.slots.open(name):
            return False
        try:
            self.slots.start(name, "listen", [str(folder / "run.sh")], folder)
        except ServiceError as exc:
            LOG.warning("runner %s: %s", name, exc)
            self.slots.close(name)
            return False
        return True

    def tend(self, force: bool = False) -> None:
        """Every TEND_S, each listening runner in the layout it should have (this module's note)."""
        now = self.clock()
        if not force and self._tended_at is not None and now - self._tended_at < TEND_S:
            return
        self._tended_at = now
        for folder in layout.runner_folders(self.paths):
            meta = layout.read_meta(folder)
            if meta.get("isolated") or runner_mode.of(meta) != runner_mode.LISTEN:
                continue
            try:
                self._tend_one(folder.name, folder)
            except ServiceError as exc:
                LOG.warning("runner %s: could not settle its layout: %s", folder.name, exc)

    def _tend_one(self, name: str, folder: Path) -> None:
        if not self.base.runner_enabled(name):
            return  # stopped by its owner
        idle = not layout.is_busy(folder) and not worker_pids(folder)
        user = self.base.runner_user_active(name)
        if self.slots.active(listen_unit(name)):
            if not self.slots.on and idle:
                self.slots.close(name)
                self.base.runner_resume(name)
                LOG.info("runner %s listens in its user unit again (slices off)", name)
            return
        if self.slots.usable():
            if user and not idle:
                return
            self.base.runner_halt(name)  # also one restarting by itself, never two listeners
            if self._listen(name, folder):
                LOG.info("runner %s listens in its own slice", name)
                return
        if not self.base.runner_user_active(name):
            self.base.runner_resume(name)
