"""Where this machine's icon in the desktop's bar stands, read from its files alone (M31.6; design.md,
mulebox in the desktop's bar): cheap enough to say with every request (dev_machine.py) and claim
(worker/desktop_icon.py), for the "Bar icon" category of the dashboard's Settings.

The files' places are here once, for tray_linux.py and tray_macos.py too. `mulebox tray status` asks the
service manager as well, and so also tells an icon whose program stopped by itself."""

from __future__ import annotations

import json
import platform
from pathlib import Path
from typing import Any

UNTIL_LOGIN, FOR_GOOD = "until-login", "for-good"
ON, NONE = "on", "none"
STATES = (ON, UNTIL_LOGIN, FOR_GOOD, NONE)  # in the bar, hidden, hidden, not installed
SYSTEMS = {"Linux": "linux", "Darwin": "macos"}
SERVICE = "mulebox-tray"
_CGROUP = Path("/proc/self/cgroup")


def folder(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".mulebox" / "tray"


def installed_file(system: str, home: Path | None = None) -> Path:
    """The file that is there exactly while the icon is installed."""
    home = home or Path.home()
    if system == "Darwin":
        return folder(home) / f"{SERVICE}.plist"
    return home / ".config" / "systemd" / "user" / f"{SERVICE}.service"


def hidden_file(home: Path | None = None) -> Path:
    return folder(home) / "hidden.json"


def notify_file(home: Path | None = None) -> Path:
    return folder(home) / "notify.json"


def _json(path: Path) -> dict[str, Any]:
    try:
        said = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return said if isinstance(said, dict) else {}


def hidden(home: Path | None = None) -> dict[str, Any]:
    """`hidden` and `at`, as `hide` wrote them; nothing while the icon is shown."""
    return _json(hidden_file(home))


def notifies(home: Path | None = None) -> bool:
    return _json(notify_file(home)).get("on") is True


def read(home: Path | None = None, system: str | None = None) -> dict[str, Any] | None:
    """`{"os", "state", "notify"}`, `notify` null where there are no notifications (a Mac); None on a
    system with no icon, or when the files cannot be read."""
    system = system or platform.system()
    if system not in SYSTEMS:
        return None
    try:
        state = NONE
        if installed_file(system, home).is_file():
            state = hidden(home).get("hidden") or ON
        return {"os": SYSTEMS[system], "state": state if state in STATES else ON,
                "notify": notifies(home) if system == "Linux" else None}
    except (OSError, RuntimeError):  # RuntimeError: a login with no home
        return None


def started(home: Path | None = None, cgroup: Path = _CGROUP) -> None:
    """The feed of the icon's own program starts, so the icon is up again: on Linux nothing else
    takes "hidden until the next login" away once that login came (the Mac's item does it itself)."""
    try:
        if f"/{SERVICE}.service" in cgroup.read_text(encoding="utf-8"):
            hidden_file(home).unlink(missing_ok=True)
    except OSError:  # no Linux, or no systemd
        pass
