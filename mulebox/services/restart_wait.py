"""A restart that waits for running jobs (M16.6; docs/install.md, Restarting the services).

    mulebox service restart --when-idle [--detach] <name>...
    mulebox service restart-wait <job-id> <name>...      started apart by the line above

A plain `restart` stops the worker's running jobs as `interrupted` (exit 75). With `--when-idle`
the restart is a row in the line instead, like an upgrade sent with `setup --queued`
(coordinator/upgrades.py): it goes first, nothing new starts on this machine while it waits, and
it shows in `mulebox queue` and on the dashboard ("restart of worker waits for 1 job"). A waiter
started apart (services `detach`), so it outlives the services it restarts and the terminal,
asks for its turn; on it, it restarts the services in the order given and reports each one's
state. This command follows the row until it ends and says what changes; Ctrl-C or `--detach`
leaves it to the waiter.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from typing import Any

from mulebox.common import off_mark
from mulebox.common.errors import MuleboxError
from mulebox.coordinator.validate import check_job_id
from mulebox.services.base import MISSING, RUNNING, settled_state
from mulebox.services.manager import for_platform
from mulebox.worker import upgrade_wait

FOLLOW_EVERY_S = 2.0
LINK_PATIENCE_S = 120.0  # a coordinator on this machine may be restarting
_TOO_OLD = "field 'version'"  # what a coordinator before restarts in line answers

Say = Callable[[str], None]


def when_idle(names: Sequence[str], detach: bool, say: Say) -> int:
    """Put the restart in line, start its waiter, then follow it unless `detach`."""
    from mulebox.client.actor import who_text

    manager = for_platform()
    if missing := [n for n in names if manager.state(n) == MISSING]:
        raise MuleboxError(f"{', '.join(missing)} is not installed on this node; "
                           "`mulebox service status` lists what it runs")
    node, link, _ = upgrade_wait.open_node()
    try:
        made = upgrade_wait.call(link, action="queue", worker=node.name, restart=list(names),
                                 first=True, client=f"restart by {who_text()}")
    except MuleboxError as exc:
        if _TOO_OLD in str(exc):
            raise MuleboxError("the coordinator is older than restarts that wait (1.85.0): "
                               "upgrade it with `mulebox setup`, or restart without "
                               "--when-idle once the jobs end") from exc
        raise
    job_id = made["job_id"]
    try:
        manager.detach(f"mulebox-restart-{job_id.lower()}", [
            upgrade_wait._PROGRAM, "service", "restart-wait", job_id, *names])
    except MuleboxError as exc:
        _give_up(link, job_id)
        raise MuleboxError(f"could not start the restart's waiter: {exc}") from exc
    place = f" (#{made['position']} in line)" if made.get("position") else ""
    say(f"restart of {', '.join(names)} is in line as {job_id}{place}; nothing new starts on "
        f"{node.name} until it is done")
    if detach:
        say(f"it restarts by itself; take it back while it waits: mulebox cancel {job_id}")
        return 0
    try:
        return follow(link, job_id, names, say)
    except KeyboardInterrupt:
        say(f"left in line: it restarts by itself; take it back: mulebox cancel {job_id}")
        return 130


def _give_up(link: Any, job_id: str) -> None:
    from mulebox.common.protocol import MessageType
    from mulebox.worker.link import request

    try:
        link.call(request(MessageType.CANCEL, job_id=job_id))
    except (MuleboxError, OSError):
        pass  # a waiter that never asks lets the row go after its lease (upgrades.TURN_LEASE_S)


def waiting_text(seen: dict[str, Any]) -> str:
    """What a waiting row waits for, in one line."""
    running = seen.get("running") or []
    if running:
        jobs = ", ".join(f"{r['job_id']} ({r['project']} {r['job']})" for r in running)
        return f"waiting for {len(running)} running job(s): {jobs}"
    return f"waiting: {seen.get('waiting_for') or 'its turn'}"


def follow(link: Any, job_id: str, names: Sequence[str], say: Say,
           sleep: Callable[[float], None] = time.sleep,
           clock: Callable[[], float] = time.monotonic) -> int:
    """Say each change of the row until it ends; 0 if every service runs after it."""
    told, lost_since = None, None
    while True:
        try:
            seen = upgrade_wait.call(link, action="look", job_id=job_id)
            lost_since = None
        except (MuleboxError, OSError) as exc:
            lost_since = lost_since or clock()
            if clock() - lost_since > LINK_PATIENCE_S:
                raise MuleboxError(f"lost the coordinator while following {job_id}: {exc}; "
                                   f"the restart goes on: mulebox service status") from exc
            sleep(FOLLOW_EVERY_S)
            continue
        if seen.get("outcome"):
            return _ended(seen, names, say)
        text = (f"restarting {', '.join(names)}" if seen["state"] != "queued"
                else waiting_text(seen))
        if text != told:
            say(text)
            told = text
        sleep(FOLLOW_EVERY_S)


def _ended(seen: dict[str, Any], names: Sequence[str], say: Say) -> int:
    manager = for_platform()
    states = {name: settled_state(manager, name) for name in names}
    for name, state in states.items():
        say(f"{name} is {state}")
    if seen["outcome"] == "passed" and all(s == RUNNING for s in states.values()):
        say(f"restarted {', '.join(names)}; the line goes on")
        return 0
    if seen["outcome"] == "passed":
        say("not every service runs: mulebox service logs " + " ".join(names))
        return 1
    say(f"the restart ended {seen['outcome']}: mulebox status {seen['job_id']} from a dev "
        f"machine has its log; mulebox service logs {' '.join(names)}")
    return 1


def restart_each(names: Sequence[str]) -> tuple[bool, str]:
    """Restart the services in order: whether all run after, and what to log."""
    manager, lines, ok = for_platform(), [], True
    for name in names:
        try:
            manager.restart(name)
            state = settled_state(manager, name)
        except MuleboxError as exc:
            state = f"failed: {exc}"
        lines.append(f"restarted {name}: {state}")
        ok = ok and state == RUNNING
    return ok, "\n".join(lines) + "\n"


def wait_and_restart(job_id: str, names: Sequence[str],
                     sleep: Callable[[float], None] = time.sleep,
                     clock: Callable[[], float] = time.monotonic) -> int:
    """The waiter: the turn, the restart, then the report, tried again while the coordinator
    comes back."""
    job_id = check_job_id(job_id)
    _, link, _ = upgrade_wait.open_node()
    if not upgrade_wait.wait_turn(link, job_id):
        return 0  # cancelled, or let go
    try:
        with off_mark.changing("restarting a service"):
            ok, log = restart_each(names)
    except MuleboxError as exc:  # turned off meanwhile: `mulebox on` starts them afresh anyway
        ok, log = False, f"not restarted: {exc}\n"
    print(log, end="", flush=True)
    end = clock() + LINK_PATIENCE_S
    while True:
        try:
            _, link, _ = upgrade_wait.open_node()  # a restarted coordinator: a fresh link
            upgrade_wait.call(link, action="done", job_id=job_id, passed=ok, log=log)
            return 0 if ok else 1
        except (MuleboxError, OSError) as exc:
            if clock() > end:
                print(f"mulebox: could not report the restart: {exc}", file=sys.stderr)
                return 1
            sleep(upgrade_wait.ASK_EVERY_S)
