"""CLI for a job that is already there: `mulebox wait`, `events` and `status`.

Going away from these never cancels a job, and Ctrl-C only stops the waiting. `wait` and
`events` follow a job, and a job goes on without them; `status` only looks. `events` exits with the
job's exit code, `status` with 0: it answers a question and does not stand in for the job.
`status` with no job is about this machine (power/status.py).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from mulebox.client import (attention, events, fetch, gitinfo, json_end, node_where, report, shard_commands,
                            start_lines, summary, transfer_progress, usage_commands)
from mulebox.client.bar import commands as bar_commands
from mulebox.client.commands import connect, guarded, project_here
from mulebox.client.log_commands import note_expired_log
from mulebox.client.remote import request
from mulebox.client.submit import Streams, Watcher, stale_check
from mulebox.common import cancel_lines, status, steer_text
from mulebox.common.config import ConfigError
from mulebox.common.protocol import MessageType
from mulebox.common.usage import average_cores


def register(sub: argparse._SubParsersAction) -> None:
    wait = sub.add_parser("wait", help="wait for a job and return what an attached check would")
    wait.add_argument("job_id")
    json_end.add(wait)
    wait.set_defaults(func=guarded(_wait, notices=True, job=True))

    follow = sub.add_parser("events", help="follow a job's state changes as lines, without its log")
    follow.add_argument("--job", required=True, metavar="JOB_ID", dest="job_id")
    follow.add_argument("--json", action="store_true", help="one JSON object per line")
    follow.set_defaults(func=guarded(_events, notices=True, job=True))

    fine = sub.add_parser("ok", help="answer a job's question: it is fine, let it go on")
    fine.add_argument("job_id")
    json_end.add(fine)
    fine.set_defaults(func=guarded(_ok, job=True))

    state = sub.add_parser("status", help="this machine's mulebox and its node; with a job id that "
                           "job, with --bar the queue for a desktop's bar")
    state.add_argument("job_id", nargs="?")
    state.add_argument("--json", action="store_true", help="stable keys for tools")
    report.add_full(state)
    bar_commands.add_arguments(state)
    job, bar = guarded(_status, notices=True, job=True), guarded(bar_commands.run)
    state.set_defaults(func=lambda args: bar(args) if args.bar else job(args)
                       if args.job_id or bar_commands.used(args) else guarded(_machine)(args))


def _machine(args: argparse.Namespace) -> int:
    from mulebox.power import status as power_status  # a machine's parts load only for a machine

    return power_status.run(args)


def _ok(args: argparse.Namespace) -> int:
    connect().call(request(MessageType.JOB_OK, job_id=args.job_id))
    json_end.record(job_id=args.job_id)
    print(f"job {args.job_id} goes on; asked again after the next timeout_min")
    return 0


def _warn_if_stale(result: dict[str, Any], io: Streams) -> None:
    """As `check` does, when run from the job's project on the job's branch; elsewhere, such as
    another worktree of the project, there is nothing to compare: its files are another's."""
    fingerprint = result.get("fingerprint")
    try:
        project, root = project_here()
    except ConfigError:
        return
    sent_from = result.get("branch")
    if sent_from and gitinfo.branch(root) not in (sent_from, ""):
        return
    if fingerprint and project.project == result.get("project"):
        stale_check(root, project, fingerprint, io)


def _wait(args: argparse.Namespace) -> int:
    io = Streams()
    if shard_commands.is_group(args.job_id):
        return shard_commands.wait(connect(), args.job_id, io)
    watcher = Watcher(connect(), io)
    watcher.job_id = args.job_id
    try:
        result = watcher.attach()
    except KeyboardInterrupt:
        report.status(sys.stderr, f"stopped waiting; job {args.job_id} keeps running "
                      f"(`mulebox cancel {args.job_id}` stops it)")
        return report.EXIT_CANCELLED
    note_expired_log(watcher)
    _warn_if_stale(result, io)
    watcher.finish(result)
    return report.exit_code_for(result)


def _events(args: argparse.Namespace) -> int:
    stream = events.EventStream(connect(), Streams(),
                                events.as_json if args.json else events.as_text)
    stream.job_id = args.job_id
    try:
        return report.exit_code_for(stream.attach())
    except KeyboardInterrupt:
        return report.EXIT_CANCELLED


def _status_line(job_id: str, body: dict[str, Any]) -> str:
    if body.get("cancelled_by") == cancel_lines.GITHUB or cancel_lines.cancelled_on_github(body):
        return cancel_lines.github_cancel_line(job_id, body)
    if body.get("state") == status.FINISHED:
        return report.outcome_line(job_id, body)
    return f"job {job_id}: {report.state_line(body) or body.get('state')}"


def _usage_lines(body: dict[str, Any]) -> list[str]:
    """What the run used so far, once it has started; an older coordinator says nothing."""
    if "usage" not in body or not body.get("started_at"):
        return []
    done = body.get("duration_s")
    ran = done if done is not None else time.time() - body["started_at"]
    return [f"  usage: {usage_commands.peaks_line(body['usage'], average_cores(body['usage'], ran))}"]


def _internet_lines(body: dict[str, Any]) -> list[str]:
    """Its node, or the nodes it may go to, not reaching the internet (M33.16); an older
    coordinator says nothing."""
    return [f"  internet: {line}" for line in body.get("internet") or ()]


def _transfer_lines(body: dict[str, Any]) -> list[str]:
    """A transfer through the relay moving or just ended, as the node counts it (M27.21)."""
    said = transfer_progress.node_line(body.get("transfer"))
    return [f"  transfer: {said}"] if said else []


def _pick_line(body: dict[str, Any]) -> list[str]:
    return [said for said in (node_where.text(body), node_where.placed(body)) if said]


def _brief(job_id: str, body: dict[str, Any]) -> list[str]:
    """What a program or an agent reads (report.brief): the state, what it needs an answer or a
    look for, and where a failure is told; no stage rows, usage or dashboard address."""
    lines = [_status_line(job_id, body)]
    if body.get("state") == status.FINISHED:
        if summary.wanted(body):
            stage = f"failed stage: {body['stage']}; " if body.get("stage") else ""
            lines.append(f"  {stage}why: mulebox logs {job_id} --summary")
        return [*lines, *_pick_line(body)] + [f"  {line}" for line in fetch.kept_lines(job_id, body)]
    return [*lines, *report.place_lines(body), *_pick_line(body), *start_lines.estimate_lines(body),
            *report.clock_lines(body, time.time()), *report.usual_line(body),
            *attention.status_lines(body), *steer_text.job_lines(body), *_internet_lines(body),
            *_transfer_lines(body)]


def _status(args: argparse.Namespace) -> int:
    bar_commands.check(args)
    if shard_commands.is_group(args.job_id):
        return shard_commands.status(connect(), args.job_id, args.json, sys.stdout)
    body = connect().call(request(MessageType.STATUS, job_id=args.job_id)).body
    if args.json:
        print(json.dumps(status.row(body, time.time()), indent=2, sort_keys=True))
    elif report.brief(args, sys.stdout):
        print("\n".join(_brief(args.job_id, body)))
        return 0
    else:
        print("\n".join([_status_line(args.job_id, body), *report.place_lines(body),
                         *_pick_line(body),
                         *start_lines.estimate_lines(body), *report.clock_lines(body, time.time()),
                         *report.stage_lines(body, time.time()),
                         *attention.status_lines(body), *_usage_lines(body),
                         *steer_text.job_lines(body), *_internet_lines(body),
                         *_transfer_lines(body)]))
    report.dashboard_hint(sys.stderr, body, args.job_id)
    return 0
