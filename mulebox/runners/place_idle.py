"""Whether an isolated runner has a run of GitHub's, or only stands by (place.py): its container runs in
both cases, so `mulebox off`, which waits for runs alone, looks inside it."""

from __future__ import annotations

import time
from pathlib import Path

from mulebox.runners import guard, layout, place_container
from mulebox.runners.supervise import WORKER_NAMES, place_container_name
from mulebox.worker.docker import Docker, DockerError

GONE_TRIES = 10  # a second apart


def isolated(folder: Path) -> bool:
    return (guard.runner_meta(folder) or {}).get("isolated") is True


def up(folder: Path) -> bool | None:
    """Whether its container runs; None when Docker cannot say."""
    name = place_container_name(folder)
    return False if name is None else place_container.known_running(Docker(), name)


def on_a_run(folder: Path, tended: bool = True) -> bool | None:
    """GitHub's `Runner.Worker` lives for one run, its listener for as long as the container. A slot held
    counts too, as its run may have only just ended, but only while a worker runs (`tended`): with none,
    nobody takes a left one away. None when Docker cannot say."""
    if tended and layout.is_busy(folder):
        return True
    if (runs := up(folder)) is not True:
        return runs
    name = place_container_name(folder)
    if name is None:
        return False
    try:
        lines = Docker().run("top", name, "-eo", "pid,args").splitlines()  # Docker wants the pid
    except DockerError:
        return False if up(folder) is False else None  # it ended meanwhile
    return any(Path(word).name in WORKER_NAMES for line in lines[1:] for word in line.split()[1:3])


def remove(folder: Path) -> bool:
    """Its containers by their label, whatever runs in them: the worker, which would have ended them, is
    stopped, and what it wrote down of them may be gone. Whether there was one; raises while one is still
    there, or when Docker cannot say."""
    docker = Docker()
    found = place_container.remove_left(docker, folder.name)
    for _ in range(GONE_TRIES):  # one that ended by itself may take a moment to go
        if not (left := place_container.left(docker, folder.name)):
            return bool(found)
        time.sleep(1.0)
    raise place_container.PlaceError(f"its container {left[0]} is still there")
