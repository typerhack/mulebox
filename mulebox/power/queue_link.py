"""What a node that turns itself off asks its coordinator: a pause of its own with who and why, so the
queue and the dashboard say it, and what still runs on it. Over the worker's own link (worker/link.py):
the store itself on the coordinator's machine, that worker's key elsewhere.

A coordinator that cannot be told (out of reach, older, or this node is in another place, whose key
may only fetch jobs) stops nothing: the mark's `untold` keeps the node's own worker from taking a job
(worker/agent_off.py), and the worker writes what it still runs."""

from __future__ import annotations

from typing import Any

from mulebox.common import status
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType

FINISHED = 50  # enough to say how the jobs waited for ended
RUNNER, UPGRADE = "runner", "upgrade"


class QueueLink:
    def __init__(self, link: Any, node: str) -> None:
        self.link, self.node = link, node

    def _ask(self, kind: MessageType, **body: Any) -> dict[str, Any] | None:
        from mulebox.worker.link import request

        try:
            reply = self.link.call(request(kind, **body))
        except (MuleboxError, OSError):
            return None
        return None if reply.type is MessageType.ERROR else reply.body

    def pause(self, by: dict[str, Any], why: str | None) -> bool | None:
        """True: paused by this; False: a pause made before stays; None: it could not be told."""
        said = self._ask(MessageType.MACHINE, worker=self.node, action="drain", off=True, by=by,
                         why="mulebox off" + (f": {why}" if why else ""))
        if said is None or "already" not in said:  # an older one, which cannot tell whose it is
            return None
        return not said["already"]

    def resume(self) -> bool:
        return self._ask(MessageType.MACHINE, worker=self.node, action="resume", off=True) is not None

    def rows(self) -> list[dict[str, Any]] | None:
        """The queue: what runs, waits and just ended."""
        said = self._ask(MessageType.QUEUE, limit=FINISHED)
        jobs = None if said is None else said.get("jobs")
        return [j for j in jobs if isinstance(j, dict)] if isinstance(jobs, list) else None


def named(row: dict[str, Any]) -> str:
    what = "GitHub run" if row.get("kind") == RUNNER else row.get("job")
    paused = ", paused: it ends only once it is resumed or cancelled" if row.get("paused") else ""
    return f"{row['job_id']} ({row.get('project')} {what}{paused})"


def running(rows: list[dict[str, Any]], node: str) -> dict[str, dict[str, Any]]:
    return {r["job_id"]: r for r in rows if r.get("worker") == node and r.get("state") in status.ACTIVE
            and r.get("kind") != "hold"}


def elsewhere(rows: list[dict[str, Any]], node: str) -> int:
    return sum(1 for r in rows if r.get("worker") not in (None, node)
               and r.get("state") in status.ACTIVE and r.get("kind") != "hold")


def waiting(rows: list[dict[str, Any]], node: str | None = None) -> int:
    """Those in line; with `node`, only what may go nowhere else."""
    return sum(1 for r in rows if r.get("state") == "queued" and r.get("kind") != "hold"
               and (node is None or r.get("on") == node))


def outcome(rows: list[dict[str, Any]], job_id: str) -> str:
    row = next((r for r in rows if r.get("job_id") == job_id), None)
    return str(status.shown_state(row) or "ended") if row else "ended"
