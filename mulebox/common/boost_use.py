"""Whether a boosted job is short of CPU (M16.14, docs/design.md, The card: "Boosted, using what
it asks").

A boosted job using little looks like a boost that failed. Whether it is short is read, not
guessed: `cpu_waiting_pct`, how much of the last 10 s its tasks waited for a core (the kernel's
`cpu.pressure` of its groups, worker/cgroups.py `waiting_pct`). Under WAITING_FEW_PCT it gets the
CPU it asks for, and `mulebox status` says so in the words the dashboard's card uses
(web/src/lib/output.ts). A worker too old to read the pressure sends none, and nothing is said.
"""

from __future__ import annotations

from typing import Any

WAITING_FEW_PCT = 10.0
USING_WHAT_IT_ASKS = "Boosted, using what it asks"


def whole(pct: float) -> int:
    """A percent to the whole, halves up, as the card's Math.round does (Python's round would
    make 2.5 a 2 where the card says 3)."""
    return int(pct + 0.5)


def few(waiting_pct: Any) -> bool | None:
    """Whether its tasks waited under WAITING_FEW_PCT; None when not a number (a bool is not)."""
    if not isinstance(waiting_pct, (int, float)) or isinstance(waiting_pct, bool):
        return None
    return waiting_pct < WAITING_FEW_PCT


def shown(waiting_pct: Any) -> str | None:
    """The wait as the boosted line words it, for a view's fingerprint (common/view_marks.py):
    "never" under one percent, the whole percent under WAITING_FEW_PCT, else "short"; None when
    not read. So "never waited" redraws as the wait reaches 1%, not on every sample."""
    if few(waiting_pct) is None:
        return None
    if not few(waiting_pct):
        return "short"
    return "never" if waiting_pct < 1 else str(whole(waiting_pct))


def using_what_it_asks(boosted: Any, waiting_pct: Any) -> bool:
    return bool(boosted) and few(waiting_pct) is True


def waited_text(waiting_pct: float) -> str:
    """How long it waited, in the card's words: "never waited for a core" under one percent."""
    if waiting_pct < 1:
        return "never waited for a core in the last 10 s"
    return f"waited for a core {whole(waiting_pct)}% of the last 10 s"


def status_line(body: dict[str, Any]) -> str | None:
    """`mulebox status` of a running boosted job that is not short of CPU; None otherwise."""
    activity = body.get("activity")
    if not isinstance(activity, dict):
        return None
    waiting = activity.get("cpu_waiting_pct")
    if not using_what_it_asks(body.get("boost"), waiting):
        return None
    return f"  {USING_WHAT_IT_ASKS}: {waited_text(float(waiting))}"
