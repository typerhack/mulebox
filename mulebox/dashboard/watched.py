"""What an open page shows beside the queue, told on the stream it has open anyway, so that it asks
nothing again and again (M27.24; design.md, Pushed, not asked).

`/api/events` begins with `hello`, whose `key` names that one stream. The page sends the key with
the addresses it shows (`POST /api/watched`) each time they change, and none while it is hidden. Each is
read here as its own GET would answer it, by the same handler: once at once, then every so often
(EVERY), and told as `told` only when the answer changed. A read costs the node what a page's question
did, and nothing goes over the network for one that says the same.

A graph's readings only grow, so of those the new ones alone are sent (`more`).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import secrets
from typing import Any

from aiohttp import web

from mulebox.common.log import get_logger
from mulebox.dashboard import login
from mulebox.dashboard.events import Event, Subscriber

_log = get_logger(__name__)
MOST = 1000  # addresses of one page; Settings has one for each node and about ten more
METRICS = "/api/metrics"
_NAME = r"[^/]+"
# How often each is read, in seconds: the pace the pages asked at before.
EVERY: tuple[tuple[re.Pattern[str], float], ...] = tuple((re.compile(path), every) for path, every in (
    (METRICS, 2.0),
    (rf"/api/jobs/{_NAME}", 5.0),  # a running job's times move, so it is told at each read
    (r"/api/(asks|remote|retired|gate|light|mirrors|placement|password|two-factor|bar-icon|queue/rules)", 5.0),
    (rf"/api/machines/{_NAME}/settings", 5.0),
    (rf"/api/usage/{_NAME}", 10.0),
    (r"/api/(storage|stats|usage)", 60.0),
))


def every(address: str) -> float | None:
    """How often `address` is read; None for one that no page may watch."""
    path = address.partition("?")[0]
    return next((seconds for known, seconds in EVERY if known.fullmatch(path)), None)


async def answer(request: web.Request, address: str) -> dict[str, Any]:
    """What GET `address` would answer whoever sent `request`: `body`, or `status` and `text`."""
    try:
        asked = request.clone(method="GET", rel_url=address)
        found = await request.app.router.resolve(asked)
        found.add_app(request.app)
        asked._match_info = found  # as aiohttp's own Application does; its version is pinned
        reply = await found.handler(asked)
    except web.HTTPException as exc:
        reply = exc
    text = getattr(reply, "text", None) or ""
    return {"body": json.loads(text)} if reply.status == 200 else {"status": reply.status, "text": text.strip()}


def mark(said: dict[str, Any]) -> str:
    """Changes when what it says does; `now`, which ages are counted from, once a minute."""
    body = said.get("body")
    if isinstance(body, dict) and isinstance(body.get("now"), (int, float)):
        said = {"body": {**body, "now": body["now"] // 60}}
    return json.dumps(said, sort_keys=True)


def grown(address: str, had: dict[str, Any] | None, said: dict[str, Any]) -> dict[str, Any]:
    """`said`, or for a graph whose earlier readings the page has, the new ones alone."""
    if address.partition("?")[0] != METRICS or not had or "body" not in had or "body" not in said:
        return said
    old, new = had["body"]["history"], said["body"]["history"]
    if not old or not new or new[0]["t"] > old[-1]["t"]:  # nothing in common: whole
        return said
    return {"more": {**said["body"], "history": [one for one in new if one["t"] > old[-1]["t"]]},
            "from": new[0]["t"]}


class Watching:
    """One open stream: the addresses its page shows, each read by a task of its own."""

    def __init__(self, request: web.Request, sub: Subscriber) -> None:
        self.key = secrets.token_urlsafe(16)
        self._request, self._sub, self._turn = request, sub, -1
        self._tasks: dict[str, asyncio.Task] = {}

    def show(self, addresses: list[str], turn: int, again: list[str]) -> None:
        """The page shows these now; an older list that arrives late (`turn`) changes nothing. Those in
        `again` are told anew and whole, changed or not: the page may have something else for them."""
        for address in again:
            if address in self._tasks:
                self._tasks.pop(address).cancel()
                self._tasks[address] = self._start(address)
        if turn <= self._turn:
            return
        self._turn = turn
        for gone in set(self._tasks) - set(addresses):
            self._tasks.pop(gone).cancel()
        for address in addresses:
            if address not in self._tasks:
                self._tasks[address] = self._start(address)

    def _start(self, address: str) -> asyncio.Task:
        return asyncio.create_task(self._follow(address), name="watched")

    async def _follow(self, address: str) -> None:
        had: dict[str, Any] | None = None
        while not self._sub.dropped and login.still_in(self._request):
            try:
                said = await answer(self._request, address)
            except Exception:  # noqa: BLE001 - one bad read must not end it, as with the hub's loops
                _log.exception("could not read %s for a page", address)
                said = {"status": 500, "text": "the dashboard could not read it; its log says why"}
            if had is None or mark(said) != mark(had):
                if not self._sub.offer(Event("", "told", {"path": address, **grown(address, had, said)})):
                    return  # too slow, so its stream ends
                had = said
            await asyncio.sleep(every(address) or 60.0)

    async def end(self) -> None:
        tasks, self._tasks = list(self._tasks.values()), {}
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


OPEN = web.AppKey("watching", dict[str, Watching])


@contextlib.asynccontextmanager
async def watching(request: web.Request, sub: Subscriber):
    """The stream of `request`, whose page may say what it shows for as long as it is open."""
    page = Watching(request, sub)
    request.app[OPEN][page.key] = page
    try:
        yield page
    finally:
        del request.app[OPEN][page.key]
        await page.end()


def _listed(addresses: Any) -> bool:
    return (isinstance(addresses, list) and len(addresses) <= MOST
            and all(isinstance(one, str) and every(one) for one in addresses))


async def _shows(request: web.Request) -> web.Response:
    login.same_site(request)
    try:
        body = await request.json()
        key, turn, addresses, again = body["key"], body["turn"], body["paths"], body.get("again", [])
        if not (isinstance(key, str) and type(turn) is int and _listed(addresses) and _listed(again)):
            raise ValueError("not a list of what a page can show")
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text="key, turn and paths, each path one a page can watch\n") from None
    page = request.app[OPEN].get(key)
    if page is None:
        raise web.HTTPNotFound(text="that stream is closed\n")
    page.show(addresses, turn, again)
    return web.json_response({"ok": True})


def add_routes(app: web.Application) -> None:
    app[OPEN] = {}
    app.router.add_post("/api/watched", _shows)
