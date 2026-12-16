"""Retired projects left out of the everyday views (design.md, Retired projects; M33.4).

Usage, Statistics' breakdown and pickers, the Order window's projects and History's pickers
leave a retired project out; a request naming the project, or asking `retired: true`, still gets
it. Totals are never changed: a retired project's minutes still count in a day's sum.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import retired


def gone(conn: sqlite3.Connection, body: dict[str, Any] | None = None) -> set[str]:
    """The projects to leave out: none when the request asks for retired ones too."""
    if (body or {}).get("retired") is True:
        return set()
    return retired.names(conn)


def without(rows: list[dict[str, Any]], left_out: set[str],
            key: str = "project") -> list[dict[str, Any]]:
    return [row for row in rows if row.get(key) not in left_out] if left_out else rows


def choices(found: dict[str, list[str]], left_out: set[str]) -> dict[str, list[str]]:
    """A filter's values, with no retired project among the projects."""
    if not left_out or "project" not in found:
        return found
    return {**found, "project": [name for name in found["project"] if name not in left_out]}


def mark(rows: list[dict[str, Any]], names: set[str]) -> list[dict[str, Any]]:
    """Each row of a retired project gets `retired: true` (History keeps them all)."""
    return [{**row, "retired": True} if row.get("project") in names else row for row in rows]
