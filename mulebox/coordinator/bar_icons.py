"""Where each machine's icon in its desktop's bar stands (M31.6), for the "Bar icon" category of the
dashboard's Settings: said by every dev machine with its requests (`dev_machine.icon`, clients.py) and by
every node with a desktop in its claims and heartbeats (`icon`, worker/desktop_icon.py). Kept as JSON in
`clients.icon` and `workers.icon` (schema 55), NULL when a machine does not say: an older mulebox, or for
a node one with no desktop. A bad value counts as not said and never refuses a request."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.coordinator import clients, workers

UNKNOWN = "unknown"


def save(conn: sqlite3.Connection, worker: str | None, body: dict[str, Any],
         says: bool = True) -> None:
    """A node's word with a claim or heartbeat; one without it has no desktop now. Not
    `says`, for a runner's heartbeat, which never carries it, or a far node, which has none here."""
    if worker is not None and says:
        conn.execute("UPDATE workers SET icon = ? WHERE worker = ?",
                     (clients.checked_icon(body.get("icon")), worker))


def _row(text: str | None) -> dict[str, Any]:
    said = json.loads(text) if text else {}
    return {"os": said.get("os"), "state": said.get("state", UNKNOWN), "notify": said.get("notify")}


def listing(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """The nodes with a desktop, then the dev machines heard lately (clients.RECENT_DAYS). A machine
    that is both is a node here."""
    nodes = [{"name": w["worker"], "node": True, **_row(w["icon"]), "version": w.get("version"),
              "seen_at": w["last_seen"], "online": workers.is_online(w, now)}
             for w in workers.listing(conn) if w.get("icon")]
    names = {row["name"] for row in nodes}
    return nodes + [{"name": c["client"], "node": False, **_row(c.get("icon")),
                     "version": c["version"], "seen_at": c["seen_at"]}
                    for c in clients.recent(conn, now) if c["client"] not in names]
