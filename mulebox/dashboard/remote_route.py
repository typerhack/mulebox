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
import threading
import time
from typing import Any

from mulebox.coordinator import gateway_admin
from mulebox.coordinator.gateway_admin import installed
from mulebox.dashboard import access_news, remote_relays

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
    weeks. With several relays it is about them all (remote_relays.py)."""
    said = remote_relays.mark(away, now, nodes, _state)
    if said is None:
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
    each ask runs a program (and sudo). `access` is what each dev machine may do, read again when the
    same answer says it changed (access_news.py)."""

    def __init__(self, clock: Any = time.time) -> None:
        self._clock, self._at, self._route = clock, -ROUTE_EVERY_S, None
        self.access: dict[str, Any] | None = None
        self.decoys: list[dict[str, Any]] = []  # those used on their VPS (remote_relays.py); kept while none answers
        self.decoys_off: list[dict[str, Any]] = []  # and those that watch nothing any more
        self._one = threading.Lock()  # a page that reads while the panel asks waits for its answer

    def route(self) -> dict[str, Any] | None:
        with self._one:
            return self._fresh()

    def allowed(self) -> dict[str, Any] | None:
        """`access`, no older than the route."""
        with self._one:
            self._fresh()
            return self.access

    def _fresh(self) -> dict[str, Any] | None:
        now = self._clock()
        if now - self._at >= ROUTE_EVERY_S:
            self._at = now
            try:
                away = ask("away_status") if installed() else None
                self._route = None if away is None else route_of(away, now)
                self._look(away or {}, now)
                if away is None or away.get("ok") is not False:
                    self.decoys = remote_relays.decoys_used(away or {})
                    self.decoys_off = remote_relays.decoys_off(away or {})
            except Exception:  # noqa: BLE001 - the panel never fails for the mark
                _log.exception("reading the gateway's away mode")
                self._route = self.access = None
        return self._route

    def _look(self, away: dict[str, Any], now: float) -> None:
        if not access_news.able(away):
            self.access = None
        elif not access_news.fresh(self.access, away, now):
            reply = ask("news")
            self.access = {**reply, "read_at": now} if reply.get("ok") else None

    def forget(self) -> None:
        """A permission changed from this dashboard: read again at the next look."""
        with self._one:
            self._at, self.access = -ROUTE_EVERY_S, None
