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

from mulebox.common import fresh_data
from mulebox.common.errors import MuleboxError
from mulebox.common.ids import new_id
from mulebox.common.log import get_logger
from mulebox.common.redact import secret_values
from mulebox.worker import background, data_store, jobspec, runspec
from mulebox.worker.data_commands import BY_THE_NODE_S
from mulebox.worker.executor import RunSpec, unit_name

LOG = get_logger("worker.data")
LOOK_S = 60.0
POLL_S = 5.0
SAY_S = 15.0  # between readings for the coordinator
PATIENCE_S = 3600.0
CORES = 1.0


def _name(entry: data_store.Entry) -> tuple[str, str]:
    return entry.project, entry.source.name


def _names(said: Any) -> list[tuple[str, str]]:
    return [(one[0], one[1]) for one in said if isinstance(one, list) and len(one) == 2
            and all(isinstance(part, str) for part in one)] if isinstance(said, list) else []


class KeepingFresh:
    def _data_state(self) -> dict[str, Any]:
        return self.__dict__.setdefault("_data", {"next": 0.0, "unit": None, "what": None, "beside": None,
            "since": 0.0, "off": None, "asked": [], "said": None, "said_at": 0.0})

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
                LOG.info("fetching %s ended with exit %s", state["what"].folder.name, code)
                state["said"] = None
                state["unit"], state["next"] = None, now + LOOK_S
                return  # the next one a look later, so a broken one is no loop
            state["next"] = now + LOOK_S
            if not removing and self._ahead_able():
                self._data_next(now)
        except (MuleboxError, OSError) as exc:
            LOG.warning("what projects keep fresh: %s", exc)

    def _data_heard(self, body: dict[str, Any]) -> None:
        """A reply: what the owner switched off, and what is to be fetched now. A coordinator before
        1.204 says neither."""
        state = self._data_state()
        state["off"] = _names(body.get("data_off"))
        for name in _names(body.get("data_fetch")):
            if name not in state["asked"]:
                state["asked"].append(name)
                state["said"] = None
                if state["unit"] is None:
                    state["next"] = 0.0

    def _data_fields(self, now: float) -> dict[str, Any]:
        """For claims and heartbeats: what is kept fresh here (common/fresh_data.py)."""
        state = self._data_state()
        if state["said"] is None or now - state["said_at"] >= SAY_S:
            going = state["what"].folder if state["unit"] is not None else None
            state["said_at"] = now
            try:
                state["said"] = state["last"] = fresh_data.report([
                    {**data_store.said(one), "asked": _name(one) in state["asked"],
                     "fetching_since": state["since"] if one.folder == going else None}
                    for one in data_store.newest_of(data_store.entries(self.paths))], secret_values(self.node.job_env))
            except OSError as exc:  # a folder removed meanwhile: never a claim or heartbeat less
                LOG.warning("what projects keep fresh: %s", exc)
                state["said"] = state.get("last")
        return {"fresh_data": state["said"]}

    def _data_next(self, now: float) -> None:
        state, found = self._data_state(), data_store.entries(self.paths)
        if data_store.unused(found, now):
            state["beside"] = background.start_thread(lambda: self._data_remove(now))
            return
        quiet = not self.active and not self.finishing and not getattr(self.supervisor, "logs", None)
        if state["off"] is None:
            return  # the coordinator has not said yet what the owner switched off
        if self._health_report(now)["resting"]:
            return
        for asked in list(state["asked"]):  # Fetch now: beside jobs, and also what is off
            state["asked"].remove(asked)
            entry = next((one for one in data_store.newest_of(found) if _name(one) == asked), None)
            if entry is not None:
                self._data_start(entry, now, forced=True)
                return
        due = [one for one in found if _name(one) not in state["off"]
               and now - one.due_at() >= (0.0 if quiet else PATIENCE_S)]
        if due:
            self._data_start(min(due, key=lambda one: (one.due_at(), str(one.folder))), now)

    def _data_remove(self, now: float) -> None:
        for what in data_store.remove_unused(self.paths, self.node.name, now, self.docker):
            LOG.info("no run uses %s any more: removed", what)

    def _data_start(self, entry: data_store.Entry, now: float, forced: bool = False) -> None:
        job_id, state = new_id("job"), self._data_state()
        env = jobspec.build_env(job_id, (), runspec.base_path(self.machine), machine_env=self.machine.job_env)
        argv = (sys.executable, "-m", "mulebox", "data", "fetch", *(() if forced else ("--if-due",)),
                "--project", entry.project, entry.folder.name)
        state["what"], state["since"], state["said"] = entry, now, None
        LOG.info("fetching %s of %s", entry.folder.name, entry.project)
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
            LOG.info("stopping the fetch of %s", state["what"].folder.name)
            state["said"] = None
            state["beside"] = background.start_thread(lambda: self.executor.stop(unit))
        return state["beside"]
