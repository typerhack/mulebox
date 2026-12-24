"""The `light` request: the owner's light jobs and each node's light place (docs/design.md, The
light place; M16.18; client/light_commands.py, dashboard/light_api.py).

Body: `action`, `read` when absent. `node` with `worker` and `on` turns a node's place on or off;
`add` and `remove` with `project`, `job`, `kind` and, for a GitHub run, `workflow` change the
list; `set` with `nodes` and `jobs` replaces both, refused when `base` (the `version` the change
was made from) is no longer the current one. Every change is kept with who made it. The reply
is always the whole view: `nodes`, the named `jobs` with what their runs say, the jobs that would
`fit`, the last `changes` and the rule (`need` runs under `cores`).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from statistics import median
from typing import Any

from mulebox.common.gate_files import GATE_JOB
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import (far_nodes, light_place, light_runs, light_state, light_words, retired,
                                 workers)
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict
from mulebox.coordinator.light_state import Name
from mulebox.coordinator.principal import origin

DAYS = 14  # how far back the jobs that would fit are looked for
WORTH_S = 60.0  # a shorter job holds a slot for too little to matter; the quick place is its
MAX_FITS, MAX_JOBS = 12, 200
ACTIONS = ("read", "node", "add", "remove", "set")
KINDS = ("job", "runner")
ANY_COMMAND = "run"  # `mulebox run`: another command each time, never one job


def version(chosen: dict[str, Any]) -> str:
    text = json.dumps([sorted(chosen["nodes"]), [list(j) for j in chosen["jobs"]]])
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _said(name: Name) -> dict[str, Any]:
    project, job, kind, workflow = name
    return {"project": project, "job": job, "kind": kind, "workflow": workflow or None}


def _name(entry: Any) -> Name:
    if not isinstance(entry, dict):
        raise BadRequest("each light job is an object with project, job and kind")
    kind = v.text(entry, "kind", "job")
    if kind not in KINDS:
        raise BadRequest(f"field 'kind' must be one of {', '.join(KINDS)}")
    workflow = v.text(entry, "workflow", None) or ""
    if kind == "runner" and not workflow:
        raise BadRequest("a GitHub job is named with its workflow")
    return v.text(entry, "project"), v.text(entry, "job"), kind, workflow if kind == "runner" else ""


def _recent(conn: sqlite3.Connection, now: float) -> dict[Name, dict[str, Any]]:
    """Each job that ran in the last DAYS: its latest passed run, the lengths and the time held."""
    found: dict[Name, dict[str, Any]] = {}
    for row in conn.execute(
            "SELECT seq, project, job, kind, workflow, argv, duration_s, finished_at FROM jobs "
            "WHERE state = 'finished' AND outcome = 'passed' AND kind IN ('job', 'runner') "
            "AND duration_s IS NOT NULL AND finished_at >= ? ORDER BY seq DESC", (now - DAYS * 86400,)):
        entry = found.setdefault(light_state.name_of(dict(row)), {
            "row": {**dict(row), "argv": json.loads(row["argv"]), "seq": row["seq"] + 1},
            "lengths": []})
        entry["lengths"].append(row["duration_s"])
    return found


def _facts(conn: sqlite3.Connection, name: Name, seen: dict[str, Any] | None) -> dict[str, Any]:
    """A job as the list shows it: its verdict in words, its usual length and the time it held."""
    if seen is None:
        return {**_said(name), "light": False, "code": "counting", "runs": 0,
                "need": light_runs.RUNS, "text": f"no passed run in the last {DAYS} days"}
    verdict = light_runs.judge(conn, seen["row"])
    return {**_said(name), **verdict, "text": light_words.verdict_text(verdict),
            "usual_s": median(seen["lengths"]), "passed": len(seen["lengths"]),
            "held_s": round(sum(seen["lengths"]), 1)}


def view(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    chosen = light_state.choices(conn)
    held, recent = light_state.places(conn), _recent(conn, now)
    gone = retired.names(conn)
    fits = []
    for name, seen in recent.items():
        if (name in chosen["jobs"] or name[0] in gone or name[1] in (ANY_COMMAND, GATE_JOB)
                or median(seen["lengths"]) < WORTH_S or (name[2] == "runner" and not name[3])):
            continue
        facts = _facts(conn, name, seen)
        if facts["light"] or (facts["code"] == "counting" and facts["runs"]):
            fits.append(facts)
    fits.sort(key=lambda f: (not f["light"], -f["held_s"]))
    far = far_nodes.allowed(conn)  # nodes in other places have none
    nodes = [{"name": w["worker"], "on": w["worker"] in chosen["nodes"],
              "can": w["worker"] not in far and light_place.can(set(w["capabilities"])),
              "job_id": (held.get(w["worker"]) or {}).get("job_id")} for w in workers.listing(conn)]
    return {"nodes": nodes, "jobs": [_facts(conn, name, recent.get(name)) for name in chosen["jobs"]],
            "fits": fits[:MAX_FITS], "changes": chosen["changes"], "version": version(chosen),
            "need": light_runs.RUNS, "cores": light_runs.CORES, "days": DAYS, "now": now}


def _node(conn: sqlite3.Connection, name: str, on: bool, nodes: list[str]) -> None:
    if not on or name in nodes:
        return
    known = workers.get(conn, name)
    if known is None:
        raise BadRequest(f"no node named {name!r} has connected", error_code="light.no_node")
    if name in far_nodes.allowed(conn):
        raise BadRequest(f"{name} is in another place, where no job runs beside the slots",
                         error_code="light.no_slices")
    if not light_place.can(set(known["capabilities"])):
        raise BadRequest(f"{name} cannot have a light place: its jobs do not run in slices of "
                         "their own", error_code="light.no_slices")


def _changed(conn: sqlite3.Connection, action: str, body: dict[str, Any],
             chosen: dict[str, Any]) -> tuple[list[str], list[Name]]:
    nodes, jobs = list(chosen["nodes"]), list(chosen["jobs"])
    if action == "node":
        name, on = v.text(body, "worker"), body.get("on")
        if not isinstance(on, bool):
            raise BadRequest("field 'on' must be true or false")
        _node(conn, name, on, nodes)
        return [n for n in nodes if n != name] + ([name] if on else []), jobs
    if action == "set":
        if "base" in body and body["base"] != version(chosen):
            raise Conflict("the light jobs changed meanwhile; look at them again",
                           error_code="light.changed")
        wanted, listed = v.strings(body, "nodes"), body.get("jobs")
        if not isinstance(listed, list) or len(listed) > MAX_JOBS:
            raise BadRequest(f"field 'jobs' must be a list of at most {MAX_JOBS}")
        for name in wanted:
            _node(conn, name, True, nodes)
        return wanted, list(dict.fromkeys(_name(entry) for entry in listed))
    name = _name(body)
    if action == "add" and name[1] == ANY_COMMAND and name[2] == "job":
        raise BadRequest("`mulebox run` is another command each time, so it cannot be named light; "
                         "give the command a name in .mulebox.yml", error_code="light.any_command")
    if action == "remove" and name not in jobs:
        raise BadRequest(f"{name[0]} {name[1]} is not named light", error_code="light.not_named")
    if len(jobs) >= MAX_JOBS and action == "add":
        raise BadRequest(f"at most {MAX_JOBS} light jobs")
    return nodes, [j for j in jobs if j != name] + ([name] if action == "add" else [])


def handle(req: Request) -> Message:
    action = v.text(req.body, "action", "read")
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    if action == "read":
        with req.store.read() as conn:
            return req.reply(MessageType.LIGHT_OK, view(conn, req.now))
    with req.store.write() as conn:
        chosen = light_state.choices(conn)
        nodes, jobs = _changed(conn, action, req.body, chosen)
        if set(nodes) != set(chosen["nodes"]) or jobs != chosen["jobs"]:
            by = req.body.get("by")
            light_state.save_choices(conn, nodes, jobs, {
                "at": req.now, "by": by if isinstance(by, dict) else None,
                "origin": origin(req.caller),
                "on": sorted(set(nodes) - set(chosen["nodes"])),
                "off": sorted(set(chosen["nodes"]) - set(nodes)),
                "added": [_said(j) for j in jobs if j not in chosen["jobs"]],
                "removed": [_said(j) for j in chosen["jobs"] if j not in jobs]})
        return req.reply(MessageType.LIGHT_OK, view(conn, req.now))
