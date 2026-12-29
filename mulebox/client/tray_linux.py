"""mulebox in a Linux desktop's bar: `mulebox-tray` as a systemd user service (docs/design.md,
mulebox in the desktop's bar). tray.py says what each function returns.

    ~/.mulebox/bin/mulebox-tray                    the program, as mulebox-link comes (setup_rust.py)
    ~/.config/systemd/user/mulebox-tray.service    enabled only while it starts at login
    ~/.mulebox/tray/hidden.json                    what was hidden and when; gone once shown again
    ~/.mulebox/tray/notify.json                    there while notifications are on
    ~/.local/share/gnome-shell/extensions/         on GNOME, the panel (tray_gnome.py)
    ~/.mulebox/tray/icons/                         the drawings, written by the program

The service starts with the owner's systemd or, where the desktop has it, with the graphical login,
whichever comes first; the program itself waits for a tray and asks nothing until there is one.
Only its main process is stopped with it (`KillMode=process`): it stops the feed itself, and what a
click opened, such as a browser, or this very command run from the icon's menu, goes on.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from mulebox.client import node_here, setup_rust, tray_desktop, tray_gnome
from mulebox.client.bar import notices
from mulebox.client.bar.keep import Keep
from mulebox.common import command, icon_state, private_file, rust_release
from mulebox.common.errors import MuleboxError
from mulebox.common.icon_state import FOR_GOOD, UNTIL_LOGIN
from mulebox.services.base import ServiceError
from mulebox.version import get_version

PROGRAM = "mulebox-tray"
UNIT = f"{PROGRAM}.service"
SETTLE_S = 1.0
LOG_LINES = 3
State = dict[str, Any]


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def mulebox_command() -> list[str]:
    """The `mulebox` the icon asks, by its whole path, as a service's PATH is short: the one
    running now, links kept, as an upgrade moves what they point to. On a node its services' own."""
    if node_here.is_node():
        return [node_here.program()]
    for found in (sys.argv[0], shutil.which("mulebox")):
        if found and Path(found).name == "mulebox" and os.access(found, os.X_OK):
            return [os.path.abspath(found)]
    return [sys.executable, "-m", "mulebox"]


def _quoted(word: str) -> str:
    """A word of ExecStart, which systemd would otherwise split and expand."""
    for special, plain in (("\\", "\\\\"), ('"', '\\"'), ("%", "%%"), ("$", "$$")):
        word = word.replace(special, plain)
    return f'"{word}"'


class Tray:
    """The icon of one home. `ways` are obtain's (setup_rust.py), for tests."""

    def __init__(self, home: Path | None = None, run: command.Runner = command.run,
                 say: Callable[[str], None] = _say, version: str | None = None,
                 mulebox: Sequence[str] | None = None,
                 sleep: Callable[[float], None] = time.sleep, **ways: Any) -> None:
        self.home = home or Path.home()
        self._run, self.say, self._sleep, self.ways = run, say, sleep, ways
        self.version = version or get_version()
        self.mulebox = list(mulebox or mulebox_command())
        self.bin = self.home / setup_rust.BIN
        self.folder = icon_state.folder(self.home)
        self.unit_file = icon_state.installed_file("Linux", self.home)
        self.hidden_file = icon_state.hidden_file(self.home)
        self.panel = tray_gnome.Panel(self.home, run)

    # --- the pieces ---------------------------------------------------------------------------

    @property
    def installed(self) -> bool:
        return self.unit_file.is_file()

    def unit(self) -> str:
        words = [str(self.bin / PROGRAM), "run", "--icons", str(self.folder / "icons"), "--",
                 *self.mulebox]
        return ("# Written by `mulebox tray install`; `mulebox tray uninstall` removes it.\n"
                "[Unit]\nDescription=mulebox in the desktop's bar\n"
                "PartOf=graphical-session.target\nAfter=graphical-session.target\n\n"
                f"[Service]\nExecStart={' '.join(map(_quoted, words))}\n"
                "Restart=on-failure\nRestartSec=15\nKillMode=process\n\n"
                "[Install]\nWantedBy=default.target graphical-session.target\n")

    def systemctl(self, *args: str, check: bool = True) -> str | None:
        """Its output; None when it failed and `check` is off."""
        done = self._run(["systemctl", "--user", *args])
        if done.returncode == 0:
            return (done.stdout or "").strip()
        if check:
            raise ServiceError(f"`systemctl --user {' '.join(args)}` failed: "
                               f"{(done.stderr or '').strip()}", error_code="tray.failed")
        return None

    def desktop(self) -> str | None:
        return tray_desktop.name(
            os.environ, lambda: self.systemctl("show-environment", check=False))

    def put_panel(self) -> None:
        """GNOME's panel; without it the icon has its menu, so what goes wrong here ends nothing."""
        if not tray_gnome.is_gnome(self.desktop()):
            return
        try:
            self.panel.put()
        except (MuleboxError, OSError) as exc:
            self.say(f"mulebox's panel could not be put in GNOME, so the icon has its plain menu: {exc}")

    def need_systemd(self) -> None:
        try:
            if self.systemctl("show-environment", check=False) is not None:
                return
        except command.CommandError:  # no systemctl at all
            pass
        raise ServiceError(
            "this login has no systemd user services, which start and stop the icon",
            error_code="tray.no_systemd")

    def need_installed(self) -> None:
        if not self.installed:
            raise ServiceError("mulebox has no icon in this desktop's bar",
                               error_code="tray.not_installed")

    def put_program(self) -> None:
        if setup_rust.has_here(self.bin / PROGRAM, PROGRAM, self.version):
            return
        built = rust_release.target_of(platform.system(), platform.machine())
        body = built and setup_rust.obtain(PROGRAM, built, self.version, self.say,
                                           needs="The icon", again="mulebox tray install",
                                           **self.ways)
        if not body:
            raise ServiceError(f"{PROGRAM} {self.version} could not be had for this machine",
                               error_code="tray.program")
        setup_rust.put_here(self.bin, PROGRAM, body)
        self.say(f"{PROGRAM} {self.version} is in ~/{setup_rust.BIN}/")

    def write_unit(self) -> None:
        self.unit_file.parent.mkdir(parents=True, exist_ok=True)
        private_file.write(self.unit_file, self.unit())
        self.systemctl("daemon-reload")

    def hidden(self) -> State:
        return icon_state.hidden(self.home)

    def current(self) -> bool:
        try:
            same = self.unit_file.read_text(encoding="utf-8") == self.unit()
        except OSError:
            return False
        if tray_gnome.is_gnome(self.desktop()) and not self.panel.current():
            return False
        return same and setup_rust.has_here(self.bin / PROGRAM, PROGRAM, self.version)

    def running(self) -> bool:
        return self.systemctl("is-active", "--quiet", UNIT, check=False) is not None

    # --- what `mulebox tray` does -------------------------------------------------------------

    def start(self) -> State:
        self.hidden_file.unlink(missing_ok=True)
        self.systemctl("enable", "--quiet", UNIT)
        self.systemctl("restart", UNIT)
        self._sleep(SETTLE_S)  # one that ends at once is not up, though systemd started it
        return self.status()

    def install(self) -> State:
        self.need_systemd()
        if node_here.is_node():
            node_here.client_config()  # a node that may not read the queue is told so first
        (self.home / tray_desktop.NOT_WANTED).unlink(missing_ok=True)
        self.put_program()
        self.write_unit()
        self.say("installed as a user service (systemd)")
        self.put_panel()
        return self.start()

    def show(self) -> State:
        self.need_installed()
        self.need_systemd()
        if not self.current():
            try:
                self.put_program()
            except ServiceError:  # no release of this version yet, or no network
                if not os.access(self.bin / PROGRAM, os.X_OK):
                    raise
                self.say(f"the icon starts with the {PROGRAM} that is there")
            self.write_unit()
            self.put_panel()
        return self.start()

    def hide(self, until_login: bool) -> State:
        self.need_installed()
        self.folder.mkdir(parents=True, exist_ok=True)
        # Written first and stopped last: run from the icon's menu, this command is its child.
        private_file.write(self.hidden_file, json.dumps(
            {"hidden": UNTIL_LOGIN if until_login else FOR_GOOD, "at": int(time.time())}))
        try:
            if not until_login:
                self.systemctl("disable", "--quiet", UNIT)
            self.systemctl("stop", UNIT)
        except MuleboxError:
            self.hidden_file.unlink()  # it is still there: `status` must not say it is hidden
            raise
        return self.status()

    def autostart(self, on: bool) -> State:
        self.need_installed()
        self.systemctl("enable" if on else "disable", "--quiet", UNIT)
        return self.status()

    def notify(self, on: bool) -> State:
        """The feed reads the switch itself, so nothing starts again."""
        self.need_installed()
        if on and not notices.wanted(self.home):
            notices.mark_now(Keep(node_here.client_config().coordinator))
        notices.switch(on, self.home)
        return self.status()

    def uninstall(self) -> State:
        if self.installed:
            self.systemctl("disable", "--now", "--quiet", UNIT)
        files = [path for path in (self.unit_file, self.bin / PROGRAM) if path.is_file()]
        for path in files:
            path.unlink()
        files += self.panel.remove()
        if files:
            self.systemctl("daemon-reload", check=False)
            self.systemctl("reset-failed", UNIT, check=False)
        if self.folder.is_dir() and not self.folder.is_symlink():
            files.append(self.folder)
            shutil.rmtree(self.folder)
        refused = self.home / tray_desktop.NOT_WANTED
        if refused.with_name("node.toml").exists():  # `mulebox setup` would put it back (node_icon.py)
            private_file.write(refused, "")
        return {**self.status(), "removed": [str(path) for path in files]}

    def status(self) -> State:
        installed = self.installed
        running = installed and self.running()
        hidden = self.hidden() if installed and not running else {}
        desktop = self.desktop()
        looked = tray_desktop.probe(self.bin / PROGRAM, self._run) if installed else {}
        panel = looked.get("panel") is True
        has = panel or looked.get("host")
        current = installed and self.current()
        waits = running and not panel and tray_gnome.is_gnome(desktop)
        tips = self.panel.notes() if waits else []
        notes = []
        if running and has is False:  # no icon at all: the panel's login is what brings one, if anything
            notes, tips = tips + (tray_desktop.notes(desktop, has) if tray_gnome.LOGIN not in tips else []), []
        if installed and not current:
            notes.append(f"its files are not mulebox {self.version}'s: `mulebox tray install` "
                         "brings them up to date")
        return {
            "desktop": desktop, "installed": installed, "running": running,
            "hidden": hidden.get("hidden"), "hidden_at": hidden.get("at"),
            "autostart": installed
            and self.systemctl("is-enabled", "--quiet", UNIT, check=False) is not None,
            "program": " ".join(self.mulebox), "current": current,
            "notify": notices.wanted(self.home), "tray": has, "panel": panel, "notes": notes, "tips": tips,
            "log": self.log() if installed and not hidden else []}

    def log(self) -> list[str]:
        """The program's own last lines, not systemd's of it."""
        done = self._run(["journalctl", "--user", "-t", PROGRAM, "-n", str(LOG_LINES),
                          "-o", "cat", "--no-pager", "-q"])
        return (done.stdout or "").splitlines() if done.returncode == 0 else []

    def refresh(self) -> bool:
        """After an upgrade: an installed icon gets this mulebox's program and starts again if it
        was running. Hidden stays hidden."""
        if not self.installed or self.current():
            return False
        self.put_program()
        self.write_unit()
        self.put_panel()
        self.systemctl("try-restart", UNIT)
        return True


def install() -> State:
    return Tray().install()


def uninstall() -> State:
    return Tray().uninstall()


def show() -> State:
    return Tray().show()


def hide(until_login: bool = False) -> State:
    return Tray().hide(until_login)


def autostart(on: bool) -> State:
    return Tray().autostart(on)


def notify(on: bool) -> State:
    return Tray().notify(on)


def status() -> State:
    return Tray().status()


def refresh() -> bool:
    return Tray().refresh()
