"""How jobs appear on the wire: queue_ok job dicts, status_ok and result bodies."""

from typing import Any

from mulebox.common import cancel_lines
from mulebox.common.protocol import JobState
from mulebox.coordinator import files, groups, holds, needs, off, workers
from mulebox.coordinator.store import ACTIVE_STATES

JOB_FIELDS = (
    "job_id", "project", "job", "branch", "client", "state", "outcome", "exit_code",
    "worker", "created_at", "started_at", "finished_at", "kind", "detached", "client_os",
)


PAUSED_REASON = "paused; for the owner: `mulebox resume <job>` lets it start"

STATUS_FIELDS = ("project", "job", "branch", "kind", "detached", "created_at", "started_at",
                 "finished_at", "log_size", "worker_version", "usage")


def job_dict(job: dict[str, Any], position: int | None = None,
             waiting: str | None = None) -> dict[str, Any]:
    """The public job dict (queue_ok entries, result body). `position` only when queued;
    `waiting_for` only when a queued job cannot start."""
    data = {name: job[name] for name in JOB_FIELDS}
    data["position"] = position if job["state"] == JobState.QUEUED else None
    if waiting:
        data["waiting_for"] = waiting
    if job["stop_reason"]:
        data["stop_reason"] = job["stop_reason"]
    data.update(controls(job))
    if job.get("ci_result"):  # how a GitHub job went, as its runner said (runners/diary.py)
        data["ci_result"] = job["ci_result"]
    if "runners" in (job.get("tests") or {}):  # the tests it ran (test_proof.py)
        data["tests"] = job["tests"]
    if job.get("kind") == "job" and job.get("pinned_worker"):
        data["on"] = job["pinned_worker"]  # sent with `--on`: that node only
    if job.get("group_id"):  # a shard of a sharded job (groups.py)
        data["group"] = job["group_id"]
    data.update(github_clock(job))
    return data


def github_clock(job: dict[str, Any]) -> dict[str, Any]:
    """A GitHub run waiting for a slot waits in its runner's hook, after the runner took the job,
    so GitHub's time limit counts the wait (M16.12): `github_clock`, with the run's own
    `timeout_min` when its hook could read it, else null. Nothing for any other job."""
    if job.get("kind") != "runner" or job.get("state") != JobState.QUEUED:
        return {}
    return {"github_clock": {"timeout_min": job.get("github_timeout_min")}}  # run_limits.attach


def controls(job: dict[str, Any]) -> dict[str, Any]:
    """The owner's controls on a job (job_control.py), only those that are on; `moved` is the
    side of a move by hand (front, before or after another job's place, line.py)."""
    found = {name: job[name] for name in ("paused", "boost", "priority") if job.get(name)}
    if job.get("pin_side"):
        found["moved"] = job["pin_side"]
    return found


def waiting_for(conn: Any, job: dict[str, Any], now: float, order: Any = None) -> str | None:
    """Why a queued agent job or upgrade cannot start yet (needs.py, upgrades.py), or a GitHub
    run on a paused machine; None for anything else. `order`: the line (line.py) when the caller read it already."""
    from mulebox.coordinator import upgrades  # upgrades -> views

    if job["state"] == JobState.QUEUED and job["kind"] == "hold":
        return off.reason() or (
            f"it takes {job['pinned_worker']} once "
            f"{'it is' if not job['hold_slots'] else 'its slots are'} free and nothing ahead "
            "in line could start there")
    if job["state"] == JobState.QUEUED and job["kind"] == "runner":
        row = next((w for w in workers.listing(conn) if w["worker"] == job["pinned_worker"]), None)
        return needs.paused_reason([row]) if row and row.get("draining") else None
    if job["state"] != JobState.QUEUED or job["kind"] not in ("job", upgrades.UPGRADE_KIND):
        return None
    if job["kind"] == upgrades.UPGRADE_KIND:
        verb = ("it restarts " + ", ".join(job["argv"][1:]) if job["job"] == upgrades.RESTART_JOB
                else "it installs")
        return (f"{verb} once the jobs running on {job['pinned_worker']} end; "
                "nothing new starts there meanwhile")
    if job.get("paused"):
        from mulebox.coordinator import pause_notes  # pause_notes needs nothing of this module
        note = pause_notes.read(conn, "job", job["job_id"])
        return (PAUSED_REASON if note is None else
                f"paused {pause_notes.describe(note)}; for the owner: "
                f"`mulebox resume {job['job_id']}` lets it start")
    from mulebox.coordinator import project_pause

    if (until := project_pause.paused(conn, now).get(job["project"])) is not None:
        from mulebox.coordinator import pause_notes
        return project_pause.reason(job["project"], until,
                                    pause_notes.read(conn, "project", job["project"]))
    if (why := off.reason()) is not None:
        return why
    if holds.draining(conn, now):
        return holds.DRAIN_REASON
    if (upgrade := upgrades.ahead_of(conn, job, now, order)) is not None:
        return (f"{upgrades.what(upgrade)} is ahead of it "
                f"({upgrade['job_id']})")
    from mulebox.coordinator import node_hold  # node_hold -> views

    if (held := node_hold.in_the_way(conn, job, now, order)) is not None:
        return held
    from mulebox.coordinator import far_nodes  # only the nodes its project may run on

    fleet = needs.fleet_for(far_nodes.for_project(conn, workers.listing(conn), job["project"]), job)
    reason = needs.waiting_for(fleet, job["needs"], now,
                               bool(job.get("pinned_worker")))
    if reason is None:
        from mulebox.coordinator import line, sizes  # sizes -> needs -> views

        reason = sizes.waiting(conn, job, fleet, now,
                               order or line.read(conn, now))
    if reason is None and job.get("reuses"):
        return (f"a rerun: it waits for {job['pinned_worker']}, which keeps the containers of "
                f"{job['reuses']}")
    if reason is None:
        from mulebox.coordinator import ahead  # ahead -> line

        reason = ahead.reason(conn, job)
    if reason is None and job["pinned_worker"]:
        return f"sent with --on {job['pinned_worker']}: it waits for that node alone"
    return reason


def running_ahead(conn: Any, job: dict[str, Any]) -> dict[str, Any]:
    """The jobs on the machines now, for a queued job: why it has not started when nothing is
    wrong, which `waiting_for` does not say, and `branch_busy`, the one holding this job's
    branch, which it waits for even with a free slot. Nothing for a job in any other state."""
    if job["state"] != JobState.QUEUED:
        return {}
    marks = ", ".join("?" for _ in ACTIVE_STATES)
    rows = conn.execute(f"SELECT job_id, project, branch, folder, kind FROM jobs "
                        f"WHERE state IN ({marks}) "
                        "ORDER BY seq", [state.value for state in ACTIVE_STATES]).fetchall()
    ahead: dict[str, Any] = {"running_ahead": [row["job_id"] for row in rows]}
    if holder := groups.held_by(job, groups.folders(dict(row) for row in rows)):
        ahead["branch_busy"] = holder
    return ahead


def placement(fleet: list[dict[str, Any]], job: dict[str, Any], now: float) -> dict[str, Any]:
    """Where a waiting agent job may go, for the dashboard's per-machine view.

    `needs`, `can_run_on` (workers whose capabilities cover them, online or not: the same
    test `queue.claim` makes) and `waiting_for` (needs.py) when a queued job cannot start
    now, with `held_by` when the nodes for it rest or hold back what it needs. Nothing is an assignment: the queue is one line, and the first capable worker with
    a free slot takes the job. Empty for anything else: a running job has its `worker`, a
    runner reservation its `pinned_worker`.
    """
    if job["kind"] != "job" or job["state"] not in (JobState.QUEUED, JobState.UPLOADING):
        return {}
    fleet = needs.fleet_for(fleet, job)
    out: dict[str, Any] = {"needs": job["needs"],
                           "can_run_on": [w["worker"] for w in needs.capable(fleet, job["needs"])]}
    reason = (needs.waiting_for(fleet, job["needs"], now, bool(job.get("pinned_worker")))
              if job["state"] == JobState.QUEUED else None)
    if reason:
        out["waiting_for"] = reason
        held = needs.held_by(fleet, job["needs"], now, bool(job.get("pinned_worker")))
        if held:
            out["held_by"] = held  # the dashboard points to those nodes' line in the strip
    return out


def status_body(job: dict[str, Any], position: int | None = None,
                waiting: str | None = None, **extra: Any) -> dict[str, Any]:
    """status_ok body: job_id, state, plus outcome/exit_code/duration_s when finished, position
    when queued, worker when active, and `waiting_for` when a queued job cannot start."""
    body: dict[str, Any] = {"job_id": job["job_id"], "state": job["state"]}
    if job["state"] == JobState.FINISHED:
        body["outcome"] = job["outcome"]
        body["exit_code"] = job["exit_code"]
        body["duration_s"] = job["duration_s"]
        if job["stop_reason"]:
            body["stop_reason"] = job["stop_reason"]
        if "runners" in (job.get("tests") or {}):
            body["tests"] = job["tests"]
    if job["state"] == JobState.QUEUED and position is not None:
        body["position"] = position
    body.update(github_clock(job))
    if job["state"] in ACTIVE_STATES:
        body["worker"] = job["worker"]
    if waiting:
        body["waiting_for"] = waiting
    body.update(controls(job))  # a worker pauses or boosts a running job from this
    body.update(files.status_fields(job))  # what it keeps for `mulebox fetch`
    body.update(extra)
    return body


def status_facts(job: dict[str, Any]) -> dict[str, Any]:
    """What a `status` reply adds, for someone who only has a job id: for a GitHub run also how
    it went on GitHub, and whether it was cancelled there (common/cancel_lines.py)."""
    found = {name: job[name] for name in STATUS_FIELDS}
    found.update(git_fields(job))
    if job.get("ci_result"):
        found["ci_result"] = job["ci_result"]
    return {**found, **cancel_lines.github_fields(job)}


def result_body(job: dict[str, Any], **extra: Any) -> dict[str, Any]:
    """The final `result` line of a watch stream: the job dict plus duration_s, the
    fingerprint, so `mulebox wait` can tell whether the result is stale, and `extra`."""
    return {**job_dict(job), **files.status_fields(job), "duration_s": job["duration_s"],
            "fingerprint": job["fingerprint"],
            "base_commit": job["base_commit"], **git_fields(job), **extra}


def git_fields(job: dict[str, Any]) -> dict[str, Any]:
    """`commit` (the commit the files were exactly, or "") and `tree`, when the client said."""
    scope = {"scope": job["scope"]} if job.get("scope") else {}
    if job.get("git_tree") is None:
        return scope
    return {**scope, "commit": job.get("git_commit") or "", "tree": job["git_tree"],
            "left_out": job.get("left_out") or 0}


RESERVATION_FIELDS = ("kind", "pinned_worker", "runner", "run_url", "workflow")


def reservation_dict(job: dict[str, Any], position: int | None = None) -> dict[str, Any]:
    """A runner_jobs entry: the public job dict plus the reservation fields."""
    return {**job_dict(job, position), **{name: job[name] for name in RESERVATION_FIELDS}}
