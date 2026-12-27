"""The dashboard's controls on a job and on a machine (interfaces-m2.md, Controls).

    POST /api/jobs/<id>/control      {"action": "pause|resume|first|up|down|last|boost|normal"}
    POST /api/machines/<name>/control {"action": "pause|resume|check"}
    POST /api/jobs/<id>/release      lets go of a hold, waiting or held, as `mulebox release`

The same requests `mulebox pause|resume|first|up|down|last|boost|normal` and `mulebox machine pause|resume`
send, through the canceller's `mulebox rpc`, so every rule stays in the coordinator
(coordinator/job_control.py, coordinator/machine_api.py). Protected like cancel (cancel.check).
A coordinator's refusal comes back as 409 with its own words.
"""

from __future__ import annotations

from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError
from mulebox.common.log import get_logger
from mulebox.dashboard import cancel, keys

JOB_ACTIONS = frozenset({"pause", "resume", "first", "up", "down", "last", "boost", "normal"})
PROJECT_ACTIONS = frozenset({"resume"})
MACHINE_ACTIONS = {"pause": "drain", "resume": "resume",  # the dashboard's word -> the request
                   "check": "check",  # Check now: the node checks itself at once (M23.5)
                   "check-internet": "check-internet"}  # only the internet (M33.16)
_log = get_logger(__name__)


async def _action(request: web.Request, allowed: Any) -> tuple[str, str | None]:
    """The action asked for, and a pause's reason when the page sent one."""
    try:
        body = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="send {\"action\": ...} as JSON\n") from None
    action = body.get("action") if isinstance(body, dict) else None
    if action not in allowed:
        raise web.HTTPBadRequest(text=f"action must be one of {', '.join(sorted(allowed))}\n")
    reason = body.get("reason")
    return action, (reason.strip()[:200] if isinstance(reason, str) and reason.strip() else None)


def said(request: web.Request, action: str, why: str | None) -> dict[str, Any]:
    """Who paused from the page: the dashboard, from the viewer's address (pause_notes.py). The
    page may send a reason; nothing asks for one, as a person at the page is the owner."""
    if action not in ("pause", "drain"):
        return {}
    return {"by": {"person": "the dashboard", "machine": str(request.remote or "")[:80]},
            **({"why": why} if why else {})}


def refused(exc: CoordinatorError, what: str) -> web.HTTPException:
    if exc.code == "not_found":
        return web.HTTPNotFound(text=f"no such {what}\n")
    if exc.code in ("conflict", "bad_request"):
        return web.HTTPConflict(text=f"{exc}\n")
    _log.warning("a %s control failed: %s", what, exc)
    return web.HTTPBadGateway(text=f"{exc}\n")


async def job_control(request: web.Request) -> web.Response:
    cancel.check(request)
    job_id = request.match_info["job_id"]
    action, why = await _action(request, JOB_ACTIONS)
    try:
        reply = await request.app[keys.CANCELLER].control(job_id, action, **said(request, action, why))
    except CoordinatorError as exc:
        raise refused(exc, "job") from None
    _log.info("job %s: %s from the dashboard by %s", job_id, action, request.remote)
    await request.app[keys.HUB].changed()
    body = reply.body
    return web.json_response({"job_id": job_id, "action": action, "state": body.get("state"),
                              "position": body.get("position"),
                              **{key: body.get(key, False if key != "priority" else 0)
                                 for key in ("paused", "boost", "priority")},
                              "boost_taken_from": body.get("boost_taken_from") or []})


async def release_hold(request: web.Request) -> web.Response:
    cancel.check(request)
    job_id = request.match_info["job_id"]
    try:
        reply = await request.app[keys.CANCELLER].release(job_id)
    except CoordinatorError as exc:
        raise refused(exc, "hold") from None
    _log.info("hold %s released from the dashboard by %s", job_id, request.remote)
    await request.app[keys.HUB].changed()
    body = reply.body
    return web.json_response({"job_id": job_id, "state": body.get("state"),
                              "outcome": body.get("outcome"), "node": body.get("node")})


async def machine_control(request: web.Request) -> web.Response:
    cancel.check(request)
    name = request.match_info["name"]
    action, why = await _action(request, MACHINE_ACTIONS)
    try:
        wire = MACHINE_ACTIONS[action]
        reply = await request.app[keys.CANCELLER].machine(name, wire, **said(request, wire, why))
    except CoordinatorError as exc:
        raise refused(exc, "machine") from None
    _log.info("machine %s: %s from the dashboard by %s", name, action, request.remote)
    await request.app[keys.HUB].changed()
    return web.json_response({"machine": name, "action": action,
                              "running": reply.body.get("running", [])})


async def project_control(request: web.Request) -> web.Response:
    """Resume a paused project from its line in the pauses strip. Pausing one stays a command,
    with its reason (`mulebox project pause`)."""
    cancel.check(request)
    name = request.match_info["name"]
    action, _ = await _action(request, PROJECT_ACTIONS)
    try:
        reply = await request.app[keys.CANCELLER].project(name, action)
    except CoordinatorError as exc:
        raise refused(exc, "project") from None
    _log.info("project %s: %s from the dashboard by %s", name, action, request.remote)
    await request.app[keys.HUB].changed()
    return web.json_response({"project": name, "action": action,
                              "paused": name in (reply.body.get("paused") or {})})


def add_routes(app: web.Application) -> None:
    app.router.add_post("/api/jobs/{job_id}/control", job_control)
    app.router.add_post("/api/jobs/{job_id}/release", release_hold)
    app.router.add_post("/api/machines/{name}/control", machine_control)
    app.router.add_post("/api/projects/{name}/control", project_control)
