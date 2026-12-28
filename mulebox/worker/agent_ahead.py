"""Downloads for jobs that wait in line, beside the slots (docs/design.md, Downloads while a job
waits in line; M16.22). The coordinator decides which and how many (coordinator/ahead.py).

Once a claim's reply says `ahead`, the worker asks (`ahead`) for the jobs to download for, telling
how those it has go. Each gets its files in the job's own folder and one unit capped at one core
(ahead_script.py); the folder is gone before the job is said to be ready, so its slot starts as
always. No output for STALL_S while the node receives next to nothing ends it, as failed, and no output
for SILENT_S does whatever the node receives, as that may be another job's. A node
where every job is isolated asks for none: a project's own command never runs there unwalled.

Split from agent.py: `Agent` provides the rest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mulebox.common import isolation
from mulebox.common.archive import extract_tar
from mulebox.common.download_watch import MAX_TEXT
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.common.redact import StreamRedactor, secret_values
from mulebox.worker import ahead_script, background, toolchains, workspace
from mulebox.worker.link import LinkError, request
from mulebox.worker.logtail import LogTailer

LOG = get_logger("worker.ahead")
GOING_S = 3.0  # between asks while something downloads, or a job waits for its turn
IDLE_S = 5.0
STALL_S = 300.0
SILENT_S = 1800.0
CLEAN_AGAIN_S = 10.0
CAME_KEPT = 50
QUIET_KIB_S = 8.0  # the node receives less than this: nothing downloads


@dataclass
class Download:
    job_id: str
    project: str
    claim: dict[str, Any]
    moved_at: float
    said_at: float  # its last output
    told_at: float  # systemd last told how it goes
    tailer: LogTailer
    task: background.Task | None = None  # getting it ready, or cleaning up after it
    ready: Any = None  # (RunSpec, Images) once prepared, None: nothing to download
    handle: Any = None
    worked: bool | str | None = None  # known once it ended
    clean_at: float | None = None  # when to clean up again, after that failed
    stopped: bool = False
    stopping: bool = False  # the coordinator no longer wants it
    seen: dict[str, Any] = field(default_factory=dict)
    came: list[str] = field(default_factory=list)  # where each image came from, for the job's own log


def _silent(one: Download, now: float) -> dict[str, Any]:
    """The reading of a step whose output gives no amount: that it goes on, and what it said last."""
    return {"what": "step", "quiet_s": round(now - one.said_at, 1),
            "last_line": (one.tailer.steps.last_line or "")[:MAX_TEXT] or None}


class DownloadingAhead:
    def _ahead_state(self) -> dict[str, Any]:
        return self.__dict__.setdefault("_ahead", {
            "offered": False, "next": 0.0, "going": {}, "done": {}, "came": {}})

    def _ahead_able(self) -> bool:
        return self.node.isolation != isolation.CONTAINER and not self.pace.far

    def _ahead_heard(self, reply: dict[str, Any]) -> None:
        """A claim's reply: whether to ask, and at once when a job waits for its download."""
        state = self._ahead_state()
        state["offered"] = reply.get("ahead") is True and self._ahead_able()
        if reply.get("ahead_now") is True and state["next"]:
            state["next"] = min(state["next"], state.get("asked", 0.0) + 1.0)

    def _ahead_tick(self, now: float) -> None:
        state = self._ahead_state()
        for one in list(state["going"].values()):
            one.stopping = one.stopping or not self._ahead_able()  # its settings changed
            self._ahead_tend(one, now)
        due = state["done"] or now >= state["next"]
        if state["offered"] and self._ahead_able() and due and self._online(now):
            self._ahead_ask(state, now)

    def _ahead_ask(self, state: dict[str, Any], now: float) -> None:
        going, done = state["going"], dict(state["done"])
        try:
            reply = self._call(request(
                MessageType.AHEAD, worker=self.node.name, done=done,
                going={k: one.seen or None for k, one in going.items() if not one.stopping},
                ending=sum(one.stopping for one in going.values()),
                rest=bool(self._health_report(now)["resting"])), now)
        except LinkError:
            return
        state["asked"], state["next"] = now, now + (GOING_S if going else IDLE_S)
        if reply.type is not MessageType.AHEAD_OK:
            state["offered"] = False  # until a claim's reply offers it again
            return
        for job_id in done:
            state["done"].pop(job_id, None)
        for job_id in reply.body.get("stop") or []:
            if job_id in going:
                LOG.info("%s left the line or waits for its owner; its download stops", job_id)
                going[job_id].stopping = True
        for claim in reply.body.get("jobs") or []:
            self._ahead_start(claim, now)

    def _ahead_start(self, claim: dict[str, Any], now: float) -> None:
        state, job_id, project = self._ahead_state(), claim["job_id"], claim["project"]
        if job_id in state["going"]:
            return  # the last one is still being cleaned up; asked again when it is silent
        if not self.paths.is_safe_job(project, job_id):
            state["done"][job_id] = False
            return
        tailer = LogTailer(self.paths.job_dir(project, job_id) / "out.log", job_id, "", request,
                           StreamRedactor(secret_values(self.node.job_env)), clock=self.clock)
        tailer.dropped = True  # read for how far it is; the job's own log starts with the job
        one = state["going"][job_id] = Download(job_id, project, claim, now, now, now, tailer)
        LOG.info("downloading for %s (%s) while it waits", job_id, project)
        one.task = background.start_thread(lambda: self._ahead_prepare(one))

    def _ahead_prepare(self, one: Download) -> None:
        """Beside the loop: the job's files, its toolchains, what it needs."""
        scratch = workspace.job_dir(self.paths, one.project, one.job_id)
        snapshot = scratch / "snapshot.tar.gz"
        self.link.fetch_snapshot(one.job_id, snapshot)
        src = extract_tar(snapshot, scratch / "files", self.paths.roots)
        chain = one.claim.get("toolchain") or {}
        gaps = toolchains.missing(self.paths, chain)
        if gaps and not one.stopping:
            toolchains.install_missing(self.paths, gaps, self.install_toolchain)
        one.ready = ahead_script.build(self.machine, one.job_id, one.claim, src, scratch,
                                       toolchains.path_for(self.paths, chain))

    def _ahead_tend(self, one: Download, now: float) -> None:
        if one.task is not None:
            if one.task.done:
                self._ahead_task_ended(one, now)
            return
        if one.worked is not None:  # its cleanup failed
            if now >= (one.clean_at or 0.0):
                self._ahead_clean(one, stop=not one.stopped)
            return
        self.meter.update(now)
        if one.tailer.read_new():
            one.moved_at = one.said_at = now
        elif (self.meter.net_kib_s or 0.0) >= QUIET_KIB_S:
            one.moved_at = now
        watch, _ = one.tailer.readings()
        one.seen = (watch.reading(now) if watch is not None else None) or _silent(one, now)
        try:
            code = self.executor.poll(one.handle)
        except MuleboxError as exc:
            LOG.warning("cannot tell how the download for %s goes: %s", one.job_id, exc)
            if now - one.told_at < STALL_S:
                return
            code = None
        else:
            one.told_at = now
        stalled = (now - one.moved_at >= STALL_S or now - one.said_at >= SILENT_S
                   or now - one.told_at >= STALL_S)
        if code is None and not stalled and not one.stopping:
            return
        one.tailer.finish()  # what it wrote since: the last image's mark
        one.worked = code == 0
        if not one.worked and not one.stopping:
            LOG.warning("the download for %s %s; last line: %s", one.job_id,
                        "stalled" if code is None else f"failed (exit {code})",
                        one.tailer.steps.last_line)
        self._ahead_clean(one, stop=code is None)

    def _ahead_task_ended(self, one: Download, now: float) -> None:
        task, one.task = one.task, None
        if one.worked is not None:  # that was its cleanup
            if task.error is not None:
                LOG.warning("could not clean up the download for %s, trying again: %s", one.job_id, task.error)
                one.clean_at = now + CLEAN_AGAIN_S  # not ready before: its slot needs the folder
                return
            state = self._ahead_state()
            state["going"].pop(one.job_id, None)
            if not one.stopping:
                state["done"][one.job_id] = one.worked
                state["came"][one.job_id] = one.came, one.tailer.pulls.tries
                while len(state["came"]) > CAME_KEPT:  # of jobs that left the line since
                    state["came"].pop(next(iter(state["came"])))
            return
        if task.error is not None:
            LOG.warning("could not download for %s: %s", one.job_id, task.error)
        look = one.claim.get("check") is True and one.ready is not None
        if task.error is None and one.ready is not None and not one.stopping and not look:
            try:
                one.handle = self.executor.start(one.ready[0])
                one.moved_at = one.said_at = one.told_at = now
                return
            except (MuleboxError, OSError) as exc:
                LOG.warning("could not download for %s: %s", one.job_id, exc)
                one.worked = False
        one.worked = one.worked is None and task.error is None
        if look and one.worked:
            one.worked = "more"  # it lacks something, and waits for its turn
        self._ahead_clean(one, stop=False)

    def _ahead_clean(self, one: Download, stop: bool) -> None:
        one.stopped = not stop

        def work() -> None:
            if stop:
                self.executor.stop(one.handle)
                one.stopped = True
            if one.ready is not None:
                ahead_script.note_images(self.machine, one.ready[1])
                one.came = one.came or ahead_script.came_from(one.ready[0].log_path)
            self.cleaner.clean(one.project, one.job_id, uses_docker=False)
        one.task = background.start_thread(work)

    def _ahead_came(self, job: Any) -> None:
        """Its images were downloaded in line: the job's own log says from where."""
        came, tries = self._ahead_state()["came"].pop(job.job_id, ((), ()))
        job.tailer.pulls.tries += tries
        for line in came:
            job.tailer.note(f"{line}, while the job waited in line\n")

    def _ahead_shutdown(self) -> list[background.Task]:
        """Stop what runs; the coordinator hears of it by the restart."""
        tasks = []
        for one in self._ahead_state()["going"].values():
            one.stopping = True
            if one.handle is not None and one.worked is None:
                one.worked = False
                self._ahead_clean(one, stop=True)
            tasks += [one.task] if one.task is not None else []
        return tasks
