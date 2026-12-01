"""The newest mulebox on PyPI, asked only when a person runs `mulebox skill status`.

One short request to PyPI's public JSON page for the package, with no data of the user's in it;
`None` when it cannot be reached in time (offline, a proxy), so the caller says it could not
tell and carries on. Never asked by a job, a node or an agent's ordinary command.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable

URL = "https://pypi.org/pypi/mulebox/json"
TIMEOUT_S = 4.0

Fetch = Callable[[str, float], bytes]


def _fetch(url: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": "application/json",
                                                   "User-Agent": "mulebox"})
    with urllib.request.urlopen(request, timeout=timeout_s) as reply:  # noqa: S310 - fixed https URL
        return reply.read(2_000_000)


def latest(fetch: Fetch = _fetch) -> str | None:
    """The newest release's version, such as `1.55.2`; None when PyPI could not tell."""
    try:
        found = json.loads(fetch(URL, TIMEOUT_S))["info"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found if isinstance(found, str) and found else None
