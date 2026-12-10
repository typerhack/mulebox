"""When a plain runner's run began and ended, and the containers that run started (M16.10).

A Compose container says where it was started from (its working-folder label), not who started
it: the owner can start a stack of their own from a runner's checkout too. So a container is
taken for a run's only when, besides being started from that runner's `_work`, it was created
while the run went on: between the job-started hook's start and the job-completed hook's.

`<runners>/<runner>/.mulebox-run` keeps those two times, written by the hooks through safefile:
`begin` at the started hook's very start (before the run waits for a slot), `end` at the completed
hook's start. The started hook reads the run before it first, so the next run's check finds the
containers of a run whose completed hook never ran (a crash), and only those. A container created
outside every run, or with no record yet (a runner from before this), is never removed: it is
counted and said. An isolated runner (place.py) keeps no record: its jobs run in a container of
their own and have no `_work` on the node.

Docker's `CreatedAt` has whole seconds and the node's own zone (`2026-12-10 16:27:51 +0100 CET`),
so a window is widened by SLACK_S at each end.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mulebox.common import safefile
from mulebox.common.errors import MuleboxError
from mulebox.runners import layout, reservation_file
from mulebox.runners.runner_meter import WORKDIR_LABEL, runner_containers
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths

FILE = ".mulebox-run"
SLACK_S = 2.0
_MAX_BYTES = 256


@dataclass(frozen=True)
class Window:
    start: float
    end: float | None = None  # None: the run has not ended (its own completed hook uses now)

    def holds(self, created: float, now: float) -> bool:
        end = self.end if self.end is not None else now
        return self.start - SLACK_S <= created <= end + SLACK_S


def _path(paths: NodePaths, runner: str) -> Path:
    return reservation_file.runner_dir(paths, runner) / FILE


def _plain(paths: NodePaths, runner: str) -> bool:
    folder = reservation_file.runner_dir(paths, runner)
    return folder.is_dir() and layout.read_meta(folder).get("isolated") is not True


def read(paths: NodePaths, runner: str) -> Window | None:
    """The runner's current or last run; None when there is no readable record."""
    try:
        text = safefile.read_text(_path(paths, runner), paths.roots, _MAX_BYTES)
        data = json.loads(text or "")
    except (MuleboxError, OSError, ValueError):
        return None
    data = data if isinstance(data, dict) else {}
    start, end = data.get("started_at"), data.get("ended_at")
    if not isinstance(start, (int, float)) or isinstance(start, bool):
        return None
    return Window(float(start), float(end) if isinstance(end, (int, float))
                  and not isinstance(end, bool) else None)


def _write(paths: NodePaths, runner: str, window: Window) -> None:
    record = {"started_at": window.start,
              **({"ended_at": window.end} if window.end is not None else {})}
    safefile.write_text(_path(paths, runner), json.dumps(record) + "\n", paths.roots)


def begin(paths: NodePaths, runner: str, now: float) -> Window | None:
    """Record a run's start; the run before it, as recorded (None: none, or isolated)."""
    if not _plain(paths, runner):
        return None
    before = read(paths, runner)
    _write(paths, runner, Window(now))
    return before


def end(paths: NodePaths, runner: str, now: float) -> Window | None:
    """Record the end of the runner's current run; that run, or None when none was recorded."""
    current = read(paths, runner)
    if current is None or current.end is not None or not _plain(paths, runner):
        return None
    ended = Window(current.start, now)
    _write(paths, runner, ended)
    return ended


def created_at(text: str) -> float | None:
    """Docker's `CreatedAt` as a Unix time; None when it reads otherwise."""
    parts = text.split()
    try:
        return datetime.strptime(" ".join(parts[:3]), "%Y-%m-%d %H:%M:%S %z").timestamp()
    except ValueError:
        return None


@dataclass(frozen=True)
class Found:
    ids: list[str]  # the run's: from this runner's `_work`, created while the run went on
    others: int  # from this runner's `_work` too, created outside the run: never removed


def containers(docker: Docker, runners_root: Path, runner: str, window: Window | None,
               now: float) -> Found:
    """This runner's containers, sorted by the window. DockerError when Docker does not answer."""
    lines = docker.lines("ps", "--all", "--no-trunc", "--filter", f"label={WORKDIR_LABEL}",
                         "--format", f'{{{{.ID}}}}\t{{{{.Label "{WORKDIR_LABEL}"}}}}\t'
                         "{{.CreatedAt}}")
    created = {}
    for line in lines:
        parts = line.split("\t")
        if len(parts) == 3:
            created[parts[0]] = created_at(parts[2])
    mine = runner_containers([line.rsplit("\t", 1)[0] for line in lines], runners_root)
    ids = mine.get(runner, [])
    tied = [cid for cid in ids if window is not None and (stamp := created.get(cid)) is not None
            and window.holds(stamp, now)]
    return Found(tied, len(ids) - len(tied))
