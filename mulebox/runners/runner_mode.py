"""How a host runner takes GitHub's jobs (M16.12, design.md, The `--once` build): its `mode`,
kept in `.mulebox-runner.json`.

- `listen` (the default, today's): the runner listens to GitHub all the time and its job waits
  for a slot in the hook, where GitHub's time limit counts the wait.
- `jit`: a just-in-time runner made per job once the line grants it a slot (needs the node's
  `gh` admin of the repository).
- `once`: `run.sh --once` started once the line grants it a slot (for a repository whose admin
  the owner is not; warned by GitHub as going away).

Built so far: the waiting rows only (watch only). A runner in `jit` or `once` still listens as
in `listen`; its queued jobs show in `mulebox queue` as waiting in GitHub's queue. An older
worker ignores the key, so a rolled-back worker keeps the runner listening.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mulebox.runners import layout
from mulebox.runners.names import RunnerUsageError
from mulebox.worker.paths import NodePaths

LISTEN, JIT, ONCE = "listen", "jit", "once"
MODES = (LISTEN, JIT, ONCE)
KEY = "mode"


def of(meta: dict[str, Any]) -> str:
    mode = meta.get(KEY)
    return mode if mode in MODES else LISTEN


def set_mode(paths: NodePaths, name: str, mode: str) -> Path:
    """Set runner `name`'s mode; the folder. Isolated runners have their own (M23.6)."""
    if mode not in MODES:
        raise RunnerUsageError(f"mode must be one of {', '.join(MODES)}, got {mode!r}")
    folder = layout.runner_dir(paths, name)
    meta = layout.read_meta(folder)
    if not folder.is_dir() or not meta:
        raise RunnerUsageError(f"no runner {name} on this machine; see `mulebox runner list`")
    if meta.get("isolated"):
        raise RunnerUsageError(f"runner {name} is isolated: it already makes a one-job runner "
                               "per run, and keeps its own way")
    layout.write_meta(paths, folder, {**meta, KEY: mode})
    return folder
