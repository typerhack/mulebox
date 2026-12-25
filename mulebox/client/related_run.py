"""`mulebox check <job>` for a job that narrows another: the tests a change touches, or the full
job when in doubt (M34.2, design.md, Testing only what changed; the rules: related.py).

A related run is marked `scope: related` on the node: it posts no GitHub status, is never given
back as a result, never sets the test-count baseline, and is never a pass of the full job. A
node that does not keep the mark (no echo of `scope`) gets no narrowed job: the job is cancelled
before its upload, and the full job runs instead, as a narrowed run under no mark could pass for
more than it is. A project set to standard CI (gate_mode.py) runs the full job every time.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import full_runs, gitinfo, json_end, node_where, related, report
from mulebox.client.remote import CoordinatorError, request
from mulebox.client.submit import run_job
from mulebox.common.config_jobs import JobOptions
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType
from mulebox.common.related_jobs import SCOPE

NOT_WITH = ("shard", "from_stage", "fewer_tests")


def standard(project: str, connect: Callable[..., Any]) -> bool:
    """Whether the project is set to standard, so every check runs in full (gate_mode.py). A
    node too old to say, or one that cannot answer, leaves related runs on."""
    try:
        reply = connect().call(request(MessageType.GATE, project=project))
    except MuleboxError:
        return False
    return reply.body.get("mode") == "standard"


def last_full(project: str, job: str, root: Path, connect: Callable[..., Any]
              ) -> full_runs.FullRun | None:
    """The branch's last full run that tested its files, from this machine's records."""
    remote: list[Any] = []  # one link, and none when there is no record

    def ask(job_id: str) -> dict[str, Any]:
        if not remote:
            remote.append(connect())
        return remote[0].call(request(MessageType.STATUS, job_id=job_id)).body

    return full_runs.latest(project, job, gitinfo.branch(root), ask)


def check(args: argparse.Namespace, project: Any, root: Path, options: JobOptions,
          full: Callable[[], int], connect: Callable[..., Any]) -> int:
    name, err = args.job, sys.stderr
    for flag in NOT_WITH:
        if getattr(args, flag, None):
            report.status(err, f"--{flag.replace('_', '-')} is for the full job; running "
                               f"`{options.narrows}` in full")
            return full()
    if standard(project.project, connect):
        report.status(err, f"running the full `{options.narrows}` instead of `{name}`: the "
                           "project is set to standard (`mulebox gate status`)")
        json_end.record(related={"full": True, "why": "standard"})
        return full()
    last = last_full(project.project, options.narrows, root, connect)
    if last is not None:
        change = related.since_run(root, last.files, project.exclude, project.ignore_changes,
                                   options.full_when, project.compose)
        since = f"the full {options.narrows} {last.job_id}, which "
        since += "passed" if last.passed else "failed"
        json_end.record(since={"job_id": last.job_id, "passed": last.passed})
    else:
        change = related.changes(root, project.exclude, options.full_when, project.compose,
                                 options.base)
        since = f"`{options.base}`" if options.base else "the default branch"
    if change.full_why is not None:
        report.status(err, f"running the full `{options.narrows}` instead of `{name}`: "
                           f"{change.full_why}")
        json_end.record(related={"full": True, "why": change.full_why})
        return full()
    if not change.files:
        report.status(err, f"`{name}`: no file changed since {since}, so no test "
                           f"to pick; nothing was run (`mulebox check {options.narrows}` runs "
                           "them all)")
        json_end.record(related={"files": 0, "ran": False})
        return 0
    report.status(err, f"`{name}`: {len(change.files)} changed "
                       f"{'file' if len(change.files) == 1 else 'files'} since {since}; a "
                       f"related run is never "
                       f"a pass of `{options.narrows}`, and posts no GitHub status")
    json_end.record(related={"files": len(change.files), "ran": True})
    narrowed = dataclasses.replace(project, jobs={
        **project.jobs, name: related.command(project.jobs[name], change.files)})
    try:
        return run_job(narrowed, name, root, connect(code=args.code), detach=args.detach,
                       again=True, where=node_where.fields(args), keep=tuple(args.keep),
                       extra={"scope": SCOPE, "narrows": options.narrows})
    except CoordinatorError as exc:
        if exc.error_code != "node.too_old":
            raise
        report.status(err, f"the node's mulebox does not keep related runs apart; running the "
                           f"full `{options.narrows}` instead")
        return full()
