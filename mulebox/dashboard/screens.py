"""The error screens a dashboard's server answers with by itself (docs/design.md, When something is
wrong): the node's (server.py) and the one a dev machine serves to itself (away/server.py). The app has
its own for what it meets while it runs (web/src/features/screens/).

Each is one HTML file with its stylesheet in it, made by the front end's build (web/dev/screenPages.tsx)
into `app/screens/`, whose words are in web/src/features/screens/served.tsx. The page's security policy
stays as it is but for that one stylesheet, allowed by its hash (`policy`). With no build, or a build
from before them, the same is said in a few lines of plain HTML.

Only a browser that opens a page gets one (`for_a_person`): the API, scripts and files keep their short
text answers. An unknown address before a sign-in still leads to the sign-in page (login.py), so it tells
nobody what is there. None of them names a path, an error or a version: those are in the log.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import html
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from aiohttp import web

from mulebox.common.log import get_logger

_log = get_logger(__name__)
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
STYLE = web.ResponseKey("screen_style", str)  # on a response: its stylesheet's hash, for `policy`


@dataclass(frozen=True)
class Screen:
    status: int
    title: str  # these two are for a server with no build
    say: str


SCREENS = {
    "missing": Screen(404, "Nothing at this address", "Check the address, or go to the dashboard at /."),
    "broken": Screen(500, "Something went wrong", "The dashboard could not make this page. Try again; if it "
                     "stays, `mulebox service restart dashboard` on the machine that serves it."),
    "broken-away": Screen(500, "Something went wrong", "Open the dashboard again from the mulebox icon, or "
                          "with `mulebox dashboard open`."),
    "updating": Screen(503, "Updating", "An update is being installed. Try again in a minute or two."),
    "off": Screen(503, "mulebox is turned off", "On this machine, `mulebox on` turns it on again."),
    "tries": Screen(429, "Too many tries", "Too many wrong passwords came from this device. Try again in "
                    "{{wait}}, at {{at}}. Forgot it? `mulebox dashboard password` on the machine that runs "
                    "mulebox sets a new one."),
    "closed": Screen(200, "This page has closed", "Open the dashboard again from the mulebox icon, or with "
                     "`mulebox dashboard open`."),
}


def _plain(screen: Screen) -> str:
    said = "".join(f"<code>{part}</code>" if index % 2 else part
                   for index, part in enumerate(html.escape(screen.say).split("`")))
    return ('<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{screen.title} - mulebox</title></head>\n"
            f"<body><h1>{screen.title}</h1>\n<p>{said}</p>\n</body></html>\n")


def _read(app_dir: Path, name: str) -> str | None:
    try:
        return (app_dir / "screens" / f"{name}.html").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


async def answer(app_dir: Path, name: str, **slots: str) -> web.Response:
    """The screen `name`, its `{{slots}}` filled in."""
    screen = SCREENS[name]
    text = await asyncio.to_thread(_read, app_dir, name)
    style = text.partition("<style>")[2].partition("</style>")[0] if text else ""
    text = text or _plain(screen)
    for slot, value in slots.items():
        text = text.replace("{{" + slot + "}}", html.escape(value))
    response = web.Response(text=text, status=screen.status, content_type="text/html",
                            headers={"Cache-Control": "no-store"})
    if style:
        response[STYLE] = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    return response


def policy(base: str, response: web.StreamResponse) -> str:
    """The security policy `base`, which on a screen also takes the stylesheet written in it."""
    found = response.get(STYLE)
    return base.replace("style-src 'self'", f"style-src 'self' 'sha256-{found}'") if found else base


def for_a_person(request: web.Request) -> bool:
    """Whether a browser opens this address as a page."""
    return ("text/html" in request.headers.get("Accept", "") and request.path != "/healthz"
            and not request.path.startswith("/api/"))


def middleware(app_dir: Path, broken: str = "broken",
               standing: Callable[[], str | None] = lambda: None):  # noqa: ANN201 - aiohttp's own type
    """Turns what a page's address ended in into a screen: nothing there, or a failure. `standing`: why
    this server may fail at the moment (standing.py), asked only when it did."""

    @web.middleware
    async def screens(request: web.Request, handler: Handler) -> web.StreamResponse:
        if not for_a_person(request):
            return await handler(request)
        try:
            return await handler(request)
        except web.HTTPNotFound:
            return await answer(app_dir, "missing")
        except web.HTTPException as exc:
            if exc.status < 500:
                raise
        except (ConnectionError, asyncio.CancelledError):
            raise
        except Exception:
            _log.exception("the page %s could not be made", request.path)
        return await answer(app_dir, await asyncio.to_thread(standing) or broken)
    return screens
