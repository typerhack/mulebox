"""The History page's filters: `/api/history` parameters checked, then one SQL where clause.

The filters are the Statistics page's (coordinator/stats.py GROUPS: project, job, client,
worker, kind), each an exact value, plus:
- `result`: passed, failed or cancelled, as the job lists show them (common/status.py
  `shown_state`): failed counts timed out and interrupted runs too (the Failed tab's set), and
  cancelled counts a job stopped as stuck (on the wire a cancelled outcome). A GitHub run
  released by an older mulebox, with no result of its own (`released`), matches none.
- `q`: part of the project, job name or branch, any case; `%`, `_` and `\\` are taken as typed.
- `run_kind`: what kind of run (run_kinds.py: gate, related, ordinary, ci, upgrade, hold).
- a period, `span` = (from, to) in epoch seconds: finished at or after `from`, before `to`;
  either may be left out.
Every filter is in the where clause, so paging with `before` keeps them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from mulebox.common.protocol import JobState
from mulebox.common.status import ENDED_BADLY, RUNNER_KIND
from mulebox.coordinator import run_kinds
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.stats import GROUPS, KINDS

RESULTS = ("passed", "failed", "cancelled")
NAMES = (*GROUPS, "result", "q", "run_kind")  # every filter, as the request names it
Span = tuple[float | None, float | None]
MAX_TEXT = 200
_RELEASED = f"(kind = '{RUNNER_KIND}' AND ci_result = '{{}}')"  # status.shown_state: released
RESULT_SQL = {
    "passed": (f"outcome = 'passed' AND NOT {_RELEASED}", ()),
    "failed": (f"outcome IN ({', '.join('?' * len(ENDED_BADLY))}) "
               f"AND NOT (outcome = 'failed' AND {_RELEASED})", ENDED_BADLY),
    "cancelled": ("outcome = 'cancelled'", ()),
}
_SEARCHED = ("project", "job", "branch")


def filters(query: Mapping[str, str]) -> dict[str, str]:
    """The filters asked for, empty ones left out; BadRequest on a value it cannot take."""
    found = {}
    for name in NAMES:
        value = query.get(name, "").strip() if name == "q" else query.get(name, "")
        if not value:
            continue
        if len(value) > MAX_TEXT:
            raise BadRequest(f"{name} must be at most {MAX_TEXT} characters")
        if name == "kind" and value not in KINDS:
            raise BadRequest(f"kind must be one of {', '.join(KINDS)}")
        if name == "result" and value not in RESULTS:
            raise BadRequest(f"result must be one of {', '.join(RESULTS)}")
        if name == "run_kind" and value not in run_kinds.KINDS:
            raise BadRequest(f"run_kind must be one of {', '.join(run_kinds.KINDS)}")
        found[name] = value
    return found


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def span(start: float | None, end: float | None) -> Span:
    """A period checked: BadRequest for a bound that is no finite number (nan or inf, which
    SQLite would read as no bound or every row) and when it ends before it starts."""
    if any(bound is not None and not math.isfinite(bound) for bound in (start, end)):
        raise BadRequest("from and to must be finite numbers")
    if start is not None and end is not None and end < start:
        raise BadRequest("to must not be before from")
    return start, end


def where(chosen: Mapping[str, str], before: float | None = None,
          period: Span = (None, None), only: frozenset[str] | None = None) -> tuple[str, tuple]:
    """The where clause and its parameters for finished jobs matching `chosen` (`filters`)
    in `period` (`span`). `only`: jobs of these projects alone, for a device from away, so its
    pages and counts are of what it may read."""
    sql, params = "state = ?", [JobState.FINISHED.value]
    if only is not None:
        sql += f" AND project IN ({', '.join('?' * len(only))})"
        params.extend(sorted(only))
    if before is not None:
        sql += " AND finished_at < ?"
        params.append(before)
    if period[0] is not None:
        sql += " AND finished_at >= ?"
        params.append(period[0])
    if period[1] is not None:
        sql += " AND finished_at < ?"
        params.append(period[1])
    if chosen.get("run_kind"):
        sql += f" AND ({run_kinds.clause(chosen['run_kind'])})"
    for name in GROUPS:  # constant column names; the values go as parameters
        if chosen.get(name):
            sql += f" AND {name} = ?"
            params.append(chosen[name])
    if chosen.get("result"):
        clause, extra = RESULT_SQL[chosen["result"]]
        sql += f" AND {clause}"
        params.extend(extra)
    if chosen.get("q"):
        pattern = _like(chosen["q"])
        sql += " AND (" + " OR ".join(f"{name} LIKE ? ESCAPE '\\'" for name in _SEARCHED) + ")"
        params.extend([pattern] * len(_SEARCHED))
    return sql, tuple(params)
