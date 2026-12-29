"""The queue: atomic claims, slot accounting, queue positions and the listing.

In the order of the line (line.py): the owner's moves, then the order rules, then arrival.
A paused job is skipped and keeps its place; a machine running a boosted job takes no new one
until it ends. A job sent `--on <node>` goes to that node only. A job another free node should
take (ranked above, holding its branch, or with more room) is left to it for a while
(node_choice.py). A job starts only where its size fits in what is left of the node's budget,
and the first job a node could take but has no room for yet keeps that room (sizes.py).

With the quick lane in force (quick_lane.py), a quick job that starts in a slot ahead of long
jobs marks them passed; with no free slot, a node may still take one quick job into its quick
place, beside its slots, which no slot count includes (quick_place.py).

A claim runs in one `BEGIN IMMEDIATE` transaction, so two workers (threads or processes)
claiming at once can never get the same job, and the cluster-wide slot limit holds.

Agent jobs (`kind = 'job'`) and runner reservations (`kind = 'runner'`, reservations.py)
share one line: slots count `starting|running|cleaning` rows of both kinds, `claim` only
hands out agent jobs, and it never passes a reservation pinned to the claiming worker
that is ahead of it in line. Paused rows wait without holding back the rows behind them.
"""

import sqlite3
import time
from typing import Any

from mulebox.common import job_size, systems
from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState
from mulebox.coordinator import beside as beside_slots
from mulebox.coordinator import health as node_health
from mulebox.coordinator import (ahead, boosts, far_nodes, groups, holds, job_places, light_place, line, node_choice, off, project_pause,
                                 quick_place, rerun, retire_cleanup, sizes, upgrades,
                                 workers)
from mulebox.coordinator import same_work
from mulebox.coordinator import store as st
from mulebox.coordinator.attendance import LIMITS_BY_COORDINATOR
from mulebox.coordinator.leases import WORKER_LEASE_S
from mulebox.coordinator.store import ACTIVE_STATES, Store

DEFAULT_FINISHED_LIMIT = 20

_ACTIVE_SQL = "state IN ({})".format(", ".join(f"'{s.value}'" for s in ACTIVE_STATES))
QUEUE_ORDER = line.ARRIVAL_ORDER  # with no order rule on (line.py)
JOB_KIND = "job"
RUNNER_KIND = "runner"
HOLD_KIND = "hold"  # a person's hold on a node (node_hold.py): its slots count, not its row


def claim(store: Store, worker: str, capabilities: list[str] | tuple[str, ...],
          free_slots: int, cluster_slots: int = 1, *, now: float | None = None,
          toolchains: dict[str, list[str]] | None = None, version: str | None = None,
          disk_free: int | None = None,
          load: dict[str, Any] | None = None, commands: dict[str, str] | None = None,
          priority: str | None = None, dev: bool = False, slots: int | None = None,
          health: dict[str, Any] | None = None, place: bool = False, light: bool = False,
          projects: frozenset[str] | None = None, downloads: bool = False) -> dict[str, Any] | None:
    """Give `worker` the first queued job in line (line.py) whose needs it meets, or None.

    None when the worker has no free slot, when the cluster's slots (workers.cluster_limit, at
    least `cluster_slots`) are all held by jobs in
    `starting|running|cleaning`, or when no queued job fits. The claimed job moves to
    `starting` with a fresh attempt id and worker lease. A node in dev mode (`dev`, or asked to
    be and not there yet) takes only a job sent to it by name, `--on` (common/node_settings.py);
    its runners' slots and upgrades are claimed elsewhere, pinned to it already. A resting
    node claims with no free slot and its real `slots`; `health`, the claim's body, carries its
    report, whose withheld capabilities still count as offered at submit (coordinator/health.py).
    `place`, `light`: the worker can run one job in its quick place (quick_place.py), or in its
    light place (light_place.py, tried before the slots), beside its slots;
    the job it gets there says so (`place`). `projects`: the only ones a far node may run, a job
    sent to it by name included (far_nodes.py); None for a node at home. `downloads`: the worker
    downloads for jobs that wait, so one whose download is not done is passed over (ahead.py).
    """
    now = time.time() if now is None else now
    capabilities = systems.inferred(capabilities)  # a worker older than 1.23 names none
    have = set(capabilities)
    withheld = node_health.withheld(health)
    with store.write() as conn:
        held = active_on(conn, worker, JOB_KIND)
        workers.upsert(conn, worker, list(dict.fromkeys((*capabilities, *withheld))), free_slots,
                       now, slots=slots if slots else free_slots + held, toolchains=toolchains,
                       version=version, disk_free=disk_free, load=load,
                       commands=commands)
        node_health.save(conn, worker, health or {})
        if projects is not None:  # its word on free slots, never past its slots (one if unsaid)
            free_slots = min(free_slots, (slots or 1) - held)
        free = (free_slots - active_on(conn, worker, RUNNER_KIND) - held_slots(conn, worker)
                - light_place.turned(conn, worker))
        if (workers.is_draining(conn, worker) or off.stopped(conn, now)
                or boosts.running(conn, worker) >= boosts.limit(conn, worker)):
            return None  # boosts at the node's limit: nothing new starts (boosts.py)
        if free < 0 and light_place.left_on(conn, worker):
            return None  # one over its slots since a light job turned heavy: no place either
        full = free < 1  # this node's own slots; a hold's count among them
        light = light and projects is None and not held_slots(conn, worker)
        if full and not light and (not place or held_slots(conn, worker)):
            return None  # a place only when asked, never on a node with a hold
        if not full and projects is None and active_count(conn) >= workers.cluster_limit(conn, now, cluster_slots):
            return None  # a slot here, held back by the cluster: no place either
        order = line.read(conn, now)
        blocker = oldest_reservation(conn, worker, order)
        on_hold = (holds.held(conn, now) | set(project_pause.paused(conn, now))
                   | retire_cleanup.busy(conn, worker, now))  # a retired project's cleanup here
        upgrading = upgrades.pending(conn, worker)
        busy = groups.folders(active_jobs(conn))  # a folder on a node holds one job at a time
        choice = node_choice.read(conn, worker, now, priority, free)  # who else is free
        dev = dev or workers.dev_asked(conn, worker)
        budget = sizes.budget_of(workers.get(conn, worker) or {})  # None: count slots only
        on_it = sizes.running(conn, worker) if budget is not None else []

        waiting = ahead.read(conn) if downloads else {}

        def fetched(job: dict[str, Any]) -> bool:
            return not downloads or not ahead.not_ready(waiting, worker, job)

        boosted = boosted_on(conn, worker)  # then only a boosted job, under the limit

        def may_take(job: dict[str, Any]) -> bool:
            return ((projects is None or job["project"] in projects)
                    and (job["boost"] or not boosted) and set(job["needs"]) <= have and groups.held_by(job, busy) is None
                    and job["project"] not in on_hold and not job["paused"]
                    and job["pinned_worker"] in ((worker,) if dev else (None, worker))  # `--on`
                    and node_health.may_take(job, version)  # back in line: a newer worker
                    and fetched(job)  # its downloads are done, or it has none
                    and groups.may_take(job, version)  # a shard's own folder: a newer worker
                    and node_choice.leave_to(conn, choice, job, now) is None)

        def start(job: dict[str, Any]) -> dict[str, Any]:
            job_places.write(conn, job["job_id"], choice.why.get(job["job_id"]))
            done = waiting.get(job["job_id"], {}).get(worker, {}).get("state") == ahead.READY
            job = {**job, "downloaded": done}
            same_work.started(conn, job, now)  # here, so no other claim comes between
            return {**st.transition(
                conn, job, JobState.STARTING, worker=worker, attempt_id=new_id("att"),
                worker_lease_until=now + WORKER_LEASE_S, started_at=now, worker_version=version),
                    "downloaded": done}

        here = quick_place.spot(conn, worker, have, on_hold, dev=dev)
        if full and boosted:
            return None  # never a place beside a boosted job (quick_place.py)
        if light and not boosted and (found := light_place.for_claim(
                conn, order, here, may_take, lambda row:
                upgrades.blocks(conn, worker, row, order, upgrading))):
            return light_place.take(conn, start(found[0]), found[1])
        if full and not place:
            return None
        if full:  # only the quick place, beside the slots
            job = quick_place.for_claim(conn, order, here, may_take, lambda row:
                                        upgrades.blocks(conn, worker, row, order, upgrading))
            return None if job is None else quick_place.take(conn, start(job))
        for job in (row for row in order.rows if row["kind"] == JOB_KIND):
            if blocker is not None and order.before(blocker, job):
                return None  # the reservation ahead in line goes first
            if upgrades.blocks(conn, worker, job, order, upgrading):
                return None  # an upgrade of this machine is ahead in line (upgrades.py)
            if may_take(job):
                size = job["size"] or None
                if budget is not None and not job_size.fits(
                        budget, sizes.with_kept(conn, worker, on_it, size), size):
                    if budget.holds(size):
                        return None  # its room is kept for it: nothing behind it starts here
                    continue  # never fits here; another node takes it
                quick_place.passing(conn, order, job, here)
                return start(job)
    return None


def _not_beside(conn: sqlite3.Connection) -> tuple[str, tuple]:
    """SQL and its values leaving out the jobs beside the slots, which hold none."""
    placed = sorted(beside_slots.placed(conn))
    if not placed:
        return "", ()
    return f" AND job_id NOT IN ({', '.join('?' * len(placed))})", tuple(placed)


def active_count(conn: sqlite3.Connection) -> int:
    """Rows of both kinds holding a slot of a home node's (workers.cluster_limit)."""
    beside, values = _not_beside(conn)
    return conn.execute(f"SELECT COUNT(*) FROM jobs WHERE {_ACTIVE_SQL}{beside} "
                        f"AND {far_nodes.HOME_JOB}", values).fetchone()[0]


def active_jobs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every row holding a slot, of both kinds."""
    return st.select_jobs(conn, _ACTIVE_SQL)


def active_on(conn: sqlite3.Connection, worker: str, kind: str | None = None, *,
              beside: bool = False) -> int:
    """Slots held on `worker` by rows of `kind`, or by every kind: one a row, and a hold's
    own count (`held_slots`). A job in the quick or the light place holds none, unless `beside` asks to
    count every job that runs there."""
    if kind == HOLD_KIND:
        return held_slots(conn, worker)
    left_out, values = ("", ()) if beside else _not_beside(conn)
    sql = f"SELECT COUNT(*) FROM jobs WHERE {_ACTIVE_SQL} AND worker = ? AND kind != ?{left_out}"
    params: tuple = (worker, HOLD_KIND, *values)
    if kind is not None:
        sql += " AND kind = ?"
        params += (kind,)
    rows = conn.execute(sql, params).fetchone()[0]
    return rows + (held_slots(conn, worker) if kind is None else 0)


def held_slots(conn: sqlite3.Connection, worker: str) -> int:
    """Slots that holds take on `worker`: their `hold_slots`, or all of its slots for 0."""
    found = [row[0] for row in conn.execute(
        f"SELECT hold_slots FROM jobs WHERE {_ACTIVE_SQL} AND worker = ? AND kind = ?",
        (worker, HOLD_KIND))]
    if not found:
        return 0
    known = workers.get(conn, worker) or {}
    whole = known.get("slots") or 1
    return sum(n if n > 0 else whole for n in found)


def boosted_on(conn: sqlite3.Connection, worker: str) -> bool:
    """Whether `worker` runs a job its owner gave the whole machine (job_control.py)."""
    return conn.execute(f"SELECT 1 FROM jobs WHERE {_ACTIVE_SQL} AND worker = ? AND boost = 1",
                        (worker,)).fetchone() is not None


def oldest_reservation(conn: sqlite3.Connection, worker: str,
                       order: line.Line | None = None) -> dict[str, Any] | None:
    """The queued reservation (a GitHub run's slot or a hold) pinned to `worker` that is first
    in line, or None."""
    order = order or line.read(conn)
    return next((row for row in order.rows if row["kind"] in (RUNNER_KIND, HOLD_KIND)
                 and row["pinned_worker"] == worker), None)


def position(conn: sqlite3.Connection, job: dict[str, Any], now: float | None = None) -> int | None:
    """1-based place of a queued job in the line; None for any other state."""
    if job["state"] != JobState.QUEUED:
        return None
    return line.read(conn, now).position(job)


def listing(conn: sqlite3.Connection, finished_limit: int = DEFAULT_FINISHED_LIMIT,
            order: line.Line | None = None, since: float | None = None,
            ) -> list[tuple[dict[str, Any], int | None]]:
    """(job, position) pairs: active jobs, then queued in order, uploading, recent finished.
    `since`: only jobs finished from then on (fresh_day.py), else the last ones whenever they ran."""
    active = st.select_jobs(conn, _ACTIVE_SQL, (), "started_at, seq")
    queued = (order or line.read(conn)).rows
    uploading = st.select_jobs(conn, "state = ?", (JobState.UPLOADING.value,), "seq")
    where, args = "state = ?", (JobState.FINISHED.value,)
    if since is not None:
        where, args = where + " AND finished_at >= ?", (*args, since)
    finished = st.select_jobs(conn, where, args, "finished_at DESC, seq DESC", limit=finished_limit)
    rows: list[tuple[dict[str, Any], int | None]] = [(job, None) for job in active]
    rows += [(job, index + 1) for index, job in enumerate(queued)]
    rows += [(job, None) for job in uploading + finished]
    return rows


def claim_body(job: dict[str, Any]) -> dict[str, Any]:
    """claim_ok body (docs/interfaces-m1.md, Wire usage)."""
    names = ("job_id", "attempt_id", "project", "job", "branch", "argv", "fingerprint",
             "base_commit",
             "timeout_min", "setup", "install", "toolchain", "needs", "env", "env_order", "take",
             "keep_files")
    return {**{name: job[name] for name in names}, "limits": LIMITS_BY_COORDINATOR,
            **({"place": job["place"]} if job.get("place") else {}),
            **({"download": job["download"], "downloaded": bool(job.get("downloaded"))}
               if job.get("download") else {}),
            **node_health.claim_fields(job), **rerun.claim_fields(job), **groups.claim_fields(job)}
