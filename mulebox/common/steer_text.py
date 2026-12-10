"""How a record of steering reads (coordinator/steer_log.py): `mulebox status` lists a job's,
`mulebox queue rules` says the order rules' latest change."""

from __future__ import annotations

import time
from typing import Any


def entry(row: dict[str, Any]) -> str:
    """`boost by dashboard, 14:02`."""
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(row.get("at") or 0)))
    return f"{row.get('action', '?')} by {row.get('origin', 'someone')}, {when}"


def job_lines(body: dict[str, Any]) -> list[str]:
    rows = body.get("steered") or []
    return ["steered: " + "; ".join(entry(row) for row in rows)] if rows else []


def rules_line(body: dict[str, Any]) -> list[str]:
    rows = body.get("history") or []
    return [f"Last changed: {entry(rows[-1])}."] if rows else []
