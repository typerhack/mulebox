"""History's counts for a period (M33.14): how many jobs finished and how each ended ("38 jobs
today: 31 passed, 4 failed, 3 other"), and how many of each kind, for the Kind filter.

Each count keeps every other filter and leaves out its own: the results are counted whatever
result is chosen, and the kinds whatever kind is chosen, so a chosen filter never hides the
other choices' numbers. `other` is what is neither passed, failed nor cancelled (a GitHub run
released by an older mulebox, with no result of its own).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from mulebox.coordinator import history_query, run_kinds


def _sums(conn: sqlite3.Connection, cases: list[tuple[str, tuple]], chosen: Mapping[str, str],
          period: history_query.Span, only: frozenset[str] | None = None) -> list[int]:
    where, params = history_query.where(chosen, None, period, only)
    columns = ", ".join(["COUNT(*)"] + [f"COALESCE(SUM(CASE WHEN {sql} THEN 1 ELSE 0 END), 0)"
                                         for sql, _ in cases])
    extra = tuple(value for _, values in cases for value in values)
    return list(conn.execute(f"SELECT {columns} FROM jobs WHERE {where}", extra + params).fetchone())


def counts(conn: sqlite3.Connection, chosen: Mapping[str, str],
           period: history_query.Span, only: frozenset[str] | None = None) -> dict[str, Any]:
    """{"counts": {total, passed, failed, cancelled, other}, "kinds": {kind: n, ...}}, of the
    projects in `only` when given."""
    results = history_query.RESULTS
    total, *ended = _sums(conn, [history_query.RESULT_SQL[name] for name in results],
                          {k: v for k, v in chosen.items() if k != "result"}, period, only)
    shown = dict(zip(results, ended))
    _, *kinds = _sums(conn, [(run_kinds.clause(kind), ()) for kind in run_kinds.KINDS],
                      {k: v for k, v in chosen.items() if k != "run_kind"}, period, only)
    return {"counts": {"total": total, **shown, "other": total - sum(ended)},
            "kinds": dict(zip(run_kinds.KINDS, kinds))}
