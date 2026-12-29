"""This machine's mulebox off and on, step by step (design.md, Turning mulebox off).

Off: the mark first (common/off_mark.py), with what is on now, so nothing new is taken from that moment
and a run that stops half-way knows what to bring back; the node's pause at its coordinator; the wait
for what runs (wait.py); then the services, and what a dev machine keeps running. `was` is written
once: a second `off` stops whatever it still finds and never changes that list. On: what `was` on, the
pause lifted, the mark gone last. An `off` that is undone is an `on` for the little it had stopped."""

from __future__ import annotations

import contextlib
import signal
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from mulebox.common import interrupts, off_mark, pause_text
from mulebox.common.config import client_config_path, load_node_config, node_config_path
from mulebox.common.errors import MuleboxError
from mulebox.power import dev, notes, processes, queue_link, wait
from mulebox.power.queue_link import QueueLink
from mulebox.power.services_off import NodeServices
from mulebox.power.steps import PowerError, Say, Steps
from mulebox.runners import supervise

OFF_AGAIN = "`mulebox off` again does what is left"
ON_AGAIN = "`mulebox on` again does what is left"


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
    return Machine(node, NodeServices(for_platform(), paths),
                   QueueLink(lambda: open_link(node, paths), node.name))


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
    fresh = mark is None
    if mark is None:
        was = {**(m.services.on() if m.services else {}), "icon": dev.icon_was()}
        mark = {"v": 1, "since": time.time(), "by": by, "why": why, "was": was}
    elif not isinstance(mark.get("was"), dict):  # what was on is lost: `on` must know that it is
        mark = {"v": 1, "since": time.time(), "by": by, "why": why, **mark}
        say("the list of what was on cannot be read; `mulebox on` will start the services this node's roles "
            "need")
    elif mark.get("state") == off_mark.OFF:
        say(f"mulebox is {off_mark.describe(mark)}; looking for anything that still runs")
    else:
        say(f"going on: mulebox is {off_mark.describe(mark)}")
    if m.services:
        if mark.get("state") != off_mark.OFF:
            for line in notes.before(m.services):
                say(line)
        _no_install(m)  # before the mark too: an install that meets it at its end would be undone
        mark["node"] = m.node.name
    mark["state"] = off_mark.TURNING_OFF
    try:
        with interrupts.killed_as(interrupts.as_ctrl_c):
            off_mark.write(mark)
            if m.services:
                _no_install(m)  # after it: from here on an install refuses to begin
            if m.works:
                _pause(m, mark, by, why, say)
                _no_upgrade(m, mark)
                wait.let_end(m, mark, say, now)
    except BaseException:  # Ctrl-C, or anything that kept it from getting as far as the end
        if fresh:
            _undo(m, mark, say)
        else:
            say(f"stopped waiting; {OFF_AGAIN}, `mulebox on` turns it on again")
        raise
    with _to_the_end():
        steps = Steps(say)
        if m.services:
            m.services.stop(steps, m.queue.let_go)
        dev.icon_off(steps, m.sleep, m.clock)
        dev.session_off(steps, m.sleep, m.clock)
        dev.page_off(steps, m.sleep, m.clock)
        dev.open_dashboards_off(steps, processes.listing())
        steps.end(OFF_AGAIN)
        off_mark.write({**mark, "state": off_mark.OFF})
        for line in notes.after(m):
            say(line)


def _no_install(m: Machine) -> None:
    """An installer at work here would be cut in half, and starts the services at its end. It looks for
    the mark once it runs, and this looks for it once the mark is there: one of them sees the other."""
    lines = supervise.ps_commands()
    if lines is None:
        raise PowerError("the processes of this machine cannot be listed, so an upgrade that installs now "
                         "would not be seen")
    if processes.installs(lines, m.services.paths.staging):
        raise PowerError("an upgrade installs on this node now; try again once it has ended")


def _no_upgrade(m: Machine, mark: off_mark.Mark) -> None:
    """One that has its turn and does not install yet, such as its download. From the mark on none gets
    a turn (coordinator/upgrades.py); where the coordinator cannot be asked, the look for an installer
    above is all there is, and enough: that one refuses because of the mark."""
    rows = None if mark.get("untold") else m.queue.rows()
    for job_id, row in queue_link.running(rows or [], m.node.name).items():
        if row.get("kind") == queue_link.UPGRADE:
            raise PowerError(f"an upgrade installs on this node now ({job_id}); try again once it has "
                             "ended")


def _pause(m: Machine, mark: off_mark.Mark, by: dict[str, Any], why: str | None, say: Say) -> None:
    """Asked each time, whatever an earlier run wrote. `paused` is written before the coordinator is
    asked, so a pause whose answer never came is lifted too."""
    mark.update(paused=True, untold=True)
    off_mark.write(mark)
    said = m.queue.pause(by, why)
    mark["paused"], mark["untold"] = said in (queue_link.OWN, None), said in (queue_link.REFUSED, None)
    mark["owner_paused"] = said == queue_link.OWNERS
    off_mark.write(mark)
    if not mark["untold"]:
        say(f"{m.node.name} takes no new job")
    elif not m.coordinates:
        say("the coordinator could not be told, so its queue will show this node as offline; its "
            "worker takes no new job")


def _undo(m: Machine, mark: off_mark.Mark, say: Say) -> None:
    """Nothing but idle runners was stopped yet: as if `off` had not been run."""
    try:
        with _to_the_end():
            _bring_back(m, mark, {"runners": mark.get("resting") or []}, say)
    except (MuleboxError, OSError) as exc:
        say(f"mulebox stays on, but not all is as before, and this node still takes no job: {exc}")
        return
    say("mulebox stays on" + (", and the node takes jobs again" if mark.get("paused") and not
                              mark.get("owner_paused") else ""))


# --- on -------------------------------------------------------------------------------------------

def turn_on(m: Machine, say: Say) -> None:
    mark = off_mark.read()
    if mark is None:
        say("mulebox is on; it was not turned off with `mulebox off`")
        return
    was = mark.get("was")
    if not isinstance(was, dict):
        was, mark = _guessed(m, say), {**mark, "paused": True}  # it may have been
    with _to_the_end():
        _bring_back(m, mark, was, say)
        if mark.get("owner_paused"):
            say(f"{m.node.name} was paused by its owner, and still is; `mulebox machine resume "
                f"{m.node.name}` lets it take jobs")
        say(f"mulebox is on again; it was off since {off_mark.when(mark.get('since'))}, by "
            f"{pause_text.who(mark)}")


def _bring_back(m: Machine, mark: off_mark.Mark, was: dict[str, Any], say: Say) -> None:
    """Start what `was` on, lift the pause made by `off`, and take the mark away last of all: until then
    the worker takes no job (worker/agent_off.py), so nothing begins that a second `off` would cut."""
    off_mark.write({**mark, "state": off_mark.TURNING_ON})
    steps = Steps(say)
    if m.services:
        m.services.start(steps, was)
    if mark.get("paused") and m.queue:
        steps.do(f"the pause of {m.node.name}", lambda: _lift(m, mark), None)
    steps.end(ON_AGAIN)
    off_mark.remove()
    icon = Steps(say)  # after the mark: an icon that fails keeps no node from its jobs
    dev.icon_on(icon, was.get("icon"))
    if icon.failed:
        say("mulebox is on without its icon; `mulebox tray on` brings it back")


def _lift(m: Machine, mark: off_mark.Mark) -> None:
    """Only a pause made by `off` goes. A coordinator that refuses to be asked never took one."""
    said = m.queue.resume()
    if said is None:
        raise PowerError("the coordinator gave no answer, so it may still give this node no job")
    if said == queue_link.OWNERS:  # its owner paused it meanwhile
        mark["owner_paused"] = True


def _guessed(m: Machine, say: Say) -> dict[str, Any]:
    from mulebox.services.base import wanted

    say("the list of what was on cannot be read, so the services this node's roles need are started; "
        "GitHub runners and the bar icon are yours to start (`mulebox runner list`, `mulebox tray on`)")
    return {"services": wanted(m.node.roles) if m.node else [], "runners": [], "icon": None}
