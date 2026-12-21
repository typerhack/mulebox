"""An upgrade to a signed release, fetched by the node itself (design.md, Upgrading the node from
away, M27.20; the row itself: upgrades.py).

- `release` makes the row: version and worker only. Refused unless the node announces
  `upgrade-release-v1` and runs an older mulebox (forward only; the node checks again just before
  it installs). One per node: asked again for the same version, the row waiting is the answer.
- The row goes to its node with the node's claims and heartbeats (`hand_out`) until its waiter
  takes it; the waiter (worker/upgrade_fetch.py) keeps it with `renew` while it fetches and checks,
  holding no slot, then asks its turn as any upgrade's waiter does.
- `release_check` answers whether one may be asked for, making nothing (the gateway asks it before
  it takes a device's code); `follow` is the asker's read of its row.
- A worker key may not ask for one: the owner may, and a device from away through the gateway,
  which checked its 2FA code first; the device's row is stamped with its key (principal.py), and
  only that key follows it.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState
from mulebox.common.upgrade_release_feature import (CAPABILITY, REPLY_FIELD, SOURCE, newer,
                                                    version_tuple)
from mulebox.coordinator import line, line_moves, steps, transfers, upgrade_usual, workers
from mulebox.coordinator.principal import DEVICE_ROLE
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest, Conflict

FETCH_LEASE_S = 900.0  # until the waiter's first turn: handed out, started, the release fetched
FIELDS = {"action", "version", "worker", "client", "first", "key"}  # key: stamped (principal.py)


def is_release(row: dict[str, Any]) -> bool:
    argv = row.get("argv") or []
    return len(argv) == 3 and argv[0] == "upgrade" and argv[2] == SOURCE


def _checked(conn: sqlite3.Connection, req: Request) -> tuple[str, str]:
    """(worker, version) of a release asked for, once the node can and it goes forward."""
    if extra := set(req.body) - FIELDS:
        raise BadRequest(f"an upgrade to a release takes no {', '.join(sorted(extra))}")
    version = v.text(req.body, "version")
    if version_tuple(version) is None:
        raise BadRequest(f"{version!r} is not a version (MAJOR.MINOR.PATCH)",
                         error_code="upgrade.not_newer")
    worker = v.text(req.body, "worker")
    known = workers.get(conn, worker)
    if known is None or CAPABILITY not in (known["capabilities"] or []):
        raise BadRequest(f"{worker} cannot upgrade itself from a release; upgrade it once "
                         "at home with `mulebox setup`", error_code="upgrade.unsupported")
    running = known.get("version") or ""
    if not newer(version, running):
        said = "already runs" if version == running else "runs a newer"
        raise BadRequest(f"{worker} {said} mulebox ({running}); an upgrade goes forward "
                         "only, and a downgrade is the owner's, at home",
                         error_code="upgrade.not_newer")
    return worker, version


def check(req: Request) -> dict[str, Any]:
    """Whether a release may be asked for, making nothing: the gateway asks this before it takes
    a device's code, so no code is spent on a node that cannot (design.md, The request)."""
    with req.store.read() as conn:
        worker, version = _checked(conn, req)
        running = workers.get(conn, worker)["version"]
    return {"worker": worker, "version": version, "running": running, "can": True}


def create(req: Request, pending: Any, what: Any, kind: str) -> dict[str, Any]:
    """The release row for `worker`, made or found; `pending` and `what` from upgrades.py."""
    with req.store.write() as conn:
        worker, version = _checked(conn, req)
        for found in pending(conn, worker):
            if is_release(found) and found["branch"] == version:
                return found
            raise Conflict(f"{what(found)} is already in line ({found['job_id']}); "
                           f"cancel it first: mulebox cancel {found['job_id']}")
        first = req.body.get("first", True) is not False
        ahead = line_moves.front(line.read(conn, req.now), {"job_id": ""}) if first else {}
        made = st.insert_job(conn, {
            "job_id": new_id("job"), "kind": kind, "pinned_worker": worker,
            "project": "mulebox", "job": "upgrade", "branch": version,
            "client": v.text(req.body, "client", SOURCE), "argv": ["upgrade", version, SOURCE],
            "fingerprint": v.text(req.body, "key", ""), "base_commit": "", "timeout_min": 0,
            "detached": True, "idempotency_key": f"upgrade-{new_id('key')}", **ahead,
            "state": JobState.QUEUED, "created_at": req.now, "queued_at": req.now,
            "client_lease_until": req.now + FETCH_LEASE_S,
        })
        if req.caller.role == DEVICE_ROLE and req.caller.name:  # its card says "via relay"
            transfers.mark_sent(conn, made["job_id"], req.caller.name)
        return made


def follow(req: Request, require: Any) -> dict[str, Any]:
    """A release row as its asker follows it from away: its state, outcome, steps and, for a
    fetch that failed, why; never the installer's log or other jobs (design.md, Following it
    from away). Who may read it: principal.py (the key that asked)."""
    with req.store.read() as conn:
        job = require(conn, req)
        if not is_release(job):
            raise BadRequest(f"job {job['job_id']} is not an upgrade to a release")
        found = {"job_id": job["job_id"], "worker": job["pinned_worker"],
                 "version": job["branch"], "state": job["state"],
                 "steps": steps.for_job(conn, job["job_id"]),
                 "usual": upgrade_usual.for_upgrade(conn, job),  # "usually about 1m 26s here"
                 **({"outcome": job["outcome"]} if job["outcome"] else {})}
    if job["outcome"] == "failed" and job["started_at"] is None:  # its fetch or check
        head = req.staging.log_path(job["job_id"])
        said = head.read_text(errors="replace")[:600].strip() if head.is_file() else ""
        if said.startswith("mulebox: [upgrade."):
            found["why"] = said.removeprefix("mulebox: ")
    return found


def renew(req: Request, require: Any, lease_s: float) -> dict[str, Any]:
    """Keep a waiting release row while its waiter fetches and checks; it holds no slot."""
    with req.store.write() as conn:
        job = require(conn, req)
        if job["state"] != JobState.QUEUED or (job["client_lease_until"] or 0) < req.now:
            raise Conflict(f"upgrade {job['job_id']} is no longer waiting")
        st.update_job(conn, job["job_id"], client_lease_until=req.now + lease_s)
        return st.require_job(conn, job["job_id"])


def hand_out(conn: sqlite3.Connection, worker: str | None, now: float) -> dict[str, Any]:
    """The release rows waiting for `worker`, for a claim's or heartbeat's reply."""
    if worker is None:
        return {}
    rows = st.select_jobs(conn, "kind = 'upgrade' AND pinned_worker = ? AND state = ? AND "
                          "client_lease_until >= ?", (worker, JobState.QUEUED.value, now), "seq")
    found = [{"job_id": r["job_id"], "version": r["branch"]} for r in rows if is_release(r)]
    return {REPLY_FIELD: found} if found else {}
