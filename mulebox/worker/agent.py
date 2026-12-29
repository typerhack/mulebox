"""The worker loop: recovery, claim, run, heartbeat, clean up, report. `Agent.step(now)` is one
iteration and does no sleeping; `serve()` runs recovery and then calls it until asked to stop.

Per job: fetch snapshot, prepare the workspace, `job_update running`, start the unit, then each
step ship new log text, poll it, heartbeat every 3 s with what it does (activity.py). It stops
on `cancel: true`, when the coordinator says it is over, or with no reply for 120 s (the lease).
Then: flush the log, `job_update cleaning`, remove what it left (cleaner.py, beside the loop in
background.py, so heartbeats go on while Docker is slow), `result`; a job holds its slot until
its result is out (agent_end.py). Project orders (orders.py), the disk sweep (storage_sweep.py)
and a supervisor's runner reservations (runners/supervise.py) are tended each step too.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.proc import HostLoad
from mulebox.common import start_note
from mulebox.common.config import NodeConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.common.status import PREPARE, TOOLCHAIN
from mulebox.worker import activity, advert, background, job_meter, live_config, runspec
from mulebox.worker import kept as kept_jobs
from mulebox.worker import contact, files_out, simulator, tool_path, toolchains, upgrade_left, xcode
from mulebox.worker import desktop_icon, internet
from mulebox.worker.agent_ahead import DownloadingAhead
from mulebox.worker.agent_data import KeepingFresh
from mulebox.worker.agent_end import HEARTBEAT_S, Ending
from mulebox.worker.agent_files import KeepingFiles
from mulebox.worker.agent_health import Checking
from mulebox.worker.agent_kept import Keeping
from mulebox.worker.agent_off import TurningOff
from mulebox.worker.agent_place import Placing
from mulebox.worker.agent_skip import Skipping
from mulebox.worker.agent_slots import Slotting
from mulebox.worker.orders import Ordering
from mulebox.worker.storage_sweep import Storing
from mulebox.worker.cleaner import Cleaner
from mulebox.worker.docker import Docker
from mulebox.worker.executor import Executor
from mulebox.worker.job import ActiveJob, floored, job_offset, outcome_for, uses_docker
from mulebox.worker.link import CoordinatorLink, LinkError, request
from mulebox.common.redact import StreamRedactor, secret_values
from mulebox.worker.logtail import LogTailer
from mulebox.worker.paths import NodePaths
from mulebox.worker.ports import PortPool
from mulebox.worker.relay_link import CLAIM_EVERY_S, LOG_EVERY_S, Pace

LOG, POLL_S = get_logger("worker.agent"), 0.5
FINISHING_POLL_S = 0.05  # an agent is waiting for this result, on nothing but this loop
LEASE_S = 120.0
RETRY_S = 5.0  # pause between calls after the coordinator failed to answer
SHUTDOWN_WAIT_S = 60.0  # for cleanups in progress; systemd allows the stop 90 s


class Agent(Ending, Skipping, Ordering, Storing, Checking, Keeping, KeepingFiles, Placing,
            Slotting, DownloadingAhead, KeepingFresh, TurningOff):
    def __init__(self, node: NodeConfig, link: CoordinatorLink, executor: Executor,
                 paths: NodePaths, clock: Callable[[], float] = time.time,
                 supervisor: Any = None, docker: Docker | None = None,
                 live: live_config.LiveConfig | None = None) -> None:
        self.node, self.link, self.executor, self.paths = node, link, executor, paths
        self.pace = Pace(link)  # a node in another place asks less often (relay_link.py)
        self.live = live  # node.toml followed while running (live_config.py), or None
        self.clock = clock
        self.supervisor = supervisor  # runners.supervise.Supervisor, or None
        self.upgrades_left = upgrade_left.Watcher(  # an upgrade whose waiter stopped (M32.6)
            paths.staging / "upgrades", paths.roots, upgrade_left.installed_program())
        self.docker = docker or Docker()
        self.cleaner = Cleaner(paths, node.name, docker, xcode.simulators())
        self.ports = PortPool()
        self.meter = activity.MachineMeter()
        # The machine's CPU, memory and fullest disk, sent with claims and heartbeats.
        self.host = HostLoad(roots=dict(node.roots))
        self.internet = internet.Watch()  # whether the node reaches the internet (M33.16)
        self.icon = desktop_icon.Watch(far=node.relay)  # its icon in the desktop's bar (M31.6)
        self.tools = tool_path.ToolPath(clock)  # the job PATH and the tools on it
        self.machine = runspec.Machine(node.name, paths, docker, self.ports, node.job_env,
                                       node.job_path)
        self.active: dict[str, ActiveJob] = {}
        self.finishing: list[ActiveJob] = []
        self.kept = kept_jobs.KeptJobs()  # failed jobs kept for a rerun (agent_kept.py)
        self.unkeeping: list[Any] = []  # their removals in progress
        self.install_toolchain = lambda paths, name, version: toolchains.install(
            paths, name, version, machine_env=node.job_env)
        self.retry_at = 0.0
        self.fresh = True  # tell the coordinator on the first claim that we (re)started
        self.contacted = False  # an upgrade's trial waits for this (worker/contact.py)
        self.last_reply = 0.0  # agent clock of the last answer from the coordinator

    # -- coordinator calls -------------------------------------------------------------
    def _online(self, now: float) -> bool:
        return now >= self.retry_at

    def _call(self, msg: Message, now: float) -> Message:
        try:
            reply = self.link.call(msg)
        except LinkError as exc:
            LOG.warning("coordinator unreachable: %s", exc)
            self.retry_at = now + RETRY_S
            raise
        self.last_reply = max(self.last_reply, now)
        if reply.type is MessageType.ERROR:
            LOG.warning("coordinator refused %s: %s", msg.type, reply.body.get("message"))
        elif not self.contacted:
            self._contacted()
        return reply

    def _contacted(self) -> None:
        try:
            contact.record(self.paths)
            self.contacted = True
        except (OSError, MuleboxError) as exc:
            LOG.warning("could not record the coordinator's reply: %s", exc)

    def _sender(self, now: float) -> Callable[[Message], Message]:
        return lambda msg: self._call(msg, now)

    def recover(self) -> None:
        """Stop orphan `mulebox-job-*` units, then clean what jobs left behind."""
        for name in self.executor.list_orphans():
            LOG.warning("stopping orphan unit %s", name)
            self.executor.kill(name)
        for what in self.cleaner.recover():
            LOG.warning("cleaned up leftover job %s", what)
        if files_out.leftovers(self.paths.staging, self.paths.roots):
            LOG.warning("removed kept-files packs an earlier worker left")

    def step(self, now: float | None = None) -> None:
        now = self.clock() if now is None else now
        self._settings()
        self._health_tick(now)  # the node's checks (agent_health.py)
        self.internet.tick(now)
        self._slots_tick(now)  # jobs' slots under mulebox.slice (agent_slots.py)
        for job in list(self.active.values()):
            self._tend(job, now)
        for job in list(self.finishing):
            self._deliver(job, now)
        self._kept_tick(now)
        self._ahead_tick(now)  # downloads for jobs in line (agent_ahead.py)
        self.upgrades_left.tick(now)
        if self.supervisor is not None and self._online(now):
            try:
                self.supervisor.tick(now, self._sender(now))
            except LinkError:
                pass
        turning_off = self._takes_none()  # `mulebox off` (agent_off.py)
        removing = self._housekeeping(now) if self._online(now) else self._removing()
        self._data_tick(now, removing or turning_off)  # what projects keep fresh (agent_data.py)
        if self._online(now) and not removing and not turning_off and (
                self._free_slots() > 0 or self._place_free()) and self.pace.due(
                "claim", now, CLAIM_EVERY_S, (len(self.active), len(self.finishing))):
            self._claim(now)

    def _settings(self, reply: dict[str, Any] | None = None) -> dict[str, Any]:
        """Take a hand edit of node.toml, or a change in a coordinator's `reply`; what to report."""
        self._take_replies(reply)  # project orders and keep marks come the same way
        self._health_asked(reply)
        if self.live is not None:
            self.node = self.live.follow(self.node, reply) if reply else self.live.check(self.node)
            if hasattr(self.link, "cluster_slots"):
                self.link.cluster_slots = self.node.slots  # the local coordinator's least (link.py)
        self.machine = runspec.following(self.machine, self.node.job_path,
                                         self.tools.current(self.node.job_path))
        return live_config.report(self.node, self.live.error if self.live else None)

    def _free_slots(self) -> int:
        """A slot is free only after its job's cleanup and result; a job beside the slots holds
        none (agent_place.py)."""
        return self.node.slots - len(self.active) - len(self.finishing) + self._in_place()

    def wait_s(self) -> float:
        """How long `serve` waits before the next step."""
        return FINISHING_POLL_S if self.finishing else POLL_S

    def _claim(self, now: float) -> None:
        fields = advert.fields(self.node, self.paths, self.host, self.tools.commands,
                               self._slices_report())
        msg = request(MessageType.CLAIM,
                      **self._with_place(self._claim_body(fields, self._free_slots(), now)),
                      restarted=self.fresh, ahead=self._ahead_able() or bool(self._ahead_state()["going"]),
                      settings=self._settings(), **self._storage_fields(),
                      **self._kept_fields(now), **self.internet.fields(), **self.icon.fields(now),
                      **self._data_fields(now))
        try:
            reply = self._call(msg, now)
        except LinkError:
            return
        self._settings(reply.body)
        if reply.type is not MessageType.ERROR:
            self.internet.follow(reply.body)
            self.fresh = False  # the coordinator has released our old jobs
            self._placed(reply.body)
            self._ahead_heard(reply.body)
            self._data_heard(reply.body)
        if reply.type is MessageType.CLAIM_OK:
            self._start(reply.body, now)

    def _start(self, claim: dict[str, Any], now: float) -> None:
        claim = floored(claim, self.node.isolation)
        job_id, attempt_id = claim["job_id"], claim["attempt_id"]
        project = claim["project"]
        safe = self.paths.is_safe_job(project, job_id)
        log_path = self.paths.job_dir(project, job_id) / "out.log" if safe else None
        tailer = LogTailer(log_path, job_id, attempt_id, request,
                           StreamRedactor(secret_values(self.node.job_env)), clock=self.clock,
                           offset=job_offset(claim))
        job = ActiveJob(job_id, attempt_id, project, tailer, started_at=now, last_heartbeat=now,
                        uses_docker=uses_docker(claim),
                        take=[p for p in claim.get("take") or [] if isinstance(p, str)],
                        keep_files=[p for p in claim.get("keep_files") or [] if isinstance(p, str)],
                        uses_simulator=simulator.wanted(claim))
        job.meter = job_meter.for_job(job_id, job.uses_docker, self.docker, self.executor,
                                      lambda: job.slot, lambda: job.tree)
        self.active[job_id] = job
        job.steps.begin(PREPARE, now)
        LOG.info("claimed %s (%s, attempt %s)", job_id, project, attempt_id)
        job.launch = lambda when: self._launch(job, claim, log_path, when)
        job.unkept = self._kept_before(job, claim)  # removed first (agent_kept.py)
        try:
            gaps = toolchains.missing(self.paths, claim.get("toolchain") or {})
        except MuleboxError as exc:
            self._not_started(job, exc, now)
            return
        ahead = self.link.expect(job_id) if self.pace.far else None  # a slow line: beside the loop
        if not gaps and not job.unkept and ahead is None:
            job.launch(now)
            return
        if gaps:
            job.steps.begin(TOOLCHAIN, now)
            names = ", ".join(" ".join(gap) for gap in gaps)
            tailer.note(f"mulebox: installing {names} on this machine, once for every job "
                        "after it\n")
        job.install = background.start_thread(lambda: (
            self._clean_all_kept(job.unkept),
            gaps and toolchains.install_missing(self.paths, gaps, self.install_toolchain),
            ahead and ahead()))

    def _launch(self, job: ActiveJob, claim: dict[str, Any], log_path: Path, now: float) -> None:
        try:
            self._ahead_came(job)
            spec = self._prepare(job, claim, log_path)
            reply = self._call(request(MessageType.JOB_UPDATE, job_id=job.job_id,
                                       state=JobState.RUNNING.value, attempt_id=job.attempt_id),
                               now)
            if reply.type is MessageType.ERROR or reply.body.get("cancel"):
                self._end(job, Outcome.CANCELLED, None, now)
                return
            job.handle = self.executor.start(spec)
            self._command_started()  # a streak of failed starts ends (health.py)
        except LinkError:
            self._end(job, Outcome.INTERRUPTED, None, now)
        except (MuleboxError, OSError) as exc:
            self._not_started(job, exc, now)

    def _not_started(self, job: ActiveJob, exc: Exception, now: float) -> None:
        LOG.error("job %s could not start: %s", job.job_id, exc)
        job.tailer.note(start_note.lines(exc))
        self._start_failed(job, now)  # its result waits for the node's check
        self._end(job, Outcome.FAILED, None, now)

    def _after_install(self, job: ActiveJob, now: float) -> None:
        task, job.install = job.install, None
        self._released(job.unkept)
        if isinstance(task.error, LinkError):
            LOG.error("job %s: %s", job.job_id, task.error)
            self._end(job, Outcome.INTERRUPTED, None, now)
        elif task.error is not None:
            self._not_started(job, task.error, now)
        else:
            job.steps.begin(PREPARE, now)
            job.launch(now)

    def _tend(self, job: ActiveJob, now: float) -> None:
        self.meter.update(now)
        job.meter.update(now, job.steps.stage)
        job.last_output = now if job.tailer.read_new() else job.last_output
        if self._online(now) and self.pace.due(f"log {job.job_id}", now, LOG_EVERY_S):
            try:
                job.tailer.send(self._sender(now))
            except LinkError:
                pass
        if job.install is not None and job.install.done:
            self._after_install(job, now)
            if job.job_id not in self.active:
                return
        code = self.executor.poll(job.handle) if job.handle is not None else None
        if code is not None:
            self._end(job, outcome_for(code, self.executor.timed_out(job.handle)), code, now)
            return
        if now - job.last_heartbeat >= HEARTBEAT_S and self._online(now):
            self._heartbeat(job, now)
        silent = now - max(job.started_at, self.last_reply)
        if job.job_id in self.active and silent >= LEASE_S:
            LOG.error("no reply from the coordinator for %.0f s; stopping %s",
                      silent, job.job_id)
            self._end(job, Outcome.INTERRUPTED, None, now)

    def _ping(self, job: ActiveJob, now: float) -> Message | None:
        job.last_heartbeat = now
        msg = request(MessageType.HEARTBEAT, job_id=job.job_id, lease="worker",
                      attempt_id=job.attempt_id, load=self.host.sample(), settings=self._settings(),
                      **self._storage_fields(), **self._heartbeat_health(now),
                      **self._kept_fields(now), **self.internet.fields(), **self.icon.fields(now),
                      **self._data_fields(now), activity=activity.report(
                          self.meter, job.meter, job.started_at, job.last_output,
                          job.steps.stage, job.steps.last_line, now, *job.tailer.readings()))
        try:
            return self._call(msg, now)
        except LinkError:
            return None

    def _heartbeat(self, job: ActiveJob, now: float) -> None:
        reply = self._ping(job, now)
        if reply is None:
            return
        self._settings(reply.body)
        if reply.type is not MessageType.ERROR:
            self.internet.follow(reply.body)
            self._place_heard(reply.body)
            self._data_heard(reply.body)
        if reply.body.get("cancel"):
            LOG.info("cancel requested for %s", job.job_id)
            self._end(job, Outcome.CANCELLED, None, now)
        elif reply.type is MessageType.ERROR or reply.body.get("state") == JobState.FINISHED:
            LOG.warning("coordinator no longer runs %s; stopping it", job.job_id)
            self._end(job, Outcome.INTERRUPTED, None, now)
        else:
            job.controls.follow(reply.body, job, self.executor, self.docker)

    def shutdown(self, now: float | None = None) -> None:
        """Stop every running job as interrupted and try to report once."""
        now = self.clock() if now is None else now
        for job in list(self.active.values()):
            self._end(job, Outcome.INTERRUPTED, None, now)
        deadline = time.monotonic() + SHUTDOWN_WAIT_S
        fetching = self._data_stop()
        for task in [*self._ahead_shutdown(), *self._kept_shutdown(now), *([fetching] if fetching else [])]:
            task.wait(max(0.0, deadline - time.monotonic()))
        for job in list(self.finishing):
            if job.cleanup is not None:
                job.cleanup.wait(max(0.0, deadline - time.monotonic()))
            self._deliver(job, now)
