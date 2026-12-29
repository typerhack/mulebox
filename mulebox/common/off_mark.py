"""The mark of a machine whose mulebox is off (`mulebox off`; design.md, Turning mulebox off).

`~/.mulebox/off.json`, one for the whole machine, dev machine or node or both, there exactly from
the start of `mulebox off` until `mulebox on` has brought everything back:

    v, state      turning-off, off or turning-on; every one of them counts as off
    since, by, why
    was           what was on before: services, runners, icon, and whether the node had been paused
    untold        the coordinator could not be told, so the worker itself takes no new job
    paused        its worker's pause at the coordinator was made by `mulebox off`

What refuses because of it reads it here: a node's coordinator (coordinator/off.py), the commands
of a dev machine that send work (`refuse_dev`), an upgrade (`refuse_change`, install.sh).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from mulebox.common import pause_text, private_file
from mulebox.common.errors import MuleboxError

FILE = "off.json"
TURNING_OFF, OFF, TURNING_ON = "turning-off", "off", "turning-on"
_SAID = {TURNING_OFF: "being turned off", TURNING_ON: "being turned on again"}
Mark = dict[str, Any]


class MachineOff(MuleboxError):
    """mulebox is off on this machine, and what was asked needs it on."""

    error_code = "dev.off"


def path(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".mulebox" / FILE


def read(home: Path | None = None) -> Mark | None:
    """The mark, or None while mulebox is on. One that cannot be read still says off."""
    try:
        text = path(home).read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError, RuntimeError):  # RuntimeError: no home
        return None
    except (OSError, ValueError):
        return {"state": OFF}
    try:
        said = json.loads(text)
    except ValueError:
        return {"state": OFF}
    return said if isinstance(said, dict) else {"state": OFF}


def write(mark: Mark, home: Path | None = None) -> None:
    where = path(home)
    where.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    private_file.write(where, json.dumps(mark, indent=2, sort_keys=True) + "\n")


def remove(home: Path | None = None) -> None:
    path(home).unlink(missing_ok=True)


def when(at: Any) -> str:
    """`29 Dec 14:02`: a machine stays off for days, so the time alone says too little."""
    if not isinstance(at, (int, float)):
        return "an unknown time"
    then = time.localtime(at)
    return f"{then.tm_mday} {time.strftime('%b %H:%M', then)}"


def describe(mark: Mark) -> str:
    """`off since 29 Dec 14:02, by alice on alice-mac: "moving house"`."""
    state = _SAID.get(mark.get("state") or "", "off")
    why = mark.get("why")
    return (f"{state} since {when(mark.get('since'))}, by {pause_text.who(mark)}"
            + (f': "{why}"' if why else ""))


def refuse_dev(home: Path | None = None) -> None:
    """For a command that sends work from this dev machine, or starts a part of mulebox on it."""
    if (mark := read(home)) is not None:
        raise MachineOff(f"on this machine mulebox is {describe(mark)}")


def refuse_change(what: str, home: Path | None = None) -> None:
    """For what would start a node's services again behind its owner's back."""
    if (mark := read(home)) is not None:
        raise MachineOff(f"on this machine mulebox is {describe(mark)}; {what} would turn it on",
                         error_code="node.off")
