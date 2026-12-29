"""GitHub Actions job hooks: hold a mulebox build slot for the length of a runner job.

`started` (ACTIONS_RUNNER_HOOK_JOB_STARTED) runs after the guard (guard.py `admit`, called first
by the CLI) has let the job in. It sends `reserve`, stores the job id in the
runner folder, then sends `acquire` every 2 s until the slot is granted, printing the
queue position at most every 30 s. It gives up after MULEBOX_HOOK_TIMEOUT_MIN minutes
(default 120): it cancels the reservation and exits 1, which fails the GitHub job. GitHub tells
the runner, never the hook, when it cancels a waiting run, so the hook reads that in the
runner's diary (cancel_watch.py) and leaves the line at once (`hook.cancelled`); and as it
reserves it ends a reservation an earlier job left in the runner's file (hook_leave.py, M16.15).

Both give the runner's workspace back to its user (workspace_repair.py): `started` once the slot
is granted, before the checkout, and `completed` before it releases the slot, whatever the job's
result, so a run cancelled on GitHub leaves no root-owned files for the next checkout. The
started hook records the run's start once its slot is granted and its repair is done, closing at
its own start a run before whose completed hook never ran; the completed hook records the end
(run_window.py), so only containers of a run are ever removed. If a helper giving files back may
still be changing them (hook_workspace.py), the started hook fails the job (exit 1) rather
than let the checkout run beside it, releasing its slot first (the hook script then kills
Runner.Worker). Its repair has 60 s at most. The release says how long ago the run ended
(`ended_s_ago`), so the time the repair took is not counted as the run's.

`completed` (ACTIONS_RUNNER_HOOK_JOB_COMPLETED) sends `release` with the job's result and removes
the file. GitHub does not give the hook that result, so it is read from the runner's diary
(diary.py), with the step that failed and GitHub's message on it as `ci_result`. It
always exits 0: a release that did not get through is cleaned up by the worker's
supervision (supervise.py).

Both talk to the coordinator through a worker `CoordinatorLink`. The wait loop takes its
clock and sleep as arguments so tests run it without waiting.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TextIO

from mulebox.common import error_report, gh_clock
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import JobState, Message, MessageType, Outcome
from mulebox.runners import (
    cancel_watch,
    diary,
    hook_leave,
    hook_workspace,
    jit_files,
    job_timeout,
    layout,
    reservation_file,
    run_window,
    runner_size,
    workspace_repair,
)
from mulebox.runners.diary import JobResult
from mulebox.worker.docker import Docker
from mulebox.worker.link import CoordinatorLink, LinkError, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.hooks")
POLL_S = 2.0
NOTICE_S = 30.0
DEFAULT_TIMEOUT_MIN = 120
TIMEOUT_ENV = "MULEBOX_HOOK_TIMEOUT_MIN"
_STATUS_OUTCOMES = {"success": Outcome.PASSED, "cancelled": Outcome.CANCELLED}


class HookError(MuleboxError):
    """The hook cannot do its job (missing environment, refused request)."""

    error_code = "hook.failed"  # common/error_codes.py


# Set by the node for an isolated runner's job only, never read from a job: the jobs of one
# matrix share their run, attempt, job name and the runner's name, so the derived key would
# give the second the first's reservation. A one-job runner's name is new for every job.
KEY_ENV = "MULEBOX_RESERVATION_KEY"

@dataclass(frozen=True)
class GitHubJob:
    repository: str
    run_id: str
    run_attempt: str
    job: str
    runner: str
    branch: str | None = None
    run_url: str | None = None
    key: str | None = None  # an isolated runner's own (place_bridge.KEY_ENV), else derived
    workflow: str | None = None  # GITHUB_WORKFLOW, for the order rules' `workflows`

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> GitHubJob:
        names = ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB",
                 "RUNNER_NAME")
        missing = [name for name in names if not env.get(name)]
        if missing:
            raise HookError(f"missing environment variable(s): {', '.join(missing)}; "
                            "is this running as a GitHub Actions runner hook?")
        server = env.get("GITHUB_SERVER_URL")
        run_url = (f"{server.rstrip('/')}/{env['GITHUB_REPOSITORY']}/actions/runs/"
                   f"{env['GITHUB_RUN_ID']}") if server else None
        return cls(env["GITHUB_REPOSITORY"], env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"],
                   env["GITHUB_JOB"], env["RUNNER_NAME"], env.get("GITHUB_REF_NAME") or None,
                   run_url, env.get(KEY_ENV) or None, env.get("GITHUB_WORKFLOW") or None)


def timeout_minutes(env: Mapping[str, str]) -> float:
    raw = env.get(TIMEOUT_ENV)
    if not raw:
        return DEFAULT_TIMEOUT_MIN
    try:
        value = float(raw)
    except ValueError:
        raise HookError(f"{TIMEOUT_ENV} must be a number of minutes, got {raw!r}") from None
    if value <= 0:
        raise HookError(f"{TIMEOUT_ENV} must be positive, got {raw!r}")
    return value


def outcome_from_status(status: str | None) -> Outcome:
    """GITHUB_JOB_STATUS -> outcome. Unset: passed (the runner reached its completed hook);
    any other value than success/cancelled: failed."""
    if not status:
        return Outcome.PASSED
    return _STATUS_OUTCOMES.get(status.strip().lower(), Outcome.FAILED)


def job_result(env: Mapping[str, str], paths: NodePaths, runner: str) -> JobResult | None:
    """The job's result: GITHUB_JOB_STATUS if GitHub ever sets it, else the runner's diary;
    None when neither says (the release then says passed, as it always did)."""
    if env.get("GITHUB_JOB_STATUS"):
        return JobResult(outcome_from_status(env["GITHUB_JOB_STATUS"]))
    try:
        return diary.read_result(reservation_file.runner_dir(paths, runner))
    except MuleboxError:
        return None


def _say(out: TextIO, text: str) -> None:
    print(f"mulebox: {text}", file=out, flush=True)


def _says(out: TextIO) -> Callable[[str], None]:
    return lambda text: _say(out, text)


def _refused(reply: Message) -> bool:
    return reply.type is MessageType.ERROR


def _failed(out: TextIO, problem: BaseException | str, code: str = "hook.failed",
            fix: str | None = None) -> int:
    """Tell a hook's failure in the job's log on GitHub, with its code and fix, and give 1."""
    found = error_report.failure(MuleboxError(str(problem), error_code=getattr(
        problem, "error_code", None) or code, fix=fix or getattr(problem, "fix", None)), 1, code)
    return error_report.tell(found, out)


def _refusal(out: TextIO, what: str, reply: Message) -> int:
    """The coordinator refused: its own code and fix from 1.44, else the hook's."""
    said = reply.body.get("error_code")
    return _failed(out, f"the coordinator refused the {what}: {reply.body.get('message')}",
                   said if isinstance(said, str) else "hook.refused", reply.body.get("fix"))


def started(env: Mapping[str, str], worker: str, link: CoordinatorLink, paths: NodePaths, *,
            clock: Callable[[], float] = time.monotonic,
            sleep: Callable[[float], None] = time.sleep, out: TextIO | None = None,
            docker: Docker | None = None) -> int:
    """Reserve a slot on `worker` and wait until it is granted; return the exit code."""
    out = out or sys.stdout
    try:
        gh = GitHubJob.from_env(env)
        minutes = timeout_minutes(env)
        deadline = clock() + minutes * 60
        reservation_file.runner_dir(paths, gh.runner)
    except MuleboxError as exc:
        return _failed(out, f"cannot reserve a build slot: {exc}")
    hook_workspace.mark(run_window.close_open, paths, gh.runner)  # a run before whose end never came
    watch = cancel_watch.CancelWatch(reservation_file.runner_dir(paths, gh.runner))
    limit = job_timeout.read(env, paths)  # GitHub's own limit, which counts the wait (M16.12)
    reserve = request(MessageType.RESERVE, worker=worker, repository=gh.repository,
                      job=gh.job, run_id=gh.run_id, run_attempt=gh.run_attempt,
                      runner=gh.runner, branch=gh.branch, run_url=gh.run_url,
                      **({"idempotency_key": gh.key} if gh.key else {}),
                      **({"workflow": gh.workflow} if gh.workflow else {}),
                      **({"grant": grant} if (grant := jit_files.grant_of(  # M16.12
                          reservation_file.runner_dir(paths, gh.runner))) else {}),
                      **({"github_timeout_min": max(1, round(limit))} if limit else {}),
                      **({"size": size} if (size := runner_size.of(
                          reservation_file.runner_dir(paths, gh.runner))) else {}))
    # No idempotency_key: the coordinator derives it from the run, so a retried hook
    # finds its reservation (reservations.default_key).
    job_id: str | None = None
    noticed_at: float | None = None
    filed = False  # the reservation file names this job, an earlier one's row ended first
    while True:
        try:
            if job_id is None:
                reply = link.call(reserve)
                if _refused(reply) and reply.body.get("error_code") == "node.off":
                    raise LinkError(str(reply.body.get("message")))  # its owner turns it on again
                if _refused(reply):
                    return _refusal(out, "reservation", reply)
                job_id = reply.body["job_id"]
            if not filed:  # a lost link retries this before the file forgets the earlier job
                hook_leave.give_up_earlier(link, paths, gh.runner, job_id, _says(out))
                reservation_file.write(paths, gh.runner, job_id)
                filed = True
            reply = link.call(request(MessageType.ACQUIRE, job_id=job_id))
        except LinkError as exc:
            LOG.warning("coordinator unreachable, retrying: %s", exc)
            if job_id is None and noticed_at is None:
                _say(out, f"no build slot can be asked for yet, waiting: {exc}")
                noticed_at = clock()
            reply = None
        except (MuleboxError, OSError) as exc:
            return _failed(out, f"cannot reserve a build slot: {exc}")
        if reply is not None:
            if _refused(reply):
                return _refusal(out, "slot", reply)
            state = reply.body.get("state")
            if state != JobState.FINISHED and watch.cancelled():  # also with a slot just granted
                _failed(out, "GitHub cancelled the run while it waited for a build slot; "
                             "its place in line is given up", "hook.cancelled")
                hook_leave.let_go(link, paths, gh.runner, job_id, Outcome.CANCELLED)
                return layout.CANCELLED_EXIT
            if state == JobState.RUNNING:
                _say(out, f"build slot granted ({job_id})")
                budget = max(0.0, min(workspace_repair.START_BUDGET_S, deadline - clock()))
                if not hook_workspace.repair(paths, gh.runner, worker, _says(out), docker, budget):  # before checkout
                    code = _failed(out, "the runner's workspace is not ready for the checkout",
                                   fix=hook_workspace.HELPER_FIX)
                    hook_leave.let_go(link, paths, gh.runner, job_id, Outcome.FAILED)  # no completed hook
                    return code

                hook_workspace.mark(run_window.begin, paths, gh.runner, gh.run_id)  # the run starts now
                return 0
            if state == JobState.FINISHED:
                return _failed(out, f"reservation {job_id} ended ({reply.body.get('outcome')}) "
                                    "before it got a slot", "hook.ended")
            now = clock()
            if noticed_at is None:
                _say(out, gh_clock.hook_line(limit))
            if noticed_at is None or now - noticed_at >= NOTICE_S:
                _say(out, f"waiting for a build slot (position {reply.body.get('position')})")
                noticed_at = now
        if clock() >= deadline:
            _give_up(link, paths, gh.runner, job_id, minutes, out)
            return 1
        sleep(POLL_S)


def _give_up(link: CoordinatorLink, paths: NodePaths, runner: str, job_id: str | None,
             minutes: float, out: TextIO) -> None:
    _failed(out, f"gave up waiting for a build slot after {minutes:g} minutes ({TIMEOUT_ENV})",
            "hook.timeout")
    if job_id is not None:
        hook_leave.let_go(link, paths, runner, job_id, Outcome.CANCELLED)


def completed(env: Mapping[str, str], link: CoordinatorLink, paths: NodePaths, *,
              out: TextIO | None = None, worker: str = "",
              docker: Docker | None = None) -> int:
    """Give the workspace back, release the runner's reservation and remove its file. Always
    returns 0."""
    out = out or sys.stdout
    began = time.monotonic()  # the run ended here: what follows is mulebox's, not the run's
    runner = env.get("RUNNER_NAME")
    if runner:  # while the slot is still held, so mulebox's log of the run says it too
        hook_workspace.mark(run_window.end, paths, runner)
        hook_workspace.repair(paths, runner, worker, _says(out), docker)
    try:
        job_id = reservation_file.read(paths, runner) if runner else None
    except (MuleboxError, OSError) as exc:
        LOG.warning("cannot read the reservation file: %s", exc)
        job_id = None
    if job_id is None:
        _say(out, "no build slot reservation to release")
        return 0
    result = job_result(env, paths, runner)
    outcome = result.outcome if result else Outcome.PASSED
    known = {"ci_result": result.fields()} if result else {}
    try:
        reply = link.call(request(MessageType.RELEASE, job_id=job_id, outcome=outcome.value,
                                  ended_s_ago=round(time.monotonic() - began, 3), **known))
        if _refused(reply):
            LOG.warning("release of %s refused: %s", job_id, reply.body.get("message"))
        else:
            _say(out, f"build slot released ({job_id}, {outcome.value})")
    except MuleboxError as exc:
        LOG.warning("release of %s failed (supervision will release it): %s", job_id, exc)
    try:
        reservation_file.remove(paths, runner)
    except (MuleboxError, OSError) as exc:
        LOG.warning("cannot remove the reservation file: %s", exc)
    return 0
