"""What a node that turns itself off asks its coordinator: a pause of its own with who and why, so the
queue and the dashboard say it, and what still runs on it. Over the worker's own link (worker/link.py):
the store itself on the coordinator's machine, that worker's key elsewhere.

A coordinator that cannot be told (out of reach, older, or this node is in another place, whose key
may only fetch jobs) stops nothing: the mark's `untold` keeps the node's own worker from taking a job
(worker/agent_off.py), and the worker writes what it still runs."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.common import status
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType, Outcome

FINISHED = 50  # enough to say how the jobs waited for ended
RUNNER, UPGRADE = "runner", "upgrade"


# What a pause, or its end, came to: it is off's own; its owner's, which stays; or refused by a coordinator
# that so has none of off's. None is no answer: it may have been done.
OWN, OWNERS, REFUSED = "own", "owners", "refused"


class QueueLink:
    def __init__(self, open_link: Callable[[], Any], node: str) -> None:
        self.open_link, self.node, self.link = open_link, node, None  # opened by the first question

    def _ask(self, kind: MessageType, **body: Any) -> dict[str, Any] | str | None:
        """The reply's body, REFUSED, or None when there is no answer."""
        from mulebox.worker.link import request

        try:
            self.link = self.link or self.open_link()
            reply = self.link.call(request(kind, **body))
        except (MuleboxError, OSError):
            return None
        return REFUSED if reply.type is MessageType.ERROR else reply.body

    def _machine(self, action: str, **more: Any) -> str | None:
        said = self._ask(MessageType.MACHINE, worker=self.node, action=action, off=True, **more)
        return (OWNERS if said.get("already") else OWN) if isinstance(said, dict) else said

    def pause(self, by: dict[str, Any], why: str | None) -> str | None:
        return self._machine("drain", by=by, why="mulebox off" + (f": {why}" if why else ""))

    def resume(self) -> str | None:
        return self._machine("resume")

    def queue(self) -> tuple[list[dict[str, Any]], dict[str, Any] | None] | None:
        """What runs, waits and just ended, and the mark of the coordinator's own machine while it is off."""
        said = self._ask(MessageType.QUEUE, limit=FINISHED)
        jobs = said.get("jobs") if isinstance(said, dict) else None
        return ([j for j in jobs if isinstance(j, dict)], said.get("off")) if isinstance(jobs, list) else None

    def rows(self) -> list[dict[str, Any]] | None:
        found = self.queue()
        return None if found is None else found[0]

    def let_go(self, job_id: str) -> None:
        """The slot of a GitHub run that was cut off here. With no answer its lease ends it."""
        self._ask(MessageType.RELEASE, job_id=job_id, outcome=Outcome.INTERRUPTED.value)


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
