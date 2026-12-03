"""`fresh:`: generated paths a job starts without (docs/design.md, Paths that start fresh).

A branch keeps its folder on a node, and what git ignores stays between jobs, so installs and
builds stay incremental. Output a tool generates from the code can go out of date that way:
Next.js leaves `.next/types` for a route that is gone, and the type check then fails on code
that no longer exists. A project names such paths, and the worker removes them before the
job's files go in, so the next build makes them again from the code at hand.

An entry is a file or a folder, relative to the folder with `.mulebox.yml`, with no patterns.
The list travels in the job's `env` under `KEY`, as the compose files do (common/compose.py),
and a job with one needs `CAPABILITY`, which a worker reports by itself: an older worker would
refuse the key as a `MULEBOX` name. Client, coordinator and worker check an entry here.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from mulebox.common import keep_files

KEY = "MULEBOX_FRESH_PATHS"
CAPABILITY = "fresh-v1"
MAX_ENTRIES = 20
_SEPARATOR = "\n"
NEXT_JS = (".next/types", ".next/dev/types")  # what `mulebox init` writes for Next.js


def problem(entry: object) -> str | None:
    """Why `entry` cannot start fresh, or None."""
    if isinstance(entry, str) and "\n" in entry:
        return "is not a plain path"
    why = keep_files.problem(entry)
    if why:
        return why
    bare = str(entry).rstrip("/")
    if "*" in bare:
        return "may not use patterns: name the file or folder"
    if bare.split("/")[0] == ".git":
        return "is git's own folder"
    return None


def checked(entries: Iterable[object]) -> tuple[str, ...]:
    """The entries without a trailing `/`, each once, in order; ValueError naming a bad one."""
    found: list[str] = []
    for entry in entries:
        why = problem(entry)
        if why:
            raise ValueError(f"fresh {entry!r} {why}")
        found.append(str(entry).rstrip("/"))
    unique = tuple(dict.fromkeys(found))
    if len(unique) > MAX_ENTRIES:
        raise ValueError(f"at most {MAX_ENTRIES} fresh entries")
    return unique


def from_config(reader: Any) -> tuple[str, ...]:
    """`fresh:` from a config Reader; empty when not written."""
    if "fresh" not in reader.data:
        return ()
    entries = reader.strings("fresh")
    try:
        return checked(entries)
    except ValueError as exc:
        reader.fail("fresh", str(exc).removeprefix("fresh "))


def join(entries: Iterable[str]) -> str:
    return _SEPARATOR.join(entries)


def split(value: str | None) -> tuple[str, ...]:
    """The entries from a job's env value, checked again: the worker cannot know the client."""
    return checked(value.split(_SEPARATOR)) if value else ()
