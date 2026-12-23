"""The owner's answer to an agent's pick of a node that waits for one (M27.11, step 5; the rows'
`pick` and `placed` are coordinator/job_places.py's).

    POST /api/jobs/<id>/node   {"answer": "approve" | "decline", "at": <the pick's own `at`>}

`at` names the pick the owner saw: one made since is not answered in its place (409). Protected like
every control (cancel.check); the coordinator checks the rest (coordinator/node_pick.py).
"""

from __future__ import annotations

from aiohttp import web

from mulebox.client.remote import CoordinatorError, request as message
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.common.status import number
from mulebox.dashboard import cancel, controls, keys

_log = get_logger(__name__)
SHAPE = 'send {"answer": "approve" or "decline", "at": the time of the pick answered}\n'


async def answer(request: web.Request) -> web.Response:
    cancel.check(request)
    job_id = request.match_info["job_id"]
    try:
        said = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text=SHAPE) from None
    if not isinstance(said, dict) or said.get("answer") not in ("approve", "decline") \
            or number(said.get("at")) is None:
        raise web.HTTPBadRequest(text=SHAPE)
    asked = message(MessageType.NODE_PICK, job_id=job_id, action=said["answer"], at=said["at"],
                    by={"person": "the dashboard", "machine": str(request.remote or "")[:80]})
    try:
        reply = await request.app[keys.CANCELLER].send(asked)
    except CoordinatorError as exc:
        if exc.code == "no_worker":  # the node can no longer run it: its own words
            raise web.HTTPConflict(text=f"{exc}\n") from None
        raise controls.refused(exc, "job") from None
    _log.info("job %s: the pick of a node: %s from the dashboard by %s", job_id, said["answer"],
              request.remote)
    return web.json_response({"job_id": job_id, "pick": reply.body.get("pick")})


def add_routes(app: web.Application) -> None:
    app.router.add_post("/api/jobs/{job_id}/node", answer)
