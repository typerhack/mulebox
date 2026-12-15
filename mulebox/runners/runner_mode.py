"""How a host runner takes GitHub's jobs (M16.12, design.md, The `--once` build): its `mode`,
kept in `.mulebox-runner.json`.

- `listen` (the default, today's): the runner listens to GitHub all the time and its job waits
  for a slot in the hook, where GitHub's time limit counts the wait.
- `jit`: a just-in-time runner made per job once the line grants it a slot (needs the node's
  `gh` admin of the repository).
- `once`: `run.sh --once` started once the line grants it a slot (for a repository whose admin
  the owner is not; warned by GitHub as going away).

Setting `jit` or `once` stops the runner's own service (it would listen to GitHub all the
time); `jit` once the node's `gh` is found an admin of the repository, `once` on systemd nodes
and for a runner no newer than once_host.TESTED_MAX. Setting `listen` starts it again. An older
worker makes no runner on a grant: before going back to one, set `listen`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.runners import jit, layout
from mulebox.runners.names import RunnerUsageError
from mulebox.services.base import Manager
from mulebox.worker.paths import NodePaths

LISTEN, JIT, ONCE = "listen", "jit", "once"
ONCE_FILE = ".mulebox-once.json"  # jit_files.ONCE
MODES = (LISTEN, JIT, ONCE)
KEY = "mode"


def of(meta: dict[str, Any]) -> str:
    mode = meta.get(KEY)
    return mode if mode in MODES else LISTEN


def set_mode(paths: NodePaths, name: str, mode: str, services: Manager | None = None,
             admin: Callable[[str], tuple[bool, str]] = jit.admin) -> Path:
    """Set runner `name`'s mode and start or stop its service (with `services`); the folder.
    Isolated runners have their own (M23.6)."""
    if mode not in MODES:
        raise RunnerUsageError(f"mode must be one of {', '.join(MODES)}, got {mode!r}")
    folder = layout.runner_dir(paths, name)
    meta = layout.read_meta(folder)
    if not folder.is_dir() or not meta:
        raise RunnerUsageError(f"no runner {name} on this machine; see `mulebox runner list`")
    if meta.get("isolated"):
        raise RunnerUsageError(f"runner {name} is isolated: it already makes a one-job runner "
                               "per run, and keeps its own way")
    if mode == JIT:
        if not admin(meta["repo"])[0]:
            raise RunnerUsageError(f"`jit` needs the node's `gh` signed in as an admin of "
                                   f"{meta['repo']}; `once` is for a repository whose admin "
                                   "you are not")
    if mode == ONCE:
        from mulebox.runners import once_host  # once_host -> supervise -> ...

        if services is not None and not once_host.supported(services):
            raise RunnerUsageError("`once` runs on systemd nodes only for now")
        if not once_host.version_ok(meta):
            raise RunnerUsageError(f"runner {name} is {meta.get('version')}, newer than any "
                                   "tried with `--once`; it keeps listening")
    layout.write_meta(paths, folder, {**meta, KEY: mode})
    if services is not None:
        if mode in (JIT, ONCE):
            services.runner_stop(name)
        elif of(meta) in (JIT, ONCE):
            if hasattr(services, "once_stop"):
                services.once_stop(name)
            (folder / ONCE_FILE).unlink(missing_ok=True)
            services.runner_start(name, folder)
    return folder
