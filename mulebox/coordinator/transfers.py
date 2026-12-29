"""Transfers through the relay as the node counts them (M27.21; design.md, Remote access through a
relay, Transfer progress).

A snapshot or delta a device sends (resume.py) and the files it fetches (files.py `send_from`)
each keep one row while they move: the job, `upload`, `delta` or `download`, the device, the bytes
the node holds (an upload: its partial file's length, so never what is still in a buffer on the
way) or has written (a download), the whole, the speed of the last WINDOW_S as the node measured
it, when it started and was last counted, how many times it resumed, and its state: `moving`,
`dropped` (the stream ended short; the device sends the rest when it is back) or `done`. A row is
written at most every EVERY_S while bytes come, and when its stream ends.

`live` gives the rows a reader may show, each with `quiet_s`, how long no byte came: moving or
dropped in the last KEPT_S (a stalled upload stays in sight, its quiet growing), done in the last
ENDED_S, so a row can say "sent" a moment before the job moves on. Rows older than KEEP_S are
removed when a transfer starts.

`relay_jobs` keeps which device sent a job through the relay (`mark_sent`, at submit), so the job
says "via relay" for good, also once its upload is over; it is never read from the job's walls.

A fetch is counted where it arrives: what the node writes goes into the gateway's and the relay's
buffers, so its own count says done while the device has a few percent (seen 2026-12-20). While
it fetches, the device tells the node what it has (`seen`, in its `status` requests, client/
node_count.py `telling`), kept in `relay_seen`; `live` gives that in place of the node's count,
and a fetch the node wrote whole stays moving until the device has it all.

Tables of their own, so the store keeps its schema version (job_marks.py says why).
"""

from __future__ import annotations

import sqlite3
import time
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mulebox.coordinator.store import Store

TABLE = """
CREATE TABLE IF NOT EXISTS relay_transfers (
    job_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    device TEXT,
    bytes INTEGER NOT NULL,
    total INTEGER,
    bytes_s REAL,
    started_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    resumes INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL,
    PRIMARY KEY (job_id, kind)
);
CREATE TABLE IF NOT EXISTS relay_seen (
    job_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    bytes INTEGER NOT NULL,
    bytes_s REAL,
    at REAL NOT NULL,
    PRIMARY KEY (job_id, kind)
);
CREATE TABLE IF NOT EXISTS relay_jobs (
    job_id TEXT PRIMARY KEY,
    device TEXT NOT NULL
)
"""
EVERY_S = 1.0
WINDOW_S = 20.0
KEPT_S = 600.0
ENDED_S = 10.0
KEEP_S = 86400.0
KINDS = ("upload", "delta", "download")
TO_NODE = "to-node"  # a snapshot on its way to a node in another place (M27.11): never on the job's
                     # card as its transfer, only on that node's line (`to_nodes`)


class Counter:
    """One stream's count, written to the store as it goes (module docstring)."""

    def __init__(self, store: "Store", job_id: str, kind: str, device: str | None,
                 total: int | None, start: int, clock: Callable[[], float] = time.time) -> None:
        self._store, self._job_id, self._kind, self._clock = store, job_id, kind, clock
        self.bytes, self._total = start, total
        self._written = clock()
        self._window: deque[tuple[float, int]] = deque([(self._written, start)])
        with store.write() as conn:
            conn.execute("DELETE FROM relay_transfers WHERE updated_at < ?",
                         (self._written - KEEP_S,))
            conn.execute(
                "INSERT INTO relay_transfers (job_id, kind, device, bytes, total, bytes_s, "
                "started_at, updated_at, resumes, state) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, 0, "
                "'moving') ON CONFLICT (job_id, kind) DO UPDATE SET bytes = excluded.bytes, "
                "total = excluded.total, updated_at = excluded.updated_at, bytes_s = NULL, "
                "state = 'moving', device = excluded.device, "
                "resumes = resumes + (excluded.bytes > 0)",
                (job_id, kind, device, start, total, self._written, self._written))

    def at(self, have: int) -> None:
        """The bytes there now; written once EVERY_S passed since the last write."""
        self.bytes = have
        now = self._clock()
        if now - self._written >= EVERY_S:
            self._write(now, "moving")

    def end(self) -> None:
        whole = self._total is not None and self.bytes >= self._total
        self._write(self._clock(), "done" if whole else "dropped")

    def speed(self) -> float | None:
        """Bytes a second over the last WINDOW_S; None until it spans a second."""
        (t0, b0), (t1, b1) = self._window[0], self._window[-1]
        return (b1 - b0) / (t1 - t0) if t1 - t0 >= 1.0 else None

    def _write(self, now: float, state: str) -> None:
        self._written = now
        self._window.append((now, self.bytes))
        while len(self._window) > 2 and now - self._window[1][0] >= WINDOW_S:
            self._window.popleft()  # the last reading before the window stays its start
        try:
            with self._store.write() as conn:
                conn.execute("UPDATE relay_transfers SET bytes = ?, bytes_s = ?, updated_at = ?, "
                             "state = ? WHERE job_id = ? AND kind = ?",
                             (self.bytes, self.speed(), now, state, self._job_id, self._kind))
        except sqlite3.Error:
            pass  # a count is a nicety: never the reason a transfer fails


def live(conn: sqlite3.Connection, now: float,
         job_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """The transfer worth showing of each job (the latest), by job id (module docstring)."""
    query = ("SELECT job_id, kind, device, bytes, total, bytes_s, started_at, updated_at, "
             "resumes, state FROM relay_transfers WHERE kind != 'to-node' AND ((state != 'done' AND updated_at >= ?) "
             "OR (state = 'done' AND updated_at >= ?) OR EXISTS (SELECT 1 FROM relay_seen s "
             "WHERE s.job_id = relay_transfers.job_id AND s.kind = relay_transfers.kind "
             "AND s.at >= ?))")
    args: list[Any] = [now - KEPT_S, now - ENDED_S, now - KEPT_S]
    if job_ids is not None:
        if not job_ids:
            return {}
        query += f" AND job_id IN ({', '.join('?' * len(job_ids))})"
        args += job_ids
    found: dict[str, dict[str, Any]] = {}
    told = {(job_id, kind): (done, speed, at) for job_id, kind, done, speed, at
            in conn.execute("SELECT job_id, kind, bytes, bytes_s, at FROM relay_seen "
                            "WHERE at >= ?", (now - KEPT_S,))}
    for row in conn.execute(query + " ORDER BY updated_at", args):
        job_id, kind, device, done, total, speed, started, updated, resumes, state = row
        if (job_id, kind) in told:  # where it arrives, the device's word (module docstring)
            done, speed, at = told[(job_id, kind)]
            updated = max(at, started)
            whole = total is not None and done >= total
            state = "done" if whole else "dropped" if state == "dropped" else "moving"
            if state == "done" and now - updated > ENDED_S:
                continue
        found[job_id] = {"kind": kind, "device": device, "bytes": done, "total": total,
                         "bytes_s": None if speed is None else round(speed),
                         "started_at": started, "updated_at": updated, "resumes": resumes,
                         "state": state, "quiet_s": round(max(0.0, now - updated), 1)}
    return found


def to_nodes(conn: sqlite3.Connection, now: float) -> dict[str, dict[str, Any]]:
    """The snapshots on their way to nodes in other places, by job id."""
    rows = conn.execute("SELECT job_id, bytes, total, updated_at FROM relay_transfers WHERE "
                        "kind = ? AND state = 'moving' AND updated_at >= ?",
                        (TO_NODE, now - KEPT_S))
    return {job_id: {"bytes": done, "total": total, "quiet_s": round(max(0.0, now - at), 1)}
            for job_id, done, total, at in rows}


def seen(conn: sqlite3.Connection, job_id: str, device: str | None, told: Any,
         now: float) -> None:
    """Keep what `device` says it has of its fetch of `job_id` (`{"kind": "download", "bytes",
    "bytes_s"}`), when that fetch is its own and the figure fits; anything else is left out
    without a word, as a count is a nicety."""
    if not isinstance(told, dict) or told.get("kind") != "download" or not device:
        return
    have, speed = told.get("bytes"), told.get("bytes_s")
    if not isinstance(have, int) or isinstance(have, bool) or have < 0:
        return
    row = conn.execute("SELECT device, total FROM relay_transfers WHERE job_id = ? AND kind = ?",
                       (job_id, "download")).fetchone()
    if row is None or row[0] != device or (row[1] is not None and have > row[1]):
        return
    rate = float(speed) if isinstance(speed, (int, float)) and not isinstance(speed, bool) \
        and 0 <= speed < 1e10 else None
    conn.execute("INSERT OR REPLACE INTO relay_seen (job_id, kind, bytes, bytes_s, at) "
                 "VALUES (?, 'download', ?, ?, ?)", (job_id, have, rate, now))


def mark_sent(conn: sqlite3.Connection, job_id: str, device: str) -> None:
    """`job_id` came from `device` through the relay (at submit)."""
    conn.execute("INSERT OR REPLACE INTO relay_jobs (job_id, device) VALUES (?, ?)",
                 (job_id, device))


def sent_through(conn: sqlite3.Connection, job_ids: list[str]) -> dict[str, str]:
    """The device each of `job_ids` came from through the relay, for those that did."""
    if not job_ids:
        return {}
    marks = ", ".join("?" * len(job_ids))
    return dict(conn.execute(f"SELECT job_id, device FROM relay_jobs WHERE job_id IN ({marks})",
                             job_ids).fetchall())


def last_sent(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """When each device last sent a job of each project through the relay: `device`, `project`, `at`."""
    return conn.execute("SELECT r.device, j.project, MAX(j.created_at) AS at FROM relay_jobs r JOIN jobs j "
                        "ON j.job_id = r.job_id GROUP BY r.device, j.project").fetchall()


def mark_rows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    """`via_relay` on each of `rows` (job dicts) that came through the relay, in place."""
    through = sent_through(conn, [row["job_id"] for row in rows])
    for row in rows:
        if row["job_id"] in through:
            row["via_relay"] = through[row["job_id"]]


def fields(job_id: str, moving: dict[str, dict[str, Any]],
           through: dict[str, str]) -> dict[str, Any]:
    """`transfer` and `via_relay` of one job, for its status and its queue row; nothing when
    neither holds."""
    return {**({"transfer": moving[job_id]} if job_id in moving else {}),
            **({"via_relay": through[job_id]} if job_id in through else {})}


def status_field(conn: sqlite3.Connection, job_id: str, now: float) -> dict[str, Any]:
    """`transfer` and `via_relay` for `status`."""
    return fields(job_id, live(conn, now, [job_id]), sent_through(conn, [job_id]))
