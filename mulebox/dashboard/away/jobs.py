"""A job's page while away: the job, its log, the history, and a cancel. Each is asked of the node
through the relay (facts.py), which decides what this device may read and do."""

from __future__ import annotations

import contextlib
import math
from collections.abc import AsyncIterator, Awaitable
from typing import Any

from aiohttp import web

from mulebox.client.remote import CoordinatorError
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.relay_call import RelayRefused
from mulebox.coordinator import history_query
from mulebox.coordinator.validate import check_job_id
from mulebox.dashboard import streams
from mulebox.dashboard.away.app_keys import DOOR, FACTS
from mulebox.dashboard.cancel import TOKEN_HEADER
from mulebox.dashboard.events import BEAT, frame

_log = get_logger(__name__)


def add_routes(router: web.UrlDispatcher) -> None:
    router.add_get("/api/history", _history)
    router.add_get("/api/jobs/{job_id}", _job)
    router.add_get("/api/jobs/{job_id}/log", _log_stream)
    router.add_get("/api/jobs/{job_id}/log.txt", _log_text)
    router.add_post("/api/jobs/{job_id}/cancel", _cancel)


def checked_id(text: str) -> str:
    try:
        return check_job_id(text)
    except MuleboxError:
        raise web.HTTPNotFound(text="no such job\n") from None


async def _asked(what: Awaitable[Any]) -> Any:
    """What the node answered, or its refusal as the page reads one."""
    try:
        return await what
    except CoordinatorError as exc:
        status = {"not_found": web.HTTPNotFound, "conflict": web.HTTPConflict,
                  "bad_request": web.HTTPBadRequest}.get(exc.code, web.HTTPBadGateway)
        raise status(text=f"{exc}\n") from None
    except RelayRefused as exc:
        if exc.error_code == "remote.project_not_allowed":
            raise web.HTTPNotFound(text="no such job\n") from None
        raise web.HTTPConflict(text=f"{exc}\n") from None
    except MuleboxError as exc:
        raise web.HTTPServiceUnavailable(text=f"{exc}\n") from None


async def _job(request: web.Request) -> web.Response:
    job_id = checked_id(request.match_info["job_id"])
    return web.json_response(await _asked(request.app[FACTS].job(job_id)))


async def _history(request: web.Request) -> web.Response:
    asked: dict[str, Any] = {name: request.query[name] for name in history_query.NAMES
                             if request.query.get(name)}
    try:
        for name in ("limit", "before", "from", "to"):
            if request.query.get(name):
                asked[name] = (int if name == "limit" else float)(request.query[name])
        if not all(math.isfinite(asked.get(name, 0)) for name in ("before", "from", "to")):
            raise ValueError("not finite")
    except ValueError:
        raise web.HTTPBadRequest(text="limit, before, from and to must be finite numbers\n") from None
    return web.json_response(await _asked(request.app[FACTS].history(asked)))


async def _log_stream(request: web.Request) -> web.StreamResponse:
    facts, job_id = request.app[FACTS], checked_id(request.match_info["job_id"])
    job = await _asked(facts.job(job_id))
    offset = streams.start_offset(request, job["log_size"])
    response = await streams.opened(request)
    try:
        async with contextlib.aclosing(facts.log(job_id, offset)) as chunks:
            await _tell_log(response, chunks)
        facts.forget(job_id)
        job = await facts.job(job_id)
        await response.write(frame("end", job, str(job["log_size"])))
    except (MuleboxError, OSError, TimeoutError) as exc:  # the page opens it again where it was
        _log.info("the log of %s stopped: %s", job_id, exc)
    return response


async def _tell_log(response: web.StreamResponse, chunks: AsyncIterator[dict[str, Any]]) -> None:
    state = None
    async for chunk in chunks:
        if chunk["state"] != state:
            state = chunk["state"]
            await response.write(frame("state", {"state": state}))
        if chunk["next_offset"] > chunk["offset"]:
            body = {name: chunk[name] for name in ("offset", "next_offset", "data")}
            await response.write(frame("log", body, str(chunk["next_offset"])))
        else:
            await response.write(BEAT)


async def _log_text(request: web.Request) -> web.StreamResponse:
    """The log as it is now, whole."""
    facts, job_id = request.app[FACTS], checked_id(request.match_info["job_id"])
    facts.forget(job_id)
    size = (await _asked(facts.job(job_id)))["log_size"]
    response = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8"})
    await response.prepare(request)
    if size:
        async with contextlib.aclosing(facts.log(job_id, 0)) as chunks:
            async for chunk in chunks:
                await response.write(chunk["data"].encode("utf-8"))
                if chunk["next_offset"] >= size:
                    break
    return response


def from_the_page(request: web.Request) -> None:
    """Refuse a change that is not from this page: its key in a header, which no other site can set, and
    this exact origin."""
    given = request.headers.get(TOKEN_HEADER, "")
    if request.headers.get("Origin") != f"http://{request.host}" or not request.app[DOOR].opens(given):
        raise web.HTTPForbidden(text="this page's key is missing or wrong\n")


async def _cancel(request: web.Request) -> web.Response:
    from_the_page(request)
    job_id = checked_id(request.match_info["job_id"])
    said = await _asked(request.app[FACTS].cancel(job_id))
    request.app[FACTS].forget(job_id)
    return web.json_response({"job_id": job_id, "state": said.get("state")})
