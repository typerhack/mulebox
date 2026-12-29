"""This machine's mulebox off and on, step by step (design.md, Turning mulebox off).

Off: the mark first (common/off_mark.py), with what is on now, so nothing new is taken from that moment
and a run that stops half-way knows what to bring back; the node's pause at its coordinator; the wait
for what runs; then the services, and what a dev machine keeps running. `was` is written once: a second
`off` stops whatever it still finds and never changes that list. On: what `was` on, the pause lifted,
the mark gone last."""

from __future__ import annotations

import contextlib
import fcntl
import signal
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from mulebox.common import interrupts, off_mark, pause_text
from mulebox.common.config import client_config_path, load_node_config, node_config_path
from mulebox.common.errors import MuleboxError
from mulebox.power import dev, notes, processes, queue_link
from mulebox.power.queue_link import QueueLink
from mulebox.power.services_off import NodeServices
from mulebox.power.steps import PowerError, Say, Steps
from mulebox.runners import layout
from mulebox.worker import agent_off

ASK_EVERY_S = 2.0
WORKER_SAYS_S = 30.0  # how long a worker may take to say what it runs
OFF_AGAIN = "`mulebox off` again does what is left"
ON_AGAIN = "`mulebox on` again does what is left"


class _NoLink:
    """A coordinator that cannot be asked at all, such as a store that does not open."""

    def call(self, _msg: Any) -> Any:
        raise MuleboxError("the coordinator cannot be asked")


@dataclass
class Machine:
    """This machine's parts: a node's, for a dev machine None."""

    node: Any = None
    services: NodeServices | None = None
    queue: QueueLink | None = None
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic

    @property
    def coordinates(self) -> bool:
        return self.node is not None and "coordinator" in self.node.roles

    @property
    def works(self) -> bool:
        return self.node is not None and "worker" in self.node.roles


def here() -> Machine:
    if not node_config_path().exists():
        if not client_config_path().exists() and off_mark.read() is None:
            raise MuleboxError("mulebox is not set up on this machine: it is no node, and no dev "
                               "machine of one", error_code="config.client")
        return Machine()
    from mulebox.services.manager import for_platform
    from mulebox.worker.commands import open_link
    from mulebox.worker.paths import NodePaths

    node = load_node_config()
    paths = NodePaths.from_config(node.roots)
    try:
        link = open_link(node, paths)
    except (MuleboxError, OSError):
        link = _NoLink()
    return Machine(node, NodeServices(for_platform(), paths), QueueLink(link, node.name))


@contextlib.contextmanager
def alone() -> Iterator[None]:
    """One `off` or `on` at a time on a machine."""
    where = off_mark.path().with_name("off.lock")
    where.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    with open(where, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise PowerError("another `mulebox off` or `mulebox on` is at work on this machine; Ctrl-C "
                             "there stops one that waits for jobs") from None
        yield


@contextlib.contextmanager
def _to_the_end() -> Iterator[None]:
    """Ctrl-C, or a terminal that closes, no longer stops what is under way: half stopped is worse."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    before = {sig: signal.signal(sig, signal.SIG_IGN) for sig in (signal.SIGINT, signal.SIGHUP)}
    try:
        yield
    finally:
        for sig, handler in before.items():
            signal.signal(sig, handler)


# --- off ------------------------------------------------------------------------------------------

def turn_off(m: Machine, by: dict[str, Any], why: str | None, say: Say, now: bool = False) -> None:
    mark = off_mark.read()
    fresh = mark is None or not isinstance(mark.get("was"), dict)
    if mark is None or fresh:
        was = {**(m.services.on() if m.services else {}), "icon": dev.icon_was()}
        mark = {"v": 1, "since": time.time(), "by": by, "why": why, "was": was}
    elif mark.get("state") == off_mark.OFF:
        say(f"mulebox is {off_mark.describe(mark)}; looking for anything that still runs")
    else:
        say(f"going on: mulebox is {off_mark.describe(mark)}")
    if m.services:
        if mark.get("state") != off_mark.OFF:
            for line in notes.before(m.services):
                say(line)
        _no_upgrade(m)
    mark["state"] = off_mark.TURNING_OFF
    off_mark.write(mark)
    try:
        with interrupts.killed_as(interrupts.as_ctrl_c):
            if m.works:
                _pause(m, mark, by, why, say)
                _let_end(m, mark, say, now)
    except BaseException:  # Ctrl-C, or anything that kept it from getting as far as a stop
        if fresh:
            _undo(m, mark, say)
        else:
            say(f"stopped waiting; {OFF_AGAIN}, `mulebox on` turns it on again")
        raise
    with _to_the_end():
        steps = Steps(say)
        if m.services:
            m.services.stop(steps)
        dev.icon_off(steps, m.sleep, m.clock)
        dev.session_off(steps, m.sleep, m.clock)
        dev.page_off(steps, m.sleep, m.clock)
        dev.open_dashboards_off(steps, processes.listing())
        steps.end(OFF_AGAIN)
        off_mark.write({**mark, "state": off_mark.OFF})
    for line in notes.after(m):
        say(line)


def _no_upgrade(m: Machine) -> None:
    """An upgrade that installs now would be cut in half, and starts the services at its end."""
    rows = (m.queue.rows() if m.queue else None) or []
    for job_id, row in queue_link.running(rows, m.node.name).items():
        if row.get("kind") == queue_link.UPGRADE:
            raise PowerError(f"an upgrade installs on this node now ({job_id}); try again once it has "
                             "ended")


def _pause(m: Machine, mark: off_mark.Mark, by: dict[str, Any], why: str | None, say: Say) -> None:
    if mark.get("paused") or mark["was"].get("paused"):
        return  # an earlier run did
    paused = m.queue.pause(by, why) if m.queue else None
    if paused is None:
        mark["untold"] = True
        if not m.coordinates:
            say("the coordinator could not be told, so its queue will show this node as offline; its "
                "worker takes no new job")
    else:
        mark.pop("untold", None)
        mark["paused"] = paused
        if not paused:
            mark["was"]["paused"] = True  # by its owner, before: `on` leaves it so
        say(f"{m.node.name} takes no new job")
    off_mark.write(mark)


def _running(m: Machine, mark: off_mark.Mark) -> dict[str, str] | None:
    """Job id -> how a line names it; None when it is not known now."""
    assert m.services is not None and m.queue is not None
    if not mark.get("untold"):
        rows = m.queue.rows()
        if rows is None:
            return None
        found = queue_link.running(rows, m.node.name)
        if not m.services.worker_runs():  # its jobs ended with it; a runner's run may go on
            found = {k: r for k, r in found.items() if r.get("kind") == queue_link.RUNNER}
        return {job_id: queue_link.named(row) for job_id, row in found.items()}
    busy = {f.name: f"the GitHub run on runner {f.name}" for f in m.services.runners()
            if layout.is_busy(f)}
    if not m.services.worker_runs():
        return busy
    said = agent_off.read(m.services.paths)
    if said is None or said.get("at", 0) < mark["since"]:
        return None
    return {**{job_id: f"{job_id} ({project})" for job_id, project in said["jobs"].items()}, **busy}


def _let_end(m: Machine, mark: off_mark.Mark, say: Say, now: bool) -> None:
    until, told = m.clock() + WORKER_SAYS_S, None
    while True:
        found = _running(m, mark)
        if found is None:
            if now:
                say("what runs here could not be read; it is stopped as it is")
                return
            if m.clock() >= until:
                raise PowerError("what runs on this node could not be read, so its end cannot be "
                                 "waited for; `mulebox off --now` does not wait")
            m.sleep(ASK_EVERY_S)
            continue
        until = m.clock() + WORKER_SAYS_S
        if now:
            for name in found.values():
                say(f"not waited for, ends interrupted: {name}")
            return
        if told is None and found:
            say(f"waiting for {len(found)} to end: {', '.join(found.values())}")
            say("Ctrl-C stops waiting and leaves mulebox on; `mulebox off --now` does not wait")
        for job_id in [k for k in told or {} if k not in found]:
            rows = (m.queue.rows() if m.queue and not mark.get("untold") else None) or []
            say(f"{told[job_id]}: {queue_link.outcome(rows, job_id)}"
                + (f"; {len(found)} left" if found else ""))
        told = found
        if not found:
            return
        m.sleep(ASK_EVERY_S)


def _undo(m: Machine, mark: off_mark.Mark, say: Say) -> None:
    """Nothing was stopped yet: as if `off` had not been run."""
    if mark.get("paused") and not (m.queue and m.queue.resume()):
        say(f"the pause of {m.node.name} could not be lifted: `mulebox machine resume {m.node.name}`")
    off_mark.remove()
    say("mulebox stays on"
        + (", and the node takes jobs again" if mark.get("paused") else ""))


# --- on -------------------------------------------------------------------------------------------

def turn_on(m: Machine, say: Say) -> None:
    mark = off_mark.read()
    if mark is None:
        say("mulebox is on; it was not turned off with `mulebox off`")
        return
    was = mark.get("was")
    if not isinstance(was, dict):
        was = _guessed(m, say)
    off_mark.write({**mark, "was": was, "state": off_mark.TURNING_ON})
    with _to_the_end():
        steps = Steps(say)
        if m.services:
            m.services.start(steps, was)
        dev.icon_on(steps, was.get("icon"))
        steps.end(ON_AGAIN)
        if mark.get("paused") and m.queue:
            steps.do(f"the pause of {m.node.name}", lambda: _resumed(m), None)
            steps.end(ON_AGAIN)
        off_mark.remove()
    if was.get("paused"):
        say(f"{m.node.name} was paused before it was turned off, and still is; `mulebox machine resume "
            f"{m.node.name}` lets it take jobs")
    say(f"mulebox is on again; it was off since {off_mark.when(mark.get('since'))}, by "
        f"{pause_text.who(mark)}")


def _resumed(m: Machine) -> None:
    assert m.queue is not None
    if not m.queue.resume():
        raise PowerError("the coordinator could not be told, so it still gives this node no job")


def _guessed(m: Machine, say: Say) -> dict[str, Any]:
    from mulebox.services.base import wanted

    say("the list of what was on cannot be read, so the services this node's roles need are started; "
        "GitHub runners and the bar icon are yours to start (`mulebox runner list`, `mulebox tray on`)")
    return {"services": wanted(m.node.roles) if m.node else [], "runners": [], "icon": None}
