"""Jobs in slots of their own under `mulebox.slice`, as the worker loop tends them (design.md, A
boost that reaches every part of a job, M16.14; the executor is slice_exec.py).

Split from agent.py: `Agent` provides the rest (`node`, `executor`, `active`, `finishing`,
`kept`). Each step does what is due, on the loop (each is one local request with a time limit):

- before a job's spec is made (agent_skip.py), `_open_slot` opens its slot when slices are in
  use (slices_state.py), so its containers can be named into the slot's slice;
- after its cleanup (agent_end.py), `_close_slots` closes the slot, and a rerun's home's, whose
  containers that cleanup removed;
- every SWEEP_S, the sweep closes slots of jobs and GitHub runners' rounds the worker no longer
  holds, and listening runners' slices whose runner is gone (never a registered one's), and
  `mulebox.slice`
  takes node.toml's `slice_weight` when it changed;
- the machine report's `slices` (common/slices_feature.py) goes with every claim.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import ids
from mulebox.common.log import get_logger
from mulebox.runners import runner_slots
from mulebox.worker.job import ActiveJob
from mulebox.worker.slices_state import SliceState

LOG = get_logger("worker.agent")
SWEEP_S = 60.0
SHARE_S = 5.0


class Slotting:
    _slots_swept_at: float | None = None
    _slots_shared_at: float | None = None

    def _slices(self) -> Any:
        """The executor's SliceState, or None on an executor with no slots (a Mac's)."""
        return getattr(self.executor, "slices", None)

    def _open_slot(self, job: ActiveJob) -> str | None:
        """The job's slot, opened; None when the job runs as before."""
        state = self._slices()
        slot = ids.ulid_of(job.job_id)
        if state is None or slot is None or not state.usable(self.node):
            return None
        job.slot = slot if self.executor.open_slot(slot) else None
        return job.slot

    def _close_slots(self, job: ActiveJob) -> None:
        if self._slices() is None:
            return
        home = ids.ulid_of(job.home) if job.home else None
        for slot in dict.fromkeys(s for s in (job.slot, home) if s):
            self.executor.close_slot(slot)

    def _held_slots(self) -> set[str]:
        """The slots of every job this worker holds: running, finishing, kept for a rerun, and
        the homes reruns run with."""
        jobs: list[Any] = [*self.active.values(), *self.finishing, *self.kept.jobs.values()]
        named = [name for job in jobs for name in (job.job_id, getattr(job, "home", None)) if name]
        return {slot for name in named if (slot := ids.ulid_of(name))}

    def _slots_tick(self, now: float) -> None:
        state = self._slices()
        if state is None:
            return
        if self._slots_shared_at is None or now - self._slots_shared_at >= SHARE_S:
            self._slots_shared_at = now
            state.sync_share(self.node)
        if self._slots_swept_at is not None and now - self._slots_swept_at < SWEEP_S:
            return
        self._slots_swept_at = now
        if state.usable(self.node) or state.version is not None:  # off now: slots left still go
            for slot in self.executor.sweep(self._all_held, self._runners):
                LOG.warning("closed slot %s, of a job or runner this worker no longer holds", slot)

    def _all_held(self) -> set[str]:
        """Every slot in use: the jobs' and the GitHub runners' rounds (runner_slots.py)."""
        return self._held_slots() | runner_slots.held(self.paths)

    def _runners(self) -> set[str]:
        """The registered runners, whose permanent slices the sweep keeps."""
        return runner_slots.registered(self.paths)

    def _slices_report(self) -> dict[str, Any]:
        """The claim's `slices`; on a node with no slots (a Mac) unavailable, or off."""
        return (self._slices() or SliceState(None)).report(self.node)
