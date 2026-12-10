"""Which containers started from a runner's `_work` are a run's, by evidence first (M16.10).

A container is listed when Compose started it from this runner's `_work` (its working-folder
label). Then, for each:

1. its own environment, when the workflow passed GitHub's variables into it: `RUNNER_NAME` of
   another runner makes it not this runner's run; a `GITHUB_RUN_ID` makes it that run's, if a
   recorded run (run_window.py) has that id and it was created while that run, or the doubtful
   time after it, went on, and no run's otherwise;
2. with no such word from itself, its creation time: inside a run's window it is the run's;
   in the doubtful time after a crashed run (run_window.py) it is doubtful; else it is not a
   run's (the owner's own stack, or from before mulebox kept a record).

Only the run's are removed. A doubtful one is never removed and holds back giving files back,
named so the owner can remove it if it is not theirs. Only the two variables are read from an
environment, never kept or said: the others can hold secrets. Each container is asked on its
own, and only one created where a run reaches; one whose environment cannot be read (gone in
between, or Docker failing) is doubtful, never removed.

What no evidence can tell: a stack the owner starts from a runner's checkout while a run of it
goes on, from a Compose file that passes neither variable, is taken for the run's and removed
with its anonymous volumes. Owners should not start stacks from a runner's `_work`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from mulebox.common.compose import LABEL_COMPOSE_PROJECT
from mulebox.common.deadline import UNBOUNDED, Deadline
from mulebox.common.log import get_logger
from mulebox.runners.run_window import Window
from mulebox.runners.runner_meter import WORKDIR_LABEL, runner_containers
from mulebox.worker.docker import Docker, DockerError, call_timeout

LOG = get_logger("runners.run_containers")
ENV_RUN, ENV_RUNNER = "GITHUB_RUN_ID", "RUNNER_NAME"
SERVICE_LABEL = "com.docker.compose.service"
SHOWN = 10  # names said at most; the rest as a count


@dataclass(frozen=True)
class Container:
    id: str
    name: str = ""
    project: str = ""
    service: str = ""

    def said(self) -> str:
        what = ", ".join(part for part in (self.project and f"project {self.project}",
                                           self.service and f"service {self.service}") if part)
        return f"{self.name or self.id[:12]}{f' ({what})' if what else ''}"


@dataclass
class Found:
    ids: list[Container] = field(default_factory=list)  # the run's: removed
    doubtful: list[Container] = field(default_factory=list)  # never removed, hold back files
    others: int = 0  # not a run's: never removed, only counted


def names(found: list[Container]) -> str:
    """The containers by name, at most SHOWN of them."""
    shown = ", ".join(c.said() for c in found[:SHOWN])
    return shown + (f" and {len(found) - SHOWN} more" if len(found) > SHOWN else "")


def created_at(text: str) -> float | None:
    """Docker's `CreatedAt` as a Unix time; None when it reads otherwise."""
    parts = text.split()
    try:
        return datetime.strptime(" ".join(parts[:3]), "%Y-%m-%d %H:%M:%S %z").timestamp()
    except ValueError:
        return None


def _listed(docker: Docker, runners_root: Path, runner: str,
            deadline: Deadline) -> list[tuple[Container, float | None]]:
    lines = docker.lines(
        "ps", "--all", "--no-trunc", "--filter", f"label={WORKDIR_LABEL}", "--format",
        f'{{{{.ID}}}}\t{{{{.Label "{WORKDIR_LABEL}"}}}}\t{{{{.CreatedAt}}}}\t{{{{.Names}}}}\t'
        f'{{{{.Label "{LABEL_COMPOSE_PROJECT}"}}}}\t{{{{.Label "{SERVICE_LABEL}"}}}}',
        timeout_s=call_timeout(deadline))
    mine = set(runner_containers(["\t".join(line.split("\t")[:2]) for line in lines],
                                 runners_root).get(runner, []))
    found = []
    for line in lines:
        parts = (line.split("\t") + [""] * 6)[:6]
        if parts[0] in mine:
            found.append((Container(parts[0], parts[3], parts[4], parts[5]),
                          created_at(parts[2])))
    return found


def _environment(docker: Docker, cid: str, deadline: Deadline) -> dict | None:
    """GITHUB_RUN_ID and RUNNER_NAME from one container's own environment, nothing else; None
    when it cannot be read (gone in between, or Docker failing): no evidence either way."""
    try:
        raw = docker.run("inspect", "--format", "{{json .Config.Env}}", cid,
                         timeout_s=call_timeout(deadline))
        env = json.loads(raw)
    except (DockerError, ValueError) as exc:
        LOG.info("cannot read the environment of container %s: %s", cid[:12], exc)
        return None
    pairs = (item.partition("=") for item in env if isinstance(item, str)) \
        if isinstance(env, list) else ()
    return {k: v for k, _, v in pairs if k in (ENV_RUN, ENV_RUNNER) and v}


def _whose(env: dict | None, created: float, runner: str, windows: tuple[Window, ...],
           now: float) -> str:
    """'run', 'doubtful' or 'other', for a container created where a window reaches."""
    if env is None:
        return "doubtful"  # its evidence could not be read: never removed
    if env.get(ENV_RUNNER, runner) != runner:
        return "other"
    if run_id := env.get(ENV_RUN):
        ours = [w for w in windows if w.run_id == run_id]
        return "run" if any(w.reaches(created, now) for w in ours) else "other"
    if any(w.holds(created, now) for w in windows):
        return "run"
    return "doubtful" if any(w.reaches(created, now) for w in windows) else "other"


def containers(docker: Docker, runners_root: Path, runner: str, windows: tuple[Window, ...],
               now: float, deadline: Deadline = UNBOUNDED) -> Found:
    """This runner's containers, sorted. DockerError when Docker does not answer in time."""
    found = Found()
    for container, created in _listed(docker, runners_root, runner, deadline):
        if created is None or not any(w.reaches(created, now) for w in windows):
            found.others += 1  # outside every run: no need to ask it anything
            continue
        whose = _whose(_environment(docker, container.id, deadline), created, runner, windows,
                       now)
        if whose == "run":
            found.ids.append(container)
        elif whose == "doubtful":
            found.doubtful.append(container)
        else:
            found.others += 1
    return found
