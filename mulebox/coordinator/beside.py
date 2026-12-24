"""The jobs that run beside a node's slots and hold none: the one in its quick place
(quick_place.py) and the one in its light place (light_place.py)."""

from __future__ import annotations

import sqlite3

from mulebox.coordinator import light_state, quick_lane


def placed(conn: sqlite3.Connection) -> set[str]:
    return quick_lane.placed(conn) | light_state.placed(conn)
