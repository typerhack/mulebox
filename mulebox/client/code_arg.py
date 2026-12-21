"""`--code`, the same in every command: `-` reads the code from the first line of stdin, so it is
never in the command line, where a process list shows it while it is still good; a code given
as it is works too. A command that asks a code at a terminal does so only when none was given."""

from __future__ import annotations

import sys

from mulebox.client.guard import UsageError

STDIN = "-"


def read(code: str | None) -> str | None:
    """The code `--code` stands for, None when none was given."""
    if code == STDIN:
        code = sys.stdin.readline()
        if not code.strip():
            raise UsageError("--code - found no code on stdin")
    return code.strip() if code else None
