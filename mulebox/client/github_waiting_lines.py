"""Lines of `mulebox queue` for GitHub jobs waiting in GitHub's own queue for the node's runners
(M16.12, coordinator/gh_waiting.py): their time limit does not count this wait. GitHub cancels a
job queued for 24 hours; from WARN_H hours the line says when. Pure: no terminal I/O.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from mulebox.common.units import duration as human_duration

GITHUB_LIMIT_S = 24 * 3600
WARN_H = 20
NOTE = "its time limit does not count this wait"


def _queued_at(job: dict[str, Any]) -> float | None:
    try:
        return datetime.fromisoformat(str(job.get("created_at")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _clean(value: Any) -> str:
    return "".join(ch if ch.isprintable() else "?" for ch in str(value or ""))


def render(jobs: Any, now: float, width: int = 10_000) -> list[str]:
    """No lines when nothing waits there."""
    rows = [job for job in jobs or [] if isinstance(job, dict)]
    if not rows:
        return []
    out = [f"Waiting in GitHub's queue ({len(rows)}): {NOTE}"[:width]]
    for job in rows:
        since = _queued_at(job)
        waited = f", waiting {human_duration(max(0.0, now - since))}" if since else ""
        name = " / ".join(part for part in (_clean(job.get("workflow")), _clean(job.get("name")))
                          if part)
        out.append(f"  {_clean(job.get('repo'))}  {name}  {_clean(job.get('branch'))}"
                   f"{waited}"[:width])
        if since and now - since >= WARN_H * 3600:
            left = max(0.0, since + GITHUB_LIMIT_S - now)
            out.append(f"    GitHub cancels it in about {human_duration(left)}, at 24 hours "
                       "queued"[:width])
    return out
