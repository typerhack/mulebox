"""The node's copy of a repository (mirror.py) in an isolated runner's containers.

- A container starts with the whole bare copy mounted read-only at `/mulebox-mirror` and
  `GIT_ALTERNATE_OBJECT_DIRECTORIES=/mulebox-mirror/objects`, only when the copy exists (the
  variable with no copy makes every git print "unable to normalize alternate object path"). git
  then offers the copy's refs as haves and fetches only what is missing; the whole copy is
  mounted, as its objects alone, with no refs beside them, save nothing (trial, 2026-12-16).
- It carries the copy's generation as the label `mulebox.mirror`. The generation is read, and
  Docker mounts the folder, under the copy's shared `use` lock (mirror_lock.py), held until the
  container runs: a retire waits for it, so the label always names the copy really mounted.
- A retired copy is removed only once no container started with it runs, an idle one or one
  kept across a worker restart included (`sweep`): the retired copies are listed first, then
  Docker's labels, so a copy retired in between is left for the next sweep.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from mulebox.common.errors import MuleboxError
from mulebox.runners import mirror, mirror_lock
from mulebox.runners.place_container import ANSWER_S
from mulebox.worker.docker import Docker, DockerError
from mulebox.worker.paths import NodePaths

LABEL = "mulebox.mirror"
LOCK_WAIT_S = 5.0  # a retire holds the lock for a rename only
START_WAIT_S = 60.0  # Docker mounts the copy once the container runs


class Mount:
    """The copy for one container: `args` for `docker run` and its generation `gen`, both
    empty when there is no copy. Holds the copy's `use` lock until `started` or `release`."""

    def __init__(self, paths: NodePaths, repo: str) -> None:
        self.args: list[str] = []
        self.gen: str | None = None
        self._fd: int | None = None
        copy = mirror.path(paths, repo)
        if any(c in str(copy) for c in ",=\"'") or mirror.generation(paths, copy) is None:
            return  # no copy, or a path `--mount` cannot carry
        try:
            self._fd = mirror_lock.take(paths, copy, "use", shared=True, wait_s=LOCK_WAIT_S)
        except (MuleboxError, OSError):
            return  # being retired: this container goes without
        self.gen = mirror.generation(paths, copy)  # under the lock: what Docker will mount
        if self.gen is None:
            self.release()
            return
        self.args = ["--mount", f"type=bind,src={copy},dst={mirror.MOUNT},readonly",
                     "--env", f"GIT_ALTERNATE_OBJECT_DIRECTORIES={mirror.ALTERNATES}",
                     "--label", f"{LABEL}={self.gen}"]

    def started(self, up: Callable[[], bool], ended: Callable[[], bool],
                wait_s: float | None = None, sleep: Callable[[float], None] = time.sleep) -> bool:
        """Wait, holding the lock, until the container runs (Docker has mounted the copy) or
        ended; False when it did neither in time, and the caller removes it before `release`."""
        if self._fd is None:
            return True
        end = time.monotonic() + (START_WAIT_S if wait_s is None else wait_s)
        while True:
            if up() or ended():
                return True
            if time.monotonic() >= end:
                return False
            sleep(0.2)

    def release(self) -> None:
        mirror_lock.give(self._fd)
        self._fd = None


def gen_of(docker: Docker, container: str) -> str | None:
    """The generation a running container started with (one an earlier worker left)."""
    try:
        found = docker.run("inspect", "--format", f'{{{{index .Config.Labels "{LABEL}"}}}}',
                           container, timeout_s=ANSWER_S).strip()
    except DockerError:
        return None
    return found if found and found != "<no value>" else None


def in_use(docker: Docker) -> set[str] | None:
    """The generations containers on the node started with; None when Docker cannot say."""
    try:
        found = docker.run("ps", "--all", "--filter", f"label={LABEL}",
                           "--format", f'{{{{.Label "{LABEL}"}}}}')
    except DockerError:
        return None
    return {line.strip() for line in found.splitlines() if line.strip()}


def sweep(docker: Docker, paths: NodePaths, repos: list[str] | None = None) -> list[Path]:
    """Remove retired copies no container started with; nothing when Docker cannot say."""
    seen = {repo: mirror.retired(paths, repo)
            for repo in (mirror.repos(paths) if repos is None else repos)}
    seen = {repo: found for repo, found in seen.items() if found}
    used = in_use(docker) if seen else None  # read after the list: see the module's notes
    if used is None:
        return []
    gone = []
    for repo, found in seen.items():
        gone += mirror.sweep(paths, repo, used, found)
    return gone


def drop(docker: Docker, paths: NodePaths, repo: str) -> bool:
    """Retire the repository's copy and remove what no container uses; True if one was there."""
    had = mirror.retire(paths, repo) is not None
    sweep(docker, paths, [repo])
    mirror.tidy(paths, repo)
    return had
