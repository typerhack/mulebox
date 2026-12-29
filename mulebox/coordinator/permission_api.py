"""`permission`: a dev machine's questions to the owner (permission_asks.py; design.md, M36.5).

A device away from home, about its own alone:
- `ask` {kind, project}: the question's id, asked anew or the one that waits.
- `read` {ask}, `list`: as they stand, by what the gateway lets the device do now.
- `wait` {ask}: held until the question is answered, declined or worth a new look, HOLD_S at most
  (`wait`, below). The command that was refused waits here, told at once and never asking in between.
- `decline` {ask}: "Not now", which the page on the dev machine sends. No code: it gives nothing.
- `look`: something was changed from the page; whoever waits looks again.
None of them allows anything: a yes is the gateway's (`remote_change`), with the owner's code.

The owner, for the node's dashboard (dashboard/permission_api.py): `decline` {ask}, `answered` {ask}
after the gateway took the yes, `seen` {ids} for the changes from away under To know.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, BinaryIO

from mulebox.common import away_allow
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import permission_asks, principal
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.lineio import write_message
from mulebox.coordinator.permission_asks import May
from mulebox.coordinator.store import Store

HOLD_S = 50.0  # under what a proxy or a phone's network keeps a quiet connection open
LOOK_S = 1.0
SAY_S = 10.0
OWNER_ACTIONS = ("decline", "answered", "seen")


def may_of(caller: principal.Principal) -> May:
    """What the caller may do, from the gateway's header. With no key it can own no question."""
    if caller.role != principal.DEVICE_ROLE or not caller.key:
        raise BadRequest("only a dev machine away from home asks for a permission")
    return May(caller.key, caller.name or "", caller.projects or frozenset(), caller.compose)


def settle(store: Store, caller: principal.Principal, now: float) -> None:
    """Every request of a device brings what it may do now: a yes given elsewhere closes its question."""
    if caller.role != principal.DEVICE_ROLE or not caller.key:
        return
    may = may_of(caller)
    with store.read() as conn:
        if not permission_asks.unsettled(conn, may):
            return
    with store.write() as conn:
        permission_asks.settle(conn, may, now)


def handle(req: Request) -> Message:
    action = v.text(req.body, "action")
    if req.caller.role == principal.DEVICE_ROLE:
        return req.reply(MessageType.PERMISSION_OK, _device(req, action, may_of(req.caller)))
    if action not in OWNER_ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(OWNER_ACTIONS)}")
    with req.store.write() as conn:
        if action == "seen":
            permission_asks.mark_seen(conn, [one[:300] for one in v.strings(req.body, "ids")][:50])
            return req.reply(MessageType.PERMISSION_OK, {})
        ask_id = permission_asks.get(conn, v.text(req.body, "ask"))["ask_id"]
        if action == "answered":
            permission_asks.answered(conn, ask_id, req.now)
        else:
            permission_asks.decline(conn, ask_id, str(v.text(req.body, "by", "the owner")), req.now)
    return req.reply(MessageType.PERMISSION_OK, {"id": ask_id})


def _device(req: Request, action: str, may: May) -> dict[str, Any]:
    if action == "list":
        with req.store.read() as conn:
            return {"asks": permission_asks.waiting(conn, [may], req.now)}
    if action == "look":
        with req.store.write() as conn:
            permission_asks.wake(conn, may.key, req.now)
        return {}
    if action == "ask":
        return {"ask": _ask(req, may)}
    with req.store.write() as conn:
        row = permission_asks.get(conn, v.text(req.body, "ask"), may.key)
        if action == "decline":
            permission_asks.decline(conn, row["ask_id"], f"device {may.name}", req.now)
            row = permission_asks.get(conn, row["ask_id"], may.key)
        return {"ask": permission_asks.view(row, may, req.now)}


def _ask(req: Request, may: May) -> dict[str, Any] | None:
    kind, project = permission_asks.checked(req.body.get("kind"), req.body.get("project"))
    if may.has(kind, project):
        return {"id": None, "kind": kind, "about": project, "device": may.name,
                "state": permission_asks.ALLOWED}
    if kind == permission_asks.COMPOSE and project not in may.projects:
        raise BadRequest(f"{project} itself is not allowed from away yet: ask for that first",
                         error_code="remote.project_not_allowed")
    with req.store.write() as conn:
        return permission_asks.ask(conn, may, kind, project, req.now)


def with_question(store: Store, caller: principal.Principal, cannot: BadRequest, body: dict[str, Any],
                  at_node: str | None, now: float) -> BadRequest:
    """The refusal of a compose job with its question for the owner, where the gateway takes one;
    else as it is. A client that does not say it knows questions gets the refusal as it is too, while the
    question waits for the owner all the same."""
    if not (caller.asks and caller.key and cannot.error_code == "remote.compose_refused"):
        return cannot
    try:
        kind, name = permission_asks.checked(permission_asks.COMPOSE, body.get("project"))
    except BadRequest:
        return cannot
    with store.write() as conn:
        asked = permission_asks.ask(conn, may_of(caller), kind, name, now)
    if asked is None or not away_allow.takes_questions(body):
        return cannot
    fix, fields = away_allow.asked(asked, at_node, cannot.ask or {})
    said_no = asked["state"] == permission_asks.DECLINED
    return BadRequest(str(cannot), error_code="remote.ask_declined" if said_no else cannot.error_code,
                      fix=fix, ask=fields)


def wait(store: Store, msg: Message, stdout: BinaryIO, *, caller: principal.Principal,
         clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
         hold_s: float = HOLD_S) -> int:
    """Answers `wait`. What the caller may do is as it was when the request began, so after a yes the
    command asks once more and reads it from the gateway's new header."""
    may, ask_id, started = may_of(caller), v.text(msg.body, "ask"), clock()
    said: float | None = None
    try:
        while True:
            now = clock()
            with store.read() as conn:
                row = permission_asks.get(conn, ask_id, may.key)
            one = permission_asks.view(row, may, now)
            woken = row["woken_at"] is not None and row["woken_at"] >= started
            if one["state"] != permission_asks.WAITING or woken or now - started >= hold_s:
                break
            if said is None or now - said >= SAY_S:
                with store.write() as conn:
                    permission_asks.waits(conn, ask_id, now)
                said = now
            sleep(LOOK_S)
        write_message(stdout, Message(MessageType.PERMISSION_OK, msg.request_id,
                                      {"ask": one, "look": woken}))
    except (BrokenPipeError, ConnectionResetError):
        with store.write() as conn:
            permission_asks.waits(conn, ask_id, None)
        raise
    return 0
