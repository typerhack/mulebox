"""Whether one job is doing anything (docs/design.md, Time limits).

The machine's readings cannot say: on a real machine with a desktop and a VPN they never came
near idle, so a stuck job looked active for its whole life. So only the job counts here:

- its own processes, the systemd unit: at least UNIT_CPU_SHARE of a core, or IO_ACTIVE_KIB_S
  read and written (cgroups.py `io_bytes`). A sleeping process uses nothing measurable and a
  quiet download a few percent of CPU, and a slow one next to none, so its bytes count too.
- its containers, mulebox's for it and those its own command started from its folder
  (own_containers.py): at least SERVICE_CPU_SHARE of a core together, as databases waiting in
  containers use a little all the time, or NET_ACTIVE_KIB_S of their traffic.

A `docker build` of the job's own runs in Docker's service; what builds use while its client
runs counts as the job's (build_usage.py), at SERVICE_CPU_SHARE too. Blind spot, accepted by the
user: a `docker run` that mounts nothing of the folder says nothing of where it came from, so it
counts only through its output; that there was one is kept with the peaks (unseen_work.py).

`busy_at` is None when part of this is unknown, and unknown is never idle (worker/activity.py).

`moved` is which of these moved last, with its figure, and `moved_at` when: of a span where
several moved, the one furthest past its line (common/quiet_verdicts.py words it: "reading and
writing 3.1 MB/s", "its db service is busy"). A busy service is named by its compose service
where the job's containers were listed with their names (Linux). None until anything moved.

Each reading also carries the memory the job holds (`_MEMORY`, a gauge, not a counter) and how
much its tasks waited for a core (`_WAITING`, `cpu.pressure`, M16.14), and the meter keeps
the run's peaks of cores and memory (common/usage.py, docs/design.md, Job usage).

A job in a slot of its own (slice_exec.py, M16.14) is read from its slice: one counter of CPU,
memory and wait for all its parts, counted from the slot's making, with no container list for
them; its containers are still listed for their traffic and to count those outside the slice
(`outside`, the boost's reach, common/slices_feature.py).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.usage import Peaks
from mulebox.worker import cgroups
from mulebox.worker.docker import Docker
from mulebox.worker.executor import unit_name
from mulebox.worker.own_containers import ContainerList
from mulebox.worker.unseen_work import Watch

SAMPLE_S = 10.0  # also how current a job's card is on the dashboard (web/src/lib/doing.ts)
UNIT_CPU_SHARE = 0.01  # of one core
SERVICE_CPU_SHARE = 0.10  # of one core: idle databases in containers stay below this
NET_ACTIVE_KIB_S = 4.0  # about 256 KiB a minute
IO_ACTIVE_KIB_S = 4.0  # the job's own processes: read and written, sockets included
_UNIT, _SERVICE, _NET, _IO = "unit", "service:", "net:", "io:"
_BUILD = "service:docker build"  # counts like a container of the job's, from its first look on
_MEMORY = "memory"  # bytes held now; never summed as growth (no other source starts with it)
_WAITING = "waiting"  # percent of the last 10 s its tasks waited for a core: a gauge too
_OUTSIDE = "outside"  # with a slot: its containers outside the slot's slice, a count

Reading = dict[str, float]  # counters by source; a source may come and go
Reader = Callable[[], Reading | None]


def read_slot(slot: str, containers: ContainerList | None) -> Reading | None:
    """The counters of a job in a slot: its slice for CPU, memory and wait, its unit's
    processes for their bytes, its containers for their traffic; a container outside the slice
    is counted (`outside`) and its CPU and memory added, as the slice does not hold them."""
    group = cgroups.slot_group(slot)
    used = cgroups.cpu_seconds(group)
    ids = containers.ids() if containers is not None else []
    if used is None or ids is None:
        return None
    reading: Reading = {_UNIT: used, _OUTSIDE: 0.0}
    beside = 0  # bytes held by the containers outside the slice
    for pid, value in (cgroups.io_bytes(cgroups.slot_unit_group(slot)) or {}).items():
        reading[f"{_IO}{pid}"] = float(value)
    for container in ids:
        found = cgroups.container_group(container, slot=slot)
        if found is None:
            continue
        net = cgroups.group_net_bytes(found)
        if net is not None:
            reading[f"{_NET}{container}"] = float(net)
        if found.parent != group:
            reading[_OUTSIDE] += 1
            cpu = cgroups.cpu_seconds(found)
            if cpu is not None:
                reading[f"{_SERVICE}{container}"] = cpu
            beside += cgroups.memory_bytes(found) or 0
    memory, waiting = cgroups.memory_bytes(group), cgroups.cpu_waiting_pct(group)
    if memory is not None:
        reading[_MEMORY] = float(memory + beside)
    if waiting is not None:
        reading[_WAITING] = waiting
    return reading


def read_job(job_id: str, containers: ContainerList | None,
             slot: str | None = None) -> Reading | None:
    """The job's counters. None if its unit cannot be read or its containers are not known."""
    if slot is not None:
        return read_slot(slot, containers)
    unit = cgroups.unit_group(unit_name(job_id))
    used = cgroups.cpu_seconds(unit)
    if used is None:
        return None
    ids = containers.ids() if containers is not None else []
    if ids is None:
        return None
    reading = {_UNIT: used}
    groups: list[Path | None] = [unit]
    memory = cgroups.memory_bytes(unit)
    for pid, value in (cgroups.io_bytes(unit) or {}).items():
        reading[f"{_IO}{pid}"] = float(value)
    for container in ids:
        group = cgroups.container_group(container)
        groups.append(group)  # a container not found leaves its wait unknown
        cpu = cgroups.cpu_seconds(group) if group else None
        net = cgroups.group_net_bytes(group) if group else None
        held = cgroups.memory_bytes(group) if group else None
        if cpu is not None:
            reading[f"{_SERVICE}{container}"] = cpu
        if net is not None:
            reading[f"{_NET}{container}"] = float(net)
        if held is not None and memory is not None:
            memory += held
    if memory is not None:
        reading[_MEMORY] = float(memory)
    waiting = cgroups.waiting_pct(groups)
    if waiting is not None:
        reading[_WAITING] = waiting
    return reading


def _grown(now: Reading, before: Reading, source: str) -> float:
    """How much counters of `source` grew; one that just appeared started at zero."""
    return sum(max(0.0, value - before.get(key, 0.0))
               for key, value in now.items() if key.startswith(source))


def _steady(now: Reading, before: Reading, source: str) -> float:
    """How much counters of `source` already read before grew; a new one is left out."""
    return sum(max(0.0, value - before[key]) for key, value in now.items()
               if key.startswith(source) and key in before)


def _busiest(now: Reading, before: Reading, source: str) -> tuple[str, float]:
    """The container of `source`, read before too, whose counter grew most, and by how much."""
    grown = {key[len(source):]: max(0.0, value - before[key])
             for key, value in now.items() if key.startswith(source) and key in before}
    return max(grown.items(), key=lambda item: item[1], default=("", 0.0))


class JobMeter:
    def __init__(self, read: Reader = lambda: None,
                 names: Callable[[], dict[str, str]] = dict,
                 watch: Watch | None = None) -> None:
        self._read = read
        self._watch = watch
        self._names = names  # container id to its compose service, where known
        self._last: Reading | None = None
        self._held = 0
        self._at: float | None = None
        self._tried: float | None = None
        self.busy_at: float | None = None  # agent clock; None while it cannot tell
        self.cpu_busy_at: float | None = None  # the same, CPU and services only, not bytes
        self.cpu_pct: float | None = None
        self.io_kib_s: float | None = None  # the job's own processes; None where not read
        self.cpu_waiting_pct: float | None = None  # cgroups.py `waiting_pct`; None where not read
        self.moved: dict[str, Any] | None = None  # what moved last, with its figure
        self.moved_at: float | None = None  # agent clock
        self.outside: int | None = None  # with a slot: its containers outside it; None: no slot
        self.peaks = Peaks()

    @property
    def memory(self) -> int:
        """Bytes the job and its containers held at the last reading that had them, 0 when
        none did: a reading after the job's unit ended has none."""
        return self._held

    def update(self, now: float, stage: str | None = None) -> None:
        """Take a sample once SAMPLE_S has passed. A failed read forgets everything but the
        peaks, which are the run's so far. `stage` is the job's stage now, kept with a peak.
        What Docker does for the job elsewhere is looked for at every call."""
        if self._watch is not None:
            self.peaks.unseen = self._watch.look()
        if self._tried is not None and now - self._tried < SAMPLE_S:
            return
        self._tried = now
        reading = self._read()
        if reading is not None and self._watch is not None:
            builds = self._watch.builds
            reading = {**reading, _BUILD: builds.cpu_s}
            if _MEMORY in reading:
                reading[_MEMORY] += builds.memory
        if reading is None:
            self._last, self._at, self.busy_at, self.cpu_pct = None, None, None, None
            self.cpu_busy_at, self.io_kib_s, self.moved, self.moved_at = None, None, None, None
            self.cpu_waiting_pct = None
            return
        self.cpu_waiting_pct = reading.get(_WAITING)
        outside = reading.get(_OUTSIDE)
        self.outside = None if outside is None else int(outside)
        cores = None
        if self._last is not None and self._at is not None and now > self._at:
            cores = self._judge(reading, self._last, now - self._at, now, self._at)
        span = now - self._at if cores is not None and self._at is not None else 0.0
        memory = reading.get(_MEMORY)
        if memory is not None:
            self._held = int(memory)
        self.peaks.add(cores, None if memory is None else int(memory), stage, (cores or 0) * span)
        self._last, self._at = reading, now

    def _judge(self, now_read: Reading, last: Reading, span: float, now: float,
               before: float) -> float:
        """Judge the span; return the cores the job kept busy in it."""
        unit = _grown(now_read, last, _UNIT) / span
        services = _grown(now_read, last, _SERVICE) / span
        # A container's counter covers its whole life, so one seen for the first time would add
        # all it used before into this span (a real job read 10.9 cores on an 8-core node). Its
        # CPU counts from its second reading, as in runners/runner_meter.py; it still counts as
        # activity below.
        steady = _steady(now_read, last, _SERVICE) / span
        net_kib_s = _grown(now_read, last, _NET) / 1024.0 / span
        io_kib_s = _grown(now_read, last, _IO) / 1024.0 / span
        self.cpu_pct = round((unit + steady) * 100.0, 1)
        self.io_kib_s = round(io_kib_s, 1) if any(k.startswith(_IO) for k in now_read) else None
        computing = unit >= UNIT_CPU_SHARE or services >= SERVICE_CPU_SHARE
        if computing:
            self.cpu_busy_at = now
        elif self.cpu_busy_at is None:
            self.cpu_busy_at = before
        if computing or net_kib_s >= NET_ACTIVE_KIB_S or io_kib_s >= IO_ACTIVE_KIB_S:
            self.busy_at = now
        elif self.busy_at is None:
            self.busy_at = before
        # What moved, as evidence that a quiet job works: a container seen for the first time
        # brings its whole past, so its CPU and traffic count from its second reading only.
        self._note_moved(now_read, last, now, (unit, io_kib_s, steady,
                                               _steady(now_read, last, _NET) / 1024.0 / span))
        return unit + steady

    def _note_moved(self, now_read: Reading, last: Reading, now: float,
                    figures: tuple[float, float, float, float]) -> None:
        """Keep what moved furthest past its line in this span, if anything did."""
        unit, io_kib_s, services, net_kib_s = figures
        found: list[tuple[float, dict[str, Any]]] = []
        if unit >= UNIT_CPU_SHARE:
            found.append((unit / UNIT_CPU_SHARE, {"signal": "cpu", "cores": round(unit, 2)}))
        if io_kib_s >= IO_ACTIVE_KIB_S:
            found.append((io_kib_s / IO_ACTIVE_KIB_S, {"signal": "io", "kib_s": round(io_kib_s, 1)}))
        for source, figure, line, signal in ((_SERVICE, services, SERVICE_CPU_SHARE, "service"),
                                             (_NET, net_kib_s, NET_ACTIVE_KIB_S, "traffic")):
            if figure >= line:
                container = _busiest(now_read, last, source)[0]
                name = (container if f"{_SERVICE}{container}" == _BUILD
                        else self._names().get(container))
                found.append((figure / line, {"signal": signal, "service": name,
                                              "cores" if signal == "service" else "kib_s":
                                              round(figure, 2 if signal == "service" else 1)}))
        if found:
            self.moved, self.moved_at = max(found, key=lambda item: item[0])[1], now


def for_job(job_id: str, uses_docker: bool, docker: Docker, executor: Any = None,
            slot: Callable[[], str | None] = lambda: None,
            folder: Callable[[], Path | None] = lambda: None) -> JobMeter:
    """The job's meter: from cgroups on Linux, from its slot's slice once `slot` gives one; on a
    Mac, from its process group, which only the executor knows (darwin_exec.py `pgid_of`), and
    the engine's numbers (darwin_jobs.py). `folder` is the project's folder it runs in, once
    known: containers started from there are its own too. `uses_docker`: mulebox makes some."""
    containers = ContainerList(docker, job_id, folder, needed=uses_docker) if docker else None
    pgid_of = getattr(executor, "pgid_of", None)
    if pgid_of is not None:
        from mulebox.worker import darwin_jobs

        stats = (darwin_jobs.ContainerStats(containers.now, needed=uses_docker)
                 if containers is not None else None)
        return JobMeter(darwin_jobs.JobReader(lambda: pgid_of(unit_name(job_id)), stats))
    def group() -> list[Path]:
        opened = slot()
        return [cgroups.slot_unit_group(opened) if opened is not None
                else cgroups.unit_group(unit_name(job_id))]

    return JobMeter(lambda: read_job(job_id, containers, slot()),
                    (lambda: containers.names) if containers is not None else dict,
                    Watch(group, folder))
