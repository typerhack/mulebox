"""What a desktop's bar shows of the queue, in one reply (M31.2; design.md, mulebox in the desktop's
bar): `queue` with `bar: true`, and each line of the `queue_watch` stream (queue_watch.py).

The reply's `jobs` are every unfinished job and the last finished ones of the asking dev machine.
Each says `mine`, whether that dev machine sent it, and a running one `usual_s`, `count`, its tests
done of how many where they are counted (progress.py), and `may_cancel`, whether the asking machine
may cancel it (steer_rules.py). A waiting one says `ahead`, how its download goes (ahead.py). For a dev
machine's key `mine` comes from the key (job_marks.py): the job's sender is the caller's key, or
another key with the caller's name on its line (the same dev machine at home and away, whose two keys
differ). Over the owner's own login no key says which machine asks, so the request's `client` is
compared with the job's.

`bar` holds the rest: `workers` with the slots `busy`, the `asks` that wait for the owner, the paused
`projects_paused`, `now`, the node's `version`, for a device from away its `projects`, and with `away: true` in the
request `away_open` and `away_until`, and `logo`, the letter of the one picked for this mulebox or null, and `show_count`,
whether the icon has the number of running jobs beside it. A device from away reads all of it through remote_views.py, so what is of other
projects is taken out, and `busy` with it, as it counts their jobs.

Beside `bar`, `off` is the mark of this machine while `mulebox off` is at work or done here (off.py), and a
worker that turned itself off says `off: true`. A device from away hears who and why of neither.
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

from mulebox.common.log import get_logger
from mulebox.common.protocol import JobState
from mulebox.coordinator import (ahead, gateway_admin, gateway_locks, job_marks, line, logo, off, password_ask, pause_notes,
                                 progress, project_pause, queue, setting_asks, shown, start_estimate,
                                 steer_rules, usual, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator.principal import DEVICE_ROLE, Principal, dev_key, identity
from mulebox.coordinator.views import job_dict
from mulebox.version import get_version

_log = get_logger(__name__)
FEATURE = "queue-watch"
MAX_MINE = 20
_UNFINISHED = ("state IN (" + ", ".join(f"'{s.value}'" for s in JobState if s != JobState.FINISHED)
               + ")")  # so named, an index finds the few among all the jobs that ever ran


def is_mine(caller: Principal, client: str | None, job: dict[str, Any], sender: str | None) -> bool:
    """Whether the dev machine asking sent `job`."""
    if job["kind"] != queue.JOB_KIND:
        return False  # a GitHub run, an upgrade or a hold is no dev machine's result
    if dev_key(caller):
        return bool(sender) and (sender == identity(caller) or job["client"] == caller.name)
    return bool(client) and job["client"] == client


def _senders(conn: sqlite3.Connection, ids: list[str]) -> dict[str, str | None]:
    return {job_id: job_marks.sender(conn, job_id) for job_id in ids}


def _my_finished(conn: sqlite3.Connection, caller: Principal,
                 client: str | None) -> list[dict[str, Any]]:
    where, args = ["client = ?"], [caller.name if dev_key(caller) else client or ""]
    if mark := identity(caller):
        where.append("job_id IN (SELECT job_id FROM job_marks WHERE sender = ?)")
        args.append(mark)
    rows = st.select_jobs(conn, f"state = ? AND kind = ? AND ({' OR '.join(where)})",
                          (JobState.FINISHED.value, queue.JOB_KIND, *args),
                          "finished_at DESC, seq DESC", limit=MAX_MINE)
    senders = _senders(conn, [job["job_id"] for job in rows])
    return [job for job in rows if is_mine(caller, client, job, senders[job["job_id"]])]


def _workers(conn: sqlite3.Connection, now: float, caller: Principal) -> list[dict[str, Any]]:
    out = []
    for row in workers.listing(conn):
        said = {"worker": row["worker"], "online": workers.is_online(row, now),
                "slots": row["slots"], "draining": bool(row.get("draining")),
                **({"drain_note": row.get("drain_note")}
                   if row.get("draining") and caller.role != DEVICE_ROLE else {}),
                **({"off": True} if row.get("draining") and (row.get("drain_note") or {}).get("off") is True
                   else {})}
        if caller.role != DEVICE_ROLE:
            held = queue.active_on(conn, row["worker"])
            said["busy"] = min(held, row["slots"]) if row["slots"] else held
        out.append(said)
    return out


def _asks(conn: sqlite3.Connection, now: float, caller: Principal) -> list[dict[str, Any]]:
    out = [{"id": ask["id"], "node": ask["node"], "value": ask["value"], "project": ask["project"],
            "at": ask["asked_at"], "what": "space"} for ask in setting_asks.waiting(conn)]
    if caller.role != DEVICE_ROLE and (found := password_ask.waiting(conn, now)):
        out.append({"id": "password", "at": found["asked_at"], "what": "password"})
    return out


def away_until(caller: Principal) -> dict[str, Any]:
    """`{"away_open": <bool>, "away_until": <time>, or None when shut or with no end}` as the gateway says, for a device from away of the relays it uses; nothing when it cannot say. It runs a
    program, so it is asked for now and then only."""
    try:
        if not gateway_admin.installed(os.environ):
            return {"away_open": False, "away_until": None}
        _, reply = gateway_admin.answer(json.dumps({"command": "away_status"}), None, os.environ,
                                        by="the desktop's bar")
    except Exception:  # noqa: BLE001 - the bar never fails for it
        _log.exception("reading the gateway's away mode for a bar")
        return {}
    if not reply.get("ok"):
        return {}
    device = caller.name if caller.role == DEVICE_ROLE else None
    opened, until = gateway_locks.open_until(reply, device)
    return {"away_open": opened, "away_until": until}


def _off(caller: Principal) -> dict[str, Any]:
    said = off.field()
    if said and caller.role == DEVICE_ROLE:
        said["off"] = {key: said["off"][key] for key in ("state", "since", "node")}
    return said


def body(conn: sqlite3.Connection, now: float, *, caller: Principal, client: str | None,
         cluster_slots: int, dashboard: dict[str, Any] | None,
         away: dict[str, Any] | None = None) -> dict[str, Any]:
    """The `queue_ok` body."""
    order = line.read(conn, now)
    guesses = start_estimate.for_line(conn, order, now, cluster_slots)
    listed = queue.listing(conn, 0, order)
    active = [job for job, _ in listed if job["state"] in st.ACTIVE_STATES]
    lengths = usual.lengths(conn, active)
    senders = _senders(conn, [job["job_id"] for job, _ in listed])
    fetching = ahead.brief(conn, [job for job, _ in listed])
    rows = [{**job_dict(job, place), **start_estimate.field_of(guesses, job),
             **({"usual_s": lengths[job["job_id"]], "count": progress.counted(conn, job),
                 "may_cancel": steer_rules.may_cancel(conn, caller, job)}
                if job["job_id"] in lengths else {}),
             **({"ahead": fetching[job["job_id"]]} if job["job_id"] in fetching else {}),
             "mine": is_mine(caller, client, job, senders[job["job_id"]])} for job, place in listed]
    rows += [{**job_dict(job), "mine": True} for job in _my_finished(conn, caller, client)]
    paused = project_pause.paused(conn, now)
    notes = {} if caller.role == DEVICE_ROLE else pause_notes.every(conn, "project")
    said = {"now": now, "version": get_version(), "workers": _workers(conn, now, caller),
            "asks": _asks(conn, now, caller), "logo": logo.letter(conn),
            "show_count": shown.count(conn),
            "projects_paused": [{"project": name, "until": paused[name], "note": notes.get(name)}
                                for name in sorted(paused)], **(away or {})}
    if caller.role == DEVICE_ROLE:
        said["projects"] = sorted(caller.projects or ())
    return {"jobs": rows, "bar": said, "features": [FEATURE], "dashboard": dashboard,
            **_off(caller)}


def changes(conn: sqlite3.Connection, now: float) -> tuple:
    """What a new `body` is worth making for, in a few small reads: which jobs are unfinished and
    where they stand, the last one that ended (it may have come and gone between two looks), the nodes, the pauses and the asks."""
    jobs = conn.execute("SELECT job_id, state, worker, paused, started_at FROM jobs WHERE "
                        f"{_UNFINISHED} ORDER BY seq").fetchall()
    ended = conn.execute("SELECT job_id FROM jobs WHERE state = ? ORDER BY finished_at DESC, seq DESC "
                         "LIMIT 1", (JobState.FINISHED.value,)).fetchone()
    nodes = conn.execute("SELECT worker, slots, draining, last_seen FROM workers "
                         "ORDER BY worker").fetchall()
    waiting = st.select_jobs(conn, "state = 'queued'", (), "seq") if any(
        row["state"] == "queued" for row in jobs) else []
    fetching = tuple(sorted((job_id, one["state"], (one["percent"] or 0) // 10)
                            for job_id, one in ahead.brief(conn, waiting).items()))
    return (tuple(tuple(row) for row in jobs), fetching, ended and ended["job_id"],
            tuple((n["worker"], n["slots"], n["draining"], workers.is_online(dict(n), now))
                  for n in nodes),
            tuple(sorted(project_pause.paused(conn, now))),
            tuple(ask["id"] for ask in setting_asks.waiting(conn)),
            password_ask.waiting(conn, now) is not None, logo.letter(conn), shown.count(conn))
