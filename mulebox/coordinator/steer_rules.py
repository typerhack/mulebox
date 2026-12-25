"""Who may steer a job, and how often a project's jobs may go ahead of others (M16.13, the
user's decisions 2026-12-10; design.md, Who may boost).

A dev machine's key (principal.py, `lan-device` at home and `device` from away) is what an agent
uses all day, so its requests follow these rules; the owner's own (the dashboard, and the
owner's ssh login) do not.

- **Its own jobs only.** It may cancel, pause, resume, move and boost the jobs it sent and give
  up their boost; another's job, GitHub runs included, is the user's (`job.not_yours`). Whose a
  job is comes from the key that sent it, kept at submit as its `sender` (job_marks.py), never
  from the message nor from the dev machine's name: a job the owner sent through their own login
  is no key's, even one whose `client` names the same machine. Boosting its running job is refused while another's job holds the boost on that node,
  as the boost would be taken from that job.
- **Two in a row, then a code.** A lift (`boost`, `first`, `up`, each moving a job ahead of
  others) is counted per project: two lifted jobs of a project in a row go as asked; the third
  needs the user's 2FA code (`boost.code_needed`, checked by code_check.py), and its answer
  offers a higher level for the project, which the user sets. A job of the project that ran to
  its end with no lift (passed or failed, not one that never started or was cancelled or
  interrupted) starts the count again. Lifting a job already lifted counts nothing new.
- **The order rules are the owner's** (the user's decision, 2026-12-10): a key reads them, and
  setting or resetting them needs the same code (`order.code_needed`, line_rules.py).
- **Announced.** Replies a coordinator held to these rules sends say so (`features` names
  FEATURE), so a newer dev machine can tell an older node, which does not count lifts and would
  take no code, from one that let a lift through.
  Every lift counts, the owner's too, as the rule is about the project's jobs; only a key's
  lift is held to it.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.coordinator import boosts, code_check, job_marks, line_rules, queue
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import (OWNER_ROLE, STEER_FEATURE, Principal, code_asker, dev_key,
                                          identity)
from mulebox.coordinator.store import ACTIVE_STATES

LIFTS = frozenset({"boost", "first", "up"})
FREE_IN_A_ROW = 2
_RAN = (queue.JOB_KIND, queue.RUNNER_KIND)
_ITS_OWN = (queue.JOB_KIND, queue.HOLD_KIND)  # an upgrade is the owner's, whoever sent it
_NOT_STARTED = 5  # common/error_codes.py: the job's own command never ran
FEATURE = STEER_FEATURE


def held(caller: Principal) -> bool:
    """Whether `caller` is a dev machine's key, held to these rules."""
    return dev_key(caller)


def sender(caller: Principal) -> str | None:
    """What a job sent by `caller` keeps as its sender (principal.identity). A key whose
    fingerprint is not known stamps nothing: its jobs are the user's."""
    return identity(caller)


def own(conn: sqlite3.Connection, caller: Principal, job: dict[str, Any], what: str) -> None:
    """Raise `job.not_yours` unless a key's caller sent `job` (the owner may steer every job)."""
    if not held(caller):
        return
    mark = sender(caller)
    if mark and job["kind"] in _ITS_OWN and job_marks.sender(conn, job["job_id"]) == mark:
        return
    whose = ("a GitHub run" if job["kind"] == queue.RUNNER_KIND
             else f"sent by {job['client']}, not through this key" if job["kind"] in _ITS_OWN
             else f"an {job['kind']}, the owner's")
    raise BadRequest(f"{caller} may not {what} job {job['job_id']}: it is {whose}, so that is "
                     "the user's call", error_code="job.not_yours")


def may_cancel(conn: sqlite3.Connection, caller: Principal, job: dict[str, Any]) -> bool:
    """Whether a `cancel` of the running `job` by `caller` would be taken and stop it, so a menu
    offers no other (bar.py); api.cancel decides again when it comes. A GitHub run in a slot only
    GitHub stops, and an upgrade nothing."""
    if job["kind"] != queue.JOB_KIND or not (held(caller) or caller.role == OWNER_ROLE):
        return False
    try:
        own(conn, caller, job, "cancel")
    except BadRequest:
        return False
    return True


def boost_holders(conn: sqlite3.Connection, job: dict[str, Any]) -> list[sqlite3.Row]:
    """The other jobs running boosted on `job`'s machine, oldest first."""
    if job["state"] not in ACTIVE_STATES or not job.get("worker"):
        return []
    marks = ", ".join("?" for _ in ACTIVE_STATES)
    return conn.execute(
        f"SELECT job_id, client, kind FROM jobs WHERE state IN ({marks}) AND worker = ? "
        "AND boost = 1 AND job_id != ? ORDER BY seq",
        [*(state.value for state in ACTIVE_STATES), job["worker"], job["job_id"]]).fetchall()


def boost_losers(conn: sqlite3.Connection, job: dict[str, Any]) -> list[sqlite3.Row]:
    """The running boosted jobs that lose their boost when `job` is boosted: the oldest ones
    past the node's limit (boosts.py); none while under it."""
    holders = boost_holders(conn, job)
    return boosts.to_take(conn, holders, job["worker"]) if holders else []


def may_take_boost(conn: sqlite3.Connection, caller: Principal, job: dict[str, Any]) -> None:
    """A key boosting its running job may take the boost only from its own jobs."""
    if not held(caller):
        return
    for other in boost_losers(conn, job):
        own(conn, caller, dict(other), "take the boost from")


def in_a_row(conn: sqlite3.Connection, project: str) -> int:
    """How many jobs of `project` were lifted since one of its jobs last ran to its end with
    no lift."""
    marks = ", ".join("?" for _ in _RAN)
    row = conn.execute(
        f"SELECT MAX(j.finished_at) FROM jobs j LEFT JOIN job_marks m ON m.job_id = j.job_id "
        f"WHERE j.project = ? AND j.kind IN ({marks}) AND j.state = ? "
        "AND j.outcome IN ('passed', 'failed') AND COALESCE(j.exit_code, 0) != ? "
        "AND m.lifted_at IS NULL",
        (project, *_RAN, JobState.FINISHED.value, _NOT_STARTED)).fetchone()
    since = row[0] or 0.0
    return conn.execute("SELECT COUNT(*) FROM job_marks m JOIN jobs j ON j.job_id = m.job_id "
                        "WHERE j.project = ? AND m.lifted_at > ?", (project, since)).fetchone()[0]


def needs_code(conn: sqlite3.Connection, caller: Principal, job: dict[str, Any],
               action: str) -> bool:
    return (held(caller) and action in LIFTS
            and job_marks.lifted_at(conn, job["job_id"]) is None
            and in_a_row(conn, job["project"]) >= FREE_IN_A_ROW)


def code_needed(conn: sqlite3.Connection, job: dict[str, Any], action: str) -> BadRequest:
    """The refusal, with the project's level now and the next one up to offer the user."""
    project = job["project"]
    level = line_rules.read(conn).projects.get(project, 0)
    higher = min(level + 1, 3)
    offer = (f"offer them a higher level for {project} instead (now {level:+d}; "
             f"`mulebox project priority {project} {higher:+d}`), which they set"
             if level < 3 else f"{project} is at the highest level already")
    return BadRequest(
        f"{in_a_row(conn, project)} jobs of {project} in a row were moved ahead of others; one "
        f"more ({action} of job {job['job_id']}) needs the user's 2FA code",
        error_code="boost.code_needed",
        fix=(f"tell your user which job and what the {action} would change, and ask them to run "
             f"`mulebox {action} {job['job_id']}` themselves at their terminal, where it asks "
             f"the code from their authenticator app unshown; or {offer}"))


def check_code(caller: Principal, job: dict[str, Any], action: str, code: Any) -> None:
    """Take the user's code for this lift (code_check.py), or raise."""
    code_check.confirm(str(code).strip(), f"{action} of job {job['job_id']} of "
                       f"{job['project']}, past {FREE_IN_A_ROW} in a row", f"{caller}",
                       asker=code_asker(caller))


def lift(conn: sqlite3.Connection, job: dict[str, Any], action: str, now: float) -> None:
    """Mark `job` lifted, the first time a lift changed it."""
    if action in LIFTS:
        job_marks.lift(conn, job["job_id"], now)
