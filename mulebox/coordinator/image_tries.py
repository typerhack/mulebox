"""What each source of Docker images gave, for `mulebox stats` and the Statistics page (M33.20;
design.md, Docker mirrors).

A job's result brings its tries (common/image_tries.py), those of its download in line included. Only
images that went down a list with a mirror in it are here: with Docker Hub alone nothing is
tried one by one, and an image of another registry has no choice of source. The rows stay as the
job rows do, as the page counts since the first.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common import image_sources, image_tries as tries
from mulebox.coordinator import image_sources as lists, stats


# A job that was stopped may have left its last source in the middle: nothing is said of its images.
_WHOLE = " AND jobs.outcome NOT IN ('cancelled', 'timed_out', 'interrupted')"


def record(conn: sqlite3.Connection, job: dict[str, Any], told: Any, now: float) -> None:
    conn.executemany(
        "INSERT INTO image_tries (job_id, image, source, outcome, seconds, bytes, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(job["job_id"], one["image"], one["source"], one["outcome"], one["seconds"], one["bytes"], now - one["ago"])
         for one in tries.clean(told)])


def _places(conn: sqlite3.Connection, project: str | None) -> list[dict[str, Any]]:
    """The sources in the order they are asked: every node's list with its places, then those
    only projects have. With one project chosen, that project's own order."""
    if project:
        return [{"source": source, "place": at, "projects": []}
                for at, source in enumerate(lists.for_project(conn, project), 1)]
    node = lists.for_project(conn, "")
    found = {source: {"source": source, "place": at, "projects": []} for at, source in enumerate(node, 1)}
    for row in conn.execute("SELECT project FROM image_sources WHERE project != ? ORDER BY project", (lists.NODE,)):
        for source in lists.own(conn, row[0]) or []:
            if source not in node:
                found.setdefault(source, {"source": source, "place": None, "projects": []})["projects"].append(row[0])
    return list(found.values())


def summary(conn: sqlite3.Connection, start: float, end: float, filters: dict[str, str]) -> dict[str, Any]:
    """`since`: the first try kept, whatever the filters. `sources`: one row each, in order, also
    those never asked; one that left the lists since comes last. `speed`: bytes a second of the images
    whose size is known; `bytes` leaves out the `unsized` ones. `unserved`: images no source served, of jobs that were not stopped."""
    where, params = stats.job_filters(filters)
    ranged = (f"FROM image_tries WHERE at >= ? AND at < ? AND EXISTS "
              f"(SELECT 1 FROM jobs WHERE jobs.job_id = image_tries.job_id AND {where}{{}})")
    given = (start, end, *params)
    counted = {row["source"]: row for row in conn.execute(
        "SELECT source, COUNT(*) AS asked, SUM(outcome = 'served') AS served, "
        "SUM(CASE WHEN outcome = 'served' THEN bytes END) AS bytes, "
        "SUM(outcome = 'served' AND bytes IS NULL) AS unsized, "
        "SUM(CASE WHEN outcome = 'served' AND bytes > 0 AND seconds > 0 THEN bytes END) AS timed_bytes, "
        "SUM(CASE WHEN outcome = 'served' AND bytes > 0 AND seconds > 0 THEN seconds END) AS timed_s, "
        "SUM(CASE WHEN outcome != 'served' THEN seconds END) AS waited, "
        + ", ".join(f"SUM(outcome = '{how}') AS {how}" for how in tries.OUTCOMES[1:])
        + f" {ranged.format('')} GROUP BY source", given)}
    places = _places(conn, filters.get("project"))
    gone = sorted(set(counted) - {one["source"] for one in places})
    rows = []
    for one in [*places, *({"source": source, "place": None, "projects": []} for source in gone)]:
        row = counted.get(one["source"])
        rows.append({
            **one, "asked": row["asked"] if row else 0, "served": row["served"] if row else 0,
            "bytes": (row["bytes"] or 0) if row else 0, "unsized": row["unsized"] if row else 0,
            "speed": round(row["timed_bytes"] / row["timed_s"]) if row and row["timed_s"] else None,
            "waited_s": round(row["waited"] or 0, 1) if row else 0,
            "passed_on": {how: row[how] if row else 0 for how in tries.OUTCOMES[1:]},
            "left": one["source"] in gone})
    unserved = conn.execute(
        "SELECT COUNT(*) FROM (SELECT 1 " + ranged.format(_WHOLE) + " GROUP BY job_id, image "
        "HAVING SUM(outcome = 'served') = 0)", given).fetchone()[0]
    since = conn.execute("SELECT MIN(at) FROM image_tries").fetchone()[0]
    return {"since": since, "hub_alone": [one["source"] for one in places] == [image_sources.HUB] and not gone,
            "sources": rows, "unserved": unserved}
