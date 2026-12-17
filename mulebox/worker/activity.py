"""What a job is doing, as told to the coordinator (docs/design.md, Time limits).

- **Output**: bytes reaching the job's raw log (the agent notes when).
- **The job's CPU and traffic**: worker/job_meter.py. These, with output, decide `idle_s`, the
  number that can stop a job.
- **The machine's CPU and network**: `/proc/stat` and `/proc/net/dev` (macOS: common/host.py), every SAMPLE_S, for whoever
  reads the job's status. They never decide anything: on a real machine a desktop and a VPN kept
  them far above any idle level.

`cpu_waiting_pct` is how much of the last 10 s the job's tasks waited for a core (cgroups.py
`waiting_pct`), so a boosted job using little can be told from one starved (M16.14). `cpu_split`
is where the node's CPU went in the last span (cpu_split.py), null off Linux; both shown, never
judged. `boost_reach` is how far a boost reaches (common/slices_feature.py): `full` for a job in a
slot whose containers all sit in its slice, `partial` with `boost_outside` the count of those
outside it, `best-effort` without a slot (`boost_outside` null).

`compute_idle_s` is the same without the bytes the job's own processes read and write
(`io_kib_s`), so a job moving only a trickle of bytes can be told apart (common/stuck.py).

`moved` is which of the job's own signals moved last (job_meter.py), with its figure and
`ago_s`, the seconds since; null until anything moved. Only the job's own: never the machine's
CPU or network, never a process that is merely alive. The coordinator lets it expire
(common/quiet_verdicts.py), so a stale reading never says a quiet job works.

`idle_s` is null whenever part of this is unknown: no reading of the job's unit, its containers
not known yet, or the `images` stage, which is often quiet and can spend its CPU on a build with
no output. Null is never read as idle (coordinator/attendance.py).
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common import slices_feature
from mulebox.common.download_watch import DownloadWatch
from mulebox.common.log import get_logger
from mulebox.common.host import DarwinHost
from mulebox.common.proc import PROC, busy_seconds
from mulebox.common.status import IMAGES
from mulebox.worker.cgroups import net_bytes
from mulebox.worker.cpu_split import CpuSplit, line
from mulebox.worker.job_meter import SAMPLE_S, JobMeter

LOG = get_logger("worker.activity")
SPLIT_LOG_S = 60.0  # the CPU split goes to the worker's log at most this often
Counters = tuple[float, int]  # busy CPU seconds, network bytes
Reader = Callable[[], Counters | None]


def read_counters(proc: Path = PROC) -> Counters | None:
    """The machine's counters now, from Linux's /proc; None where there is none."""
    try:
        cpu = (proc / "stat").read_text(encoding="ascii", errors="replace")
        net = (proc / "net" / "dev").read_text(encoding="ascii", errors="replace")
        return busy_seconds(cpu), net_bytes(net)
    except (OSError, ValueError, IndexError):
        return None


def mac_counters() -> Counters | None:
    """The same from macOS (common/darwin_host.py), over its physical interfaces."""
    reading = DarwinHost()
    busy, net = reading.busy_seconds(), reading.net()
    return None if busy is None or net is None else (busy, net[0] + net[1])


def machine_counters() -> Counters | None:
    return mac_counters() if sys.platform == "darwin" else read_counters()


class MachineMeter:
    """The machine's last reading; shared by a worker's jobs. On Linux, with the machine's own
    counters, also where its CPU went (cpu_split.py), logged once a SPLIT_LOG_S."""

    def __init__(self, read: Reader = machine_counters, split: CpuSplit | None = None) -> None:
        self._read = read
        if split is None and read is machine_counters and sys.platform.startswith("linux"):
            split = CpuSplit()
        self.split = split
        self._logged = -SPLIT_LOG_S
        self._last: Counters | None = None
        self._at = 0.0
        self.cpu_pct: float | None = None
        self.net_kib_s: float | None = None

    def update(self, now: float) -> None:
        """Take a sample once SAMPLE_S has passed. A failed read forgets everything."""
        if self._last is not None and now - self._at < SAMPLE_S:
            return
        self._split(now)
        counters = self._read()
        if counters is None:
            self._last, self.cpu_pct, self.net_kib_s = None, None, None
            return
        if self._last is not None and now > self._at:
            span = now - self._at
            self.cpu_pct = round(max(0.0, counters[0] - self._last[0]) / span * 100.0, 1)
            self.net_kib_s = round(max(0, counters[1] - self._last[1]) / 1024.0 / span, 1)
        self._last, self._at = counters, now

    def _split(self, now: float) -> None:
        if self.split is None:
            return
        self.split.update(now)
        mono = time.monotonic()
        if self.split.value is not None and mono - self._logged >= SPLIT_LOG_S:
            self._logged = mono
            LOG.info("%s", line(self.split.value))


def download(watch: DownloadWatch | None, machine: MachineMeter, job: JobMeter,
             stage: str | None, now: float) -> dict[str, Any] | None:
    """What the job is downloading (common/download_watch.py). A unit shares the node's network,
    so the traffic beside it is the machine's, shown and never judged."""
    if watch is None:
        return None
    watch.step(stage)
    net = machine.net_kib_s
    return watch.reading(now, job.cpu_pct, None if net is None else net * 1024.0, "machine")


def report(machine: MachineMeter, job: JobMeter, started_at: float, output_at: float,
           stage: str | None, last_line: str | None, now: float,
           watch: DownloadWatch | None = None,
           progress: dict[str, Any] | None = None) -> dict[str, Any]:
    """The `activity` of a heartbeat, for a job with these times (agent clock). `last_line` is
    the stage's last output, redacted: inside `command`, the only sign of which step is on.
    `download` is what it is downloading, when the watch sees anything; `progress` how far its
    tests are by its output (common/progress_lines.py), null when nothing said."""
    output_idle = max(0.0, now - max(started_at, output_at))
    idle = compute_idle = None
    if job.busy_at is not None and stage != IMAGES:
        idle = round(min(output_idle, now - job.busy_at), 1)
    if job.cpu_busy_at is not None and stage != IMAGES:
        compute_idle = round(min(output_idle, now - job.cpu_busy_at), 1)
    moved = None
    if job.moved is not None and job.moved_at is not None and stage != IMAGES:
        moved = {**job.moved, "ago_s": round(max(0.0, now - job.moved_at), 1)}
    return {"output_idle_s": round(output_idle, 1), "idle_s": idle, "moved": moved,
            "compute_idle_s": compute_idle, "job_cpu_pct": job.cpu_pct,
            "io_kib_s": job.io_kib_s, "cpu_waiting_pct": job.cpu_waiting_pct,
            "boost_reach": slices_feature.reach(job.outside), "boost_outside": job.outside,
            "cpu_pct": machine.cpu_pct,
            "cpu_split": machine.split.value if machine.split is not None else None,
            "net_kib_s": machine.net_kib_s, "last_line": last_line,
            "usage": job.peaks.as_dict(),
            "download": download(watch, machine, job, stage, now), "progress": progress}
