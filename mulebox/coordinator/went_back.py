"""A job lost to an upgrade's way back (services/store_copy.py): when a failed trial put back the
store kept before it, a job sent during the trial is not in it, and its sender is told so rather
than that the job never existed (design.md, Upgrading the node from away, Always a way back)."""

from __future__ import annotations

import json
import sqlite3

from mulebox.common.ids import id_timestamp
from mulebox.coordinator.errors import NotFound

KEY = "went_back"  # services/store_copy.py WENT_BACK_KEY; read here with no import of it
LOST = ("the node went back to the version before after an upgrade that did not hold, and this "
        "job was sent during that upgrade's trial, so it is gone; send it again")


def lost_in_trial(conn: sqlite3.Connection, job_id: str) -> bool:
    """Whether `job_id` was made between the store's copy and its putting back."""
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (KEY,)).fetchone()
    if row is None:
        return False
    try:
        info = json.loads(row[0])
        made = id_timestamp(job_id).timestamp()
        return float(info.get("copied_at") or 0) <= made <= float(info["restored_at"])
    except (ValueError, KeyError, TypeError):
        return False


def no_job(conn: sqlite3.Connection, job_id: str) -> NotFound:
    """The `job.not_found` error for `job_id`, saying when the way back lost it."""
    why = f"no job {job_id}: {LOST}" if lost_in_trial(conn, job_id) else f"no job {job_id}"
    return NotFound(why, error_code="job.not_found")
