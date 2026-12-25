"""CLI subcommands of the client package (docs/interfaces-m1.md, CLI).

Exit codes for client failures: 2 usage/config error, 3 node unreachable,
4 protocol/remote error, 5 job could not start, 76 stopped as stuck with no answer from the agent,
130 Ctrl-C. Job failures return the job's own exit code.
A node that cannot be reached is reported as such; mulebox never runs the job
anywhere else instead.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from mulebox.client import (
    code_arg,
    contract,
    github_status,
    github_waiting_lines,
    json_end,
    node_here,
    queue_view,
    related_run,
    node_where,
    report,
    rerun_lines,
    shards,
    skill_install,
    take_back,
    tui,
)
from mulebox.client.guard import Handler, UsageError, fail, guarded  # noqa: F401 - shared
from mulebox.client.remote import CoordinatorError, Remote, request
from mulebox.client.submit import run_job
from mulebox.common import cancel_lines
from mulebox.common.config import (
    ProjectConfig,
    ProjectNotFound,
    find_project_config,
    load_client_config,
    load_project_config,
)
from mulebox.common.config_jobs import BARE
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType
from mulebox.version import get_version

QUEUE_LIMIT = 20
def register(sub: argparse._SubParsersAction) -> None:
    """Add this package's subcommands. Each sets func=handler(args) -> int."""
    check = sub.add_parser("check", help="run a job from .mulebox.yml on a node")
    check.add_argument("job", nargs="?", default="check", help="job name (default: check)")
    check.add_argument("--detach", action="store_true",
                       help="print the job id once it is queued and leave it running")
    check.add_argument("--again", action="store_true",
                       help="run even if these exact files were already tested")
    check.add_argument("--fewer-tests", metavar="REASON",
                       help="let this run pass with fewer tests than the last pass, because tests "
                            "were removed on purpose; the reason is kept with the job")
    check.add_argument("--shard", metavar="NAME",
                       help="run one shard of a sharded job alone, as a job named <job>:<NAME>")
    node_where.add(check)
    _code(check)
    _from_stage(check)
    _keep(check)
    json_end.add(check)
    check.set_defaults(func=guarded(_check))

    warm = sub.add_parser("warm", help="prepare a job ahead of time: toolchains, images, caches, "
                          "install; no command")
    warm.add_argument("job", nargs="?", default="check", help="job name (default: check)")
    warm.add_argument("--detach", action="store_true",
                      help="print the job id once it is queued and leave it running")
    node_where.add(warm)
    warm.set_defaults(func=guarded(_warm, notices=True))

    run = sub.add_parser("run", help="run an ad-hoc command on a node")
    run.add_argument("--detach", action="store_true",
                     help="print the job id once it is queued and leave it running")
    run.add_argument("--in", dest="service", metavar="SERVICE",
                     help="run it inside this compose service")
    run.add_argument("--bare", action="store_true",
                     help="the command alone: no containers, install or setup")
    run.add_argument("--take", action="append", default=[], metavar="PATH",
                     help="once the command passed, copy this file back into the project "
                          "(repeat for more), e.g. --take api/composer.lock")
    node_where.add(run)
    _code(run)
    _from_stage(run)
    _keep(run)
    json_end.add(run)
    run.add_argument("argv", nargs=argparse.REMAINDER, help="-- command and arguments")
    run.set_defaults(func=guarded(_run))

    queue = sub.add_parser("queue", help="list running, waiting and recent jobs")
    queue.add_argument("--watch", action="store_true", help="full-screen live view")
    queue.add_argument("--json", action="store_true",
                       help="the coordinator's reply as JSON: every job with its place and reason")
    queue.set_defaults(func=guarded(_queue))

    known = sub.add_parser("projects", help="list every project that has run here")
    known.add_argument("--json", action="store_true", help="stable keys for tools")
    shown = known.add_mutually_exclusive_group()
    shown.add_argument("--retired", action="store_const", const="only", dest="retired",
                       help="only the retired projects (mulebox project retire)")
    shown.add_argument("--all", action="store_const", const="all", dest="retired",
                       help="retired projects too, marked")
    known.set_defaults(func=guarded(_projects, notices=True))

    cancel = sub.add_parser("cancel", help="cancel a job")
    cancel.add_argument("job_id")
    json_end.add(cancel)
    cancel.set_defaults(func=guarded(_cancel, notices=True))

    terms = sub.add_parser("contract", help="print how to work in this project through "
                           "mulebox, for agents")
    terms.add_argument("--json", action="store_true", help="stable keys for tools")
    terms.set_defaults(func=guarded(_contract))


def _code(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--code", metavar="CODE|-",
                        help="away from home, for a project this dev machine may not use from "
                             "away yet: a code from the user's authenticator app, which adds it "
                             "(asked once a project); `-` reads it from stdin")


def _keep(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--keep", action="append", default=[], metavar="PATH",
                        help="keep this file, folder or pattern for `mulebox fetch`, on any "
                             "outcome, beside the job's own `keep:` (repeat for more)")


def _from_stage(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--from-stage", choices=rerun_lines.STAGES, metavar="STAGE",
                        help="rerun the last failed job of this name and branch from STAGE "
                             "(install, setup or command) in the containers its node kept, "
                             "skipping images, services and the stages before; runs from the "
                             "start when nothing is kept")


def project_here() -> tuple[ProjectConfig, Path]:
    path = find_project_config(Path.cwd())
    return load_project_config(path), path.parent


def connect(owner: bool = False, code: str | None = None, on_node: bool = False) -> Remote:
    """The coordinator; `owner` for the owner's requests, over the user's own ssh login even
    where this dev machine has a device key (client/remote.py). `code`: the one a submit from
    away carries to add its project (`--code`). `on_node`: also from a node's own desktop, whose
    icon runs the command (node_here.py)."""
    remote = Remote(node_here.steering_config() if on_node else load_client_config(), owner=owner)
    remote.project_code = code_arg.read(code)
    return remote


def _contract(args: argparse.Namespace) -> int:
    try:
        config = project_here()[0]
    except ProjectNotFound:
        config = None
    terms = contract.build(config, get_version())
    if stale := skill_install.stale_here():
        report.status(sys.stderr, stale)
    sys.stdout.write(json.dumps(terms, indent=2) + "\n" if args.json
                     else contract.render(terms))
    return 0


def _named_job(name: str) -> tuple[ProjectConfig, Path]:
    project, root = project_here()
    if name not in project.jobs:
        names = ", ".join(sorted(project.jobs))
        raise UsageError(f"no job {name!r} in .mulebox.yml (jobs: {names})")
    return project, root


def _check(args: argparse.Namespace) -> int:
    project, root = _named_job(args.job)
    narrowing = project.job_options.get(args.job)
    if narrowing is not None and narrowing.narrows is not None:
        return related_run.check(args, project, root, narrowing,
                                 lambda: _full_check(args, project, root, narrowing.narrows),
                                 connect)
    return _full_check(args, project, root, args.job)


def _full_check(args: argparse.Namespace, project: Any, root: Path, job: str) -> int:
    name, extra = job, {}
    if args.shard:
        try:
            project, name, extra = shards.alone(project, job, args.shard)
        except ValueError as exc:
            raise UsageError(str(exc)) from None
    elif shards.of(project, name):
        if args.from_stage:
            raise UsageError("--from-stage reruns one job; for a shard: --shard <name> --from-stage")
        return github_status.around(
            project, root, name, args.detach, sys.stderr,
            lambda: shards.run(project, name, root, connect(code=args.code), detach=args.detach,
                               again=args.again, where=node_where.fields(args), fewer_tests=args.fewer_tests,
                               keep=tuple(args.keep)))
    return github_status.around(
        project, root, name, args.detach, sys.stderr,
        lambda: run_job(project, name, root, connect(code=args.code), detach=args.detach,
                        again=args.again,
                        where=node_where.fields(args), fewer_tests=args.fewer_tests, from_stage=args.from_stage,
                        keep=tuple(args.keep), extra=extra),
        rerun=bool(args.from_stage))


def _warm(args: argparse.Namespace) -> int:
    project, root = _named_job(args.job)
    return run_job(project, args.job, root, connect(), detach=args.detach, warm=True, where=node_where.fields(args))


def _run(args: argparse.Namespace) -> int:
    argv = list(args.argv)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        raise UsageError("nothing to run; use `mulebox run -- <command> [args...]`")
    project, root = project_here()
    if args.service:
        if args.bare:
            raise UsageError("--in runs in a service, which --bare does not start")
        if not project.compose:
            raise UsageError("--in needs `compose:` in .mulebox.yml")
        argv = ["docker", "compose", "exec", "-T", args.service, *argv]
    if args.take and args.detach:
        raise UsageError("--take brings files back at the end, so it waits; drop --detach")
    try:
        take = take_back.check(args.take, project.exclude)
    except ValueError as exc:
        raise UsageError(str(exc)) from None
    return run_job(project, argv, root, connect(code=args.code), detach=args.detach,
                   options=BARE if args.bare else None, take=take, where=node_where.fields(args),
                   from_stage=args.from_stage, keep=tuple(args.keep))


def _queue(args: argparse.Namespace) -> int:
    remote = connect()
    latest: dict[str, Any] = {}

    def fetch() -> list[dict]:
        reply = remote.call(request(MessageType.QUEUE, limit=QUEUE_LIMIT, fresh_day=True))
        latest.clear()  # `fresh_since` goes at midnight
        latest.update(reply.body)
        jobs = reply.body.get("jobs")
        if not isinstance(jobs, list):
            raise CoordinatorError("the queue reply has no job list")
        return [j for j in jobs if isinstance(j, dict)]

    if args.json:
        fetch()
        print(json.dumps(latest, sort_keys=True))
        return 0
    def fresh() -> bool:  # only today's finished jobs (coordinator/fresh_day.py)
        return latest.get("fresh_since") is not None

    if args.watch:
        return tui.watch(fetch, remote.target, fresh=fresh)
    tui.show_once(fetch, sys.stdout, fresh=fresh)
    if github := github_waiting_lines.render(latest.get("github_waiting"), time.time()):
        sys.stdout.write("\n".join(github) + "\n")
    report.dashboard_hint(sys.stderr, latest)
    return 0


def _with_folders(remote: Remote, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`rows` with each project's folder and size; the job history alone from an older machine."""
    try:
        folders = json.loads(remote.project_home("list", "--json").stdout)
    except (MuleboxError, ValueError):
        return rows
    known = {row["project"]: row for row in folders}
    return [{**row, **{k: v for k, v in known.get(row["project"], {}).items() if k != "project"}}
            for row in rows]


def _projects(args: argparse.Namespace) -> int:
    remote = connect()
    if getattr(args, "retired", None) == "only":  # each retirement, with its nodes' cleanup
        from mulebox.client import retire_commands  # it imports this module
        return retire_commands.listing(args)
    asked = {"retired": args.retired} if getattr(args, "retired", None) else {}
    rows = remote.call(request(MessageType.PROJECTS, **asked)).body.get("projects")
    if not isinstance(rows, list):
        raise CoordinatorError("the projects reply has no project list")
    rows = _with_folders(remote, rows)
    if args.json:
        sys.stdout.write(json.dumps(rows, indent=2) + "\n")
    else:
        sys.stdout.write("\n".join(queue_view.render_projects(rows)) + "\n")
    return 0


def _cancel(args: argparse.Namespace) -> int:
    from mulebox.client import shard_commands  # shard_commands -> submit -> commands

    if shard_commands.is_group(args.job_id):
        return shard_commands.cancel(connect(), args.job_id, sys.stderr)
    reply = connect().call(request(MessageType.CANCEL, job_id=args.job_id))
    state = reply.body.get("state", "unknown")
    json_end.record(job_id=args.job_id, state=state, was=reply.body.get("was"))
    report.status(sys.stderr, cancel_lines.cancel_reply_line(args.job_id, reply.body))
    return 0
