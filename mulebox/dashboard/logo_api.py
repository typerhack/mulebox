"""The logo from the dashboard's Settings (coordinator/logo.py; M31.6).

    POST /api/logo   {"logo": "b"} shows it to everyone; answers {"logo", "at"}

Open pages hear it in the machines panel's `logo` (data.py), and a page that loads finds it in its own
HTML (`marked`), so the first paint never shows another. A change is the owner's on the dashboard, as
with the Docker mirrors (mirrors_api.py)."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.coordinator import logo
from mulebox.dashboard import cancel, controls, keys

_log = get_logger(__name__)
_HTML = '<html lang="en">'


async def marked(request: web.Request, page: str) -> str:
    """`page` with the node's logo on its <html>, which public/theme.js reads before the first paint."""
    data = request.app[keys.DATA]

    def read() -> dict[str, Any] | None:
        with data.store.read() as conn:
            return logo.current(conn)

    try:
        found = await asyncio.to_thread(read)
    except Exception:  # noqa: BLE001 - a page without its logo is still the page
        _log.exception("reading the logo")
        return page
    return with_logo(page, found)


def with_logo(page: str, found: dict[str, Any] | None) -> str:
    if not found or found["logo"] not in logo.LOGOS:
        return page
    said = f' data-node-logo="{found["logo"]}" data-node-logo-at="{float(found["at"])}">'
    return page.replace(_HTML, _HTML[:-1] + said, 1)


async def pick(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        said = None
    chosen = said.get("logo") if isinstance(said, dict) else None
    if chosen not in logo.LOGOS:
        raise web.HTTPBadRequest(text=f'send {{"logo": one of {", ".join(logo.LOGOS)}}}\n')
    try:
        reply = await request.app[keys.CANCELLER].send(message(
            MessageType.ASKS, action="logo", logo=chosen, history=1,
            by=f"the dashboard, from {request.remote or 'an unknown address'}"))
    except CoordinatorError as exc:
        raise controls.refused(exc, "logo") from None
    _log.info("logo %s picked from the dashboard by %s", chosen, request.remote)
    return web.json_response(reply.body.get("logo"))


def add_routes(app: web.Application, editable: bool) -> None:
    if editable:
        app.router.add_post("/api/logo", pick)
