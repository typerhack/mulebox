"""Downloads while a job waits in line (docs/design.md, Downloads while a job waits in line; M16.22).

A slot is for work. A waiting job that may need a download (its compose images, or the project's
`download:` step) gets it first, on a node that said it can (`give`), at most the node's `downloads`
at a time and in line order. Until then that node's claim passes it over (`not_ready`) and takes the
next job that is ready, so nothing waits behind a download. A job that is done keeps its place and
counts for nothing here: the next one starts to download.

A compose job may have every image already, and must not wait for a download place to find out: while
the places are taken, CHECKS more jobs at a time are only looked at (`check`), and are ready when they lack nothing.

What is known is one JSON value in `meta`, job -> node -> state, since when, tries; entries of jobs
that left the line are dropped at the next write. Another node knows nothing of it: it may take the job.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from mulebox.common import compose, isolation
from mulebox.coordinator import line

KEY = "downloads_ahead"
TURN = "waiting"  # for its turn to download
CHECKING = "checking"  # whether it lacks anything
MORE = "more"  # what a worker says of one it looked at that does
DOWNLOADING, READY, FAILED = "downloading", "ready", "failed"  # failed: ready, it downloads in its slot
TRIES = 2
CHECKS = 2  # jobs looked at at a time, beside the downloads
SILENT_S = 60.0  # the node said nothing of a download this long: it is not going any more
Entry = dict[str, Any]


def needs(job: dict[str, Any]) -> bool:
    """Whether a job may have something to download before it starts. A rerun of a kept job has all;
    an isolated one runs nothing of its own outside its container, so it downloads in its slot."""
    kept = job.get("reuses") or {isolation.CAPABILITY, isolation.WALLED} & set(job.get("needs") or ())
    return job["kind"] == "job" and not kept and bool(
        job.get("download") or compose.COMPOSE_FILES_KEY in (job.get("env") or {}))


def read(conn: sqlite3.Connection) -> dict[str, Entry]:
    """What is known of the jobs still in line."""
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (KEY,)).fetchone()
    try:
        found = json.loads(row[0]) if row is not None else {}
    except ValueError:
        found = {}
    found = {k: v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}
    if not found:
        return {}
    waiting = {row[0] for row in conn.execute(
        f"SELECT job_id FROM jobs WHERE state = 'queued' AND cancel_requested = 0 "
        f"AND job_id IN ({', '.join('?' * len(found))})", tuple(found))}
    return {job_id: entry for job_id, entry in found.items() if job_id in waiting}


def _write(conn: sqlite3.Connection, state: dict[str, Entry]) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (KEY, json.dumps(state, sort_keys=True)))


def _going(entry: Entry | None, now: float, states: tuple[str, ...] = (DOWNLOADING,)) -> bool:
    return (entry is not None and entry.get("state") in states
            and now - (entry.get("heard") or 0) < SILENT_S)


def _busy(entry: Entry | None, now: float) -> bool:
    return _going(entry, now, (DOWNLOADING, CHECKING))


def _on(state: dict[str, Entry], worker: str) -> list[Entry]:
    return [nodes[worker] for nodes in state.values() if worker in nodes]


def fetching(conn: sqlite3.Connection, worker: str, job: dict[str, Any], now: float) -> bool:
    """Whether `worker` may read the job's files now: it was told to download for it, says it still
    does, and the job is not another node's."""
    return (job["pinned_worker"] in (None, worker)
            and _busy(read(conn).get(job["job_id"], {}).get(worker), now))


def not_ready(state: dict[str, Entry], worker: str, job: dict[str, Any]) -> bool:
    """Whether `worker`, which downloads ahead, must pass `job` over for now."""
    entry = state.get(job["job_id"], {}).get(worker) or {}
    return needs(job) and entry.get("state") not in (READY, FAILED)


def passed_over(state: dict[str, Entry], worker: str, job: dict[str, Any], now: float) -> bool:
    """`not_ready` for a caller that cannot tell whether `worker` downloads ahead: only while it does."""
    return any(_busy(entry, now) for entry in _on(state, worker)) and not_ready(state, worker, job)


def offered(conn: sqlite3.Connection, worker: str, now: float) -> dict[str, bool]:
    """For a claim's reply: this coordinator hands out downloads (`ahead`), and one waits
    (`ahead_now`), so the worker asks at once instead of at its next turn."""
    state = read(conn)
    waits = any(needs(job) and not_ready(state, worker, job)
                and not _busy(state.get(job["job_id"], {}).get(worker), now)
                for job in line.read(conn, now).rows)
    return {"ahead": True, **({"ahead_now": True} if waits else {})}


def heard(conn: sqlite3.Connection, worker: str, going: dict[str, Any], done: dict[str, Any],
          now: float) -> list[str]:
    """What `worker` says of its downloads: `going` still (job -> its reading, common/download_watch.py),
    `done` (job -> whether it worked, or MORE: only looked at, and it lacks something). The ones it
    must stop: their job left the line, is paused, or is another node's to download."""
    state = read(conn)
    before = json.dumps(state, sort_keys=True)
    for job_id, worked in done.items():
        entry = state.get(job_id, {}).get(worker) or {}
        if entry.get("state") not in (DOWNLOADING, CHECKING):
            continue
        looked = entry["state"] == CHECKING
        now_is = READY if worked is True else FAILED if not looked and entry.get("tries", 1) >= TRIES else None
        state[job_id][worker] = {**entry, "state": now_is, "at": now, "download": None,
                                 "checked": looked or entry.get("checked", False)}
    stop = []
    for job_id, reading in going.items():
        entry = state.get(job_id, {}).get(worker) or {}
        if entry.get("state") not in (DOWNLOADING, CHECKING):
            stop.append(job_id)
        else:
            state[job_id][worker] = {**entry, "heard": now, "download": reading}
    if json.dumps(state, sort_keys=True) != before:
        _write(conn, state)
    return stop


def give(conn: sqlite3.Connection, worker: str, order: line.Line, limit: int,
         may_run: Callable[[dict[str, Any]], bool], now: float, ending: int = 0,
         fits: Callable[[dict[str, Any]], bool] = lambda job: True) -> list[tuple[dict[str, Any], bool]]:
    """The jobs `worker` starts on now, first in line first, each with whether it is only to be looked
    at: downloads within `limit` at a time, then the looks. `ending`: downloads it still stops, which hold
    their place. `may_run`: whether this node could run the job at all and it is not paused or held.
    `fits`: whether the reply still has room for it."""
    state = read(conn)
    here = _on(state, worker)
    room = limit - ending - sum(_going(entry, now) for entry in here)
    looks = CHECKS - sum(_going(entry, now, (CHECKING,)) for entry in here)
    given: list[tuple[dict[str, Any], bool]] = []
    for job in order.rows:
        if room <= 0 and looks <= 0:
            break
        nodes = state.get(job["job_id"], {})
        entry = nodes.get(worker) or {}
        if not needs(job) or not may_run(job) or not not_ready(state, worker, job):
            continue
        if any(_busy(other, now) for other in nodes.values()):
            continue  # here already, or on another node
        look = room <= 0
        if look and (looks <= 0 or job.get("download") or entry.get("checked")):
            continue  # a project's own step cannot be looked at, only run
        if not fits(job):
            break
        if look:
            looks -= 1
        else:
            room -= 1
        tries = entry.get("tries", 0) + (0 if look else 1)
        state[job["job_id"]] = {**nodes, worker: {
            "state": CHECKING if look else DOWNLOADING, "at": now, "heard": now,
            "tries": min(tries, TRIES), "checked": entry.get("checked", False)}}
        given.append((job, look))
    if given:
        _write(conn, state)
    return given


def dropped(conn: sqlite3.Connection, jobs: list[str]) -> None:
    """Forget the downloads of `jobs` (paused, held): each starts again when it may."""
    if jobs:
        _write(conn, {k: entry for k, entry in read(conn).items() if k not in jobs})


def restarted(conn: sqlite3.Connection, worker: str) -> None:
    """The worker started again: what it was downloading is not going any more."""
    state = read(conn)
    kept = {job_id: left for job_id, nodes in state.items()
            if (left := {node: entry for node, entry in nodes.items()
                         if node != worker or entry.get("state") not in (DOWNLOADING, CHECKING)})}
    if kept != state:
        _write(conn, kept)


TEXTS = {DOWNLOADING: "downloading, moves to a slot when ready", READY: "downloaded, ready for a slot",
         FAILED: "its download failed twice, so it downloads in its slot"}


def for_rows(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """What `queue`, `status` and the dashboard say of the waiting jobs among `rows`: `state`, `text`
    and, while it downloads, `download` (its reading) and `since`. Nothing where nothing is downloaded ahead."""
    state = read(conn)
    out: dict[str, dict[str, Any]] = {}
    for job in rows:
        if job["state"] != "queued" or not needs(job):
            continue
        known = {entry.get("state"): (node, entry)
                 for node, entry in state.get(job["job_id"], {}).items()}
        now = next((one for one in (READY, DOWNLOADING, FAILED) if one in known), None)
        if now is not None:
            node, entry = known[now]
            out[job["job_id"]] = {"state": now, "text": TEXTS[now], "worker": node,
                                  "since": entry.get("at"), "download": entry.get("download")
                                  if now == DOWNLOADING else None}
        elif any(entry.get("state") == DOWNLOADING for nodes in state.values() for entry in nodes.values()):
            out[job["job_id"]] = {"state": TURN, "text": "waits for its turn to download",
                                  "worker": None, "since": None, "download": None}
    return out


def brief(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """`for_rows` for a desktop's bar: `state` and `percent` of the file it downloads, null when not known."""
    out = {}
    for job_id, found in for_rows(conn, rows).items():
        got = found["download"] or {}
        done, total = got.get("done_bytes"), got.get("total_bytes")
        known = isinstance(done, (int, float)) and isinstance(total, (int, float)) and total > 0
        out[job_id] = {"state": found["state"],
                       "percent": max(0, min(100, int(100 * done / total))) if known else None}
    return out


def reason(conn: sqlite3.Connection, job: dict[str, Any]) -> str | None:
    """Why it waits (views.waiting_for): its download, or its turn for one."""
    found = for_rows(conn, [job]).get(job["job_id"])
    return found["text"] if found and found["state"] in (DOWNLOADING, TURN) else None
