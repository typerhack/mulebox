"""The files of a host runner's just-in-time runner (M16.12 step 2, runners/jit_host.py), apart so
the hook reads its grant without the rest.

A just-in-time runner lives in a folder of its own beside the runner it was made for
(`<runner>-<8 letters>`), marked by INFO, which names its grant (the row the coordinator gave
the slot to), its repository, the runner it came from and its id on GitHub. `mulebox runner
list` and everything that walks the runners skip a folder with INFO (layout.runner_folders).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

INFO = ".mulebox-jit.json"
ONCE = ".mulebox-once.json"  # in a runner's own folder: its `--once` round's grant (once_host.py)
CONFIG = ".mulebox-jit-config"  # the runner's credentials, read and removed by its run.sh
DONE = ".mulebox-jit-done"  # its run.sh after the runner ended (or found no config)
META = ".mulebox-runner.json"  # layout.META_FILE
REAL_RUN = "run-runner.sh"  # GitHub's run.sh; run.sh is mulebox's wrapper (WRAPPER)

WRAPPER = f"""#!/bin/sh
# mulebox: one just-in-time runner (M16.12). Passes the runner its configuration once; when the
# runner has ended, or there is none (a restart, a reboot), it says so and waits for the worker to
# stop the unit, so a service that restarts by itself never starts the runner again. Said at
# once, as a unit in a slot is not restarted (runners/sliced_services.py).
cd "$(dirname "$0")" || exit 1
if [ -f {CONFIG} ]; then
  cfg=$(cat {CONFIG})
  rm -f {CONFIG}
  ./{REAL_RUN} --jitconfig "$cfg"
fi
touch {DONE}
exec sleep 86400
"""


def info(folder: Path) -> dict[str, Any] | None:
    """The folder's INFO, or None when it is not a just-in-time runner's."""
    return read(folder / INFO)


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")[:256]
    except OSError:
        return None


def read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def grant_of(folder: Path) -> str | None:
    """The job id of the slot this runner's run binds to, for its hook's `reserve`: a
    just-in-time runner's, or a `--once` round's. Only for a runner in `jit` or `once` mode, so
    a file left behind never binds a run of a runner that listens again."""
    mode = (read(folder / META) or {}).get("mode")
    if mode not in ("jit", "once"):
        return None
    data = info(folder) or read(folder / ONCE)
    grant = data.get("grant") if data else None
    return grant if isinstance(grant, str) and grant else None
