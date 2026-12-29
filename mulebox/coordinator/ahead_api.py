"""`ahead`: a worker says how its downloads for waiting jobs go, and hears which come next
(docs/design.md, Downloads while a job waits in line; ahead.py has the rule).

Body: `worker`, `going` (job -> its reading or null), `done` (job -> true, false, or "more" for one only
looked at that lacks something), `ending` (how many downloads it still stops). Reply: `jobs` to download
for, each as a claim gives it but with no attempt (`check`: only look what it lacks), and `stop`, those to end.
"""

from __future__ import annotations

import json
from typing import Any

from mulebox.common import systems
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import (ahead as rule, holds, image_sources, line, off, project_pause, queue,
                                 retire_cleanup, workers)
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest

DEFAULT = 2
MAX_READING = 2000
MAX_REPLY = 512 * 1024  # of jobs in one reply; a worker reads no more than 1 MiB


def _by_job(body: dict[str, Any], name: str) -> dict[str, Any]:
    found = body.get(name) or {}
    if not isinstance(found, dict) or len(found) > 200:
        raise BadRequest(f"field {name!r} must be a mapping of jobs")
    return {str(k): x for k, x in found.items()}


def _reading(value: Any) -> dict[str, Any] | None:
    """A worker's reading, dropped unless it is one: a report must not fail the request."""
    return value if isinstance(value, dict) and len(json.dumps(value)) <= MAX_READING else None


def ahead(req: Request) -> Message:
    worker = v.text(req.body, "worker")
    going = {k: _reading(x) for k, x in _by_job(req.body, "going").items()}
    done = {k: x if x == rule.MORE else x is True for k, x in _by_job(req.body, "done").items()}
    ending = req.body.get("ending")
    ending = ending if type(ending) is int and 0 <= ending <= 200 else 0
    with req.store.write() as conn:
        stop = rule.heard(conn, worker, going, done, req.now)
        known = workers.get(conn, worker)
        jobs: list[dict[str, Any]] = []
        shut = (holds.held(conn, req.now) | set(project_pause.paused(conn, req.now))
                | retire_cleanup.busy(conn, worker, req.now))
        settings = (known or {}).get("settings") or {}
        settings = json.loads(settings) if isinstance(settings, str) else settings
        have = set(systems.inferred((known or {}).get("capabilities") or []))
        dev = settings.get("dev") or workers.dev_asked(conn, worker)

        def may_run(job: dict[str, Any]) -> bool:
            return (set(job["needs"]) <= have and not job["paused"] and job["project"] not in shut
                    and job["pinned_worker"] in ((worker,) if dev else (None, worker)))

        state = rule.read(conn)
        ours = [k for k in going if k in state and k not in stop
                and not may_run(queue.st.require_job(conn, k))]  # paused, held, or another node's now
        rule.dropped(conn, ours)
        stop += ours
        if known and req.body.get("rest") is not True and not workers.is_draining(conn, worker) \
                and not off.stopped(conn, req.now):
            bodies: dict[str, dict[str, Any]] = {}
            size = 0

            def fits(job: dict[str, Any]) -> bool:
                nonlocal size
                body = {**queue.claim_body(job), **image_sources.claim_fields(conn, job["project"])}
                bodies[job["job_id"]] = body
                size += len(json.dumps(body))
                return size <= MAX_REPLY or len(bodies) == 1

            given = rule.give(conn, worker, line.read(conn, req.now),
                              settings.get("downloads") or DEFAULT, may_run, req.now,
                              ending + len(stop), fits)
            jobs = [{**bodies[job["job_id"]], **({"check": True} if look else {})} for job, look in given]
    return req.reply(MessageType.AHEAD_OK, {"jobs": jobs, "stop": stop})
