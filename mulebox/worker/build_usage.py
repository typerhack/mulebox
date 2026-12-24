"""What Docker's builds use while a job has one running (docs/design.md, Job usage).

A build runs in Docker's service, not in the job: its `RUN` steps each in a control group of
their own beside the service (`system.slice/system.slice:docker:<id>`), gone with the step, and
its unpacking and copying in `docker.service` and `containerd.service`. Nothing there names the
job. So while a docker client of the job builds (unseen_work.py), all the builds and Docker's own
work on the machine count for it: never too little, and too much only while another job builds or
pulls at the same moment.

The CPU is what `system.slice` used in all, which keeps what ended groups used, less what the
other services and the containers in it used. A container running `buildkitd` (a builder of
`docker buildx create`) is a build too. The memory is what the build groups hold now.

None where it cannot be told: no Docker service of the system's (rootless Docker, Docker Desktop,
the cgroupfs driver). The build then stays unseen, as before.
"""

from __future__ import annotations

from pathlib import Path

from mulebox.common.proc import PROC
from mulebox.worker import cgroups

_SLICE = "system.slice"
_ENGINE = frozenset({"docker.service", "containerd.service"})
_STEP = ":docker:"  # in the name of a RUN step's group, with the systemd driver
_BUILDER = "buildkitd"
_ASKS = 20  # looks, about 10 s


class BuildUsage:
    """`look` once per round of the loop; `cpu_s` is all the builds used so far."""

    def __init__(self, root: Path = cgroups.ROOT, proc: Path = PROC) -> None:
        self._slice, self._proc = root / _SLICE, proc
        self._last: tuple[float, dict[str, float]] | None = None
        self._other_driver = root / "docker"  # there with the cgroupfs driver, holding its groups
        self._groups: list[Path] = []  # the slice's, as of the last look
        self._builders: set[str] = set()  # container scopes seen running buildkitd
        self._asked: dict[str, int] = {}  # how often another scope was looked into
        self.cpu_s = 0.0
        self.memory = 0  # bytes the builds hold now, 0 while none runs

    def look(self, building: bool) -> bool:
        """Take in what was used since the look before. False when a build runs and what it
        uses cannot be read."""
        if not building and self._last is None:
            return True
        now = self._read()
        if now is None:
            self._last, self.memory = None, 0
            return False
        if self._last is not None:
            (total, others), (before, earlier) = now, self._last
            # Only what both looks read is taken off: one that just appeared or ended leaves its
            # last moment in the total, a little too much and never too little.
            beside = sum(max(0.0, used - earlier[name]) for name, used in others.items()
                         if name in earlier)
            self.cpu_s += max(0.0, total - before - beside)
        self._last = now if building else None
        self.memory = self._held() if building else 0
        return True

    def _read(self) -> tuple[float, dict[str, float]] | None:
        """All the slice used, and what each part of it that is no build used."""
        if not (self._slice / "docker.service").is_dir() or self._other_driver.is_dir():
            return None
        try:
            self._groups = [group for group in self._slice.iterdir() if group.is_dir()]
        except OSError:
            return None
        others = {}
        for group in self._groups:
            if not self._builds(group):
                used = cgroups.cpu_seconds(group)
                if used is not None:
                    others[group.name] = used
        total = cgroups.cpu_seconds(self._slice)  # last: what ran meanwhile counts as the build's
        return None if total is None else (total, others)

    def _builds(self, group: Path) -> bool:
        name = group.name
        if name in _ENGINE or _STEP in name:
            return True
        if not (name.startswith("docker-") and name.endswith(".scope")):
            return False
        # A container is there a moment before its program: a new one is asked again a while.
        if name not in self._builders and self._asked.get(name, 0) < _ASKS:
            self._asked[name] = self._asked.get(name, 0) + 1
            if self._runs_builder(group):
                self._builders.add(name)
        return name in self._builders

    def _runs_builder(self, group: Path) -> bool:
        for listing in (group / "cgroup.procs", *group.glob("*/cgroup.procs")):
            try:
                pids = listing.read_text(encoding="ascii").split()
            except OSError:
                continue
            for pid in pids:
                try:
                    comm = (self._proc / pid / "comm").read_text(encoding="utf-8")
                except OSError:
                    continue  # it ended meanwhile
                if comm.strip() == _BUILDER:
                    return True
        return False

    def _held(self) -> int:
        """The steps' and builders' memory; Docker's own service holds it for every job."""
        return sum(cgroups.memory_bytes(group) or 0 for group in self._groups
                   if group.name not in _ENGINE and self._builds(group))
