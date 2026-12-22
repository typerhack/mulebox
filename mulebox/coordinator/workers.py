"""The coordinator's record of workers, kept apart from jobs (store.py).

`last_seen` is refreshed by a worker's claims, which only happen while it has a free slot,
and by its job heartbeats, every 3 s while it does not. So a busy worker stays seen.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from mulebox.common import disk, systems
from mulebox.coordinator import far_nodes, health, internet

OFFLINE_AFTER_S = 15.0  # workers poll every 1 s, or heartbeat every 3 s while busy


def upsert(conn: sqlite3.Connection, worker: str, capabilities: list[str],
           free_slots: int, now: float, slots: int | None = None,
           toolchains: dict[str, list[str]] | None = None, version: str | None = None,
           disk_free: int | None = None, load: dict[str, Any] | None = None,
           commands: dict[str, str] | None = None) -> None:
    """Record a worker seen at `now`, and what it told of `slots`, `toolchains`, `version`,
    `disk_free`, `load` and `commands`."""
    conn.execute(
        "INSERT INTO workers (worker, capabilities, free_slots, last_seen, slots, toolchains, "
        "version, disk_free, load, commands) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (worker) DO UPDATE SET capabilities = excluded.capabilities, "
        "free_slots = excluded.free_slots, last_seen = excluded.last_seen, "
        "slots = COALESCE(excluded.slots, workers.slots), "
        "toolchains = COALESCE(excluded.toolchains, workers.toolchains), "
        "version = COALESCE(excluded.version, workers.version), "
        "disk_free = COALESCE(excluded.disk_free, workers.disk_free), "
        "load = COALESCE(excluded.load, workers.load), "
        "commands = COALESCE(excluded.commands, workers.commands)",
        (worker, json.dumps(sorted(capabilities)), free_slots, now, slots,
         None if toolchains is None else json.dumps(toolchains, sort_keys=True), version,
         disk_free, _json(stamped(load, now)), _json(commands)),
    )


def stamped(load: dict[str, Any] | None, now: float) -> dict[str, Any] | None:
    """A node's load with when it was taken (`reported_at`, this machine's time less the age
    the worker gave), so what started since is told apart (sizes.memory_left). A worker that
    gives no age gets no time: its node then offers no quick place."""
    if load is None:
        return None
    out = {key: value for key, value in load.items() if key != "age_s"}
    age = load.get("age_s")
    return out if age is None else {**out, "reported_at": round(now - age, 3)}


def _json(value: dict[str, Any] | None) -> str | None:
    return None if value is None else json.dumps(value, sort_keys=True)


def save_slices(conn: sqlite3.Connection, worker: str, slices: dict[str, Any] | None) -> None:
    """How `worker`'s job slices stand, as its claim said (common/slices_feature.py); a claim
    with none (an older worker) keeps what was said before."""
    if slices is not None:
        conn.execute("UPDATE workers SET slices = ? WHERE worker = ?", (_json(slices), worker))


def touch(conn: sqlite3.Connection, worker: str | None, now: float,
          load: dict[str, Any] | None = None) -> None:
    """Note that `worker` is alive, with its `load`; a name the store does not know changes
    nothing."""
    conn.execute("UPDATE workers SET last_seen = ?, load = COALESCE(?, load) WHERE worker = ?",
                 (now, _json(stamped(load, now)), worker))


def is_online(worker: dict[str, Any], now: float) -> bool:
    return now - worker["last_seen"] <= OFFLINE_AFTER_S


def cluster_limit(conn: sqlite3.Connection, now: float, at_least: int) -> int:
    """Jobs the whole cluster may hold at once: the slots of every online worker, as they last
    reported them, and never fewer than `at_least` (the coordinator machine's own `slots`). Nodes
    in other places are counted by themselves (far_nodes.py)."""
    far = far_nodes.allowed(conn)
    reported = sum(w["slots"] for w in listing(conn) if w["slots"] and is_online(w, now)
                   and w["worker"] not in far)
    return max(at_least, reported)


def _decoded(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["capabilities"] = systems.inferred(json.loads(data["capabilities"]))  # older: none named
    tools = data.get("toolchains")  # absent in a read-only view of a store not yet upgraded
    data["toolchains"] = json.loads(tools) if tools else None
    for name in ("load", "settings", "wanted", "commands", "slices"):  # settings: node_settings.py
        value = data.get(name)
        data[name] = json.loads(value) if value else None
    return data


def get(conn: sqlite3.Connection, worker: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM workers WHERE worker = ?", (worker,)).fetchone()
    return _noted(conn, [_decoded(row)])[0] if row is not None else None


def listing(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every known worker, by name."""
    return _noted(conn, [_decoded(row)
                         for row in conn.execute("SELECT * FROM workers ORDER BY worker")])


def _noted(conn: sqlite3.Connection, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A draining worker carries who drained it and why (pause_notes.py)."""
    if any(w.get("draining") for w in found):
        from mulebox.coordinator import pause_notes  # pause_notes needs nothing of this module
        notes = pause_notes.every(conn, "machine")
        for w in found:
            if w.get("draining"):
                w["drain_note"] = notes.get(w["worker"])
    return found


def report(worker: dict[str, Any], now: float) -> dict[str, Any]:
    """One entry of a `machines_ok` reply."""
    return {"worker": worker["worker"], "online": is_online(worker, now),
            "capabilities": worker["capabilities"], "toolchains": worker["toolchains"],
            "version": worker.get("version"), "slots": worker["slots"],
            "disk_free": worker.get("disk_free"), "draining": bool(worker.get("draining")),
            "commands": worker.get("commands"), "slices": worker.get("slices"),
            "priority": (worker.get("settings") or {}).get("priority"),
            "dev": is_dev(worker), "pending": worker.get("wanted") or None,
            "load": worker.get("load") if is_online(worker, now) else None,
            "health": health.of(worker),
            "internet": internet.of(worker, now) if is_online(worker, now) else None,
            **({"drain_note": worker["drain_note"]} if worker.get("draining") else {})}


def low_disks(conn: sqlite3.Connection, now: float) -> list[dict[str, Any]]:
    """Online workers short of space, for whoever is about to give them work."""
    return [{"worker": row["worker"], "free": row.get("disk_free"), "total": disk_total(row)}
            for row in listing(conn)
            if is_online(row, now) and disk.is_low(row.get("disk_free"), disk_total(row))]


def disk_total(worker: dict[str, Any]) -> int | None:
    """The size of the disk `disk_free` is on, from the worker's last reading."""
    total = ((worker.get("load") or {}).get("disk") or {}).get("total")
    return total if isinstance(total, int) and not isinstance(total, bool) else None


_HOST = "coordinator_host"


def save_host(store: Any, name: str) -> None:
    """The coordinator's own node, as its service starts."""
    with store.write() as conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (_HOST, name))


def host(conn: sqlite3.Connection) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_HOST,)).fetchone()
    return row[0] if row else None


def is_dev(worker: dict[str, Any]) -> bool:
    """In dev mode as it reported, or asked to be from afar and not there yet."""
    wanted = worker.get("wanted") or {}
    return bool(wanted.get("dev", (worker.get("settings") or {}).get("dev")))


def dev_asked(conn: sqlite3.Connection, worker: str) -> bool:
    """Asked from afar to go into dev mode: no job waits for the node to write it first."""
    row = conn.execute("SELECT wanted FROM workers WHERE worker = ?", (worker,)).fetchone()
    return bool(row and row[0] and json.loads(row[0]).get("dev") is True)


def is_draining(conn: sqlite3.Connection, worker: str) -> bool:
    row = conn.execute("SELECT draining FROM workers WHERE worker = ?", (worker,)).fetchone()
    return bool(row and row[0])


def set_draining(conn: sqlite3.Connection, worker: str, on: bool) -> bool:
    """Drain or resume `worker`; False if the store does not know it."""
    done = conn.execute("UPDATE workers SET draining = ? WHERE worker = ?", (int(on), worker))
    return done.rowcount == 1


def forget(conn: sqlite3.Connection, worker: str) -> None:
    conn.execute("DELETE FROM workers WHERE worker = ?", (worker,))
    far_nodes.forget(conn, worker)
