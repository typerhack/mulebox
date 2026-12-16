"""The `retire` request: `mulebox project retire|unretire`, `mulebox projects --retired` and the
dashboard's Retired views (design.md, Retired projects; M33.4).

Body: `action` and its fields.
- `list` (`ended`: past retirements too, a page at a time, `before` the `next_before` of the
  page before; `project`): the projects retired now, every retirement in force with its nodes'
  cleanup, and the rule that retires by itself with every project due next.
- `preview` (`project`): what retiring would remove and keep, what holds it, and `needs_code`
  when the caller is a dev machine's key and kept files would go.
- `retire` (`project`, `why`, `by`, `code`): an agent retires alone when everything that goes
  can be made again; kept files need the owner, who confirms on the dashboard or runs the
  command with their 2FA code (`retire.code_needed`, code_check.py).
- `back` (`project`): brings it back; free to all. Its clock for retiring by itself restarts.
- `keep` (`project`): "Keep it" for the rule that retires by itself (retire_auto.keep).
- `auto` (`days`, `include_kept`): the rule, the owner's alone (`retire.owner_only`).
- `current` (`worker`, `project`, `generation`, `order_id`): whether that node's cleanup order
  is still the one in force, the first ask marking it started; the one action a worker's key
  may send (worker/retire.py asks before each removal).
Replies carry `features: ["retire", "steer-rules"]`: the second says a key is held to the
owner's code here (client/owner_code.py).
"""

from __future__ import annotations

from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import (code_check, retire_act, retire_auto, retire_checks,
                                 retire_cleanup, retired, steer_log)
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.principal import STEER_FEATURE, code_asker, dev_key, origin

FEATURE = "retire"
AUTO_TARGET = "retire_auto"  # the steer log's target for a change of the rule
ACTIONS = ("list", "preview", "retire", "back", "keep", "auto", "current")


def listing(conn: Any, staging: Any, now: float, ended: bool = False,
            project: str | None = None, before: int | None = None) -> dict[str, Any]:
    """The `list` answer, and the dashboard's `/api/retired`: every retirement in force, past
    ones a page at a time (`next_before`, retired.page)."""
    rows, after = retired.page(conn, ended, project, before)
    return {"retired": sorted(retired.names(conn)),
            "retirements": [retire_act.describe(conn, row) for row in rows],
            "next_before": after, "totals": retired.totals(conn),
            "auto": retire_auto.upcoming(conn, staging, now)}


def _confirmed(req: Request, project: str) -> bool:
    """Whether kept files may go: always for the owner; for a dev machine's key only with the
    owner's code, spent only when kept files are there and the project may retire. The set
    that goes is decided again inside the retirement (retire_act.retire)."""
    if not dev_key(req.caller):
        return True
    code = str(req.body.get("code") or "").strip()
    with req.store.read() as conn:
        packs = len(retire_checks.kept_files(conn, req.staging, project))
        if not packs or not code:
            return False
        retire_act.may_retire(conn, project, req.now)
    what = f"retiring {project}, which removes the kept files of {packs} job(s)"
    code_check.confirm(code, what, str(req.caller), asker=code_asker(req.caller))
    return True


def handle(req: Request) -> Message:
    action = v.text(req.body, "action", "list")
    if action not in ACTIONS:
        raise BadRequest(f"action must be one of {', '.join(ACTIONS)}")
    project = v.text(req.body, "project", None)
    if action not in ("list", "auto") and not project:
        raise BadRequest("field 'project' is required")
    by = req.body.get("by") if isinstance(req.body.get("by"), dict) else None
    came = origin(req.caller)
    found: dict[str, Any]
    if action == "current":  # a worker, before each removal of its cleanup order
        with req.store.write() as conn:  # the first ask starts the order
            found = {"current": retire_cleanup.current(
                conn, v.text(req.body, "worker"), project,
                v.integer(req.body, "generation", low=1), req.now,
                v.text(req.body, "order_id", None))}
    elif action == "retire":
        found = {"retirement": retire_act.retire(req.store, req.staging, project, req.now,
                                                 why=v.text(req.body, "why", None), by=by,
                                                 origin=came,
                                                 files_confirmed=_confirmed(req, project))}
    elif action == "back":
        found = {"retirement": retire_act.bring_back(req.store, project, req.now, came)}
        with req.store.write() as conn:
            retire_auto.keep(conn, project, req.now)
    elif action == "preview":
        with req.store.read() as conn:
            retire_act.known(conn, project)
            found = retire_checks.preview(conn, req.staging, project, req.now)
            found["retired"] = retired.current(conn, project) is not None
        found["needs_code"] = dev_key(req.caller) and found["kept_files"]["jobs"] > 0
    elif action == "keep":
        with req.store.write() as conn:
            retire_auto.keep(conn, project, req.now)
            steer_log.record(conn, retire_act.TARGET + project, "keep", came, req.now)
            found = {"auto": retire_auto.upcoming(conn, req.staging, req.now)}
    elif action == "auto":
        with req.store.write() as conn:
            if "days" in req.body:
                if dev_key(req.caller):
                    raise BadRequest("retiring by itself is the owner's to set",
                                     error_code="retire.owner_only")
                retire_auto.change(conn, req.body.get("days"), req.body.get("include_kept"),
                                   by, came, req.now)
                steer_log.record(conn, AUTO_TARGET, "set", came, req.now,
                                 {"days": req.body.get("days"),
                                  "include_kept": req.body.get("include_kept") is True})
            found = {"auto": retire_auto.upcoming(conn, req.staging, req.now)}
    else:
        with req.store.read() as conn:
            found = listing(conn, req.staging, req.now, v.flag(req.body, "ended"), project,
                            v.integer(req.body, "before", None, low=1))
    return req.reply(MessageType.RETIRE_OK, {**found, "features": [FEATURE, STEER_FEATURE]})
