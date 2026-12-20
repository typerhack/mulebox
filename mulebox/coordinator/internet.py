"""Whether each node reaches the internet, on the coordinator's side (design.md, Whether the node
reaches the internet; M33.16; the report: common/internet.py).

The worker checks (worker/internet.py) and sends `internet` with every claim and heartbeat; the
coordinator keeps the last report on the worker's row (`workers.internet`, schema 52) for the
dashboard, `mulebox machine list`, `doctor` and a job's `status`. A report older than 90 s, or
none at all (a worker before 1.150), reads as not known, never as connected. Replies tell the
worker the first Docker mirror of the node's list (`probe_mirror`), so it checks that too, and
pass on Check now (`internet_check`), an ask of its own: `mulebox machine check`'s health round
can withhold capabilities or start a cleanup, which re-probing the internet must not.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import image_sources as sources
from mulebox.common import internet
from mulebox.common.protocol import JobState
from mulebox.coordinator import image_sources

CHECK_WAIT_S = 120.0


def save(conn: sqlite3.Connection, worker: str | None, body: dict[str, Any],
         from_worker: bool = True) -> None:
    """Keep the `internet` of a claim or heartbeat. One without it from the worker itself (a
    worker before 1.150 under the same name, or one that has not checked yet) leaves nothing, so
    an old report never outlives the worker that made it; `from_worker` false (a runner
    supervisor's heartbeat, which never carries it) changes nothing."""
    if worker is None or ("internet" not in body and not from_worker):
        return
    report = internet.checked(body.get("internet"))
    conn.execute("UPDATE workers SET internet = ? WHERE worker = ?",
                 (None if report is None else json.dumps(report, sort_keys=True), worker))


def ask(conn: sqlite3.Connection, worker: str, now: float) -> None:
    """Check now on the dashboard: the worker checks at once, and only the internet."""
    conn.execute("UPDATE workers SET internet_asked = ? WHERE worker = ?", (now, worker))


def hand_out(conn: sqlite3.Connection, worker: str | None, now: float) -> dict[str, Any]:
    """`internet_check: true` in a reply to a worker asked to check, once; an ask the node has
    not taken in 2 minutes is dropped (it went away). An older worker ignores the field."""
    row = conn.execute("SELECT internet_asked FROM workers WHERE worker = ?", (worker,)).fetchone()
    if row is None or row[0] is None:
        return {}
    conn.execute("UPDATE workers SET internet_asked = NULL WHERE worker = ?", (worker,))
    return {"internet_check": True} if now - row[0] <= CHECK_WAIT_S else {}


def of(row: dict[str, Any], now: float) -> dict[str, Any] | None:
    """A worker row's report, with `stale` true (and `state` unknown) when it is too old to say
    anything about now; None when the worker never sent one."""
    value = row.get("internet")
    try:
        report = internet.checked(json.loads(value)) if isinstance(value, str) else None
    except ValueError:
        report = None
    if report is None:
        return None
    if internet.stale(report, now):
        return {**report, "state": internet.UNKNOWN, "said": report["state"], "stale": True}
    return {**report, "stale": False}


def reply_fields(conn: sqlite3.Connection, worker: str | None, now: float) -> dict[str, Any]:
    """For a claim's or heartbeat's reply: `probe_mirror`, the node list's first mirror if any,
    and `internet_check` once after Check now."""
    first = next((s for s in image_sources.own(conn, image_sources.NODE) or ()
                  if s != sources.HUB), None)
    return {**({"probe_mirror": first} if first else {}), **hand_out(conn, worker, now)}


def status_field(conn: sqlite3.Connection, job: dict[str, Any], now: float) -> dict[str, Any]:
    """For `mulebox status`: the nodes that do not reach the internet, as sentences, when they
    bear on a job not yet ended: its own node once it has one, else every online node. Nothing
    when all do."""
    from mulebox.coordinator import workers  # workers reads this module for its rows
    if job.get("state") == JobState.FINISHED:
        return {}
    rows = [w for w in workers.listing(conn) if workers.is_online(w, now)
            and (not job.get("worker") or w["worker"] == job["worker"])]
    said = [line for w in rows if (line := internet.sentence(w["worker"], of(w, now)))]
    return {"internet": said} if said else {}
