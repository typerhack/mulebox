"""The `machine` request: drain, resume or remove one worker (`mulebox machine`, docs/install.md).

- `drain`: the worker finishes what it runs and claims no new job; the reply lists `running`, so
  the caller can wait for an empty list. A GitHub runner on it still takes CI jobs: stop the
  runner too (docs/install.md, More machines).
- `resume`: it claims again.
- Both with `off`: a node that turns itself off or on (`mulebox off`, power/queue_link.py), over its own key
  if it is another machine. It never replaces a pause made before (`already` in the reply), and lifts
  only its own: a node does not undo what its owner paused.
- `check`: it runs its health checks at its next claim or heartbeat and reports them
  (coordinator/health.py), so after a fix a resting node takes jobs at once; it checks the
  internet too.
- `check-internet`: it checks only whether it reaches the internet, at once (coordinator/internet.py).
- `remove`: the coordinator forgets it. Refused while it is online, as its next claim would bring
  it back, and while a job runs on it or a CI job waits for it. Its key is taken off by the
  client (`mulebox authorize-worker --remove`), which can reach the coordinator's files.
"""

from __future__ import annotations

import sqlite3

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import health, internet, pause_notes, workers
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict, NotFound

ACTIONS = ("drain", "resume", "remove", "check", "check-internet")


def running_on(conn: sqlite3.Connection, worker: str) -> list[str]:
    """Unfinished jobs on `worker`, or CI jobs waiting for its runner."""
    rows = conn.execute("SELECT job_id FROM jobs WHERE state != 'finished' "
                        "AND (worker = ? OR pinned_worker = ?) ORDER BY seq", (worker, worker))
    return [row[0] for row in rows]


def machine(req: Request) -> Message:
    name, action = v.text(req.body, "worker"), v.text(req.body, "action")
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    already = None
    with req.store.write() as conn:
        found = workers.get(conn, name)
        if found is None:
            raise NotFound(f"no machine {name!r}", error_code="node.unknown")
        running = running_on(conn, name)
        if action == "remove":
            if workers.is_online(found, req.now):
                raise Conflict(f"{name} is online; stop it first, on that machine: "
                               "`mulebox service stop worker`")
            if running:
                raise Conflict(f"{name} still has {len(running)} job(s): {', '.join(running)}")
            workers.forget(conn, name)
        elif action == "check":
            health.ask_check(conn, name, req.now)
        elif action == "check-internet":  # Check now for the internet alone (M33.16)
            internet.ask(conn, name, req.now)
        elif req.body.get("off") is True:
            already = _by_off(req, conn, name, action, bool(found.get("draining")))
        else:
            was_draining = bool(found.get("draining"))
            workers.set_draining(conn, name, action == "drain")
            # `drain --wait` asks again to learn what still runs: that keeps the first note.
            if action != "drain":
                pause_notes.drop(conn, "machine", name)
            elif not was_draining or "by" in req.body or (  # its owner's now, also said by no one
                    pause_notes.read(conn, "machine", name) or {}).get("off") is True:
                pause_notes.write(conn, "machine", name, req.body.get("by"),
                                  req.body.get("why"), req.now)
    return req.reply(MessageType.MACHINE_OK, {"worker": name, "action": action,
                                              "running": running,
                                              **({} if already is None else {"already": already})})


def _by_off(req: Request, conn: sqlite3.Connection, name: str, action: str, draining: bool) -> bool:
    """The node's own `mulebox off` and `on`; whether another pause is in force."""
    note = pause_notes.read(conn, "machine", name) or {}
    others = draining and note.get("off") is not True
    if others:
        return True
    workers.set_draining(conn, name, action == "drain")
    if action == "drain":
        pause_notes.write(conn, "machine", name, req.body.get("by"), req.body.get("why"), req.now,
                          off=True)
    else:
        pause_notes.drop(conn, "machine", name)
    return False
