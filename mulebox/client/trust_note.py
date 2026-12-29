"""That this dev machine's pairing ends soon, said two weeks before (design.md, Always connected, M36.2): it is
paired again at home alone, and with remote access always on nobody would think of it until it stops
away from home. The other end, 30 days unused, moves with each use and is not told here: the node says it."""

from __future__ import annotations

import sys
import time

from mulebox.client import remote_state

SOON_S = 14 * 86_400


def ends(node: str, now: float) -> int | None:
    """When the pairing with `node` ends whatever its use, if that is within two weeks."""
    found = remote_state.read() or {}
    paired, days = found.get("paired_at"), found.get("total_days")
    if found.get("node") != node or type(paired) is not int or type(days) is not int:
        return None
    at = paired + days * 86_400
    return at if now < at <= now + SOON_S else None


def text(node: str, now: float | None = None) -> str | None:
    now = time.time() if now is None else now
    at = ends(node, now)
    if at is None:
        return None
    days = max(1, round((at - now) / 86_400))
    return (f"this dev machine's pairing with {node} ends {time.strftime('%Y-%m-%d', time.localtime(at))}, in "
            f"{days} day{'' if days == 1 else 's'}: pair it again at home before that, with `mulebox remote pair`")


def say(node: str) -> None:
    if said := text(node):
        print(f"mulebox: {said}", file=sys.stderr, flush=True)
