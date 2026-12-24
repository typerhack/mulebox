"""What would bring a waiting job forward, and whether GitHub would cancel it first
(start_estimate.py; design.md, When a waiting job starts)."""

from __future__ import annotations

from typing import Any

from mulebox.coordinator import groups
from mulebox.coordinator.estimate_parts import Folders, Guess, Node, nodes_for, ready


def boosted_start(nodes: list[Node], job: dict[str, Any], now: float,
                  folders: Folders | None = None) -> tuple[bool, float | None]:
    """(whether a boost brings `job` forward, the start it would give or None when not known):
    first in line, so the first slot to come free on a node that could run it as the nodes are now
    (boosted jobs go before others, the coordinator's order). As a job ahead keeps none of it, one
    look at the nodes, whatever the line's length. A slot whose job runs past its usual length
    comes free nobody knows when, and so do its cores: it goes first,
    with no figure. A boost lets go of no folder: with
    a job in this one's, its end is waited for, and nothing is gained when nobody knows it."""
    folder = groups.held_by(job, folders or {})
    if folder is not None and (folder.free_at is None or folder.late):
        return False, None
    after = folder.free_at if folder is not None and folder.free_at is not None else now
    fit, size = nodes_for(job, nodes), job.get("size") or None
    found = [s.free_at for n in fit for s in n.slots if s.free_at is not None]
    if not found:
        return False, None
    start = max(now, after, min(found))
    if start <= now and not any(ready(n, size, now) for n in fit):
        return True, None
    return True, start


def choices(nodes: list[Node], job: dict[str, Any], guess: Guess,
            now: float, folders: Folders | None = None) -> list[dict[str, Any]]:
    """What would bring `job` forward, each with the start it would give when known. `folders`:
    those of the running jobs; one is locked on every node, so no other node is free for it."""
    out: list[dict[str, Any]] = []
    if job["kind"] in ("job", "runner") and not job.get("boost") and guess.why_none is None:
        helps, start = boosted_start(nodes, job, now, folders)
        if helps and (guess.start is None or (now if start is None else start) < guess.start - 60):
            out.append({"kind": "boost", **(
                {} if start is None else {"start_s": round(max(0.0, start - now))})})
    if job["kind"] == "job" and job.get("pinned_worker") and groups.held_by(
            job, folders or {}) is None:
        for node in nodes:
            if (node.name != job["pinned_worker"] and set(job["needs"]) <= node.offers
                    and (node.projects is None or job["project"] in node.projects)
                    and ready(node, job.get("size") or None, now)):
                out.append({"kind": "elsewhere", "node": node.name, "start_s": 0})
    if job["kind"] == "runner":
        out.append({"kind": "github"})
    return out


def likely_cancelled(job: dict[str, Any], guess: Guess) -> bool:
    """A GitHub run whose estimated end passes its time limit, counted from when it was sent."""
    limit = job.get("github_timeout_min")
    if job["kind"] != "runner" or not limit or guess.end is None:
        return False
    return guess.end - job["created_at"] > limit * 60
