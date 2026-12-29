"""A dev machine's part of `mulebox off`: what of mulebox stays running there between commands.

- The icon in the desktop's bar, with its start at login (client/tray.py; a node's desktop has one too).
- The session through the relay that `mulebox-link hold` keeps: it holds a lock while it lives and
  ends by itself once its socket is gone (crates/mulebox-link/src/hold.rs), so nothing is killed.
- The page of the dashboard from away: its server proves it knows the secret in its file before it is
  told to stop (dashboard/away/running.py).
- A `mulebox dashboard open` left in a terminal, which gets what Ctrl-C would send it.

A command that follows a job is left to its end and named: the job is on the node, and stopping what
watches it would take its result away."""

from __future__ import annotations

import fcntl
import os
import signal
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import route, tray
from mulebox.common import icon_state
from mulebox.common.errors import MuleboxError
from mulebox.power import processes
from mulebox.power.steps import PowerError, Steps

HOLD_ENDS_S = 15.0  # it looks for its socket every 5 s
PAGE_ENDS_S = FEED_ENDS_S = 5.0
Sleep = Callable[[float], None]


# --- the icon -------------------------------------------------------------------------------------

def icon_was() -> dict[str, Any] | None:
    """How the icon stands, where `off` has something to take away: it runs, or starts at login."""
    if (icon_state.read() or {}).get("state", icon_state.NONE) == icon_state.NONE:
        return None
    try:
        now = tray.part().status()
    except (MuleboxError, OSError):
        return None
    if not now.get("installed") or not (now.get("running") or now.get("autostart")):
        return None
    return {"running": bool(now.get("running")), "autostart": bool(now.get("autostart")),
            **({"hidden": icon_state.UNTIL_LOGIN} if now.get("hidden") == icon_state.UNTIL_LOGIN else {})}


def icon_off(steps: Steps, sleep: Sleep = time.sleep,
             clock: Callable[[], float] = time.monotonic) -> None:
    if icon_was() is None:
        return
    steps.do("the bar icon", lambda: tray.part().hide(until_login=False),
             "took the icon out of the desktop's bar")
    until = clock() + FEED_ENDS_S  # its feed sees that its reader is gone; one of another bar stays
    while clock() < until and any(p.what == processes.FEED for p in processes.listing()):
        sleep(0.5)


def icon_on(steps: Steps, was: dict[str, Any] | None) -> None:
    if not was:
        return

    def back() -> None:
        part = tray.part()
        if not was.get("running"):
            part.autostart(True)  # it was hidden until the next login, and is again
            if was.get("hidden"):
                part.hide(until_login=True)
            return
        if not part.show().get("running"):
            raise PowerError("its program did not stay up; `mulebox tray status` says more")
        if not was.get("autostart"):
            part.autostart(False)
    steps.do("the bar icon", back, "the icon is back in the desktop's bar" if was.get("running")
             else "the icon comes back at the next login")


# --- the session through the relay ----------------------------------------------------------------

def _held(lock: Path) -> bool:
    """Whether a `mulebox-link hold` lives: it has the lock."""
    try:
        with open(lock, "rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False


def session_off(steps: Steps, sleep: Sleep = time.sleep,
                clock: Callable[[], float] = time.monotonic) -> None:
    folder = route.remote_dir()
    if not _held(folder / "hold.lock"):
        return

    def end() -> None:
        (folder / "hold.sock").unlink(missing_ok=True)
        until = clock() + HOLD_ENDS_S
        while _held(folder / "hold.lock"):
            if clock() >= until:
                raise PowerError(f"it did not end within {HOLD_ENDS_S:.0f} s")
            sleep(0.25)
    steps.do("the session through the relay", end, "ended the session through the relay")


# --- the dashboard --------------------------------------------------------------------------------

def page_off(steps: Steps, sleep: Sleep = time.sleep,
             clock: Callable[[], float] = time.monotonic) -> None:
    from mulebox.dashboard.away import door, running

    found = running._read(running.folder())
    if not found or not running._answers(found):
        return

    def end() -> None:
        running._ask(found, "/stop", **{"pass": door.new_pass(found["secret"])})
        until = clock() + PAGE_ENDS_S
        while running._answers(found):
            if clock() >= until:
                raise PowerError(f"it did not end within {PAGE_ENDS_S:.0f} s")
            sleep(0.25)
    steps.do("the dashboard from away", end, "ended the dashboard from away")


def open_dashboards_off(steps: Steps, listed: list[processes.Process],
                        kill: Callable[[int, int], None] = os.kill) -> None:
    """The dashboard's tunnel in a terminal: SIGINT, so it closes its ssh as at Ctrl-C. Only one that
    runs this installation's own mulebox, and still does as it is told; any other is left and named."""
    def end(process: processes.Process) -> None:
        if processes.line_of(process.pid) != process.line.strip():
            return  # it ended, and its number may be another program's by now
        try:
            kill(process.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
    for process in listed:
        if process.uid == os.getuid() and process.words[:2] == processes.OPEN and \
                processes.is_ours(process.line):
            steps.do("`mulebox dashboard open`", lambda p=process: end(p),
                     "closed a `mulebox dashboard open`")
