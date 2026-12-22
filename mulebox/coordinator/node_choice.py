"""Which free node takes a job (design.md, Which node runs a job).

Nodes ask for work; the coordinator never assigns it. When a node asks, it may still leave a job
it could run to another node that is free now, for a short while:

1. The order (M27.11, placement.py): to a node before it in its system's order that offers the
   job's needs, for this node's wait there. With no order set by the owner, a node ranked above
   it by `priority` (M23.4), for `GRACE_S`.
2. The branch's node: of nodes on the same level, the one that ran the branch's last job keeps
   the branch's project folder and set-up dependencies, so it goes first, for `HOLD_S`.
3. Room: else, on the same level, a node with more free slots than this one goes first, for
   `HOLD_S`. A tie is no reason to wait.

Every wait counts from the first time a node left the job (`jobs.deferred_at`), not from its
arrival, so a job that sat behind a busy line still gets its preferred node, and a node that can
never take it (an upgrade ahead of it there, a GitHub slot) never strands it. A job sent with
A job with a node picked for it (`--prefer`, node_pick.py) goes there first in the same way: any
other node leaves it to that one while it should start there within 5 minutes, and that one takes it
whatever the order says.

`--on <node>` (`pinned_worker`) is for that node alone and none of this applies. A node in dev
mode takes no other job, so no node waits for it.

A node in another place (far_nodes.py) also leaves a job to a node before it that is busy, when
that one should start it within this node's wait (5 minutes unless the owner says else) by the
start estimate, played over the nodes before it alone; with a start that is not known, until the
job waited in line for that long. That wait is its own: `deferred_at` is home's, and a look from
elsewhere changes nothing between home nodes. A job that no node before it could run it takes at
once; a home node silent for less than the wait still could, one the owner paused could not.

A job with a node picked for it (`--prefer`, node_pick.py) goes there first: any other node leaves
it to that one while it should start there within 5 minutes, counted once for the job (picks.leave),
and that one takes it whatever the order says.

`--on <node>` (`pinned_worker`) is for that node alone and none of this applies. A node in dev
mode takes no other job, so no node waits for it.

A node in another place (far_nodes.py) also leaves a job to a node before it that is busy, when
that one should start it within this node's wait (5 minutes unless the owner says else) by the
start estimate, played over the nodes before it alone; with a start that is not known, until it
left the job for that long. That wait is its own (far_nodes.left): `deferred_at` is home's, and a
look from elsewhere changes nothing between home nodes. A job that no node before it could run it
takes at once; a home node draining, or silent for less than the wait, still could.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from mulebox.common import node_settings as ns
from mulebox.common import units
from mulebox.coordinator import store as st
from mulebox.coordinator import far_nodes, health, picks, placement, workers
from mulebox.coordinator.store import ACTIVE_STATES

GRACE_S = 30.0  # left to a better-ranked node at most this long
HOLD_S = 10.0  # left to a node of the same level at most this long
_ACTIVE = "state IN ({})".format(", ".join(f"'{s.value}'" for s in ACTIVE_STATES))


@dataclass(frozen=True)
class Peer:
    name: str
    offers: frozenset[str]
    free: int
    projects: frozenset[str] | None = None  # the only ones a node in another place may run

    def runs(self, job: dict[str, Any]) -> bool:
        return set(job["needs"]) <= self.offers and (self.projects is None
                                                     or job["project"] in self.projects)


@dataclass
class Choice:
    """What a claiming node knows of the others now (`read`)."""
    worker: str
    free: int
    better: list[Peer] = field(default_factory=list)  # free, ranked above
    peers: list[Peer] = field(default_factory=list)  # free, same level
    wait_s: float = GRACE_S  # how long a job is left to a `better` one
    before: list[Peer] | None = None  # a node in another place: those before it, busy or not
    # job: the node picked for it, and since when others leave it there
    preferred: dict[str, tuple[str, float | None]] = field(default_factory=dict)
    picked: dict[str, Peer] = field(default_factory=dict)  # those nodes, busy or not
    starts: dict[frozenset[str], dict[str, float | None]] = field(default_factory=dict)
    alone: bool = True  # no other node is known: nothing to say about where a job goes
    leads: bool = False  # the first of the owner's order
    others: list[Peer] = field(default_factory=list)  # every other node that takes jobs now
    why: dict[str, str] = field(default_factory=dict)  # why this node takes each job it does


def read(conn: sqlite3.Connection, worker: str, now: float, priority: str | None,
         free: int) -> Choice:
    """The nodes that could take a job now: online, not paused, running no boosted job, with
    a free slot. One in another place counts only where the owner's order has it before this
    node; `priority` as this node's claim says it, else as stored."""
    rows = workers.listing(conn)
    far = far_nodes.allowed(conn)
    found = placement.orders(conn, rows, frozenset(far))
    order = next((o for o in found.values() if o.step(worker)), None)
    step = order.step(worker) if order is not None else None
    ahead = placement.ahead(found, worker, worker in far)
    if priority is None:
        priority = next(((r.get("settings") or {}).get("priority") for r in rows
                         if r["worker"] == worker), None)
    mine = ns.rank(priority)
    choice = Choice(worker, free)
    strict = order is not None and (order.chosen or worker in far)
    if strict and step is not None:
        choice.wait_s = step.wait_s
    choice.alone = len(rows) < 2
    choice.leads = order is not None and order.chosen and not order.before(worker)
    if worker in far:
        choice.before = []
    choice.preferred = picks.preferred(conn)
    wanted = {node for node, _ in choice.preferred.values()}
    for row in rows:
        name = row["worker"]
        if name == worker or workers.is_dev(row) or health.resting(row) or row.get("draining"):
            continue
        if name in wanted and not placement.gone(row, now):
            choice.picked[name] = Peer(name, frozenset(health.offers(row)), room(conn, row),
                                       far.get(name))
        if workers.is_online(row, now):
            choice.others.append(Peer(name, frozenset(health.offers(row)), 0, far.get(name)))
        if name in far and not (strict and name in ahead):
            continue
        if choice.before is not None and name not in far:
            if placement.gone(row, now, choice.wait_s):
                continue
        elif not workers.is_online(row, now):
            continue
        free_there = room(conn, row)
        peer = Peer(row["worker"], frozenset(health.offers(row)), free_there,  # less what it withholds
                    far.get(row["worker"]))
        if choice.before is not None:
            if row["worker"] in ahead:
                choice.before.append(peer)
            continue
        if free_there < 1:
            continue
        rank = ns.rank((row.get("settings") or {}).get("priority"))
        if strict:
            if row["worker"] in ahead:
                choice.better.append(peer)
        elif rank > mine:
            choice.better.append(peer)
        elif rank == mine:
            choice.peers.append(peer)
    return choice


def room(conn: sqlite3.Connection, row: dict[str, Any]) -> int:
    """The node's free slots; 0 beside a boosted job, as it then takes no other."""
    held, boosted = conn.execute(
        f"SELECT COUNT(*), MAX(boost) FROM jobs WHERE {_ACTIVE} AND worker = ?",
        (row["worker"],)).fetchone()
    return 0 if boosted else (row["slots"] or 0) - held


def branch_node(conn: sqlite3.Connection, project: str, branch: str | None) -> str | None:
    """The node that ran this branch's last job, so holds its project folder."""
    row = conn.execute("SELECT worker FROM jobs WHERE kind = 'job' AND project = ? AND branch IS ? "
                       "AND worker IS NOT NULL AND started_at IS NOT NULL "
                       "ORDER BY started_at DESC LIMIT 1", (project, branch)).fetchone()
    return row[0] if row else None


def leave_to(conn: sqlite3.Connection, choice: Choice, job: dict[str, Any],
             now: float) -> str | None:
    """Why this node leaves `job` to another one now, or None when it takes it. The first time
    it is left, `deferred_at` is set."""
    if job.get("pinned_worker"):
        return None  # its pick says why (picks.py)
    pick, since = choice.preferred.get(job["job_id"], (None, None))
    if pick == choice.worker:
        return None
    past = ""
    if pick is not None:
        if (missed := _to_picked(conn, choice, job, now, pick, since)) is None:
            return f"{pick}, picked for it"
        past = f"{pick}, picked for it, {missed}; "
    if choice.before is not None:
        if (why := _to_home(conn, choice, job, now)) is None:
            return "a node before it in the order"
        choice.why[job["job_id"]] = past + why
        return None
    waited = now - (job.get("deferred_at") or now)
    why = None
    if waited < choice.wait_s and any(p.runs(job) for p in choice.better):
        why = "a node before it in the order"
    elif waited < HOLD_S and (fitting := [p for p in choice.peers if p.runs(job)]):
        holder = branch_node(conn, job["project"], job["branch"])
        if holder != choice.worker:
            if any(p.name == holder for p in fitting):
                why = f"{holder}, which holds the branch"
            elif any(p.free > choice.free for p in fitting):
                why = "a node with more free slots"
    if why is not None and job.get("deferred_at") is None:
        st.update_job(conn, job["job_id"], deferred_at=now)
    if why is None and not choice.alone:
        reason = ("no other node can run it now" if not any(p.runs(job) for p in choice.others)
                  else "the first in the order of nodes" if choice.leads
                  else f"no node before it took it within {units.duration(choice.wait_s)}"
                  if any(p.runs(job) for p in choice.better)
                  else "it holds the branch's folder" if choice.worker == branch_node(
                      conn, job["project"], job["branch"]) else "it was free first")
        choice.why[job["job_id"]] = past + reason
    return why


def _to_picked(conn: sqlite3.Connection, choice: Choice, job: dict[str, Any], now: float,
               pick: str, since: float | None) -> str | None:
    """Why the node picked for `job` did not get it, or None when this node leaves it to that one:
    while it should start the job within the wait, counted once from the first time it was left."""
    wait = units.duration(placement.FAR_WAIT_S)
    peer = choice.picked.get(pick)
    if peer is None or not peer.runs(job):
        return "could not take it now"
    if since is not None and now - since >= placement.FAR_WAIT_S:
        return f"did not start it within {wait}"
    if peer.free < 1:  # else it may take it now, with no need to play the line
        start = _start_on(conn, choice, job, now, frozenset({pick}))
        if start is not None and start - now > placement.FAR_WAIT_S:
            return f"would have started it later than {wait}"
    picks.leave(conn, job["job_id"], now)
    return None


def _to_home(conn: sqlite3.Connection, choice: Choice, job: dict[str, Any],
             now: float) -> str | None:
    """Why a node in another place takes `job`, or None when it leaves it to those before it. A start that is not known
    is waited for from when the job came in line; one that is known but keeps slipping, such as
    behind a job past its usual length, from when this node first left it."""
    peers = choice.before or []
    if not peers and choice.leads:
        return "the first in the order of nodes"
    if not any(p.runs(job) for p in peers):
        return "no node before it can run it now"
    late = f"no node before it could start it within {units.duration(choice.wait_s)}"
    if far_nodes.waited(conn, job["job_id"], choice.worker, now) >= choice.wait_s:
        far_nodes.left(conn, job["job_id"], choice.worker, now)  # over for good, while on offer
        return late
    start = _start_on(conn, choice, job, now, frozenset(p.name for p in peers))
    if start is None:
        start = now
        if now - (job.get("queued_at") or now) >= choice.wait_s:
            return late
    if start - now > choice.wait_s:
        return late
    far_nodes.left(conn, job["job_id"], choice.worker, now)
    return None


def _start_on(conn: sqlite3.Connection, choice: Choice, job: dict[str, Any], now: float,
              names: frozenset[str]) -> float | None:
    """When the nodes `names` alone would start `job`, or None when that is not known. The line is
    played over them once a claim."""
    if names not in choice.starts:
        from mulebox.coordinator import start_estimate  # it reads the queue, which reads this

        choice.starts[names] = start_estimate.starts_on(conn, set(names), now)
    return choice.starts[names].get(job["job_id"])
