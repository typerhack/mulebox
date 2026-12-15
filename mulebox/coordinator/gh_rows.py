"""Rows in the line for GitHub jobs a `jit` runner takes only once it has room (M16.12 step 2;
design.md, The `--once` build, Step 2).

A worker's `gh_queue` names, for each queued GitHub job, the runner in `jit` mode it fits
(`runner`). Each such job gets a queued reservation row pinned to the first node that reports
it, standing in line where GitHub put it (`queued_at` its `created_at`), with the key
`ghq-<repo>-<GitHub job id>`. The coordinator grants these rows as it grants any row
(reservations.try_grant: every rule of the line holds) and names the granted ones in its reply;
the worker then makes a just-in-time runner for the slot (runners/jit_host.py).

A grant is a slot for the repository, not for one GitHub job: GitHub may hand the new runner
another queued job of the repository. Its hook binds that run to the granted row (`bind`), which
takes the run's names and the usual key, so the job it was made for gets a new row if it still
waits. A row never bound leaves without a trace (`drop`): the job left GitHub's queue, or its
runner got no job; it ran nothing, so it is no history.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState
from mulebox.coordinator import leases, sizes
from mulebox.coordinator import reservations as rs
from mulebox.coordinator import store as st
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.line import RUNNER_KIND

PREFIX = "ghq-"
_OWN_TABLES = ("job_marks", "run_limits", "ci_steps")  # steer_log is an audit: kept


def key(repo: str, gh_job_id: int) -> str:
    return f"{PREFIX}{repo}-{gh_job_id}"


def is_unbound(job: dict[str, Any]) -> bool:
    return job.get("kind") == RUNNER_KIND and str(job.get("idempotency_key") or "").startswith(PREFIX)


def _queued_at(created_at: str, now: float) -> float:
    try:
        return min(now, datetime.fromisoformat(created_at.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return now


def _rows(conn: sqlite3.Connection, worker: str | None = None) -> list[dict[str, Any]]:
    """Unfinished rows waiting for a `jit` run: of `worker`, or of every node."""
    mine, params = ("AND pinned_worker = ? ", (worker,)) if worker else ("", ())
    return st.select_jobs(conn, f"kind = ? AND state != ? {mine}AND idempotency_key LIKE ?",
                          (RUNNER_KIND, JobState.FINISHED.value, *params, PREFIX + "%"),
                          "queued_at, seq")


def _runner_busy(conn: sqlite3.Connection, worker: str, runner: str) -> bool:
    """A slot of `runner` is granted, or its run runs (a `jit` run takes its own runner's name,
    so only a slot not yet bound counts there)."""
    return bool(st.select_jobs(conn, "kind = ? AND pinned_worker = ? AND runner = ? AND state "
                                     "IN (?, ?)", (RUNNER_KIND, worker, runner,
                                                   JobState.STARTING.value, JobState.RUNNING.value),
                               limit=1))


def _gh_job_id(row: dict[str, Any]) -> int:
    return int(row["idempotency_key"].rsplit("-", 1)[1])


def sync(conn: sqlite3.Connection, worker: str, jobs: list[dict[str, Any]],
         waiting: dict[int, list[str]], held: set[str] | None, now: float,
         cluster_slots: int) -> list[dict[str, Any]]:
    """Make rows for this worker's `jit` jobs, drop those no node reports any more, keep the
    leases of the granted rows it still holds, grant what the line allows; the granted rows,
    for the reply. `waiting`: {GitHub job id: the nodes that report it}. `held`: the slots this
    worker has a runner for (None: every granted slot, an older worker's report)."""
    for row in _rows(conn):  # any node's: one that went away reports nothing
        if row["state"] == JobState.QUEUED and _gh_job_id(row) not in waiting:
            drop(conn, row)
    for job in jobs:
        runner = job.get("runner")
        if not runner:
            continue
        found = st.find_by_key(conn, key(job["repo"], job["gh_job_id"]))
        if found is not None and found["state"] == JobState.FINISHED:
            drop(conn, found)  # ended by an older coordinator's lease or restart: ran nothing
            found = None
        if found is None:
            _make(conn, worker, job, rs.check_name(runner, "runner"), now)
        elif found["state"] == JobState.QUEUED and \
                found["pinned_worker"] not in waiting.get(job["gh_job_id"], []):
            st.update_job(conn, found["job_id"], pinned_worker=worker,  # its node went away
                          runner=rs.check_name(runner, "runner"), size=sizes.asked(job))
    named = {job["gh_job_id"] for job in jobs if job.get("runner")}
    granted = []
    for row in _rows(conn, worker):
        if row["state"] == JobState.QUEUED:
            if _gh_job_id(row) not in named:
                continue  # its runner names no job now (resting after a failure, or listening)
            if _runner_busy(conn, worker, row["runner"]):
                continue  # one slot per runner at a time: a `--once` round takes one job
            row = rs.try_grant(conn, row, now, cluster_slots)
            if row["state"] != JobState.RUNNING:
                continue
        elif held is not None and row["job_id"] not in held:
            continue  # granted before and not taken up: its lease (120 s) ends it
        else:
            st.update_job(conn, row["job_id"], worker_lease_until=now + leases.WORKER_LEASE_S)
        granted.append({"job_id": row["job_id"], "runner": row["runner"],
                        "repo": row["project"].replace("__", "/", 1),
                        "size": row.get("size") or None})
    return granted


def _make(conn: sqlite3.Connection, worker: str, job: dict[str, Any], runner: str,
          now: float) -> None:
    repo = job["repo"]
    st.insert_job(conn, {
        "job_id": new_id("job"), "kind": RUNNER_KIND, "client": rs.GITHUB_CLIENT,
        "argv": [], "fingerprint": "", "base_commit": "", "timeout_min": 0,
        "state": JobState.QUEUED, "created_at": now,
        "queued_at": _queued_at(job.get("created_at") or "", now),
        "pinned_worker": worker, "project": rs.project_name(repo),
        "job": job.get("name") or "job", "runner": runner,
        "branch": job.get("branch") or None, "workflow": job.get("workflow") or None,
        "run_url": (f"https://github.com/{repo}/actions/runs/{job['run_id']}"
                    if job.get("run_id") else None),
        "size": sizes.asked(job), "idempotency_key": key(repo, job["gh_job_id"]),
    })


def bind(conn: sqlite3.Connection, grant: str, fields: dict[str, Any]) -> dict[str, Any]:
    """The granted row `grant` takes the hook's run (`fields` as reservations.create's)."""
    found_rows = st.select_jobs(conn, "job_id = ?", (grant,), "seq")
    row = found_rows[0] if found_rows else None
    if row is None or row["kind"] != RUNNER_KIND:
        raise BadRequest(f"grant {grant} is not a slot waiting for its run")
    if (row["pinned_worker"], row["project"]) != (fields["pinned_worker"], fields["project"]):
        raise BadRequest(f"grant {grant} is another node's or repository's")
    if row["idempotency_key"] == fields["idempotency_key"]:
        return row  # a retried hook whose first answer was lost: already bound
    if not is_unbound(row) or row["state"] != JobState.RUNNING:
        raise BadRequest(f"grant {grant} is not a slot waiting for its run")
    found = st.find_by_key(conn, fields["idempotency_key"])
    if found is not None:
        raise BadRequest(f"this run already has its reservation {found['job_id']}")
    st.update_job(conn, grant, **{k: v for k, v in fields.items() if k not in (
        "pinned_worker", "project", "size") and v is not None})
    return st.require_job(conn, grant)


def drop(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    """Remove a row that never ran a job, and what was kept beside it."""
    if not is_unbound(row):
        raise BadRequest(f"job {row['job_id']} ran a job and stays in the history")
    for table in _OWN_TABLES:
        try:
            conn.execute(f"DELETE FROM {table} WHERE job_id = ?", (row["job_id"],))
        except sqlite3.OperationalError:
            pass  # a table this store does not have, or keeps no job id
    conn.execute("DELETE FROM jobs WHERE job_id = ?", (row["job_id"],))
