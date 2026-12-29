"""The page's routes while away: the same page and the same addresses as the node's own dashboard
(dashboard/server.py), for what a device may read there, and nothing else. A page asks for no more
as it knows it is away (`data-away` on its <html>, web/src/lib/away.ts); an address that is not here
is a 404.

Every request but the way in needs the browser's cookie, and every fact the page's key too (door.py);
a cancel, a change of remote access (remote.py) and the relay's switch (relay.py) have the key in a header and
this page's origin. The checks of the Host header and the response headers are the dashboard's own.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import signal
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from aiohttp import web

from mulebox.common import away_allow
from mulebox.common.log import get_logger
from mulebox.dashboard import keys, login, logo_api, pages, screens, streams
from mulebox.dashboard.away import door as doors
from mulebox.dashboard.away import jobs, permission, relay, relay_look, remote
from mulebox.dashboard.away.app_keys import DOOR, FACTS, FEED, LOOK, PROVE, RELAY, SEEN
from mulebox.dashboard.away.peer import another_users
from mulebox.dashboard.away.facts import Facts
from mulebox.dashboard.away.feed import Feed
from mulebox.dashboard.away.relay_look import RelayLook
from mulebox.dashboard.events import BEAT, encode, frame
from mulebox.dashboard.server import LOCAL_HOSTS, guard, headers
from mulebox.version import get_version

_log = get_logger(__name__)
IDLE_S = 900.0  # with no page open this long, the server ends
LOOK_S = 15.0
WAY_IN = frozenset({"/open", "/prove", "/stop", "/closed"})
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


@web.middleware
async def _known(request: web.Request, handler: Handler) -> web.StreamResponse:
    request.app[SEEN]["at"] = time.monotonic()
    door = request.app[DOOR]
    facts = request.path == "/healthz" or request.path.startswith("/api/")
    # The page that has closed loads the theme and the fonts, as the sign-in page does.
    anyone = request.path in WAY_IN or login.is_public(request.path)
    if anyone or (door.knows(request.cookies.get(doors.COOKIE))
                  and (not facts or door.opens(request.query.get("key")))):
        return await handler(request)
    if facts:
        return web.Response(status=401, text="open the dashboard again: mulebox dashboard open\n")
    raise web.HTTPSeeOther("/closed")


def build_app(feed: Feed, facts: Facts, door: doors.Door, prove: Callable[[str], str], about: dict[str, Any],
              app_dir: Path = pages.APP_DIR, look: RelayLook | None = None,
              switch: relay.Relay | None = None) -> web.Application:
    """`about`: `node` and `device`, for the page's words. `switch`: the relay's (relay.py)."""
    app = web.Application(middlewares=[guard, screens.middleware(app_dir, "broken-away"), _known])
    app[LOOK] = look or RelayLook()
    app[keys.ALLOWED_HOSTS] = LOCAL_HOSTS
    app[FEED], app[FACTS], app[DOOR], app[PROVE] = feed, facts, door, prove
    app[SEEN] = {"at": time.monotonic()}
    app.on_response_prepare.append(headers)
    add = app.router
    add.add_get("/open", _come_in)
    add.add_get("/prove", _prove)
    add.add_post("/stop", _stop)
    add.add_get("/closed", _closed(app_dir))
    add.add_get("/login", _closed(app_dir))  # where the page goes when its sign-in ended
    if pages.has_app(app_dir):
        add.add_get("/", _page(app_dir / "index.html", about))
        add.add_static(pages.APP_ROUTE, app_dir, follow_symlinks=False)
    else:
        add.add_get("/", _not_built)
    add.add_get("/healthz", _health)
    add.add_get("/api/session", _session)
    add.add_get("/api/events", _events)
    add.add_get("/api/queue", _queue)
    add.add_get("/api/machines", _machines)
    add.add_get("/api/metrics", _metrics)
    jobs.add_routes(add)
    remote.add_routes(add)
    permission.add_routes(add)
    if switch is not None:
        app[RELAY] = switch
        relay.add_routes(add)
    app.cleanup_ctx.append(_life)
    return app


async def _life(app: web.Application):
    async def look() -> None:
        while True:
            await asyncio.sleep(LOOK_S)
            if not app[FEED].viewers and time.monotonic() - app[SEEN]["at"] >= IDLE_S:
                _log.info("no page is open: the server ends")
                os.kill(os.getpid(), signal.SIGTERM)
    task = asyncio.create_task(look(), name="idle")
    yield
    task.cancel()
    await app[FEED].stop()


# -- the way in -----------------------------------------------------------------------------


async def _come_in(request: web.Request) -> web.StreamResponse:
    door, ends = request.app[DOOR], request.transport
    if ends is None or another_users(ends.get_extra_info("peername"), ends.get_extra_info("sockname")):
        raise web.HTTPForbidden(text="this page is another user's\n")
    if not door.trade(request.query.get("pass", "")):
        raise web.HTTPSeeOther("/closed")
    job = request.query.get("job")
    if job:
        jobs.checked_id(job)
    ask = request.query.get("ask")
    if ask and not away_allow.ASK_ID.fullmatch(ask):
        raise web.HTTPNotFound(text="no such question\n")
    view = "&view=remote" if request.query.get("view") == "remote" else ""
    leads = f"&job={job}" if job else f"&ask={ask}" if ask else view
    # After the #, which a browser sends to no server; the page takes it out of the address at once.
    reply = web.HTTPSeeOther(f"/#key={door.token}{leads}")
    reply.set_cookie(doors.COOKIE, door.cookie, httponly=True, samesite="Strict", path="/")
    raise reply


async def _prove(request: web.Request) -> web.Response:
    """That this is the server whose secret the asker read, not another program on its port."""
    return web.Response(text=request.app[PROVE](request.query.get("n", "")[:128]))


async def _stop(request: web.Request) -> web.Response:
    if not request.app[DOOR].trade(request.query.get("pass", "")):
        raise web.HTTPForbidden(text="no\n")
    asyncio.get_running_loop().call_later(0.1, os.kill, os.getpid(), signal.SIGTERM)
    return web.Response(text="stopping\n")


def _closed(app_dir: Path) -> Handler:
    async def closed(request: web.Request) -> web.Response:
        return await screens.answer(app_dir, "closed")
    return closed


async def _not_built(request: web.Request) -> web.Response:
    return pages.not_built()


def _page(path: Path, about: dict[str, Any]) -> Handler:
    said = html.escape(json.dumps(about), quote=True)

    async def page(request: web.Request) -> web.Response:
        text = await asyncio.to_thread(path.read_text, encoding="utf-8")
        text = logo_api.with_logo(text, (request.app[FEED].machines or {}).get("logo"))
        return web.Response(text=text.replace("<html ", f'<html data-away="{said}" ', 1),
                            content_type="text/html")
    return page


# -- what the page reads --------------------------------------------------------------------


async def _health(request: web.Request) -> web.Response:
    """`problem`, `problem_code` and `standing`: why the node's facts are not here, as far as they say;
    `relay`: whether the relay runs, when that may be why."""
    feed = request.app[FEED]
    return web.json_response({"ok": True, "version": get_version(), "lan": False, "sign_in": False,
                              "problem": feed.problem, "problem_code": feed.problem_code,
                              "standing": feed.standing() if feed.problem else None,
                              "relay": await request.app[LOOK].state(feed.problem_code),
                              "vps": relay_look.vps() is not None if feed.problem else None})


async def _session(request: web.Request) -> web.Response:
    """No `action_token`: every control of the owner's is off. A cancel, and a change of this dev machine's
    remote access, have the page's key."""
    return web.json_response({"action_token": None, "cancel_token": None})


def _here(request: web.Request) -> Feed:
    feed = request.app[FEED]
    if not feed.connected.is_set():
        raise web.HTTPServiceUnavailable(text=f"{feed.problem or 'connecting to the node'}\n")
    return feed


async def _queue(request: web.Request) -> web.Response:
    return web.json_response(_here(request).queue_now())


async def _machines(request: web.Request) -> web.Response:
    return web.json_response(_here(request).machines)


async def _metrics(request: web.Request) -> web.Response:
    feed = _here(request)
    body = feed.history.reply(request.query.get("machine") or feed.host() or "", feed.now())
    if body is None:
        raise web.HTTPNotFound(text="no such machine\n")
    return web.json_response(body)


async def _events(request: web.Request) -> web.StreamResponse:
    """The queue, the machines and the readings as the node tells them (feed.py)."""
    feed = request.app[FEED]
    try:
        if not await feed.join():
            _here(request)
        sub = feed.bus.subscribe()
        try:
            response = await streams.opened(request)
            await response.write(frame("queue", feed.queue_now(), feed.bus.last_id))
            await response.write(frame("machines", feed.machines or {}, feed.bus.last_id))
            graphs = feed.history.reply(feed.host() or "", feed.now()) or {"history": []}
            await response.write(frame("metrics_history", {"history": graphs["history"]},
                                       feed.bus.last_id))
            while True:
                try:
                    event = await asyncio.wait_for(sub.queue.get(), streams.BEAT_S)
                except TimeoutError:
                    await response.write(BEAT)
                    continue
                if event is None:  # the node is out of reach, or the page is too slow
                    break
                await response.write(encode(event))
        except ConnectionError:
            pass
        finally:
            feed.bus.unsubscribe(sub)
    finally:
        feed.leave()
    return response
