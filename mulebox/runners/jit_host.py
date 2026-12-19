"""Just-in-time runners for a host runner in `jit` mode (M16.12 step 2; design.md, The `--once`
build, Step 2).

`make` runs when the coordinator granted a slot to one of the runner's waiting GitHub jobs
(coordinator/gh_rows.py): a folder beside the runner (its programs hard-linked, so it costs no
space; its `.env`, hooks and guard as the runner's), a just-in-time runner from GitHub for it
(runners/jit.py, the node's `gh` an admin of the repository), started through the runner's own
service unit. GitHub gives such a runner one job and removes it after; one deleted before it got
a job never gets one, so stopping it is safe.

`tend` runs with the worker's loop and decides from the folder alone (a worker restart loses
nothing): a runner that ended is stopped and its folder removed once its last log lines were
read (KEEP_S); one given no job within NO_JOB_S is deleted on GitHub first, then stopped, and its
slot given back. Giving back is a `release`: the coordinator drops a slot that never ran a job
and leaves a finished one as it was.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import string
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType, Outcome
from mulebox.common.safepath import remove_tree
from mulebox.runners import jit, jit_files, layout
from mulebox.runners.github import GhRun, run_gh
from mulebox.runners.supervise import worker_pids
from mulebox.services.base import RUNNING, Manager
from mulebox.worker.link import CoordinatorLink, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.jit_host")
NO_JOB_S = 90.0
KEEP_S = 90.0  # after the runner ended: its last log lines are read for 60 s (LATE_LOG_S)
_LINKED = ("bin", "externals")  # GitHub's programs, hard-linked; `bin.<version>` too
_SKIPPED = {"_work", "_diag", ".runner", ".runner_migrated", ".credentials",
            ".credentials_rsaparams", "run-helper.sh", "svc.sh", "run.sh", "mulebox-hooks"}


def _suffix() -> str:
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(8))


def folders(paths: NodePaths) -> list[Path]:
    if not paths.runners.is_dir():
        return []
    return sorted(p for p in paths.runners.iterdir()
                  if p.is_dir() and not p.is_symlink() and (p / jit_files.INFO).is_file())


def grants(paths: NodePaths) -> set[str]:
    return {g for f in folders(paths) if (g := jit_files.grant_of(f))}


def _copy(base: Path, folder: Path) -> None:
    for entry in base.iterdir():
        name = entry.name
        if name in _SKIPPED or name.startswith(".mulebox-"):
            continue
        target = folder / name
        if entry.is_symlink():
            os.symlink(os.readlink(entry), target)
        elif entry.is_dir():
            if name in _LINKED or name.split(".")[0] in _LINKED:
                shutil.copytree(entry, target, symlinks=True, copy_function=os.link)
        else:
            shutil.copy2(entry, target)
    shutil.copy2(base / "run.sh", folder / jit_files.REAL_RUN)


def make(paths: NodePaths, services: Manager, base: str, grant: str, repo: str,
         labels: list[str], os_label: str, *, size: dict[str, Any] | None = None,
         run: GhRun = run_gh, clock: Callable[[], float] = time.time) -> Path:
    """Make and start a just-in-time runner for the slot `grant` of runner `base`, its run
    asking the slot's own `size` (the runner's when the row was made), never a later one."""
    base_folder = layout.runner_dir(paths, base)
    name = jit.runner_name(base, _suffix())
    folder = layout.runner_dir(paths, name)
    folder.mkdir(mode=0o750)
    made = None
    try:
        info = {"grant": grant, "repo": repo, "base": base, "made_at": clock()}
        layout.write_file(paths, folder / jit_files.INFO, json.dumps(info) + "\n")
        _copy(base_folder, folder)
        layout.write_file(paths, folder / "run.sh", jit_files.WRAPPER, 0o750)
        meta = {k: v for k, v in layout.read_meta(base_folder).items() if k != "size"}
        layout.write_meta(paths, folder, {**meta, "name": name, "jit_of": base,
                                          **({"size": size} if size else {})})
        made = jit.create(repo, name, [os_label, jit.arch_label(), *labels], run,
                          base=("self-hosted",))
        layout.write_file(paths, folder / jit_files.INFO,
                          json.dumps({**info, "runner_id": made.id}) + "\n")
        layout.write_file(paths, folder / jit_files.CONFIG, made.config + "\n", 0o600)
        services.runner_start(name, folder)
    except (MuleboxError, OSError):
        if made is not None:
            jit.delete(repo, made.id, run)
        remove_tree(folder, paths.roots)
        raise
    LOG.info("just-in-time runner %s made for slot %s of %s", name, grant, base)
    return folder


def _ran(folder: Path, info: dict[str, Any]) -> bool:
    return bool(info.get("ran")) or (folder / layout.RESERVATION_FILE).exists() \
        or bool(worker_pids(folder))


def tend(paths: NodePaths, services: Manager, link: CoordinatorLink, *, run: GhRun = run_gh,
         clock: Callable[[], float] = time.time) -> None:
    """Stop and remove just-in-time runners that ended or got no job; give back their slots."""
    now = clock()
    for folder in folders(paths):
        info = jit_files.info(folder) or {}
        done = folder / jit_files.DONE
        if done.exists():  # the runner ended: a reservation file left by a crash means nothing
            if now - done.stat().st_mtime >= KEEP_S:
                _remove(paths, services, link, folder, info)
            continue
        busy = bool(worker_pids(folder))
        if busy or (folder / layout.RESERVATION_FILE).exists() or info.get("ran"):
            if not busy and services.runner_state(folder.name) != RUNNING:
                # its unit is gone with no DONE: a run.sh before 1.147.3 in a slot, or a reboot
                LOG.info("just-in-time runner %s ended with its service", folder.name)
                layout.write_file(paths, done, "")
                continue
            if not info.get("ran"):
                layout.write_file(paths, folder / jit_files.INFO,
                                  json.dumps({**info, "ran": True}) + "\n")
            continue
        made_at = info.get("made_at")
        if not _ran(folder, info) and (not isinstance(made_at, (int, float))
                                       or now - made_at >= NO_JOB_S):
            runner_id, repo = info.get("runner_id"), info.get("repo")
            if isinstance(runner_id, int) and isinstance(repo, str) \
                    and not jit.delete(repo, runner_id, run):
                LOG.warning("GitHub did not delete runner %s; it may have just got a job", folder.name)
                continue
            LOG.info("just-in-time runner %s got no job in %.0f s; slot given back",
                     folder.name, NO_JOB_S)
            _remove(paths, services, link, folder, info)


def _remove(paths: NodePaths, services: Manager, link: CoordinatorLink, folder: Path,
            info: dict[str, Any]) -> None:
    try:
        services.runner_stop(folder.name)
    except MuleboxError as exc:
        LOG.warning("could not stop %s: %s", folder.name, exc)
        return
    grant = info.get("grant")
    if isinstance(grant, str):
        try:
            link.call(request(MessageType.RELEASE, job_id=grant, outcome=Outcome.CANCELLED.value))
        except (MuleboxError, OSError) as exc:
            LOG.warning("could not give back slot %s: %s; its lease ends it", grant, exc)
    remove_tree(folder, paths.roots)
