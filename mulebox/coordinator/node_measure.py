"""Every node measured against one job, for whoever picks its node (design.md, Nodes in other places,
An agent may choose): `mulebox nodes`, the `placement` request's action `measure`.

Each node has the facts of `machines` (workers.report) and, for the job: its system, whether it is at
home, whether it can run the job now and if not why, its free slots, when the job would start there
as the line is, whether the branch's folder is there, and what the job usually takes there. `first`
marks the node the order of nodes would most likely give it: about, as every estimate is.
"""

from __future__ import annotations

import json
import math
import sqlite3
import statistics
from typing import Any

from mulebox.common.protocol import JobState
from mulebox.coordinator import (estimate_folder, far_nodes, groups, health, holds, line, needs,
                                 node_choice, node_hold, pause_notes, picks, placement,
                                 project_pause, run_limits, sizes, start_estimate, usual, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import Conflict

ASKED = "asked"  # the played row of a job not sent yet
RUNS = 5  # the newest passed runs on a node, for what the job takes there


def job_of(conn: sqlite3.Connection, req: Request) -> dict[str, Any] | None:
    """The job to measure: one that waits (`job_id`), or one as it would be sent; None for none."""
    body = req.body
    if body.get("job_id"):
        job = run_limits.attach(conn, st.require_job(conn, v.job_id(body)))
        if job["kind"] != "job" or job["state"] not in (JobState.UPLOADING, JobState.QUEUED):
            raise Conflict(f"job {job['job_id']} does not wait in line; nodes are measured for a "
                           "waiting job")
        return job
    project = v.text(body, "project", None)
    if not project:
        return None
    return {"job_id": ASKED, "kind": "job", "project": project, "job": v.text(body, "job"),
            "argv": v.strings(body, "argv", non_empty=True), "branch": v.text(body, "branch", None),
            "needs": needs.required(v.strings(body, "needs"), v.string_map(body, "env"),
                                    needs.asked_os(body)),
            "size": sizes.asked(body), "queued_at": req.now, "created_at": req.now,
            "seq": math.inf, "paused": 0, "boost": 0, "pinned_worker": None, "workflow": None,
            "group_id": None, "folder": None}


def measure(conn: sqlite3.Connection, job: dict[str, Any] | None, now: float,
            cluster_slots: int) -> dict[str, Any]:
    rows, far = workers.listing(conn), far_nodes.allowed(conn)
    out = []
    for row in rows:
        name = row["worker"]
        held = node_choice.room(conn, row)
        out.append({**workers.report(row, now), "node": name, "home": name not in far,
                    "system": placement.system_of(row), "free": max(0, held),
                    **({"projects": sorted(far[name])} if name in far else {})})
    if job is None:
        return {"nodes": out}
    fleet = {w["worker"] for w in far_nodes.for_project(conn, rows, job["project"])}
    starts = _starts(conn, job, [r["worker"] for r in rows], now, cluster_slots)
    warm = node_choice.branch_node(conn, job["project"], job["branch"])
    for row, entry in zip(rows, out):
        why = _why_not(conn, row, job, row["worker"] in fleet, now)
        entry["can_run"] = why is None
        if why is None and workers.is_dev(row):
            entry["only_on"] = True  # a node in dev mode takes a job sent with --on alone
        if why is not None:
            entry["why_not"] = why
        elif (start := starts.get(row["worker"])) is not None:
            entry["start_s"] = round(max(0.0, start - now))
        entry["warm"] = row["worker"] == warm
        if (length := _usual_there(conn, job, row["worker"])) is not None:
            entry["usual_s"] = length
    first = _first(conn, rows, out, frozenset(far), job)
    return {"nodes": [{**e, "first": e["node"] == first} for e in out],
            "job": {"project": job["project"], "name": job["job"],
                    **({} if job["job_id"] == ASKED else {"job_id": job["job_id"]})}}


def _why_not(conn: sqlite3.Connection, row: dict[str, Any], job: dict[str, Any], allowed: bool,
             now: float) -> str | None:
    """Why this node cannot take the job now, what no waiting changes first."""
    name = row["worker"]
    if not allowed:
        return f"project {job['project']} is not on its list"
    if missing := sorted(set(job["needs"]) - set(row["capabilities"])):
        return f"it lacks {', '.join(missing)}"
    if refused := sizes.refusal([row], job["needs"], job["size"], name):
        return refused.split(":")[0]
    if not workers.is_online(row, now):
        return "offline"
    if row.get("draining"):
        return ("paused " + pause_notes.describe(row["drain_note"]) if row.get("drain_note")
                else "paused")
    if not (health.may_take(job, row["version"]) and groups.may_take(job, row["version"])):
        return "its mulebox is too old for this job"
    if health.resting(row) or not set(job["needs"]) <= set(health.offers(row)):
        return health.reason([row], job["needs"]) or "resting"
    return node_hold.held_now(conn, name)


def _starts(conn: sqlite3.Connection, job: dict[str, Any], names: list[str], now: float,
            cluster_slots: int) -> dict[str, float | None]:
    """When the job would start on each node alone, at its place in line (a new one: the end)."""
    rows = [run_limits.attach(conn, row) for row in line.read(conn, now).rows]
    if all(row["job_id"] != job["job_id"] for row in rows):
        rows.append(job)
    nodes = start_estimate.read_nodes(conn, now, cluster_slots)
    folders = estimate_folder.read(conn, now)
    lengths = start_estimate.lengths_of(conn, [r for r in rows if r["job_id"] != ASKED])
    on_hold, paused = holds.held(conn, now), set(project_pause.paused(conn, now))
    rows = start_estimate.with_picks(conn, rows)
    return {name: start_estimate.by_time(
        nodes, [{**r, "pinned_worker": name} if r["job_id"] == job["job_id"] else r for r in rows],
        lengths, now, on_hold, paused, folders)[job["job_id"]].start for name in names}


def _usual_there(conn: sqlite3.Connection, job: dict[str, Any], worker: str) -> float | None:
    found = [row[0] for row in conn.execute(
        "SELECT duration_s FROM jobs WHERE kind = 'job' AND project = ? AND job = ? AND worker = ? "
        "AND outcome = 'passed' AND reuses IS NULL AND duration_s IS NOT NULL AND argv = ? "
        "ORDER BY seq DESC LIMIT ?", (job["project"], job["job"], worker,
                                      json.dumps(job["argv"], sort_keys=True), RUNS))]
    return round(statistics.median_low(found), 1) if len(found) >= usual.MIN_RUNS else None


def _first(conn: sqlite3.Connection, rows: list[dict[str, Any]], measured: list[dict[str, Any]],
           far: frozenset[str], job: dict[str, Any]) -> str | None:
    """The node the order would most likely give the job."""
    by_name = {e["node"]: e for e in measured if e["can_run"] and not e.get("only_on")}
    pick = picks.of(conn, [job["job_id"]]).get(job["job_id"])
    prefer = pick["node"] if pick and pick["state"] == picks.IN_FORCE else None
    found = placement.orders(conn, rows, far)
    steps = [(s, order.chosen) for order in found.values() for s in order.steps
             if s.worker in by_name]
    if not any(chosen for _, chosen in steps):  # equals at home: the soonest, then the branch's
        steps.sort(key=lambda s: (s[0].far, _bucket(by_name[s[0].worker]),
                                  not by_name[s[0].worker]["warm"], -by_name[s[0].worker]["free"]))
    names = [(s.worker, s.wait_s) for s, _ in steps]
    if prefer in by_name:
        names = [(prefer, 0.0)] + [(n, placement.FAR_WAIT_S if i == 0 else w) for i, (n, w) in
                                   enumerate(x for x in names if x[0] != prefer)]
    best: str | None = None
    for name, wait in names:
        if best is None or (_soon(by_name[best]) > wait
                            and _soon(by_name[name]) < _soon(by_name[best])):
            best = name
    return best


def _bucket(entry: dict[str, Any]) -> float:
    """Starts within the same half minute count as equal (inf // 30 is not a number)."""
    soon = _soon(entry)
    return soon if math.isinf(soon) else soon // 30


def _soon(entry: dict[str, Any]) -> float:
    return entry.get("start_s", math.inf) if entry.get("start_s") is not None else math.inf
