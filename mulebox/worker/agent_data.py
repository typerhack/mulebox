"""The node's own fetches of what projects keep fresh (design.md, Data a project keeps fresh;
M16.23): one at a time, in a unit of its own at one core, never in a job's slot.

It waits for a moment with no job or GitHub run here, at most PATIENCE_S past its time, as a busy
node may have none. The unit runs `mulebox data fetch` (data_commands.py), so a fetch here and one
in a run are the same.
None starts, and one that runs is stopped, while the node removes folders (a retired project's among them), and
where every job is isolated: a project's command never runs there unwalled.

Split from agent.py: `Agent` provides the rest.
"""

from __future__ import annotations

import sys
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_id
from mulebox.common.log import get_logger
from mulebox.worker import background, data_store, jobspec, runspec
from mulebox.worker.data_commands import BY_THE_NODE_S
from mulebox.worker.executor import RunSpec, unit_name

LOG = get_logger("worker.data")
LOOK_S = 60.0
POLL_S = 5.0
PATIENCE_S = 3600.0
CORES = 1.0


class KeepingFresh:
    def _data_state(self) -> dict[str, Any]:
        return self.__dict__.setdefault("_data", {"next": 0.0, "unit": None, "what": "", "beside": None})

    def _data_tick(self, now: float, removing: bool) -> None:
        state = self._data_state()
        if state["unit"] is not None and (removing or not self._ahead_able()):
            self._data_stop()
            state["next"] = now + LOOK_S
        if now < state["next"] or (state["beside"] is not None and not state["beside"].done):
            return
        try:
            if state["unit"] is not None:
                state["next"] = now + POLL_S
                code = self.executor.poll(state["unit"])
                if code is None:
                    return
                LOG.info("fetching %s ended with exit %s", state["what"], code)
                state["unit"], state["next"] = None, now + LOOK_S
                return  # the next one a look later, so a broken one is no loop
            state["next"] = now + LOOK_S
            if not removing and self._ahead_able():
                self._data_next(now)
        except (MuleboxError, OSError) as exc:
            LOG.warning("what projects keep fresh: %s", exc)

    def _data_next(self, now: float) -> None:
        found = data_store.entries(self.paths)
        if data_store.unused(found, now):
            self._data_state()["beside"] = background.start_thread(lambda: self._data_remove(now))
            return
        quiet = not self.active and not self.finishing and not getattr(self.supervisor, "logs", None)
        due = [one for one in found if now - one.due_at() >= (0.0 if quiet else PATIENCE_S)]
        if due and not self._health_report(now)["resting"]:
            self._data_start(min(due, key=lambda one: (one.due_at(), str(one.folder))), now)

    def _data_remove(self, now: float) -> None:
        for what in data_store.remove_unused(self.paths, self.node.name, now, self.docker):
            LOG.info("no run uses %s any more: removed", what)

    def _data_start(self, entry: data_store.Entry, now: float) -> None:
        job_id, state = new_id("job"), self._data_state()
        env = jobspec.build_env(job_id, (), runspec.base_path(self.machine), machine_env=self.machine.job_env)
        argv = (sys.executable, "-m", "mulebox", "data", "fetch", "--if-due",
                "--project", entry.project, entry.folder.name)
        state["what"] = f"{entry.folder.name} of {entry.project}"
        LOG.info("fetching %s", state["what"])
        state["unit"] = self.executor.start(RunSpec(
            name=unit_name(job_id) + "-data", argv=argv, cwd=entry.folder, env=env,
            log_path=entry.folder / "unit.log", timeout_s=BY_THE_NODE_S + 120, cores=CORES))
        state["next"] = now + POLL_S

    def _data_stop(self) -> background.Task | None:
        """Stop the fetch, beside the loop as that can take seconds; who removes its files waits
        for the answer. None: nothing runs."""
        state = self._data_state()
        unit, state["unit"] = state["unit"], None
        if unit is not None:
            LOG.info("stopping the fetch of %s", state["what"])
            state["beside"] = background.start_thread(lambda: self.executor.stop(unit))
        return state["beside"]
