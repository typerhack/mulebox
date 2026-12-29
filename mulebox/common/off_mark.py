"""The mark of a machine whose mulebox is off (`mulebox off`; design.md, Turning mulebox off).

`~/.mulebox/off.json`, one for the whole machine, dev machine or node or both, there exactly from
the start of `mulebox off` until `mulebox on` has brought everything back:

    v, state      turning-off, off or turning-on; every one of them counts as off
    since, by, why
    was           what was on before: services, runners, icon; never written again, and gone from a mark
                  that could not be read
    node          its name, on a node
    paused        `mulebox off` paused the node at its coordinator, or asked to and heard no answer
    owner_paused  the node was paused by its owner, whose pause stays
    untold        the coordinator did not take the pause, so the worker says what it still runs
    resting       idle runners stopped while the jobs end, which an `off` undone starts again

What refuses because of it reads it here: a node's coordinator (coordinator/off.py), its worker, which
takes no job while there is a mark (worker/agent_off.py), the commands of a dev machine that send work
(`refuse_dev`), and what starts a service or a runner (`changing`, install.sh), under one lock with
`mulebox off` and `on`.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import time
from collections.abc import Iterator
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
    where = path(home)
    where.unlink(missing_ok=True)
    if where.parent.is_dir():
        private_file.sync_folder(where.parent)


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


@contextlib.contextmanager
def alone(home: Path | None = None) -> Iterator[None]:
    """One at a time on a machine: `mulebox off`, `mulebox on`, or a change of its services."""
    where = path(home).with_name("off.lock")
    where.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    with open(where, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise MuleboxError("another `mulebox off` or `mulebox on`, or a change of the services, is at "
                               "work on this machine; try again once it has ended (Ctrl-C there stops an "
                               "`off` that waits for jobs)", error_code="power.failed") from None
        yield


@contextlib.contextmanager
def changing(what: str, home: Path | None = None) -> Iterator[None]:
    """For what starts a service or a runner: refused while there is a mark, and none is made meanwhile."""
    refuse_change(what, home)
    with alone(home):
        refuse_change(what, home)
        yield
