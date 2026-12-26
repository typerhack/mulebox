"""Data projects keep fresh on the nodes, on the coordinator's side (M16.23; the report:
common/fresh_data.py). The nodes fetch by themselves; here is what the owner sees and may do:

- each node's last report, on its row (`workers.fresh_data`, schema 57);
- the switch (`data_off`): a project's name fetched by no node until it is switched on again. Every reply
  to a worker carries the whole list (`data_off`), so a node that was away has it at once. Retiring
  the project takes its switches away with its data (retired.take);
- fetch now (`workers.data_asked`), handed to one node once, dropped if it is not taken in 2 minutes.

The `data` request: `action` (`fetch`, `off`, `on`), `project`, `name`, and for `fetch` the `node`.
A change of the switch is kept in the settings history (setting_changes, `how` "data").
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import fresh_data
from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import setting_changes, workers
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict, NotFound

ASK_S = 120.0
ACTIONS = ("fetch", "off", "on")


def save(conn: sqlite3.Connection, worker: str | None, body: dict[str, Any], says: bool = True) -> None:
    """A worker's own claim or heartbeat; not `says` for a runner's, which never carries it."""
    if worker is not None and says:
        report = fresh_data.checked(body.get("fresh_data"))
        conn.execute("UPDATE workers SET fresh_data = ? WHERE worker = ?",
                     (None if report is None else json.dumps(report), worker))


def switched_off(conn: sqlite3.Connection) -> list[list[str]]:
    return [list(row) for row in conn.execute("SELECT project, name FROM data_off ORDER BY project, name")]


def reply_fields(conn: sqlite3.Connection, worker: str | None, now: float) -> dict[str, Any]:
    """`data_off`, always, and `data_fetch` once after Fetch now."""
    row = conn.execute("SELECT data_asked FROM workers WHERE worker = ?", (worker,)).fetchone()
    asked = json.loads(row[0]) if row is not None and row[0] else []
    if asked:
        conn.execute("UPDATE workers SET data_asked = NULL WHERE worker = ?", (worker,))
    fresh = [one[:2] for one in asked if now - one[2] <= ASK_S]
    return {"data_off": switched_off(conn), **({"data_fetch": fresh} if fresh else {})}


def of(row: dict[str, Any]) -> list[dict[str, Any]] | None:
    """A worker row's last report, as it was; the page says how old it is when the node is away."""
    try:
        return fresh_data.checked(json.loads(row["fresh_data"])) if row.get("fresh_data") else None
    except ValueError:
        return None


def _fetch(conn: sqlite3.Connection, node: str, project: str, name: str, now: float) -> None:
    row = next((w for w in workers.listing(conn) if w["worker"] == node), None)
    if row is None or not any((one["project"], one["name"]) == (project, name) for one in of(row) or ()):
        raise NotFound(f"{node} keeps no {name!r} of {project}")
    if not workers.is_online(row, now):
        raise Conflict(f"{node} is offline; it fetches by itself once it is back")
    asked = [one for one in json.loads(row.get("data_asked") or "[]") if one[:2] != [project, name]]
    conn.execute("UPDATE workers SET data_asked = ? WHERE worker = ?",
                 (json.dumps([*asked, [project, name, now]]), node))


def handle(req: Request) -> Message:
    action, project, name = (v.text(req.body, key) for key in ("action", "project", "name"))
    if action not in ACTIONS:
        raise BadRequest(f"field 'action' must be one of {', '.join(ACTIONS)}")
    if not (fresh_data.valid_name(project) and fresh_data.valid_name(name)):
        raise BadRequest("fields 'project' and 'name' must be names")
    with req.store.write() as conn:
        if action == "fetch":
            _fetch(conn, v.text(req.body, "node"), project, name, req.now)
        else:
            was = [project, name] not in switched_off(conn)
            if was != (action == "on"):
                if action == "off":
                    conn.execute("INSERT INTO data_off VALUES (?, ?, ?)", (project, name, req.now))
                else:
                    conn.execute("DELETE FROM data_off WHERE project = ? AND name = ?", (project, name))
                setting_changes.record(conn, node=None, setting=f"{project}/{name}", old=was, new=not was,
                                       how="data", at=req.now, by=v.text(req.body, "by", None))
        off = switched_off(conn)
    return req.reply(MessageType.DATA_OK, {"off": off})
