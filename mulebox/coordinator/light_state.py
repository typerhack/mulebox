"""What the light place keeps (docs/design.md, The light place; M16.18, M16.19): the exceptions a
person made and who is in a place now. Two JSON values in the coordinator's `meta` table, so no
schema change and an older coordinator put back by a failed upgrade reads its own store as before.

`light_exceptions`: `off` (nodes with no light place), `slots` (jobs that always take a slot:
project, job, kind and, for a GitHub run, its workflow) and the last `changes`, each with who made
it. Everything else is mulebox's own judgement of a job's past runs (light_runs.py).
`light_places`: `places` (node -> the job in its light place, with the attempt's start, the
memory it may hold and its usual length) and `left` (job -> why it counts as a slot now, for one
that stopped being light while it ran). A job in a place holds no slot (beside.py) until it is in
`left`. An entry of a job that ended or was started again means nothing and is dropped at the
next write.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator.store import ACTIVE_STATES

CHOICES_KEY, PLACES_KEY = "light_exceptions", "light_places"
MAX_CHANGES = 20
Name = tuple[str, str, str, str]  # project, job, kind, workflow ("" for an agent job)


def _read(conn: sqlite3.Connection, key: str) -> dict[str, Any]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    try:
        found = json.loads(row[0]) if row is not None else {}
    except ValueError:
        found = {}
    return found if isinstance(found, dict) else {}


def _write(conn: sqlite3.Connection, key: str, value: dict[str, Any]) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (key, json.dumps(value, sort_keys=True)))


def name_of(row: dict[str, Any]) -> Name:
    """What a job goes by here: a GitHub run's workflow is part of it, as two workflows of a
    repository can each have a job of one name."""
    runner = row["kind"] == "runner"
    return row["project"], row["job"], row["kind"], (row.get("workflow") or "") if runner else ""


def choices(conn: sqlite3.Connection) -> dict[str, Any]:
    """The exceptions: `off` (nodes), `slots` (`Name`s, in the order made) and `changes`."""
    found = _read(conn, CHOICES_KEY)
    slots = [tuple(entry) for entry in found.get("slots") or [] if isinstance(entry, list)
             and len(entry) == 4 and all(isinstance(part, str) for part in entry)]
    return {"off": [n for n in found.get("off") or [] if isinstance(n, str)], "slots": slots,
            "changes": [c for c in found.get("changes") or [] if isinstance(c, dict)]}


def save_choices(conn: sqlite3.Connection, off: list[str], slots: list[Name],
                 change: dict[str, Any]) -> None:
    kept = [change, *choices(conn)["changes"]][:MAX_CHANGES]
    _write(conn, CHOICES_KEY, {"off": sorted(set(off)), "slots": [list(j) for j in slots],
                               "changes": kept})


def may_be_light(row: dict[str, Any], slots: set[Name]) -> bool:
    """A job or GitHub run that nobody said always takes a slot, and that was not boosted: a
    boosted one is given a slot and the cores it was boosted for."""
    return row["kind"] in ("job", "runner") and not row.get("boost") and name_of(row) not in slots


def _live(conn: sqlite3.Connection) -> dict[str, dict[str, dict[str, Any]]]:
    """Both records, only for jobs still running in the attempt that took the place."""
    found = _read(conn, PLACES_KEY)
    places = {k: v for k, v in (found.get("places") or {}).items() if isinstance(v, dict)}
    left = {k: v for k, v in (found.get("left") or {}).items() if isinstance(v, dict)}
    ids = sorted({str(entry.get("job_id")) for entry in places.values()} | set(left))
    if not ids:
        return {"places": {}, "left": {}}
    marks = ", ".join("?" for _ in ACTIVE_STATES)
    rows = {row["job_id"]: (row["worker"], row["started_at"]) for row in conn.execute(
        f"SELECT job_id, worker, started_at FROM jobs WHERE state IN ({marks}) "
        f"AND job_id IN ({', '.join('?' * len(ids))})", (*(s.value for s in ACTIVE_STATES), *ids))}
    return {"places": {worker: entry for worker, entry in places.items()
                       if rows.get(str(entry.get("job_id"))) == (worker, entry.get("started_at"))},
            "left": {job_id: entry for job_id, entry in left.items()
                     if rows.get(job_id) == (entry.get("worker"), entry.get("started_at"))}}


def places(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Node -> the record of the job in its light place."""
    return _live(conn)["places"]


def placed(conn: sqlite3.Connection) -> set[str]:
    return {entry["job_id"] for entry in places(conn).values()}


def left(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Job -> why it stopped being light, for jobs still running."""
    return _live(conn)["left"]


def leavers(conn: sqlite3.Connection) -> dict[str, str]:
    """Node -> the job that left its light place and still runs: the place stays shut until it
    ends."""
    return {entry["worker"]: job_id for job_id, entry in left(conn).items()}


def memory(conn: sqlite3.Connection, worker: str) -> int:
    """What the job in `worker`'s light place may hold, 0 with none."""
    return int((places(conn).get(worker) or {}).get("memory") or 0)


def take(conn: sqlite3.Connection, job: dict[str, Any], verdict: dict[str, Any]) -> None:
    """`job`, just started on its node, holds that node's light place."""
    state = _live(conn)
    state["places"][job["worker"]] = {
        "job_id": job["job_id"], "started_at": job["started_at"],
        "memory": verdict.get("memory"), "usual_s": verdict.get("longest_s")}
    _write(conn, PLACES_KEY, state)


def note(conn: sqlite3.Connection, job: dict[str, Any], **facts: Any) -> None:
    """More about the job in its node's place, kept until it leaves."""
    state = _live(conn)
    if (state["places"].get(job["worker"]) or {}).get("job_id") == job["job_id"]:
        state["places"][job["worker"]].update(facts)
        _write(conn, PLACES_KEY, state)


def leave(conn: sqlite3.Connection, job: dict[str, Any], why: dict[str, Any]) -> None:
    """`job` keeps running and counts as a slot from now on."""
    state = _live(conn)
    entry = state["places"].pop(job["worker"], None)
    if entry is not None:
        state["left"][job["job_id"]] = {**why, "worker": job["worker"],
                                        "started_at": entry["started_at"]}
        _write(conn, PLACES_KEY, state)
