"""The owner's controls on one job (`mulebox pause|resume|first|up|down|last|boost|normal`).

mulebox runs on its owner's own network, so whoever reaches the queue may steer it.

- `pause`: a queued job is skipped and keeps its place; a running one is frozen on its machine,
  its processes and its containers (worker/controls.py), and is not asked or stopped as stuck.
- `resume`: undoes it. For a running job it answers every check-in so far and counts as
  activity (attendance.py), so the time it spent paused is not held against it.
- `first`, `up`, `down`, `last`: a queued job moves to the front of the line, one place ahead,
  one place back, or to the end (line_moves.py). Only the moved job is pinned, at the front or
  just ahead of or behind another job's place; the others stay where the order rules put them
  (line.py), so a later rule change still applies to them.
- `boost`: the job gets the machine's CPU and disk before anything else there, and its machine
  takes no job that is not boosted until it ends (boosts.py). A queued job is also moved first.
  As many running jobs on a machine are boosted as its `boosts` setting allows (1 by default,
  M16.9, M16.16): boosting a running job past it takes the boost from the oldest other running
  there, and the reply names them in `boost_taken_from`. Waiting jobs may all be boosted; they
  start while the running boosts are under the limit.
- `normal`: ends the boost; the job keeps its place in line.

A dev machine's key (an agent's, day to day) steers only the jobs it sent, and a third boost,
`first` or `up` in a row of one project's jobs needs the user's 2FA code (`code`); the owner's
dashboard and ssh login are not held to it (steer_rules.py, M16.13).

A GitHub run's slot moves in line while it waits, and may be boosted then as a job may: it goes
first, and its runner is boosted once it runs (the owner's ask, 2026-12-09). Once its run holds
the slot, it can be paused (frozen) and boosted like a job: the worker applies both to the runner's service and the
run's Compose containers (runners/supervise.py). A long freeze can make GitHub give up on the
runner and fail the run; the owner chose to have it anyway. A waiting upgrade only moves in line,
and a finished or cancelled job has nothing to steer.
"""

from __future__ import annotations

import contextlib
import sqlite3
import time
from collections.abc import Iterator
from typing import Any

from mulebox.common.protocol import JobState, Message, MessageType
from mulebox.coordinator import (attendance, line, line_moves, pause_notes, queue, steer_log,
                                 steer_rules)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict, CoordinatorError
from mulebox.coordinator.principal import Principal, origin
from mulebox.coordinator.views import status_body

ACTIONS = ("pause", "resume", "first", "up", "down", "last", "boost", "normal")
MOVES = line_moves.MOVES
_STEERABLE = (JobState.UPLOADING, JobState.QUEUED, JobState.STARTING, JobState.RUNNING)


def changes(conn: sqlite3.Connection, job: dict[str, Any], action: str,
            now: float) -> dict[str, Any]:
    """The columns `action` sets on `job`; nothing when it is already so."""
    waiting = job["state"] in (JobState.UPLOADING, JobState.QUEUED)
    if action == "pause":
        return {"paused": 1}
    if action == "resume":
        if not job["paused"]:
            return {}
        if waiting:
            return {"paused": 0}
        return {"paused": 0, "check_in_ok": attendance.answer(job, now), "active_at": now}
    if action in MOVES:
        if not waiting:
            raise Conflict(f"job {job['job_id']} is {job['state']}; only a waiting job moves in line")
        if job["state"] == JobState.UPLOADING:
            if action != "first":
                raise Conflict(f"job {job['job_id']} is still uploading; it has no place in line yet")
            return line_moves.front(line.read(conn, now), job)
        return line_moves.move(line.read(conn, now), job, action)
    if action == "boost":
        return {"boost": 1, **(line_moves.front(line.read(conn, now), job) if waiting else {})}
    return {"boost": 0} if job["boost"] else {}  # normal


def take_boost(conn: sqlite3.Connection, job: dict[str, Any]) -> list[str]:
    """End the boost of the other jobs running boosted on `job`'s machine past its limit of
    boosts (boosts.py; 1 by default, so every other); their ids, oldest first."""
    ids = [row["job_id"] for row in steer_rules.boost_losers(conn, job)]
    for other in ids:
        st.update_job(conn, other, boost=0)
    return ids


def _allowed(job: dict[str, Any], action: str) -> bool:
    """Whether `action` applies to a job of this kind in this state (the docstring's rules)."""
    if job["kind"] == queue.JOB_KIND:
        return True
    if action in MOVES:
        return job["state"] == JobState.QUEUED
    if job["kind"] != queue.RUNNER_KIND:
        return False
    if action in ("boost", "normal"):  # a waiting run goes first, and is boosted once it runs
        return job["state"] in (JobState.QUEUED, JobState.STARTING, JobState.RUNNING)
    return job["state"] in (JobState.STARTING, JobState.RUNNING)


def _steerable(job: dict[str, Any], action: str) -> None:
    if not _allowed(job, action):
        what = ("holds a slot for a GitHub run; while it waits it can move in line or be "
                "boosted, and once it runs also paused" if job["kind"] == queue.RUNNER_KIND
                else "is an upgrade; it can only move in line while it waits, or be cancelled")
        raise Conflict(f"job {job['job_id']} {what}")
    if job["state"] not in _STEERABLE or job["cancel_requested"]:
        raise Conflict(f"job {job['job_id']} is "
                       f"{'being cancelled' if job['cancel_requested'] else job['state']}; "
                       "there is nothing to " + action)


def _checked(conn: sqlite3.Connection, caller: Principal, job: dict[str, Any], action: str,
             now: float) -> dict[str, Any]:
    """Everything but the code that may refuse `action`; the columns it would set."""
    steer_rules.own(conn, caller, job, action)
    _steerable(job, action)
    if action == "boost":
        steer_rules.may_take_boost(conn, caller, job)
    return changes(conn, job, action, now)


def _confirmed(req: Request, job_id: str, action: str) -> tuple[bool, float]:
    """Whether the user's code came with a lift that needs one, and was taken (steer_rules.py);
    raise when one is needed and none came. Checked before the write, as the gateway is slow,
    and only after everything else that could refuse, a lift that would change nothing included,
    with the seconds the gateway took, so the lift is stamped at its write and not before a job
    of its project that ended meanwhile,
    so a code is not spent on a refusal. A job that changes state while the gateway answers is
    refused after it, saying the code was used (`_after_code`)."""
    if not steer_rules.held(req.caller):
        return False, 0.0
    with req.store.read() as conn:
        job = st.require_job(conn, job_id)
        fields = _checked(conn, req.caller, job, action, req.now)
        if not steer_rules.needs_code(conn, req.caller, job, action):
            return False, 0.0
        if not fields:
            raise Conflict(f"job {job_id} is already where `{action}` would put it; nothing to "
                           "change, so no code is asked")
        if not str(req.body.get("code") or "").strip():
            raise steer_rules.code_needed(conn, job, action)
    began = time.monotonic()
    steer_rules.check_code(req.caller, job, action, req.body["code"])
    return True, time.monotonic() - began


@contextlib.contextmanager
def _after_code(confirmed: bool, action: str) -> Iterator[None]:
    """A refusal once the gateway took the user's code says so: the code is used, the job
    changed meanwhile (such as a node claiming it), and nothing was done."""
    try:
        yield
    except CoordinatorError as exc:
        if not confirmed:
            raise
        exc.args = (f"{exc}; the code given was used up when it was checked, and the job "
                    f"changed while it was: the {action} was not done",)
        raise


def control(req: Request) -> Message:
    action = v.text(req.body, "action")
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    confirmed, spent = _confirmed(req, v.job_id(req.body), action)
    with req.store.write() as conn, _after_code(confirmed, action):
        job = st.require_job(conn, v.job_id(req.body))
        fields = _checked(conn, req.caller, job, action, req.now)
        if not confirmed and steer_rules.needs_code(conn, req.caller, job, action):
            raise steer_rules.code_needed(conn, job, action)  # another lift came in between
        if confirmed and not fields:
            raise Conflict(f"job {job['job_id']} is now where `{action}` would put it")
        if fields:
            steer_rules.lift(conn, job, action, req.now + spent)
        taken = take_boost(conn, job) if action == "boost" else []
        if fields or taken:
            by = pause_notes.clean_by(req.body.get("by"))
            steer_log.record(conn, job["job_id"], action, origin(req.caller), req.now,
                             {"by": by} if by else None)
        if fields:
            line_moves.write(conn, job["job_id"], fields)
            if action == "pause":
                pause_notes.write(conn, "job", job["job_id"], req.body.get("by"),
                                  req.body.get("why"), req.now)
            elif action == "resume":
                pause_notes.drop(conn, "job", job["job_id"])
            job = st.require_job(conn, job["job_id"])
        order = line.read(conn, req.now)
        place, why = order.position(job), order.explain(job)
    extra = {"boost_taken_from": taken} if taken else {}
    extra["features"] = [steer_rules.FEATURE]
    return req.reply(MessageType.STATUS_OK,
                     status_body(job, place, action=action, **why, **extra))
