"""How long an upgrade usually takes on a node (M32.4; design.md, An upgrade you can watch).

From that node's last passed upgrades that reported their steps: the median of each step, and of
the node's part as a whole, from its first step to its last. The dev machine's prepare and send
and the wait for the turn are left out: the wait depends on the jobs ahead, and the dev
machine's part on the dev machine. Of two middle runs the lower, as for a job (usual.py). With
none, None: the card and the terminal say there is no usual time yet.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from statistics import median_low
from typing import Any

from mulebox.common.status import PREPARE, SEND, UPGRADE_STEPS

RUNS = 10
UPGRADE_JOB = "upgrade"  # a restart row is an upgrade kind too, with another name
_ON_NODE = tuple(step for step in UPGRADE_STEPS if step not in (PREPARE, SEND))

_SQL = ("SELECT s.job_id, s.stage, s.started_at, s.finished_at FROM job_steps s "
        "WHERE s.finished_at IS NOT NULL AND s.job_id IN (SELECT j.job_id FROM jobs j "
        "WHERE j.kind = 'upgrade' AND j.job = ? AND j.pinned_worker = ? AND j.outcome = 'passed' "
        "AND j.seq < ? AND EXISTS (SELECT 1 FROM job_steps x WHERE x.job_id = j.job_id "
        "AND x.stage = 'install') ORDER BY j.seq DESC LIMIT ?)")


def for_upgrade(conn: sqlite3.Connection, job: dict[str, Any]) -> dict[str, Any] | None:
    """`{"runs": n, "job_s": seconds, "stages": {step: seconds}}` for an upgrade row, from the
    upgrades before it on its node, or None. Shaped as usual.usual, so readers need no new case."""
    if job.get("kind") != "upgrade" or job.get("job") != UPGRADE_JOB:
        return None
    runs: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in conn.execute(_SQL, (UPGRADE_JOB, job["pinned_worker"], job["seq"], RUNS)):
        if row["stage"] in _ON_NODE:
            runs[row["job_id"]].append(row)
    if not runs:
        return None
    whole, steps = [], defaultdict(list)
    for rows in runs.values():
        whole.append(max(r["finished_at"] for r in rows) - min(r["started_at"] for r in rows))
        for r in rows:
            steps[r["stage"]].append(r["finished_at"] - r["started_at"])
    return {"runs": len(runs), "job_s": round(median_low(whole), 3),
            "stages": {step: round(median_low(steps[step]), 3)
                       for step in UPGRADE_STEPS if step in steps}}
