"""Branches that wait with the same job: said to who sends one, and counted (M34.9 step 1, design.md,
One run for several branches, The first step). Merges nothing and moves nothing in the line.

"The same job" is the project, the job's name and all it runs with, as for a repeat (reuse.py), on
another branch: a full run of a named job, sent from home. As such a job starts, every other one still
waiting is kept as a pair with it, each job in one group at most, with whether both were likely to
pass and how many files both branches changed. Whether they would merge the node cannot know: it has
no text of the version they started from. `mulebox join status` reads the counts back, with how each
run then ended: they decide whether joining runs is worth building.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.coordinator import reuse
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import DEVICE_ROLE
from mulebox.coordinator.same_work_tables import TABLES  # noqa: F401 - the schema

LIKELY = 0.85  # the chance to pass each needs; from the replay (design.md)
LAST_RUNS, FEWEST_RUNS = 20, 10
SAME_POSITION = 3  # the weight of a run whose branch stood as this one does
MAX_PATHS = 5000
MAX_PATH = 4096
MAX_SAID = 5
DAYS = 14
_SAME = ("argv", "setup", "install", "toolchain", "env", "env_order", "needs", "size")
_UNNAMED = ("run", "warm")
_WAITING = "state = 'queued' AND kind = 'job' AND cancel_requested = 0"


def _whole(job: dict[str, Any]) -> bool:
    """A full run of a named job on a branch, free to run on any node."""
    return (job["job"] not in _UNNAMED and job.get("branch") not in (None, "", "HEAD")
            and not any(job.get(key) for key in ("scope", "from_stage", "group_id", "pinned_worker"))
            and not (job.get("tests") or {}).get("fewer"))


def waiting(conn: sqlite3.Connection, job: dict[str, Any]) -> list[dict[str, Any]]:
    """The jobs of other branches in line with the same work, the longest waiting first."""
    if not _whole(job):
        return []
    rows = st.select_jobs(conn, f"{_WAITING} AND project = ? AND job = ? AND branch != ?",
                          (job["project"], job["job"], job["branch"]), order="queued_at, seq")
    found: dict[str, dict[str, Any]] = {}
    for other in rows:
        if (_whole(other) and not other.get("paused") and reuse.mode_of(other) == reuse.mode_of(job)
                and all(other[key] == job[key] for key in _SAME)):
            found.setdefault(other["branch"], other)
    return list(found.values())


def _verdicts(conn: sqlite3.Connection, project: str, job: str) -> list[tuple[str | None, str]]:
    """(branch, outcome) of the job's last full runs with a verdict, newest sent first: read back
    along the jobs_project index, so a long history costs nothing."""
    return [(row[0], row[1]) for row in conn.execute(
        "SELECT branch, outcome FROM jobs INDEXED BY jobs_project WHERE project = ? AND job = ? AND "
        "kind = 'job' AND state = 'finished' AND outcome IN ('passed', 'failed') AND "
        "exit_code IS NOT NULL AND scope IS NULL ORDER BY seq DESC LIMIT 100", (project, job))]


def chance(rows: list[tuple[str | None, str]], branch: str) -> float | None:
    """How likely the job is to pass on this branch, from its last runs with a verdict, those of a
    branch in the same position (its run before passed, failed, or there was none) weighing more;
    None with too few to say."""
    if len(rows) < FEWEST_RUNS:
        return None

    def before(name: str | None, start: int) -> str | None:
        return next((row[1] for row in rows[start:] if row[0] == name), None)

    here = before(branch, 0)
    good = total = 0
    for n, (name, outcome) in enumerate(rows[:LAST_RUNS]):
        weight = SAME_POSITION if before(name, n + 1) == here else 1
        total += weight
        good += weight if outcome == Outcome.PASSED else 0
    return good / total


def _likely(conn: sqlite3.Connection, jobs: list[dict[str, Any]]) -> bool:
    """Whether each of these, all the same job, is likely to pass."""
    rows = _verdicts(conn, jobs[0]["project"], jobs[0]["job"])
    return all((chance(rows, job["branch"]) or 0) >= LIKELY for job in jobs)


def checked(body: dict[str, Any]) -> list[str] | None:
    """`changed` of a submit: the paths the branch changed since it left the default one."""
    paths = body.get("changed")
    if paths is None:
        return None
    if (not isinstance(paths, list) or len(paths) > MAX_PATHS
            or not all(isinstance(path, str) and 0 < len(path) <= MAX_PATH for path in paths)):
        raise BadRequest(f"changed must be at most {MAX_PATHS} paths")
    return sorted(set(paths))


def sent(conn: sqlite3.Connection, req: Request, job: dict[str, Any], paths: list[str] | None
         ) -> dict[str, Any]:
    """Keep the new job's paths while it waits; `same_waiting` for the reply, when jobs of other
    branches wait with the same work and all are likely to pass."""
    if req.caller.role == DEVICE_ROLE:  # from away: it hears of no other branch
        return {}
    conn.execute("DELETE FROM same_work_paths WHERE job_id NOT IN "
                 "(SELECT job_id FROM jobs WHERE state IN ('uploading', 'queued'))")
    if paths is not None and _whole(job):
        conn.execute("INSERT OR REPLACE INTO same_work_paths (job_id, paths) VALUES (?, ?)",
                     (job["job_id"], json.dumps(paths)))
    others = waiting(conn, job)
    if not others or not _likely(conn, [job, *others]):
        return {}
    return {"same_waiting": [{"job_id": other["job_id"], "branch": other["branch"],
                              "client": other["client"],
                              "waited_s": max(0.0, req.now - (other["queued_at"] or req.now))}
                             for other in others[:MAX_SAID]]}


def _paths(conn: sqlite3.Connection, job_id: str) -> set[str] | None:
    row = conn.execute("SELECT paths FROM same_work_paths WHERE job_id = ?", (job_id,)).fetchone()
    return set(json.loads(row[0])) if row else None


def started(conn: sqlite3.Connection, job: dict[str, Any], now: float) -> None:
    """Count the pairs a starting job makes with those that wait, each job once."""
    others = waiting(conn, job)
    if not others:
        return
    ids = [job["job_id"], *(other["job_id"] for other in others)]
    marks = ",".join("?" * len(ids))
    known = {row[0] for row in conn.execute(
        f"SELECT other FROM same_work_pairs WHERE other IN ({marks})", ids)}
    if job["job_id"] in known:
        return
    mine, rows = _paths(conn, job["job_id"]), _verdicts(conn, job["project"], job["job"])
    good = {one["job_id"]: (chance(rows, one["branch"]) or 0) >= LIKELY for one in [job, *others]}
    for other in others:
        if other["job_id"] in known:
            continue
        theirs = _paths(conn, other["job_id"])
        shared = None if mine is None or theirs is None else len(mine & theirs)
        conn.execute("INSERT INTO same_work_pairs (at, project, job, leader, other, likely, shared)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (now, job["project"], job["job"], job["job_id"], other["job_id"],
                      int(good[job["job_id"]] and good[other["job_id"]]), shared))


def counts(conn: sqlite3.Connection, project: str | None, since: float) -> list[dict[str, Any]]:
    """Per project and job: the pairs since then, by what is known of them."""
    rows = conn.execute(
        "SELECT p.project, p.job, p.likely, p.shared, a.outcome, b.outcome, a.state, b.state "
        "FROM same_work_pairs p LEFT JOIN jobs a ON a.job_id = p.leader "
        "LEFT JOIN jobs b ON b.job_id = p.other WHERE p.at >= ? AND (? IS NULL OR p.project = ?) "
        "ORDER BY p.project, p.job", (since, project, project)).fetchall()
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for name, job, likely, shared, one, two, *states in rows:
        entry = found.setdefault((name, job), {
            "project": name, "job": job, "pairs": 0, "ended": 0, "both_passed": 0, "likely": 0,
            "likely_ended": 0, "likely_both_passed": 0, "files_known": 0, "no_shared_file": 0})
        verdicts = (Outcome.PASSED, Outcome.FAILED)
        ended = states == [JobState.FINISHED] * 2 and one in verdicts and two in verdicts
        passed = ended and one == two == Outcome.PASSED
        entry["pairs"] += 1
        entry["ended"] += ended
        entry["both_passed"] += passed
        entry["likely"] += likely
        entry["likely_ended"] += bool(likely and ended)
        entry["likely_both_passed"] += bool(likely and passed)
        entry["files_known"] += shared is not None
        entry["no_shared_file"] += shared == 0
    return list(found.values())


def handle(req: Request) -> Message:
    """`join`: the counts of one project, or of all; reads only."""
    project = v.text(req.body, "project", None)
    days = v.integer(req.body, "days", DAYS, 1, 365)
    with req.store.read() as conn:
        found = counts(conn, project, req.now - days * 86400.0)
    return req.reply(MessageType.JOIN_OK, {"days": days, "jobs": found, "joins": False})
