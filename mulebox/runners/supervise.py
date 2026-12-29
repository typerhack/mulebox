"""Supervision of runner reservations held on this worker (docs/interfaces-m3.md).

A crashed runner never calls its job-completed hook, so the worker watches its own
reservations: every 10 s it asks the coordinator for them (`runner_jobs`). While the
runner's job process (`Runner.Worker`, found through /proc) is alive, a granted
reservation gets a worker heartbeat, which renews its lease and carries what the job does: its
CPU, its compose containers' included (runner_meter.py), the step it is on, and what that step
downloads (live_log.py, common/download_watch.py), for its card on the dashboard. The traffic
beside a download is the job's own for an isolated runner, else the node's. Once the process has
been gone for 60 s the reservation is released as `interrupted`. A granted reservation's steps and
output also go into its log from the runner's own files, every second (live_log.py), and its
steps as rows in a `steps` report, for its progress (ci_steps.py); a coordinator before 1.82
refuses that report, and it is then not sent again for that job. Pause and
boost asked for a running reservation are applied to its runner each round (runner_controls.py).

`runner_alive` reads `/proc/<pid>/cmdline` and `/proc/<pid>/cwd`; a Mac has no /proc, so there
`runner_alive_ps` reads the command line of every process from one `ps` listing and looks for one
that is the runner's own `bin/Runner.Worker` (the listener starts it by its full path). `ps` joins
the arguments with spaces, so the path is matched at the start of the line, where a folder with a
space in it still matches and a `tail -f .../Runner.Worker` does not. The proc root, the listing
and the whole check are injectable, so this runs in tests on any system.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common import command
from mulebox.common.config_reader import NAME_RE
from mulebox.common.log import get_logger
from mulebox.common.mounts import is_within
from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.common.redact import Redactor, StreamRedactor
from mulebox.common.slices_feature import reach
from mulebox.runners.live_log import RunnerLog
from mulebox.runners.runner_controls import RunnerControls
from mulebox.runners.runner_meter import RunnerMeter
from mulebox.worker.activity import MachineMeter
from mulebox.worker.link import request

LOG = get_logger("runners.supervise")
SUPERVISE_S = 10.0
GONE_S = 60.0
FOLLOW_S = 1.0
CLOCK_SLACK_S = 120.0  # the coordinator's clock may differ from this machine's
PROC_ROOT = Path("/proc")
WORKER_NAMES = frozenset({"Runner.Worker", "Runner.Worker.dll"})
PLACE_MARKER = ".mulebox-place"  # place.py: the container an isolated runner's job runs in
PLACE_ROUND = ".mulebox-round"  # place.py: there while a round of it runs


def _under(value: str, folder: Path) -> bool:
    return value.startswith("/") and is_within(Path(os.path.normpath(value)), folder)


def worker_pids(runner_dir: Path, proc_root: Path = PROC_ROOT) -> list[int]:
    """The `Runner.Worker` processes with their cwd or an argument in `runner_dir`."""
    folder = Path(os.path.realpath(runner_dir))
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return []
    found = []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue  # gone, or not ours to read
        args = [os.fsdecode(part) for part in raw.split(b"\0") if part]
        if not any(Path(arg).name in WORKER_NAMES for arg in args):
            continue
        if any(_under(arg, folder) for arg in args):
            found.append(int(entry.name))
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        if _under(cwd, folder):
            found.append(int(entry.name))
    return found


def runner_alive(runner_dir: Path, proc_root: Path = PROC_ROOT) -> bool:
    """True if a `Runner.Worker` process runs with its cwd or an argument in `runner_dir`, or,
    for an isolated runner, while the container named in its `.mulebox-place` runs."""
    if worker_pids(runner_dir, proc_root):
        return True
    return place_alive(runner_dir)


def place_container_name(runner_dir: Path) -> str | None:
    """The container an isolated runner's job runs in now, from its marker (place.py)."""
    try:
        name = (runner_dir / PLACE_MARKER).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return name or None


def place_alive(runner_dir: Path) -> bool:
    """Also while Docker cannot say: a run that goes on must not lose its slot."""
    from mulebox.runners import place_container
    from mulebox.worker.docker import Docker

    name = place_container_name(runner_dir)
    return name is not None and place_container.known_running(Docker(), name) is not False


def ps_commands() -> list[str] | None:
    """The argument line of every process, from `ps`; None when it cannot be had."""
    try:
        done = command.run(["ps", "-A", "-ww", "-o", "command="], timeout_s=5)
    except command.CommandError:
        return None
    return done.stdout.splitlines() if done.returncode == 0 else None


def runner_alive_ps(runner_dir: Path,
                    listing: Callable[[], list[str] | None] = ps_commands) -> bool:
    """True if a `Runner.Worker` process runs from `runner_dir`, by its arguments. A failed
    listing sees nothing, as an unreadable /proc does: only 60 s of it releases a reservation."""
    lines = listing() or []
    folders = {os.path.normpath(runner_dir), os.path.realpath(runner_dir)}
    starts = tuple(f"{folder}/bin/{name}" for folder in folders for name in WORKER_NAMES)
    for line in lines:
        line = line.strip()
        for start in starts:
            if line.startswith(start) and line[len(start):len(start) + 1] in ("", " "):
                return True
    return False


def alive_for_platform() -> Callable[[Path], bool]:
    """`/proc` where the machine has one (Linux), else `ps` (macOS)."""
    return runner_alive if PROC_ROOT.is_dir() else runner_alive_ps


class Supervisor:
    """Called from the worker loop with the current time and a send function."""

    def __init__(self, worker: str, runners_root: Path,
                 alive: Callable[[Path], bool] = runner_alive,
                 interval_s: float = SUPERVISE_S, gone_s: float = GONE_S,
                 redactor: Callable[[], StreamRedactor] = StreamRedactor,
                 meter: RunnerMeter | None = None,
                 controls: RunnerControls | None = None,
                 machine: MachineMeter | None = None) -> None:
        self.worker = worker
        self.runners_root = Path(runners_root)
        self.alive = alive
        self.interval_s = interval_s
        self.gone_s = gone_s
        self.next_at = 0.0
        self.missing: dict[str, float] = {}  # job id -> time its runner was first missed
        self.redactor = redactor
        self.logs: dict[str, tuple[RunnerLog, float]] = {}  # job id -> its log, started after
        self.next_follow = 0.0
        self.meter = meter if meter is not None else RunnerMeter()
        self.controls = controls
        self.machine = machine if machine is not None else MachineMeter()
        self._names = Redactor()  # a download's name comes from a page line not yet redacted
        self._no_steps: set[str] = set()  # jobs whose coordinator refused their step rows

    def tick(self, now: float, send: Callable[[Message], Message]) -> None:
        """One supervision round when due. Link errors propagate to the caller."""
        if self.logs and self.meter.look():  # every round: a `docker run -d` client is brief
            self.next_at = now  # said at once: the run may end before its next round
        self._follow(now, send)
        if now < self.next_at:
            return
        self.next_at = now + self.interval_s
        reply = send(request(MessageType.RUNNER_JOBS, worker=self.worker))
        if reply.type is not MessageType.QUEUE_OK:
            return
        jobs = [job for job in reply.body.get("jobs", []) if isinstance(job, dict)]
        current = {job.get("job_id") for job in jobs}
        for job_id in list(self.missing):
            if job_id not in current:
                del self.missing[job_id]
        self._track_logs(jobs, current, send)
        self.meter.forget(current)
        self.meter.new_round()
        for job in jobs:
            self._check(job, now, send)
        if self.controls is not None:
            self.controls.follow(jobs)

    def _track_logs(self, jobs: list[dict[str, Any]], current: set[Any],
                    send: Callable[[Message], Message]) -> None:
        for job_id in [job_id for job_id in self.logs if job_id not in current]:
            follower, after = self.logs.pop(job_id)
            try:  # its last step: the completed hook released the slot as the runner ended
                follower.poll(after)
                follower.send(send)
                self._send_steps(job_id, follower, send)
            finally:  # a link error propagates, like the rest of a round
                follower.close()
                self._no_steps.discard(job_id)
        for job in jobs:
            job_id, runner, started = job.get("job_id"), job.get("runner"), job.get("started_at")
            if (job_id not in self.logs and job.get("state") != JobState.QUEUED
                    and isinstance(runner, str) and NAME_RE.fullmatch(runner)
                    and isinstance(started, (int, float))):
                follower = RunnerLog(job_id, self.runners_root / runner, request, self.redactor())
                self.logs[job_id] = (follower, started - CLOCK_SLACK_S)

    def _follow(self, now: float, send: Callable[[Message], Message]) -> None:
        if now < self.next_follow or not self.logs:
            return
        self.next_follow = now + FOLLOW_S
        for job_id, (follower, after) in self.logs.items():
            follower.poll(after)
            follower.send(send)
            self._send_steps(job_id, follower, send)

    def _send_steps(self, job_id: str, follower: RunnerLog,
                    send: Callable[[Message], Message]) -> None:
        """The job's steps as rows when they changed, unless its coordinator refused them."""
        rows = None if job_id in self._no_steps else follower.steps.due()
        if rows is not None:
            reply = send(request(MessageType.STEPS, job_id=job_id, steps=rows))  # may raise
            if reply.type is MessageType.ERROR:
                self._no_steps.add(job_id)
            else:
                follower.steps.sent(rows)

    def _check(self, job: dict[str, Any], now: float,
               send: Callable[[Message], Message]) -> None:
        job_id, runner = job.get("job_id"), job.get("runner")
        if isinstance(runner, str) and NAME_RE.fullmatch(runner) and \
                self.alive(self.runners_root / runner):
            self.missing.pop(job_id, None)
            if job.get("state") != JobState.QUEUED:
                send(request(MessageType.HEARTBEAT, job_id=job_id, lease="worker",
                             activity=self._activity(job_id, runner, now)))
            return
        since = self.missing.setdefault(job_id, now)
        if now - since < self.gone_s:
            return
        LOG.warning("runner %s has no job process for %.0f s; releasing %s",
                    runner, now - since, job_id)
        reply = send(request(MessageType.RELEASE, job_id=job_id,
                             outcome=Outcome.INTERRUPTED.value))
        if reply.type is not MessageType.ERROR:
            self.missing.pop(job_id, None)

    def _activity(self, job_id: str, runner: str, now: float) -> dict[str, Any]:
        follower = self.logs.get(job_id)
        step = follower[0].step if follower else None
        cpu = self.meter.cpu_pct(job_id, runner, now, step if isinstance(step, str) else None)
        outside = self.meter.outside(job_id)  # in a slot (M16.14 step 5), or None
        rows = follower[0].steps if follower else None
        self.machine.update(now)  # its network, and where the node's CPU went (M16.14)
        split = self.machine.split.value if self.machine.split is not None else None
        return {"job_cpu_pct": cpu, "cpu_waiting_pct": self.meter.waiting_pct(job_id),
                "cpu_split": split, "step": step, "usage": self.meter.usage(job_id),
                "boost_reach": reach(outside), "boost_outside": outside,
                "download": self._download(follower[0] if follower else None, job_id, cpu, now),
                # for its progress (coordinator/ci_progress.py): the job's own count of its
                # steps, and the open step's test counter
                "steps_total": rows.total if rows else None,
                "progress": rows.progress.reading() if rows else None}

    def _download(self, follower: RunnerLog | None, job_id: str, cpu: float | None,
                  now: float) -> dict[str, Any] | None:
        if follower is None:
            return None
        net, scope = self.meter.net_bytes_s(job_id), "job"
        if net is None:
            kib = self.machine.net_kib_s
            net, scope = (None, None) if kib is None else (kib * 1024.0, "machine")
        reading = follower.download.reading(now, cpu, net, scope)
        if reading is not None and reading.get("name"):
            reading["name"] = self._names.redact(reading["name"])
        return reading
