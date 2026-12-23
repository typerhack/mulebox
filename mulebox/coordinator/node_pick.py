"""A node picked for one job, with who picked it and why (design.md, Nodes in other places, An
agent may choose; M27.11, step 4).

- `prefer`: the job goes to that node first, and by the order of nodes (placement.py) when it cannot
  start there within `placement.FAR_WAIT_S` (node_choice.py).
- `on`: that node alone (`pinned_worker`), as `--on` always was.

Picking says where, never when: the job keeps its place in line, and a pause, a hold, dev mode and
a far node's list of projects hold as before. Sent with the job (`submit`) or for one that waits
(`node_pick`), by whoever may steer it (steer_rules.own).

An agent must say why. The owner sets what an agent's pick does (`level`): `allow` (as installed);
`ask`, where the job follows the order until the owner answers; `never`; and names the nodes no
agent picks. An agent is one whose request says so (client/actor.py): like the reason of a pause,
this binds agents that follow the skill. What a node may run is not theirs to say in any case.

Kept in a table of its own (picks.py), which an older mulebox ignores.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.ids import is_valid_id
from mulebox.common.protocol import JobState, Message, MessageType
from mulebox.coordinator import (far_nodes, needs, pause_notes, picks, sizes, steer_log,
                                 steer_rules, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict, NoWorker
from mulebox.coordinator.picks import DECLINED, IN_FORCE, WAITING
from mulebox.coordinator.principal import origin

_WAITS = (JobState.UPLOADING, JobState.QUEUED)


def runnable(conn: sqlite3.Connection, node: str, project: str, wanted: list[str],
             size: dict[str, Any] | None) -> None:
    """Raise unless `node` could run such a job, now or later."""
    known = workers.listing(conn)
    fleet = far_nodes.for_project(conn, known, project)
    named = any(w["worker"] == node for w in fleet)
    if not named and any(w["worker"] == node for w in known):
        raise NoWorker(f"{node} is in another place and may not run project {project!r}",
                       error_code="remote.project_not_allowed")
    if refused := needs.on_refusal(fleet, node, wanted):
        raise NoWorker(refused, **({} if named else {"error_code": "node.unknown"}))
    if refused := sizes.refusal(fleet, wanted, size, node):
        raise NoWorker(refused, error_code="job.too_big")


def asked(conn: sqlite3.Connection, body: dict[str, Any], who_from: str, now: float
          ) -> dict[str, Any] | None:
    """The pick a request makes (`on` or `prefer`, `why`, `by`), checked against what the owner
    lets agents do; None for none."""
    on, prefer = v.text(body, "on", None), v.text(body, "prefer", None)
    if on and prefer:
        raise BadRequest("a job goes to one node: give `on` or `prefer`, not both")
    node = on or prefer
    if not node:
        return None
    by, why = pause_notes.clean_by(body.get("by")), pause_notes.clean_why(body.get("why"))
    state = IN_FORCE
    if by.get("agent"):
        if not why:
            raise BadRequest(f"an agent that picks {node} says why, as the owner sees it with the "
                             "job", error_code="node.why_needed")
        rule = picks.level(conn)
        if rule["level"] == "never" or node in rule["never"]:
            what = "a node" if rule["level"] == "never" else node
            raise BadRequest(f"the owner lets no agent pick {what}; the job goes by the order of "
                             "nodes", error_code="node.pick_refused")
        state = WAITING if rule["level"] == "ask" else IN_FORCE
    return {"node": node, "only": bool(on), "state": state, "why": why, "by": by,
            "origin": who_from, "at": now}


def echo(pick: dict[str, Any] | None, kept: dict[str, Any] | None = None) -> dict[str, Any]:
    """What `submit` answers: the node asked for, so the client knows it was understood, and the
    pick kept with the job (none for an earlier result, or a rerun, which runs where it was kept)."""
    if pick is None:
        return {}
    return {"on" if pick["only"] else "prefer": pick["node"],
            **({"pick": kept} if kept else {})}


def handle(req: Request) -> Message:
    """`node_pick`: `pick` (with `on` or `prefer`), `order` (back to the order of nodes), and the
    owner's `approve` or `decline` of a pick that waits (of the one made `at`, when given)."""
    action = v.text(req.body, "action")
    if action not in ("pick", "order", "approve", "decline"):
        raise BadRequest("field 'action' must be one of pick, order, approve, decline")
    asked_for = v.text(req.body, "job_id")
    by = pause_notes.clean_by(req.body.get("by"))
    if action in ("approve", "decline") and by.get("agent"):
        raise BadRequest("the owner answers an agent's pick, not an agent",
                         error_code="node.pick_owner")
    with req.store.write() as conn:
        if is_valid_id(asked_for, "grp"):  # every shard that waits (groups.py)
            jobs = [job for job in st.select_jobs(conn, "group_id = ?", (asked_for,))
                    if job["state"] in _WAITS]
            if not jobs:
                raise Conflict(f"no shard of {asked_for} waits in line")
        else:
            jobs = [st.require_job(conn, v.job_id(req.body))]
        for job in jobs:
            _change(conn, req, job, action, by)
        kept = picks.of(conn, [job["job_id"] for job in jobs])
        body = {"job_id": asked_for, **picks.field(kept, jobs[0]["job_id"])}
    return req.reply(MessageType.NODE_PICK_OK, body)


def _change(conn: sqlite3.Connection, req: Request, job: dict[str, Any], action: str,
            by: dict[str, str]) -> None:
    steer_rules.own(conn, req.caller, job, "pick a node for")
    if job["kind"] != "job" or job["state"] not in _WAITS or job["cancel_requested"]:
        raise Conflict(f"job {job['job_id']} does not wait in line; a node is picked only for a "
                       "waiting job")
    if job.get("reuses"):
        raise Conflict(f"job {job['job_id']} reruns what {job['pinned_worker']} kept, so it "
                       "runs there")
    now = picks.of(conn, [job["job_id"]]).get(job["job_id"])
    if action == "pick":
        pick = asked(conn, req.body, origin(req.caller), req.now)
        if pick is None:
            raise BadRequest("name the node: `prefer` or `on`")
    elif action != "order":
        if now is None or now["state"] != WAITING:
            raise Conflict(f"job {job['job_id']} has no pick that waits for an answer")
        seen = v.number(req.body, "at", None)
        if seen is not None and seen != now["at"]:
            raise Conflict(f"another node was picked for job {job['job_id']} since; look at it "
                           "again")
        pick = {**now, "state": IN_FORCE if action == "approve" else DECLINED}
    if action == "order":
        picks.drop(conn, job["job_id"])
    else:
        if pick["state"] != DECLINED:
            runnable(conn, pick["node"], job["project"], job["needs"], job["size"])
        picks.write(conn, job["job_id"], pick)
    steer_log.record(conn, job["job_id"], f"node {action}", origin(req.caller), req.now,
                     {"by": by,
                      **({} if action == "order" else {"node": pick["node"]})})
