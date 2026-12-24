"""The `ci_steps` table: a GitHub job's steps, one row each, as its runner's diary gives them
(runners/ci_steps.py), and how long each usually takes (docs/design.md, Progress, CI runs).

Kept apart from `job_steps`: that table's stages are mulebox's own names (status.STAGES), and
what reads it (the card's stage, the stuck verdict, the failed stage, the waterfall, `stage`
events) would take a GitHub step for one. A row is replaced whole by (job_id, seq), so a report
sent twice changes nothing. A reservation takes its rows while it runs and for LATE_LOG_S after
its release, as its last step's end is read then (reservations.py).

A name can repeat (two `Run actions/checkout`). Each stays a row of its own, and its usual
length is that of the same name at the same place among its namesakes: the second checkout is
compared with past second checkouts, not summed with the first, so the first one done counts as
done. The key is the name and that place joined by a newline (`key`), which no step's name holds:
the diary gives a name on one line, and `_row` turns any newline into a space. So a step really
named "Build (2)" is never taken for a second "Build". The name stays apart, for people.

Since schema 49 a row may also keep the step's `id:` (`step_id`), `asks` (1 when the job's
message gives it a script that runs `mulebox passed`) and, for a step the runner skipped on its
`if:`, that `condition` as written (runners/ci_steps.py), for what the node's
answer skipped (skip_proof.py, M34.8); NULL from an older worker, which sends neither. Since
schema 53 also `skipped_on`: the `id:` of the step whose yes alone made that condition false, ""
when the worker read the values and they do not show that, NULL when it sent no word.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from statistics import median_low
from typing import Any

from mulebox.coordinator import validate as v
from mulebox.coordinator.errors import BadRequest

TABLE = """
CREATE TABLE IF NOT EXISTS ci_steps (
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    name TEXT NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    result TEXT,
    PRIMARY KEY (job_id, seq)
)
"""
MAX_ROWS = 200  # in one report; a GitHub job has far fewer steps
MAX_NAME = 200  # as runners/diary.py MAX_STEP
MAX_STEP_ID = 100
MAX_CONDITION = 2000  # as runners/ci_steps.py MAX_CONDITION
RESULTS = frozenset({"passed", "failed", "cancelled", "skipped"})
RUNS = 20  # as usual.py: recent enough to follow a workflow as it changes
COLUMNS = ("seq", "name", "started_at", "finished_at", "result", "step_id", "asks", "condition",
           "skipped_on")
NEW_COLUMNS = ("ALTER TABLE ci_steps ADD COLUMN step_id TEXT",
               "ALTER TABLE ci_steps ADD COLUMN asks INTEGER",
               "ALTER TABLE ci_steps ADD COLUMN condition TEXT")  # migrate.py, 48 -> 49
SKIPPED_ON = ("ALTER TABLE ci_steps ADD COLUMN skipped_on TEXT",)  # 52 -> 53

_RECENT = ("SELECT j.job_id FROM jobs j WHERE j.project = ? AND j.job = ? AND j.kind = 'runner' "
           "AND j.outcome = 'passed' AND j.seq < ? "
           "AND EXISTS (SELECT 1 FROM ci_steps s WHERE s.job_id = j.job_id) "
           "ORDER BY j.seq DESC LIMIT ?")


def _row(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise BadRequest("every step must be an object")
    result = raw.get("result")
    if result is not None and result not in RESULTS:
        raise BadRequest(f"unknown step result {result!r}")
    return {"seq": v.integer(raw, "seq", low=0, high=MAX_ROWS - 1),
            "name": " ".join(v.text(raw, "stage").splitlines())[:MAX_NAME] or "a step",
            "started_at": v.number(raw, "started_at"),
            "finished_at": v.number(raw, "finished_at", None), "result": result,
            "step_id": _short(raw, "step_id", MAX_STEP_ID), "asks": 1 if raw.get("asks") is True else None,
            "condition": _short(raw, "condition", MAX_CONDITION),
            "skipped_on": _skipped_on(raw)}


def _short(raw: dict[str, Any], name: str, limit: int) -> str | None:
    """An optional text field on one line, cut at `limit`; None when absent."""
    value = v.text(raw, name, None)
    return " ".join(value.split())[:limit] or None if value is not None else None


def _skipped_on(raw: dict[str, Any]) -> str | None:
    """As `_short`, but "" is a word of its own: the worker looked and could not show it."""
    return "" if raw.get("skipped_on") == "" else _short(raw, "skipped_on", MAX_STEP_ID)


def rows_from(body: dict[str, Any]) -> list[dict[str, Any]]:
    """The checked `steps` of a runner reservation's report."""
    rows = body.get("steps")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise BadRequest(f"field 'steps' must be a list of at most {MAX_ROWS} rows")
    return [_row(raw) for raw in rows]


def save(conn: sqlite3.Connection, job_id: str, rows: list[dict[str, Any]]) -> None:
    marks = ", ".join("?" for _ in COLUMNS)
    conn.executemany(f"INSERT OR REPLACE INTO ci_steps (job_id, {', '.join(COLUMNS)}) "
                     f"VALUES (?, {marks})",
                     [(job_id, *(row[name] for name in COLUMNS)) for row in rows])


def for_job(conn: sqlite3.Connection, job_id: str) -> list[dict[str, Any]]:
    """A job's steps in the order they ran, each with its `key` (see the module's note) as
    `stage`, so common/progress.py reads them as it reads a job's stages."""
    cursor = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM ci_steps WHERE job_id = ? "
                          "ORDER BY seq", (job_id,))
    return keyed([dict(row) for row in cursor])


def key(name: str, n: int) -> str:
    """The `n`th step named `name` (from 1): unlike any name, as no name holds a newline."""
    return f"{name}\n{n}"


def keyed(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, int] = defaultdict(int)
    out = []
    for row in rows:
        seen[row["name"]] += 1
        out.append({**row, "stage": key(row["name"], seen[row["name"]])})
    return out


def usual(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any] | None:
    """`{"runs": n, "stages": {key: seconds}}` over the last RUNS passed runs of this repository
    and job before this one, in the order the newest of them ran its steps; None without any."""
    runs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sql = (f"SELECT job_id, {', '.join(COLUMNS)} FROM ci_steps WHERE job_id IN ({_RECENT}) "
           "ORDER BY job_id, seq")
    for row in conn.execute(sql, (job["project"], job["job"], job["seq"], RUNS)):
        runs[row["job_id"]].append(dict(row))
    if not runs:
        return None
    newest = [job_id for (job_id,) in conn.execute(_RECENT, (job["project"], job["job"],
                                                             job["seq"], RUNS))]
    lengths: dict[str, list[float]] = defaultdict(list)  # in the order first met, newest first
    for job_id in newest:
        for row in keyed(runs.get(job_id, [])):
            if row["finished_at"] is not None:
                lengths[row["stage"]].append(max(0.0, row["finished_at"] - row["started_at"]))
    return {"runs": len(runs),
            "stages": {key: round(median_low(found), 3) for key, found in lengths.items()}}
