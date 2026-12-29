"""The node's relays as the dashboard shows them (design.md, Several relays, M36.4): each with its lock, its own line and
who uses it, from the gateway's `away_status`; and the header's mark over all of them. A gateway that knows one
relay has no rows, and everything is then said as before there were several."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.common import relay_files

FEATURE = relay_files.FEATURE
LINE = ("connected", "connected_since", "last_error", "last_error_kind", "relay_until", "relay_says")
DECOY = ("listed", "refused", "lost", "total", "last")


def rows(away: dict[str, Any]) -> list[dict[str, Any]]:
    """As the gateway says them, the first first; each one's `service` with what the whole service says of
    itself, so a row is read as a whole `away_status` is."""
    listed, service = away.get("relays"), away.get("service")
    if not isinstance(listed, list):
        return []
    whole = {key: service.get(key) for key in ("running", "at")} if isinstance(service, dict) else {}
    return [{**row, "service": {**whole, **(row.get("service") or {})}} for row in listed if isinstance(row, dict)]


def decoys_used(away: dict[str, Any]) -> list[dict[str, Any]]:
    """The relays whose decoy was used and not seen yet (remote_decoy.py), for the notice on every page."""
    found = []
    for row in away.get("relays") or []:
        uses = (row.get("decoy") or {}).get("used")
        if uses:
            found.append({"relay": row.get("id"), "name": row.get("name"), "host": row.get("host"),
                          **{key: uses.get(key) for key in ("count", "through", "generation", "first", "last", "from")}})
    return found


def decoys_off(away: dict[str, Any]) -> list[dict[str, Any]]:
    """The relays whose VPS is not watched though the owner had it so, and why: the hash is gone without a word
    (`lost`), or a connected relay would not take it (`refused`)."""
    found = []
    for row in rows(away):
        decoy = row.get("decoy") or {}
        why = "lost" if decoy.get("lost") else "refused" if decoy.get("refused") and row["service"].get("connected") \
            else None
        if why:
            found.append({"relay": row.get("id"), "name": row.get("name"), "host": row.get("host"), "why": why})
    return found


def _decoy(row: dict[str, Any]) -> dict[str, Any]:
    """For the relay's row on the page: whether it has one (or had, `lost`) and its relay took it, and its uses
    in all, whoever marked them seen. Nothing from a gateway that knows no decoys."""
    if "decoy" not in row:
        return {}
    decoy = row["decoy"]
    return {"decoy": None if decoy is None else {key: decoy.get(key) for key in DECOY if key in decoy}}


def shown(away: dict[str, Any]) -> list[dict[str, Any]] | None:
    """For the page; None from a gateway that knows one."""
    if FEATURE not in (away.get("features") or []):
        return None
    return [{"id": row.get("id"), "name": row.get("name"), "named": bool(row.get("named")), "host": row.get("host"),
             "url": row.get("url"), "broken": row.get("broken"),
             "away": {"on": bool(row.get("away")), "until": row.get("until"), "always": bool(row.get("always")),
                      "since": row.get("since"), "set_by": row.get("set_by")},
             "users": [{key: one.get(key) for key in ("name", "role", "backup")} for one in row.get("users") or []],
             "service": {key: row["service"].get(key) for key in ("running", "at", *LINE)},
             **_decoy(row)} for row in rows(away)]


State = Callable[[dict[str, Any], float, bool | None], dict[str, Any]]


def mark(away: dict[str, Any], now: float, nodes: bool | None, state: State) -> dict[str, Any] | None:
    """The header's mark over several relays: the one that is on said as one alone would be; with more, how many
    (`count`) and how many of them are out of reach (`lost`). None with one relay, or none."""
    found = rows(away)
    if len(found) < 2:
        return None
    switch = bool((away.get("service") or {}).get("nodes")) if nodes is None else nodes
    said = []
    for row in found:
        held = switch and any(one.get("role") == "node" for one in row.get("users") or [])
        one = state(row, now, held)
        if one["state"] != "off":
            said.append({**one, **({"always": True} if row.get("away") and row.get("always") else {})})
    if len(said) < 2:
        return said[0] if said else {"state": "off"}
    states = [one["state"] for one in said]
    lost = states.count("unreachable")
    whole = ("unknown" if "unknown" in states else "unreachable" if lost == len(said) else
             "away" if "away" in states else "nodes" if "nodes" in states else "connecting" if not lost else "unreachable")
    return {"state": whole, "until": None, "count": len(said), "lost": lost}
