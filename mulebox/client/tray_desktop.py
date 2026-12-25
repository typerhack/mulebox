"""Whether a Linux desktop has a tray for mulebox's icon, and what its owner does when it has none
(tray_linux.py; docs/desktop-bar-linux.md)."""

from __future__ import annotations

import json
import os
import platform
from collections.abc import Callable, Mapping
from pathlib import Path

from mulebox.common import command

# In a node's home: its owner removed the icon, so `mulebox setup` does not put it there again.
NOT_WANTED = ".config/mulebox/no-tray"
GNOME_EXTENSION = "AppIndicator and KStatusNotifierItem Support"
VARIABLE = "XDG_CURRENT_DESKTOP"


def name(env: Mapping[str, str], login: Callable[[], str | None]) -> str | None:
    """The desktop's own name for itself, such as `KDE` or `ubuntu:GNOME`: from this shell, or
    from the login's environment (`login`, one `NAME=value` a line) as over ssh there is none."""
    if found := env.get(VARIABLE):
        return found
    try:
        lines = (login() or "").splitlines()
    except command.CommandError:
        return None
    return next((v for k, _, v in (line.partition("=") for line in lines) if k == VARIABLE), None)


def probe(program: Path, run: command.Runner) -> dict[str, bool]:
    """What shows mulebox here now, as `mulebox-tray probe` says it: `host`, a tray, and `panel`, its own
    in GNOME (an older program does not say). Empty when it cannot say."""
    try:
        said = json.loads(run([str(program), "probe"]).stdout or "")
        if not said["bus"]:
            return {}
        return {"host": bool(said["host"]), "panel": bool(said.get("panel"))}
    except (command.CommandError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def notes(desktop: str | None, has: bool | None) -> list[str]:
    """What to do on a desktop with no tray. The icon needs no restart after it: it waits."""
    if has is not False:
        return []
    names = (desktop or "").upper().split(":")
    if "GNOME" in names:
        return [f"GNOME has no tray of its own: turn on the extension \"{GNOME_EXTENSION}\" (your "
                "distribution's package gnome-shell-extension-appindicator, or "
                "extensions.gnome.org); the icon appears once it is on"]
    if "XFCE" in names:
        return ["Xfce's panel shows no tray: add the item \"Status Tray Plugin\" to the panel; the "
                "icon appears once it is there"]
    return ["this desktop shows no tray now; the icon appears once one runs. In Waybar the text "
            "module needs none: `mulebox status --bar --waybar --follow`"]


def logged_in(run: command.Runner = command.run, system: str | None = None) -> bool:
    """Whether somebody is logged in to a desktop of this machine, as this user: where the icon could
    be. A server has none."""
    system = system or platform.system()
    try:
        if system == "Darwin":  # only the session at the Mac's screen has a menu bar
            return run(["launchctl", "print", f"gui/{os.getuid()}"]).returncode == 0
        if system != "Linux":
            return False
        return bool(name({}, lambda: run(["systemctl", "--user", "show-environment"]).stdout))
    except command.CommandError:
        return False
