"""When a plain runner's runs went on, kept until their containers are proven gone (M16.10).

A Compose container says where it was started from (its working-folder label), not who started
it: the owner can start a stack of their own from a runner's checkout too. So a container is
taken for a run's only when, besides being started from that runner's `_work`, it was created
while the run went on (run_containers.py, which also reads what a container's own environment
says of its run).

`<runners>/<runner>/.mulebox-run` keeps, through safefile:

- `current`: the run going on, from the moment its slot was granted (`begin`, after the started
  hook's own repair, so neither the wait in mulebox's line nor the repair counts) with its
  GITHUB_RUN_ID; it ends at the completed hook's start (`end`);
- `pending`: runs that ended and whose containers are not yet proven gone. A run leaves the list
  only once a repair proved none of its containers left (`cleared`), so a removal that failed
  twice never loses its run, and none is dropped for their number;
- `helper`: the name of a helper giving files back (worker/reclaim.py) that could not be proven
  gone, so the next hook proves it gone before anything else, even when Docker cannot list.

A run whose completed hook never ran (a crash) is closed at the next started hook's very start
(`close_open`), never left open over the idle time after it: its end is the last sign of it, the
newest write to its runner diary before the current one (`_diag/Worker_*.log`), else its start;
from there to the next hook's start (`until`) a container is doubtful, neither the run's nor
the owner's for sure, so it is never removed and it holds back giving files back (said, with
its name). An isolated runner (place.py) keeps no record: its jobs run in a container of their
own and have no `_work` on the node. A record of the format before (`started_at`, `ended_at`)
is still read.

Docker's `CreatedAt` has whole seconds and the node's own zone (`2026-12-10 16:27:51 +0100 CET`),
so a window is widened by SLACK_S at each end.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from mulebox.common import safefile
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.runners import layout, reservation_file
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.run_window")
FILE = ".mulebox-run"
SLACK_S = 2.0
_MAX_BYTES = 4 * 1024 * 1024  # runs are never dropped unproven: room for thousands


@dataclass(frozen=True)
class Window:
    start: float
    end: float | None = None  # None: the run goes on (its own completed hook uses now)
    run_id: str | None = None  # GITHUB_RUN_ID, matched against a container's environment
    until: float | None = None  # closed after a crash: doubtful from `end` to here

    def last(self, now: float) -> float:
        """Up to where a container is the run's: its end, or now for a run going on."""
        return self.end if self.end is not None else now

    def holds(self, created: float, now: float) -> bool:
        return self.start - SLACK_S <= created <= self.last(now) + SLACK_S

    def reaches(self, created: float, now: float) -> bool:
        """Holds, or falls in the doubtful time after a crash."""
        far = self.until if self.until is not None else self.last(now)
        return self.start - SLACK_S <= created <= far + SLACK_S


@dataclass(frozen=True)
class Record:
    current: Window | None = None
    pending: tuple[Window, ...] = ()
    helper: str | None = None  # a helper giving files back not proven gone (reclaim.py)

    def windows(self) -> tuple[Window, ...]:
        return (*self.pending, *((self.current,) if self.current else ()))


def _path(paths: NodePaths, runner: str) -> Path:
    return reservation_file.runner_dir(paths, runner) / FILE


def _plain(paths: NodePaths, runner: str) -> bool:
    folder = reservation_file.runner_dir(paths, runner)
    return folder.is_dir() and layout.read_meta(folder).get("isolated") is not True


def _number(value: Any) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    return float(value) if ok else None


def _window(data: Any) -> Window | None:
    if not isinstance(data, dict) or (start := _number(data.get("started_at"))) is None:
        return None
    run_id = data.get("run_id")
    return Window(start, _number(data.get("ended_at")),
                  run_id if isinstance(run_id, str) and run_id else None,
                  _number(data.get("until")))


def read(paths: NodePaths, runner: str) -> Record:
    """The runner's record; an empty one when there is none or it cannot be read."""
    try:
        data = json.loads(safefile.read_text(_path(paths, runner), paths.roots, _MAX_BYTES)
                          or "")
    except (MuleboxError, OSError, ValueError):
        return Record()
    if not isinstance(data, dict):
        return Record()
    if "started_at" in data:  # the format before: one run
        old = _window(data)
        if old is None:
            return Record()
        return Record(pending=(old,)) if old.end is not None else Record(current=old)
    pending = data.get("pending") if isinstance(data.get("pending"), list) else []
    helper = data.get("helper")
    return Record(_window(data.get("current")),
                  tuple(w for w in map(_window, pending) if w is not None and w.end is not None),
                  helper if isinstance(helper, str) and helper else None)


def _dump(window: Window) -> dict[str, Any]:
    found = {"started_at": window.start, "ended_at": window.end, "run_id": window.run_id,
             "until": window.until}
    return {name: value for name, value in found.items() if value is not None}


def _write(paths: NodePaths, runner: str, record: Record) -> None:
    pending = record.pending
    if len(pending) > 1 and len(pending) % 10 == 0:
        LOG.warning("runner %s: %d runs with containers not proven gone", runner, len(pending))
    data = {"current": _dump(record.current) if record.current else None,
            "pending": [_dump(w) for w in pending],
            **({"helper": record.helper} if record.helper else {})}
    safefile.write_text(_path(paths, runner), json.dumps(data) + "\n", paths.roots)


def last_sign(paths: NodePaths, runner: str, after: float, now: float) -> float | None:
    """The last write to the runner's diary of a run before the current job: the newest
    `Worker_*.log` but the newest one (the current job's own), between `after` and `now`."""
    folder = reservation_file.runner_dir(paths, runner) / "_diag"
    try:
        logs = sorted(folder.glob("Worker_*.log"))[:-1]
        times = [os.stat(p, follow_symlinks=False).st_mtime for p in logs]
    except OSError:
        return None
    seen = [t for t in times if after <= t <= now]
    return max(seen) if seen else None


def _crashed(paths: NodePaths, runner: str, run: Window, now: float) -> Window:
    sign = last_sign(paths, runner, run.start, now)
    return replace(run, end=sign if sign is not None else run.start, until=now)


def close_open(paths: NodePaths, runner: str, now: float) -> Window | None:
    """At a started hook's very start: a run still open (its completed hook never ran) is
    closed at its last sign and kept as pending; that run, or None."""
    record = read(paths, runner)
    if record.current is None or not _plain(paths, runner):
        return None
    closed = _crashed(paths, runner, record.current, now)
    _write(paths, runner, replace(record, current=None, pending=(*record.pending, closed)))
    return closed


def begin(paths: NodePaths, runner: str, now: float, run_id: str | None = None) -> None:
    """Record a run's start, as its slot is granted; the pending runs are kept."""
    if not _plain(paths, runner):
        return
    record = read(paths, runner)
    open_one = (_crashed(paths, runner, record.current, now),) if record.current else ()
    _write(paths, runner, replace(record, current=Window(now, run_id=run_id),
                                  pending=(*record.pending, *open_one)))


def end(paths: NodePaths, runner: str, now: float) -> Window | None:
    """Record the end of the runner's current run, kept as pending; that run, or None."""
    record = read(paths, runner)
    if record.current is None or not _plain(paths, runner):
        return None
    ended = replace(record.current, end=now)
    _write(paths, runner, replace(record, current=None, pending=(*record.pending, ended)))
    return ended


def cleared(paths: NodePaths, runner: str, done: tuple[Window, ...]) -> None:
    """Forget the pending runs in `done`: none of their containers is left."""
    record = read(paths, runner)
    left = tuple(w for w in record.pending if w not in done)
    if left != record.pending and _plain(paths, runner):
        _write(paths, runner, replace(record, pending=left))


def helper_left(paths: NodePaths, runner: str, name: str | None) -> None:
    """Keep the name of a helper not proven gone (None: it is gone), for the next hook."""
    record = read(paths, runner)
    if record.helper != name and _plain(paths, runner):
        _write(paths, runner, replace(record, helper=name))
