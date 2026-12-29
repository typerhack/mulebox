"""`board`: what a dev machine away from home shows on its own dashboard page (design.md, The dashboard
from away). The page is served by the dev machine to itself; this gives it the facts, from the
code the node's own dashboard uses (dashboard/data.py), so both say the same.

`action`:
- `live` and `log`: streams, not answers (board_watch.py): the queue and the machines as they
  change, and one job's log as it is written.
- `job`: one job's page, for `job_id`, which principal.py checked is of the device's projects.
- `history`: a page of finished jobs, with the History page's filters.
Cancelling goes by the message there already is.

Every reply here is built from a list of what a device may read, not by taking things out: a new
field of the owner's dashboard is not sent until it is named here. remote_views.py filters the
reply once more, as every one to a device.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from mulebox.common.protocol import Message, MessageType
from mulebox.common.status import snapshot
from mulebox.common.view_marks import fingerprint
from mulebox.coordinator import fresh_day, history_query, permission_api, permission_asks, steer_rules, workers
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, NotFound
from mulebox.coordinator.principal import DEVICE_ROLE

if TYPE_CHECKING:
    from mulebox.dashboard.data import DashboardData

ACTIONS = ("job", "history")  # that are answered once
# Of a machine's row (dashboard/machines.py). Not `held`, which names who holds it.
MACHINE = ("name", "state", "slots", "free_slots", "capabilities", "last_seen", "held_slots",
           "quick_place", "light_place", "host", "version", "priority", "health", "disk_free",
           "disk_total", "internet", "cpu_pct", "mem_pct", "cores", "net_in_kib_s", "net_out_kib_s")
# Of a pause of a whole node: that it is, not who asked for it or why.
_NODE_PAUSE = ("kind", "target", "state", "at", "until", "jobs")
_WHOLE_NODE = frozenset({"node", "machine", "upgrade", "restart", "hold"})
_NOT_FOR_AWAY = ("files_pack",)  # how long the node keeps files; `mulebox fetch` says what is there


def _data(req: Request) -> DashboardData:
    # The dashboard's package is built on the coordinator's.
    from mulebox.dashboard.data import DashboardData

    with req.store.read() as conn:
        host = workers.host(conn)
    return DashboardData(req.store, req.staging, local_name=host, cluster_slots=req.cluster_slots)


def board(req: Request) -> Message:
    action = v.text(req.body, "action")
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    found = {"job": _job, "history": _history}[action](req, _data(req))
    return req.reply(MessageType.BOARD_OK, {"action": action, **found})


def _mine(req: Request, item: dict[str, Any]) -> bool:
    """Whether `item`'s project is one the caller may read; the owner's are all."""
    return req.caller.projects is None or item.get("project") in req.caller.projects


def live(req: Request) -> tuple[dict[str, str], dict[str, Any]]:
    """The parts of the page as they are now, `queue`, `machines` and `loads` (each node's last
    readings), and a mark of the first two that moves only when a view must redraw."""
    data, now = _data(req), req.now
    jobs = _with_cancel(req, [job for job in data.queue_jobs(now) if _mine(req, job)])
    paused = [said for item in data.pauses(now) if (said := _pause(req, item)) is not None]
    since = fresh_day.since(now)
    panel, stored = data.fleet(now)
    rows = [_machine(req, row) for row in panel["machines"]]
    machines = {"machines": rows, "total": panel["total"], "online": panel["online"],
                "free_slots": panel["free_slots"], "logo": panel["logo"], "permission_asks": _asks(req)}
    marks = {"queue": _mark([fingerprint(jobs), since, paused]), "machines": _mark(_still(machines))}
    loads = [{"worker": row["worker"], "last_seen": row["last_seen"], "load": row.get("load")}
             for row in stored]
    return marks, {"queue": {**snapshot(jobs, now, since), "pauses": paused}, "machines": machines,
                   "loads": loads}


def _asks(req: Request) -> list[dict[str, Any]]:
    """The caller's own questions to the owner that wait, by what it might do when the stream began."""
    if req.caller.role != DEVICE_ROLE or not req.caller.key:
        return []
    with req.store.read() as conn:
        return permission_asks.waiting(conn, [permission_api.may_of(req.caller)], req.now)


def _with_cancel(req: Request, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each with `may_cancel`, whether the caller sent it: the page offers no other cancel, and
    api.cancel decides again when one comes."""
    with req.store.read() as conn:
        return [{**job, "may_cancel": job["state"] != "finished"
                 and steer_rules.may_cancel(conn, req.caller, job)} for job in jobs]


def _machine(req: Request, row: dict[str, Any]) -> dict[str, Any]:
    return {**{name: row.get(name) for name in MACHINE}, "held": None, "settings_pending": False,
            "jobs": [job for job in row["jobs"] if _mine(req, job)]}


def _pause(req: Request, item: dict[str, Any]) -> dict[str, Any] | None:
    """A pause as the caller may read it: one of its projects or their jobs whole, one of a node
    without its person, any other none. A project's pause names it in `target`."""
    if item["kind"] == "project":
        return item if _mine(req, {"project": item["target"]}) else None
    if item["kind"] == "job":
        return item if _mine(req, item) else None
    if item["kind"] not in _WHOLE_NODE:
        return None
    return {**{name: item[name] for name in _NODE_PAUSE if name in item},
            "by": {}, "why": None, "who": None}


def _still(machines: dict[str, Any]) -> dict[str, Any]:
    """The panel without what moves by itself every second, to the whole percent and GB."""
    def row(item: dict[str, Any]) -> dict[str, Any]:
        whole = {name: round(item[name]) if isinstance(item.get(name), (int, float)) else None
                 for name in ("cpu_pct", "mem_pct")}
        free = item.get("disk_free")
        return {**item, **whole, "last_seen": None, "net_in_kib_s": None, "net_out_kib_s": None,
                "disk_free": None if free is None else free // 1_000_000_000}
    return {**machines, "machines": [row(item) for item in machines["machines"]]}


def _mark(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _job(req: Request, data: DashboardData) -> dict[str, Any]:
    job = data.job(v.job_id(req.body), req.now)
    if job is None or not _mine(req, job):
        raise NotFound("no such job")
    [job] = _with_cancel(req, [job])
    return {"job": {name: value for name, value in job.items() if name not in _NOT_FOR_AWAY}}


def _history(req: Request, data: DashboardData) -> dict[str, Any]:
    chosen = history_query.filters({name: str(req.body[name]) for name in history_query.NAMES
                                    if req.body.get(name) not in (None, "")})
    period = history_query.span(v.number(req.body, "from", None), v.number(req.body, "to", None))
    return {"history": data.history(int(v.number(req.body, "limit", 50)),
                                    v.number(req.body, "before", None), chosen, period,
                                    req.caller.projects)}
