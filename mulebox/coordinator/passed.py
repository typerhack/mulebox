"""Whether exactly these files already passed the full gate (M34.4, design.md, CI asks the node).

GitHub CI's first job, on the node's runner, fingerprints its checkout the git way
(client/checkout_tree.py) and asks `passed`. The answer is yes only for a full, verified pass:
- the same project and job, files with the same `tree` (client/git_tree.py), and the same
  recipe (argv, setup, install, toolchain, env, test policy), as `reuse.earlier` compares;
- a full run: no `--from-stage`, no `--fewer-tests`, no related run (`scope`), not a shard;
- nothing the commit tracks left out of what ran (`left_out` 0, a client that said);
- finished in the last REUSE_S (24 hours), and the latest run of those files to finish: a
  failure that finished later answers no.
Anything else is no, with the reason; a doubt is never a yes. A project set to standard CI
(gate_mode.py) gets no to every question, and nothing is recorded. Every answer is kept
(`gate_answers`), for the time saved in Statistics (M34.6).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.coordinator import far_nodes, gate_mode, reuse
from mulebox.coordinator.gate_answers import asker, record
from mulebox.coordinator.principal import WORKER_ROLE
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest


_RECIPE = ("argv", "setup", "install", "toolchain", "env")


def asked(body: dict[str, Any]) -> dict[str, Any]:
    tree = v.text(body, "tree")
    if len(tree) != 64 or any(c not in "0123456789abcdef" for c in tree):
        raise BadRequest("tree must be a sha256")
    return {"project": v.text(body, "project"), "job": v.text(body, "job"),
            "argv": v.strings(body, "argv", non_empty=True), "tree": tree,
            "setup": v.text(body, "setup", None), "install": v.text(body, "install", None),
            "toolchain": v.string_map(body, "toolchain"), "env": v.string_map(body, "env"),
            "tests": {"mode": (body.get("tests") or {}).get("mode") or "auto"}
            if isinstance(body.get("tests"), (dict, type(None))) else {"mode": "auto"},
            "run_url": (v.text(body, "run_url", None) or "")[:300] or None,
            "reservation": (v.text(body, "reservation", None) or "")[:300] or None}


def unverified(job: dict[str, Any]) -> str | None:
    """Why this run of the same files is not a verified full pass, or None when it is."""
    if job.get("scope") or job.get("from_stage") or (job.get("tests") or {}).get("fewer"):
        return "it was a partial run (related, from a stage, or with fewer tests)"
    if job.get("group_id"):
        return "it was a shard: a sharded job is not answered yet"
    if job.get("left_out") is None:
        return "it was sent by a mulebox too old to say what its files were"
    if job["left_out"]:
        return f"it left {job['left_out']} of the commit's files out"
    return None


def answer(conn: sqlite3.Connection, fields: dict[str, Any], now: float) -> dict[str, Any]:
    """{"passed": bool, "why": str, "job_id": the run it rests on, or None}."""
    rows = st.select_jobs(conn, "project = ? AND job = ? AND git_tree = ? AND kind = 'job' "
                                "AND state = ? AND finished_at > ?",
                          (fields["project"], fields["job"], fields["tree"],
                           JobState.FINISHED.value, now - reuse.REUSE_S),
                          order="finished_at DESC")
    same = [job for job in rows if all(job[key] == fields[key] for key in _RECIPE)
            and reuse.mode_of(job) == reuse.mode_of(fields)]
    for job in same:
        if job["outcome"] == Outcome.FAILED:  # a job that never started too: a doubt is a no
            return {"passed": False, "why": "the latest run of these files failed",
                    "job_id": job["job_id"]}
        if job["outcome"] != Outcome.PASSED:
            continue  # cancelled, stopped: no verdict
        if far_nodes.ran_far(conn, job["job_id"]):
            continue  # a node in another place, broken into, can make a pass up (M27.11)
        why = unverified(job)
        if why is not None:
            return {"passed": False, "why": f"the latest pass of these files does not count: "
                                            f"{why}", "job_id": job["job_id"]}
        return {"passed": True, "why": "these files passed the full job", "job_id": job["job_id"]}
    return {"passed": False, "why": "no full pass of exactly these files in the last 24 hours",
            "job_id": None}


def handle(req: Request) -> Message:
    fields = asked(req.body)
    with req.store.write() as conn:
        mode, came = gate_mode.mode_for(conn, fields["project"])
        if mode == gate_mode.STANDARD:  # every job runs, and nothing is recorded (M34.7)
            return req.reply(MessageType.PASSED_OK, {
                "passed": False, "job_id": None, "mode": mode,
                "why": f"standard CI for this project ({came}): every job runs"})
        found = answer(conn, fields, req.now)
        worker = req.caller.name if req.caller.role == WORKER_ROLE else None
        record(conn, fields, found, req.now, asker(conn, fields, worker))
    return req.reply(MessageType.PASSED_OK, found)
