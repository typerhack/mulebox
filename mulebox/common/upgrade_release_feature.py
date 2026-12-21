"""An upgrade to a signed release that the node fetches itself (design.md, Upgrading the node from
away, M27.20).

A worker that can fetch and check a release lists `CAPABILITY` among its capabilities
(worker/advert.py); the coordinator makes a release row (`upgrade` action `release`) only for such
a node, and hands it out with the node's claims and heartbeats (`release_upgrades`). No job needs
it. The row's argv is `["upgrade", <version>, SOURCE]`.
"""

from __future__ import annotations

import re

CAPABILITY = "upgrade-release-v1"
SOURCE = "release"
REPLY_FIELD = "release_upgrades"
_VERSION = re.compile(r"(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})")


def version_tuple(text: str) -> tuple[int, int, int] | None:
    """A canonical MAJOR.MINOR.PATCH as numbers; None for anything else."""
    match = _VERSION.fullmatch(text) if isinstance(text, str) else None
    return tuple(int(part) for part in match.groups()) if match else None  # type: ignore[return-value]


def newer(version: str, than: str) -> bool:
    """Whether `version` is above `than`, as numbers; False when either is not canonical."""
    a, b = version_tuple(version), version_tuple(than)
    return a is not None and b is not None and a > b
