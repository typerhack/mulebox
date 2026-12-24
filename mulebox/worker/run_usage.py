"""What containers a job started with plain `docker run` use (docs/design.md, Job usage, Runs).

Such a container says nothing of where it came from, but it appears while the docker client that
asked for it lives: seen on a real node, the container is there 0.7 s after the command, and the
client of a `-d` ends 0.2 s later. So a container that is new since LOOKS before the client was
first seen (a shell that became docker is read late), up to the first look without it, is asked
of Docker once: it is the job's when
its image is the client's, and no label or mount says it is counted elsewhere. From then on it is
measured until it ends, client or not. Being new, all it ever used counts.

Rather too much than too little: two jobs that start the same image at the same moment both count
both, and a container gone before Docker answered counts. `look` says False where the figures
would be too low: Docker's groups cannot be read, a client was there before the first look, a
client ended with none of the new containers its own or after more than BRIEF looks with none at
all, a container's CPU cannot be read, or more than MISSES brief clients ended with none seen
(each container lived less than one look, or never started).
"""

from __future__ import annotations

import os
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.worker import cgroups
from mulebox.worker.own_containers import Seen, started_in

MISSES, BRIEF = 5, 4
LOOKS = 9  # one more than the rounds after which unseen_work.py reads a known process again
_ASKS = 20  # looks a container is asked for before it counts anyway, about 10 s
_PREFIX, _SUFFIX = "docker-", ".scope"

Ask = Callable[[], "list[Seen] | None"]  # the running containers; None while not known


def _plain(image: str) -> str:
    """An image's name as Docker shortens it."""
    name = image.removeprefix("docker.io/").removeprefix("library/")
    return name if "@" in name or ":" in name.rpartition("/")[2] else f"{name}:latest"


def same_image(asked: str, shown: str) -> bool:
    """Docker shows an id once the name moved to another image: that says nothing against it."""
    return not asked or not shown or shown.startswith("sha256:") or _plain(asked) == _plain(shown)


@dataclass
class _New:
    """A container that appeared beside a client, not yet known to be the job's."""

    clients: dict[str, str] = field(default_factory=dict)  # pid -> the image it asked for
    looks: int = 0
    used: float | None = None  # its CPU so far, kept as it may end before Docker answers


class RunUsage:
    """`look` once per round of the loop; `cpu_s` is all the containers used so far."""

    def __init__(self, ask: Ask, folder: Callable[[], Path | None] = lambda: None,
                 root: Path = cgroups.ROOT, fresh: bool = False) -> None:
        """`fresh`: the job has yet to start, so what is here now is not its own."""
        self._ask, self._folder = ask, folder
        self._slice = root / cgroups.SYSTEM_SLICE
        self._other_driver = root / "docker"
        self._past: deque[set[str]] = deque(maxlen=LOOKS)  # the containers at the last looks
        self._ages: dict[str, int] = {}  # client -> looks it was alive
        self._unread = False  # a container of the job whose CPU could not be read
        self._known: dict[str, Seen] = {}  # what Docker said of the containers here
        self._clients: dict[str, str] = {}  # those alive at the last look
        self._new: dict[str, _New] = {}
        self._used: dict[str, float] = {}  # the job's containers -> their last reading
        self._found: set[str] = set()  # clients whose container is known
        self._refused: set[str] = set()  # clients a new container was not of
        self._ended: set[str] = set()  # clients gone, their container not known
        self.cpu_s = 0.0
        self.memory = 0  # bytes the containers hold now
        here = self._containers() if fresh else None
        if here is not None:
            self._past.append(here)

    def look(self, clients: Mapping[str, str]) -> bool:
        """`clients`: each `docker run` client alive now, pid -> image. False when what they
        started cannot be told whole."""
        here = self._containers()
        if here is None:
            self._past.clear()
            return not clients and not self._used
        whole = bool(self._past) or not clients
        for pid in clients:
            self._ages[pid] = self._ages.get(pid, 0) + 1
        window = {**self._clients, **clients}
        if window and self._past:
            for name in here - self._past[0] - self._used.keys():
                self._new.setdefault(name, _New()).clients.update(window)
        self._ended |= self._clients.keys() - clients.keys()
        self._past.append(here)
        self._clients = dict(clients)
        self._known = {name: one for name, one in self._known.items() if name in here}
        if self._new:
            self._settle(here)
        self._measure(here)
        return self._whole() and whole

    def _containers(self) -> set[str] | None:
        if not (self._slice / "docker.service").is_dir() or self._other_driver.is_dir():
            return None
        try:
            return {name for name in os.listdir(self._slice)
                    if name.startswith(_PREFIX) and name.endswith(_SUFFIX)}
        except OSError:
            return None

    def _settle(self, here: set[str]) -> None:
        """Decide whose each new container is, as far as Docker has said."""
        if self._new.keys() - self._known.keys():
            self._known.update({name: one for one in self._ask() or []
                                if (name := f"{_PREFIX}{one.id}{_SUFFIX}") in self._new})
        for name, new in list(self._new.items()):
            new.looks += 1
            one = self._known.get(name)
            used = cgroups.cpu_seconds(self._slice / name) if name in here else None
            new.used = new.used if used is None else used
            if one is None and name in here and new.looks < _ASKS:
                continue
            del self._new[name]
            its = {pid for pid, image in new.clients.items()
                   if one is None or (not self._elsewhere(one) and same_image(image, one.image))}
            if its:
                self._found |= its
                self._used[name] = new.used or 0.0
                self.cpu_s += new.used or 0.0
                self._unread |= new.used is None
            else:
                self._refused |= new.clients.keys()

    def _elsewhere(self, one: Seen) -> bool:
        """Whether it is counted by its label or mounts, for this job or another. A project label
        alone says nothing: a `docker run` of an image Compose built inherits it."""
        folder = self._folder()
        return bool(one.job or one.composed or (folder and started_in([one], folder)))

    def _measure(self, here: set[str]) -> None:
        self.memory = 0
        for name in self._used.keys() & here:
            group = self._slice / name
            used = cgroups.cpu_seconds(group)
            if used is None:
                self._unread |= group.is_dir()  # not one that just ended
                continue
            last = self._used[name]
            self.cpu_s += used - last if used >= last else used  # restarted: counted anew
            self._used[name] = used
            self.memory += cgroups.memory_bytes(group) or 0

    def _whole(self) -> bool:
        waiting = {pid for new in self._new.values() for pid in new.clients}
        lost = self._ended - self._found - waiting
        long = any(self._ages[pid] > BRIEF for pid in lost)
        return not (self._unread or long or lost & self._refused) and len(lost) <= MISSES
