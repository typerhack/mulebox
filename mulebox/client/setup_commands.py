"""The `mulebox setup` command (client/setup.py)."""

from __future__ import annotations

import argparse
import sys

from mulebox.client import (setup, setup_follow, setup_queued, setup_worker, skill_install,
                            slices_commands)
from mulebox.client.commands import fail, guarded
from mulebox.common import interrupts


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("setup", help="install mulebox on a node and use it from here")
    parser.add_argument("host", help="ssh target: a Host alias or alice@192.168.1.50")
    parser.add_argument("--now", action="store_true", help="stop running jobs and upgrade now")
    parser.add_argument("--when-idle", action="store_true",
                        help="wait for running jobs to end; new jobs wait in line meanwhile")
    parser.add_argument("--queued", action="store_true",
                        help="put the upgrade in the machine's line and return: nothing new "
                             "starts there, the running jobs end, it installs, the line goes on")
    parser.add_argument("--behind", action="store_true",
                        help="with --queued: behind the jobs already waiting, not next")
    parser.add_argument("--worker-of", metavar="COORDINATOR",
                        help="make the host one more worker of this coordinator machine")
    parser.add_argument("--dev", action="store_true",
                        help="with --worker-of: the new node starts in dev mode, taking only "
                             "jobs sent to it with --on")
    parser.add_argument("--coordinator-address", metavar="TARGET",
                        help="how the worker reaches the coordinator, if not as this dev machine does")
    parser.add_argument("--slices", action="store_true",
                        help="install the root service that keeps each job in a slice of its "
                             "own (Linux, one sudo line by the owner), then turn slices on")
    parser.add_argument("--json", action="store_true", help="with --slices: the steps as JSON")
    parser.add_argument("--no-skill", action="store_true",
                        help="do not install the agent skill where there is none; "
                             "out-of-date copies are still updated")
    parser.set_defaults(func=guarded(_setup, sends=True))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _setup(args: argparse.Namespace) -> int:
    with interrupts.killed_as(interrupts.as_ctrl_c):  # a kill takes back what Ctrl-C would
        return _setup_here(args)


def _setup_here(args: argparse.Namespace) -> int:
    try:
        if args.behind and not args.queued:
            raise setup.SetupError("--behind goes with --queued")
        if args.dev and not args.worker_of:
            raise setup.SetupError("--dev goes with --worker-of; for a node already set up, "
                                   "`mulebox machine config <node> --dev on`")
        if args.slices:
            if args.queued or args.worker_of or args.now or args.when_idle:
                raise setup.SetupError("--slices goes alone: `mulebox setup <host>` first, then "
                                       "`mulebox setup <host> --slices`")
            return slices_commands.setup(args.host, args.json)
        if args.queued:
            queued = setup_queued.run(args.host, _say, behind=args.behind)
            setup_follow.report_sent(setup_follow.coordinator_for(args.host, queued.job_id),
                                     queued)
        elif args.worker_of:
            setup_worker.run(args.host, args.worker_of, _say, args.coordinator_address,
                             now=args.now, dev=args.dev)
        else:
            setup.run(args.host, _say, now=args.now, when_idle=args.when_idle)
    except setup.SetupError as exc:
        return fail(exc, args, exit_code=1)
    for line in skill_install.refresh_here(install=not args.no_skill):
        _say(line)
    return 0
