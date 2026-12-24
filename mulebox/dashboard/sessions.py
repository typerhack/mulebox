"""Browsers signed in to the `lan` mode dashboard, kept through a restart.

A sign-in ends after 7 days unused and after 30 days whatever its use (the owner's pick,
2026-12-24). They are kept in `signed-in` beside the password's hash, as every upgrade restarts the
dashboard: only a hash of each token, which signs nobody in, with when it was made and last used.
The file is bound to the password in force: another one, set while the dashboard was down
too, and none of them counts. A file that cannot be read is no sign-ins at all, never an open
door. Jobs run as the same user and could write it, as they could the password's own files
(docs/design.md, The dashboard's password, from the dashboard). No aiohttp here.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Callable
from pathlib import Path

from mulebox.common.log import get_logger
from mulebox.dashboard.lanfiles import write_private

DAY_S = 24 * 3600
IDLE_S = 7 * DAY_S
LONGEST_S = 30 * DAY_S
SAVE_USE_EVERY_S = 3600  # a use alone is written at most this often
CLOCK_SLACK_S = 300.0  # a clock set back a little after the sign-in
MAX_SESSIONS = 64
FILE_NAME = "signed-in"
_log = get_logger(__name__)


def _key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _bound(password_hash: str | None) -> str:
    return hashlib.sha256(b"signed-in:" + (password_hash or "").encode("utf-8")).hexdigest()


class Sessions:
    """`directory` None keeps them in memory alone."""

    def __init__(self, clock: Callable[[], float], directory: Path | None = None,
                 password_hash: str | None = None, limit: int = MAX_SESSIONS) -> None:
        self._clock, self._limit = clock, limit
        self._path = directory / FILE_NAME if directory is not None else None
        self._password = _bound(password_hash)
        self._held: dict[str, tuple[float, float]] = self._load()  # hash: made, last used
        self._saved_use: dict[str, float] = {key: used for key, (_, used) in self._held.items()}

    def _live(self, made: float, used: float) -> bool:
        now = self._clock()
        return made - CLOCK_SLACK_S <= now < min(made + LONGEST_S, used + IDLE_S)

    def _load(self) -> dict[str, tuple[float, float]]:
        if self._path is None:
            return {}
        try:
            said = json.loads(self._path.read_text(encoding="utf-8"))
            if said["password"] != self._password:
                return {}
            held = {str(key): (float(made), float(used)) for key, made, used in said["signed_in"]}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _log.warning("the kept sign-ins cannot be read; every browser signs in again: %s", exc)
            return {}
        live = [(key, times) for key, times in held.items() if self._live(*times)]
        return dict(live[-self._limit:])

    def _save(self) -> None:
        if self._path is None:
            return
        rows = [[key, made, used] for key, (made, used) in self._held.items()]
        try:
            write_private(self._path, json.dumps({"password": self._password, "signed_in": rows}) + "\n")
        except OSError as exc:
            _log.warning("the sign-ins were not kept, a restart ends them: %s", exc)
            try:  # an older file would bring back a sign-in that has ended
                self._path.unlink(missing_ok=True)
            except OSError as left:
                _log.error("%s is out of date and could not be removed: %s", self._path, left)
        self._saved_use = {key: used for key, (_, used) in self._held.items()}

    def create(self) -> str:
        now = self._clock()
        self._held = {key: times for key, times in self._held.items() if self._live(*times)}
        while len(self._held) >= self._limit:  # dicts keep order: the oldest goes first
            del self._held[next(iter(self._held))]
        token = secrets.token_urlsafe(32)
        self._held[_key(token)] = (now, now)
        self._save()
        return token

    def valid(self, token: str | None) -> bool:
        """Whether it is signed in. Asking is not a use: an open page asks all day by itself."""
        times = self._held.get(_key(token)) if token else None
        return times is not None and self._live(*times)

    def used(self, token: str | None) -> None:
        """A person used the page: the 7 days start again, never past the 30."""
        if not token or not self.valid(token):
            return
        key, now = _key(token), self._clock()
        made, before = self._held[key]
        self._held[key] = (made, max(before, now))
        if now - self._saved_use.get(key, 0.0) >= SAVE_USE_EVERY_S:
            self._save()

    def action_token(self, token: str) -> str:
        """Proof that a request came from a page of this session. A page can read this, unlike
        the `HttpOnly` cookie, and it reveals nothing about the cookie. It needs no storing and
        ends with the session, and without the cookie it is worth nothing."""
        return hashlib.sha256(b"action:" + token.encode("utf-8")).hexdigest()

    def end(self, token: str | None) -> None:
        if token and self._held.pop(_key(token), None):
            self._save()

    def end_others(self, token: str | None = None) -> int:
        """End every sign-in but `token`'s; how many were ended."""
        before = self.count()
        kept = _key(token) if token else ""
        self._held = {key: times for key, times in self._held.items() if key == kept}
        self._save()
        return before - self.count()

    def new_password(self, password_hash: str | None) -> int:
        """End them all: those to come belong to this password. How many were ended."""
        self._password = _bound(password_hash)
        return self.end_others()

    def count(self) -> int:
        """Browsers signed in now."""
        return sum(self._live(*times) for times in self._held.values())
