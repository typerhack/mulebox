"""A running job's progress (common/progress.py), from the store: the worker's last reading of
its output, the test counts of the last passing run of the same job and command, and the usual
length of each stage (usual.py). A GitHub job in a slot is measured by its own steps instead
(`for_ci`, common/ci_progress.py).

`Teller` gives a `watch` stream a `progress` notice as the shown percentage passes each STEP, or
its source changes, so `mulebox wait` and `events` hear how far a job is without asking. It
reads the history once per stream, as it cannot change while the job runs.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import ci_progress, progress, progress_lines
from mulebox.common.status import ACTIVE
from mulebox.coordinator import ci_steps, usual
from mulebox.coordinator.queue import RUNNER_KIND

STEP = 10  # percent between two notices
LOOK_S = 3.0  # as stuck_notices.py: about as often as a worker reports
_LAST_PASS = ("SELECT tests FROM jobs WHERE project = ? AND job = ? AND kind = 'job' "
              "AND outcome = 'passed' AND reuses IS NULL AND argv = ? AND seq < ? "
              "AND tests LIKE '%\"runners\"%' AND scope IS NULL ORDER BY seq DESC LIMIT 1")


def last_counts(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any]:
    """`{runner: {"ran", "skipped"}}` of the last passing run of this job and command before it
    (test_proof.py keeps them), empty when there is none."""
    argv = json.dumps(job.get("argv"), sort_keys=True)
    row = conn.execute(_LAST_PASS, (job["project"], job["job"], argv, job["seq"])).fetchone()
    runners = (json.loads(row[0] or "{}").get("runners") if row else None) or {}
    return runners if isinstance(runners, dict) else {}


def history(conn: sqlite3.Connection, job: dict[str, Any],
            typical: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(the last pass's counts, the usual lengths) a job's progress is measured against."""
    return last_counts(conn, job), typical if typical is not None else usual.for_job(conn, job)


def of(job: dict[str, Any], rows: list[dict[str, Any]], now: float,
       known: tuple[dict[str, Any], dict[str, Any] | None]) -> dict[str, Any] | None:
    """The progress of an active agent job, None for any other or with nothing to go by."""
    if job.get("state") not in ACTIVE or job.get("kind") != "job":
        return None
    reading = progress_lines.clean((job.get("activity") or {}).get("progress"))
    return progress.estimate(reading, known[0], known[1], rows, now, count=True)


def counted(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any] | None:
    """`{"source", "runner", "done", "total"}` where a running agent job's own tests are counted
    against a total: the runner's own count of the whole run, or its last pass's; None with neither.
    For a desktop's bar (bar.py), which shows no estimate by stage, so no stage is read. Cargo's own
    count is not one: more test binaries may follow (common/progress.py, 3.)."""
    if not (job.get("activity") or {}).get("progress"):
        return None
    found = of(job, [], 0.0, (last_counts(conn, job), None))
    if found is None or not found.get("total") or (
            found["source"], found["runner"]) == ("counter", "cargo"):
        return None
    return {key: found[key] for key in ("source", "runner", "done", "total")}


def for_job(conn: sqlite3.Connection, job: dict[str, Any], rows: list[dict[str, Any]],
            now: float, typical: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if job.get("state") in ACTIVE and job.get("kind") == RUNNER_KIND:
        return for_ci(conn, job, ci_steps.for_job(conn, job["job_id"]), now)
    if job.get("state") not in ACTIVE or job.get("kind") != "job":
        return None
    return of(job, rows, now, history(conn, job, typical))


def for_ci(conn: sqlite3.Connection, job: dict[str, Any], rows: list[dict[str, Any]],
           now: float) -> dict[str, Any] | None:
    """The progress of a GitHub job holding a slot, from its steps (`rows`, ci_steps.for_job's);
    None when it is not running or nothing tells. The runner's test counter counts only while
    the step it read is still the last one."""
    if job.get("state") not in ACTIVE or not rows:
        return None
    report = job.get("activity") or {}
    last = rows[-1]
    same = last.get("finished_at") is None and report.get("step") == last.get("name")
    reading = progress_lines.clean(report.get("progress")) if same else None
    return ci_progress.estimate(reading, ci_steps.usual(conn, job), rows,
                                report.get("steps_total"), now)


class Teller:
    def __init__(self) -> None:
        self.known: tuple[dict[str, Any], dict[str, Any] | None] | None = None
        self.shown: tuple[str, int] | None = None
        self.number = 0
        self.looked_at: float | None = None

    def due(self, now: float) -> bool:
        """Whether to look again: about as often as a worker reports."""
        return self.looked_at is None or now - self.looked_at >= LOOK_S

    def notices(self, conn: sqlite3.Connection, job: dict[str, Any], rows: list[dict[str, Any]],
                now: float) -> list[tuple[str, dict[str, Any]]]:
        """[("progress", its body)] when it passed a STEP or changed source; usually none."""
        self.looked_at = now
        if job.get("kind") != "job":
            return []
        if self.known is None:
            self.known = history(conn, job)
        found = of(job, rows, now, self.known)
        if found is None or found["pct"] is None or found["pct"] < STEP:
            return []  # a count with no percentage is shown where asked, never announced
        shown = (found["source"], found["pct"] // STEP)
        if self.shown is not None and shown[0] == self.shown[0] and shown[1] <= self.shown[1]:
            return []
        self.shown, self.number = shown, self.number + 1
        return [("progress", {**found, "number": self.number})]
