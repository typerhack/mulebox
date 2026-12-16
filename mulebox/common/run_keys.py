"""One GitHub job attempt's reservation key: how the node names a runner's row (M3, M33.14).

The runner's started hook reserves its slot under this key (coordinator/reservations.py), an
isolated runner's place gives its hook the same key of its one-job runner (runners/
place_bridge.py), and a CI job's `mulebox passed` names it so the node knows which row asked
(coordinator/gate_answers.py). One formula, here, for all three.
"""

from __future__ import annotations

from collections.abc import Mapping

_NAMES = ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "RUNNER_NAME")


def job_key(repository: str, run_id: str, run_attempt: str, job: str, runner: str) -> str:
    """One key per GitHub job attempt on one runner, so a retried hook finds its row."""
    return f"gh-{repository}-{run_id}-{run_attempt}-{job}-{runner}"


def of_env(env: Mapping[str, str], runner: str | None = None) -> str | None:
    """The key from GitHub's own values (`runner` in place of RUNNER_NAME when given), or None
    when one of them is missing (not a GitHub job)."""
    values = [env.get(name) or "" for name in _NAMES]
    if runner is not None:
        values[-1] = runner
    return job_key(*values) if all(values) else None
