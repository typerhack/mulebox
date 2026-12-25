"""mulebox's own panel in GNOME's top bar: the small extension of the Shell in tray_gnome/, which draws
what a tray's menu cannot (docs/design.md, mulebox in the desktop's bar). tray_linux.py puts it beside
the icon's program where the desktop is GNOME.

    ~/.local/share/gnome-shell/extensions/<UUID>/    its files
    org.gnome.shell enabled-extensions               the owner's list, to which its name is added

GNOME reads a new extension at the next login only. Until then, and wherever it does not run, the icon
and its menu are in the tray as before. It is turned on once, as it is put there: an owner who turns it off in
GNOME's own settings keeps it off."""

from __future__ import annotations

import ast
import json
from importlib import resources
from pathlib import Path

from mulebox.common import command, private_file
from mulebox.common.errors import MuleboxError

UUID = "mulebox@typerhack.github.io"
PLACE = f".local/share/gnome-shell/extensions/{UUID}"
FILES = ("metadata.json", "extension.js", "rows.js", "hint.js", "stylesheet.css")
LOGIN = "log out and in once: the icon then gets mulebox's own panel in place of the plain menu"
_SETTING = ("org.gnome.shell", "enabled-extensions")


def is_gnome(desktop: str | None) -> bool:
    return "GNOME" in (desktop or "").upper().split(":")


def _file(name: str) -> str:
    return resources.files("mulebox.client").joinpath("tray_gnome", name).read_text(encoding="utf-8")


class PanelError(MuleboxError):
    """The panel cannot be put in GNOME; the icon keeps its plain menu."""


class Panel:
    def __init__(self, home: Path, run: command.Runner) -> None:
        self.folder, self._run = home / PLACE, run

    @property
    def installed(self) -> bool:
        return (self.folder / FILES[0]).is_file()

    def current(self) -> bool:
        try:
            return all((self.folder / name).read_text(encoding="utf-8") == _file(name) for name in FILES)
        except OSError:
            return False

    def put(self) -> None:
        """The files, and the first time its name in the list of what is turned on."""
        if self.folder.is_symlink():
            raise PanelError(f"~/{PLACE} is a link to somewhere else, so nothing is written there")
        first = not self.installed
        self.folder.mkdir(parents=True, exist_ok=True)
        for name in reversed(FILES):  # metadata.json last: with it the panel counts as installed
            private_file.write(self.folder / name, _file(name))
        if first:
            self.turn_on()

    def turn_on(self) -> None:
        names = self._enabled()
        if names is not None and UUID not in names:
            self._enable([*names, UUID])

    def remove(self) -> list[Path]:
        names = self._enabled()
        if names and UUID in names:
            self._enable([name for name in names if name != UUID])
        if self.folder.is_symlink() or not self.folder.is_dir():
            return []
        for name in FILES:
            (self.folder / name).unlink(missing_ok=True)
        try:
            self.folder.rmdir()
        except OSError:  # something of the owner's is in it
            return [self.folder / name for name in FILES]
        return [self.folder]

    def _enabled(self) -> list[str] | None:
        """GNOME's list; None when it cannot be read, and is then left alone."""
        try:
            done = self._run(["gsettings", "get", *_SETTING])
            names = ast.literal_eval((done.stdout or "").strip().removeprefix("@as "))
        except (command.CommandError, ValueError, SyntaxError):
            return None
        good = done.returncode == 0 and isinstance(names, list) and all(isinstance(n, str) for n in names)
        return names if good else None

    def _enable(self, names: list[str]) -> None:
        self._run(["gsettings", "set", *_SETTING, repr(names)])

    def notes(self) -> list[str]:
        """Why the panel is not in the bar, for an owner who has not turned it off."""
        if UUID not in (self._enabled() or ()):
            return []
        try:
            words = (self._run(["gnome-shell", "--version"]).stdout or "").split()
        except command.CommandError:
            return []
        major = words[-1].split(".")[0] if words else ""
        if major not in json.loads(_file("metadata.json"))["shell-version"]:
            return [f"mulebox's panel is not made for GNOME {major or 'of this version'} yet, so the icon has its "
                    "plain menu"]
        return [LOGIN]
