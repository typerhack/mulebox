"""mulebox in the desktop's bar: which desktop's part does it, and what `doctor` says of it
(docs/design.md, mulebox in the desktop's bar).

tray_linux.py (a systemd user service around `mulebox-tray`) and tray_macos.py (a LaunchAgent) have
the same functions: `install()`, `uninstall()`, `show()`, `hide(until_login)`, `autostart(on)`,
`status()` and `refresh()`. All but `refresh()` return the same plain data, which tray_commands.py
prints:

    desktop      its name, or None when it is not known
    installed    whether `mulebox tray install` put it here
    running      whether the icon's program runs now
    hidden       "until-login" or "for-good", with `hidden_at` (seconds since 1970); None when shown
    autostart    whether it starts at login
    program      the `mulebox` it asks
    current      whether its files are this mulebox's
    notes        what to tell the owner, a sentence each (optional)
    tips         what the owner may do, with nothing wrong (Linux only)
    notify       whether notifications are on (Linux only)
    tray         whether the desktop has a tray to show it in; None when not known (optional)
    panel        whether it is mulebox's own panel in GNOME that shows it (Linux only)
    log          the program's last lines (optional)
    removed      what `uninstall()` removed

`refresh()` brings an installed icon to this mulebox after an upgrade; True if it changed anything.
"""

from __future__ import annotations

import importlib
import platform
from types import ModuleType
from typing import Any

from mulebox.common.errors import MuleboxError
from mulebox.services.base import ServiceError

PARTS = {"Linux": "mulebox.client.tray_linux", "Darwin": "mulebox.client.tray_macos"}


def part(system: str | None = None) -> ModuleType:
    """The module for this system."""
    system = system or platform.system()
    name = PARTS.get(system)
    try:
        if name is not None:
            return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name != name:
            raise
    raise ServiceError(f"this mulebox has no icon for the desktop's bar on {system}",
                       error_code="tray.unsupported")


def switch(on: bool) -> dict[str, Any]:
    """The icon on or off, whatever was there before: on installs it the first time, off stops its
    program and keeps it off after a login. Off where there is none is no error."""
    chosen = part()
    there = chosen.status()
    if on:
        return chosen.show() if there["installed"] else chosen.install()
    return chosen.hide(until_login=False) if there["installed"] else there


def notify(on: bool) -> dict[str, Any]:
    """Turn notifications on or off. macOS lets a script, which the icon is there, send none that
    can be clicked, so there they are refused."""
    chosen = part()
    if not hasattr(chosen, "notify"):
        raise ServiceError("this desktop's icon cannot send notifications; it shows a failure by "
                           "its shape and first in its menu", error_code="tray.unsupported")
    return chosen.notify(on)


def refresh() -> bool:
    try:
        return part().refresh()
    except ServiceError as exc:
        if exc.error_code == "tray.unsupported":
            return False
        raise


def doctor_lines() -> list[tuple[bool, str]]:
    """What `mulebox doctor` says of the icon, each with whether it is fine. Nothing for an owner
    who never asked for one, and nothing that cannot be read: it is no part of running a job."""
    try:
        state: dict[str, Any] = part().status()
    except (MuleboxError, OSError, ValueError):
        return []
    if not state.get("installed"):
        return []
    if state.get("hidden"):
        return [(True, "the icon is off; `mulebox tray on` brings it back")]
    notes = [(False, note) for note in state.get("notes") or ()]
    if not notes and not state.get("running"):
        return [(False, "the icon's program does not run: `mulebox tray status`")]
    return notes or [(True, "the icon is in the desktop's bar")]
