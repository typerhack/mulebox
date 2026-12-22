"""Which of the nodes that could run a waiting row it is played on (start_estimate.py), as the
order of nodes would send it (placement.py, node_choice.py): the node picked for it, then the nodes
at home, then those in other places, or those first where the owner's order says so. A later group
gets the row when the one before cannot start it within the wait between them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.coordinator import placement

Start = Callable[[list[Any]], float | None]  # when some nodes would start the row


def groups(fit: list[Any], prefer: str | None) -> list[list[Any]]:
    up = [n for n in fit if not n.out]
    picked = [n for n in up if n.name == prefer]
    rest = [n for n in up if n.name != prefer]
    found = [picked, [n for n in rest if n.projects is not None and n.first],
             [n for n in rest if n.projects is None],
             [n for n in rest if n.projects is not None and not n.first]]
    return [group for group in found if group]


def narrow(fit: list[Any], row: dict[str, Any], start_of: Start,
           now: float) -> tuple[list[Any], float]:
    """(the nodes the row goes to, the time before which they do not take it)."""
    prefer = row.get("prefer")
    found = groups(fit, prefer)
    if not found:
        return fit, now
    begun = max(now, 0.0)
    for i, group in enumerate(found[:-1]):
        start = start_of(group)
        wait = (placement.FAR_WAIT_S if group[0].name == prefer
                else min(n.wait_s for n in found[i + 1]))
        later = [at for other in found[i + 1:] if (at := start_of(other)) is not None]
        if start is not None and (start - now <= wait or not later or min(later) >= start):
            return group, begun
        if start is None:
            if not later:
                return group, begun
            begun = max(begun, (row.get("queued_at") or now) + wait)
    return found[-1], begun
