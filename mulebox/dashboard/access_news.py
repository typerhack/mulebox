"""What the gateway's own table says of each dev machine, for the notices (design.md, M36.5): which
questions still wait for an answer (`permission_asks`), and what was changed from away or locked out and
not yet seen (`access_news`). Read of the gateway (`news`, permission.rs) again only when its audit log
moved, which the route's own look every few seconds says (remote_route.py)."""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.coordinator import permission_asks
from mulebox.coordinator.permission_asks import May
from mulebox.coordinator.principal import ASKS

AGAIN_S = 600.0  # and at least this often, as a device's trust ends by itself


def able(away: dict[str, Any]) -> bool:
    """Whether the gateway here takes questions, by its `away_status`."""
    return ASKS in (away.get("features") or [])


def fresh(held: dict[str, Any] | None, away: dict[str, Any], now: float) -> bool:
    """Whether what is held is still what the gateway says."""
    return held is not None and held.get("mark") == away.get("audit_mark") and now - held["read_at"] < AGAIN_S


def devices(access: dict[str, Any] | None) -> list[May]:
    return [May(one["fingerprint"], one["name"], one.get("projects") or [], one.get("compose") or [])
            for one in (access or {}).get("devices") or [] if isinstance(one, dict)]


def of(access: dict[str, Any] | None, key: str) -> May | None:
    return next((one for one in devices(access) if one.key == key), None)


def ident(row: dict[str, Any]) -> str:
    return ":".join(str(row.get(key) or "") for key in ("at", "what", "fingerprint", "device", "project"))[:300]


def unseen(access: dict[str, Any] | None, seen: list[str]) -> list[dict[str, Any]]:
    """Newest first: a permission given from away while it holds, once for each; a dev machine revoked
    from away; codes locked after wrong ones, the newest of each machine."""
    found, told = [], set()
    for row in (access or {}).get("news") or []:
        ident_, may = ident(row), of(access, str(row.get("fingerprint")))
        about = (row.get("what"), row.get("fingerprint") or row.get("device") or row.get("by"), row.get("project"))
        if about in told:
            continue
        told.add(about)
        if ident_ in seen or (row["what"] in permission_asks.KINDS
                              and not (may and may.has(row["what"], str(row.get("project"))))):
            continue
        found.append({"id": ident_, "at": row["at"], "what": row["what"], "about": row.get("project"),
                      "device": row.get("device"), "fingerprint": row.get("fingerprint"), "by": row.get("by"),
                      "away": row.get("away") is True})
    return found


def panel(conn: sqlite3.Connection, access: dict[str, Any] | None, now: float) -> dict[str, Any]:
    if access is None:
        return {"permission_asks": [], "access_news": []}
    return {"permission_asks": [with_known(conn, one)
                                for one in permission_asks.waiting(conn, devices(access), now)],
            "access_news": unseen(access, permission_asks.seen(conn))}


def with_known(conn: sqlite3.Connection, one: dict[str, Any]) -> dict[str, Any]:
    """`known`: whether a job of the project ever ran here. Only at home: a device asking for names must
    not learn which are projects of the node."""
    row = conn.execute("SELECT 1 FROM jobs WHERE project = ? LIMIT 1", (one["about"],)).fetchone()
    return {**one, "known": row is not None}
