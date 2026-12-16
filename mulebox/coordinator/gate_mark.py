"""Related or full, on a job's card, row and page (M33.12, design-system/m33/related-full.html,
option C): `scope` and `narrows` for a related run (common/related_jobs.py), never a pass of the
gate; `gate: true` for a full run of a project's gate job, the run whose pass CI asks about.

A gate job is one the node has seen as a gate: CI asked about it (gate_answers.py), or a related
run stands in for it (`narrows`). Only a run whose pass would count is marked, by passed.py's own
test: not one run from a stage, with fewer tests, as a shard, or with files left out.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator.passed import unverified

Gates = frozenset[tuple[str, str]]


def gates(conn: sqlite3.Connection) -> Gates:
    """Every (project, job) the node has seen as a gate."""
    rows = conn.execute("SELECT project, job FROM gate_answers UNION SELECT project, narrows "
                        "FROM jobs WHERE scope IS NOT NULL AND narrows IS NOT NULL").fetchall()
    return frozenset((row[0], row[1]) for row in rows)


def mark(job: dict[str, Any], seen: Gates) -> dict[str, Any]:
    if job.get("kind") != "job":
        return {}
    if job.get("scope"):
        return {"scope": job["scope"], **({"narrows": job["narrows"]} if job.get("narrows") else {})}
    if (job["project"], job["job"]) not in seen or unverified(job) is not None:
        return {}
    return {"gate": True}
