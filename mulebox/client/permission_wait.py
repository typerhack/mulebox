"""A job sent from away that the owner has yet to allow (design.md, A permission asked for where the
person is, M36.5): the node keeps the question, the agent is told at once what to give its user, and
the command waits WAIT_S for the answer and then sends the same job itself.

The wait is one request the node holds until there is something to say (`permission`, `wait`;
coordinator/permission_api.py), opened again when it ends: nothing is asked in between, and a network
that goes and comes back costs one of them. What is allowed is never read from the answer: the job is
sent again, and the node decides as for any other. A command that cannot wait (`--detach`) ends with
the question in its error. A node or gateway from before questions has none, and its refusal stands.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TextIO

from mulebox.client import json_end, report, send_job
from mulebox.client.remote import CoordinatorError, request
from mulebox.common import away_allow
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message, MessageType
from mulebox.common.relay_call import RelayRefused
from mulebox.common.ssh import RemoteTimeout, SSHUnavailable

WAIT_S = 600.0
LOST_S = 10.0
# Not an answer: the node restarts for an upgrade, or this device has enough streams open.
_PASSING = frozenset({"remote.entry_down", "remote.limit"})


@dataclass
class Waiter:
    """How a command that may wait says so, and its clock."""

    err: TextIO
    waits: bool = True
    sleep: Callable[[float], None] = field(default=time.sleep)
    clock: Callable[[], float] = field(default=time.monotonic)

    def say(self, line: str) -> None:
        report.status(self.err, line)


def submit(remote: Any, body: dict[str, Any], waiter: Waiter) -> Message:
    """`body` sent; where only the owner's word is missing, asked for and sent again after it."""
    while True:
        try:
            return send_job.submit(remote, body)
        except (CoordinatorError, RelayRefused) as exc:
            asked = question(remote, exc, str(body.get("project") or ""))
            if asked is None:
                raise
            fix, ask = asked
            if ask["state"] == "declined":
                raise _no(ask, fix, exc) from None
            if not waiter.waits:
                raise _with(exc, fix, ask) from None
            _tell(ask, waiter)
            if not _wait(remote, ask, waiter):
                raise _with(exc, "no answer came in 10 minutes, so this command gave up; the question "
                            f"still waits. {fix[0].upper()}{fix[1:]}", ask) from None


def question(remote: Any, exc: MuleboxError, project: str) -> away_allow.Allow | None:
    """The question the node keeps for this refusal, None where there is none: any other refusal, a
    node or gateway from before questions, a device with too many of them."""
    if exc.ask and isinstance(exc.ask.get("id"), str):
        return exc.fix, dict(exc.ask)
    if exc.error_code != "remote.code_needed" or not isinstance(exc, RelayRefused):
        return None
    return ask_for(remote, "project", project)


def ask_for(remote: Any, kind: str, project: str) -> away_allow.Allow | None:
    """Has the node keep the question; None where it cannot."""
    try:
        one = remote.call(request(MessageType.PERMISSION, action="ask", kind=kind,
                                  project=project)).body.get("ask")
    except MuleboxError:
        return None
    if not isinstance(one, dict) or not one.get("id"):
        return None
    _, before = (away_allow.use if kind == "project" else away_allow.compose)(project, one["device"])
    return away_allow.asked(one, None, before)


def _with(exc: MuleboxError, fix: str, ask: dict[str, Any]) -> MuleboxError:
    exc.fix, exc.ask = fix, ask
    return exc


def _no(ask: dict[str, Any], fix: str, exc: MuleboxError | None = None) -> MuleboxError:
    code = "remote.ask_declined"
    return CoordinatorError(f"your user said not now to: {ask['question']} Nothing was uploaded",
                            code, error_code=code, fix=fix, ask={**ask, "state": "declined"})


def _tell(ask: dict[str, Any], waiter: Waiter) -> None:
    """All an agent needs, before the wait."""
    waiter.say("your user must allow this first; nothing was uploaded. Give them this question and "
               "this command now, as they are:")
    waiter.say(f"  {ask['question']}")
    waiter.say(f"  {ask['command']}")
    waiter.say("they answer on the page it opens, with a code from their authenticator app. Never ask "
               "for the code")
    waiter.say("waiting for the answer, 10 minutes at most: once they allow it, the job starts by "
               "itself. Do not send it again meanwhile")
    if json_end.active():
        waiter.err.write(json.dumps({"event": "ask", **ask}) + "\n")
    waiter.err.flush()


def _wait(remote: Any, ask: dict[str, Any], waiter: Waiter) -> bool:
    """Whether to send the job again; False when nobody answered. Raises on "Not now"."""
    until, lost = waiter.clock() + WAIT_S, False
    while waiter.clock() < until:
        try:
            said = remote.call(request(MessageType.PERMISSION, action="wait", ask=ask["id"])).body
        except (SSHUnavailable, RemoteTimeout, CoordinatorError, RelayRefused) as exc:
            if not remote.route.relay:
                return True  # at home again, where nothing of this is refused
            if not isinstance(exc, (SSHUnavailable, RemoteTimeout)) and exc.error_code not in _PASSING:
                raise
            if not lost:
                waiter.say("the node does not answer; still waiting, and the question stands")
            lost = True
            waiter.sleep(LOST_S)
            remote.dropped()  # the network may be another one by now
            if not remote.route.relay:
                return True
            continue
        if lost:
            waiter.say("the node answers again; still waiting for your user")
            lost = False
        one = said.get("ask") or {}
        if one.get("state") == "allowed":
            waiter.say("your user allowed it; sending the job")
            return True
        if one.get("state") == "declined":
            raise _no(ask, away_allow.declined(one))
        if not said.get("look") and one.get("state") != "waiting":
            return False  # ended, or taken back: nothing to wait for
    return False
