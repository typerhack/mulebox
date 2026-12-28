"""mulebox in the macOS menu bar: put it there, take it away, hide it and show it again
(docs/design.md, mulebox in the desktop's bar). `mulebox tray` calls these functions; each returns
plain data (`status()`'s) and raises ServiceError with what to do.

The menu-bar item is a script for macOS's own `osascript` (JavaScript and AppKit, in tray_mac/),
not a program of mulebox's: it comes in the wheel, needs nothing built, downloaded, signed or
allowed by Gatekeeper, and runs the same on both chips. A LaunchAgent, `mulebox-tray`, runs it
through a file named `mulebox`, the name macOS lists it by (tray_login_item.py).

    ~/.mulebox/tray/mulebox             what the agent starts: it becomes osascript
    ~/.mulebox/tray/bar.js              tray_mac/'s files as one, as osascript loads one file
    ~/.mulebox/tray/mulebox-tray.plist  the agent as it is loaded
    ~/.mulebox/tray/hidden.json         who hid it and when; gone once it starts again
    ~/Library/LaunchAgents/mulebox-tray.plist   the same agent, there only while it starts at login

launchd starts whatever is in LaunchAgents at login, so "at login" is that file and no setting
beside it. The icon's own menu hides it the same way (tray_mac/app.js): it removes that file, or
leaves it for "until I log in again", writes hidden.json and exits 0, which launchd takes as done.
"""

from __future__ import annotations

import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path
from typing import Any

from mulebox.client import tray_login_item
from mulebox.common import disclaim, icon_state, private_file
from mulebox.common.icon_state import FOR_GOOD, UNTIL_LOGIN
from mulebox.services.base import MISSING, RUNNING, STOPPED, ServiceError
from mulebox.services.launchd import LaunchdServices, logs_dir
from mulebox.version import get_version

LABEL = "mulebox-tray"
PARTS = ("logos.js", "icons.js", "view.js", "rows.js", "buttons.js", "folds.js", "menu.js", "program.js", "app.js")
SCRIPT = "bar.js"
SETTLE_S = 5.0


def script() -> str:
    """The menu-bar item's whole program."""
    folder = resources.files("mulebox.client").joinpath("tray_mac")
    # Its version, so an upgrade starts the icon again also when only mulebox's own rows changed.
    return "\n".join([*(folder.joinpath(name).read_text(encoding="utf-8") for name in PARTS),
                      f"// mulebox {get_version()}\n"])


def program() -> str:
    """The `mulebox` the item runs, by its whole path, as a LaunchAgent has a bare PATH: the one
    running now, links kept, as an upgrade moves what they point to."""
    for found in (sys.argv[0], shutil.which("mulebox")):
        if found and Path(found).name == "mulebox" and os.access(found, os.X_OK):
            return os.path.abspath(found)
    raise ServiceError("the `mulebox` command was not found, so the menu bar could not run it; "
                       "install it with `uv tool install mulebox`")


class TrayAgent(LaunchdServices):
    """The LaunchAgent, with launchd.py's ways to load and unload one. It is loaded from
    ~/.mulebox/tray/, so it can run without starting at login."""

    def __init__(self, home: Path | None = None, **ways: Any) -> None:
        super().__init__(home=home, **ways)
        self.agent_dir = icon_state.folder(self.home)
        self.login_file = self.home / "Library" / "LaunchAgents" / f"{LABEL}.plist"

    @property
    def domain(self) -> str:
        """Only the session at the Mac's screen has a menu bar."""
        gui = f"gui/{self.uid}"
        if self._launchctl("print", gui).returncode != 0:
            raise ServiceError("nobody is logged in at this Mac's screen, so there is no menu bar; "
                               "log in there and run it again")
        return gui

    @property
    def script_file(self) -> Path:
        return self.agent_dir / SCRIPT

    @property
    def program_file(self) -> Path:
        return self.agent_dir / tray_login_item.NAME

    @property
    def hidden_file(self) -> Path:
        return icon_state.hidden_file(self.home)

    @property
    def installed(self) -> bool:
        return self._plist(LABEL).is_file()

    def arguments(self, mulebox: str) -> list[str]:
        return [str(self.program_file), str(self.script_file), mulebox, str(self.login_file),
                str(self.hidden_file)]

    def definition(self, mulebox: str) -> dict[str, Any]:
        log = str(logs_dir(self.home) / "tray.log")
        return {
            "Label": LABEL,
            "ProgramArguments": self.arguments(mulebox),
            "EnvironmentVariables": {"PATH": self._env_path(), "PYTHONUNBUFFERED": "1",
                                     disclaim.SERVICE_ENV: "launchd"},
            "WorkingDirectory": str(self.home),
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},  # started again after a crash, not a "hide"
            "ThrottleInterval": 10,
            "LimitLoadToSessionType": "Aqua",
            "ProcessType": "Interactive",
            "StandardOutPath": log,
            "StandardErrorPath": log,
        }

    def write(self, mulebox: str) -> None:
        self._write(LABEL, self.definition(mulebox))
        self.write_programs()

    def write_programs(self) -> None:
        private_file.write(self.script_file, script())
        tray_login_item.write(self.program_file)

    def renew(self) -> None:
        """This mulebox's files for an installed icon. Its definition keeps the `mulebox` it runs and
        the PATH it was installed with, as an upgrade over ssh has a bare one."""
        plist, mulebox = self._read(), self.written_for()
        if plist is None or mulebox is None:
            plist = self.definition(mulebox or program())
        else:
            plist["ProgramArguments"] = self.arguments(mulebox)
        self._write(LABEL, plist)
        self.write_programs()
        if self.login_file.is_file():
            self.at_login(True)

    def start(self) -> None:
        self._unload(LABEL)
        self.hidden_file.unlink(missing_ok=True)
        self._load(LABEL)

    def unload(self) -> None:
        self._unload(LABEL)

    def at_login(self, on: bool) -> None:
        if not on:
            self.login_file.unlink(missing_ok=True)
            return
        self.login_file.parent.mkdir(parents=True, exist_ok=True)
        private_file.write(self.login_file, self._plist(LABEL).read_text(encoding="utf-8"))

    def _read(self) -> dict[str, Any] | None:
        try:
            plist = plistlib.loads(self._plist(LABEL).read_bytes())
        except (OSError, ValueError, plistlib.InvalidFileException):
            return None
        return plist if isinstance(plist, dict) else None

    def written_for(self) -> str | None:
        """The mulebox the agent runs, from its definition: third from the end, also in those from
        before 1.201.0, which started osascript itself."""
        arguments = (self._read() or {}).get("ProgramArguments") or []
        return arguments[-3] if len(arguments) >= 5 else None

    def switched_off(self) -> bool:
        return tray_login_item.switched_off(self.login_file, self._run)

    def hidden(self) -> dict[str, Any] | None:
        return icon_state.hidden(self.home) or None

    def current(self) -> bool:
        """Whether what is there is this mulebox's."""
        arguments = (self._read() or {}).get("ProgramArguments") or [None]
        try:
            return arguments[0] == str(self.program_file) and tray_login_item.is_there(self.program_file) \
                and self.script_file.read_text(encoding="utf-8") == script()
        except OSError:
            return False

    def state_now(self) -> str:
        return self._state(LABEL)

    def settled(self) -> str:
        """The state a moment after a start: launchd runs an agent shortly after it loads it."""
        end = self._clock() + SETTLE_S
        while (state := self.state_now()) == STOPPED and self._clock() < end:
            self._sleep(0.2)
        return state


def _agent(agent: TrayAgent | None) -> TrayAgent:
    if agent is None and platform.system() != "Darwin":
        raise ServiceError("this is the macOS menu bar's part, and this is not a Mac")
    return agent or TrayAgent()


def _installed(agent: TrayAgent | None) -> TrayAgent:
    agent = _agent(agent)
    if not agent.installed:
        raise ServiceError("mulebox is not in the menu bar; put it there with `mulebox tray install`")
    return agent


def _facts(agent: TrayAgent, state: str) -> dict[str, Any]:
    hidden = agent.hidden() if state != RUNNING else None
    off = agent.switched_off()
    facts = {"desktop": "macos", "installed": agent.installed, "running": state == RUNNING,
            "hidden": hidden and hidden.get("hidden"), "hidden_at": hidden and hidden.get("at"),
            "autostart": agent.login_file.is_file() and not off, "program": agent.written_for(),
            "current": agent.installed and agent.current()}
    return {**facts, "notes": [tray_login_item.SWITCHED_OFF]} if off else facts


def _up(agent: TrayAgent, mulebox: str) -> dict[str, Any]:
    _ = agent.domain  # refused before anything is written, when nobody is at the screen
    agent.write(mulebox)
    agent.at_login(True)
    agent.start()
    return _facts(agent, agent.settled())


def install(agent: TrayAgent | None = None, mulebox: str | None = None) -> dict[str, Any]:
    """Put the icon in the menu bar and start it at login. Again: the same, from this mulebox."""
    return _up(_agent(agent), mulebox or program())


def show(agent: TrayAgent | None = None, mulebox: str | None = None) -> dict[str, Any]:
    """Bring a hidden icon back, starting at login again."""
    return _up(_installed(agent), mulebox or program())


def hide(until_login: bool = False, agent: TrayAgent | None = None) -> dict[str, Any]:
    """Take the icon away, until the next login or until `show`."""
    agent = _installed(agent)
    agent.unload()
    if not until_login:
        agent.at_login(False)
    private_file.write(agent.hidden_file, json.dumps(
        {"hidden": UNTIL_LOGIN if until_login else FOR_GOOD, "at": int(time.time())}))
    return _facts(agent, agent.state_now())


def autostart(on: bool, agent: TrayAgent | None = None) -> dict[str, Any]:
    """Whether the icon starts at login; one that is running, or hidden, stays so now."""
    agent = _installed(agent)
    agent.at_login(on)
    return _facts(agent, agent.state_now())


def uninstall(agent: TrayAgent | None = None) -> dict[str, Any]:
    """Take the icon away and every file of it; `removed` names them."""
    agent = _agent(agent)
    agent.unload()
    files = (agent.login_file, agent._plist(LABEL), agent.program_file, agent.script_file, agent.hidden_file,
             logs_dir(agent.home) / "tray.log")
    removed = [str(path) for path in files if path.is_file()]
    for path in files:
        path.unlink(missing_ok=True)
    if agent.agent_dir.is_dir() and not any(agent.agent_dir.iterdir()):
        agent.agent_dir.rmdir()
    return {**_facts(agent, MISSING), "removed": removed}


def status(agent: TrayAgent | None = None) -> dict[str, Any]:
    """`installed`, `running`, `hidden` (`until-login`, `for-good` or None) with `hidden_at`,
    `autostart`, the `program` it runs, `current`: whether its files are this mulebox's, and `notes`
    when macOS has it switched off."""
    agent = _agent(agent)
    return _facts(agent, agent.state_now())


def refresh(agent: TrayAgent | None = None) -> bool:
    """After an upgrade: an installed icon gets this mulebox's files, and starts again if it was
    running. Hidden stays hidden. True if anything changed."""
    if agent is None and platform.system() != "Darwin":
        return False
    agent = _agent(agent)
    if not agent.installed or agent.current():
        return False
    running = agent.state_now() == RUNNING
    agent.renew()
    if running:
        agent.start()
    return True


def refresh_beside() -> None:
    """An upgrade by `uv tool install` or pipx brings no icon along; its feed, which starts again
    after a sleep and at login, does. In a session of its own, as the icon that started the feed is
    stopped and started by it."""
    try:
        agent = _agent(None)
        if agent.installed and not agent.current() and (mulebox := agent.written_for()):
            subprocess.Popen([mulebox, "tray", "refresh"], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except (ServiceError, OSError):
        pass
