"""What `mulebox-link call` says about itself, told apart from what the node's command says.

Through the relay (client/route.py), a request runs as `mulebox-link call <stream> ...` in place
of the ssh command: the node's command's stdout, stderr and exit code come back as they would over
ssh. When the link itself fails or the gateway refuses (not paired, away mode off, the relay out
of reach, a revoked device), it says so on its last stderr line, `mulebox-link: <why> [<code>]`,
and exits 2, 3 or 4. Those become errors with that code, so the fix is the code's own
(error_codes.py); an unreachable one is an SSHUnavailable, as every caller already reads a node
out of reach.
"""

from __future__ import annotations

import re

from mulebox.common import error_codes
from mulebox.common.errors import MuleboxError

PREFIX = "mulebox-link: "
_CODE = re.compile(r"\[([a-z_]+\.[a-z_]+)\]\s*$")


class RelayRefused(MuleboxError):
    """The gateway or the link refused the request (not paired, not open from away, a limit)."""

    error_code = "remote.not_allowed"


def said(stderr: bytes) -> tuple[str, str | None] | None:
    """The link's own line, as (message, code), or None when it said nothing of its own. Only the
    last line counts: the link writes its own failure after everything the node's command wrote,
    so a line of the node's that only looks like one is not taken for it."""
    lines = stderr.decode("utf-8", errors="replace").strip().splitlines()
    if not lines or not lines[-1].startswith(PREFIX):
        return None
    text = lines[-1].removeprefix(PREFIX).strip()
    found = _CODE.search(text)
    code = found.group(1) if found and found.group(1) in error_codes.CODES else None
    return (_CODE.sub("", text).strip() if found else text), code


def unreachable(code: str | None) -> bool:
    known = error_codes.CODES.get(code or "")
    return code is None or (known is not None and known.exit == error_codes.UNREACHABLE)


def raise_said(stderr: bytes, unavailable: type[MuleboxError], exit_code: int = 0) -> None:
    """Raise the link's own failure, if it wrote one: `unavailable` (the ssh module's
    SSHUnavailable) for a node out of reach, RelayRefused otherwise. A link ended by a signal
    (a negative `exit_code`) had no chance to say anything: that is `unavailable` too, so a
    transfer resumes as after any drop rather than taking it for the node's answer."""
    found = said(stderr)
    if found is None:
        if exit_code < 0:
            raise unavailable(f"through the relay: the link was ended by signal {-exit_code}",
                              error_code="relay.unreachable")
        return
    message, code = found
    text = f"through the relay: {message}"
    if unreachable(code):
        raise unavailable(text, error_code=code or "relay.unreachable")
    raise RelayRefused(text, error_code=code)
