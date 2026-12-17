"""`--once` rounds for a host runner in `once` mode (M16.12 step 3; design.md, The `--once` build).

For a repository whose admin the owner is not (no just-in-time runners there). The runner's own
service is stopped; when the coordinator grants a slot to one of its waiting GitHub jobs
(coordinator/gh_rows.py), `start` runs the runner's own registration once, `run.sh --once`, in
its own folder, as a unit of its own (services/systemd.py once_start), so supervision and its live
log work as for any run. The round's grant is kept in the folder (jit_files.ONCE) for the hook's
`reserve`. The coordinator grants one slot per runner at a time.

`tend`, with the worker's loop: a round given no job within NO_JOB_S is stopped (SIGTERM while
it listens loses nothing, seen 2026-12-12) and its slot given back; a round that ended gives its
slot back (dropped if never used, left as it was if its run finished). A round that failed
before any job (GitHub dropped `--once`, removed the runner, or refused its version) puts the
runner back in `listen` and says so, as `once` is only ever a choice the owner made.

GitHub warns `--once` is going away. Runners above TESTED_MAX were never tried with it: they
listen instead, said in the log and in `runner mode`.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType, Outcome
from mulebox.common.safepath import remove_tree
from mulebox.runners import jit_files, layout
from mulebox.runners.supervise import worker_pids
from mulebox.services.base import Manager, ServiceError
from mulebox.worker.link import CoordinatorLink, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.once_host")
NO_JOB_S = 90.0
TESTED_MAX = (2, 339, 0)  # the newest runner `--once` was tried with (2026-12-15)
STOPPED_OK = (0, 143, None)  # an ended round, or one stopped while it listened


def version_ok(meta: dict[str, Any]) -> bool:
    """False for a runner newer than TESTED_MAX; True when its version is not known."""
    try:
        parts = tuple(int(x) for x in str(meta.get("version") or "").split("."))
    except ValueError:
        return True
    return not parts or parts <= TESTED_MAX


def supported(services: Manager) -> bool:
    return hasattr(services, "once_start")  # systemd; not yet launchd


def grants(paths: NodePaths) -> set[str]:
    return {g for f in layout.runner_folders(paths)
            if (g := (jit_files.read(f / jit_files.ONCE) or {}).get("grant"))}


class RoundBusy(MuleboxError):
    """The runner's last round has not been tended yet: the grant waits, nothing failed."""


def start(paths: NodePaths, services: Manager, name: str, grant: str, *,
          clock: Callable[[], float] = time.time) -> None:
    folder = layout.runner_dir(paths, name)
    if (folder / jit_files.ONCE).exists():
        raise RoundBusy(f"runner {name}'s last round is still being ended")
    if not supported(services):
        raise MuleboxError("`once` runs on systemd nodes only for now")
    if not version_ok(layout.read_meta(folder)):
        raise MuleboxError(f"runner {name} is newer than {'.'.join(map(str, TESTED_MAX))}, "
                           "the newest tried with `--once`")
    layout.write_file(paths, folder / jit_files.ONCE,
                      json.dumps({"grant": grant, "started_at": clock()}) + "\n")
    try:
        services.once_start(name, folder)  # type: ignore[attr-defined]
    except ServiceError:
        remove_tree(folder / jit_files.ONCE, paths.roots)
        raise
    LOG.info("runner %s takes one job (--once) for slot %s", name, grant)


def _took(folder: Path, round_: dict[str, Any]) -> bool:
    """Its round took a job: the hook's file names this round's grant (a file a crash left
    names an older one), or a job process runs in the folder."""
    held = (jit_files.read_text(folder / layout.RESERVATION_FILE) or "").strip()
    return held == round_.get("grant") or bool(worker_pids(folder))


def tend(paths: NodePaths, services: Manager, link: CoordinatorLink, *,
         clock: Callable[[], float] = time.time) -> None:
    if not supported(services):
        return
    now = clock()
    for folder in layout.runner_folders(paths):
        round_ = jit_files.read(folder / jit_files.ONCE)
        if round_ is None:
            continue
        name = folder.name
        try:
            active, status = services.once_state(name)  # type: ignore[attr-defined]
        except ServiceError as exc:  # not known: the round and its slot are kept
            LOG.warning("state of %s's round not read: %s", name, exc)
            continue
        took = round_.get("ran") or _took(folder, round_)
        if took and not round_.get("ran"):
            round_ = {**round_, "ran": True}
            layout.write_file(paths, folder / jit_files.ONCE, json.dumps(round_) + "\n")
        if not active:
            _round_done(services, name)
            if not took and status not in STOPPED_OK:
                fall_back(paths, services, name, f"its `--once` round ended with {status}")
            _end(paths, link, folder, round_)
            continue
        started = round_.get("started_at")
        if took or (isinstance(started, (int, float)) and now - started < NO_JOB_S):
            continue
        # No job in NO_JOB_S. A job GitHub hands it in the second before the stop still fails
        # (no check closes that window; design.md, Step 3); one seen just now keeps its round.
        if _took(folder, round_):
            continue
        LOG.info("runner %s got no job in %.0f s; its round stopped", name, NO_JOB_S)
        try:
            services.once_stop(name)  # type: ignore[attr-defined]
        except ServiceError as exc:
            LOG.warning("%s; its slot is kept until it ends", exc)
            continue
        _end(paths, link, folder, round_)


def _round_done(services: Manager, name: str) -> None:
    """Give back the slot a round that ended ran in (runners/sliced_services.py), if any."""
    done = getattr(services, "round_done", None)
    if done is not None:
        done(name)


def fall_back(paths: NodePaths, services: Manager, name: str, why: str) -> None:
    """Put runner `name` back in `listen`, its service started again."""
    folder = layout.runner_dir(paths, name)
    layout.write_meta(paths, folder, {**layout.read_meta(folder), "mode": "listen"})
    services.runner_start(name, folder)
    LOG.warning("runner %s listens again (mode listen): %s. GitHub's time limit counts the "
                "wait again; `mulebox runner mode %s once` tries again", name, why, name)


def _end(paths: NodePaths, link: CoordinatorLink, folder: Path, round_: dict[str, Any]) -> None:
    grant = round_.get("grant")
    if isinstance(grant, str):
        try:
            link.call(request(MessageType.RELEASE, job_id=grant, outcome=Outcome.CANCELLED.value))
        except (MuleboxError, OSError) as exc:
            LOG.warning("could not give back slot %s: %s; its lease ends it", grant, exc)
    remove_tree(folder / jit_files.ONCE, paths.roots)
