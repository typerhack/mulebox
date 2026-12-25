"""mulebox's icon in each machine's desktop bar, in the dashboard's Settings (M31.6).

    GET  /api/bar-icon   {"here": node, "machines": [row], "show_count", "editable", "now"}; a row is {name, node, here, os,
                         state, notify, version, seen_at}
    POST /api/bar-icon   {"icon": true|false} or {"notify": true|false}, for this machine's own icon, or
                         {"show_count": true|false}, for every machine's; answers as GET

`state` is one of icon_state.STATES, "unknown" from a machine whose mulebox does not say, and for this
machine alone "stopped", an icon whose program ended by itself; its row may have `notes`, what
`mulebox tray status` says to its owner. The other machines' rows are what they said last
(coordinator/bar_icons.py): a page cannot install a program there, so it names the command.

A change is guarded as every control is (cancel.py) and runs the functions `mulebox tray` runs, in this
process, which is the same user's on the same machine; nothing of the request reaches a command.
`show_count`, the number of running jobs beside the icons, is the coordinator's (shown.py)."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.client import tray, tray_desktop
from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common import icon_state
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import bar_icons, shown
from mulebox.dashboard import cancel, controls, keys
from mulebox.version import get_version

STOPPED = "stopped"
_log = get_logger(__name__)
_CHANGING = web.AppKey("bar_icon_changing", asyncio.Lock)


def _here(name: str, now: float) -> dict[str, Any] | None:
    """This machine as it is now; None with no icon and nobody logged in to a desktop."""
    said = icon_state.read()
    if said is None or (said["state"] == icon_state.NONE and not tray_desktop.logged_in()):
        return None
    row = {"name": name, "node": True, "here": True, **said, "version": get_version(), "seen_at": now}
    if said["state"] == icon_state.ON:
        try:
            found = tray.part().status()
        except (MuleboxError, OSError, ValueError):
            return row  # its files say enough
        if not found.get("running"):
            row["state"] = STOPPED
        row["notes"] = list(found.get("notes") or ())
    return row


def _view(app: web.Application) -> dict[str, Any]:
    data, now = app[keys.DATA], app[keys.CLOCK]()
    with data.store.read() as conn:
        rows, count = bar_icons.listing(conn, now), shown.count(conn)
    here = data.local_name
    if here:
        mine = _here(here, now)
        rows = ([mine] if mine else []) + [row for row in rows if row["name"] != here]
    return {"here": here, "machines": [{"here": False, **row} for row in rows],
            "show_count": count, "editable": keys.CANCELLER in app, "now": now}


async def read(request: web.Request) -> web.Response:
    return web.json_response(await asyncio.to_thread(_view, request.app))


def _icon(on: bool) -> None:
    part = tray.part()
    if not on:
        part.hide(until_login=False)
    elif icon_state.read()["state"] == icon_state.NONE:
        part.install()
    else:
        part.show()


_ACTS = {"icon": _icon, "notify": tray.notify}


async def change(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    if not (isinstance(said, dict) and len(said) == 1 and set(said) <= {*_ACTS, shown.COUNT}
            and all(isinstance(on, bool) for on in said.values())):
        raise web.HTTPBadRequest(text='send {"icon": true|false} or {"notify": true|false} '
                                      'or {"show_count": true|false}\n')
    [(what, on)] = said.items()
    if what == shown.COUNT:
        try:
            await request.app[keys.CANCELLER].send(message(
                MessageType.ASKS, action=what, on=on, history=1,
                by=f"the dashboard, from {request.remote or 'an unknown address'}"))
        except CoordinatorError as exc:
            raise controls.refused(exc, "change") from None
        return await read(request)
    if not request.app[keys.DATA].local_name:
        raise web.HTTPConflict(text="this dashboard's machine is no node\n")
    async with request.app[_CHANGING]:
        try:
            await asyncio.to_thread(_ACTS[what], on)
        except (MuleboxError, OSError) as exc:
            _log.warning("the desktop's icon: %s %s failed: %s", what, on, exc)
            raise web.HTTPConflict(text=f"{exc}\n") from None
    _log.info("the desktop's icon: %s %s from the dashboard by %s", what, on, request.remote)
    return await read(request)


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/bar-icon", read)
    if editable:
        app[_CHANGING] = asyncio.Lock()
        app.router.add_post("/api/bar-icon", change)
