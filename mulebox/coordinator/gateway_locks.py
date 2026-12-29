"""The gateway's locks as one, for whoever only says whether anybody gets in from away (the desktop's bar,
`mulebox off`): with several relays (design.md, M36.4) each has a lock of its own, and one open is enough."""

from __future__ import annotations

from typing import Any


def rows(away: dict[str, Any]) -> list[dict[str, Any]]:
    """The relays of an `away_status`; the whole answer as the one relay of a gateway that knows one."""
    listed = away.get("relays")
    return [r for r in listed if isinstance(r, dict)] if isinstance(listed, list) and listed else [away]


def open_until(away: dict[str, Any], device: str | None = None) -> tuple[bool, int | None]:
    """Whether a lock is open, and until when the last of them; None while one has no end. For `device`, a machine
    away, of the relays it uses alone, as no other lets it in."""
    opened = [r for r in rows(away) if r.get("away") and (device is None or _used(r, device))]
    ends = [r.get("until") for r in opened]
    if not opened or any(r.get("always") for r in opened) or not all(type(e) is int for e in ends):
        return bool(opened), None
    return True, max(e for e in ends if e is not None)


def _used(relay: dict[str, Any], device: str) -> bool:
    users = relay.get("users")
    return not isinstance(users, list) or any(u.get("name") == device for u in users if isinstance(u, dict))
