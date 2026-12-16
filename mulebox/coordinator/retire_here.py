"""A retired project's files on the coordinator: its last snapshot and the kept files of its
jobs (design.md, Retired projects; M33.4), removed through safepath (staging.py, files.py).

Only what was really removed is recorded as freed (`snapshot_bytes`, `files`, `files_bytes` of
the retirement); what could not go stays in `left`, each with its reason, shown on the Retired
views and tried again by the coordinator's hourly tidy (daemon.py) while the project is still
retired.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.coordinator import files, retired
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store

_log = get_logger(__name__)
SNAPSHOT, KEPT = "last snapshot", "kept files"


def remove(staging: Staging, project: str, packs: list[str],
           snapshot: bool = True) -> dict[str, Any]:
    """Remove the snapshot (when asked and there is one) and `packs`: what went, and what is
    `left` with its reason."""
    gone: dict[str, Any] = {"files": [], "files_bytes": 0, "snapshot_bytes": 0, "left": []}
    size = staging.base_size(project) if snapshot else 0
    if size:
        try:
            staging.remove_base(project)
            gone["snapshot_bytes"] = size
        except (MuleboxError, OSError) as exc:
            _log.warning("retiring %s: could not remove its last snapshot: %s", project, exc)
            gone["left"].append({"what": SNAPSHOT, "error": str(exc)[:300]})
    for job_id in packs:
        size = files.pack_size(staging, job_id) or 0
        try:
            files.remove(staging, job_id)
        except (MuleboxError, OSError) as exc:
            _log.warning("retiring %s: could not remove kept files of %s: %s", project, job_id,
                         exc)
            gone["left"].append({"what": KEPT, "job_id": job_id, "error": str(exc)[:300]})
            continue
        gone["files"].append(job_id)
        gone["files_bytes"] += size
    return gone


def retry(store: Store, staging: Staging, now: float) -> int:
    """Try again what retirements in force left on the coordinator; how many have nothing
    left now. Each in a write of its own, so no job of the project is sent meanwhile."""
    with store.read() as conn:
        ids = [row[0] for row in conn.execute(
            "SELECT id FROM retirements WHERE ended_at IS NULL AND left_here != '[]'")]
    cleared = 0
    for retirement in ids:
        with store.write() as conn:
            row = retired.by_id(conn, retirement)
            if row is None or row["ended_at"] is not None or not row["left_here"]:
                continue
            left = row["left_here"]
            gone = remove(staging, row["project"],
                          [e["job_id"] for e in left if e.get("what") == KEPT and e.get("job_id")],
                          snapshot=any(e.get("what") == SNAPSHOT for e in left))
            retired.removed_here(conn, retirement, gone)
            cleared += not gone["left"]
    if ids:
        _log.info("retired projects' files on the coordinator: %d of %d now removed at %.0f",
                  cleared, len(ids), now)
    return cleared
