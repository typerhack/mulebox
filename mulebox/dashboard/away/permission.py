"""A question an agent gave its user, answered away from home (design.md, M36.5):

    GET  /api/permission?id=ask-...   the question as it stands
    POST /api/permission              {"id", "answer": "allow", "code": "123456"} or "not_now"

The page sends the question's id and nothing of what it is about: this server reads the question from
the node again and makes the one change it stands for, so an answer counts for that question alone. The
gateway checks the code and gives the permission (`remote_change`, as remote.py); the coordinator is
only told to look, so that a command waiting for it goes on. The node's own dashboard has the same two
addresses (dashboard/permission_api.py)."""

from __future__ import annotations

from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError
from mulebox.common import away_allow
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.relay_call import RelayRefused
from mulebox.dashboard.away import remote
from mulebox.dashboard.away.app_keys import FACTS
from mulebox.dashboard.away.jobs import from_the_page
from mulebox.dashboard.remote_change import CODE

_log = get_logger(__name__)
SHAPE = 'send {"id": "ask-...", "answer": "allow" or "not_now", "code": "123456" to allow}\n'
CHANGE = {"compose": "compose_on", "project": "project_add"}
_MOST = 4096


def add_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/permission", _read)
    router.add_post("/api/permission", _answer)


def checked(said: Any) -> tuple[str, str, str | None]:
    """The question's id, the answer and the code; what else is said is refused."""
    if not isinstance(said, dict) or not set(said) <= {"id", "answer", "code"}:
        raise web.HTTPBadRequest(text=SHAPE)
    ask, answer, code = said.get("id"), said.get("answer"), said.get("code")
    if not isinstance(ask, str) or not away_allow.ASK_ID.fullmatch(ask) or answer not in ("allow", "not_now"):
        raise web.HTTPBadRequest(text=SHAPE)
    if code is not None and (answer != "allow" or not isinstance(code, str) or not CODE.fullmatch(code)):
        raise web.HTTPBadRequest(text="a code is six digits\n")
    return ask, answer, code


async def body_of(request: web.Request) -> tuple[str, str, str | None]:
    if (request.content_length or 0) > _MOST:
        raise web.HTTPBadRequest(text=SHAPE)
    try:
        return checked(await request.json())
    except ValueError:
        raise web.HTTPBadRequest(text=SHAPE) from None


async def _question(request: web.Request, ask: str, action: str = "read") -> dict[str, Any]:
    try:
        return (await request.app[FACTS].permission(action, ask=ask))["ask"]
    except CoordinatorError as exc:
        raise web.HTTPNotFound(text=f"{exc}\n") from None
    except RelayRefused as exc:
        raise web.HTTPConflict(text=f"{exc}\n") from None
    except MuleboxError as exc:
        raise web.HTTPServiceUnavailable(text=f"{exc}\n") from None


async def _read(request: web.Request) -> web.Response:
    ask = request.query.get("id", "")
    if not away_allow.ASK_ID.fullmatch(ask):
        raise web.HTTPNotFound(text="no such question\n")
    return web.json_response(await _question(request, ask))


async def _answer(request: web.Request) -> web.Response:
    from_the_page(request)
    ask, answer, code = await body_of(request)
    one = await _question(request, ask)
    if one["state"] != "waiting":  # answered meanwhile, elsewhere: nothing changes, no code is used up
        return web.json_response(one)
    if answer == "not_now":
        return web.json_response(await _question(request, ask, "decline"))
    change = {"change": CHANGE[one["kind"]], "project": one["about"], **({"code": code} if code else {})}
    reply = await remote.said(request.app[FACTS].change_remote(change), "remote_change")
    if reply.status != 200:
        return reply
    _log.info("%s of %s allowed from away", one["kind"], one["about"])
    await remote.look(request)
    return web.json_response({**one, "state": "allowed"})
