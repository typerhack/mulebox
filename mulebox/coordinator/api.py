"""Request dispatch for every non-streaming request (docs/interfaces-m1.md, Wire usage).

`handle` is pure: no stdin/stdout, the time comes in as `now`. The worker's local link
calls it directly; `rpc` calls it for one decoded line. Every failure becomes an `error`
reply with code not_found, bad_request, conflict, too_large or internal.
"""

from collections.abc import Callable
from typing import Any

from mulebox.common.ids import new_id
from mulebox.common.log import get_logger
from mulebox.common import dashboard_address, take_paths
from mulebox.common.config_jobs import MAX_STUCK_AFTER_MIN
from mulebox.common.protocol import JobState, Message, MessageType, ProtocolError
from mulebox.coordinator import (ahead, ahead_api, asks_api, attendance, bar, board_api, branch_lists, clients, far_nodes, groups, history_api, pause_notes, permission_api,
                                 fresh_data, holds, internet, progress,
                                 job_control, job_marks, job_places,
                                 leases, line, line_rules, machine_api, needs, node_hold, node_pick, node_settings, off,
                                 files, fresh_day, gate_mode, gh_queue, image_sources, gh_waiting, git_files, light_api, light_words, passed, picks, placement_api, project_orders, project_pause, projects, queue, rerun, retire_api, retired, reuse,
                                 run_limits, runner_api,
                                 setting_asks, sizes, start_estimate, stats_api, steer_log, steer_rules, steps,
                                 storage, taken, test_proof, transfers,
                                 upgrades, usage_api, usual, worker_api, workers)
from mulebox.coordinator import store as st
from mulebox.coordinator import validate as v
from mulebox.coordinator.context import Request, error_message, error_reply
from mulebox.coordinator import same_work
from mulebox.coordinator.errors import BadRequest, Conflict, CoordinatorError, NoWorker
from mulebox.coordinator.principal import DEVICE_ROLE, OWNER, Principal, origin
from mulebox.coordinator.staging import Staging
from mulebox.coordinator.store import Store
from mulebox.coordinator.reach import reach
from mulebox.coordinator.views import (
    job_dict,
    result_body,
    running_ahead,
    status_body,
    status_facts,
    waiting_for,
)
from mulebox.version import get_version

_log = get_logger(__name__)
DEFAULT_TIMEOUT_MIN = 30
MAX_TIMEOUT_MIN = 240


def handle(store: Store, staging: Staging, msg: Message, now: float, *,
           cluster_slots: int = 1, dashboard: dict[str, Any] | None = None,
           caller: Principal = OWNER) -> Message:
    """Answer one request message. Never raises for a bad request; replies `error`."""
    try:
        handler = _HANDLERS.get(msg.type)
        if handler is None:
            raise BadRequest(f"'{msg.type}' is not a request the coordinator answers here")
        off.check(msg)
        clients.heard(store, msg.body, now)  # every request from a dev machine says its mulebox
        return handler(Request(store, staging, msg, now, cluster_slots, dashboard, caller))
    except CoordinatorError as exc:
        return error_reply(msg.request_id, exc)
    except (ProtocolError, ValueError) as exc:
        return error_message(msg.request_id, "bad_request", str(exc))
    except Exception as exc:  # noqa: BLE001 - a request must never crash the caller
        _log.exception("internal error handling %s", msg.type)
        return error_message(msg.request_id, "internal", f"internal error: {type(exc).__name__}")


def _take(body: dict[str, Any]) -> list[str]:
    try:
        return list(take_paths.checked(v.strings(body, "take")))
    except ValueError as exc:
        raise BadRequest(str(exc)) from None


def submit(req: Request) -> Message:
    body = req.body
    fields = {
        "project": v.text(body, "project"),
        "job": v.text(body, "job"),
        "argv": v.strings(body, "argv", non_empty=True),
        "idempotency_key": v.text(body, "idempotency_key"),
        "fingerprint": v.text(body, "fingerprint"),
        "base_commit": v.text(body, "base_commit"),
        "client": v.text(body, "client"),
        "client_os": (v.text(body, "client_os", None) or "")[:20] or None,
        "branch": v.text(body, "branch", None),
        "setup": v.text(body, "setup", None),
        "install": v.text(body, "install", None),
        "download": v.text(body, "download", None),
        "toolchain": v.string_map(body, "toolchain"),
        "env": v.string_map(body, "env"),
        "env_order": v.strings(body, "env_order"),
        "needs": needs.required(v.strings(body, "needs"), v.string_map(body, "env"),
                                needs.asked_os(body)),
        "timeout_min": v.integer(body, "timeout_min", DEFAULT_TIMEOUT_MIN, 1, MAX_TIMEOUT_MIN),
        "stuck_after_min": v.integer(body, "stuck_after_min", None, 1, MAX_STUCK_AFTER_MIN),
        "tests": test_proof.settings(body),
        "size": sizes.asked(body),
        "detached": v.flag(body, "detached"),
        "take": _take(body),
        "keep_files": files.asked(body),  # `keep:` and `--keep` (files.py)
        "pinned_worker": None,  # `--on <node>`: that node only (node_pick.py)
        "from_stage": rerun.asked(body),  # `--from-stage`: a rerun of a kept job (rerun.py)
        **groups.asked(body),  # a shard of a sharded job (groups.py)
        **git_files.asked(body), **git_files.scope(body),  # the commit the files are, and their git tree (client/git_tree.py)
    }
    said, names = clients.fields(body), branch_lists.checked(body)
    changed = same_work.checked(body)
    with req.store.write() as conn:
        if said:  # first, as a repeat answered from an earlier result returns early
            clients.seen(conn, fields["client"], said, req.now)
        if names is not None:
            branch_lists.seen(conn, fields["project"], fields["client"], names, req.now)
        pick = node_pick.asked(conn, body, origin(req.caller), req.now)
        if pick is not None and pick["only"] and pick["state"] == picks.IN_FORCE:
            fields["pinned_worker"] = pick["node"]
        job = st.find_by_key(conn, fields["idempotency_key"])
        # a group never reuses: a reused job stays in its own group, and this one would miss it
        fresh = job is None and v.flag(body, "reuse") and not fields.get("group_id")
        same = reuse.earlier(conn, fields, req.now) if fresh else None
        if same is not None:
            return _already(req, conn, same, fields, pick)
        again = rerun.plan(conn, fields, req.now) if job is None and fields["from_stage"] else None
        if job is None:
            for node in {n for n in (fields["pinned_worker"], pick and pick["node"]) if n}:
                node_pick.runnable(conn, node, fields["project"], fields["needs"], fields["size"])
            fleet = far_nodes.for_project(conn, workers.listing(conn), fields["project"])
            if refused := needs.refusal(fleet, fields["needs"]):
                raise NoWorker(refused)
            if refused := sizes.refusal(fleet, fields["needs"], fields["size"], None):
                raise NoWorker(refused, error_code="job.too_big")
            job = st.insert_job(conn, {
                **fields, "job_id": new_id("job"), "state": JobState.UPLOADING,
                "created_at": req.now, "client_lease_until": req.now + leases.CLIENT_LEASE_S,
            })
            job_marks.set_sender(conn, job["job_id"], steer_rules.sender(req.caller))
            if pick is not None and not job.get("reuses"):  # a rerun runs where it was kept
                picks.write(conn, job["job_id"], pick)
            if req.caller.role == DEVICE_ROLE and req.caller.name:
                transfers.mark_sent(conn, job["job_id"], req.caller.name)
        back = retired.brought_back(conn, job["job_id"])  # a retired project starts cold
        news = {**_news(conn, fields["project"], req.now), **same_work.sent(conn, req, job, changed)}
    # `detached` is echoed: a client must not leave a job behind that a coordinator too old to
    # know the flag would cancel 5 minutes later.
    return req.reply(MessageType.SUBMIT_OK, {"job_id": job["job_id"], "state": job["state"],
                                             "detached": job["detached"], **news,
                                             **({"on": job["pinned_worker"]}
                                                if job["pinned_worker"] else {}),
                                             **node_pick.echo(pick, picks.of(
                                                 conn, [job["job_id"]]).get(job["job_id"])),
                                             **({"rerun": again} if again else {}),
                                             **({"brought_back": back} if back else {}),
                                             **groups.echo(job), **git_files.echo(job),
                                             "dashboard": req.dashboard})


def _already(req: Request, conn: Any, job: dict[str, Any], fields: dict[str, Any],
             pick: dict[str, Any] | None) -> Message:
    """`submit` found the same job (reuse.py): no new job, and this one's id and result."""
    reuse.told(conn, [job] if job["state"] == JobState.FINISHED else [], req.now)
    return req.reply(MessageType.SUBMIT_OK, {
        "job_id": job["job_id"], "state": job["state"], "detached": fields["detached"],
        **node_pick.echo(pick),
        "already": result_body(job), **groups.echo(fields),
        **_news(conn, fields["project"], req.now),
        "dashboard": req.dashboard})


def _news(conn: Any, project: str, now: float) -> dict[str, Any]:
    """What a client from this project has to hear: questions waiting for an answer, and results
    of jobs that finished without it. Telling a result here is what marks it told."""
    limits = attendance.read_limits(conn)
    rows = st.select_jobs(conn, "project = ? AND state != ?", (project, JobState.FINISHED.value))
    finished = reuse.untold(conn, project)
    reuse.told(conn, finished, now)
    return {"questions": [{**job_dict(job), **found} for job in rows
                          if (found := attendance.fields(job, now, limits))],
            "finished_away": [result_body(job) for job in finished],
            "low_disks": workers.low_disks(conn, now), "heavy_nodes": storage.heavy(conn, now),
            "space_answers": setting_asks.news(conn, project, now),
            "node_version": get_version()}  # an agent is told when its own mulebox is older


def job_ok(req: Request) -> Message:
    """The agent says a long job is fine: the count towards stopping it starts over."""
    with req.store.write() as conn:
        job = st.require_job(conn, v.job_id(req.body))
        st.update_job(conn, job["job_id"], check_in_ok=attendance.answer(job, req.now))
        job = st.require_job(conn, job["job_id"])
    return req.reply(MessageType.STATUS_OK, status_body(job))


def status(req: Request) -> Message:
    if "seen" in req.body and req.caller.role == DEVICE_ROLE:  # a fetch's count (transfers.py)
        with req.store.write() as conn:
            transfers.seen(conn, v.job_id(req.body), req.caller.name, req.body["seen"], req.now)
    with req.store.read() as conn:
        job = run_limits.attach(conn, st.require_job(conn, v.job_id(req.body)))
        order = line.read(conn, req.now)
        place, why = order.position(job), order.explain(job)
        reason = waiting_for(conn, job, req.now, order)
        rows = steps.for_job(conn, job["job_id"])
        typical = usual.for_job(conn, job)
        failed = steps.failed_stage(conn, job)
        limits = attendance.read_limits(conn)
        machines_busy = running_ahead(conn, job)
        kept = rerun.status_fields(conn, job, req.now)
        moved = progress.for_job(conn, job, rows, req.now, typical)
        steered = steer_log.of(conn, job["job_id"])
        picked = {**picks.field(picks.of(conn, [job["job_id"]]), job["job_id"]),
                  **job_places.field(conn, job)}
        found = (start_estimate.for_line(conn, order, req.now, req.cluster_slots)
                 if place is not None else {})
        said_internet = internet.status_field(conn, job, req.now)
        light = light_words.field_of(conn, job)
        fetching = ahead.for_rows(conn, [job]).get(job["job_id"])
        moving = transfers.status_field(conn, job["job_id"], req.now)
    return req.reply(MessageType.STATUS_OK, {
        **start_estimate.field_of(found, job),
        **status_body(job, place, reason, steps=rows, usual=typical,
                      **usual.estimate(job, typical), **machines_busy, **failed, **why),
        **status_facts(job), **attendance.status_fields(job, rows, req.now, limits, moved, typical), **kept,
        **({"steered": steered} if steered else {}), **said_internet, **moving, **picked, **light,
        **({"ahead": fetching} if fetching else {}),
        "dashboard": req.dashboard})


def cancel(req: Request) -> Message:
    with req.store.write() as conn:
        before = st.require_job(conn, v.job_id(req.body))
        steer_rules.own(conn, req.caller, before, "cancel")
        if before["kind"] == upgrades.UPGRADE_KIND and before["state"] in st.ACTIVE_STATES:
            raise Conflict(f"{upgrades.what(before)} ({before['job_id']}) is under way; "
                           "stopping it halfway could leave the machine without mulebox. It "
                           "ends by itself")
        if before["kind"] == node_hold.HOLD_KIND:
            job = node_hold.release(conn, before, req.now, "cancelled")
        else:
            job = leases.cancel(conn, before, req.now)
        if before["state"] != JobState.FINISHED:
            steer_log.record(conn, before["job_id"], "cancel", origin(req.caller), req.now)
    if before["state"] != JobState.FINISHED and job["state"] == JobState.FINISHED:
        req.staging.remove_upload(job["job_id"])
    return req.reply(MessageType.STATUS_OK, status_body(  # `was`: common/cancel_lines.py
        job, cancel_requested=job["cancel_requested"], was=before["state"], kind=job["kind"]))


def heartbeat(req: Request) -> Message:
    lease = req.body.get("lease")
    if lease == "worker":
        return worker_api.heartbeat(req)
    if lease != "client":
        raise BadRequest("field 'lease' must be 'client' or 'worker'")
    job = leases.renew_client(req.store, v.job_id(req.body), req.now)
    return req.reply(MessageType.STATUS_OK, status_body(job))


def _queue_for_a_bar(req: Request) -> Message:
    """`queue` with `bar: true`: what a desktop's bar shows, in one reply (bar.py)."""
    away = bar.away_until(req.caller) if v.flag(req.body, "away") else None
    with req.store.read() as conn:
        said = bar.body(conn, req.now, caller=req.caller, client=v.text(req.body, "client", None),
                        cluster_slots=req.cluster_slots, dashboard=req.dashboard, away=away)
        return req.reply(MessageType.QUEUE_OK, {**said, **off.field()})


def queue_list(req: Request) -> Message:
    if v.flag(req.body, "bar"):
        return _queue_for_a_bar(req)
    limit = v.integer(req.body, "limit", queue.DEFAULT_FINISHED_LIMIT, 0, 1000)
    project = v.text(req.body, "news_for", None)
    with req.store.read() as conn:
        limits = attendance.read_limits(conn)
        order = line.read(conn, req.now)
        found = start_estimate.for_line(conn, order, req.now, req.cluster_slots)
        # Only for a person's view of the queue: a feedback scrub wants every name it can get.
        since = fresh_day.since(req.now) if v.flag(req.body, "fresh_day") else None
        moving = transfers.live(conn, req.now)
        listed = queue.listing(conn, limit, order, since)
        through = transfers.sent_through(conn, [job["job_id"] for job, _ in listed])
        picked = picks.of(conn, [job["job_id"] for job, _ in listed])
        light = light_words.for_rows(conn, [job for job, _ in listed])
        fetching = ahead.for_rows(conn, [job for job, _ in listed])
        rows = [{**job_dict(run_limits.attach(conn, job), pos,
                            waiting_for(conn, job, req.now, order)),
                 **running_ahead(conn, job), **attendance.fields(job, req.now, limits),
                 **order.explain(job), **start_estimate.field_of(found, job),
                 **transfers.fields(job["job_id"], moving, through),
                 **picks.field(picked, job["job_id"]),
                 **({"light": light[job["job_id"]]} if job["job_id"] in light else {}),
                 **({"ahead": fetching[job["job_id"]]} if job["job_id"] in fetching else {})}
                for job, pos in listed]
        github_waiting = gh_waiting.listing(conn, req.now)
    news: dict[str, Any] = {}
    if project:
        with req.store.write() as conn:
            news = _news(conn, project, req.now)
    return req.reply(MessageType.QUEUE_OK, {"jobs": rows, **news, "dashboard": req.dashboard,
                                            "github_waiting": github_waiting,
                                            **({"fresh_since": since} if since is not None else {}),
                                            **off.field()})


def project_list(req: Request) -> Message:
    show = v.text(req.body, "retired", None)  # `all` or `only`; without them by default
    if show not in (None, *projects.SHOWS):
        raise BadRequest(f"field 'retired' must be one of {', '.join(projects.SHOWS)}")
    with req.store.read() as conn:
        rows = projects.listing(conn, retired.names(conn), show)
    return req.reply(MessageType.PROJECTS_OK, {"projects": rows})


def machine_list(req: Request) -> Message:
    with req.store.read() as conn:
        rows = [workers.report(worker, req.now) for worker in workers.listing(conn)]
    return req.reply(MessageType.MACHINES_OK, {"version": get_version(), "workers": rows,
                                               "dashboard": req.dashboard,
                                               **_allowed_away(req.caller, req.dashboard)})


def _allowed_away(caller: Principal, dashboard: dict[str, Any] | None) -> dict[str, Any]:
    """What a device from away may do here, told to that device alone: it cannot read the
    gateway's table, which is the owner's at home (`mulebox remote status`, `doctor`). With the
    dashboard's address on the node's own screen, never its LAN one (remote_views.py)."""
    if caller.role != DEVICE_ROLE:
        return {}
    screen = dashboard_address.at_node(dashboard)
    return {"away": {"device": caller.name, "projects": sorted(caller.projects or ()),
                     "compose": sorted(caller.compose), **({"at_node": screen} if screen else {}),
                     **({"remote_page": True} if caller.remote_page else {}),
                     **({"asks": True} if caller.asks else {})}}


def drain(req: Request) -> Message:
    seconds = v.integer(req.body, "seconds", low=0, high=holds.MAX_DRAIN_S)
    if seconds == 0:
        holds.undrain(req.store)
        with req.store.write() as conn:
            pause_notes.drop(conn, "node", holds.EVERY_NODE)
        return req.reply(MessageType.DRAIN_OK, {"running": []})
    with req.store.write() as conn:  # the first ask keeps who; renewals while it waits do not
        if not holds.draining(conn, req.now):
            pause_notes.write(conn, "node", holds.EVERY_NODE, req.body.get("by"),
                              req.body.get("why"), req.now)
    return req.reply(MessageType.DRAIN_OK, {"running": holds.drain(req.store, req.now + seconds)})


def logs(req: Request) -> Message:
    offset = v.integer(req.body, "offset", low=0)
    with req.store.read() as conn:
        job = st.require_job(conn, v.job_id(req.body))
    return req.reply(MessageType.LOG_CHUNK, log_chunk_body(req.staging, job, offset))


def log_chunk_body(staging: Staging, job: dict[str, Any], offset: int) -> dict[str, Any]:
    """log_chunk body from `offset`: `data`, `next_offset`, and `eof` once the job is
    finished and no bytes follow. Pass a job read before the log, so a finished state
    means every log byte is already stored."""
    data = staging.read_log(job["job_id"], offset)
    next_offset = offset + len(data)
    eof = job["state"] == JobState.FINISHED and next_offset >= staging.log_size(job["job_id"])
    return {
        "job_id": job["job_id"], "offset": offset, "next_offset": next_offset,
        "data": data.decode("utf-8", errors="replace"), "eof": eof, "state": job["state"],
    }


_HANDLERS: dict[MessageType, Callable[[Request], Message]] = {
    MessageType.SUBMIT: submit,
    MessageType.STATUS: status,
    MessageType.PASSED: passed.handle,
    MessageType.GATE: gate_mode.handle,
    MessageType.JOIN: same_work.handle,
    MessageType.MIRRORS: image_sources.handle,
    MessageType.LIGHT: light_api.handle,
    MessageType.DATA: fresh_data.handle,
    MessageType.PLACEMENT: placement_api.handle,
    MessageType.NODE_PICK: node_pick.handle,
    MessageType.RETIRE: retire_api.handle,
    MessageType.GH_QUEUE: gh_queue.handle,
    MessageType.CANCEL: cancel,
    MessageType.JOB_OK: job_ok,
    MessageType.HEARTBEAT: heartbeat,
    MessageType.QUEUE: queue_list,
    MessageType.BOARD: board_api.board,
    MessageType.PROJECTS: project_list,
    MessageType.REACH: reach,
    MessageType.MACHINES: machine_list,
    MessageType.DRAIN: drain,
    MessageType.MACHINE: machine_api.machine,
    MessageType.NODE_SETTINGS: node_settings.request,
    MessageType.PROJECT_ORDER: project_orders.control,
    MessageType.ORDER_DONE: project_orders.done,
    MessageType.STORAGE: storage.read,
    MessageType.STORAGE_KEEP: storage.keep,
    MessageType.ASKS: asks_api.control,
    MessageType.PERMISSION: permission_api.handle,
    MessageType.JOB_CONTROL: job_control.control,
    MessageType.UPGRADE: upgrades.upgrade,
    MessageType.HOLD: node_hold.hold,
    MessageType.PROJECT_PAUSE: project_pause.control,
    MessageType.QUEUE_RULES: line_rules.control,
    MessageType.STATS: stats_api.summary,
    MessageType.HISTORY: history_api.history,
    MessageType.GROUP: groups.request,
    MessageType.USAGE: usage_api.usage,
    MessageType.LOGS: logs,
    MessageType.TAKE: taken.take,
    MessageType.TAKEN: taken.taken,
    MessageType.CLAIM: worker_api.claim,
    MessageType.AHEAD: ahead_api.ahead,
    MessageType.JOB_UPDATE: worker_api.job_update,
    MessageType.LOG_CHUNK: worker_api.log_chunk,
    MessageType.STEPS: worker_api.report_steps,
    MessageType.RESULT: worker_api.result,
    MessageType.RESERVE: runner_api.reserve,
    MessageType.ACQUIRE: runner_api.acquire,
    MessageType.RELEASE: runner_api.release,
    MessageType.RUNNER_JOBS: runner_api.runner_jobs,
}
