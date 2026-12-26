"""`mulebox status --bar [--menu | --waybar] [--follow] [--seen]` (design.md, mulebox in the
desktop's bar). Always exits 0 with an object while the config can be read: a node that does not
answer is a state here, not an error."""

from __future__ import annotations

import argparse
import json
import sys
import time

from mulebox.client import node_here, tray_macos
from mulebox.client.bar import status
from mulebox.client.bar.ask import Asker
from mulebox.client.bar.follow import Bar, Follower
from mulebox.client.bar.keep import Keep
from mulebox.client.bar.text import argument
from mulebox.client.guard import UsageError
from mulebox.common import disclaim, icon_state, interrupts

OPTIONS = ("follow", "waybar", "menu", "seen", "told")
FRESH_S = 90.0  # facts older than the time three tries take under --follow
BETWEEN_S = 1.0
ALL = ""


def add_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("for a desktop's bar")
    group.add_argument("--bar", action="store_true",
                       help="the whole queue's state as one JSON object, in place of a job's")
    group.add_argument("--follow", action="store_true",
                       help="with --bar: go on, one object a line, each time it changes")
    group.add_argument("--menu", action="store_true",
                       help="with --bar: add `menu`, the rows a tray's menu draws")
    group.add_argument("--waybar", action="store_true", help="with --bar: Waybar's JSON instead")
    group.add_argument("--seen", nargs="?", const=ALL, metavar="JOB_IDS",
                       help="with --bar: these failed jobs (ids with commas between) have been seen, "
                       "or with no ids every one last shown")
    group.add_argument("--told", metavar="IDS", help="with --bar: a tray has shown the "
                       "notifications of these ids")


def check(args: argparse.Namespace) -> None:
    if not args.bar:
        if used := [f"--{name}" for name in OPTIONS if getattr(args, name) not in (None, False)]:
            raise UsageError(f"{', '.join(used)} go with `mulebox status --bar`")
        if not args.job_id:
            raise UsageError("which job? `mulebox status <job-id>`, or `mulebox queue` for them all")
    elif args.job_id:
        raise UsageError("--bar is about the whole queue; leave the job id out")
    elif args.menu and args.waybar:
        raise UsageError("--menu and --waybar are two outputs; give one")


def run(args: argparse.Namespace) -> int:
    check(args)
    config = node_here.client_config()
    keep = Keep(config.coordinator)
    if args.seen:
        keep.mark_ids([job_id for job_id in args.seen.split(",") if argument(job_id)])
    elif args.seen == ALL and (shown := keep.last()[0]) is not None:
        keep.mark_seen(shown)
    if args.told:
        keep.mark_told([one for one in args.told.split(",") if argument(one)])
        return 0
    bar = Bar(Asker(config), keep, with_menu=args.menu, for_waybar=args.waybar,
              here=config.here)
    fresh = bar.facts is not None and not bar.missed and time.time() - bar.facts.at < FRESH_S
    if args.seen and fresh and not args.follow:  # a menu that opens: nothing to ask the node for
        print(json.dumps(bar.said()[0], ensure_ascii=False))
        return 0
    if args.follow:
        icon_state.started()
        if args.menu and disclaim.needed():  # the Mac icon's own feed
            tray_macos.refresh_beside()
        with interrupts.killed_as(interrupts.as_ctrl_c):  # so an ssh it holds is closed too
            try:
                return Follower(bar, sys.stdout).run()
            except KeyboardInterrupt:
                return 0
    if not bar.ask() and bar.facts is not None and time.time() - bar.facts.at > FRESH_S:
        while bar.missed < status.MISSES:  # too old to show as if one try were missed: be sure
            time.sleep(BETWEEN_S)
            if bar.ask():
                break
    print(json.dumps(bar.said()[0], ensure_ascii=False))
    return 0
