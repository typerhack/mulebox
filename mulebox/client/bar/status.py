"""The schema 1 object of `mulebox status --bar` (design.md, mulebox in the desktop's bar): Facts,
how fresh they are, and the one state the icon shows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mulebox.client.bar.ask import Facts
from mulebox.client.bar.keep import failed, unseen
from mulebox.client.bar.text import clean
from mulebox.version import get_version

SCHEMA = 1
MISSES = 3  # tries in a row that make the node unreachable
IDLE, RUNNING, NEEDS_YOU, UNREACHABLE = "idle", "running", "needs_you", "unreachable"


@dataclass(frozen=True)
class Tries:
    """How the asking goes."""

    tried_at: float
    missed: int = 0  # in a row, since the facts
    suspect: bool = False  # this machine slept since the facts: old until the node answers again
    next_s: float | None = None  # until the next try, when it is known
    paired: bool = False  # a relay was tried too
    error: str | None = None  # the last miss's error code (common/error_codes.py)
    here: str | None = None  # on a node's own desktop: its role (client/node_here.py)


def outcome_words(job: dict[str, Any]) -> str:
    """`failed`, `timed out`, `stopped as stuck`: how a job ended, in a sentence."""
    known = {"timed_out": "timed out", "stopped": "stopped as stuck"}
    return known.get(job["outcome"], job["outcome"] or "ended")


def name_of(job: dict[str, Any]) -> str:
    return " ".join(filter(None, (job["project"], job["job"]))) or "a job"


def need_text(need: dict[str, Any]) -> str:
    """What needs the owner, with no time in it (`at` has it)."""
    if need["kind"] == "failed":
        return need["text"]
    if need["kind"] == "ask":
        who = f"An agent in {need['project']}" if need.get("project") else "An agent"
        if need["what"] == "password":
            return f"{who} asks you to set the dashboard's password"
        size = f", {need['value']}" if need.get("value") else ""
        return f"{who} asks for more space{' on ' + need['node'] if need.get('node') else ''}{size}"
    what = need.get("node") or f"project {need.get('project')}"
    by = f" by {need['by']}" if need.get("by") else ""
    return f"{what} paused{by}" + (f": {need['why']}" if need.get("why") else "")


def failure_text(job: dict[str, Any]) -> str:
    code = f", exit {job['exit_code']}" if job.get("exit_code") else ""
    return f"{name_of(job)} {outcome_words(job)}{code}"


_KEYS = {"failed": ("job_id", "project", "job", "outcome", "exit_code"), "ask": ("node", "project"),
         "paused": ("id", "node", "project")}


def _need(need: dict[str, Any]) -> dict[str, Any]:
    out = {"kind": need["kind"], "text": need_text(need), "at": need.get("at")}
    return {**out, **{key: need[key] for key in _KEYS[need["kind"]] if need.get(key)}}


def _whole(at: float | None) -> int | None:
    return None if at is None else int(at)


def needs_of(facts: Facts, pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The failures that wait to be seen, the asks and the pauses, each with all known of it."""
    new = [{**job, "kind": "failed", "at": _whole(job["finished_at"]), "text": failure_text(job)}
           for job in pending]
    return new + facts.needs


def state_of(facts: Facts | None, needs: list[dict[str, Any]], missed: int) -> str:
    if facts is None or missed >= MISSES:
        return UNREACHABLE
    if needs:
        return NEEDS_YOU
    return RUNNING if facts.running or facts.waiting else IDLE


def build(facts: Facts | None, seen: set[str], tries: Tries, target: str,
          pending: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """`pending`: the failures not seen, older ones too (keep.py); those in the facts without it."""
    known = facts or Facts(target=target, at=0.0, via="lan")
    needs = needs_of(known, unseen(known.finished, seen) if pending is None else pending)
    old = facts is None or tries.missed > 0 or tries.suspect
    state = state_of(facts, needs, tries.missed)
    via = None if facts is None or state == UNREACHABLE else known.via
    return {
        "schema": SCHEMA, "mulebox": get_version(), "node_version": known.node_version,
        "state": state, "at": int(known.at) if facts else None, "tried_at": int(tries.tried_at),
        "old": old, "error": tries.error if old else None,
        "coordinator": clean(target.rpartition("@")[2]),
        "route": {"via": via, "away_until": known.away_until,
                  "here": tries.here,
                  "scope": "projects" if known.via == "relay" else "all",
                  "projects": known.projects},
        "counts": {"running": known.running_count or len(known.running), "waiting": known.waiting,
                   "needs_you": len(needs)} if facts else dict.fromkeys(
                       ("running", "waiting", "needs_you")),  # not known is never zero
        "needs_you": [_need(need) for need in needs],
        "running": known.running, "next_start_s": known.next_start_s,
        "mine": [{**{k: v for k, v in job.items() if k != "same"},
                  "finished_at": _whole(job["finished_at"]), "seen": not failed(job) or job["job_id"] in seen}
                 for job in known.finished],
        "nodes": known.nodes, "dashboard": known.dashboard, "lacks": known.lacks,
    }
