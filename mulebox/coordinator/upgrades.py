"""Upgrades that wait their turn in the queue (M16.5; docs/install.md, Upgrading).

`mulebox setup <machine> --queued` leaves the new version on the machine and goes. There it is
a row of kind `upgrade` in the line, pinned to that machine, and a waiter on the machine
(worker/upgrade_wait.py) asks for its turn every few seconds:

- Nothing in line behind the upgrade starts on its machine (`blocks`): jobs and GitHub slots
  wait, as they do for a job ahead of them. Other machines go on.
- Its turn comes when the machine runs nothing and nothing ahead of it in line could start
  there (`_due`). By default it goes first in line, so that is as soon as the running jobs end;
  `--behind` leaves it behind the jobs already waiting.
- It then holds the machine while the waiter installs, and ends `passed` or `failed` with the
  installer's output as its log. The line goes on after it.

A restart that waits for running jobs (`mulebox service restart --when-idle`, M16.6) is the same
row with `job` "restart" and the services in its argv: it holds the machine the same way, and its
waiter (services/restart_wait.py) restarts them in place of installing. `look` reads a row for the
node that sent it, which may not ask `status` (principal.py).

An upgrade to a signed release, which the node fetches itself (`release`, `renew`), is the same
row too: upgrade_release.py (M27.20).

A waiting upgrade can be cancelled, moved and paused like a job. A waiter that stops asking
(the machine rebooted, the unit was stopped) lets its row go after TURN_LEASE_S, and one that
dies mid-install after INSTALL_LEASE_S, so a lost upgrade never holds a machine for good.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import off_mark, systems
from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.common.status import UPGRADE_STEPS
from mulebox.coordinator import line, line_moves, queue, steps, upgrade_release, workers
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict
from mulebox.coordinator.store import ACTIVE_STATES
from mulebox.coordinator.views import status_body, waiting_for

UPGRADE_KIND = "upgrade"
RESTART_JOB = "restart"  # an upgrade row's `job` when it restarts services in place of installing
SERVICES = ("coordinator", "dashboard", "worker")  # services/base.py SERVICES
TURN_LEASE_S = 90.0  # the waiter asks every few seconds
INSTALL_LEASE_S = 1800.0  # past the installer's own limit
RESTART_LEASE_S = 300.0  # a restart takes seconds; a waiter lost mid-way holds the machine no longer
MAX_LOG = 64 * 1024
_PENDING = (JobState.QUEUED.value, *(s.value for s in ACTIVE_STATES))


def pending(conn: sqlite3.Connection, worker: str) -> list[dict[str, Any]]:
    """Upgrades of `worker` that are waiting or installing, in line order."""
    marks = ", ".join("?" * len(_PENDING))
    return st.select_jobs(conn, f"kind = ? AND pinned_worker = ? AND state IN ({marks})",
                          (UPGRADE_KIND, worker, *_PENDING), queue.QUEUE_ORDER)


def blocks(conn: sqlite3.Connection, worker: str, row: dict[str, Any],
           order: line.Line | None = None, found: list[dict[str, Any]] | None = None) -> bool:
    """Whether an upgrade keeps `row` (a waiting job or GitHub slot) from starting on `worker`:
    one is installing there, or one waits ahead of `row` in line (`order`, line.py). `found`:
    `pending(conn, worker)`, read once by a caller that asks for many rows."""
    found = pending(conn, worker) if found is None else found
    if found and order is None:
        order = line.read(conn)
    for upgrade in found:
        if upgrade["state"] != JobState.QUEUED or order.before(upgrade, row):
            return True
    return False


def ahead_of(conn: sqlite3.Connection, row: dict[str, Any], now: float | None = None,
             order: line.Line | None = None) -> dict[str, Any] | None:
    """A waiting or installing upgrade that comes before `row` in line, if any. `order`: the
    line as the caller already read it in this transaction."""
    marks = ", ".join("?" * len(_PENDING))
    found = st.select_jobs(conn, f"kind = ? AND state IN ({marks})",
                           (UPGRADE_KIND, *_PENDING), queue.QUEUE_ORDER)
    if found and order is None:
        order = line.read(conn, now)
    for upgrade in found:
        if upgrade["state"] != JobState.QUEUED or order.before(upgrade, row):
            return upgrade
    return None


def what(row: dict[str, Any], whole: bool = True) -> str:
    """How messages name an upgrade row: "an upgrade of wrk-a to 1.2.3", "a restart of worker on
    wrk-a"; not `whole`, for the dashboard's pauses: "upgrade to 1.2.3", "restart of worker"."""
    worker = row["pinned_worker"]
    if row["job"] == RESTART_JOB:
        names = ", ".join(row["argv"][1:])
        return f"a restart of {names} on {worker}" if whole else f"restart of {names}"
    return f"an upgrade of {worker} to {row['branch']}" if whole else f"upgrade to {row['branch']}"


def running_on(conn: sqlite3.Connection, worker: str) -> list[dict[str, Any]]:
    """Jobs and GitHub slots running on `worker`, the ones an upgrade or restart waits for."""
    marks = ", ".join("?" * len(ACTIVE_STATES))
    rows = st.select_jobs(conn, f"worker = ? AND kind != ? AND state IN ({marks})",
                          (worker, UPGRADE_KIND, *(s.value for s in ACTIVE_STATES)), "seq")
    return [{"job_id": r["job_id"], "project": r["project"], "job": r["job"]} for r in rows]


def _services(body: dict[str, Any]) -> list[str]:
    names = body.get("restart")
    if (not isinstance(names, list) or not names or len(set(names)) != len(names)
            or any(n not in SERVICES for n in names)):
        raise BadRequest(f"field 'restart' must list services among {', '.join(SERVICES)}")
    return names


def _due(conn: sqlite3.Connection, upgrade: dict[str, Any], now: float) -> bool:
    """The machine runs nothing, and nothing ahead in line could start there first."""
    worker = upgrade["pinned_worker"]
    if queue.active_on(conn, worker, beside=True) > 0:  # a quick place's job too
        return False
    if workers.is_draining(conn, worker):
        return True  # paused: nothing ahead will start there anyway
    known = workers.get(conn, worker)
    have = set(known["capabilities"] if known else systems.inferred(()))  # unseen: as an old node
    for row in line.read(conn, now).rows:
        if row["job_id"] == upgrade["job_id"]:
            return True
        if row["kind"] == queue.JOB_KIND and not row["paused"] and set(row["needs"]) <= have:
            return False
        if row["kind"] in (queue.RUNNER_KIND, queue.HOLD_KIND) and row["pinned_worker"] == worker:
            return False
    return True


def _create(req: Request) -> dict[str, Any]:
    worker = v.text(req.body, "worker")
    if "restart" in req.body:
        names = _services(req.body)
        job, version, argv = RESTART_JOB, "", [RESTART_JOB, *names]
    else:
        version = v.text(req.body, "version")
        job, argv = "upgrade", ["upgrade", version]
    first = req.body.get("first", True) is not False
    with req.store.write() as conn:
        for found in pending(conn, worker):
            raise Conflict(f"{what(found)} is already in line ({found['job_id']}); "
                           f"cancel it first: mulebox cancel {found['job_id']}")
        ahead = line_moves.front(line.read(conn, req.now), {"job_id": ""}) if first else {}
        return st.insert_job(conn, {
            "job_id": new_id("job"), "kind": UPGRADE_KIND, "pinned_worker": worker,
            "project": "mulebox", "job": job, "branch": version,
            "client": v.text(req.body, "client", job), "argv": argv,
            "fingerprint": "", "base_commit": "", "timeout_min": 0, "detached": True,
            "idempotency_key": f"upgrade-{new_id('key')}", **ahead,
            "state": JobState.QUEUED, "created_at": req.now, "queued_at": req.now,
            "client_lease_until": req.now + TURN_LEASE_S,
        })


def _turn(req: Request) -> dict[str, Any]:
    with req.store.write() as conn:
        job = _require(conn, req)
        if job["state"] == JobState.QUEUED and (job["client_lease_until"] or 0) < req.now:
            # Let go already in effect: a late ask never brings a row back (Sol, 2026-12-10).
            job = st.finish(conn, job, Outcome.INTERRUPTED, req.now)
        if job["state"] == JobState.QUEUED:
            # None while a machine that matters is off: this one, or the waiter's own, as it says.
            held = req.body.get("off") is True or off_mark.read() is not None
            if not job["paused"] and not held and _due(conn, job, req.now):
                job = st.transition(conn, job, JobState.STARTING, worker=job["pinned_worker"],
                                    started_at=req.now, worker_lease_until=req.now + (
                                        RESTART_LEASE_S if job["job"] == RESTART_JOB
                                        else INSTALL_LEASE_S))
                job = st.transition(conn, job, JobState.RUNNING)
            else:
                st.update_job(conn, job["job_id"], client_lease_until=req.now + TURN_LEASE_S)
                job = st.require_job(conn, job["job_id"])
        return {**status_body(job, queue.position(conn, job, req.now)),
                "go": job["state"] in ACTIVE_STATES}


def _look(req: Request) -> dict[str, Any]:
    """Where a row stands, read only: its status, why it waits, and what runs on its machine."""
    with req.store.read() as conn:
        job = _require(conn, req)
        position = queue.position(conn, job, req.now)
        return {**status_body(job, position, waiting_for(conn, job, req.now)),
                "running": running_on(conn, job["pinned_worker"])}


def _done(req: Request) -> dict[str, Any]:
    outcome = Outcome.PASSED if req.body.get("passed") is True else Outcome.FAILED
    text = str(req.body.get("log", ""))[-MAX_LOG:]
    with req.store.write() as conn:
        job = _require(conn, req)
        if job["state"] == JobState.FINISHED and job["outcome"] == outcome:
            return status_body(job)  # said again after a reply lost in a restart
        fetch_failed = (job["state"] == JobState.QUEUED and outcome == Outcome.FAILED
                        and upgrade_release.is_release(job))  # before its turn (M27.20)
        if job["state"] not in ACTIVE_STATES and not fetch_failed:
            raise Conflict(f"upgrade {job['job_id']} is {job['state']}, not installing")
        if text:  # before the ending, so a log is never lost to a restart in between; once
            req.staging.append_log(job["job_id"], 0, text.encode())  # (offset 0: said again, kept)
        duration = round(max(0.0, req.now - (job["started_at"] or req.now)), 3)
        job = st.finish(conn, job, outcome, req.now, duration_s=duration,
                        exit_code=0 if outcome == Outcome.PASSED else 1)
    return status_body(job)


def _step(req: Request) -> dict[str, Any]:
    """The steps of an upgrade as they happen (M32.3), from the node's waiter or, for prepare and
    send, the dev machine. Kept in job_steps by step, so a step said again after a restart, as
    the waiter says them all again before `done`, changes nothing."""
    rows = steps.rows_from(req.body)
    if any(row["stage"] not in UPGRADE_STEPS for row in rows):
        raise BadRequest(f"an upgrade's steps are {', '.join(UPGRADE_STEPS)}")
    rows = [{**row, "seq": UPGRADE_STEPS.index(row["stage"])} for row in rows]  # one row a step
    with req.store.write() as conn:
        job = _require(conn, req)
        if job["state"] == JobState.FINISHED:
            raise Conflict(f"upgrade {job['job_id']} has ended")
        steps.save(conn, job["job_id"], rows)
        return status_body(job, steps=steps.for_job(conn, job["job_id"]))


def _require(conn: sqlite3.Connection, req: Request) -> dict[str, Any]:
    job = st.require_job(conn, v.job_id(req.body))
    if job["kind"] != UPGRADE_KIND:
        raise BadRequest(f"job {job['job_id']} is not an upgrade")
    return job


def expire(conn: sqlite3.Connection, now: float) -> list[str]:
    """Waiting upgrades whose waiter stopped asking; their ids. Installing ones go with the
    ordinary worker lease (leases.expire)."""
    gone = st.select_jobs(conn, "kind = ? AND state = ? AND client_lease_until < ?",
                          (UPGRADE_KIND, JobState.QUEUED.value, now))
    for job in gone:
        st.finish(conn, job, Outcome.INTERRUPTED, now)
    return [job["job_id"] for job in gone]


def _release(req: Request) -> dict[str, Any]:
    return upgrade_release.create(req, pending, what, UPGRADE_KIND)


def _renew(req: Request) -> dict[str, Any]:
    return status_body(upgrade_release.renew(req, _require, TURN_LEASE_S))


_ACTIONS = {"queue": _create, "turn": _turn, "look": _look, "done": _done, "step": _step,
            "release": _release, "renew": _renew,
            "release_check": upgrade_release.check,
            "follow": lambda req: upgrade_release.follow(req, _require)}


def upgrade(req: Request) -> Message:
    action = v.text(req.body, "action")
    if action not in _ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(_ACTIONS)}")
    made = _ACTIONS[action](req)
    if action == "release_check":  # no row made, so no status
        return req.reply(MessageType.UPGRADE_OK, made)
    if action in ("queue", "release"):
        said = {"restart": made["argv"][1:]} if made["job"] == RESTART_JOB else {}
        with req.store.read() as conn:  # `restart` said back: a coordinator before 1.85 drops it
            made = status_body(made, queue.position(conn, made, req.now), **said)
    return req.reply(MessageType.STATUS_OK, made)
