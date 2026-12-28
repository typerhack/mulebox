"""Requests from workers: claim, heartbeat (lease worker), job_update, log_chunk, steps, result.

Every message about a job must carry the job's current `attempt_id`; a stale attempt gets
`conflict`. Runner reservations have no attempt: `heartbeat` (it renews their worker lease),
`log_chunk` and `steps` (their GitHub steps, coordinator/ci_steps.py) apply to them; they end
through `release` (runner_api.py). A valid message renews the worker lease. Replies to job messages carry
`cancel: true` when the worker should stop (cancel requested, or the job already ended).
"""

from typing import Any

from mulebox.common import progress_lines, slices_feature, usage
from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.coordinator import kept as held
from mulebox.coordinator import (ahead, bar_icons, ci_steps, far_nodes, files, fresh_data, health, image_sources, image_tries, internet,
                                 leases, light_place,
                                 line_rules, node_settings, project_orders, queue, recovery,
                                 reservations, retire_cleanup, steps, storage, test_proof,
                                 upgrade_release, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict
from mulebox.coordinator.node_settings import MAX_REPORTED
from mulebox.coordinator.principal import FAR_WORKER_ROLE
from mulebox.coordinator.queue import RUNNER_KIND
from mulebox.coordinator.views import status_body


def _far_projects(req: Request) -> frozenset[str] | None:
    """The projects of a node in another place (far_nodes.py), None for a node at home."""
    return (req.caller.projects or frozenset()) if req.caller.role == FAR_WORKER_ROLE else None


def claim(req: Request) -> Message:
    worker = v.text(req.body, "worker")
    capabilities = v.strings(req.body, "capabilities")
    allowed = _far_projects(req)
    most = MAX_REPORTED if allowed is None else far_nodes.MAX_SLOTS
    free_slots = v.integer(req.body, "free_slots", low=0, high=most)
    slots = v.integer(req.body, "slots", None, low=0, high=most)
    if allowed is not None:
        with req.store.write() as conn:
            far_nodes.enter(conn, worker, req.caller.key, allowed, req.now)
    if req.body.get("restarted") is True:  # first claim after a worker (re)start
        recovery.release_worker(req.store, worker, req.now)
        with req.store.write() as conn:  # the orders it held died with it
            retire_cleanup.restarted(conn, worker, req.now)
            ahead.restarted(conn, worker)
    settings = node_settings.reported(req.body)
    job = queue.claim(req.store, worker, capabilities, free_slots, req.cluster_slots,
                      now=req.now, toolchains=v.versions_by_name(req.body, "toolchains"),
                      version=v.text(req.body, "version", None),
                      disk_free=v.integer(req.body, "disk_free", None, low=0),
                      load=v.load(req.body), commands=v.commands(req.body), priority=(settings or {}).get("priority"),
                      dev=bool((settings or {}).get("dev")),
                      slots=slots, health=req.body,
                      place=req.body.get("quick_place") is True,
                      light=req.body.get("light_place") is True,
                      projects=allowed,
                      downloads=allowed is None and req.body.get("ahead") is True)
    with req.store.write() as conn:  # after the claim, which records a new worker
        if allowed is not None and job is not None:
            far_nodes.claimed(conn, job["job_id"])
        storage.keep_report(conn, worker, req.body)
        workers.save_slices(conn, worker, slices_feature.clean(req.body.get("slices")))
        held.save(conn, worker, req.body, req.now)
        internet.save(conn, worker, req.body)
        bar_icons.save(conn, worker, req.body, allowed is None)
        fresh_data.save(conn, worker, req.body, allowed is None)
        waiting = {**node_settings.settle(conn, worker, settings, req.now),
                   **health.hand_out(conn, worker, req.now),
                   **internet.reply_fields(conn, worker, req.now),
                   **project_orders.hand_out(conn, worker, req.now),
                   **({} if allowed is not None else upgrade_release.hand_out(conn, worker, req.now)),
                   **storage.reply_fields(conn, req.now, allowed),
                   **(ahead.offered(conn, worker, req.now) if allowed is None else {}),
                   **(fresh_data.reply_fields(conn, worker, req.now) if allowed is None else {}),
                   **({"quick_place": True} if line_rules.read(conn).place() else {}),  # announced
                   **({"light_place": True} if allowed is None and light_place.on(conn, worker) else {})}
        pulls = image_sources.claim_fields(conn, job["project"]) if job is not None else {}
    if job is None:
        return req.reply(MessageType.CLAIM_NONE, waiting)
    return req.reply(MessageType.CLAIM_OK, {**queue.claim_body(job), **pulls, **waiting})


def _status(req: Request, job: dict[str, Any], **extra: Any) -> Message:
    cancel = bool(job["cancel_requested"]) or job["state"] == JobState.FINISHED
    return req.reply(MessageType.STATUS_OK, status_body(job, cancel=cancel, **extra))


def _current_job(conn: Any, req: Request, reservations: bool = False) -> dict[str, Any]:
    job = st.require_job(conn, v.job_id(req.body))
    if job["kind"] == RUNNER_KIND:
        if not reservations:
            raise BadRequest(f"job {job['job_id']} is a runner reservation; use release")
        return job
    leases.check_attempt(job, req.body.get("attempt_id"))
    return job


def _activity(conn: Any, req: Request, job: dict[str, Any]) -> None:
    """Keep what a worker measured, on this machine's clock. A worker too old to say sends
    nothing, and `active_at` stays NULL: not knowing never counts as idle (attendance.py)."""
    report = req.body.get("activity")
    if not isinstance(report, dict):
        return
    report = dict(report)
    peaks = usage.clean(report.pop("usage", None))  # kept apart: it outlives the run
    report["progress"] = progress_lines.clean(report.get("progress"))  # a worker before 1.80: null
    line = report.get("last_line")
    known = bool((report["progress"] or {}).get("runner"))  # a runner is known to run
    if isinstance(line, str) and progress_lines.progress_only(line, known):
        report["last_line"] = None  # an older worker sends a runner's dots (M33.13)
    idle = v.number(report, "idle_s", None)
    st.update_job(conn, job["job_id"], activity={**report, "at": req.now},  # stuck.py ages it
                  active_at=None if idle is None else req.now - max(0.0, idle),
                  **({"usage": peaks} if peaks else {}))
    light_place.watch(conn, job, peaks)


def heartbeat(req: Request) -> Message:
    allowed = _far_projects(req)
    with req.store.write() as conn:
        job = _current_job(conn, req, reservations=True)
        job = leases.renew_worker_in(conn, job, req.now)
        workers.touch(conn, job["worker"], req.now, v.load(req.body))
        storage.keep_report(conn, job["worker"], req.body)
        held.save(conn, job["worker"], req.body, req.now)
        health.save(conn, job["worker"], req.body)
        internet.save(conn, job["worker"], req.body, from_worker=job["kind"] != RUNNER_KIND)
        bar_icons.save(conn, job["worker"], req.body, allowed is None and job["kind"] != RUNNER_KIND)
        fresh_data.save(conn, job["worker"], req.body, allowed is None and job["kind"] != RUNNER_KIND)
        settings = node_settings.reported(req.body)
        # A runner slot's heartbeat comes from the runner supervisor, which reads no orders:
        # one handed out there would be marked taken and never run (runners/supervise.py).
        orders = ({} if job["kind"] == RUNNER_KIND
                  else project_orders.hand_out(conn, job["worker"], req.now))
        waiting = {**node_settings.settle(conn, job["worker"], settings, req.now), **orders,
                   # the supervisor reads no ask either: it would be taken and lost
                   **({} if job["kind"] == RUNNER_KIND
                      else {"light_place": allowed is None and light_place.on(conn, job["worker"]),
                            **health.hand_out(conn, job["worker"], req.now),
                            **internet.reply_fields(conn, job["worker"], req.now),
                            **({} if allowed is not None else
                               {**upgrade_release.hand_out(conn, job["worker"], req.now),
                                **fresh_data.reply_fields(conn, job["worker"], req.now)})}),
                   **storage.reply_fields(conn, req.now, allowed)}
        _activity(conn, req, job)
    return _status(req, job, **waiting)


def job_update(req: Request) -> Message:
    new = JobState(v.text(req.body, "state"))
    if new is JobState.FINISHED:
        raise BadRequest("report the end of a job with a result message")
    with req.store.write() as conn:
        job = _current_job(conn, req)
        job = st.transition(conn, job, new)
        job = leases.renew_worker_in(conn, job, req.now)
    return _status(req, job)


def log_chunk(req: Request) -> Message:
    offset = v.integer(req.body, "offset", low=0)
    data = req.body.get("data")
    if not isinstance(data, str):
        raise BadRequest("field 'data' must be a string")
    raw = data.encode("utf-8")
    if _far_projects(req) is not None and offset + len(raw) > far_nodes.MAX_LOG:
        raise BadRequest("the log is over what home keeps of a job in another place",
                         error_code="remote.limit")
    with req.store.write() as conn:
        job = _current_job(conn, req, reservations=True)  # a runner's steps (runners/live_log.py)
        late = reservations.takes_late_log(job, req.now)
        if job["state"] not in st.ACTIVE_STATES and not late:
            raise Conflict(f"job {job['job_id']} is {job['state']}; log chunks are not accepted")
        size = req.staging.append_log(job["job_id"], offset, raw)
        st.update_job(conn, job["job_id"], log_size=size)
        job = st.require_job(conn, job["job_id"])
        if not late:
            job = leases.renew_worker_in(conn, job, req.now)
    return _status(req, job, log_size=size)


def report_steps(req: Request) -> Message:
    with req.store.write() as conn:
        job = _current_job(conn, req, reservations=True)
        if job["kind"] == RUNNER_KIND:  # a GitHub job's own steps, kept apart (ci_steps.py)
            if job["state"] not in st.ACTIVE_STATES and not reservations.takes_late_log(job, req.now):
                raise Conflict(f"job {job['job_id']} is {job['state']}; steps are not accepted")
            ci_steps.save(conn, job["job_id"], ci_steps.rows_from(req.body))
        else:
            steps.save(conn, job["job_id"], steps.rows_from(req.body))
    return _status(req, job)


def result(req: Request) -> Message:
    outcome = Outcome(v.text(req.body, "outcome"))
    exit_code = v.integer(req.body, "exit_code", None)
    duration_s = v.number(req.body, "duration_s", None)
    with req.store.read() as conn:  # counted before the write: a log can be megabytes
        before = _current_job(conn, req)
    in_log = test_proof.counted(before, req.staging.log_path(before["job_id"]))
    with req.store.write() as conn:
        job = _current_job(conn, req)
        if job["state"] == JobState.FINISHED:
            raise Conflict(f"job {job['job_id']} already finished ({job['outcome']})")
        image_tries.record(conn, job, req.body.get("pulls"), req.now)
        note = health.retry(conn, job, req.body, outcome, exit_code)
        if note is not None:  # its node could not set it up: back in line, once
            size = req.staging.append_log(job["job_id"], job["log_size"], note.encode("utf-8"))
            st.update_job(conn, job["job_id"], log_size=size)
            return _status(req, st.require_job(conn, job["job_id"]))
        tests, outcome, exit_code = test_proof.judge(conn, job, in_log, outcome, exit_code)
        if tests is not None:
            st.update_job(conn, job["job_id"], tests=tests)
        peaks = usage.clean(req.body.get("usage"))  # the last readings, after the last heartbeat
        if peaks:
            st.update_job(conn, job["job_id"], usage=peaks)
        # A job that ended by itself before its stop arrived was not stopped.
        kept = job["stop_reason"] if outcome is Outcome.CANCELLED else None
        job = st.finish(conn, job, outcome, req.now, exit_code=exit_code, duration_s=duration_s,
                        stop_reason=kept)
        files.record(conn, job, req.body)  # what it kept for `mulebox fetch` (files.py)
        job = st.require_job(conn, job["job_id"])
        if outcome is not Outcome.PASSED and job["worker"]:  # kept for a rerun (kept.py)
            held.add(conn, job["worker"], job["job_id"], req.body.get("kept"), req.now)
    req.staging.remove_upload(job["job_id"])
    return _status(req, job)
