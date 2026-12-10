"""The jobs of a GitHub Actions workflow file, as far as GitHub's time limit goes (M16.12).

GitHub's job-level `timeout-minutes` counts from when a runner takes the job, so on a mulebox
runner the wait for a build slot in the job-started hook counts against it (design.md, A run's
clock starts when there is room). A step's own `timeout-minutes` starts when the step runs, so it
does not. Read with a SafeLoader that also refuses aliases (their expansion is unbounded), so
nothing in the file runs; a file that is not a workflow, or uses aliases, gives no jobs.

- `parse(text)`: each job's key, `runs-on` labels, its job-level limit as written and how many of
  its steps have one of their own.
- `limit_min(job)`: the minutes GitHub gives it: its own number, GITHUB_DEFAULT_MIN when unset,
  None when it is an expression (`${{ ... }}`), which only GitHub can work out, or the job calls
  a reusable workflow.
- `on_mulebox(job)`: its `runs-on` names a label every mulebox runner answers to: GitHub's
  `self-hosted`, or `mulebox`, the label `mulebox runner add` gives by default. A runner given
  other labels of the owner's own is not known from the project's files.
- `tight(job)`: on a mulebox runner with a job-level limit under GitHub's default.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import yaml

GITHUB_DEFAULT_MIN = 360  # GitHub's job-level `timeout-minutes` when a workflow sets none
RUNNER_LABELS = frozenset({"self-hosted", "mulebox"})


class _NoAliases(yaml.SafeLoader):
    """SafeLoader that refuses aliases (`*name`), whose expansion a small file can make huge."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.YAMLError("aliases are not read")
        return super().compose_node(parent, index)


@dataclass(frozen=True)
class WorkflowJob:
    key: str
    labels: tuple[str, ...]
    timeout: Any = None  # the job-level `timeout-minutes` as written; None when unset
    step_limits: int = 0  # steps with a `timeout-minutes` of their own
    calls: bool = False  # `uses:` a reusable workflow, whose own jobs have their own limits


def _labels(runs_on: Any) -> tuple[str, ...]:
    if isinstance(runs_on, dict):
        runs_on = runs_on.get("labels")
    if isinstance(runs_on, str):
        runs_on = [runs_on]
    if not isinstance(runs_on, list):
        return ()
    return tuple(label for label in runs_on if isinstance(label, str))


def _job(key: str, spec: dict[str, Any]) -> WorkflowJob:
    steps = spec.get("steps")
    limits = sum(1 for step in steps if isinstance(step, dict) and "timeout-minutes" in step) \
        if isinstance(steps, list) else 0
    return WorkflowJob(key, _labels(spec.get("runs-on")), spec.get("timeout-minutes"), limits,
                       "uses" in spec)


def parse(text: str) -> dict[str, WorkflowJob]:
    """The workflow's jobs by key; {} for text that is not a workflow, or that PyYAML cannot read
    in any way (deep nesting raises RecursionError, not a YAMLError)."""
    try:
        data = yaml.load(text, Loader=_NoAliases)  # noqa: S506 - a SafeLoader
    except Exception:  # noqa: BLE001 - advice only: an unreadable file says nothing
        return {}
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, dict):
        return {}
    return {str(key): _job(str(key), spec) for key, spec in jobs.items() if isinstance(spec, dict)}


def _number(value: Any) -> float | None:
    """A finite positive number of minutes (YAML's `.inf` and `.nan` are floats too, and an
    integer too large for a float overflows)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) and value > 0 else None
    except OverflowError:
        return None


def limit_min(job: WorkflowJob) -> float | None:
    """GitHub's limit on the job in minutes; None when only GitHub can tell (an expression, or a
    reusable workflow's job)."""
    if job.calls:
        return None
    if job.timeout is None:
        return GITHUB_DEFAULT_MIN
    return _number(job.timeout)


def on_mulebox(job: WorkflowJob) -> bool:
    return any(label.lower() in RUNNER_LABELS for label in job.labels)


def tight(job: WorkflowJob) -> bool:
    found = _number(job.timeout)
    return on_mulebox(job) and found is not None and found < GITHUB_DEFAULT_MIN
