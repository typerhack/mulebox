"""`sudo mulebox` on the VPS (M36.1): sudo looks in the system's folders only, and mulebox is
installed in its owner's home (`~/.local/bin`), so install links it at /usr/local/bin/mulebox.
The link names the path mulebox was called by, not the one behind it, so it still holds after
`uv tool install --force`. It opens nothing: sudo asks for the password as before, and the rule
without one (sudo_rule.py) never names mulebox.

Another mulebox or anything else at that path is left alone, and what a link of install's points
to is kept in installed.json (`command`), so uninstall takes away only that one."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from mulebox.relay import paths
from mulebox.relay.plan import Plan, Step

if TYPE_CHECKING:
    from mulebox.relay.system import System

LONG = 'sudo "$(command -v mulebox)"'
SHORT = "sudo mulebox"
SUDO_FOLDERS = ("/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin")


def sudo(layout: paths.Layout) -> str:
    """How the owner runs mulebox as root here: the short way once sudo finds it."""
    return SHORT if any(layout.at(f"{folder}/mulebox").exists()
                        for folder in SUDO_FOLDERS) else LONG


def target(layout: paths.Layout) -> str | None:
    """What the link points to; None where there is no link."""
    here = layout.at(paths.COMMAND)
    return os.readlink(here) if here.is_symlink() else None


def _source(system: System) -> str | None:
    """The path to link to; None when sudo finds mulebox already, or it was not run by name."""
    called = system.called_as()
    if called == paths.COMMAND:
        called = target(system.layout) or ""
    folder, name = os.path.split(called)
    if name != "mulebox" or not os.path.isabs(called) or folder in SUDO_FOLDERS:
        return None
    return called


def ours(layout: paths.Layout, record: dict | None) -> str:
    """The link's target while it is still the one install made, else empty."""
    made = (record or {}).get("command") or ""
    return made if made and target(layout) == made else ""


def plan(plan: Plan, system: System, record: dict | None) -> str:
    """Adds the link where it is missing or install's own is out of date; what installed.json
    keeps of it."""
    source, made = _source(system), ours(system.layout, record)
    here = system.layout.at(paths.COMMAND)
    if source is None or target(system.layout) == source:
        return made
    if not made and (here.exists() or here.is_symlink()):
        plan.warnings.append(f"{paths.COMMAND} is there and is not mulebox's link: left as it is, so "
                             f"`{SHORT}` runs that one; this one is `{LONG}`")
        return ""
    plan.steps.append(Step("link", paths.COMMAND, source, why=f"so that `{SHORT}` works"))
    return source
