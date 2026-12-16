"""Projects that retire by themselves (design.md, Retired projects, By itself; M33.4).

Off by default. The owner sets the days (15, 30 or 60) in the dashboard's settings window, kept
in `meta` as `retire_auto` with who set it. A project's clock runs from its last finished job
on any node, or from the owner's "Keep it", whichever is later (`retire_keep:<project>`).

- A project is listed in `upcoming` from `WARN_DAYS` before it is due, every one of them, and
  the dashboard's notices show it with "Keep it". The first time it is listed,
  `retire_warned:<project>` is kept, and it retires no sooner than `WARN_DAYS` after that:
  turning the rule on never retires a long idle project with no warning. A warning holds only
  for the idle spell and the period it was given under: a new finished job or a "Keep it"
  (another `since`), or any change of the period (turning it off too), clears it, and a fresh
  three-day warning is needed; only one given since the period was last set counts (`on_since`).
- Never: a project with a job not finished or anything else holding it (retire_checks.py), a
  kept (pinned) project, or one whose kept files would go unless `include_kept` is set.
- `run`, from the coordinator's hourly tidy (daemon.py), checks all of it again inside the
  retirement's own write (the rule still on, no "Keep it" since the warning, the kept files
  allowed) and retires with origin `auto` (retire_act.py).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.log import get_logger
from mulebox.coordinator import retire_act, retire_checks, retired, storage
from mulebox.coordinator.errors import BadRequest, Conflict, CoordinatorError
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store

_log = get_logger(__name__)
DAYS = (0, 15, 30, 60)  # 0: off
WARN_DAYS = 3
DAY_S = 86400.0
AUTO = "auto"  # the origin of a retirement mulebox made by itself
_SETTING, _KEEP, _WARNED = "retire_auto", "retire_keep:", "retire_warned:"


def settings(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_SETTING,)).fetchone()
    try:
        said = json.loads(row[0]) if row else {}
    except ValueError:
        said = {}
    days = said.get("days") if said.get("days") in DAYS else 0
    return {"days": days, "include_kept": said.get("include_kept") is True,
            "warn_days": WARN_DAYS, "by": said.get("by"), "at": said.get("at"),
            "on_since": said.get("on_since", said.get("at")) if days else None}


def change(conn: sqlite3.Connection, days: Any, include_kept: Any, by: Any, origin: str,
           now: float) -> None:
    if days not in DAYS or isinstance(days, bool):
        raise BadRequest(f"days must be one of {', '.join(map(str, DAYS))} (0 is off)")
    was = settings(conn)
    if days != was["days"]:  # off, or another period: every warning goes with it
        conn.execute("DELETE FROM meta WHERE key LIKE ?", (f"{_WARNED}%",))
    value = {"days": days, "include_kept": include_kept is True, "origin": origin, "at": now,
             "on_since": (was["on_since"] if was["days"] == days else now) if days else None,
             **({"by": by} if isinstance(by, dict) and by else {})}
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_SETTING, json.dumps(value, sort_keys=True)))


def _mark(conn: sqlite3.Connection, prefix: str) -> dict[str, Any]:
    """Keep marks as times; warnings as `{at, days, since}` (one of before: none)."""
    found: dict[str, Any] = {}
    for key, value in conn.execute("SELECT key, value FROM meta WHERE key LIKE ?",
                                   (f"{prefix}%",)):
        try:
            said = json.loads(value)
        except ValueError:
            continue
        if prefix == _KEEP and isinstance(said, (int, float)):
            found[key[len(prefix):]] = float(said)
        elif prefix == _WARNED and isinstance(said, dict):
            found[key[len(prefix):]] = said
    return found


def _warn(conn: sqlite3.Connection, project: str, now: float, days: int, since: float) -> None:
    """A warning holds for this idle spell (`since`) and this period only."""
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_WARNED + project, json.dumps({"at": now, "days": days, "since": since})))


def keep(conn: sqlite3.Connection, project: str, now: float) -> None:
    """"Keep it": the project's clock starts again from now, and its warning goes."""
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                 (_KEEP + project, str(now)))
    conn.execute("DELETE FROM meta WHERE key = ?", (_WARNED + project,))


_LAST = ("SELECT project, MAX(finished_at) AS last, SUM(state != 'finished') AS open FROM jobs "
         "WHERE kind IN ('job', 'runner') {where} GROUP BY project")


def _entry(conn: sqlite3.Connection, staging: Staging, row: Any, setting: dict[str, Any],
           now: float, marks: tuple[dict[str, float], dict[str, float]]) -> dict[str, Any] | None:
    """One project as a candidate, or None: idle long enough to be listed, and allowed."""
    project, (keeps, warned) = row["project"], marks
    if row["open"] or row["last"] is None:
        return None
    since = max(float(row["last"]), keeps.get(project, 0.0))
    due = since + setting["days"] * DAY_S
    if due - now > WARN_DAYS * DAY_S:
        return None
    packs = len(retire_checks.kept_files(conn, staging, project))
    if packs and not setting["include_kept"]:
        return None
    said = warned.get(project) or {}
    first = said.get("at") if (said.get("days") == setting["days"] and said.get("since") == since
                               and float(said.get("at") or 0) >= float(setting["on_since"] or 0)
                               ) else None  # given in another spell or period: none
    return {"project": project, "last_job_at": float(row["last"]), "since": since,
            "due_at": max(due, (first or now) + WARN_DAYS * DAY_S),
            "kept_files": packs, "warned": True, "warned_at": first}


def candidates(conn: sqlite3.Connection, staging: Staging, now: float,
               setting: dict[str, Any]) -> list[dict[str, Any]]:
    """Projects that would retire by themselves, the soonest first, each with `due_at` and
    `warned` (listed from WARN_DAYS before)."""
    if not setting["days"]:
        return []
    gone, kept_marks = retired.names(conn), {k["project"] for k in storage.keeps(conn)}
    marks = (_mark(conn, _KEEP), _mark(conn, _WARNED))
    found = [entry for row in conn.execute(_LAST.format(where=""))
             if row["project"] not in gone and row["project"] not in kept_marks
             and (entry := _entry(conn, staging, row, setting, now, marks)) is not None]
    return sorted(found, key=lambda c: (c["due_at"], c["project"]))


def upcoming(conn: sqlite3.Connection, staging: Staging, now: float) -> dict[str, Any]:
    """The setting and every project coming due (each one warned), for the dashboard and
    `mulebox projects`."""
    setting = settings(conn)
    return {**setting, "next": [{k: v for k, v in c.items() if k not in ("warned_at", "since")}
                                for c in candidates(conn, staging, now, setting)]}


def _still_due(staging: Staging, project: str, now: float) -> Any:
    """The check made again inside the retirement's write: the rule on, the project warned
    since it was turned on and not kept since, due, its kept files allowed."""
    def check(conn: sqlite3.Connection, packs: int) -> None:
        setting = settings(conn)
        row = conn.execute(_LAST.format(where="AND project = ?"), (project,)).fetchone()
        entry = (_entry(conn, staging, row, setting, now, (_mark(conn, _KEEP),
                                                           _mark(conn, _WARNED)))
                 if setting["days"] and row is not None else None)
        if (entry is None or entry["warned_at"] is None or entry["due_at"] > now
                or (packs and not setting["include_kept"])):
            raise Conflict(f"{project} is no longer due to retire by itself")
    return check


def run(store: Store, staging: Staging, now: float) -> list[str]:
    """Warn the projects coming due, and retire those warned long enough; their names."""
    with store.write() as conn:
        setting = settings(conn)
        due = candidates(conn, staging, now, setting)
        for found in due:
            if found["warned_at"] is None:
                _warn(conn, found["project"], now, setting["days"], found["since"])
    retiring = []
    for found in due:
        if found["warned_at"] is None or found["due_at"] > now:
            continue
        try:
            retire_act.retire(store, staging, found["project"], now, origin=AUTO, by=None,
                              why=f"no job for {setting['days']} days",
                              still=_still_due(staging, found["project"], now))
        except CoordinatorError as exc:  # something holds it now: the next run looks again
            _log.info("not retired by itself: %s", exc)
            continue
        with store.write() as conn:
            conn.execute("DELETE FROM meta WHERE key IN (?, ?)",
                         (_WARNED + found["project"], _KEEP + found["project"]))
        retiring.append(found["project"])
    return retiring
