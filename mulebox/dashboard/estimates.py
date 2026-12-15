"""A waiting row's start estimate for the dashboard (coordinator/start_estimate.py, M16.13; the
owner's pick, option A of docs/design-system/m16/start-estimate.html).

`status` and `queue` say seconds from now (`start_s`, `end_s`); the page gets times instead
(`start_at`, `end_at`, a choice's `start_at`), so a snapshot stays the same while nothing changes
and the page counts down by itself. The rest passes as the coordinator gives it: `none` (why no
start, such as paused), `unknown_ahead` (the jobs ahead with no usual length),
`choices` and `likely_cancelled`. A run likely cancelled also gets its limit (`limit_min`) and
when it was sent (`sent_at`), from which GitHub counts it, so the page says by how much.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import line, run_limits, start_estimate


def _timed(body: dict[str, Any], now: float) -> dict[str, Any]:
    out = {key: value for key, value in body.items() if key not in ("start_s", "end_s")}
    for seconds, at in (("start_s", "start_at"), ("end_s", "end_at")):
        if isinstance(body.get(seconds), (int, float)):
            out[at] = now + body[seconds]
    if body.get("choices"):
        out["choices"] = [{key: value for key, value in choice.items() if key != "start_s"}
                          | ({"start_at": now + choice["start_s"]}
                             if isinstance(choice.get("start_s"), (int, float)) else {})
                          for choice in body["choices"]]
    return out


def for_rows(conn: sqlite3.Connection, order: line.Line, now: float,
             cluster_slots: int) -> dict[str, dict[str, Any]]:
    """`estimate` of each waiting row, keyed by job id; nothing when it could not be made."""
    found = {job_id: _timed(body, now)
             for job_id, body in start_estimate.for_line(conn, order, now, cluster_slots).items()}
    for row in order.rows:
        body = found.get(row["job_id"])
        if body and body.get("likely_cancelled"):
            body.update(limit_min=run_limits.attach(conn, row).get(run_limits.KEY),
                        sent_at=row.get("created_at"))
    return found


def preview(conn: sqlite3.Connection, order: line.Line, job_id: str, place: int, now: float,
            cluster_slots: int) -> dict[str, dict[str, Any]] | None:
    """`for_rows` as if waiting `job_id` stood at `place` (1 the front) of the whole line, for a row
    held while it is dragged (M33.5); None when it is not in the line. Nothing is moved."""
    rows = [row for row in order.rows if row["job_id"] != job_id]
    moved = next((row for row in order.rows if row["job_id"] == job_id), None)
    if moved is None:
        return None
    rows.insert(min(max(place, 1), len(rows) + 1) - 1, moved)
    return for_rows(conn, line.Line(rows, order.why, order.pins, order.rules, order.lane, order.keys),
                    now, cluster_slots)
