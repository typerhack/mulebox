"""The quick lane of the line (docs/design.md, Order modes and the quick lane; M16.11).

A waiting agent job or GitHub run is quick when it has at least `usual.MIN_RUNS` past passed runs
and the longest of its recent ones (usual.recent: the last 20) is under the limit, 60 s by
default. Never a row with no history, an upgrade or a hold. Quick rows go ahead of the long rows
of their level (line.py), but a long row is passed once only, an upgrade or a hold of the node
included (with aging off, a stream of quick jobs would otherwise keep it waiting for good): when a quick row starts in a slot a
long row ahead of it by the rest of the order could have taken, that long row is marked passed
and goes ahead of the quick rows from then on, so the next free slot is its.

What the lane keeps is one JSON value in the coordinator's `meta` table, like the rules, read and
written in the transaction that starts a job: `passed` (long job -> the quick job that passed it)
and `places` (node -> the job in its quick place and when that attempt started, quick_place.py).
No schema change; an entry for a row that left the line, or a job that ended or was started again
(a retry), means nothing and is dropped at the next write.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.coordinator import usual
from mulebox.coordinator.line_rules import Rules
from mulebox.coordinator.store import ACTIVE_STATES

STATE_KEY = "quick_lane"
KINDS = ("job", "runner")  # what can be quick: agent jobs and GitHub runs' slots
PASSED, QUICK, LONG = 0, 1, 2  # a row's lane, first to last within its level


@dataclass(frozen=True)
class Lane:
    """The lane as one reading of the line sees it."""

    limit_s: int
    runs: dict[str, list[float]] = field(default_factory=dict)
    passed: frozenset[str] = frozenset()

    def quick(self, row: dict[str, Any]) -> bool:
        known = self.runs.get(row["job_id"]) or []
        return (row["kind"] in KINDS and named(row) and len(known) >= usual.MIN_RUNS
                and max(known) < self.limit_s)

    def rank(self, row: dict[str, Any]) -> int:
        if row["job_id"] in self.passed:
            return PASSED
        return QUICK if self.quick(row) else LONG

    def facts(self, row: dict[str, Any]) -> dict[str, Any]:
        """For `order`: whether the row is quick or was passed, with what it is judged on."""
        known = self.runs.get(row["job_id"]) or []
        out: dict[str, Any] = {"quick": self.quick(row), "passed": row["job_id"] in self.passed,
                               "runs": len(known), "limit_s": self.limit_s}
        if not named(row):
            out["workflow_unknown"] = True
        if known:
            out["longest_s"] = max(known)
        return out


def named(row: dict[str, Any]) -> bool:
    """A GitHub run's slot whose runner's hook named its workflow (1.17.1 on). Without a name,
    the runs of every workflow of a repository and job would count as one, so it is never
    quick."""
    return row["kind"] != "runner" or bool(row.get("workflow"))


def read(conn: sqlite3.Connection, rows: list[dict[str, Any]], rules: Rules) -> Lane:
    """The lane for these queued rows under `rules` (in force, with the lane on)."""
    passed = set(_state(conn)["passed"]) & {row["job_id"] for row in rows}
    return Lane(rules.quick_limit_s, usual.recent(conn, rows), frozenset(passed))


def preview(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What each waiting agent job or GitHub run would be judged on, whatever the limit and
    whether the lane is on: `runs`, `longest_s` (None with no history) and `can` (false for a
    run whose runner names no workflow, never quick). The dashboard's Order window counts from
    it how many are quick under a limit before it is saved."""
    kinds = [row for row in rows if row["kind"] in KINDS]
    known = usual.recent(conn, kinds)
    return [{"runs": len(runs := known.get(row["job_id"]) or []),
             "longest_s": max(runs) if runs else None, "can": named(row)} for row in kinds]


def _state(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (STATE_KEY,)).fetchone()
    try:
        found = json.loads(row["value"]) if row is not None else {}
    except ValueError:
        found = {}
    found = found if isinstance(found, dict) else {}
    passed = {k: v for k, v in (found.get("passed") or {}).items()
              if isinstance(k, str) and isinstance(v, str)}
    places = {k: v for k, v in (found.get("places") or {}).items()
              if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("job_id"), str)
              and isinstance(v.get("started_at"), (int, float))}
    return {"passed": passed, "places": places}


def _write(conn: sqlite3.Connection, state: dict[str, dict[str, Any]]) -> None:
    if not state["passed"] and not state["places"]:
        conn.execute("DELETE FROM meta WHERE key = ?", (STATE_KEY,))
        return
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (STATE_KEY, json.dumps(state, sort_keys=True)))


def _live(conn: sqlite3.Connection, held: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Node -> job for the places whose job still runs there, in the attempt that took it: the
    same job back in line (health.py's retry) and started again, on this node or another, is
    not in the place any more."""
    ids = sorted({entry["job_id"] for entry in held.values()})
    if not ids:
        return {}
    marks = ", ".join("?" for _ in ACTIVE_STATES)
    rows = {row["job_id"]: row for row in conn.execute(
        f"SELECT job_id, worker, started_at FROM jobs WHERE state IN ({marks}) "
        f"AND job_id IN ({', '.join('?' * len(ids))})",
        (*(s.value for s in ACTIVE_STATES), *ids))}
    return {worker: entry["job_id"] for worker, entry in held.items()
            if (row := rows.get(entry["job_id"])) is not None and row["worker"] == worker
            and row["started_at"] == entry["started_at"]}


def mark_passed(conn: sqlite3.Connection, rows: list[dict[str, Any]], by: str) -> None:
    """These long rows were passed by `by`, which started in a slot ahead of them. Marks of
    rows that left the line are dropped."""
    if not rows:
        return
    passed = {**_state(conn)["passed"], **{row["job_id"]: by for row in rows}}
    keep = {row[0] for row in conn.execute(
        f"SELECT job_id FROM jobs WHERE state = ? AND job_id IN ({', '.join('?' * len(passed))})",
        (JobState.QUEUED.value, *passed))}
    state = _state(conn)
    state["passed"] = {k: v for k, v in passed.items() if k in keep}
    _write(conn, state)


def places(conn: sqlite3.Connection) -> dict[str, str]:
    """Node -> the job in its quick place, for the jobs still running there."""
    return _live(conn, _state(conn)["places"])


def placed(conn: sqlite3.Connection) -> set[str]:
    """The jobs in a quick place: they hold no slot (queue.py, sizes.py)."""
    return set(places(conn).values())


def take_place(conn: sqlite3.Connection, job: dict[str, Any]) -> None:
    """`job`, just started on its node, holds that node's place; a record of a job that left
    it is dropped."""
    state = _state(conn)
    live = _live(conn, state["places"])
    state["places"] = {worker: entry for worker, entry in state["places"].items()
                       if worker in live}
    state["places"][job["worker"]] = {"job_id": job["job_id"], "started_at": job["started_at"]}
    _write(conn, state)
