"""The schema 1 object of `mulebox status --bar` (design.md, mulebox in the desktop's bar): Facts,
how fresh they are, and the one state the icon shows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mulebox.client.bar import standing
from mulebox.client.bar.ask import Facts
from mulebox.client.bar.keep import failed, unseen
from mulebox.client.bar.text import clean
from mulebox.client.bar.words import UNREACHABLE, failure_text, names
from mulebox.version import get_version

SCHEMA = 1
MISSES = 3  # tries in a row that make the node unreachable, where no time says so (Tries.lost)
IDLE, RUNNING, NEEDS_YOU = "idle", "running", "needs_you"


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
    lost: bool | None = None  # by the time without a word from it (follow.py); None: by `missed`
    why: str | None = None  # in words (words.why_lost)

    @property
    def gone(self) -> bool:
        return self.missed >= MISSES if self.lost is None else self.lost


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
    how = {standing.TURNING_OFF: "turning off", standing.TURNING_ON: "turning on"}.get(
        need.get("off") or "", need.get("off") or "paused")
    whose = standing.whose(need) or ""
    return f"{standing.name_of(need)} {how}{' ' if need.get('by') else ': ' if whose else ''}{whose}"


_KEYS = {"failed": ("job_id", "project", "job", "branch", "outcome", "exit_code"), "ask": ("node", "project"),
         "paused": ("id", "node", "project", "off", "by", "why", "more", "host")}


def _need(need: dict[str, Any]) -> dict[str, Any]:
    out = {"kind": need["kind"], "text": need_text(need), "at": need.get("at")}
    return {**out, **{key: need[key] for key in _KEYS[need["kind"]] if need.get(key)}}


def _whole(at: float | None) -> int | None:
    return None if at is None else int(at)


def needs_of(facts: Facts, pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The failures that wait to be seen, the asks and the pauses, each with all known of it."""
    new = [{**job, "kind": "failed", "at": _whole(job["finished_at"]),
            "text": failure_text(job, name)} for job, name in zip(pending, names(pending))]
    return new + facts.needs


def state_of(facts: Facts | None, needs: list[dict[str, Any]], gone: bool) -> str:
    if facts is None or gone:
        return UNREACHABLE
    if needs:
        return NEEDS_YOU
    return RUNNING if facts.running or facts.waiting else IDLE


def for_icon(found: dict[str, Any]) -> dict[str, Any]:
    """The object for an icon with a menu: what runs and waits. A failed job is in its History and
    neither on top nor in the icon's state (the owner, 2026-12-28); an ask and a pause still are."""
    needs = [need for need in found["needs_you"] if need["kind"] != "failed"]
    state, counts = found["state"], found["counts"]
    if state == NEEDS_YOU and not needs:
        state = RUNNING if counts["running"] or counts["waiting"] else IDLE
    known = counts["needs_you"] is not None
    out = {**found, "state": state, "needs_you": needs, "counts": {**counts, "needs_you": len(needs) if known else None}}
    return {**out, "look": standing.look(out)}


def build(facts: Facts | None, seen: set[str], tries: Tries, target: str,
          pending: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """`pending`: the failures not seen, older ones too (keep.py); those in the facts without it."""
    known = facts or Facts(target=target, at=0.0, via="lan")
    needs = needs_of(known, unseen(known.finished, seen) if pending is None else pending)
    old = facts is None or tries.missed > 0 or tries.suspect
    state = state_of(facts, needs, tries.gone)
    via = None if facts is None or state == UNREACHABLE else known.via
    found = {
        "schema": SCHEMA, "mulebox": get_version(), "node_version": known.node_version,
        "state": state, "at": int(known.at) if facts else None, "tried_at": int(tries.tried_at),
        "old": old, "error": tries.error if old else None,
        "why": tries.why if state == UNREACHABLE else None,
        "coordinator": clean(target.rpartition("@")[2]),
        "route": {"via": via, "away_until": known.away_until,
                  "here": tries.here,
                  "scope": "projects" if known.via == "relay" else "all",
                  "projects": known.projects},
        "counts": {"running": known.running_count or len(known.running), "waiting": known.waiting,
                   "needs_you": len(needs)} if facts else dict.fromkeys(
                       ("running", "waiting", "needs_you")),  # not known is never zero
        "needs_you": [_need(need) for need in needs],
        "running": known.running, "next_start_s": known.next_start_s, "waiting": known.queued,
        "mine": [{**{k: v for k, v in job.items() if k != "same"},
                  "finished_at": _whole(job["finished_at"]), "seen": not failed(job) or job["job_id"] in seen}
                 for job in known.finished],
        "nodes": known.nodes, "dashboard": known.dashboard, "logo": known.logo, "show_count": known.show_count, "lacks": known.lacks,
        "off": known.off,
    }
    return {**found, "look": standing.look(found)}
