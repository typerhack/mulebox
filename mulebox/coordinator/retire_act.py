"""Retiring a project and bringing it back, for the request (retire_api.py) and for mulebox by
itself (retire_auto.py) (design.md, Retired projects; M33.4).

`retire` checks what holds the project, decides which kept files go and takes the retirement
in one write transaction (retire_checks.blockers, retired.take), plans each node's cleanup
(retire_cleanup.plan), records it in the steer log under `project:<name>` and, before that
write commits, removes the project's last snapshot and the kept files of its jobs on the
coordinator (retire_here.py; what could not go is recorded, not counted as freed, and tried
again). Each node removes its own files when it gets its order (worker/retire.py).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from mulebox.coordinator import retire_checks, retire_cleanup, retire_here, retired, steer_log
from mulebox.coordinator.errors import BadRequest, Conflict, NotFound
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store

TARGET = "project:"  # the steer log's target for a project's retirement


def describe(conn: sqlite3.Connection, row: dict[str, Any]) -> dict[str, Any]:
    """A retirement as the CLI and the dashboard show it: each node's cleanup, what was freed
    (done nodes and the coordinator's own), its jobs in the history."""
    nodes = retire_cleanup.of(conn, row["id"])
    here = int(row["snapshot_bytes"] or 0) + int(row["files_bytes"] or 0)
    jobs = conn.execute("SELECT COUNT(*) FROM jobs WHERE project = ?",
                        (row["project"],)).fetchone()[0]
    return {"id": row["id"], "project": row["project"], "why": row["why"], "by": row["by"],
            "origin": row["origin"], "at": row["at"], "ended_at": row["ended_at"],
            "ended_how": row["ended_how"], "ended_job": row["ended_job"],
            "ended_origin": row["ended_origin"], "jobs": jobs,
            "kept_files": {"jobs": len(row["files"]), "bytes": int(row["files_bytes"] or 0)},
            "snapshot_bytes": int(row["snapshot_bytes"] or 0), "left": row["left_here"],
            "freed": here + sum(n["freed"] or 0 for n in nodes if n["state"] == "done"),
            "nodes": nodes}


def known(conn: sqlite3.Connection, project: str) -> None:
    if conn.execute("SELECT 1 FROM jobs WHERE project = ? LIMIT 1", (project,)).fetchone() is None:
        raise NotFound(f"no project {project} has run on this node; `mulebox projects` lists them")


def may_retire(conn: sqlite3.Connection, project: str, now: float) -> None:
    """Raise unless `project` may retire now: known, not retired, nothing holding it."""
    known(conn, project)
    if retired.current(conn, project) is not None:
        raise Conflict(f"{project} is retired already", error_code="retire.already")
    if found := retire_checks.blockers(conn, project, now):
        raise BadRequest(f"{project} cannot retire now: {'; '.join(found)}",
                         error_code="retire.blocked")


def code_needed(project: str, packs: int) -> BadRequest:
    return BadRequest(f"retiring {project}, which removes the kept files of {packs} job(s), is "
                      "the user's call: kept files cannot be made again",
                      error_code="retire.code_needed")


def retire(store: Store, staging: Staging, project: str, now: float, *, why: str | None,
           by: Any, origin: str, files_confirmed: bool = True,
           still: Callable[[sqlite3.Connection, int], None] | None = None) -> dict[str, Any]:
    """Retire `project`, or raise: `retire.blocked` while anything holds it, Conflict when it is
    retired already, `retire.code_needed` when kept files would go and `files_confirmed` is
    false (a dev machine's key with no owner's code). `still(conn, packs)`, in the same write,
    raises when the caller's own reason no longer holds (retire_auto.py).

    What goes is decided once, in the retirement's own write, and removed there before it
    commits: no job of the project can be sent meanwhile, so a project brought back right after
    never loses a snapshot or files of its own (design.md, Retired projects)."""
    with store.write() as conn:
        may_retire(conn, project, now)
        packs = retire_checks.kept_files(conn, staging, project)
        if packs and not files_confirmed:
            raise code_needed(project, len(packs))
        if still is not None:
            still(conn, len(packs))
        gone = retire_here.remove(staging, project, [job_id for job_id, _ in packs])
        generation = retired.take(conn, project, why=why, by=by, origin=origin, now=now,
                                  files=gone["files"], files_bytes=gone["files_bytes"],
                                  snapshot_bytes=gone["snapshot_bytes"], left=gone["left"])
        retire_cleanup.plan(conn, generation, now)
        steer_log.record(conn, TARGET + project, "retire", origin, now,
                         {"generation": generation, **({"why": why} if why else {}),
                          **({"by": by} if isinstance(by, dict) and by else {})})
    with store.read() as conn:
        return describe(conn, retired.listing(conn, ended=True, project=project)[0])


def bring_back(store: Store, project: str, now: float, origin: str) -> dict[str, Any] | None:
    """End `project`'s retirement by hand; the retirement, or None when it was not retired."""
    with store.write() as conn:
        ended = retired.end(conn, project, now, how=retired.BY_HAND, origin=origin)
        if ended is None:
            return None
        steer_log.record(conn, TARGET + project, "unretire", origin, now,
                         {"generation": ended["id"]})
        return describe(conn, ended)
