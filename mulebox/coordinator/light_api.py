"""The `light` request: which jobs are light, each node's light place and the exceptions a person
made (docs/design.md, The light place; M16.18; client/light_commands.py, dashboard/light_api.py).

Body: `action`, `read` when absent. `node` with `worker` and `on` turns a node's place on or off;
`slot` and `auto` with `project`, `job`, `kind` and, for a GitHub run, `workflow` make a job always
take a slot, or leave it to its own runs again; `set` with `off` (nodes) and `slots` (jobs)
replaces both lists, refused when `base` (the `version` the change was made from) is no longer the
current one. Every change is kept with who made it. The reply is always the whole view: `nodes`,
`off` as kept (also a node that cannot have the place now), the recent `jobs` with what their runs say (`slot`: one that always takes a slot), the last
`changes` and the rule (`need` runs under `cores`).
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

DAYS = 14  # how far back jobs are looked for
WORTH_S = 60.0  # a shorter job holds a slot for too little to matter; the quick place is its
MAX_SHOWN, MAX_JOBS = 40, 200
ACTIONS = ("read", "node", "slot", "auto", "set")
KINDS = ("job", "runner")
ANY_COMMAND = "run"  # `mulebox run`: another command each time, never one job


def version(chosen: dict[str, Any]) -> str:
    text = json.dumps([sorted(chosen["off"]), [list(j) for j in chosen["slots"]]])
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _said(name: Name) -> dict[str, Any]:
    project, job, kind, workflow = name
    return {"project": project, "job": job, "kind": kind, "workflow": workflow or None}


def _name(entry: Any) -> Name:
    if not isinstance(entry, dict):
        raise BadRequest("each job is an object with project, job and kind")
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


_ORDER = {"light": 0, "counting": 1}  # then those that take a slot, whatever the reason


def view(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    chosen = light_state.choices(conn)
    held, recent, gone = light_state.places(conn), _recent(conn, now), retired.names(conn)
    slots = set(chosen["slots"])
    jobs = [{**_facts(conn, name, recent.get(name)), "slot": True} for name in chosen["slots"]]
    others = []
    for name, seen in recent.items():
        if (name in slots or name[0] in gone or name[1] in (ANY_COMMAND, GATE_JOB)
                or (name[2] == "runner" and not name[3])):
            continue
        facts = _facts(conn, name, seen)
        if facts["light"] or median(seen["lengths"]) >= WORTH_S:
            others.append({**facts, "slot": False})
    others.sort(key=lambda f: (_ORDER.get(f["code"], 2), -f["held_s"]))
    on, far = light_place.nodes_on(conn), far_nodes.allowed(conn)
    nodes = [{"name": w["worker"], "on": w["worker"] in on,
              "can": w["worker"] not in far and light_place.can(set(w["capabilities"])),
              "job_id": (held.get(w["worker"]) or {}).get("job_id")} for w in workers.listing(conn)]
    return {"nodes": nodes, "off": chosen["off"], "jobs": [*jobs, *others[:MAX_SHOWN]],
            "changes": chosen["changes"], "version": version(chosen),
            "need": light_runs.RUNS, "cores": light_runs.CORES, "days": DAYS, "now": now}


def _node(conn: sqlite3.Connection, name: str, on: bool) -> None:
    known = workers.get(conn, name)
    if known is None:
        raise BadRequest(f"no node named {name!r} has connected", error_code="light.no_node")
    if on and (name in far_nodes.allowed(conn) or not light_place.can(set(known["capabilities"]))):
        raise BadRequest(f"{name} cannot have a light place: its jobs do not run in slices of "
                         "their own, or it is in another place", error_code="light.no_slices")


def _changed(conn: sqlite3.Connection, action: str, body: dict[str, Any],
             chosen: dict[str, Any]) -> tuple[list[str], list[Name]]:
    off, slots = list(chosen["off"]), list(chosen["slots"])
    if action == "node":
        name, on = v.text(body, "worker"), body.get("on")
        if not isinstance(on, bool):
            raise BadRequest("field 'on' must be true or false")
        _node(conn, name, on)
        return [n for n in off if n != name] + ([] if on else [name]), slots
    if action == "set":
        if "base" in body and body["base"] != version(chosen):
            raise Conflict("the light jobs changed meanwhile; look at them again",
                           error_code="light.changed")
        wanted, listed = v.strings(body, "off"), body.get("slots")
        if not isinstance(listed, list) or len(listed) > MAX_JOBS:
            raise BadRequest(f"field 'slots' must be a list of at most {MAX_JOBS}")
        for name in set(wanted) - set(off):
            _node(conn, name, False)
        return wanted, list(dict.fromkeys(_name(entry) for entry in listed))
    name = _name(body)
    if action == "auto" and name not in slots:
        raise BadRequest(f"{name[0]} {name[1]} is not set to always take a slot; its own runs "
                         "already decide", error_code="light.not_named")
    if len(slots) >= MAX_JOBS and action == "slot":
        raise BadRequest(f"at most {MAX_JOBS} jobs that always take a slot")
    return off, [j for j in slots if j != name] + ([name] if action == "slot" else [])


def handle(req: Request) -> Message:
    action = v.text(req.body, "action", "read")
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    if action == "read":
        with req.store.read() as conn:
            return req.reply(MessageType.LIGHT_OK, view(conn, req.now))
    with req.store.write() as conn:
        chosen = light_state.choices(conn)
        off, slots = _changed(conn, action, req.body, chosen)
        if set(off) != set(chosen["off"]) or set(slots) != set(chosen["slots"]):
            by = req.body.get("by")
            light_state.save_choices(conn, off, slots, {
                "at": req.now, "by": by if isinstance(by, dict) else None,
                "origin": origin(req.caller),
                "on": sorted(set(chosen["off"]) - set(off)),
                "off": sorted(set(off) - set(chosen["off"])),
                "slot": [_said(j) for j in slots if j not in chosen["slots"]],
                "auto": [_said(j) for j in chosen["slots"] if j not in slots]})
        return req.reply(MessageType.LIGHT_OK, view(conn, req.now))
