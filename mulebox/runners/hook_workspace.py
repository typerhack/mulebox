"""The job hooks' part in giving a runner's workspace back (M16.10), never failing a hook.

`repair` runs workspace_repair.repair and says what goes wrong instead of raising, but for a
helper giving files back that may still be changing them (its name is recorded before it starts,
worker/reclaim.py): that is said loudly and answered False, and the started hook then fails the
job rather than let the checkout run beside it. `mark` records a run's start or end
(run_window.py), a failure only logged.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.runners import workspace_repair
from mulebox.worker import reclaim
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.hooks")
HELPER_FIX = ("check the node's Docker (`docker ps --filter label=mulebox.runner`) and rerun; "
              "docs/troubleshooting.md, checkout fails with EACCES")


def repair(paths: NodePaths, runner: str, worker: str, say: Callable[[str], None],
           docker: Docker | None, budget_s: float | None = None) -> bool:
    """The runner's workspace given back to its user; a failure is said, never raised. False
    when a helper giving files back may still be changing them (said loudly here)."""
    try:
        workspace_repair.repair(paths, runner, worker, say, docker=docker, budget_s=budget_s)
    except reclaim.HelperStayed as exc:
        say(f"WARNING: {exc}: it may still be changing the owner of files in this runner's "
            "workspace. The next hook waits for it again")
        return False
    except (MuleboxError, OSError) as exc:
        LOG.warning("cannot check the workspace of runner %s: %s", runner, exc)
    return True


def mark(record: Callable[..., object], paths: NodePaths, runner: str, *args: object) -> None:
    """run_window.close_open, begin or end, never failing the hook."""
    try:
        record(paths, runner, time.time(), *args)
    except (MuleboxError, OSError) as exc:
        LOG.warning("cannot record the run of runner %s: %s", runner, exc)
