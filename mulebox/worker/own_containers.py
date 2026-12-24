"""Which running containers are a job's, also those it started itself.

mulebox labels the containers it makes for a job (common/compose.py `LABEL_JOB`). A job's own
command can start more, with `docker compose up` or `docker run` in a script, and those carry no
such label: a real load test ran nine of them at 2 cores while its card read 0.1. They are found
by where they came from. One job at a time runs in a project's folder on the node, so an
unlabelled container is that job's when

- Compose started it from inside the folder (the working folder Compose labels it with),
- it mounts something inside the folder (`docker run -v "$PWD:/app"`), or
- it names no working folder and shares its Compose project with one found the first way.

A container left running there by an earlier job counts for the one in the folder now.
Not found: a `docker run` that mounts nothing of the folder (run_usage.py finds it by the command
that started it), and every `docker build`, whose work Docker does in its own service
(build_usage.py).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from mulebox.common import compose
from mulebox.common.mounts import is_within
from mulebox.worker import background
from mulebox.worker.docker import Docker, DockerError

_FORMAT = "\t".join(("{{.ID}}", *(f'{{{{.Label "{label}"}}}}' for label in (
    compose.LABEL_JOB, compose.LABEL_COMPOSE_PROJECT, compose.LABEL_COMPOSE_WORKDIR,
    compose.LABEL_COMPOSE_SERVICE)), "{{.Mounts}}", "{{.Image}}",
    f'{{{{.Label "{compose.LABEL_COMPOSE_NUMBER}"}}}}'))


@dataclass(frozen=True)
class Seen:
    """One running container, as far as whose it is."""

    id: str
    job: str = ""  # mulebox's label: the job it was made for
    project: str = ""  # Compose's project
    folder: str = ""  # the folder Compose ran in
    service: str = ""
    sources: tuple[str, ...] = ()  # what it mounts: folders on the node, and volumes' names
    image: str = ""  # the name it was started by, or an id
    composed: bool = False  # Compose made it; else its project came with its image or a script


def parse(line: str) -> Seen:
    """A line of `docker ps` in `_FORMAT`; what a line lacks at its end is empty."""
    parts = (line.split("\t") + [""] * 8)[:8]
    return Seen(*parts[:5], tuple(part for part in parts[5].split(",") if part), parts[6],
                bool(parts[7]))


def _inside(path: str, folders: list[Path]) -> bool:
    if not path.startswith("/"):
        return False
    place = Path(os.path.normpath(path))
    return any(is_within(place, folder) for folder in folders)


def started_in(seen: Iterable[Seen], folder: Path) -> list[Seen]:
    """The containers with no mulebox label that came from inside `folder`."""
    folders = [Path(os.path.normpath(folder)), Path(os.path.realpath(folder))]
    free = [one for one in seen if not one.job]
    projects = {one.project for one in free if one.project and _inside(one.folder, folders)}
    return [one for one in free if _inside(one.folder, folders)
            or any(_inside(source, folders) for source in one.sources)
            or (not one.folder and one.project in projects)]


def running(docker: Docker) -> list[Seen]:
    """Every container running now."""
    return [parse(line) for line in docker.lines("ps", "--no-trunc", "--format", _FORMAT)]


class ContainerList(background.Polled[list[Seen]]):
    """The job's containers, asked of Docker beside the loop (background.Polled), each with its
    compose service's name, kept in `names` from the last answer.

    `needed`: mulebox made containers for this job, so an unknown list leaves its reading
    unknown. Any other job is still measured by its processes on a node with no Docker, or while
    Docker is slow: `ids` then gives the last list known."""

    def __init__(self, docker: Docker, job_id: str,
                 folder: Callable[[], Path | None] = lambda: None,
                 needed: bool = True) -> None:
        super().__init__(lambda: self._ask_docker(docker, job_id, folder))
        self.needed = needed
        self.names: dict[str, str] = {}
        self._known: list[str] = []

    @staticmethod
    def _ask_docker(docker: Docker, job_id: str, folder: Callable[[], Path | None]) -> list[Seen]:
        seen = running(docker)
        place = folder()
        own = started_in(seen, place) if place is not None else []
        return [one for one in seen if one.job == job_id] + own

    def ids(self) -> list[str] | None:
        found = self.value()
        if found is None:
            return None if self.needed else self._known
        self.names = {one.id: one.service for one in found if one.service}
        self._known = [one.id for one in found]
        return self._known

    def now(self) -> list[str]:
        """The ids, asked at once: for a caller already beside the loop (darwin_jobs.py)."""
        try:
            return [one.id for one in self._ask()]
        except DockerError:
            if self.needed:
                raise
            return []
