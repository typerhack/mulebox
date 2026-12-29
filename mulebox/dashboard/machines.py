"""The machines panel's view of the cluster: who is there and what is free.

`free_slots` in the workers table is what the worker last said in a claim, and a busy
worker does not claim, so that value goes stale; free slots are counted from the jobs
that hold a slot instead. An offline machine offers nothing, whatever it last reported, and a
draining one (`mulebox machine drain`) nothing new, and a resting one (design.md, A node that
rests) nothing at all until its check passes: its `health` says why, with the fix.
"""

from __future__ import annotations

import json
from typing import Any

from mulebox.common.view_marks import left_mark
from mulebox.coordinator import fresh_data, health, internet, node_hold, sizes
from mulebox.coordinator.workers import OFFLINE_AFTER_S, disk_total, is_dev, is_online

__all__ = ["AVAILABLE", "BUSY", "DRAINING", "OFFLINE", "OFFLINE_AFTER_S", "RESTING", "fingerprint",
           "machine", "readings", "snapshot", "with_readings"]

AVAILABLE, BUSY, DRAINING, OFFLINE = "available", "busy", "draining", "offline"
RESTING = "resting"  # its own check fails: it takes no job (worker/health.py)
DEV = "dev"  # dev mode: takes only jobs sent to it with --on (common/node_settings.py)
JOB_FIELDS = ("job_id", "project", "job", "kind")
READINGS = ("cpu_pct", "mem_pct")
HOLD_KIND = node_hold.HOLD_KIND


def _job(job: dict[str, Any]) -> dict[str, Any]:
    """A job on a machine's row; `question` only when one is waiting for an answer."""
    view = job.get("question")
    return {**{field: job[field] for field in JOB_FIELDS}, **({"question": view} if view else {})}


def machine(worker: dict[str, Any], jobs: list[dict[str, Any]], now: float,
            host: str | None = None, places: dict[str, str] | None = None,
            place_on: bool = False, light: dict[str, dict[str, Any]] | None = None,
            light_on: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    """A row. `host` is true on the row of the dashboard's own machine (the worker called `host`)
    and `version` is the mulebox the worker last reported, null before it did. `cpu_pct`, `mem_pct`, `cores` and the network in and out (`net_in_kib_s`,
    `net_out_kib_s`, M14.2) are what the worker last reported with a claim or heartbeat
    (`workers.load`, M5.3), null while it is offline or has not said; the
    dashboard's own machine gets its finer live sample on top (`with_readings`).
    `places`: node -> the job in its quick place (quick_lane.places). That job holds no slot,
    whatever the order of the line is now, as the coordinator counts it. `place_on`: the place
    is in force; `quick_place` then says `free` for a node that could start a job in it (one
    whose free memory can be told, sizes.memory_known), `busy` while a job runs there. `light` and `light_on`: the same for the
    light place, node -> its record (empty while a job that left the place, and holds a slot,
    keeps it shut), and the nodes whose place the owner turned on."""
    beside = (places or {}).get(worker["worker"])
    in_light = ((light or {}).get(worker["worker"]) or {}).get("job_id")
    in_slots = [job for job in jobs if job["job_id"] not in (beside, in_light)]
    slots = worker["slots"] if worker["slots"] is not None else max(len(jobs), 1)
    online = is_online(worker, now)
    draining = bool(worker.get("draining"))  # absent in a store not yet upgraded
    dev = is_dev(worker)
    report = health.of(worker) if online else None
    resting = bool(report and report.get("resting"))
    held = _held(jobs, slots)
    free = max(0, slots - sum(job["kind"] != HOLD_KIND for job in in_slots) - held["slots"]) if online and not draining and not dev and not resting else 0
    state = (OFFLINE if not online else DRAINING if draining else RESTING if resting
             else DEV if dev else AVAILABLE if free else BUSY)
    return {"name": worker["worker"], "state": state, "slots": slots, "free_slots": free,
            "capabilities": worker["capabilities"], "last_seen": worker["last_seen"],
            # slots a person holds (design.md, Holding a node): drawn apart from busy ones
            "held_slots": held["slots"], "held": held["by"],
            # one extra place for one quick job (M16.11): null while not in force or offline
            "quick_place": (None if not online else "busy" if beside
                            else "free" if place_on and sizes.memory_known(worker) else None),
            # the place for one light job (M16.18), null while off or offline
            "light_place": (None if not online else "busy" if worker["worker"] in (light or {})
                            else "free" if worker["worker"] in light_on else None),
            "host": host is not None and worker["worker"] == host, "version": worker.get("version"),
            # node settings (coordinator/node_settings.py): null priority before a worker reports
            "priority": (worker.get("settings") or {}).get("priority"),
            "settings_pending": bool(worker.get("wanted")),
            # its own checks, null while offline or before 1.41; the disk it reports on
            "health": report, "disk_free": worker.get("disk_free") if online else None,
            "disk_total": disk_total(worker) if online else None,
            # whether it reaches the internet (M33.16): null while offline or never reported
            "internet": internet.of(worker, now) if online else None,
            # data projects keep fresh there (M16.23), as last heard; null before 1.204
            "fresh_data": fresh_data.of(worker),
            **_load(worker.get("load") if online else None),
            "jobs": [_job(job) for job in jobs]}


def _held(jobs: list[dict[str, Any]], slots: int) -> dict[str, Any]:
    """The slots holds take on a machine (all of them for `hold_slots` 0), and the first hold's
    holder and latest end, for the row's words; `by` is None with no hold."""
    holds = [job for job in jobs if job["kind"] == HOLD_KIND]
    taken = min(slots, sum(int(job.get("hold_slots") or 0) or slots for job in holds))
    by = {"job_id": holds[0]["job_id"], "client": holds[0].get("client"),
          "until": node_hold.until(holds[0])} if holds else None
    return {"slots": taken, "by": by}


def _load(load: dict[str, Any] | None) -> dict[str, Any]:
    return {key: (load or {}).get(key)
            for key in ("cpu_pct", "mem_pct", "cores", "net_in_kib_s", "net_out_kib_s")}


def readings(sample: dict[str, Any] | None) -> dict[str, float | None]:
    """`cpu_pct` (average over the cores) and `mem_pct` from a metrics sample (hub.py)."""
    cpu, memory = (sample or {}).get("cpu"), (sample or {}).get("memory")
    return {
        "cpu_pct": round(sum(cpu) / len(cpu), 1) if cpu else None,
        "cores": len(cpu) if cpu else None,
        "mem_pct": round(memory["used"] / memory["total"] * 100, 1)
        if memory and memory.get("total") else None,
    }


def with_readings(panel: dict[str, Any], name: str | None,
                  sample: dict[str, Any] | None) -> dict[str, Any]:
    """`panel` with the row called `name` carrying the readings of `sample`, in place.
    A name the panel does not list (no worker on the dashboard's machine) changes nothing."""
    for row in panel["machines"]:
        if row["name"] == name:
            row.update(readings(sample))
    return panel


def snapshot(workers: list[dict[str, Any]], active: list[dict[str, Any]],
             now: float, host: str | None = None,
             places: dict[str, str] | None = None, place_on: bool = False,
             light: dict[str, dict[str, Any]] | None = None,
             light_on: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    """The whole panel. `active` is every job running on a machine; `host` the dashboard's
    machine; `places` and `place_on` as `machine` takes them."""
    rows = [machine(w, [j for j in active if j["worker"] == w["worker"]], now, host, places,
                    place_on, light, light_on)
            for w in workers]
    return {"machines": rows, "total": len(rows),
            "online": sum(row["state"] != OFFLINE for row in rows),
            "free_slots": sum(row["free_slots"] for row in rows)}


def _health_mark(row: dict[str, Any]) -> tuple:
    """What of a row's health changes the panel: each check's round too (one a minute at most
    while one fails, every five otherwise), so "checked" and an answer to Check now show."""
    report = row.get("health") or {}
    return (report.get("resting"), tuple((p["check"], p["message"]) for p in report.get("problems", ())),
            tuple(report.get("withheld", ())), report.get("round"), report.get("answers"),
            report.get("min_free"))


def _internet_mark(row: dict[str, Any]) -> tuple:
    """Its state and each round (one every 30 s), so "checked 12 s ago" and Check now show."""
    report = row.get("internet") or {}
    return report.get("state"), report.get("round")


def _disk_mark(row: dict[str, Any]) -> int | None:
    """Free space to the whole GB, so the strip's warning follows without a flood of events."""
    free = row.get("disk_free")
    return None if free is None else free // 1_000_000_000


def fingerprint(panel: dict[str, Any]) -> tuple:
    """What changes the panel. `last_seen` is left out: it moves every second. Readings
    count to the whole percent, so a live meter moves without a flood of events, and
    a waiting question's time left to the whole minute: browsers tick it."""
    whole = (lambda v: None if v is None else round(v))
    return tuple((row["name"], row["state"], row["slots"], row["free_slots"], row.get("held_slots"),
                  row.get("quick_place"), row.get("light_place"), row.get("version"),
                  row.get("priority"), row.get("settings_pending"), _health_mark(row),
                  _disk_mark(row), _internet_mark(row), json.dumps(row.get("fresh_data")),
                  tuple(row["capabilities"]), tuple((j["job_id"], left_mark(j)) for j in row["jobs"]),
                  *(whole(row.get(key)) for key in READINGS))
                 for row in panel["machines"]) + tuple(
        (n["kind"], n["level"], n["name"], n["text"]) for n in panel.get("notices", [])) + (
        tuple(sorted((panel.get("route") or {}).items())),
        tuple((a["system"], a["at"], a["code"]) for a in panel.get("order_asks", ())),
        tuple(map(tuple, panel.get("data_off", ()))),
        json.dumps([[a["id"], a["state"], a["job_waits"]] for a in panel.get("permission_asks", ())]),
        tuple(n["id"] for n in panel.get("access_news", ())),
        tuple((n["relay"], n["through"], n.get("generation"), n["name"]) for n in panel.get("decoys_used", ())),
        tuple((n["relay"], n["why"], n["name"]) for n in panel.get("decoys_off", ())),
        (panel.get("password_ask") or {}).get("asked_at"), (panel.get("logo") or {}).get("at"))
