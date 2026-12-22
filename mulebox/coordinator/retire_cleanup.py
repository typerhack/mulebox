"""A retired project's cleanup on each node, one generation at a time (design.md, Retired
projects; M33.4).

`retire_cleanups` (schema 47, retired.py) holds one row per retirement and node:

- `pending`: not handed out yet. An offline node's row waits until the node is back; a node
  that does not announce `project-retire` (common/retire_feature.py) is never handed one and is
  shown `unsupported` (never counted as freed). A node first seen after the retirement gets no
  row: it never had the project's files from before.
- `handed`: handed out with a claim's or heartbeat's reply, as a project order (`action:
  retire`, with the generation; project_orders.py keeps it in `project_orders`, so `order_done`
  finds it). A reply can be lost, so a handed row holds nothing: it turns `running` with the
  worker's first `current` for that order, which it asks before any removal, and one not
  started within `START_S` goes out again under a new order id (the lost one's `current` is
  then refused). Shown as `pending`.
- `running`: the worker started it. While a row runs, the project's jobs do not start on that
  node (`busy`, read by queue.claim; names that differ only in case too), so a job of a project
  brought back meanwhile waits for the removal under way, however long it takes. Before each
  removal the worker asks whether its order is still `current` (worker/retire.py). Only a node
  that restarted (it runs none of the orders it held) or went offline past `OFFLINE_AFTER_S` gives
  its row back: `pending` again, or `cancelled` once the project is back.
- `done` (with `freed` bytes), `failed` (with the error; tried again after `RETRY_S` while the
  project is retired), `cancelled` (brought back before the node got it). A node that found a
  job of the project on it (`SKIPPED`) gets the order again after `AGAIN_S`.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common.ids import new_id
from mulebox.common.retire_feature import ACTION, CAPABILITY
from mulebox.coordinator.workers import OFFLINE_AFTER_S

PENDING, RUNNING, DONE, FAILED, CANCELLED = "pending", "running", "done", "failed", "cancelled"
HANDED = "handed"  # sent, not started yet: holds nothing
START_S = 60.0  # a handed order not started by then goes out again
UNSUPPORTED = "unsupported"  # shown, never stored: a pending row on a node without the feature
SKIPPED = 3  # worker/retire.py: a job of the project is on the node, try again later
AGAIN_S = 60.0  # a skipped cleanup is handed out again after this
RETRY_S = 300.0  # a failed one after this
FOLD = "lower(r.project)"  # names in another case share folders on a case-insensitive disk
# A job sent since the retirement under a name that differs only in case uses the same
# folders there: the cleanup is called off, as for the project brought back.
TWIN = ("EXISTS (SELECT 1 FROM jobs j WHERE lower(j.project) = lower(r.project) AND "
        "j.project != r.project AND j.created_at >= r.at)")


def plan(conn: sqlite3.Connection, retirement: int, now: float) -> list[str]:
    """A pending row for every node the coordinator knows; their names."""
    nodes = [row[0] for row in conn.execute("SELECT worker FROM workers ORDER BY worker")]
    for node in nodes:
        conn.execute("INSERT OR IGNORE INTO retire_cleanups (retirement, worker, state, at) "
                     "VALUES (?, ?, ?, ?)", (retirement, node, PENDING, now))
    return nodes


def _supports(conn: sqlite3.Connection, worker: str) -> bool:
    row = conn.execute("SELECT capabilities FROM workers WHERE worker = ?", (worker,)).fetchone()
    try:
        return row is not None and CAPABILITY in json.loads(row[0] or "[]")
    except ValueError:
        return False


def _again(conn: sqlite3.Connection, where: str, args: tuple, now: float) -> None:
    """Running orders that will never answer: pending again, or cancelled once it is back."""
    for row in conn.execute("SELECT c.retirement, c.worker, r.ended_at FROM retire_cleanups c "
                            "JOIN retirements r ON r.id = c.retirement WHERE c.state IN (?, ?) "
                            "AND " + where, (RUNNING, HANDED, *args)).fetchall():
        conn.execute("UPDATE retire_cleanups SET state = ?, at = ?, order_id = NULL "
                     "WHERE retirement = ? AND worker = ?",
                     (CANCELLED if row["ended_at"] is not None else PENDING, now,
                      row["retirement"], row["worker"]))


def _expire(conn: sqlite3.Connection, now: float) -> None:
    """A running order holds its node until the node answers, however long it takes; only a
    node gone (offline past its heartbeat's timeout) gives it back."""
    _again(conn, "c.worker IN (SELECT worker FROM workers WHERE last_seen < ?)",
           (now - OFFLINE_AFTER_S,), now)


def restarted(conn: sqlite3.Connection, worker: str, now: float) -> None:
    """A worker that (re)started runs none of the orders it held: they go out again."""
    _again(conn, "c.worker = ?", (worker,), now)


def hand_out(conn: sqlite3.Connection, worker: str, now: float) -> list[dict[str, Any]]:
    """The cleanups `worker` may run now, as project orders, marked handed. Only a project
    still retired, of the generation in force, on a node that announces the feature."""
    _expire(conn, now)
    # Only the retirements with a cleanup waiting here are looked at: asked of every retirement
    # ever, it read the whole job history once for each, with every claim.
    conn.execute(f"UPDATE retire_cleanups SET state = ?, at = ? WHERE worker = ? AND state IN "
                 f"(?, ?) AND retirement IN (SELECT r.id FROM retire_cleanups w CROSS JOIN "
                 f"retirements r ON r.id = w.retirement WHERE w.worker = ? AND w.state IN (?, ?) "
                 f"AND {TWIN})", (CANCELLED, now, worker, PENDING, FAILED, worker, PENDING, FAILED))
    if not _supports(conn, worker):
        return []
    rows = conn.execute(
        "SELECT c.retirement, r.project FROM retire_cleanups c JOIN retirements r ON "
        "r.id = c.retirement WHERE c.worker = ? AND r.ended_at IS NULL AND ((c.state = ? AND "
        "c.at <= ?) OR (c.state = ? AND c.at <= ?) OR (c.state = ? AND c.at <= ?)) "
        "ORDER BY c.retirement",
        (worker, PENDING, now, FAILED, now - RETRY_S, HANDED, now - START_S)).fetchall()
    orders = []
    for row in rows:
        order_id = new_id("ord")
        body = {"action": ACTION, "project": row["project"], "generation": row["retirement"],
                "yes": True}
        conn.execute("INSERT INTO project_orders (order_id, grp, worker, body, created_at, "
                     "taken_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (order_id, f"retire-{row['retirement']}", worker, json.dumps(body), now, now))
        conn.execute("UPDATE retire_cleanups SET state = ?, order_id = ?, at = ?, error = NULL "
                     "WHERE retirement = ? AND worker = ?",
                     (HANDED, order_id, now, row["retirement"], worker))
        orders.append({"order_id": order_id, **body})
    return orders


def finish(conn: sqlite3.Connection, order_id: str, body: dict[str, Any], now: float) -> None:
    """A worker's answer to a cleanup order (`order_done`): done with `freed`, skipped (pending
    again, or cancelled once the project is back), or failed with what it printed."""
    row = conn.execute(f"SELECT c.retirement, c.worker, r.ended_at, {TWIN} AS twin FROM "
                       "retire_cleanups c JOIN retirements r ON r.id = c.retirement WHERE "
                       "c.order_id = ? AND c.state IN (?, ?)", (order_id, RUNNING, HANDED)
                       ).fetchone()
    if row is None:
        return  # an answer after the order expired: the row was handed on already
    code, freed = body.get("exit_code"), body.get("freed")
    output = str(body.get("output") or "")
    if code == 0:
        state, error = DONE, None
    elif code == SKIPPED:  # pending again, not before AGAIN_S (`at` says when)
        state, error = (CANCELLED if row["ended_at"] is not None or row["twin"]
                        else PENDING), None
        now = now + AGAIN_S if state == PENDING else now
    else:
        state, error = FAILED, (output.strip().splitlines() or ["no answer"])[-1][:300]
    conn.execute("UPDATE retire_cleanups SET state = ?, freed = ?, at = ?, error = ? "
                 "WHERE retirement = ? AND worker = ?",
                 (state, int(freed) if state == DONE and isinstance(freed, int)
                  and not isinstance(freed, bool) and freed >= 0 else (0 if state == DONE
                                                                       else None),
                  now, error, row["retirement"], row["worker"]))


def busy(conn: sqlite3.Connection, worker: str, now: float) -> set[str]:
    """Projects whose cleanup runs on `worker` now: none of their jobs starts there until the
    node answered. With every name that differs only in case, as a case-insensitive disk (a
    Mac's) gives them one folder."""
    folded = [row[0] for row in conn.execute(
        f"SELECT DISTINCT {FOLD} FROM retire_cleanups c JOIN retirements r ON "
        "r.id = c.retirement WHERE c.worker = ? AND c.state = ?", (worker, RUNNING))]
    if not folded:
        return set()
    marks = ", ".join("?" * len(folded))
    return {row[0] for row in conn.execute(
        f"SELECT DISTINCT project FROM jobs WHERE lower(project) IN ({marks})", folded)}


def current(conn: sqlite3.Connection, worker: str, project: str, generation: Any, now: float,
            order_id: Any = None) -> bool:
    """Whether `worker`'s cleanup order is still the one in force: the project retired still,
    of that generation, the order the row holds, handed to that node or running there. A
    worker asks before each removal; the first ask starts it (`running`, which holds the
    project's jobs off the node until it answers)."""
    row = conn.execute(
        "SELECT c.state FROM retire_cleanups c JOIN retirements r ON r.id = c.retirement WHERE "
        "c.retirement = ? AND c.worker = ? AND c.state IN (?, ?) AND r.project = ? AND "
        f"r.ended_at IS NULL AND NOT {TWIN} AND (? IS NULL OR c.order_id = ?)",
        (generation, worker, RUNNING, HANDED, project, order_id, order_id)).fetchone()
    if row is None:
        return False
    if row["state"] == HANDED:
        conn.execute("UPDATE retire_cleanups SET state = ?, at = ? WHERE retirement = ? AND "
                     "worker = ?", (RUNNING, now, generation, worker))
    return True


def of(conn: sqlite3.Connection, retirement: int) -> list[dict[str, Any]]:
    """Each node's cleanup of one retirement, as shown: a pending row on a node that does not
    announce the feature reads `unsupported`."""
    rows = conn.execute("SELECT worker, state, freed, at, error FROM retire_cleanups WHERE "
                        "retirement = ? ORDER BY worker", (retirement,)).fetchall()
    return [{"node": row["worker"],
             "state": (UNSUPPORTED if row["state"] in (PENDING, FAILED)
                       and not _supports(conn, row["worker"])
                       else PENDING if row["state"] == HANDED else row["state"]),
             "freed": row["freed"], "at": row["at"], "error": row["error"]} for row in rows]
