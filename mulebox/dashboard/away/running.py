"""One page server a dev machine: `open_page` finds the one that runs, or starts it and leaves it
running, and opens the browser at it with a pass (door.py). `serve` is that server.

`~/.mulebox/away-page/server.json`, which only its user may read, names its port and secret. Another
program may sit on that port by now, so the server proves it knows the secret before a pass is given
to it. One of another version, or for another node, is told to stop and replaced. It ends by itself
when no page has been open for a while (server.py, IDLE_S).
"""

from __future__ import annotations

import contextlib
import fcntl
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from hashlib import sha256
from pathlib import Path
from typing import Any, TextIO

from mulebox.client import report, route
from mulebox.common import private_file
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.dashboard.away import door
from mulebox.version import get_version

PORT = 8097  # tried first, so an address a person kept often still works; else any free one
START_S = 15.0
HOST = "127.0.0.1"
COMMAND = "serve-away"


class AwayPageError(MuleboxError):
    error_code = "dashboard.listen"


def folder() -> Path:
    return Path.home() / ".mulebox" / "away-page"


def proof(secret: str, nonce: str) -> str:
    return hmac.new(secret.encode(), f"prove:{nonce}".encode(), sha256).hexdigest()


def _read(where: Path) -> dict[str, Any] | None:
    try:
        found = json.loads((where / "server.json").read_text(encoding="utf-8"))
        return found if isinstance(found["port"], int) and isinstance(found["secret"], str) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _ask(found: dict[str, Any], path: str, **query: str) -> str | None:
    url = f"http://{HOST}:{found['port']}{path}?{urllib.parse.urlencode(query)}"
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    try:
        with direct.open(urllib.request.Request(url, method="POST" if path == "/stop" else "GET"),
                         timeout=2) as reply:
            return reply.read(4096).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _answers(found: dict[str, Any]) -> bool:
    nonce = secrets.token_hex(16)
    return hmac.compare_digest((_ask(found, "/prove", n=nonce) or "").encode(),
                               proof(found["secret"], nonce).encode())


@contextlib.contextmanager
def _alone(where: Path) -> Iterator[None]:
    """Two clicks at once start one server."""
    where.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(where / "lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _start(where: Path) -> None:
    with open(where / "server.log", "w", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, "-m", "mulebox", "dashboard", COMMAND], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True, cwd=Path.home(),
                         env={**os.environ})


def ensure(target: str, where: Path | None = None, start: Callable[[Path], None] = _start,
           sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """The running server's port and secret."""
    where = where or folder()
    with _alone(where):
        found = _read(where)
        if found and _answers(found):
            if (found.get("version"), found.get("target")) == (get_version(), target):
                return found
            _ask(found, "/stop", **{"pass": door.new_pass(found["secret"])})
        (where / "server.json").unlink(missing_ok=True)
        start(where)
        until = time.monotonic() + START_S
        while time.monotonic() < until:
            if (found := _read(where)) and _answers(found):
                return found
            sleep(0.1)
    raise AwayPageError("the page's own server did not start on this machine",
                        fix=f"its log says why: {where / 'server.log'}")


def open_page(config: ClientConfig, job_id: str | None, out: TextIO, *, browser: bool,
              opener: Callable[[str], object], relay: bool = False, ask_id: str | None = None) -> int:
    """`relay`: at the relay's switch on the Remote access page, at home or away."""
    found = ensure(config.coordinator)
    query = {"pass": door.new_pass(found["secret"]), **({"job": job_id} if job_id else {}),
             **({"ask": ask_id} if ask_id else {}), **({"view": "remote"} if relay else {})}
    url = f"http://{HOST}:{found['port']}/open?{urllib.parse.urlencode(query)}"
    what = (f"the relay of {config.coordinator}, on this machine's own page," if relay else
            f"dashboard of {config.coordinator}, through the relay,")
    if browser:
        report.status(out, f"{what} at http://{HOST}:{found['port']}")
        opener(url)
    else:
        report.status(out, f"{what}; good once, for a minute: {url}")
    return 0


def _listen() -> socket.socket:
    for port in (PORT, 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
            sock.listen(64)
            return sock
        except OSError:
            sock.close()
            if port == 0:
                raise
    raise AssertionError("unreachable")


def _device(target: str) -> str | None:
    try:
        return json.loads((route.remote_dir() / "pairing.json").read_text()).get("device")
    except (OSError, ValueError, AttributeError):
        return None


def serve(config: ClientConfig) -> int:
    """Until no page is open for a while, or a newer one replaces it."""
    from aiohttp import web

    from mulebox.dashboard.away.facts import Facts
    from mulebox.dashboard.away.feed import Feed
    from mulebox.dashboard.away.relay import Relay
    from mulebox.dashboard.away.server import build_app
    from mulebox.dashboard.away.way import Way

    where, secret, remote = folder(), secrets.token_urlsafe(32), Way(config)
    feed = Feed(remote)
    app = build_app(feed, Facts(remote, feed), door.Door(secret), lambda nonce: proof(secret, nonce),
                    {"node": config.coordinator, "device": _device(config.coordinator)},
                    switch=Relay(config, remote))
    sock = _listen()
    where.mkdir(mode=0o700, parents=True, exist_ok=True)
    private_file.write(where / "server.json", json.dumps({
        "port": sock.getsockname()[1], "secret": secret, "pid": os.getpid(), "version": get_version(),
        "target": config.coordinator}) + "\n")
    try:  # no access log: it would keep the passes
        web.run_app(app, sock=sock, print=None, access_log=None, shutdown_timeout=2.0)
    finally:
        if (_read(where) or {}).get("secret") == secret:
            (where / "server.json").unlink(missing_ok=True)
    return 0
