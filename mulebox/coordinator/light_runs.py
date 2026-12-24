"""Whether a job's own past runs say it is light (docs/design.md, The light place; M16.18).

Light is a job that hardly uses the node: each of its last RUNS passed runs averaged under
CORES of a core over the time it was measured. A short burst is fine (the owner's words: a job
that uses less than one core must not hold a slot), so the average is judged, not the busiest
10 s. Each of those runs must have been measured whole (common/usage.py `whole`): a job whose
image Docker builds reads as asleep while the build keeps every core busy.

The runs looked at are those with the same command, as for its usual length (usual.py); for a
GitHub run, those of its repository, job and workflow. A job whose command changed starts again.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.usage import whole

RUNS = 5
CORES = 1.0
READING_S = 10.0  # one reading of a job's cores covers this long (worker/job_meter.py)
MIN_SAMPLES = 3  # fewer readings say little of an average
COVERED = 0.5  # of a run's length its readings must span: a meter restarted midway forgot the rest

# Only a job's newest LOOKED passed runs are read: every waiting job is judged, at every claim.
LOOKED = 60
_NEWEST = ("SELECT * FROM jobs WHERE project = ? AND job = ? AND seq < ? AND kind = '{kind}' "
           "AND outcome = 'passed' AND reuses IS NULL AND duration_s IS NOT NULL "
           f"ORDER BY seq DESC LIMIT {LOOKED}")
_JOB = (f"SELECT duration_s, usage FROM ({_NEWEST.format(kind='job')}) WHERE argv = ? "
        "ORDER BY seq DESC LIMIT ?")
_RUNNER = (f"SELECT duration_s, usage FROM ({_NEWEST.format(kind='runner')}) WHERE workflow IS ? "
           "ORDER BY seq DESC LIMIT ?")


def _run(row: sqlite3.Row) -> dict[str, Any]:
    """One past run: its average cores over the time measured, the most memory it held, whether
    it was measured whole and what was not seen."""
    try:
        usage = json.loads(row["usage"] or "{}")
    except ValueError:
        usage = {}
    samples = usage.get("samples") or 0
    known = samples >= MIN_SAMPLES and usage.get("peak_cores") is not None
    # Only readings that told the CPU used cover time; the first of a run has none before it, and
    # a worker before 1.178 does not count them.
    covering = usage.get("cpu_samples", samples - 1)
    span = min(row["duration_s"], covering * READING_S) if known else 0.0
    return {"duration_s": row["duration_s"], "unseen": usage.get("unseen"),
            "whole": whole(usage) and span >= COVERED * row["duration_s"],
            "cores": round(usage.get("cpu_s", 0.0) / span, 2) if span > 0 else None,
            "memory": usage.get("peak_memory")}


def past(conn: sqlite3.Connection, row: dict[str, Any]) -> list[dict[str, Any]]:
    """The last RUNS passed runs before `row`, the newest first."""
    runner = row["kind"] == "runner"
    same = row.get("workflow") if runner else json.dumps(row["argv"], sort_keys=True)
    return [_run(found) for found in conn.execute(
        _RUNNER if runner else _JOB, (row["project"], row["job"], row["seq"], same, RUNS))]


def _code(runs: list[dict[str, Any]]) -> str:
    """What is said of these runs: `light`, or the first thing that is not so."""
    if any(run["unseen"] for run in runs):
        return "unseen"  # Docker worked for it out of sight
    if any(run["cores"] is not None and run["cores"] >= CORES for run in runs):
        return "busy"
    good = [run for run in runs if run["whole"] and run["cores"] is not None
            and run["memory"] is not None]
    return "light" if len(good) == RUNS else "counting"


def judge(conn: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    """`light`, the `code` for it, and what it is judged on: `runs` measured whole of `need`, the
    highest average (`cores`), the most memory held, the longest run and what was `unseen`."""
    if row["kind"] == "runner" and not row.get("workflow"):
        return {"light": False, "code": "no_workflow", "runs": 0, "need": RUNS}
    runs = past(conn, row)
    code = _code(runs)
    cores = [run["cores"] for run in runs if run["cores"] is not None]
    held = [run["memory"] for run in runs if run["memory"] is not None]
    unseen = sorted({kind for run in runs for kind in run["unseen"] or ()})
    return {"light": code == "light", "code": code, "need": RUNS,
            "runs": sum(1 for run in runs if run["whole"] and run["cores"] is not None),
            "cores": max(cores, default=None), "memory": max(held, default=None),
            "longest_s": max((run["duration_s"] for run in runs), default=None),
            **({"unseen": unseen} if unseen else {})}


def heavy(usage: dict[str, Any], usual_s: float | None) -> dict[str, Any] | None:
    """Why a run in the light place is not light after all, or None. It has used more CPU than
    one core would over its usual length, which no light run does, or Docker works for it out of
    sight. A minute of one core is always allowed."""
    if usage.get("unseen"):
        return {"code": "unseen", "unseen": usage["unseen"]}
    allowed = CORES * max(60.0, usual_s or 0.0)
    if (usage.get("cpu_s") or 0.0) > allowed:
        return {"code": "busy", "cpu_s": usage["cpu_s"], "allowed_s": round(allowed)}
    return None
