"""What the gateway says of away mode, for the header's route mark and the Remote access page
(M27.10; remote_api.py serves the page): asked through the coordinator's request line to the
gateway (coordinator/gateway_admin.py), as the dashboard's user may not read its store.
`route_of` gives the mark: `off` while away mode is off, so the header keeps a quiet door to the
page (the owner, 2026-12-21); nothing on a node with no gateway. The relay is held as well while
nodes in other places are let in (M27.11), so trouble with it is then said with away mode off too.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from mulebox.coordinator import gateway_admin
from mulebox.coordinator.gateway_admin import installed

_log = logging.getLogger(__name__)
BY = "the owner on the dashboard"
STALE_S = 30.0  # the service writes its status every 5 s
ROUTE_EVERY_S = 10.0


def ask(command: str, **body: Any) -> dict[str, Any]:
    """The gateway's reply to one request, its refusals as `{"ok": false, ...}`."""
    _, reply = gateway_admin.answer(json.dumps({"command": command, **body}), None, os.environ,
                                    by=BY)
    return reply


def route_of(away: dict[str, Any], now: float, nodes: bool | None = None) -> dict[str, Any]:
    """The header's mark: off while neither away mode nor the switch for nodes in other places
    (`nodes`, else as the service last said) is on; else away (the relay connected; `nodes` with
    away mode off), connecting, unreachable (the service's last error), or unknown (its report is
    stale). With it `always` when the lock has no end, and `trust_soon`, whose pairing ends within two
    weeks."""
    said = _state(away, now, nodes)
    if away.get("always"):
        said["always"] = True
    if soon := away.get("trust_ends_soon"):
        said["trust_soon"] = soon
    return said


def _state(away: dict[str, Any], now: float, nodes: bool | None) -> dict[str, Any]:
    service = away.get("service") if isinstance(away.get("service"), dict) else {}
    if not away.get("away") and not (service.get("nodes") if nodes is None else nodes):
        return {"state": "off"}
    until = away.get("until") if away.get("away") else None
    at = service.get("at")
    if not service.get("running") or not isinstance(at, (int, float)) or now - at > STALE_S:
        return {"state": "unknown", "until": until}
    if service.get("connected"):
        return {"state": "away" if away.get("away") else "nodes", "until": until}
    return {"state": "unreachable" if service.get("last_error") else "connecting", "until": until}


class RouteCache:
    """The route for the machines panel, asked of the gateway at most every ROUTE_EVERY_S, as
    each ask runs a program (and sudo)."""

    def __init__(self, clock: Any = time.time) -> None:
        self._clock, self._at, self._route = clock, -ROUTE_EVERY_S, None

    def route(self) -> dict[str, Any] | None:
        now = self._clock()
        if now - self._at >= ROUTE_EVERY_S:
            self._at = now
            try:
                self._route = route_of(ask("away_status"), now) if installed() else None
            except Exception:  # noqa: BLE001 - the panel never fails for the mark
                _log.exception("reading the gateway's away mode")
                self._route = None
        return self._route
