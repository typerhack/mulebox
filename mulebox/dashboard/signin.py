"""Whether the LAN address asks for the password, and the password in force (M35.1; design.md, The
dashboard's password, from the dashboard).

node.toml's `lan_password` is where a node starts. Turning the password on or off on the page, or
with `mulebox dashboard password`, is kept beside the password's hash as `sign-in`, with the
value node.toml had then: it holds until the owner edits that line, so the last word wins either
way. The running service sees a change of these files at its next request (LanAccess.refresh), so
nothing is restarted.
"""

from __future__ import annotations

import fcntl
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from mulebox.dashboard import password
from mulebox.dashboard.lanfiles import LanNotReady, write_private

FILE_NAME = "sign-in"
UNREADABLE = ""  # a hash no password matches: closed, never open, while the files are broken
ANY = object()
Stamp = tuple[tuple[int, int] | None, ...]


def wanted(directory: Path, configured: bool) -> bool:
    """Whether a password is asked for; `configured` is node.toml's `lan_password`. A choice that
    is there and cannot be read raises LanNotReady: it may have been to ask."""
    try:
        said = json.loads((directory / FILE_NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return configured
    except (OSError, ValueError):
        said = None
    if (not isinstance(said, dict) or not isinstance(said.get("on"), bool)
            or not isinstance(said.get("over"), bool)):
        raise LanNotReady(f"{directory / FILE_NAME} cannot be read; "
                          "run `mulebox dashboard password`")
    return said["on"] if said["over"] is configured else configured


class ChangedMeanwhile(Exception):
    """The password is no longer the one the change was allowed against."""


@contextmanager
def _alone(directory: Path, expected: object, configured: bool) -> Iterator[None]:
    """One change at a time, the page's and the command line's; refused when the password in
    force is no longer `expected`."""
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / f"{FILE_NAME}.lock", "a", encoding="utf-8") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        if expected is not ANY and current(directory, configured) != expected:
            raise ChangedMeanwhile
        yield


def _choose(directory: Path, on: bool, configured: bool) -> None:
    write_private(directory / FILE_NAME, json.dumps({"on": on, "over": configured}) + "\n")


def turn_on(directory: Path, new: str, configured: bool, expected: object = ANY) -> str:
    """Save `new` and ask for it from now on; its hash. The hash goes first: cut short between
    the two, the node is as it was."""
    with _alone(directory, expected, configured):
        password.save(directory, new)
        _choose(directory, True, configured)
        return password.load(directory)


def turn_off(directory: Path, configured: bool, expected: object = ANY) -> None:
    """Ask for no password. Its hash goes too: turned on again, it takes a new one."""
    with _alone(directory, expected, configured):
        _choose(directory, False, configured)
        (directory / password.FILE_NAME).unlink(missing_ok=True)


def in_force(directory: Path, configured: bool) -> str | None:
    """The hash a sign-in is checked against, None when none is asked for. Raises LanNotReady
    when one is asked for and there is none."""
    return password.load(directory) if wanted(directory, configured) else None


def current(directory: Path, configured: bool) -> str | None:
    """`in_force`, or UNREADABLE for files that cannot be read."""
    try:
        return in_force(directory, configured)
    except (LanNotReady, OSError, ValueError):
        return UNREADABLE


def stamp(directory: Path) -> Stamp:
    """Changes whenever one of the two files is written: cheap enough for every request."""
    found: list[tuple[int, int] | None] = []
    for name in (password.FILE_NAME, FILE_NAME):
        try:
            seen = (directory / name).stat()
        except OSError:
            found.append(None)
        else:
            found.append((seen.st_mtime_ns, seen.st_ino))
    return tuple(found)
