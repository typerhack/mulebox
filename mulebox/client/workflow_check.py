"""A workflow job whose own time limit a wait for a slot can use up (M16.12).

A job on a mulebox runner waits for its build slot after the runner took it, so GitHub's
job-level `timeout-minutes` counts the wait (common/gh_clock.py). `mulebox doctor` and `mulebox
init` read the project's `.github/workflows/` (yaml.safe_load only, nothing runs) and warn for a
job whose `runs-on` names a label mulebox runners answer to and whose job-level limit is under
GitHub's 360-minute default, with the fix: limits on the steps. Always a warning, never a
failure: the run may never wait, and the workflow is the user's to change.
"""

from __future__ import annotations

from pathlib import Path

from mulebox.client.doctor import WARN, Finding
from mulebox.client.init_ci import workflow_files
from mulebox.common import gh_clock, workflow_jobs

TOPIC = "workflow"


def warnings(root: Path) -> list[str]:
    """One sentence per job with a tight job-level limit on mulebox runners."""
    found = []
    for path, text in workflow_files(root):
        for job in workflow_jobs.parse(text).values():
            if workflow_jobs.tight(job):
                line = gh_clock.warning(path, job.key, job.labels, float(job.timeout))
                if job.step_limits:
                    line += (f" ({job.step_limits} of its steps have a limit already, so the "
                             "job's may only need to go)")
                found.append(line)
    return found


def findings(root: Path) -> list[Finding]:
    return [Finding(WARN, TOPIC, text) for text in warnings(root)]
