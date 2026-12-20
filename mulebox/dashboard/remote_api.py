"""The Remote access page and the header's route mark (M27.10; design.md, Remote access through a
relay): what the gateway knows, read through the coordinator's request line to it
(coordinator/gateway_admin.py), as the dashboard's user may not read the gateway's own store.

    GET  /api/remote             devices, away mode, limits, the gateway service's last report
                                 and the route; `installed: false` with no gateway on this node
    POST /api/remote/revoke      {"name": device}: refuse it from now on (lowers exposure: no code)
    POST /api/remote/away-off    away mode off (lowers exposure: no code)

What raises exposure (away on, a higher limit, more projects) stays with `mulebox away` and
`mulebox remote` and their 2FA code. Every route sits behind the dashboard's own session, never
on the sign-in page or `/healthz`: devices and away times tell who is out (phases.md, M27.10).
The header's mark comes from remote_route.py, in the machines panel.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiohttp import web

from mulebox.dashboard import cancel, keys
from mulebox.dashboard.remote_route import ask, installed, route_of

_log = logging.getLogger(__name__)
DEVICE_FIELDS = ("name", "short", "fingerprint", "projects", "paired_at", "last_used",
                 "trust_ends", "state", "revoked_at", "revoked_why")
SERVICE_FIELDS = ("running", "version", "at", "connected", "connected_since", "last_error",
                  "sessions")


def view(now: float) -> dict[str, Any]:
    """The page's body (module docstring)."""
    if not installed():
        return {"installed": False, "route": None}
    listed, away = ask("list"), ask("away_status")
    if not listed.get("ok", True) or not away.get("ok", True):
        failed = listed if not listed.get("ok", True) else away
        return {"installed": True, "error": failed.get("message") or failed.get("error"),
                "route": None}
    service = away.get("service") if isinstance(away.get("service"), dict) else {}
    return {
        "installed": True, "protected": bool(listed.get("protected")),
        "two_factor": listed.get("two_factor"),
        "devices": [{key: d.get(key) for key in DEVICE_FIELDS}
                    for d in listed.get("devices") or [] if isinstance(d, dict)],
        "away": {"on": bool(away.get("away")), "until": away.get("until"),
                 "set_by": away.get("set_by")},
        "relay": (away.get("relay") or {}).get("url") if isinstance(away.get("relay"), dict) else None,
        "limits": away.get("limits") if isinstance(away.get("limits"), dict) else None,
        "service": {key: service.get(key) for key in SERVICE_FIELDS} if service else None,
        "route": route_of(away, now),
    }


async def read(request: web.Request) -> web.Response:
    return web.json_response(await asyncio.to_thread(view, request.app[keys.CLOCK]()))


def _done(reply: dict[str, Any], what: str) -> web.Response:
    if reply.get("ok") is False:
        return web.json_response({"error": reply.get("error"), "message": reply.get("message")},
                                 status=409)
    _log.info("remote access: %s from the dashboard", what)
    return web.json_response(reply)


async def revoke(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    name = said.get("name") if isinstance(said, dict) else None
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise web.HTTPBadRequest(text='send {"name": the device}\n')
    return _done(await asyncio.to_thread(ask, "revoke", name=name), f"{name} revoked")


async def away_off(request: web.Request) -> web.Response:
    cancel.check(request)
    return _done(await asyncio.to_thread(ask, "away_off"), "away mode off")


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/remote", read)
    if editable:
        app.router.add_post("/api/remote/revoke", revoke)
        app.router.add_post("/api/remote/away-off", away_off)
