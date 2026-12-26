"""How macOS lists the menu-bar icon in System Settings > General > Login Items & Extensions
(tray_macos.py, docs/design.md, mulebox in the desktop's bar).

macOS names a background item after the file its LaunchAgent starts and shows that file's picture.
Started as `/usr/bin/osascript` the icon was listed as "osascript". So the agent starts a shell script of two
lines named `mulebox`, which becomes osascript; tray_mac/program.js gives the file the logo. With no
Apple Developer ID macOS shows no developer, and asks nothing: a file made on the Mac itself is no download.

The page has a switch for each item. Off, macOS ends the icon at once and starts it at no login; an
agent loaded by hand after that still runs, until the next login.
"""

from __future__ import annotations

import os
from pathlib import Path

from mulebox.common import command, private_file

NAME = "mulebox"
STARTER = '#!/bin/sh\nexec /usr/bin/osascript -l JavaScript "$@"\n'
# 1 on, 2 off, 0 not known to macOS. Asks the owner nothing and needs no root. macOS before 13 has
# neither the switch nor SMAppService, and the script fails there.
_ASK = """ObjC.import("ServiceManagement");
function run(argv) { return String($.SMAppService.statusForLegacyURL($.NSURL.fileURLWithPath(argv[0]))); }"""
SWITCHED_OFF = ("macOS has mulebox switched off, so the icon does not start at login; switch it on in "
                "System Settings > General > Login Items & Extensions")


def is_there(starter: Path) -> bool:
    try:
        return starter.read_text(encoding="utf-8") == STARTER and os.access(starter, os.X_OK)
    except (OSError, ValueError):
        return False


def write(starter: Path) -> None:
    """Left alone when it is there, as a new file would have no picture."""
    if not is_there(starter):
        private_file.write(starter, STARTER)
        starter.chmod(0o700)


def switched_off(agent_file: Path, run: command.Runner) -> bool:
    """Whether the owner switched the item off; False too when macOS does not say."""
    if not agent_file.is_file():
        return False
    try:
        done = run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _ASK, str(agent_file)])
    except command.CommandError:
        return False
    return done.returncode == 0 and (done.stdout or "").strip() == "2"
