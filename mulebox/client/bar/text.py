"""Text for a bar: names and notes from jobs, agents and people made safe to draw, and times in
words. A name can hold anything a repository's owner typed: line breaks that would add a row, codes
that turn the reading direction, or a page of it. All of it goes through `clean`."""

from __future__ import annotations

import re
import time
import unicodedata
from typing import Any

from mulebox.common.status import number

NAME, NOTE, ROW = 40, 80, 120
_ARG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def clean(value: Any, limit: int = NAME) -> str:
    """`value` on one line, with nothing that is not drawn, at most `limit` characters."""
    if value is None:
        return ""
    raw = str(value)[:limit * 8]
    shown = "".join(" " if unicodedata.category(ch)[0] in "CZ" else ch for ch in raw)
    text = " ".join(shown.split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def argument(value: Any) -> str | None:
    """`value` where it can be a word of a command a click runs: never an option, never cut."""
    return value if isinstance(value, str) and _ARG.fullmatch(value) else None


def counted(value: Any) -> dict[str, Any] | None:
    """A count the job reported (coordinator/progress.py, `counted`)."""
    found = value if isinstance(value, dict) else {}
    done, total = found.get("done"), found.get("total")
    if not isinstance(done, int) or not isinstance(total, int) or done < 0 or total <= 0:
        return None
    return {"source": clean(found.get("source")), "runner": clean(found.get("runner")) or None,
            "done": done, "total": total}


def length(seconds: Any) -> str:
    """`4m`, `1h 12m`; `under 1m`. A menu is printed again once a minute, so no seconds."""
    minutes = int(max(0.0, number(seconds) or 0.0) // 60)
    if minutes < 1:
        return "under 1m"
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest}m"
    return f"{hours}h {rest}m" if rest else f"{hours}h"


def about(seconds: float) -> str:
    """`about 5m`: an estimate, to the nearest minute."""
    return "under a minute" if seconds < 60 else f"about {length(round(seconds / 60) * 60)}"


def ago(at: Any, now: float) -> str:
    """`12m ago`, `1h ago`, `3d ago`; `just now`."""
    seconds = max(0.0, now - (number(at) or now))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    return f"{int(seconds // 86400)}d ago"


def clock(at: Any, now: float) -> str:
    """`14:02`, with the day when it is not today."""
    when, today = time.localtime(number(at) or 0), time.localtime(now)
    same = when[:3] == today[:3]
    return time.strftime("%H:%M" if same else "%Y-%m-%d %H:%M", when)
