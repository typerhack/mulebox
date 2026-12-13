"""Results an agent need not run again, and results it has not heard yet.

A job is the same job when the project, the job's name, the exact files (`fingerprint`, which
covers uncommitted changes) and what it runs with (argv, setup, install, toolchain, env and the
test policy) are the same.
Asked with `reuse`, `submit` answers with the same job already running or queued, or with its
result from the last `REUSE_S`, instead of running it twice. `--again` is the way to a fresh run.
Only a job that really ran counts: not a cancelled, stopped or interrupted one, and not one
that never started. A failure counts only from the mulebox running now: after an upgrade it may
have been a fault in mulebox that is gone, while a pass stays a pass. A job with no recorded
version counts as older.

Only a full run is given back (M34.1, design.md, A pass that can be trusted): not a pass let
through with `--fewer-tests`, nor a `--from-stage` rerun, which skipped stages, nor a related
run (`scope`, common/related_jobs.py), which ran only the tests a change touches. And the latest
finished run decides: a pass is never given back past a later failure of the same files, even
one from an older mulebox, which runs again instead.

A finished job nobody received the result of is told at the project's next command, so an agent
that went away learns the outcome and need not retest. `told_at` says that was done.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import JobState, Outcome
from mulebox.coordinator import store as st
from mulebox.version import get_version

REUSE_S = 86400.0
MAX_TOLD = 10
_SAME = ("argv", "setup", "install", "toolchain", "env")
_OPEN = (JobState.QUEUED, JobState.STARTING, JobState.RUNNING)


def _ran(job: dict[str, Any]) -> bool:
    return job["outcome"] == Outcome.PASSED or (job["outcome"] == Outcome.FAILED
                                                and job["exit_code"] is not None
                                                and job["worker_version"] == get_version())


def earlier(conn: sqlite3.Connection, fields: dict[str, Any], now: float
            ) -> dict[str, Any] | None:
    """The same job, running or finished: an open one first, else the latest that ran."""
    rows = st.select_jobs(conn, "project = ? AND job = ? AND fingerprint = ? AND kind = 'job'",
                          (fields["project"], fields["job"], fields["fingerprint"]),
                          order="seq DESC")
    same = [job for job in rows
            if not job["cancel_requested"] and not job.get("reuses") and _full(job)
            and all(job[key] == fields[key] for key in _SAME) and mode_of(job) == mode_of(fields)
            and _where(job, fields.get("pinned_worker"))]
    return (next((job for job in same if job["state"] in _OPEN), None)
            or _latest(sorted((job for job in same if job["state"] == JobState.FINISHED
                               and job["finished_at"] > now - REUSE_S),
                              key=lambda job: job["finished_at"], reverse=True)))


def mode_of(job: dict[str, Any]) -> Any:
    """The test policy a run was held to (`tests:` in .mulebox.yml, coordinator/test_proof.py);
    none said is `auto`, as test_proof.settings reads it."""
    return (job.get("tests") or {}).get("mode") or "auto"


def _full(job: dict[str, Any]) -> bool:
    """A run of every stage that held to its tests: no `--from-stage`, no `--fewer-tests`."""
    return (not job.get("from_stage") and not (job.get("tests") or {}).get("fewer")
            and not job.get("scope"))


def _latest(finished: Any) -> dict[str, Any] | None:
    """The latest run to finish with a verdict, if it may be given back; a failure that finished
    later hides a pass, whichever was sent first."""
    for job in finished:
        if job["outcome"] == Outcome.PASSED:
            return job
        if job["outcome"] == Outcome.FAILED and job["exit_code"] is not None:
            return job if _ran(job) else None
    return None


def _where(job: dict[str, Any], on: str | None) -> bool:
    """With `--on`, only a run on that node counts: the point is to see it pass there."""
    return on is None or on in (job["worker"], job["pinned_worker"])


def untold(conn: sqlite3.Connection, project: str) -> list[dict[str, Any]]:
    return st.select_jobs(conn, "project = ? AND state = ? AND kind = 'job' AND told_at IS NULL",
                          (project, JobState.FINISHED.value), order="seq DESC", limit=MAX_TOLD)


def told(conn: sqlite3.Connection, jobs: list[dict[str, Any]], now: float) -> None:
    for job in jobs:
        st.update_job(conn, job["job_id"], told_at=now)


def not_told(conn: sqlite3.Connection, job: dict[str, Any]) -> None:
    st.update_job(conn, job["job_id"], told_at=None)
