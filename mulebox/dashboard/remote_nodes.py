"""What each of the owner's nodes in other places is on, for its line on the Remote access page
(M27.11; the lines board of docs/design-system/m27/route-map.html): whether it answers, and its
jobs with what moves through the relay for each, as home counts it: the snapshot going out
(coordinator/transfers.py, `to_nodes`) and the log coming in, by the file it is kept in. Files a
job keeps come home uncounted. The gateway says who is paired and let in (remote_api.py).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import far_nodes, transfers, workers
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import ACTIVE_STATES


def at_work(conn: sqlite3.Connection, staging: Staging, now: float) -> dict[str, dict[str, Any]]:
    """By node: `online`, `last_seen`, `slots` and `jobs` (`job_id`, `project`, `job`,
    `started_at`, `snapshot` and `log`: `{bytes, total?, quiet_s}`, null when none)."""
    far = far_nodes.allowed(conn)
    if not far:
        return {}
    found = {w["worker"]: {"online": workers.is_online(w, now), "last_seen": w["last_seen"],
                           "slots": w["slots"], "jobs": []}
             for w in workers.listing(conn) if w["worker"] in far}
    out = transfers.to_nodes(conn, now)
    marks = ", ".join("?" * len(ACTIVE_STATES))
    for row in conn.execute("SELECT job_id, project, job, worker, started_at FROM jobs WHERE "
                            f"state IN ({marks}) ORDER BY seq",
                            [state.value for state in ACTIVE_STATES]):
        if row["worker"] in found:
            job = {key: row[key] for key in ("job_id", "project", "job", "started_at")}
            found[row["worker"]]["jobs"].append({**job, "snapshot": out.get(row["job_id"]),
                                                 "log": _log(staging, row["job_id"], now)})
    return found


def _log(staging: Staging, job_id: str, now: float) -> dict[str, Any] | None:
    try:
        file = staging.log_path(job_id).stat()
    except OSError:
        return None  # nothing said yet
    if not file.st_size:
        return None
    return {"bytes": file.st_size, "quiet_s": round(max(0.0, now - file.st_mtime), 1)}
