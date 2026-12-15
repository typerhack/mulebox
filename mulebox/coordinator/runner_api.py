"""Requests about runner reservations: reserve, acquire, release, runner_jobs.

Wire bodies: docs/interfaces-m3.md (Wire messages). The logic lives in reservations.py;
this module validates request bodies and builds the replies.
"""

from typing import Any

from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.coordinator import gh_rows, line, line_rules, run_limits, sizes
from mulebox.coordinator import reservations as rs
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.views import reservation_dict, status_body

MAX_GITHUB_MIN = 5 * 24 * 60  # GitHub's longest job on a self-hosted runner


def _ident(body: dict[str, Any], name: str) -> str:
    """A GitHub run number: a non-empty string or a non-negative integer, as a string."""
    value = body.get(name)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return str(value)
    return v.text(body, name)


def _workflow(body: dict[str, Any]) -> str | None:
    """The run's workflow name (GITHUB_WORKFLOW) for the order rules, cut to what they keep."""
    found = v.text(body, "workflow", None)
    return found.strip()[:line_rules.MAX_PATTERN] or None if found else None


def _github_timeout(body: dict[str, Any]) -> int | None:
    """The run's own `timeout-minutes` as its hook read it (M16.12); one that does not fit is
    left unknown, as it only shapes what is said, never whether the run gets a slot."""
    value = body.get(run_limits.KEY)
    ok = isinstance(value, int) and not isinstance(value, bool) and 0 < value <= MAX_GITHUB_MIN
    return value if ok else None


def reserve(req: Request) -> Message:
    body = req.body
    repository = v.text(body, "repository")
    worker = rs.check_name(body.get("worker"), "worker")
    runner = rs.check_name(body.get("runner"), "runner")
    job = v.text(body, "job")
    run_id, run_attempt = _ident(body, "run_id"), _ident(body, "run_attempt")
    fields = {
        "pinned_worker": worker,
        "project": rs.project_name(repository),
        "job": job,
        "runner": runner,
        "branch": v.text(body, "branch", None),
        "run_url": v.text(body, "run_url", None),
        "workflow": _workflow(body),
        "size": sizes.asked(body),  # runner_size.py; {} one slot's share
        "idempotency_key": v.text(
            body, "idempotency_key", rs.default_key(repository, run_id, run_attempt, job, runner)
        ),
    }
    grant = body.get("grant")
    with req.store.write() as conn:
        found = (gh_rows.bind(conn, rs.check_name(grant, "grant"), fields) if grant
                 else rs.create(conn, fields, req.now))
        run_limits.save(conn, found["job_id"], _github_timeout(body))
    return req.reply(MessageType.SUBMIT_OK, {"job_id": found["job_id"], "state": found["state"]})


def acquire(req: Request) -> Message:
    with req.store.write() as conn:
        job = rs.require(conn, v.job_id(req.body))
        order = line.read(conn, req.now)
        job = rs.try_grant(conn, job, req.now, req.cluster_slots, order)
        # Not granted: the line is as it was read.
        place = rs.ahead(conn, job, req.now, order) + 1 if job["state"] == JobState.QUEUED else None
        job = run_limits.attach(conn, job)
    return req.reply(MessageType.STATUS_OK, status_body(job, place))


def release(req: Request) -> Message:
    try:
        outcome = Outcome(v.text(req.body, "outcome"))
    except ValueError:
        raise BadRequest("field 'outcome' is not a known outcome") from None
    with req.store.write() as conn:
        job = rs.require(conn, v.job_id(req.body))
        if gh_rows.is_unbound(job) and job["state"] != JobState.FINISHED:
            gh_rows.drop(conn, job)  # a just-in-time runner that got no job (M16.12)
            return req.reply(MessageType.STATUS_OK, {"job_id": job["job_id"], "state": JobState.FINISHED.value, "outcome": outcome.value})
        job = rs.release(conn, job, outcome, req.now,
                         v.ci_result(req.body), req.body.get("ended_s_ago"))
    return req.reply(MessageType.STATUS_OK, status_body(job))


def runner_jobs(req: Request) -> Message:
    worker = rs.check_name(req.body.get("worker"), "worker")
    with req.store.read() as conn:
        rows = rs.unfinished(conn, worker)
    return req.reply(MessageType.QUEUE_OK, {"jobs": [reservation_dict(job) for job in rows]})
