"""The owner's rules for the order of the line (docs/design.md, Order of the line).

    projects        project -> level, -3..3 (`mulebox project priority`); 0 removes it
    branches        branch name or pattern (`release/*`) -> level; 0 removes it
    github          level of every GitHub run's slot, against agent jobs
    workflows       GitHub workflow name (as its runner's hook sends it) -> level; 0 removes it
    aging_min       every so many minutes in line add one level, so nothing waits for ever
    shortest_first  among equals, the job that usually takes least goes first
    fair_turns      among equals, projects take turns, counting what each already runs
    mode            arrival (default), quick or custom: which switches are in force (M16.11)
    quick_lane      custom's switch for the quick lane (quick_lane.py); quick mode has it on
    quick_limit_s   a quick job's longest recent run is under this, 60 s by default
    quick_place     with the lane, one extra place per node for one quick job (on by default)

Kept in the coordinator's `meta` table as one JSON value, like the project pauses and holds,
so `queue.claim` reads them in the transaction that starts a job. Never in `.mulebox.yml`: a
project must not be able to raise itself. Set from the CLI (`mulebox queue rules`) and the
dashboard, which both send `queue_rules`. With every rule at its default (and aging alone,
which keeps the order of arrival) the line is exactly what it was before them.

The mode and the lane's settings are stored apart (`MODE_KEY`), so an older coordinator, put back
by an upgrade's trial, reads the rules it knows as it did; their record carries a stamp of the
rules it was written beside, so a change or reset made by that older coordinator is noticed and
the mode is not brought back. A store with no mode, or a stale one, reads as `custom` when a
switch is on, else `arrival` (design.md, Order modes and the quick lane).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from mulebox.common.config_reader import NAME_RE
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import code_check, retired, steer_log
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import STEER_FEATURE as FEATURE
from mulebox.coordinator.principal import code_asker, dev_key, origin

KEY = "line_rules"
MODE_KEY = "line_mode"
MODES = ("arrival", "quick", "custom")
SWITCHES = ("shortest_first", "fair_turns", "quick_lane")
DEFAULT_QUICK_S, MIN_QUICK_S, MAX_QUICK_S = 60, 10, 600
LEVEL_MIN, LEVEL_MAX = -3, 3
LEVEL_WORDS = {"low": -1, "normal": 0, "high": 1}
DEFAULT_AGING_MIN = 30
MAX_AGING_MIN = 24 * 60
MAX_ENTRIES = 50
MAX_PATTERN = 100
BASE_FIELDS = ("projects", "branches", "github", "workflows", "aging_min", "shortest_first",
               "fair_turns")
MODE_FIELDS = ("mode", "quick_lane", "quick_limit_s", "quick_place")
FIELDS = BASE_FIELDS + MODE_FIELDS


@dataclass(frozen=True)
class Rules:
    projects: dict[str, int] = field(default_factory=dict)
    branches: dict[str, int] = field(default_factory=dict)
    github: int = 0
    workflows: dict[str, int] = field(default_factory=dict)
    aging_min: int = DEFAULT_AGING_MIN
    shortest_first: bool = False
    fair_turns: bool = False
    mode: str = "arrival"
    quick_lane: bool = False
    quick_limit_s: int = DEFAULT_QUICK_S
    quick_place: bool = True

    def effective(self) -> "Rules":
        """The rules in force under the mode: arrival turns every switch off, quick has the
        lane alone on, custom keeps them as set. Levels and aging hold in every mode."""
        if self.mode == "custom":
            return self
        return replace(self, shortest_first=False, fair_turns=False,
                       quick_lane=self.mode == "quick")

    def ordering(self) -> bool:
        """Whether any rule in force can change the order of arrival. Aging alone cannot: an
        older job has waited at least as long as a younger one."""
        on = self.effective()
        return bool(on.projects or on.branches or on.github or on.workflows
                    or on.shortest_first or on.fair_turns or on.quick_lane)

    def place(self) -> bool:
        """Whether the quick place is open on every node (quick_place.py)."""
        on = self.effective()
        return on.quick_lane and on.quick_place

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def level(value: Any, name: str = "level") -> int:
    """A level from a word (low, normal, high) or a whole number in LEVEL_MIN..LEVEL_MAX."""
    if isinstance(value, str) and value in LEVEL_WORDS:
        return LEVEL_WORDS[value]
    if isinstance(value, str):
        try:
            value = int(value)
        except ValueError:
            pass
    if isinstance(value, bool) or not isinstance(value, int) or not LEVEL_MIN <= value <= LEVEL_MAX:
        raise BadRequest(f"{name} must be low, normal, high or a whole number from {LEVEL_MIN} "
                         f"to {LEVEL_MAX}, got {value!r}")
    return value


def _branch_ok(pattern: Any) -> bool:
    return (isinstance(pattern, str) and 0 < len(pattern) <= MAX_PATTERN and pattern.isprintable()
            and not any(ch.isspace() for ch in pattern))


def _workflow_ok(name: Any) -> bool:
    """A workflow's `name:`, which may hold spaces, as GitHub gives it in GITHUB_WORKFLOW."""
    return (isinstance(name, str) and 0 < len(name) <= MAX_PATTERN and name.isprintable()
            and name == name.strip())


def _levels(current: dict[str, int], change: Any, what: str, ok: Any) -> dict[str, int]:
    if not isinstance(change, dict):
        raise BadRequest(f"field '{what}' must map names to levels")
    merged = dict(current)
    for name, value in change.items():
        if not ok(name):
            raise BadRequest(f"'{name}' is not a valid name in '{what}'")
        wanted = level(value, f"the level of {name}")
        if wanted:
            merged[name] = wanted
        else:
            merged.pop(name, None)  # normal: nothing to keep
    if len(merged) > MAX_ENTRIES:
        raise BadRequest(f"at most {MAX_ENTRIES} entries in '{what}'")
    return merged


def merge(rules: Rules, change: Any) -> Rules:
    """`rules` with `change` applied: maps merge entry by entry, the rest replace."""
    if not isinstance(change, dict) or not change.keys() <= set(FIELDS):
        raise BadRequest(f"field 'rules' must be an object with some of {', '.join(FIELDS)}")
    out = rules
    if "projects" in change:
        out = replace(out, projects=_levels(
            out.projects, change["projects"], "projects",
            lambda n: isinstance(n, str) and NAME_RE.fullmatch(n) is not None))
    if "branches" in change:
        out = replace(out, branches=_levels(out.branches, change["branches"], "branches", _branch_ok))
    if "workflows" in change:
        out = replace(out, workflows=_levels(out.workflows, change["workflows"], "workflows",
                                             _workflow_ok))
    if "github" in change:
        out = replace(out, github=level(change["github"], "github"))
    if "aging_min" in change:
        out = replace(out, aging_min=v.integer(change, "aging_min", low=0, high=MAX_AGING_MIN))
    for name in (*SWITCHES, "quick_place"):
        if name in change:
            if not isinstance(change[name], bool):
                raise BadRequest(f"field '{name}' must be true or false")
            out = replace(out, **{name: change[name]})
    if "quick_limit_s" in change:
        out = replace(out, quick_limit_s=v.integer(change, "quick_limit_s", low=MIN_QUICK_S,
                                                   high=MAX_QUICK_S))
    return _mode(out, rules, change)


def _mode(out: Rules, before: Rules, change: dict[str, Any]) -> Rules:
    """The mode a change asks for; a switch turned on with none named means custom, as an
    older client or the Order window means it to work (the lane kept on, from quick)."""
    if "mode" in change:
        if change["mode"] not in MODES:
            raise BadRequest(f"field 'mode' must be one of {', '.join(MODES)}")
        return replace(out, mode=change["mode"])
    turned_on = [name for name in SWITCHES if change.get(name) is True]
    if before.mode == "custom" or not turned_on:
        return out
    if before.mode == "quick" and turned_on == ["quick_lane"]:
        return out  # on already
    return replace(out, mode="custom", quick_lane=out.quick_lane or before.mode == "quick")


def _raw(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else row["value"]


def _fields(text: str | None, fields: tuple[str, ...]) -> dict[str, Any] | None:
    if text is None:
        return None
    found = json.loads(text)
    if not isinstance(found, dict):
        raise ValueError("not an object")
    return {name: value for name, value in found.items() if name in fields}


def stamp(rules_text: str | None) -> str:
    """What the mode's record says it was written with: the stored rules, exactly, as only this
    coordinator writes them (fields in name order). An older coordinator (put back by an upgrade's
    trial) that resets the rules, or writes them at all, even back as they were, leaves the
    mode's record behind; its stamp then no longer matches, and the mode is not read."""
    return hashlib.sha256((rules_text or "").encode()).hexdigest()[:16]


def read(conn: sqlite3.Connection) -> Rules:
    """The stored rules; the defaults when none were set or the value is unreadable. With no
    mode stored, or one written beside other rules than these, the rules read as an older
    coordinator wrote them: a switch on means custom."""
    rules_text = _raw(conn, KEY)
    try:
        base = merge(Rules(), _fields(rules_text, BASE_FIELDS) or {})
    except (ValueError, BadRequest):
        return Rules()
    try:
        mode_text = _raw(conn, MODE_KEY)
        written = json.loads(mode_text) if mode_text is not None else None
        if not isinstance(written, dict) or written.get("rules_stamp") != stamp(rules_text):
            return base
        return merge(base, {"mode": base.mode, **(_fields(mode_text, MODE_FIELDS) or {})})
    except (ValueError, BadRequest):
        return base


def write(conn: sqlite3.Connection, rules: Rules) -> None:
    if rules == Rules():
        conn.execute("DELETE FROM meta WHERE key IN (?, ?)", (KEY, MODE_KEY))
        return
    whole = rules.as_dict()
    # The fields in name order: an older coordinator writes them in field order, so any write
    # of its own, even of the same rules, gives another text and leaves the mode's stamp stale.
    # Only the fields: the order of the branch patterns inside is kept, as a tie between two
    # patterns of one length goes to the one set first (line._branch).
    rules_text = json.dumps({name: whole[name] for name in sorted(BASE_FIELDS)})
    mode = {name: whole[name] for name in MODE_FIELDS}
    for key, text in ((KEY, rules_text),
                      (MODE_KEY, json.dumps({**mode, "rules_stamp": stamp(rules_text)}))):
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, text))


ACTIVE_S = 7 * 24 * 3600


def project_activity(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """Every project that has sent a job or a GitHub run, by name, with when its latest one
    started (or was sent, for one that has not started) and how many it had in the last seven
    days. One pass over the history, in place of the pass that only listed the names: 7 ms on
    20000 jobs of 25 projects, where the names alone took 5."""
    rows = conn.execute(
        "SELECT project, MAX(COALESCE(started_at, created_at)) AS last_run, "
        "SUM(COALESCE(started_at, created_at) > ?) AS runs_7d "
        "FROM jobs WHERE kind IN ('job', 'runner') GROUP BY project ORDER BY project",
        (now - ACTIVE_S,))
    return [{"name": row["project"], "last_run": row["last_run"], "runs_7d": row["runs_7d"]}
            for row in rows]


def body(conn: sqlite3.Connection, now: float) -> dict[str, Any]:
    """The `queue_rules_ok` body, and the dashboard's `GET /api/queue/rules`. `projects` stays
    the plain list of names it was; `project_activity` says the same projects with their use."""
    gone = retired.names(conn)  # hidden in the Order window, their levels kept (M33.4)
    activity = [entry for entry in project_activity(conn, now) if entry["name"] not in gone]
    rules = read(conn)
    return {"rules": rules.as_dict(), "defaults": Rules().as_dict(),
            "in_force": rules.effective().as_dict(), "modes": list(MODES),
            "quick_limit": {"min": MIN_QUICK_S, "max": MAX_QUICK_S},
            "levels": {"min": LEVEL_MIN, "max": LEVEL_MAX, "words": LEVEL_WORDS},
            "projects": [entry["name"] for entry in activity],
            "project_activity": activity, "retired": sorted(gone), "now": now}


def control(req: Request) -> Message:
    """`queue_rules`: action `get`, `set` (with `rules`, a partial change) or `reset`. A change
    is the owner's: from a dev machine's key it needs the user's 2FA code (`code`), checked once
    the change itself is found valid (design.md, Who may boost)."""
    action = v.text(req.body, "action", "get")
    if action not in ("get", "set", "reset"):
        raise BadRequest("field 'action' must be one of get, set, reset")
    if action != "get" and dev_key(req.caller):
        with req.store.read() as conn:
            if action == "set":
                merge(read(conn), req.body.get("rules"))  # a change not valid takes no code
        code = str(req.body.get("code") or "").strip()
        what = "resetting the order rules" if action == "reset" else \
            f"changing the order rules ({json.dumps(req.body.get('rules'), sort_keys=True)})"
        if not code:
            raise BadRequest(f"{what} is the user's; from a dev machine's key it needs their "
                             "2FA code", error_code="order.code_needed")
        code_check.confirm(code, what[:200], str(req.caller),
                           asker=code_asker(req.caller))
    with req.store.write() as conn:
        before = read(conn)
        if action == "set":
            write(conn, merge(before, req.body.get("rules")))
        elif action == "reset":
            write(conn, Rules())
        if action != "get" and read(conn) != before:  # kept, with where it came from
            steer_log.record(conn, steer_log.ORDER_RULES, action, origin(req.caller), req.now,
                             req.body.get("rules") if action == "set" else None)
        reply = {**body(conn, req.now), "history": steer_log.of(conn, steer_log.ORDER_RULES)}
    return req.reply(MessageType.QUEUE_RULES_OK, {**reply, "features": [FEATURE]})
