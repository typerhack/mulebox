"""What holds a project from retiring, and what retiring it would free (design.md, Retired
projects; M33.4).

`blockers` is read in the write transaction that takes the retirement (retire_api.py), so no
job of the project can arrive between the check and the record. Names are compared case-folded:
on a case-insensitive disk (a Mac's) `Example` and `example` share their folders, so one is not
retired while the other has a job not finished or a cleanup under way. A twin with only
history is no reason: retiring one frees the shared folders for both, and the preview names the
twins (`twins`). `preview` is what the
confirmation shows: per node, from its last storage report (worker/storage_report.py), the
project's home, branch folders and own package caches; on the coordinator its last snapshot and
the kept files of its jobs. What stays is said too: the job history, Docker images (the owner's
decision, 2026-12-16: mulebox cannot prove an image is one project's own) and the shared
folders (browsers, toolchains).
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.common.retire_feature import CAPABILITY
from mulebox.coordinator import files, holds, kept, project_pause, storage, workers
from mulebox.coordinator.staging import Staging


def _clock(when: float) -> str:
    return time.strftime("%H:%M", time.localtime(when))


def twins(conn: sqlite3.Connection, project: str) -> list[str]:
    """Other projects whose name differs only in case and that are not retired: on a
    case-insensitive disk their folders are the same, and retiring one frees them for both."""
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT project FROM jobs WHERE lower(project) = lower(?) AND project != ? "
        "AND project NOT IN (SELECT project FROM retirements WHERE ended_at IS NULL) "
        "ORDER BY project", (project, project))]


def _twin_cleaning(conn: sqlite3.Connection, project: str) -> list[str]:
    """Names differing only in case whose cleanup a node has under way."""
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT r.project FROM retire_cleanups c JOIN retirements r ON r.id = "
        "c.retirement WHERE lower(r.project) = lower(?) AND r.project != ? AND c.state IN "
        "('handed', 'running') ORDER BY r.project", (project, project))]


def blockers(conn: sqlite3.Connection, project: str, now: float) -> list[str]:
    """Why `project` may not retire now; empty when it may."""
    found = [f"{other}, which shares its folders on a case-insensitive disk (a Mac's), is being "
             "removed on a node; try again after it" for other in _twin_cleaning(conn, project)]
    rows = conn.execute("SELECT job_id, state, kind, paused FROM jobs WHERE lower(project) = "
                        "lower(?) AND state != ? ORDER BY seq LIMIT 3",
                        (project, JobState.FINISHED.value)).fetchall()
    for row in rows:
        what = "GitHub run" if row["kind"] == "runner" else row["kind"]
        how = ("paused" if row["paused"] else "waiting" if row["state"] in ("queued", "uploading")
               else "running")
        found.append(f"its {what} {row['job_id']} is {how}; retire it once that ended")
    if (until := project_pause.paused(conn, now).get(project)) is not None:
        found.append(f"the project is paused until {_clock(until)}; resume it first")
    if project in holds.held(conn, now):
        found.append("its folders are being removed (project reset); try again after it")
    if any(mark["project"] == project for mark in storage.keeps(conn)):
        found.append("you keep it on Storage (the pin); stop keeping it first")
    jobs = {row[0] for row in conn.execute("SELECT job_id FROM jobs WHERE project = ?",
                                           (project,))}
    for job_id, (node, entry) in sorted(kept.every(conn, now).items()):
        if job_id in jobs:
            found.append(f"its failed job {job_id} is kept on {node} for a rerun until "
                         f"{_clock(entry['until'])}")
    return found


def kept_files(conn: sqlite3.Connection, staging: Staging, project: str) -> list[tuple[str, int]]:
    """(job id, bytes) of each kept-files pack of the project's jobs still on the coordinator."""
    jobs = {row[0] for row in conn.execute("SELECT job_id FROM jobs WHERE project = ? AND "
                                           "keep_files != '[]'", (project,))}
    found = []
    for job_id in files.job_ids(staging):
        if job_id in jobs:
            found.append((job_id, files.pack_size(staging, job_id) or 0))
    return found


def _node(row: dict[str, Any], project: str, now: float) -> dict[str, Any]:
    text = row.get("storage")
    report = json.loads(text) if isinstance(text, str) and text else {}
    entry = next((p for p in report.get("projects") or () if isinstance(p, dict)
                  and p.get("project") == project), None)
    folders = [f for f in (entry or {}).get("folders") or () if isinstance(f, dict)]
    home, caches = int((entry or {}).get("home") or 0), int((entry or {}).get("caches") or 0)
    size = home + caches + sum(int(f.get("size") or 0) for f in folders)
    return {"node": row["worker"], "online": workers.is_online(row, now),
            "supported": CAPABILITY in (row.get("capabilities") or ()),
            "bytes": size if report else None, "folders": len(folders), "caches": caches}


def preview(conn: sqlite3.Connection, staging: Staging, project: str,
            now: float) -> dict[str, Any]:
    """What retiring `project` would remove and keep, and what holds it now."""
    stored = {row["worker"]: row["storage"] for row in conn.execute(
        "SELECT worker, storage FROM workers")}
    nodes = [_node({**row, "storage": stored.get(row["worker"])}, project, now)
             for row in workers.listing(conn)]
    packs = kept_files(conn, staging, project)
    snapshot = staging.base_size(project)
    jobs = conn.execute("SELECT COUNT(*) FROM jobs WHERE project = ?", (project,)).fetchone()[0]
    shared = sorted({name for text in stored.values() if text
                     for name in (json.loads(text).get("shared") or {})})
    return {"project": project, "blockers": blockers(conn, project, now), "nodes": nodes,
            "twins": twins(conn, project),
            "snapshot_bytes": snapshot,
            "kept_files": {"jobs": len(packs), "bytes": sum(size for _, size in packs)},
            "total_bytes": (sum(n["bytes"] or 0 for n in nodes) + snapshot
                            + sum(size for _, size in packs)),
            "jobs": jobs, "stays": {"images": True, "shared": shared}}
