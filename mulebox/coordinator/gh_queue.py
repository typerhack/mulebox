"""`gh_queue`: a worker's list of GitHub jobs queued for its runners (M16.12), checked and kept
by gh_waiting.py. A job naming a `jit` runner also gets a row in the line (gh_rows.py), and the
reply names the rows granted to this worker (`grants`). The reply announces `github-queue` and
`github-grants`; a worker that gets no announcement (an older coordinator answers with an error)
stops asking for an hour, and one without `github-grants` makes no runner (runners/gh_watch.py).
"""

from __future__ import annotations

from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import gh_rows, gh_waiting
from mulebox.coordinator import reservations as rs
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest

FEATURE = "github-queue"
GRANTS = "github-grants"
MAX_JOBS = 500
_TEXT = ("repo", "name", "workflow", "branch", "created_at", "actor")


def _job(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict) or not isinstance(item.get("gh_job_id"), int):
        raise BadRequest("each job needs an integer gh_job_id")
    job: dict[str, Any] = {k: str(item.get(k) or "")[:200] for k in _TEXT}
    job["gh_job_id"] = item["gh_job_id"]
    job["run_id"] = item.get("run_id") if isinstance(item.get("run_id"), int) else None
    job["attempt"] = item.get("attempt") if isinstance(item.get("attempt"), int) else 1
    if item.get("runner") is not None:
        job["runner"] = rs.check_name(item.get("runner"), "runner")
    if item.get("size"):
        job["size"] = item["size"]  # checked by sizes.asked when its row is made
    labels = item.get("labels")
    job["labels"] = [str(x)[:100] for x in labels][:20] if isinstance(labels, list) else []
    return job


def handle(req: Request) -> Message:
    worker = v.text(req.body, "worker")
    items = req.body.get("jobs")
    if not isinstance(items, list) or len(items) > MAX_JOBS:
        raise BadRequest(f"jobs must be a list of at most {MAX_JOBS}")
    jobs = {job["gh_job_id"]: job for job in map(_job, items)}
    with req.store.write() as conn:
        gh_waiting.report(conn, worker, list(jobs.values()), req.now)
        waiting = {job["gh_job_id"]: job["workers"] for job in gh_waiting.listing(conn, req.now)}
        held = req.body.get("held")
        held = {h for h in held if isinstance(h, str)} if isinstance(held, list) else None
        grants = gh_rows.sync(conn, worker, list(jobs.values()), waiting, held, req.now,
                              req.cluster_slots)
    return req.reply(MessageType.GH_QUEUE_OK, {"features": [FEATURE, GRANTS], "grants": grants})
