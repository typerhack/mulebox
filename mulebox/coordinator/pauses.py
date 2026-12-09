"""Every pause in force, with who made it and why (design.md, Pauses say who and why).

One list for the dashboard and `mulebox queue`: a paused project, a draining machine, a paused
job. It shows a pause even when nothing waits behind it, so a pause is never silent.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator import pause_notes, project_pause, workers

_STEERABLE = ("uploading", "queued", "starting", "running")


def active(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """Each pause in force: kind, target, its note's by, why and at, and its end if it has one.
    What stops a whole node comes first."""
    found: list[dict[str, Any]] = whole_node(conn, now)
    notes = pause_notes.every(conn, "project")
    for project, until in sorted(project_pause.paused(conn, now).items()):
        found.append(_entry("project", project, notes.get(project), until))
    for worker in workers.listing(conn):
        if worker.get("draining"):
            found.append(_entry("machine", worker["worker"], worker.get("drain_note"), None))
    marks = ",".join("?" * len(_STEERABLE))
    rows = conn.execute(f"SELECT job_id, project, state FROM jobs WHERE paused = 1 "
                        f"AND state IN ({marks}) ORDER BY seq", _STEERABLE).fetchall()
    job_notes = pause_notes.every(conn, "job")
    for row in rows:
        found.append({**_entry("job", row["job_id"], job_notes.get(row["job_id"]), None),
                      "project": row["project"], "state": row["state"]})
    return found


def _entry(kind: str, target: str, note: dict[str, Any] | None,
           until: float | None) -> dict[str, Any]:
    note = note or {}
    return {"kind": kind, "target": target, "by": note.get("by") or {}, "why": note.get("why"),
            "at": note.get("at"), "until": until, "who": pause_notes.who(note or None)}


def whole_node(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """What stops a node, or every node, as an upgrade does: a drain for an upgrade, an upgrade
    waiting in line, a hold on a node. Each with who and why."""
    from mulebox.coordinator import holds, node_hold, upgrades  # these import the queue

    found: list[dict[str, Any]] = []
    if holds.draining(conn, now):
        until = conn.execute("SELECT value FROM meta WHERE key = 'drain'").fetchone()
        note = pause_notes.read(conn, "node", holds.EVERY_NODE)
        found.append({**_entry("node", holds.EVERY_NODE, note, float(until["value"])),
                      "why": (note or {}).get("why") or "an upgrade"})
    rows = conn.execute("SELECT * FROM jobs WHERE kind IN (?, ?) AND state IN (?, ?, ?) "
                        "ORDER BY seq", (upgrades.UPGRADE_KIND, node_hold.HOLD_KIND,
                                         "queued", "starting", "running")).fetchall()
    for row in rows:
        if row["kind"] == upgrades.UPGRADE_KIND:
            row = dict(row)  # argv is JSON in the table
            row["argv"] = json.loads(row["argv"] or "[]")
            restart = row["job"] == upgrades.RESTART_JOB
            found.append({"kind": "restart" if restart else "upgrade",
                          "target": row["pinned_worker"], "job_id": row["job_id"],
                          "state": row["state"], "by": {}, "who": row["client"],
                          "why": upgrades.what(row, whole=False), "at": row["created_at"], "until": None,
                          "jobs": len(upgrades.running_on(conn, row["pinned_worker"]))})
        else:
            note = pause_notes.read(conn, "hold", row["job_id"])
            entry = _entry("hold", row["pinned_worker"], note, None)
            found.append({**entry, "job_id": row["job_id"], "state": row["state"],
                          "who": entry["who"] if note else row["client"],
                          "holds": row["branch"], "at": entry["at"] or row["created_at"]})
    return found
