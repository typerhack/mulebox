"""Whether an isolated runner has a run of GitHub's, or only stands by (place.py): its container runs in
both cases, so `mulebox off`, which waits for runs alone, looks inside it."""

from __future__ import annotations

from pathlib import Path

from mulebox.runners import guard, layout, place_container
from mulebox.runners.supervise import WORKER_NAMES, place_container_name
from mulebox.worker.docker import Docker, DockerError


def isolated(folder: Path) -> bool:
    return (guard.runner_meta(folder) or {}).get("isolated") is True


def up(folder: Path) -> bool:
    """Whether its container runs."""
    name = place_container_name(folder)
    return name is not None and place_container.running(Docker(), name)


def on_a_run(folder: Path) -> bool | None:
    """GitHub's `Runner.Worker` lives for one run, its listener for as long as the container. A slot held
    counts too, as its run may have only just ended. None when Docker cannot say."""
    if layout.is_busy(folder):
        return True
    if not up(folder):
        return False
    name = place_container_name(folder)
    if name is None:
        return False
    try:
        lines = Docker().run("top", name, "-eo", "pid,args").splitlines()  # Docker wants the pid
    except DockerError:
        return None if up(folder) else False  # it ended meanwhile
    return any(Path(word).name in WORKER_NAMES for line in lines[1:] for word in line.split()[1:3])


def remove(folder: Path) -> None:
    """Its containers, whatever runs in them: the worker, which would have ended them, is stopped."""
    place_container.remove_left(Docker(), folder.name)
