"""The logo this mulebox shows (M31.6): one for every browser that opens its dashboard and for every
icon in a desktop's bar, picked in the dashboard's Settings and kept by shown.py. Until the first pick
a browser goes on with the one it picked before 1.192. The drawings are the page's
(web/src/lib/logos.ts); here a logo is its letter."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import shown
from mulebox.coordinator.errors import BadRequest

KEY = "logo"
LOGOS = ("a", "b", "c", "d", "e")


def current(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """`{"logo", "at", "by"}`, or None while nobody picked one."""
    return shown.current(conn, KEY)


def letter(conn: sqlite3.Connection) -> str | None:
    found = current(conn)
    return found["logo"] if found else None


def pick(conn: sqlite3.Connection, logo: str, by: str, now: float) -> dict[str, Any]:
    if logo not in LOGOS:
        raise BadRequest(f"logo: one of {', '.join(LOGOS)}")
    return shown.change(conn, KEY, logo, by, now)
