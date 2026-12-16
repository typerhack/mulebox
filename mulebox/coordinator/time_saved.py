"""Time saved, apart from job minutes (M34.6, design.md, Time saved): for the Statistics page
and `mulebox stats`. Nothing here is wall time that ran, so none of it joins stats.py's totals,
and the two kinds are never added into one figure.

- CI runs not run: every yes the node gave CI's question (gate_answers.py), one per GitHub run
  and job (a re-run asks again), each at the job's usual length when the yes was given
  (`usual_s`; an answer from before 1.131.0 kept none and takes the usual length today). A yes
  with no usual length at all is counted, with no time (`no_length`). Waits
  avoided are not counted.
- Related runs (`scope = 'related'`, M34.2): their own minutes, measured, beside an estimate of
  the full runs they stood in for, each at the full job's (`narrows`) usual length today, set
  against what those runs took (`estimated_s`). A related run whose full job has no usual length, or sent by a client too old to name it, gets
  no estimate (`no_estimate`). A related run that fell back to the full job is a full run, not
  counted here.

Only the Project filter applies: a run that never ran has no machine, source or kind.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import usual

# Every answer, oldest first: a re-run of the same GitHub run asks again and counts once, at
# the length its first yes kept.
_CI = ("SELECT seq, project, job, passed, usual_s, run_url FROM gate_answers "
       "WHERE asked_at >= ? AND asked_at < ? AND (? IS NULL OR project = ?) ORDER BY seq")
_RELATED = ("SELECT project, narrows, duration_s FROM jobs WHERE kind = 'job' AND scope = 'related' "
            "AND duration_s IS NOT NULL AND started_at >= ? AND started_at < ? "
            "AND (? IS NULL OR project = ?)")


def _runs(conn: sqlite3.Connection, start: float, end: float,
          project: str | None) -> list[dict[str, Any]]:
    """One entry per GitHub run and job (an answer with no run URL is its own): `yes` if any
    answer was, with the `usual_s` of the first yes."""
    runs: dict[tuple, dict[str, Any]] = {}
    today: dict[tuple[str, str], float | None] = {}
    for row in conn.execute(_CI, (start, end, project, project)):
        key = (row["project"], row["job"], row["run_url"] or row["seq"])
        run = runs.setdefault(key, {"project": row["project"], "job": row["job"], "yes": False,
                                    "usual_s": None})
        if row["passed"] and not run["yes"]:
            run["yes"], run["usual_s"] = True, row["usual_s"]
            if row["usual_s"] is None:  # an answer from before 1.131.0 kept none: today's
                job = (row["project"], row["job"])
                if job not in today:
                    typical = usual.usual(conn, *job)
                    today[job] = typical["job_s"] if typical else None
                run["usual_s"] = today[job]
    return list(runs.values())


def _ci(conn: sqlite3.Connection, start: float, end: float, project: str | None) -> dict[str, Any]:
    by: dict[tuple[str, str], dict[str, Any]] = {}
    for run in _runs(conn, start, end, project):
        entry = by.setdefault((run["project"], run["job"]), {
            "project": run["project"], "job": run["job"], "asked": 0, "yes": 0,
            "seconds": 0.0, "no_length": 0, "usual_s": None})
        entry["asked"] += 1
        if run["yes"]:
            entry["yes"] += 1
            if run["usual_s"] is None:
                entry["no_length"] += 1
            else:
                entry["seconds"] += run["usual_s"]
                entry["usual_s"] = run["usual_s"]  # the latest run's, as runs are oldest first
    rows = sorted(by.values(), key=lambda r: (-r["seconds"], -r["yes"], r["project"], r["job"]))
    for entry in rows:
        entry["seconds"] = round(entry["seconds"], 1)
    return {"asked": sum(r["asked"] for r in rows), "yes": sum(r["yes"] for r in rows),
            "seconds": round(sum(r["seconds"] for r in rows), 1),
            "no_length": sum(r["no_length"] for r in rows), "by": rows}


def _related(conn: sqlite3.Connection, start: float, end: float,
             project: str | None) -> dict[str, Any]:
    by: dict[tuple[str, str | None], dict[str, Any]] = {}
    lengths: dict[tuple[str, str], float | None] = {}
    for row in conn.execute(_RELATED, (start, end, project, project)):
        key = (row["project"], row["narrows"])
        entry = by.setdefault(key, {"project": row["project"], "narrows": row["narrows"],
                                    "runs": 0, "seconds": 0.0, "estimate_s": 0.0,
                                    "estimated_s": 0.0, "no_estimate": 0, "usual_s": None})
        entry["runs"] += 1
        entry["seconds"] += row["duration_s"]
        full = None
        if row["narrows"]:
            if key not in lengths:
                typical = usual.usual(conn, row["project"], row["narrows"])
                lengths[key] = typical["job_s"] if typical else None
            full = lengths[key]
        if full is None:
            entry["no_estimate"] += 1
        else:
            entry["estimate_s"] += full
            entry["estimated_s"] += row["duration_s"]  # what the runs with an estimate took
            entry["usual_s"] = full
    rows = sorted(by.values(), key=lambda r: (-r["estimate_s"], -r["runs"], r["project"]))
    for entry in rows:
        for name in ("seconds", "estimate_s", "estimated_s"):
            entry[name] = round(entry[name], 1)
    since = conn.execute("SELECT MIN(started_at) FROM jobs WHERE kind = 'job' AND scope = 'related'"
                         ).fetchone()[0]
    return {"runs": sum(r["runs"] for r in rows), "seconds": round(sum(r["seconds"] for r in rows), 1),
            "estimate_s": round(sum(r["estimate_s"] for r in rows), 1),
            "estimated_s": round(sum(r["estimated_s"] for r in rows), 1),
            "no_estimate": sum(r["no_estimate"] for r in rows), "since": since, "by": rows}


def summary(conn: sqlite3.Connection, start: float, end: float,
            project: str | None = None) -> dict[str, Any]:
    """`ci` and `related` in [start, end); `since`, when the node first answered CI, and
    `related.since`, when the first related run started."""
    since = conn.execute("SELECT MIN(asked_at) FROM gate_answers").fetchone()[0]
    return {"ci": _ci(conn, start, end, project), "related": _related(conn, start, end, project),
            "since": since}
