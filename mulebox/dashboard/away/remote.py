"""Remote access read and changed from away (design.md, The relay, controlled from anywhere, M36): this
dev machine's own row, asked of the gateway on the node, which decides everything itself, checks the
owner's code and answers with what may be changed (`may`). Nothing here is kept between requests, a
code least of all: it goes on as it came, is in no log, and what the gateway refuses goes to the page
in the gateway's words, with 409, as on the node's own dashboard (dashboard/remote_change.py)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from aiohttp import web

from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.relay_call import RelayRefused
from mulebox.dashboard.away.app_keys import FACTS
from mulebox.dashboard.away.jobs import from_the_page
from mulebox.dashboard.remote_change import CODE

_log = get_logger(__name__)
# Each change with the field that names what it is about, and whether it takes a code
# (remote_page.rs, `screen`).
CHANGES: dict[str, tuple[str | None, bool]] = {
    "compose_on": ("project", True), "project_add": ("project", True), "revoke": ("device", True),
    "compose_off": ("project", False), "project_off": ("project", False),
    "revoke_self": (None, False), "lock": (None, False)}
_SHAPE = 'send {"change": ..., "project" or "device": ..., "code": "123456" where it takes one}\n'
_MOST = 4096
_PREFIX = "through the relay: "
OLD = ("the gateway on the node is too old to show or change remote access from away: `mulebox remote upgrade` "
       "brings it up to date from here, or `mulebox setup` at home")


def add_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/remote", _read)
    router.add_post("/api/remote/change", _change)


def _refused(exc: RelayRefused, asked: str) -> web.Response:
    """The gateway's refusal as the page reads one. One before M36 refuses the message by its name."""
    message = str(exc).removeprefix(_PREFIX)
    if exc.error_code == "remote.not_allowed" and f"`{asked}`" in message:
        return web.json_response({"error": "remote.gateway_old", "message": OLD}, status=409)
    return web.json_response({"error": exc.error_code, "message": message}, status=409)


async def said(what: Awaitable[dict[str, Any]], asked: str) -> web.Response:
    try:
        return web.json_response(await what)
    except RelayRefused as exc:
        return _refused(exc, asked)
    except MuleboxError as exc:
        raise web.HTTPServiceUnavailable(text=f"{exc}\n") from None


async def _read(request: web.Request) -> web.Response:
    return await said(request.app[FACTS].remote_access(), "remote_read")


async def look(request: web.Request) -> None:
    """A permission was given: a command that waits for one looks again (M36.5). Best effort, as it does
    so by itself within a minute."""
    try:
        await request.app[FACTS].permission("look")
    except MuleboxError as exc:
        _log.info("the node was not told to look: %s", exc)


def checked(said: Any) -> dict[str, str]:
    """The one change `said` is, with its own fields and no other."""
    known = CHANGES.get(str(said.get("change"))) if isinstance(said, dict) else None
    if known is None:
        raise web.HTTPBadRequest(text=_SHAPE)
    names, coded = known
    needs = {"change", *([names] if names else [])}
    if not needs <= set(said) <= needs | ({"code"} if coded else set()):
        raise web.HTTPBadRequest(text=_SHAPE)
    if not all(isinstance(value, str) and 0 < len(value) <= 200 for value in said.values()):
        raise web.HTTPBadRequest(text=_SHAPE)
    if "code" in said and not CODE.fullmatch(said["code"]):
        raise web.HTTPBadRequest(text="a code is six digits\n")
    return dict(said)


async def _change(request: web.Request) -> web.Response:
    from_the_page(request)
    if (request.content_length or 0) > _MOST:
        raise web.HTTPBadRequest(text=_SHAPE)
    try:
        change = checked(await request.json())
    except ValueError:
        raise web.HTTPBadRequest(text=_SHAPE) from None
    reply = await said(request.app[FACTS].change_remote(change), "remote_change")
    if reply.status == 200 and change["change"] in ("compose_on", "project_add"):
        await look(request)
    _log.info("remote access from away: %s %s", change["change"],
              "done" if reply.status == 200 else "refused")
    return reply
