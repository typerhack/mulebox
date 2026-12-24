"""`lan` mode state: who may connect, the password in force and the login limiter.

The browsers signed in are sessions.py's. A new password ends them at once (`replace_password`,
and `refresh` for one set on the node's command line). No aiohttp here.
"""

from __future__ import annotations

import asyncio
import ipaddress
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.dashboard import signin
from mulebox.dashboard.sessions import Sessions

FREE_FAILURES = 5
FIRST_WAIT_S = 30.0
MAX_WAIT_S = 900.0
MAX_TRACKED = 1024


class LoginLimiter:
    """Per-address: a few free failures, then a doubling wait up to `MAX_WAIT_S`.

    Per address, not global, so that one device cannot lock everyone else out.
    """

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._failed: dict[str, tuple[int, float]] = {}

    def retry_after(self, who: str) -> float:
        """Seconds until `who` may try again; 0 means now."""
        _, until = self._failed.get(who, (0, 0.0))
        return max(0.0, until - self._clock())

    def failed(self, who: str) -> None:
        count = self._failed.get(who, (0, 0.0))[0] + 1
        over = count - FREE_FAILURES
        wait = min(FIRST_WAIT_S * 2 ** (over - 1), MAX_WAIT_S) if over > 0 else 0.0
        if len(self._failed) >= MAX_TRACKED and who not in self._failed:
            self._failed.clear()
        self._failed[who] = (count, self._clock() + wait)

    def succeeded(self, who: str) -> None:
        self._failed.pop(who, None)


@dataclass
class LanAccess:
    """Everything the TLS listener's rules need."""

    network: ipaddress.IPv4Network
    hosts: frozenset[str]
    listen: tuple[str, int]  # the LAN listener's address and port
    password_hash: str | None  # None: no sign-in on this listener (signin.py)
    sessions: Sessions
    limiter: LoginLimiter
    # One hash at a time: scrypt takes memory and CPU from jobs on the node.
    hashing: asyncio.Lock = field(default_factory=asyncio.Lock)
    tls: bool = False
    directory: Path | None = None  # where the password is kept; None: it cannot be changed here
    configured: bool = True  # node.toml's `lan_password`
    seen: signin.Stamp = ()  # the files as last read

    def refresh(self) -> None:
        """Take over a password set or removed on the node's command line; every sign-in ends.
        While the files cannot be read a password in force stays in force, and an open page
        closes, as they may ask for one."""
        if self.directory is None or (now := signin.stamp(self.directory)) == self.seen:
            return
        found = signin.current(self.directory, self.configured)
        if found == signin.UNREADABLE:
            if self.password_hash is None:
                self.replace_password(found)
            return
        if found != self.password_hash:
            self.replace_password(found)
        self.seen = now

    def replace_password(self, stored: str | None) -> int:
        """`stored` is in force from now on; how many sign-ins it ended."""
        self.password_hash = stored
        self.seen = ()  # read again at the next request: a change made meanwhile is not missed
        return self.sessions.new_password(stored)

    def is_lan_socket(self, sockname: object) -> bool:
        """True for the LAN listener, and when it is unknown: never assume the open one."""
        if not isinstance(sockname, tuple) or len(sockname) < 2:
            return True
        return sockname[:2] == self.listen

    def allows(self, remote: str | None) -> bool:
        try:
            return ipaddress.ip_address(remote or "") in self.network
        except ValueError:
            return False
