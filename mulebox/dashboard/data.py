"""What the dashboard reads from the coordinator: queue, job detail, history, log chunks.

Only reads (the store is opened read-only, see store.py). Job dicts are the wire shapes
from coordinator/views.py (`reservation_dict`, so runner reservations carry `kind`,
`runner` and `run_url`), log chunks come from `api.log_chunk_body` exactly as the `watch`
stream sends them. Never returned: the job's `env`, leases, attempt ids or upload hashes.
Calls are blocking (SQLite); the server runs them in a thread.
"""

from __future__ import annotations

import shlex
import time
from typing import Any

from mulebox.common.download_watch import clean as clean_download
from mulebox.common.config_project import FILES_DAYS
from mulebox.common.protocol import JobState
from mulebox.common.redact import Redactor
from mulebox.common.slices_feature import reach_fields as boost_reach
from mulebox.common.status import ACTIVE, STOP_TEXT, current_stage, number, shown_state, snapshot
from mulebox.coordinator import (ahead, api, attendance, ci_steps, clients, far_nodes, files, fresh_data, fresh_day,
                                 job_places, line, line_rules, logo, node_hold, node_settings, order_asks,
                                 password_ask, progress, queue,
                                 light_place, light_state, light_words, quick_lane, quick_place, setting_asks,
                                 stats, stats_api, steps, storage, upgrade_usual, usual, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store
from mulebox.coordinator.validate import check_job_id
from mulebox.coordinator import gate_mark, history_api, pauses, retire_api, retire_checks, retired
from mulebox.coordinator import light_place, run_kinds, smart_answers, transfers
from mulebox.coordinator.views import placement, reservation_dict, running_ahead, waiting_for
from mulebox.dashboard import access_news, estimates, machines, notices
from mulebox.dashboard.remote_route import RouteCache
from mulebox.version import get_version

QUEUE_FINISHED = 20
HISTORY_DEFAULT = history_api.DEFAULT
HISTORY_MAX = history_api.MAX
DETAIL_FIELDS = ("base_commit", "timeout_min", "needs", "toolchain", "duration_s", "setup",
                 "cancel_requested")


class DashboardData:
    def __init__(self, store: Store, staging: Staging, local_name: str | None = None,
                 files_days: int = FILES_DAYS, cluster_slots: int = 1,
                 route: RouteCache | None = None) -> None:
        """`local_name`: the worker on the dashboard's own machine, if one is (`host` rows).
        `files_days`: how long a job's kept files stay (node.toml `[retention]`).
        `cluster_slots`: a node's slots when it names none, for the start estimate."""
        self.store, self.staging, self.local_name = store, staging, local_name
        self.files_days, self.cluster_slots = files_days, cluster_slots
        self._redactor = Redactor()
        self._route = route  # the header's route mark (remote_route.py), off in tests

    def access_changed(self) -> None:
        """What a dev machine may do from away was changed here (permission_api.py)."""
        if self._route is not None:
            self._route.forget()

    def access(self) -> dict[str, Any] | None:
        """What the gateway lets each dev machine do, at most as old as the route mark; None where it
        takes no questions."""
        return self._route.allowed() if self._route is not None else None

    def queue_jobs(self, now: float | None = None,
                   finished_limit: int = QUEUE_FINISHED) -> list[dict[str, Any]]:
        """The queue rows, each waiting agent job with where it may go (views.placement)."""
        now = time.time() if now is None else now
        with self.store.read() as conn:
            order = line.read(conn, now)  # the order rules' reasons (line.py)
            rows = queue.listing(conn, finished_limit, order, fresh_day.since(now))
            fleet = workers.listing(conn)
            limits = attendance.read_limits(conn)
            typical = usual.lengths(conn, [job for job, _ in rows
                                           if job["state"] != JobState.FINISHED])
            stages = {job["job_id"]: steps.for_job(conn, job["job_id"])
                      for job, _ in rows if job["state"] in ACTIVE}
            # An agent job's history: its progress and its stages' usual quiet (M33.13).
            history = {job["job_id"]: usual.for_job(conn, job) for job, _ in rows
                       if job["job_id"] in stages and job["kind"] == "job"}
            moved = {job_id: progress.for_job(conn, job, stages[job_id], now, history.get(job_id))
                     for job, _ in rows if (job_id := job["job_id"]) in stages}
            doing = {job_id: _doing(job, stages[job_id], moved[job_id])
                     for job, _ in rows if (job_id := job["job_id"]) in stages}
            # What an upgrade usually takes on its node, for its card's ticks (M32.4).
            upgraded = {job["job_id"]: upgrade_usual.for_upgrade(conn, job)
                        for job, _ in rows if job["kind"] == "upgrade" and job["job_id"] in stages}
            # Whether a running job looks stuck, with its evidence (common/stuck.py).
            looks = {job_id: seen for job, _ in rows if (job_id := job["job_id"]) in stages
                     and (seen := attendance.looks(job, stages[job_id], now, limits,
                                                   history.get(job_id), moved[job_id]))}
            # The coordinator's own reason (paused, held, behind an upgrade, a paused project,
            # nothing fits), the one `mulebox status` and `queue` give.
            why = {job["job_id"]: reason for job, _ in rows
                   if (reason := waiting_for(conn, job, now, order))}
            # The job holding a queued job's branch, which it waits for even with a slot free.
            busy = {job["job_id"]: holder for job, _ in rows
                    if (holder := running_ahead(conn, job).get("branch_busy"))}
            beside = quick_lane.placed(conn)  # the jobs in a quick place (M16.11)
            light = light_words.for_rows(conn, [job for job, _ in rows])  # light jobs (M16.18)
            fetching = ahead.for_rows(conn, [job for job, _ in rows])  # downloads in line (M16.22)
            in_light = light_state.placed(conn)
            agents = {job["job_id"]: name for job, _ in rows
                      if (name := node_hold.agent(conn, job))}  # holds an agent asked for
            # When each waiting row starts, and what would bring it forward (M16.13).
            starts = estimates.for_rows(conn, order, now, self.cluster_slots)
            seen = gate_mark.gates(conn)  # related or full on the card (M33.12)
            # What the node answered a GitHub run, for its card's line (M34.8).
            answers = smart_answers.for_rows(conn, [job for job, _ in rows])
            # A transfer through the relay as the node counts it, and the relay mark (M27.21).
            moving = transfers.live(conn, now)
            went = job_places.fields(conn, [job for job, _ in rows])
            through = transfers.sent_through(conn, [job["job_id"] for job, _ in rows])
        return [{**reservation_dict(job, pos), **placement(fleet, job, now), **gate_mark.mark(job, seen),
                 "run_kind": run_kinds.of(job, seen),  # the waiting list's Kind column (M33.14)
                 **attendance.fields(job, now, limits), **order.explain(job),
                 **node_hold.row_fields(job, now, agents.get(job["job_id"])), **files.row_hint(job),
                 # 0 is a usual length too: a run of under a second (M33.1)
                 **({"usual_s": typical[job["job_id"]]}
                    if typical.get(job["job_id"]) is not None else {}),
                 **({"place": quick_place.PLACE} if job["job_id"] in beside else
                    {"place": light_place.PLACE} if job["job_id"] in in_light else {}),
                 **({"light": light[job["job_id"]]} if job["job_id"] in light else {}),
                 **({"ahead": fetching[job["job_id"]]} if job["job_id"] in fetching else {}),
                 **({"doing": doing[job["job_id"]]} if job["job_id"] in doing else {}),
                 # An upgrade's steps so far, drawn on its card (M32.3, upgrade-row-mockup A).
                 **({"upgrade_steps": stages[job["job_id"]],
                     "upgrade_usual": upgraded.get(job["job_id"])}
                    if job["kind"] == "upgrade" and job["job_id"] in stages else {}),
                 **({"looks": looks[job["job_id"]]} if job["job_id"] in looks else {}),
                 **({"waiting_for": why[job["job_id"]]} if job["job_id"] in why else {}),
                 **({"branch_busy": busy[job["job_id"]]} if job["job_id"] in busy else {}),
                 **({"estimate": starts[job["job_id"]]} if job["job_id"] in starts else {}),
                 # put back in line once, as its node could not set it up (coordinator/health.py)
                 **({"retries": job["retries"]} if job.get("retries") else {}),
                 **({"smart": answers[job["job_id"]]} if job["job_id"] in answers else {}),
                 **transfers.fields(job["job_id"], moving, through), **went[job["job_id"]]}
                for job, pos in rows]

    def start_preview(self, job_id: str, place: int, now: float) -> dict[str, Any] | None:
        """Every waiting row's estimate as if `job_id` stood at `place` (dashboard/estimates.py);
        None when the job does not wait in line."""
        with self.store.read() as conn:
            found = estimates.preview(conn, line.read(conn, now), job_id, place, now,
                                      self.cluster_slots)
        return None if found is None else {"estimates": found}

    def pauses(self, now: float) -> list[dict[str, Any]]:
        """Every pause in force, whole-node stops first (coordinator/pauses.py)."""
        with self.store.read() as conn:
            return pauses.active(conn, now)

    def queue_snapshot(self, now: float) -> dict[str, Any]:
        return {**snapshot(self.queue_jobs(now), now, fresh_day.since(now)),
                "pauses": self.pauses(now)}

    def queue_rules(self, now: float) -> dict[str, Any]:
        """The order rules and the projects to set them for (line_rules.body)."""
        with self.store.read() as conn:
            # For the Order window: what each waiting job would be judged on, so it can say
            # how many are quick under a limit before the limit is saved (quick_lane.preview).
            waiting = quick_lane.preview(conn, line.read(conn, now).rows)
            return {**line_rules.body(conn, now),
                    "quick_now": {"min_runs": usual.MIN_RUNS, "waiting": waiting}}

    def machines(self, now: float) -> dict[str, Any]:
        return self.fleet(now)[0]

    def fleet(self, now: float) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """The machines panel, and the workers as stored (with their full `load`) it came from."""
        with self.store.read() as conn:
            limits = attendance.read_limits(conn)
            active = [{**job, **attendance.fields(job, now, limits)}
                      for job in queue.active_jobs(conn)]
            found = workers.listing(conn)
            # Who runs in a quick place holds no slot, whatever the order is now (M16.11).
            panel = machines.snapshot(found, active, now, self.local_name,
                                      quick_lane.places(conn), line_rules.read(conn).place(),
                                      # a job that left the light place keeps it shut, in a slot
                                      dict.fromkeys(light_state.leavers(conn), {})
                                      | light_state.places(conn), light_place.nodes_on(conn))
            panel["notices"] = notices.notices(get_version(), found, clients.recent(conn, now), now,
                                               far_nodes.allowed(conn))
            panel.update(setting_asks.live(conn, now))  # the strip's requests (asks_api.py)
            panel["password_ask"] = password_ask.waiting(conn, now)  # an agent's (M35.1)
            panel["data_off"] = fresh_data.switched_off(conn)
            picked = logo.current(conn)  # the one every page shows (logo_api.py)
            panel["logo"] = {"logo": picked["logo"], "at": picked["at"]} if picked else None
            panel["order_asks"] = order_asks.live(conn)  # suggested orders of nodes (M27.11)
        panel["route"] = self._route.route() if self._route else None  # M27.10
        panel["decoys_used"] = self._route.decoys if self._route else []  # remote_relays.py
        panel["decoys_off"] = self._route.decoys_off if self._route else []
        access = self.access()
        with self.store.read() as conn:  # questions from away, and what was allowed there (M36.5)
            panel.update(access_news.panel(conn, access, now))
        return panel, found

    def node_settings(self, name: str, now: float) -> dict[str, Any] | None:
        """A machine's settings window (coordinator/node_settings.py `view`), or None if unknown."""
        with self.store.read() as conn:
            found = workers.get(conn, name)
            return None if found is None else node_settings.view(conn, found, now)

    def asks(self, history: int) -> dict[str, Any]:
        """Requests for more space, the settings history, the Agents option (setting_asks.py)."""
        with self.store.read() as conn:
            return setting_asks.body(conn, history)

    def storage(self, now: float) -> dict[str, Any]:
        """What mulebox holds on each node (coordinator/storage.py `body`)."""
        with self.store.read() as conn:
            return storage.body(conn, now)

    def retired(self, now: float, before: int | None = None) -> dict[str, Any]:
        """Every retirement in force, past ones a page at a time, and the rule that retires by
        itself (retire_api)."""
        with self.store.read() as conn:
            return retire_api.listing(conn, self.staging, now, ended=True, before=before)

    def retire_preview(self, project: str, now: float) -> dict[str, Any] | None:
        """What retiring `project` would remove and keep; None when no job of it ran."""
        with self.store.read() as conn:
            if conn.execute("SELECT 1 FROM jobs WHERE project = ? LIMIT 1",
                            (project,)).fetchone() is None:
                return None
            return {**retire_checks.preview(conn, self.staging, project, now),
                    "retired": retired.current(conn, project) is not None}

    def job(self, job_id: str, now: float | None = None) -> dict[str, Any] | None:
        """The detail view of one job, or None when the id is malformed or unknown."""
        raw = self._raw(job_id)
        if raw is None:
            return None
        job, place = raw
        now = time.time() if now is None else now
        with self.store.read() as conn:
            limits = attendance.read_limits(conn)
            rows = steps.for_job(conn, job["job_id"])
            typical = usual.for_job(conn, job)
            failed = steps.failed_stage(conn, job).get("stage")
            why = line.read(conn, now).explain(job)
            moved = progress.for_job(conn, job, rows, now, typical)
            # a GitHub job's usual length of each step, for its Steps panel (ci_steps.py)
            ci_usual = ci_steps.usual(conn, job) if job["kind"] == "runner" else None
            seen = gate_mark.gates(conn)
            smart = smart_answers.for_rows(conn, [job]).get(job["job_id"])
            marked = {**gate_mark.mark(job, seen), "run_kind": run_kinds.of(job, seen),
                      **({"smart": smart} if smart else {})}  # what kind of run (M33.14)
            gone = retired.current(conn, job["project"]) is not None
            kept = self._kept(job, conn)
            relayed = {**transfers.status_field(conn, job["job_id"], now),  # M27.21
                       **job_places.fields(conn, [job])[job["job_id"]]}
        detail = {**relayed, **reservation_dict(job, place), **{n: job[n] for n in DETAIL_FIELDS},
                  "steps": rows, "usual": typical, "failed_stage": failed,
                  **({"ci_usual": ci_usual} if job["kind"] == "runner" else {}),
                  **attendance.fields(job, now, limits), **why,
                  **node_hold.row_fields(job, now), **kept, **marked, "project_retired": gone,
                  **{key: attendance.status_fields(job, rows, now, limits, moved, typical)[key]
                     for key in ("activity", "looks")}}
        detail["shown_state"] = shown_state(detail)
        detail["stop_text"] = STOP_TEXT.get(detail.get("stop_reason"))
        detail["command"] = self._redactor.redact(shlex.join(job["argv"])) if job["argv"] else ""
        detail["setup"] = self._redactor.redact(job["setup"]) if job["setup"] else job["setup"]
        detail["log_size"] = self.staging.log_size(job["job_id"])
        return detail

    def history(self, limit: int = HISTORY_DEFAULT, before: float | None = None,
                chosen: dict[str, str] | None = None,
                period: tuple[float | None, float | None] = (None, None),
                only: frozenset[str] | None = None) -> dict[str, Any]:
        """Finished jobs matching `chosen` (history_query.filters) in `period`, newest first;
        page with `before` = the last `finished_at` seen. The first page also has the period's
        counts and every value each filter can take (coordinator/history_api.py `page`)."""
        with self.store.read() as conn:
            found = history_api.page(conn, chosen or {}, before, limit, period, only)
            transfers.mark_rows(conn, found.get("jobs") or [])  # the relay mark (M27.21)
        return found

    def stats(self, body: dict[str, Any], now: float) -> dict[str, Any]:
        """Job minutes, as `mulebox stats` gets them (coordinator/stats_api.py)."""
        return stats_api.answer(self.store, body, now)

    def log_chunk(self, job_id: str, offset: int) -> dict[str, Any] | None:
        """A `log_chunk` body from `offset` (state read first, as watch.py does)."""
        raw = self._raw(job_id)
        if raw is None:
            return None
        return api.log_chunk_body(self.staging, raw[0], offset)

    def log_size(self, job_id: str) -> int:
        return self.staging.log_size(check_job_id(job_id))

    def _kept(self, job: dict[str, Any], conn: Any) -> dict[str, Any]:
        """A job's `keep` and `files` (coordinator/files.py), and once it finished `files_pack`:
        how many `days` packs stay, `until` when this one does, its `bytes` on disk, null
        when it is gone or was never made, and `retired_at` when retiring its project removed
        it (retired.py)."""
        found = files.status_fields(job)
        if found and job["state"] == JobState.FINISHED and job["finished_at"]:
            size = files.pack_size(self.staging, job["job_id"])
            found["files_pack"] = {"days": self.files_days,
                                   "until": job["finished_at"] + self.files_days * 86400.0,
                                   "bytes": size,
                                   "retired_at": None if size is not None else
                                   retired.files_removed(conn, job["project"], job["job_id"])}
        return found

    def kept_job(self, job_id: str) -> bool:
        """Whether `job_id` is a finished job that asked to keep files (its pack may be gone)."""
        raw = self._raw(job_id)
        return bool(raw and raw[0]["state"] == JobState.FINISHED and raw[0].get("keep_files"))

    def _raw(self, job_id: str) -> tuple[dict[str, Any], int | None] | None:
        try:
            check_job_id(job_id)
        except Exception:  # noqa: BLE001 - a malformed id is simply not found
            return None
        with self.store.read() as conn:
            job = st.fetch_job(conn, job_id)
            return (job, queue.position(conn, job)) if job is not None else None



def _doing(job: dict[str, Any], rows: list[dict[str, Any]],
           moved: dict[str, Any] | None = None) -> dict[str, Any]:
    """What a job in a slot is doing now, for its card: its stage (a runner job's GitHub step)
    and the CPU of the job alone in percent of one core, null when not measured, what it is
    downloading (common/download_watch.py), null when nothing is, and how far it is
    (coordinator/progress.py), null when nothing tells. `last_line` is the last thing it printed,
    redacted by the worker, and `output_at` the coordinator's time that output came, so the card
    counts its age up between reports; both null when not reported. `cpu_waiting_pct` is how much
    its tasks waited for a core (common/boost_use.py), null from a worker that does not read it;
    `boost_reach` and `boost_outside` how far a boost reaches (common/slices_feature.py).
    `peak_memory` is the most it held so far, for a light job's card. `unseen` names the work Docker did for it that its cores leave out (common/usage.py), null
    when nobody watched."""
    report = job.get("activity") or {}
    cpu, waiting = report.get("job_cpu_pct"), number(report.get("cpu_waiting_pct"))
    step, line = report.get("step"), report.get("last_line")
    at, idle = report.get("at"), report.get("output_idle_s")
    output_at = at - idle if all(isinstance(value, (int, float)) and not isinstance(value, bool)
                                 for value in (at, idle)) else None
    return {"stage": current_stage(job, rows),
            "step": step if isinstance(step, str) else None,
            "cpu_pct": cpu if isinstance(cpu, (int, float)) else None,
            "cpu_waiting_pct": waiting, **boost_reach(report),
            "unseen": (job.get("usage") or {}).get("unseen"),
            "peak_memory": (job.get("usage") or {}).get("peak_memory"),
            "last_line": line if isinstance(line, str) and line.strip() else None,
            "output_at": output_at,
            "download": clean_download(report.get("download")), "progress": moved}
