"""Who may open the page: 127.0.0.1 is open to every user of this machine, so an address alone lets
nobody in. `mulebox dashboard open`, which can read the server's secret (a file only its user reads,
running.py), makes a pass good once and for a minute; the server trades it for a cookie of the
browser's and the page's key, and sends the browser on, so the pass never stays in the address.

A cookie alone opens only the empty page: a browser sends 127.0.0.1's cookies to every port there,
so to a server of another user of this machine too. What the node says needs the key as well, which
the page keeps in storage of its own port's (web/src/lib/away.ts) and the browser sends nowhere."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable

COOKIE = "mulebox_away"
PASS_S = 60.0


def _sign(secret: str, said: str) -> str:
    return hmac.new(secret.encode(), said.encode(), hashlib.sha256).hexdigest()


def new_pass(secret: str, now: float | None = None) -> str:
    said = f"{int((time.time() if now is None else now) + PASS_S)}.{secrets.token_hex(16)}"
    return f"{said}.{_sign(secret, said)}"


class Door:
    def __init__(self, secret: str, clock: Callable[[], float] = time.time) -> None:
        self._secret, self._clock = secret, clock
        self._used: dict[str, float] = {}  # a pass used, until it would have run out
        self.cookie = secrets.token_urlsafe(32)
        self.token = secrets.token_urlsafe(32)  # the page's key

    def trade(self, given: str) -> bool:
        """Whether `given` is a pass of this server's, not used and not out of date; used from now."""
        now = self._clock()
        self._used = {said: until for said, until in self._used.items() if until >= now}
        said, _, mark = given.rpartition(".")
        if not given.isascii() or not hmac.compare_digest(mark, _sign(self._secret, said)):
            return False
        until = float(said.split(".")[0])
        if until < now or said in self._used:
            return False
        self._used[said] = until
        return True

    def opens(self, key: str | None) -> bool:
        return bool(key) and hmac.compare_digest(key.encode(), self.token.encode())

    def knows(self, cookie: str | None) -> bool:
        return bool(cookie) and hmac.compare_digest(cookie.encode(), self.cookie.encode())
