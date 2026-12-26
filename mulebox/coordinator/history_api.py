"""Finished jobs, newest first, with the History page's filters (history_query.py): the
`history` request for `mulebox history`, and the dashboard's `/api/history` (dashboard/data.py).

Body: the filters as strings (project, job, client, worker, kind, result, q, run_kind),
`from` and `to` (a period, epoch seconds, M33.14), `before` (the last `finished_at` seen, to
page) and `limit` (1 to MAX, DEFAULT if left out).

Each row carries `run_kind` (run_kinds.py) and, on a GitHub run the node answered, `smart`
(smart_answers.py). The first page also carries `counts` and `kinds` for the period
(history_counts.py) and `choices`, every value each filter can take. Every reply to the
`history` request names the filters added since 1.136 in `features` (FEATURES), so a client
knows a newer node applied them and tells an older one apart, which leaves them out unread.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.common.status import shown_state
from mulebox.coordinator import (files, gate_mark, history_counts, history_query, retired, retired_views,
                                 run_kinds, smart_answers, stats)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.views import reservation_dict

DEFAULT = 50
MAX = 200
FEATURES = ("run_kind", "period")  # `run_kind`, and `from` and `to` (M33.14)


def page(conn: sqlite3.Connection, chosen: dict[str, str], before: float | None,
         limit: int = DEFAULT, period: history_query.Span = (None, None),
         only: frozenset[str] | None = None) -> dict[str, Any]:
    """One page of finished jobs in `period`; the first page also has the period's counts and
    every value each filter can take. `only`: of these projects alone (a device from away)."""
    where, params = history_query.where(chosen, before, period, only)
    limit = max(1, min(MAX, limit))
    jobs = st.select_jobs(conn, where, params, "finished_at DESC, seq DESC", limit=limit)
    seen = gate_mark.gates(conn)
    rows = [{**reservation_dict(job), "duration_s": job["duration_s"], **files.row_hint(job),
             **gate_mark.mark(job, seen), "run_kind": run_kinds.of(job, seen)} for job in jobs]
    rows = [{**row, "shown_state": shown_state(row)} for row in smart_answers.mark(conn, rows)]
    names = retired.names(conn)  # kept, each marked, and left out of the pickers (M33.4)
    rows = retired_views.mark(rows, names)
    more = len(rows) == limit
    return {"jobs": rows, "next_before": rows[-1]["finished_at"] if more else None,
            **({"choices": retired_views.choices(stats.choices(conn, only), names),
                **history_counts.counts(conn, chosen, period, only)} if before is None else {})}


def history(req: Request) -> Message:
    asked = {name: str(req.body[name]) for name in history_query.NAMES
             if req.body.get(name) not in (None, "")}
    chosen = history_query.filters(asked)
    limit = int(v.number(req.body, "limit", DEFAULT))
    period = history_query.span(v.number(req.body, "from", None), v.number(req.body, "to", None))
    with req.store.read() as conn:
        found = page(conn, chosen, v.number(req.body, "before", None), limit, period,
                     req.caller.projects)
    return req.reply(MessageType.HISTORY_OK, {**found, "features": list(FEATURES)})
