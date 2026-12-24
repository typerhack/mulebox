"""How much CPU a GitHub runner's job uses, for its card on the dashboard.

A runner job does not run in a mulebox unit, so its CPU is read from the runner's own service
group (cgroups.runner_group): the listener's share there is near nothing, so the rest is the
job. The containers a workflow starts with Docker Compose run outside that group, in Docker's
scopes, and a step such as `docker compose exec api php artisan test --parallel` does all its
work there: a real CI job kept 8 cores busy while its card read 0.0 cores. So the containers
whose Compose working folder (the label Compose puts on each) is inside the runner's `_work`
folder count too. Docker is asked beside the worker loop (background.Polled), once a round.

On a Mac there are no control groups: the runner's own processes are its launchd agent's process
group, from one `ps` listing (worker/darwin_jobs.py, as for a job), and its containers' CPU comes
from the engine's API, asked beside the loop.

Each reading also has the memory the run holds (`MEMORY`, the working set of the same groups and
containers, a gauge) and how much its tasks waited for a core (`WAITING`, M16.14), and the meter
keeps each run's peaks (common/usage.py; docs/design.md, Job usage), the step it was on kept
with a peak.

An isolated runner's job runs in a container with a network of its own (place.py), so its
traffic is the job's alone and is read too, for its download (common/download_watch.py). A
runner's service shares the node's network, so it has no traffic reading of its own.

A run in a slot of its own (M16.14 step 5, runner_slots.py) is read from that slot's slice: a
host runner's round, or its listener's permanent slice, with its workflow containers counted
beside it as before and said to be out of the boost's reach (`OUTSIDE`); an isolated runner's
container from its scope in the round's slice, all of it in reach.

What Docker's builds use while the run has one going counts too (`BUILD`, worker/build_usage.py).
Not counted: a container started with plain `docker run`, which says nothing of where it came
from; that there was one is kept with the peaks (`look`, worker/unseen_work.py). A container counts from its second reading, so one that just appeared never adds the CPU
it used before it was seen. A first reading, or a runner group that cannot be read, gives None:
unknown, never zero.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.compose import LABEL_COMPOSE_WORKDIR
from mulebox.common.mounts import is_within
from mulebox.common.usage import Peaks
from mulebox.worker import cgroups
from mulebox.worker.background import Polled
from mulebox.worker.docker import Docker
from mulebox.worker.unseen_work import Watch

WORKDIR_LABEL = LABEL_COMPOSE_WORKDIR
_RUNNER = "runner"
NET = "net:job"  # bytes in and out of an isolated runner's own network
MEMORY = "memory"  # bytes held now, a gauge: never summed as CPU
WAITING = "waiting"  # percent of the last 10 s its tasks waited for a core (M16.14), a gauge
OUTSIDE = "outside"  # a run in a slot: its containers out of the slot's reach (M16.14 step 5)
BUILD = "docker build"  # CPU seconds of the builds while it had one
_GAUGES = (NET, MEMORY, WAITING, OUTSIDE)

Reading = dict[str, float]  # CPU seconds by source: the runner, and each of its containers
Reader = Callable[[str], "Reading | None"]  # runner name -> reading


def runner_containers(lines: list[str], runners_root: Path) -> dict[str, list[str]]:
    """`docker ps` lines of `<id>\\t<working folder>` -> runner name -> its containers' ids."""
    root = Path(os.path.normpath(runners_root))
    found: dict[str, list[str]] = {}
    for line in lines:
        container, _, folder = line.partition("\t")
        if not container or not folder.startswith("/"):
            continue
        path = Path(os.path.normpath(folder))
        if not is_within(path, root) or path == root:
            continue
        parts = path.relative_to(root).parts
        if len(parts) >= 2 and parts[1] == "_work":
            found.setdefault(parts[0], []).append(container)
    return found


class CiContainers:
    """Each runner's containers, from one `docker ps` a round. The last answer is kept while a
    new one is late, so a slow daemon does not make the reading jump."""

    def __init__(self, runners_root: Path, docker: Docker | None = None) -> None:
        docker = docker or Docker()
        self._polled = Polled(lambda: runner_containers(docker.lines(
            "ps", "--no-trunc", "--format", f'{{{{.ID}}}}\t{{{{.Label "{WORKDIR_LABEL}"}}}}'),
            Path(runners_root)))
        self._known: dict[str, list[str]] = {}

    def refresh(self) -> None:
        answer = self._polled.value()
        if answer is not None:
            self._known = answer

    def of(self, runner: str) -> list[str]:
        return self._known.get(runner, [])


class PlaceGroups:
    """An isolated runner's job runs in a container, not a service (place.py): its control
    group, from the container the runner's marker names, its id asked of Docker once."""

    def __init__(self, runners_root: Path, docker: Docker | None = None) -> None:
        self.root, self.docker = runners_root, docker
        self._ids: dict[str, str] = {}  # container name -> id

    def slot(self, runner: str) -> str | None:
        """The slot of the round's container, when it has one (place.py)."""
        from mulebox.runners.runner_slots import round_slot

        return round_slot(self.root / runner)

    def group(self, runner: str) -> Path | None:
        from mulebox.runners.supervise import place_container_name

        name = place_container_name(self.root / runner)
        if name is None:
            return None
        if name not in self._ids:
            try:
                self._ids = {name: (self.docker or Docker()).run(
                    "inspect", "--format", "{{.Id}}", name).strip()}
            except Exception:  # noqa: BLE001 - not started yet, or gone: no reading this round
                return None
        return cgroups.container_group(self._ids[name], slot=self.slot(runner))


def _group_of(runner: str, places: PlaceGroups | None,
              slots: Callable[[str], Path | None] | None) -> Path | None:
    """Where a run's own processes are: its slot, its runner's service or its place."""
    found = (slots(runner) if slots is not None else None) or cgroups.runner_group(runner)
    return found if found is not None or places is None else places.group(runner)


def runner_reading(runner: str, containers: CiContainers | None = None,
                   places: PlaceGroups | None = None,
                   slots: Callable[[str], Path | None] | None = None) -> Reading | None:
    """`slots`: a host runner's slot slice, when its run is in one (runner_slots.group_of)."""
    slotted = slots(runner) if slots is not None else None
    group = slotted or cgroups.runner_group(runner)
    isolated = group is None and places is not None
    if isolated:
        group = places.group(runner)
    used = cgroups.cpu_seconds(group) if group is not None else None
    if used is None:
        return None
    reading = {_RUNNER: used}
    if slotted is not None:
        reading[OUTSIDE] = float(len(containers.of(runner)) if containers is not None else 0)
    elif isolated and places.slot(runner) is not None:
        reading[OUTSIDE] = 0.0
    groups: list[Path | None] = [group]
    traffic = cgroups.group_net_bytes(group) if isolated else None
    if traffic is not None:
        reading[NET] = float(traffic)
    memory = cgroups.memory_bytes(group)
    for container in containers.of(runner) if containers is not None else []:
        found = cgroups.container_group(container)
        groups.append(found)  # a container not found leaves its wait unknown
        cpu = cgroups.cpu_seconds(found) if found is not None else None
        if cpu is not None:
            reading[container] = cpu
        held = cgroups.memory_bytes(found) if found is not None else None
        if held is not None and memory is not None:
            memory += held
    if memory is not None:
        reading[MEMORY] = float(memory)
    waiting = cgroups.waiting_pct(groups)
    if waiting is not None:
        reading[WAITING] = waiting
    return reading


class RunnerMeter:
    @classmethod
    def for_platform(cls, containers: CiContainers, services: Any,
                     platform: str = sys.platform,
                     places: PlaceGroups | None = None,
                     slots: Callable[[str], Path | None] | None = None) -> "RunnerMeter":
        """cgroups on Linux (and an isolated runner's container), the agent's process group and
        the engine on a Mac."""
        if platform == "darwin":
            from mulebox.runners.darwin_runner_meter import DarwinRunnerReading

            return cls(read=DarwinRunnerReading(containers, services), containers=containers)
        return cls(containers=containers, places=places, slots=slots,
                   group=lambda runner: _group_of(runner, places, slots))

    def __init__(self, read: Reader | None = None, containers: CiContainers | None = None,
                 places: PlaceGroups | None = None,
                 slots: Callable[[str], Path | None] | None = None,
                 group: Callable[[str], Path | None] | None = None) -> None:
        self.containers = containers
        self._group = group  # None: nobody watches what Docker does elsewhere (a Mac)
        self._watches: dict[str, Watch] = {}  # job id -> what it started out of sight
        self.read = read or (lambda runner: runner_reading(runner, self.containers, places,
                                                           slots))
        self._last: dict[str, tuple[Reading, float]] = {}  # job id -> (reading, at)
        self._net: dict[str, float] = {}  # job id -> its own bytes a second, where measured
        self._waiting: dict[str, float] = {}  # job id -> cgroups.py `waiting_pct`, where read
        self._outside: dict[str, int] = {}  # job id -> containers out of its slot's reach
        self._peaks: dict[str, Peaks] = {}  # job id -> the run's peaks so far

    def new_round(self) -> None:
        """Called once a supervision round, before the cards are read."""
        if self.containers is not None:
            self.containers.refresh()

    def cpu_pct(self, job_id: str, runner: str, now: float,
                step: str | None = None) -> float | None:
        """Percent of one core the job used since the last reading of it. The reading also goes
        into the run's peaks, with `step`, the step it is on."""
        reading = self.read(runner)
        last = self._last.get(job_id)
        self._net.pop(job_id, None)
        self._waiting.pop(job_id, None)
        self._outside.pop(job_id, None)
        if reading is None:
            self._last.pop(job_id, None)
            return None
        peaks = self._peaks.setdefault(job_id, Peaks())
        if self._group is not None:
            if job_id not in self._watches:
                self._watches[job_id] = Watch(lambda: [self._group(runner)])
                peaks.unseen = self._watches[job_id].look()
            builds = self._watches[job_id].builds
            reading = {**reading, BUILD: builds.cpu_s}
            if MEMORY in reading:
                reading[MEMORY] += builds.memory
        self._last[job_id] = (reading, now)
        if WAITING in reading:
            self._waiting[job_id] = reading[WAITING]
        if OUTSIDE in reading:
            self._outside[job_id] = int(reading[OUTSIDE])
        memory = reading.get(MEMORY)
        held = None if memory is None else int(memory)
        if last is None or now <= last[1]:
            peaks.add(None, held, step)
            return None
        before, at = last
        if NET in reading and NET in before:
            self._net[job_id] = round(max(0.0, reading[NET] - before[NET]) / (now - at), 1)
        used = sum(max(0.0, value - before[key]) for key, value in reading.items()
                   if key in before and key not in _GAUGES)
        peaks.add(used / (now - at), held, step, used)
        return round(used / (now - at) * 100.0, 1)

    def look(self) -> bool:
        """Between two rounds: whether a run started work in Docker its figures leave out. True
        when something new was seen, to be sent before the run ends."""
        before = {job_id: set(watch.kinds) for job_id, watch in self._watches.items()}
        for job_id, watch in self._watches.items():
            if job_id in self._peaks:
                self._peaks[job_id].unseen = watch.look()
        return any(watch.kinds != before[job_id] for job_id, watch in self._watches.items())

    def usage(self, job_id: str) -> dict[str, Any] | None:
        """The run's peaks so far (common/usage.py); None before its first reading."""
        peaks = self._peaks.get(job_id)
        return peaks.as_dict() if peaks is not None else None

    def net_bytes_s(self, job_id: str) -> float | None:
        """The job's own traffic over the span of its last `cpu_pct`; None where not measured."""
        return self._net.get(job_id)

    def waiting_pct(self, job_id: str) -> float | None:
        """How much its tasks waited for a core at its last `cpu_pct`; None where not read."""
        return self._waiting.get(job_id)

    def outside(self, job_id: str) -> int | None:
        """A run in a slot: its containers out of the slot's reach at its last `cpu_pct`; None
        when it is not in one (common/slices_feature.py `reach`)."""
        return self._outside.get(job_id)

    def forget(self, keep: set) -> None:
        for job_id in [job_id for job_id in self._last if job_id not in keep]:
            del self._last[job_id]
            self._net.pop(job_id, None)
            self._waiting.pop(job_id, None)
            self._outside.pop(job_id, None)
        for job_id in [job_id for job_id in self._peaks if job_id not in keep]:
            del self._peaks[job_id]
            self._watches.pop(job_id, None)
