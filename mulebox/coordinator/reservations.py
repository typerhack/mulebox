"""Slot reservations for GitHub Actions runners (docs/interfaces-m3.md, Reservations).

A reservation is a job row with `kind = 'runner'`, pinned to one worker, with no snapshot.
It is created `queued`, granted (`queued -> starting -> running` in one transaction) when
it is first in line among the queued rows its worker could run and both a cluster slot and
a worker slot are free, and ended by `release`. Its owner may move it in line like any
waiting job, and pause or boost it once it runs (job_control.py). Every function here runs
inside the caller's write
transaction; the time comes in as `now`.
"""

import re
import sqlite3
from collections.abc import Callable
from typing import Any

from mulebox.common import run_keys, systems
from mulebox.common.config_reader import NAME_RE
from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState, Outcome
from mulebox.coordinator import (boosts, gate_job, groups, holds, light_place, line, off, project_pause, queue, quick_place,
                                 retire_cleanup, sizes, upgrades,
                                 workers)
from mulebox.coordinator import ahead as downloads
from mulebox.coordinator import store as st
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.leases import WORKER_LEASE_S
from mulebox.coordinator.queue import RUNNER_KIND

GITHUB_CLIENT = "github"
RELEASE_OUTCOMES = frozenset(
    {Outcome.PASSED, Outcome.FAILED, Outcome.CANCELLED, Outcome.INTERRUPTED}
)
_REPOSITORY_RE = re.compile(rf"({NAME_RE.pattern})/({NAME_RE.pattern})")


def project_name(repository: str) -> str:
    """`owner/repo` -> `owner__repo`, so it passes the project name rule."""
    if not isinstance(repository, str) or not _REPOSITORY_RE.fullmatch(repository):
        raise BadRequest(f"field 'repository' must look like owner/repo, got {repository!r}")
    return repository.replace("/", "__")


def default_key(repository: str, run_id: str, run_attempt: str, job: str, runner: str) -> str:
    """One key per GitHub job attempt on one runner, so a retried hook finds its row."""
    return run_keys.job_key(repository, run_id, run_attempt, job, runner)


def create(conn: sqlite3.Connection, fields: dict[str, Any], now: float) -> dict[str, Any]:
    """Insert a queued reservation, or return the one with the same idempotency key.

    `fields`: pinned_worker, project, job, runner, idempotency_key, + branch, run_url, workflow.
    """
    found = st.find_by_key(conn, fields["idempotency_key"])
    if found is not None:
        if found["kind"] != RUNNER_KIND:
            raise BadRequest("idempotency_key belongs to an agent job, not a reservation")
        return found
    return st.insert_job(conn, {
        **fields, "job_id": new_id("job"), "kind": RUNNER_KIND, "client": GITHUB_CLIENT,
        "argv": [], "fingerprint": "", "base_commit": "", "timeout_min": 0,
        "state": JobState.QUEUED, "created_at": now, "queued_at": now,
    })


def require(conn: sqlite3.Connection, job_id: str) -> dict[str, Any]:
    job = st.require_job(conn, job_id)
    if job["kind"] != RUNNER_KIND:
        raise BadRequest(f"job {job_id} is not a runner reservation")
    return job


def ahead(conn: sqlite3.Connection, job: dict[str, Any], now: float,
          order: line.Line | None = None) -> int:
    """Queued rows ahead of `job` in line (line.py: moves and order rules) that its worker could
    run: agent jobs whose needs the worker meets and that are not paused, nor of a paused or
    held project, and reservations pinned to it. A job that may not start keeps its place
    without holding a GitHub run back, and so does one too big for this node ever, and an agent
    job whose branch folder runs a job now (the claim passes it over too, queue.py), so a job
    waiting only for its own branch never keeps a free slot from the runs behind it."""
    worker = job["pinned_worker"]
    known = workers.get(conn, worker)
    have = set(known["capabilities"] if known else systems.inferred(()))  # unseen: as an old node
    on_hold = holds.held(conn, now) | set(project_pause.paused(conn, now))
    order = order or line.read(conn, now)
    budget = sizes.budget_of(known or {})  # a job too big for this node ever is another's
    busy = groups.folders(queue.active_jobs(conn))
    getting = downloads.read(conn)  # a job still downloading is passed over too (ahead.py)
    return sum(1 for row in order.rows
               if order.before(row, job) and line.runnable_on(row, worker, have, on_hold)
               and groups.held_by(row, busy) is None
               and not downloads.passed_over(getting, worker, row, now)
               and (budget is None or budget.holds(row.get("size") or None)))


def worker_slots(conn: sqlite3.Connection, worker: str, cluster_slots: int) -> int:
    """The worker's total slots as last reported by its claims; `cluster_slots` until the
    worker has claimed once (one node: both are the node's `slots`)."""
    known = workers.get(conn, worker)
    if known is None or known["slots"] is None:
        return cluster_slots
    return known["slots"]


def try_grant(conn: sqlite3.Connection, job: dict[str, Any], now: float,
              cluster_slots: int, order: line.Line | None = None) -> dict[str, Any]:
    """Grant a queued reservation if it is first in line and slots are free.

    Nothing is granted on a paused machine, CI's question job included (M16.24).
    Returns the job, `running` when granted, unchanged otherwise. `order`: the line as the
    caller read it in this transaction.
    """
    order = order or line.read(conn, now)
    if job["state"] != JobState.QUEUED:
        return job
    worker = job["pinned_worker"]
    if off.leaving(conn, job, now):  # nothing else starts there, so the line does not count
        room = queue.active_on(conn, worker) < worker_slots(conn, worker, cluster_slots) \
            and sizes.room_for(conn, worker, job.get("size") or None) \
            and job["project"] not in project_pause.paused(conn, now)
        return _start(conn, job, now) if room else job
    if off.stopped(conn, now):
        return job
    if workers.is_draining(conn, worker):
        return job
    if gate_job.may_pass(conn, job):  # CI's question job: seconds, past the line (M34.4)
        return _beside(conn, job, now, lambda started: quick_place.take(conn, started))
    if upgrades.blocks(conn, worker, job, order) or job["project"] in project_pause.paused(conn, now):
        return job
    if job["project"] in retire_cleanup.busy(conn, worker, now):
        return job  # a retired project's cleanup runs there (retire_cleanup.py)
    known = workers.get(conn, worker)
    here = quick_place.spot(conn, worker,
                            set(known["capabilities"] if known else systems.inferred(())),
                            holds.held(conn, now) | set(project_pause.paused(conn, now)),
                            dev=bool(known and workers.is_dev(known))
                            or workers.dev_asked(conn, worker))
    beside_ok = not (queue.held_slots(conn, worker) or queue.boosted_on(conn, worker))
    if beside_ok and (verdict := light_place.for_grant(conn, job, order, here)):
        return _beside(conn, job, now, lambda started: light_place.take(conn, started, verdict))
    slots, used = worker_slots(conn, worker, cluster_slots), queue.active_on(conn, worker)
    if used > slots and light_place.left_on(conn, worker):
        return job  # one over its slots since a light job turned heavy: no place either
    if used >= slots:
        # Only the quick place, beside the full slots: never on a node with a hold or beside a
        # boosted job (quick_place.py).
        if not beside_ok or not quick_place.for_grant(conn, job, order, here):
            return job
        return _beside(conn, job, now, lambda started: quick_place.take(conn, started))
    if queue.active_count(conn) >= workers.cluster_limit(conn, now, cluster_slots):
        return job
    if boosts.blocks(conn, worker, job):  # the owner gave the node to boosted jobs (boosts.py)
        return job
    if ahead(conn, job, now, order) > 0:
        return job
    if not sizes.room_for(conn, worker, job.get("size") or None):
        return job  # sized jobs hold the node's cores or memory (sizes.py)
    quick_place.passing(conn, order, job, here)
    return _start(conn, job, now)


def _beside(conn: sqlite3.Connection, job: dict[str, Any], now: float,
            take: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """The run starts beside the slots, in the place `take` records."""
    job = _start(conn, job, now)
    take(job)
    return job


def _start(conn: sqlite3.Connection, job: dict[str, Any], now: float) -> dict[str, Any]:
    job = st.transition(conn, job, JobState.STARTING, worker=job["pinned_worker"], started_at=now,
                        worker_lease_until=now + WORKER_LEASE_S)
    return st.transition(conn, job, JobState.RUNNING)


MAX_ENDED_AGO_S = 900.0  # a hook's repair is cut at 5 minutes (worker/reclaim.py)


def release(conn: sqlite3.Connection, job: dict[str, Any], outcome: Outcome,
            now: float, ci_result: dict[str, str] | None = None,
            ended_s_ago: Any = None) -> dict[str, Any]:
    """End a reservation with `outcome`; a finished one is returned unchanged. `ci_result` is
    the GitHub job's own result when the hook could read it; empty means not known.
    `ended_s_ago`: how long before this release the GitHub job ended, as the hook measured it
    (its repair of the workspace came after, runners/workspace_repair.py); its end is then the
    reservation's, never before it began. Anything else than a number from 0 to
    MAX_ENDED_AGO_S is ignored. The late log's grace (takes_late_log) counts from this release,
    not from the earlier end, so a long repair never eats it."""
    released = now
    if isinstance(ended_s_ago, (int, float)) and not isinstance(ended_s_ago, bool) \
            and 0 < ended_s_ago <= MAX_ENDED_AGO_S:
        began = job["started_at"] if job["started_at"] is not None else job["created_at"]
        now = max(began, now - float(ended_s_ago))
    if outcome not in RELEASE_OUTCOMES:
        allowed = ", ".join(sorted(o.value for o in RELEASE_OUTCOMES))
        raise BadRequest(f"field 'outcome' must be one of {allowed}")
    if job["state"] == JobState.FINISHED:
        return job
    started = job["started_at"]
    duration = round(max(0.0, now - started), 3) if started is not None else None
    job = st.finish(conn, job, outcome, now, duration_s=duration, ci_result=ci_result or {})
    # A finished job holds no lease; a released one keeps here until when its late log is taken.
    st.update_job(conn, job["job_id"], worker_lease_until=released + LATE_LOG_S)
    return st.require_job(conn, job["job_id"])


LATE_LOG_S = 60.0  # a released slot still takes its runner log's last lines this long


def takes_late_log(job: dict[str, Any], now: float) -> bool:
    """True for a reservation released less than LATE_LOG_S ago: the runner's last step is
    read after its completed hook released the slot (runners/live_log.py). From the release
    itself (`worker_lease_until`, set by `release`), else, for one released before it was kept,
    or ended otherwise, from its end."""
    if job.get("kind") != RUNNER_KIND or job["state"] != JobState.FINISHED:
        return False
    until = job.get("worker_lease_until")
    if isinstance(until, (int, float)):
        return now < until
    finished = job.get("finished_at")
    return isinstance(finished, (int, float)) and now - finished < LATE_LOG_S


def unfinished(conn: sqlite3.Connection, worker: str) -> list[dict[str, Any]]:
    """Reservations pinned to `worker` that are not finished, oldest first. Rows waiting for a
    `jit` runner's run are not yet a runner's to watch (gh_rows.py): the worker's report keeps
    them."""
    return st.select_jobs(conn, "kind = ? AND pinned_worker = ? AND state != ? AND "
                          "COALESCE(idempotency_key, '') NOT LIKE 'ghq-%'",
                          (RUNNER_KIND, worker, JobState.FINISHED.value), "queued_at, seq")


def check_name(value: Any, field: str) -> str:
    """A worker or runner name: it becomes part of folder names, so it is strict."""
    if not isinstance(value, str) or not NAME_RE.fullmatch(value):
        raise BadRequest(f"field '{field}' must be a simple name, got {value!r}")
    return value
