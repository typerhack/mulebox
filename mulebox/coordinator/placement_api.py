"""The `placement` request: the order of nodes per system, read or changed (placement.py).

`action`: `get`; `set` with `system` and `steps` (`[{"node": ..., "wait_s": ...}]`, from the top; the
first one's wait counts for nothing, one left out stays as it is); `reset` with `system`, back to the order made from the
priorities; `agents` with `level` and `never`, what an agent may pick for a job (picks.py);
`measure`, every node against one job (node_measure.py). A `set`, `reset` or `agents` may give the
`base` it was made from (`[[node, wait_s], ...]`, or `{"level", "never"}`): it is refused when that
changed since (`placement.changed`), so the page never overwrites a change unseen. A
change that sends more source away from home takes the owner's 2FA code from anyone
who asks it, an agent and the dashboard alike (`placement.code_needed`); any other needs none. Every
change is kept in the settings history with where it came from.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import systems
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import code_check, far_nodes, node_measure, picks, placement, setting_changes, workers
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.placement import Order
from mulebox.coordinator.principal import STEER_FEATURE, code_asker, dev_key, origin

SETTING = "node_order"


def view(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    rows, far = workers.listing(conn), far_nodes.allowed(conn)
    online = {r["worker"]: workers.is_online(r, now) for r in rows}
    found = placement.orders(conn, rows, frozenset(far))
    return {"systems": {system: {"chosen": order.chosen, "steps": [
        {"node": s.worker, "far": s.far, "wait_s": s.wait_s, "online": online[s.worker],
         **({"projects": sorted(far[s.worker])} if s.far else {})} for s in order.steps]}
        for system, order in found.items() if order.steps}, "agents": picks.level(conn), "features": [STEER_FEATURE]}


def _steps(body: dict[str, Any], old: Order) -> placement.Kept:
    given = body.get("steps")
    if not isinstance(given, list) or not given:
        raise BadRequest("field 'steps' must be a list of nodes, from the top")
    now = {s.worker: s for s in old.steps}
    out: placement.Kept = []
    for entry in given:
        if not isinstance(entry, dict) or not isinstance(entry.get("node"), str):
            raise BadRequest("each step is {\"node\": name, \"wait_s\": seconds}")
        name, wait = entry["node"], entry.get("wait_s")
        if name not in now:
            raise BadRequest(f"no {body['system']} node is called {name!r}",
                             error_code="node.unknown")
        if name in [s[0] for s in out]:
            raise BadRequest(f"{name} is named twice")
        if wait is None:
            wait = now[name].wait_s
        if isinstance(wait, bool) or not isinstance(wait, int | float) or not (
                0 <= wait <= placement.MAX_WAIT_S):
            raise BadRequest(f"the wait before {name} must be from 0 to 24 hours, in seconds")
        # nothing waits before the first, so what it had is kept for when it is moved down
        out.append((name, float(wait if out else now[name].wait_s), now[name].far))
    return out


def _plain(order: Order) -> list[list[Any]]:
    return [[s.worker, s.wait_s] for s in order.steps]


def _unchanged(req: Request, now: Any) -> None:
    if "base" in req.body and req.body["base"] != now:
        raise BadRequest("this was changed meanwhile; look at it and ask again",
                         error_code="placement.changed")


def _asked(conn: sqlite3.Connection, action: str, body: dict[str, Any]
           ) -> tuple[Order, Order, placement.Kept | None]:
    """The order now, the order asked for, and what is kept of it."""
    system = body["system"]
    rows, far = workers.listing(conn), frozenset(far_nodes.allowed(conn))
    old = placement.resolve(system, rows, far, placement.saved(conn, system))
    kept = _steps(body, old) if action == "set" else None
    return old, placement.resolve(system, rows, far, kept), kept


def handle(req: Request) -> Message:
    action = v.text(req.body, "action", "get")
    if action == "measure":
        with req.store.read() as conn:
            found = node_measure.measure(conn, node_measure.job_of(conn, req), req.now,
                                         req.cluster_slots)
            return req.reply(MessageType.PLACEMENT_OK, {**view(conn, req.now), **found})
    if action not in ("get", "set", "reset", "agents"):
        raise BadRequest("field 'action' must be one of get, set, reset, agents, measure")
    if action == "agents":
        _agents(req)
    elif action != "get":
        _change(req, action)
    with req.store.read() as conn:
        return req.reply(MessageType.PLACEMENT_OK, view(conn, req.now))


def _change(req: Request, action: str) -> None:
    system = v.text(req.body, "system")
    if system not in systems.SYSTEMS:
        raise BadRequest(f"field 'system' must be one of {', '.join(systems.SYSTEMS)}")
    with req.store.read() as conn:
        old, new, _ = _asked(conn, action, req.body)
    _unchanged(req, _plain(old))
    confirmed = placement.loosens(old, new)
    if confirmed:
        what = (f"sending more {system} jobs to {', '.join(confirmed)}: "
                + ", ".join(f"{s.worker} after {s.wait_s:.0f}s" for s in new.steps))
        _confirm(req, what)
    with req.store.write() as conn:
        old, new, kept = _asked(conn, action, req.body)  # as it is now, not before the code
        _unchanged(req, _plain(old))
        if set(placement.loosens(old, new)) - set(confirmed):
            raise BadRequest("the order was changed meanwhile; look at it and ask again",
                             error_code="placement.changed")
        placement.save(conn, system, kept, str(req.caller), req.now)
        if (_plain(old), old.chosen) != (_plain(new), new.chosen):
            setting_changes.record(conn, node=None, setting=SETTING, how="placement", at=req.now,
                                   old={"system": system, "steps": _plain(old)},
                                   new={"system": system, "steps": _plain(new)},
                                   by=origin(req.caller))


def _confirm(req: Request, what: str) -> None:
    code = str(req.body.get("code") or "").strip()
    if not code:
        raise BadRequest(f"{what} needs your user's 2FA code, as more source would leave home",
                         error_code="placement.code_needed")
    code_check.confirm(code, what[:200], str(req.caller), asker=code_asker(req.caller))


def _agents(req: Request) -> None:
    """What an agent's pick does. Looser takes the code from a dev machine's key, which agents use
    all day, and from anyone while there is a node in another place."""
    with req.store.read() as conn:
        old, far = picks.level(conn), far_nodes.allowed(conn)
        known = {w["worker"] for w in workers.listing(conn)}
    _unchanged(req, old)
    level = v.text(req.body, "level", old["level"])
    never = sorted(set(v.strings(req.body, "never"))) if "never" in req.body else old["never"]
    if level not in picks.LEVELS:
        raise BadRequest(f"field 'level' must be one of {', '.join(picks.LEVELS)}")
    if unknown := set(never) - known - set(old["never"]):
        raise BadRequest(f"no node is called {', '.join(sorted(unknown))}", error_code="node.unknown")
    new = {"level": level, "never": never}
    if confirmed := picks.looser(old, new) and (bool(far) or dev_key(req.caller)):
        _confirm(req, "letting agents pick more nodes")
    with req.store.write() as conn:
        now = picks.level(conn)
        _unchanged(req, now)
        if (far_nodes.allowed(conn) or dev_key(req.caller)) and picks.looser(now, new) and not (confirmed and now == old):
            raise BadRequest("what agents may pick was changed meanwhile; look at it and ask again",
                             error_code="placement.changed")
        picks.set_level(conn, new)
        if now != new:
            setting_changes.record(conn, node=None, setting="agent_nodes", how="placement",
                                   at=req.now, old=now, new=new, by=origin(req.caller))
