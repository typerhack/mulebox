"""One error code of the table (error_codes.py), its exit codes, and who does a fix."""

from __future__ import annotations

import re
from dataclasses import dataclass

USAGE, UNREACHABLE, REFUSED, FAILED, NOT_STARTED = 2, 3, 4, 1, 5


@dataclass(frozen=True)
class Code:
    name: str
    exit: int
    meaning: str
    fix: str


# A fix that begins with the user or the owner is theirs; one that names them after a first step
# is the agent's first (run it again, `mulebox doctor`), then theirs.
_USERS = re.compile(r"\b(your user|the user|the owner|a person)\b", re.I)
_THEIRS = re.compile(r"(for the owner|for your user|(ask|tell|show) your user|"
                     r"propose the change to your user|the user|a person)\b", re.I)


def who(fix: str) -> str:
    """Who does `fix`, as docs/errors.md and an error's JSON say it."""
    if _THEIRS.match(fix):
        return "the user"
    return "you, then the user" if _USERS.search(fix) else "you"
