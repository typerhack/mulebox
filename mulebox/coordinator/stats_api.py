"""The `stats` request: job minutes for `mulebox stats` (stats.py has the measure).

Body: `from` and `to` in epoch seconds (`to` defaults to now, `from` to the first job),
optional filters named as stats.GROUPS, `by` (breakdowns, default all) and `day_starts`.
The reply also lists every value each filter can take, so a caller can offer them, and `saved`,
the time saved apart from job minutes (time_saved.py, M34.6), and `images`, what each source of
Docker images gave (image_tries.py, M33.20). A retired project is left out of
the project breakdown and the choices unless asked by name or with `retired: true`; the totals
keep its minutes (retired_views.py), and so does the time saved, whose rows leave it out too.
"""

from __future__ import annotations

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import image_tries, retired_views, stats, time_saved
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.store import Store


def ask(body: dict, now: float) -> dict:
    """The arguments of stats.summary from a request body, checked."""
    end = v.number(body, "to", None)
    start = v.number(body, "from", None)
    filters = {name: v.text(body, name, None) for name in stats.GROUPS}
    if filters["kind"] and filters["kind"] not in stats.KINDS:
        raise BadRequest(f"field 'kind' must be one of {', '.join(stats.KINDS)}")
    by = tuple(v.strings(body, "by")) if "by" in body else stats.GROUPS
    if set(by) - set(stats.GROUPS):
        raise BadRequest(f"field 'by' takes {', '.join(stats.GROUPS)}")
    days = [float(day) for day in body.get("day_starts") or []]
    if len(days) > stats.MAX_DAYS or days != sorted(days):
        raise BadRequest(f"field 'day_starts' must be ascending, at most {stats.MAX_DAYS}")
    end = now if end is None else end
    return {"start": 0.0 if start is None else start, "end": end, "now": now,
            "filters": filters, "by": by, "day_starts": days}


def answer(store: Store, body: dict, now: float) -> dict:
    """The reply body; the dashboard's `/api/stats` gives the same (dashboard/data.py)."""
    asked = ask(body, now)
    with store.read() as conn:
        found = stats.summary(conn, **asked)
        chosen = asked["filters"].get("project")
        # retired projects (M33.4), but for the one the filter names
        left_out = retired_views.gone(conn, body) - {chosen}
        found["by"] = {group: (retired_views.without(rows, left_out, "key") if group == "project"
                               else rows) for group, rows in found["by"].items()}
        saved = time_saved.summary(conn, asked["start"], asked["end"], chosen)
        for part in ("ci", "related"):  # its rows, not the totals, as for the minutes
            saved[part]["by"] = retired_views.without(saved[part]["by"], left_out)
        return {**found, "choices": retired_views.choices(stats.choices(conn), left_out),
                "saved": saved,
                "images": image_tries.summary(conn, asked["start"], asked["end"], asked["filters"])}


def summary(req: Request) -> Message:
    return req.reply(MessageType.STATS_OK, answer(req.store, req.body, req.now))
