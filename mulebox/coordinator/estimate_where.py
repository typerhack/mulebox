"""Which of the nodes that could run a waiting row it is played on (start_estimate.py), as the
order of nodes would send it (placement.py, node_choice.py). A node at home leaves a row to a node
before it only when that one is free now; a node in another place takes it once those before it
cannot start it within its wait. The node picked for the row goes before them all."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.coordinator import placement

Start = Callable[[list[Any]], float | None]  # when some nodes would start the row


def narrow(fit: list[Any], row: dict[str, Any], start_of: Start,
           now: float) -> tuple[list[Any], float]:
    """(the nodes the row goes to, the time before which they do not take it)."""
    up = [n for n in fit if not n.out]
    begun = now
    picked = [n for n in up if n.name == row.get("prefer")]
    if picked and len(up) > 1:
        start = start_of(picked)
        since = row.get("prefer_since") or now
        if now - since < placement.FAR_WAIT_S:
            if start is not None and start - now <= placement.FAR_WAIT_S:
                return picked, now
            if start is None:
                begun = since + placement.FAR_WAIT_S
    if not any(n.projects is not None or n.before for n in up):
        return up or fit, begun  # equals at home: the first to come free
    home = [n for n in up if n.projects is None]
    best: tuple[float, float, Any] | None = None  # when, the time it is taken from, the node
    for node in sorted(up, key=lambda n: len(_before(n, up))):
        start = start_of([node])
        since = begun if node.projects is None else _from(node, up, row, start_of, now, begun)
        if start is None or since is None:
            continue
        if best is None or max(start, since) < best[0]:
            best = (max(start, since), since, node)
    if best is None:
        return home or up, begun
    return [best[2]], best[1]


def _before(node: Any, up: list[Any]) -> list[Any]:
    if node.before is None:
        return [n for n in up if n.projects is None] if node.projects is not None else []
    return [n for n in up if n.name in node.before]


def _from(node: Any, up: list[Any], row: dict[str, Any], start_of: Start, now: float,
          begun: float) -> float | None:
    """From when a node in another place takes the row, None while those before it are in time."""
    before = _before(node, up)
    if not before:
        return begun
    start = start_of(before)
    if start is None:
        return max(begun, (row.get("queued_at") or now) + node.wait_s)
    return None if start - now <= node.wait_s else begun
