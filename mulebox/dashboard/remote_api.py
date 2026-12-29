"""The Remote access page and the header's route mark (M27.10; design.md, Remote access through a
relay): what the gateway knows, read through the coordinator's request line to it
(coordinator/gateway_admin.py), as the dashboard's user may not read the gateway's own store.

    GET  /api/remote             devices, away mode, limits, the gateway service's last report
                                 and the route; `installed: false` with no gateway on this node
    POST /api/remote/revoke      {"name": device}: refuse it from now on (lowers exposure: no code)
    POST /api/remote/away-off    {"relay": its id}, or every relay's: away mode off (lowers exposure: no code)
    POST /api/remote/nodes-off   nodes in other places not let in any more (no code)
    GET  /api/remote/audit       both gateway logs, newest first: `?before=<at>` for earlier ones
    POST /api/remote/limits      {"set": {...}, "code"}: a raised limit needs the owner's code
    POST /api/remote/projects    {"name", "set" | "compose": [...], "code"}: an added project needs
                                 the code, one taken off none (remote_change.py)

    POST /api/remote/probe|on|relay|relay-name|relay-remove|device-relays   turning it on, and the relays
                                 (remote_on.py)
    POST /api/remote/decoy, decoy-seen   the decoy on a relay's VPS (remote_decoy.py)

The relay itself on the VPS is not switched from here, as the node cannot reach it: `mulebox away on` or
the dev machine's own page starts it, and `mulebox remote nodes on` lets nodes in other places in. The gateway decides which change needs the 2FA code, never
the page. Every route sits behind the dashboard's own session, never
on the sign-in page or `/healthz`: devices and away times tell who is out (phases.md, M27.10).
The header's mark comes from remote_route.py, in the machines panel.
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from aiohttp import web

from mulebox.coordinator import line_rules, retired, transfers
from mulebox.dashboard import cancel, keys, remote_change, remote_decoy, remote_nodes, remote_on, \
    remote_relays
from mulebox.dashboard.remote_route import ask, installed, route_of

DEVICE_FIELDS = ("name", "short", "fingerprint", "projects", "compose", "paired_at", "last_used",
                 "trust_ends", "state", "revoked_at", "revoked_why")
SERVICE_FIELDS = ("running", "version", "at", "connected", "connected_since", "last_error",
                  "last_error_kind", "relay_until", "relay_says", "sessions", "held")
NODE_FIELDS = tuple(key for key in DEVICE_FIELDS if key != "compose")
AUDIT_MOST = 500


def view(now: float, known: list[dict[str, Any]] | None = None,
         at_work: dict[str, dict[str, Any]] | None = None, sealed: bool = False) -> dict[str, Any]:
    """The page's body (module docstring). `at_work`: what each node in another place is on
    (remote_nodes.py). `sealed`: a relay's home token may be typed on this page (remote_on.sealed)."""
    if not installed():
        return {"installed": False, "route": None}
    listed, away = ask("list"), ask("away_status")
    if not listed.get("ok", True) or not away.get("ok", True):
        failed = listed if not listed.get("ok", True) else away
        return {"installed": True, "error": failed.get("message") or failed.get("error"),
                "route": None}
    service = away.get("service") if isinstance(away.get("service"), dict) else {}
    switch = ask("nodes_status")  # a gateway before 1.163 knows none: refused, so no switch
    far = ({"on": bool(switch.get("nodes")), "since": switch.get("since"),
            "set_by": switch.get("set_by")} if switch.get("ok", True) else None)
    return {
        "installed": True, "protected": bool(listed.get("protected")),
        "two_factor": listed.get("two_factor"),
        "sealed": sealed,
        **({"relays": rows} if (rows := remote_relays.shown(away)) is not None else {}),
        "devices": [{**{key: d.get(key) for key in DEVICE_FIELDS}, **_uses(d)}
                    for d in listed.get("devices") or [] if isinstance(d, dict)],
        "nodes": [{**{key: d.get(key) for key in NODE_FIELDS}, **_uses(d),
                   **((at_work or {}).get(str(d.get("name"))) or {})}
                  for d in listed.get("nodes") or [] if isinstance(d, dict)],
        "far": far,
        "features": [f for f in away.get("features") or [] if isinstance(f, str)],
        "away": {"on": bool(away.get("away")), "until": away.get("until"),
                 "always": bool(away.get("always")), "since": away.get("since"),
                 "set_by": away.get("set_by")},
        "relay": (away.get("relay") or {}).get("url") if isinstance(away.get("relay"), dict) else None,
        "limits": away.get("limits") if isinstance(away.get("limits"), dict) else None,
        "service": {key: service.get(key) for key in SERVICE_FIELDS} if service else None,
        "route": route_of(away, now, bool(far and far["on"])),
        "known": known or [],
    }


def _uses(device: dict[str, Any]) -> dict[str, Any]:
    """Which relays it uses, its own first, and which of them it has a token for (M36.4)."""
    return {key: device[key] for key in ("relays", "relays_heard") if isinstance(device.get(key), list)}


def known_projects(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """The node's projects a device may be given, latest first, as the Order window lists them; `away`:
    when each device last sent a job of it through the relay."""
    gone = retired.names(conn)
    rows = [entry for entry in line_rules.project_activity(conn, now) if entry["name"] not in gone]
    away: dict[str, dict[str, float]] = {}
    for row in transfers.last_sent(conn):
        away.setdefault(row["project"], {})[row["device"]] = row["at"]
    return [{"name": entry["name"], "last_run": entry["last_run"], "away": away.get(entry["name"], {})}
            for entry in sorted(rows, key=lambda entry: -(entry["last_run"] or 0))]


async def read(request: web.Request) -> web.Response:
    data, now = request.app[keys.DATA], request.app[keys.CLOCK]()

    def go() -> dict[str, Any]:
        with data.store.read() as conn:
            known = known_projects(conn, now)
            at_work = remote_nodes.at_work(conn, data.staging, now)
        return view(now, known, at_work, remote_on.sealed(request))

    return web.json_response(await asyncio.to_thread(go))


async def audit(request: web.Request) -> web.Response:
    """The gateway's two logs, newest first (its `audit` request; read only, no code)."""
    body: dict[str, Any] = {"limit": AUDIT_MOST // 5}
    before = request.query.get("before")
    if before is not None:
        try:
            body["before"] = int(float(before))
        except (ValueError, OverflowError):
            raise web.HTTPBadRequest(text="before takes a time in seconds\n") from None
    if not installed():
        return web.json_response({"entries": [], "more": False})
    reply = await asyncio.to_thread(ask, "audit", **body)
    if reply.get("ok") is False:
        return web.json_response({"error": reply.get("error"), "message": reply.get("message")},
                                 status=409)
    return web.json_response({"entries": reply.get("entries") or [],
                              "more": bool(reply.get("more"))})


async def revoke(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    name = said.get("name") if isinstance(said, dict) else None
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise web.HTTPBadRequest(text='send {"name": the device}\n')
    return remote_change.done(await asyncio.to_thread(ask, "revoke", name=name), f"{name} revoked")


async def away_off(request: web.Request) -> web.Response:
    said = await remote_change.said_of(request, remote_on.OFF)
    relay = remote_on.relay_of(said, remote_on.OFF)
    return remote_change.done(await asyncio.to_thread(ask, "away_off", **relay), "away mode off")


async def nodes_off(request: web.Request) -> web.Response:
    cancel.check(request)
    return remote_change.done(await asyncio.to_thread(ask, "nodes_off"),
                              "nodes in other places not let in")


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/remote", read)
    app.router.add_get("/api/remote/audit", audit)
    if editable:
        app.router.add_post("/api/remote/revoke", revoke)
        app.router.add_post("/api/remote/away-off", away_off)
        app.router.add_post("/api/remote/nodes-off", nodes_off)
        remote_on.add_routes(app)
        remote_decoy.add_routes(app)
        app.router.add_post("/api/remote/limits", remote_change.limits)
        app.router.add_post("/api/remote/projects", remote_change.projects)
