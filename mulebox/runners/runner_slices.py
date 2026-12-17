"""GitHub runners' units in slots under `mulebox.slice`, through the root service mulebox-slices
(design.md, A boost that reaches every part of a job, M16.14 step 5).

What a runner's unit needs of the service, in one place for sliced_services.py and place.py:
whether slots are used now (node.toml's `slices`, the service answering protocol 1,
worker/slices_state.py), opening and closing a slot, starting a unit in it (worker/slice_exec.py
`start_unit`: the environment in a sealed memfd, never a unit's property), its level and its
freeze, and a system unit's state, read with `systemctl show`, which needs no privilege.

A runner's unit gets what its user unit's template gave it (mulebox-runner@.service):
`RUNNER_MANUALLY_TRAP_SIG=1`, so run.sh passes a stop on to the listener, in its folder. Its
output goes to LOG_FILE in the runner's folder, made new at each start, where the journal had
it before: the service passes only files the worker opened. The service's units stop in 10 s,
where the template allowed 5 minutes; mulebox moves a runner between layouts only while it is
idle, so only a runner stopped by its owner mid-run feels it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from mulebox.common.config import NodeConfig
from mulebox.common.log import get_logger
from mulebox.runners import runner_slots
from mulebox.services.base import ServiceError
from mulebox.worker import slices_env
from mulebox.worker.executor import ExecutorError
from mulebox.worker.paths import NodePaths
from mulebox.worker.slice_exec import start_unit
from mulebox.worker.slices_client import SlicesError
from mulebox.worker.slices_state import SliceState
from mulebox.worker.systemd import Runner, default_runner, parse_show

LOG = get_logger("runners.slices")
LOG_FILE = ".mulebox-unit.log"
RUNNER_ENV = {"RUNNER_MANUALLY_TRAP_SIG": "1"}
NO_SLOT = "slices.no_slot"
ACTIVE = ("active", "activating", "deactivating", "reloading")


class RunnerSlots:
    def __init__(self, slices: SliceState, node: Callable[[], NodeConfig],
                 run: Runner = default_runner,
                 memfd: Callable[[bytes], int] = slices_env.sealed_memfd,
                 environ: Callable[[dict[str, str]], dict[str, str]] = slices_env.job_environment
                 ) -> None:
        self.slices, self.node, self._run = slices, node, run
        self._memfd, self._environ = memfd, environ

    @property
    def on(self) -> bool:
        """node.toml's `slices`, whether or not the service answers."""
        return bool(self.node().slices)

    def usable(self) -> bool:
        return self.slices.usable(self.node())

    def open(self, slot: str) -> bool:
        try:
            self.slices.client.open(slot)
        except SlicesError as exc:
            LOG.warning("could not open slot %s, so it runs as before: %s", slot, exc)
            self.slices.lost(exc)
            return False
        return True

    def close(self, slot: str) -> None:
        try:
            self.slices.client.close(slot)
        except SlicesError as exc:
            LOG.warning("could not close slot %s (the sweep tries again): %s", slot, exc)
            self.slices.lost(exc)

    def open_held(self, paths: NodePaths, folder: Path, slot: str) -> bool:
        """Open `slot` for the run in `folder`, named there first so the sweep never closes it
        (runner_slots.py); False, nothing left named, when slots are not used or it cannot open."""
        if not self.usable():
            return False
        runner_slots.write(paths, folder, slot)
        if self.open(slot):
            return True
        runner_slots.clear(paths, folder)
        return False

    def close_held(self, paths: NodePaths, folder: Path) -> None:
        """Close the slot named in `folder`, if any, and forget it."""
        slot = runner_slots.read(folder)
        if slot is not None:
            self.close(slot)
            runner_slots.clear(paths, folder)

    def start(self, slot: str, kind: str, argv: list[str], folder: Path) -> str:
        """Start a runner's unit of `kind` (`listen` or `run`) in the open `slot`, in `folder`."""
        log = folder / LOG_FILE
        try:
            log.write_bytes(b"")  # made new each start, as a journal would roll
            return start_unit(self.slices, slot, kind, argv, str(folder), dict(RUNNER_ENV), log,
                              memfd=self._memfd, environ=self._environ)
        except (ExecutorError, OSError) as exc:
            raise ServiceError(f"could not start the {kind} unit of slot {slot}: {exc}") from exc

    def level(self, slot: str, boosted: bool) -> None:
        """Set the slot's level; a slot already closed needs none when set back to normal."""
        self._ask(lambda: self.slices.client.level(slot, boosted), f"set the level of {slot}",
                  missing_ok=not boosted)

    def freeze(self, slot: str, on: bool) -> None:
        self._ask(lambda: self.slices.client.freeze(slot, on),
                  f"{'pause' if on else 'resume'} slot {slot}", missing_ok=not on)

    def _ask(self, call: Callable[[], object], what: str, missing_ok: bool = False) -> None:
        try:
            call()
        except SlicesError as exc:
            if missing_ok and exc.error_code == NO_SLOT:
                return
            self.slices.lost(exc)
            raise ServiceError(f"could not {what}: {exc}") from exc

    def unit_state(self, unit: str) -> tuple[str, int | None]:
        """A system unit's ActiveState (`not-found` when not loaded) and its main process's exit
        status when known."""
        done = self._run(["systemctl", "show", unit,
                          "--property=LoadState,ActiveState,ExecMainStatus"])
        if done.returncode != 0:
            raise ServiceError(f"systemctl show {unit} failed: {(done.stderr or '').strip()}")
        props = parse_show(done.stdout or "")
        status = props.get("ExecMainStatus", "")
        state = "not-found" if props.get("LoadState") == "not-found" else \
            props.get("ActiveState", "inactive")
        return state, int(status) if status.isdigit() else None

    def active(self, unit: str) -> bool:
        try:
            return self.unit_state(unit)[0] in ACTIVE
        except ServiceError:
            return False


def runner_slots_for(executor: object, services: object,
                     node: Callable[[], NodeConfig]) -> RunnerSlots | None:
    """The runners' slots on a node whose executor has slices (worker/slice_exec.py) and whose
    runners are systemd units; None elsewhere (a Mac), where runners run as before."""
    slices = getattr(executor, "slices", None)
    if not isinstance(slices, SliceState) or slices.client is None \
            or getattr(services, "kind", None) != "systemd":
        return None
    return RunnerSlots(slices, node)
