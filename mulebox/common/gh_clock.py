"""What mulebox says about GitHub's time limit while a GitHub run waits for a slot (M16.12).

A run on a mulebox runner waits for its build slot in the job-started hook (runners/hooks.py),
after the runner took the job, so GitHub's job-level `timeout-minutes` already counts. One wording
for every place that says so: the run's log on GitHub, `mulebox status` and `mulebox queue`,
`mulebox doctor` and `mulebox init` (client/workflow_check.py). docs/troubleshooting.md, A GitHub
run cancelled while it waited for a slot.
"""

from __future__ import annotations

from mulebox.common.units import duration as format_duration
from mulebox.common.workflow_jobs import GITHUB_DEFAULT_MIN

HOOK_WAIT_MIN = 120  # the hook's own longest wait by default (hooks.DEFAULT_TIMEOUT_MIN)
# The node's runners may wait longer (MULEBOX_HOOK_TIMEOUT_MIN), which a dev machine cannot see.
WAIT = (f"the wait for a slot (as long as the runner's MULEBOX_HOOK_TIMEOUT_MIN, {HOOK_WAIT_MIN} "
        "minutes unless the node sets it)")
COUNTS = "GitHub's time limit counts this wait"
FIX = (f"put the limit on the long steps instead (a step's `timeout-minutes` starts when the "
       f"step runs) and leave the job's at GitHub's {GITHUB_DEFAULT_MIN}-minute default, or set "
       f"the job's to cover {WAIT} plus the run")
ASK = "a change to the workflow is the user's: propose it, do not make it unasked"


def note(limit_min: float | None, waited_s: float | None = None) -> str:
    """The line while a run waits: its limit when known, else what GitHub's default is."""
    if not limit_min:
        return (f"{COUNTS}: the job's timeout-minutes ({GITHUB_DEFAULT_MIN} unless its workflow "
                "sets one)")
    used = (f", {format_duration(waited_s)} of it waited so far"
            if waited_s is not None and waited_s >= 0 else "")
    return f"{COUNTS}: timeout-minutes {limit_min:g} for this job{used}"


def hook_line(limit_min: float | None) -> str:
    """Said once in the run's log on GitHub, as the wait begins."""
    return (f"{note(limit_min)}, as it runs from when this runner took the job; limits on "
            "steps do not count the wait")


def warning(where: str, key: str, labels: tuple[str, ...], limit: float) -> str:
    """`mulebox doctor` and `mulebox init` on a workflow job with a tight job-level limit."""
    return (f"{where}: job `{key}` runs on mulebox runners ({', '.join(labels)}) with "
            f"timeout-minutes {limit:g}, and GitHub counts the wait for a build slot in it, so "
            f"a busy node can get the run cancelled. Fix: {FIX}; {ASK}")
