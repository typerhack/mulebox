"""Transfers through the relay as the node counts them (M27.21, part 2; design.md, Remote access
through a relay, Transfer progress).

A snapshot or delta a device sends (resume.py) and the files it fetches (files.py `send_from`)
each keep one row while they move: the job, `upload`, `delta` or `download`, the device, the bytes
the node holds (an upload: its partial file's length, so never what is still in a buffer on the
way) or has written (a download), the whole, when it started and was last counted, and how many
times it resumed. A row is written at most every EVERY_S, and when its stream ends.

`live` gives the rows a reader may show: moving (counted in the last FRESH_S) or ended in the last
ENDED_S, so a card can say "sent" a moment before the job moves on. Rows older than KEEP_S are
removed when a transfer starts.

A table of its own, so the store keeps its schema version (job_marks.py says why).
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mulebox.coordinator.store import Store

TABLE = """
CREATE TABLE IF NOT EXISTS transfers (
    job_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    device TEXT,
    bytes INTEGER NOT NULL,
    total INTEGER,
    started_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    resumes INTEGER NOT NULL DEFAULT 0,
    ended_at REAL,
    PRIMARY KEY (job_id, kind)
)
"""
EVERY_S = 1.0
FRESH_S = 30.0
ENDED_S = 10.0
KEEP_S = 86400.0
KINDS = ("upload", "delta", "download")


class Counter:
    """One stream's count, written to the store as it goes (module docstring)."""

    def __init__(self, store: "Store", job_id: str, kind: str, device: str | None,
                 total: int | None, start: int, clock: Callable[[], float] = time.time) -> None:
        self._store, self._job_id, self._kind, self._clock = store, job_id, kind, clock
        self.bytes = start
        self._written = clock()
        with store.write() as conn:
            conn.execute("DELETE FROM transfers WHERE updated_at < ?", (self._written - KEEP_S,))
            conn.execute(
                "INSERT INTO transfers (job_id, kind, device, bytes, total, started_at, "
                "updated_at, resumes) VALUES (?, ?, ?, ?, ?, ?, ?, 0) "
                "ON CONFLICT (job_id, kind) DO UPDATE SET bytes = excluded.bytes, "
                "total = excluded.total, updated_at = excluded.updated_at, ended_at = NULL, "
                "device = excluded.device, resumes = resumes + (excluded.bytes > 0)",
                (job_id, kind, device, start, total, self._written, self._written))

    def at(self, have: int) -> None:
        """The bytes there now; written once EVERY_S passed since the last write."""
        self.bytes = have
        now = self._clock()
        if now - self._written >= EVERY_S:
            self._write(now, None)

    def end(self) -> None:
        now = self._clock()
        self._write(now, now)

    def _write(self, now: float, ended: float | None) -> None:
        self._written = now
        try:
            with self._store.write() as conn:
                conn.execute("UPDATE transfers SET bytes = ?, updated_at = ?, ended_at = ? "
                             "WHERE job_id = ? AND kind = ?",
                             (self.bytes, now, ended, self._job_id, self._kind))
        except sqlite3.Error:
            pass  # a count is a nicety: never the reason a transfer fails


def live(conn: sqlite3.Connection, now: float,
         job_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """The transfer worth showing of each job (the latest), by job id (module docstring)."""
    query = ("SELECT job_id, kind, device, bytes, total, started_at, updated_at, resumes, "
             "ended_at FROM transfers WHERE (ended_at IS NULL AND updated_at >= ?) "
             "OR ended_at >= ?")
    args: list[Any] = [now - FRESH_S, now - ENDED_S]
    if job_ids is not None:
        if not job_ids:
            return {}
        query += f" AND job_id IN ({', '.join('?' * len(job_ids))})"
        args += job_ids
    found: dict[str, dict[str, Any]] = {}
    for row in conn.execute(query + " ORDER BY updated_at", args):
        job_id, kind, device, done, total, started, updated, resumes, ended = row
        found[job_id] = {"kind": kind, "device": device, "bytes": done, "total": total,
                         "started_at": started, "updated_at": updated, "resumes": resumes,
                         "state": "moving" if ended is None else "done"}
    return found


def status_field(conn: sqlite3.Connection, job_id: str, now: float) -> dict[str, Any]:
    """`transfer` for `status`, while one of the job moves or just ended; else nothing."""
    found = live(conn, now, [job_id]).get(job_id)
    return {"transfer": found} if found else {}
