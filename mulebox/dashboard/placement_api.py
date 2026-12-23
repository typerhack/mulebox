"""Where jobs go on the dashboard (M27.11, step 5; the owner's pick, option A of
docs/design-system/m27/placement.html): the order of nodes per system and what agents may pick
(the coordinator's side: coordinator/placement_api.py).

    GET  /api/placement   the `placement` request's own view, and for each project a node in
                          another place may run, its jobs of the last 7 days: `week`, `{project:
                          {"jobs": n, "on": {node: n}}}`
    POST /api/placement   one of these, with `code` when the owner gave one:
                          {"system", "steps": [{"node", "wait_s"}, ...] | null, "base": [[node,
                          wait_s], ...]}: null goes back to the order made without the owner;
                          {"agents": {"level", "never": [...]}, "base": {"level", "never"}};
                          {"answer": "approve" | "decline", "system", "at"}: an agent's suggestion
                          (coordinator/order_asks.py), as it was made `at`

`base` is what the change was made from: the coordinator refuses it (409) when that changed since.
A change that sends more source away from home takes the owner's 2FA code: with none given the
answer is 200 with `{"code_needed": what the coordinator says}` and nothing is changed, so the page
asks for it in place. The coordinator decides which change needs one, never the page. A code is
sent once, to the coordinator's stdin, and never logged.
"""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import JobState, MessageType
from mulebox.common.status import number
from mulebox.coordinator import far_nodes, placement_api
from mulebox.dashboard import cancel, controls, keys
from mulebox.dashboard.remote_change import CODE

_log = get_logger(__name__)
WEEK_S = 7 * 86400.0
SHAPE = ('send {"system", "steps": [{"node", "wait_s"}, ...] or null, "base"} or {"agents": '
         '{"level", "never"}, "base"} or {"answer", "system", "at"}, with "code": "123456" when asked for '
         'one\n')


def week(conn: sqlite3.Connection, now: float) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {
        name: {"jobs": 0, "on": {}} for projects in far_nodes.allowed(conn).values()
        for name in sorted(projects)}
    if not found:
        return {}
    marks = ", ".join("?" * len(found))
    for project, worker, count in conn.execute(
            f"SELECT project, worker, COUNT(*) FROM jobs WHERE kind = 'job' AND state = ? AND "
            f"worker IS NOT NULL AND finished_at >= ? AND project IN ({marks}) "
            "GROUP BY project, worker", (JobState.FINISHED.value, now - WEEK_S, *found)):
        found[project]["jobs"] += count
        found[project]["on"][worker] = count
    return found


async def read(request: web.Request) -> web.Response:
    data, now = request.app[keys.DATA], request.app[keys.CLOCK]()

    def go() -> dict[str, Any]:
        with data.store.read() as conn:
            return {**placement_api.view(conn, now), "week": week(conn, now)}

    return web.json_response(await asyncio.to_thread(go))


def wanted(said: Any) -> dict[str, Any]:
    """The `placement` request for a POST's body; HTTPBadRequest for one that is no change. What a
    step or a level may hold is the coordinator's to check."""
    if not isinstance(said, dict) or ("system" in said) == ("agents" in said):
        raise web.HTTPBadRequest(text=SHAPE)
    if "answer" in said and (said["answer"] not in ("approve", "decline")
                             or number(said.get("at")) is None or "steps" in said):
        raise web.HTTPBadRequest(text=SHAPE)
    code = said.get("code")
    if code not in (None, "") and not (isinstance(code, str) and CODE.fullmatch(code)):
        raise web.HTTPBadRequest(text=SHAPE)
    out: dict[str, Any] = {"code": code} if code else {}
    if "answer" in said and isinstance(said.get("system"), str):
        return {**out, "action": said["answer"], "system": said["system"], "at": said["at"]}
    if "agents" in said:
        agents, base = said["agents"], said.get("base")
        if not isinstance(agents, dict) or not {"level", "never"} <= set(agents) \
                or not isinstance(base, dict):
            raise web.HTTPBadRequest(text=SHAPE)
        return {**out, "action": "agents", "level": agents["level"], "never": agents["never"],
                "base": base}
    steps, base = said.get("steps", ...), said.get("base")
    if not isinstance(said["system"], str) or not isinstance(base, list) \
            or not (steps is None or isinstance(steps, list)):
        raise web.HTTPBadRequest(text=SHAPE)
    return {**out, "system": said["system"], "base": base,
            **({"action": "reset"} if steps is None else {"action": "set", "steps": steps})}


async def change(request: web.Request) -> web.Response:
    cancel.check(request)
    try:
        said = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text=SHAPE) from None
    asked = wanted(said)
    try:
        reply = await request.app[keys.CANCELLER].send(message(MessageType.PLACEMENT, **asked))
    except CoordinatorError as exc:
        if exc.error_code == "placement.code_needed":
            return web.json_response({"code_needed": str(exc)})
        raise controls.refused(exc, "change") from None
    _log.info("where jobs go: %s %s from the dashboard by %s", asked["action"],
              asked.get("system", ""), request.remote)
    return web.json_response(reply.body)


def add_routes(app: web.Application, editable: bool) -> None:
    app.router.add_get("/api/placement", read)
    if editable:
        app.router.add_post("/api/placement", change)
