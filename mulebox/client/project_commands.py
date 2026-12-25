"""`mulebox project`: project folders on the node, from the dev machine.

    mulebox project clean [--days N] [--yes]
    mulebox project reset <project> [--branch NAME] [--caches] [--yes]
    mulebox project pause <project>... [--minutes N]   none of its jobs or CI runs starts
    mulebox project resume <project>...
    mulebox project paused
    mulebox project priority <project> [LEVEL]   its level in the line (order_commands.py)
    mulebox project retire <project> [--yes]     it leaves the lists, its files go (retire_commands.py)
    mulebox project unretire <project>

Clean and reset reach every online node: the coordinator hands each an order and the client
prints every node's answer (coordinator/project_orders.py, M25.4); a coordinator older than
that gets the old `mulebox project-home` on its own machine. Without `--yes` they only say what
would go. Pause, resume and paused are coordinator requests
(coordinator/project_pause.py): a paused project's jobs wait and keep their place, the rest of
the queue goes on, and a pause ends by itself after its minutes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from mulebox.client import actor, order_commands
from mulebox.client import retire_commands, storage_commands
from mulebox.client.commands import connect, guarded
from mulebox.client.remote import CoordinatorError, request
from mulebox.common import pause_text
from mulebox.common.protocol import MessageType


def register(sub: argparse._SubParsersAction) -> None:
    project = sub.add_parser("project", help="clean up project folders on the node")
    actions = project.add_subparsers(dest="project_command", metavar="<action>", required=True)
    clean = actions.add_parser("clean", help="remove branch folders not used for a while")
    clean.add_argument("--days", type=int, default=14, help="unused for this long (default 14)")
    clean.add_argument("--yes", action="store_true", help="really remove them")
    clean.set_defaults(func=guarded(_clean))
    reset = actions.add_parser("reset", help="remove a project's folder, so it starts clean")
    reset.add_argument("project")
    reset.add_argument("--branch", help="only this branch")
    reset.add_argument("--caches", action="store_true", help="its package caches too")
    reset.add_argument("--yes", action="store_true", help="really remove it")
    reset.set_defaults(func=guarded(_reset))
    pause = actions.add_parser("pause", help="start none of a project's jobs or CI runs for a while")
    pause.add_argument("projects", nargs="+", help="names as `mulebox projects` shows them")
    pause.add_argument("--minutes", type=int, default=60, help="ends by itself after (default 60)")
    actor.add_arguments(pause)
    pause.set_defaults(func=guarded(_pause), action="pause")
    resume = actions.add_parser("resume", help="let paused projects start jobs again")
    resume.add_argument("projects", nargs="+")
    resume.set_defaults(func=guarded(_pause), action="resume", minutes=None)
    storage_commands.register_keep(actions)
    listing = actions.add_parser("paused", help="list paused projects")
    listing.add_argument("--json", action="store_true", help="each pause with who, why and its end")
    listing.set_defaults(func=guarded(_pause), action="list", projects=[], minutes=None)
    order_commands.add_priority(actions)
    retire_commands.register(actions)


POLL_S = 1.0
ANSWER_MIN = 5  # how long the coordinator waits for a node (project_orders.ANSWER_S)


def _on_machine(*argv: str) -> int:
    result = connect().project_home(*argv)
    sys.stdout.write(result.stdout.decode("utf-8", errors="replace"))
    return 0


def _on_every_node(body: dict, *fallback: str) -> int:
    """Send the order to every node and print each answer; the old path on an old coordinator."""
    remote = connect()
    try:
        reply = remote.call(request(MessageType.PROJECT_ORDER, **body)).body
    except CoordinatorError as exc:
        if "project_order" not in str(exc):
            raise
        print("mulebox: the coordinator is older than 1.22.0; only its own machine is reached",
              file=sys.stderr)
        return _on_machine(*fallback)
    return follow(remote, body, reply)


def follow(remote: Any, body: dict, reply: dict | None = None) -> int:
    """Send an order (unless `reply` has its answer already) and print each node's answer."""
    reply = reply or remote.call(request(MessageType.PROJECT_ORDER, **body)).body
    group = reply["group"]
    for node in reply.get("offline") or ():
        print(f"{node}: not reached, it is offline; its folders stay")
    if not reply.get("nodes"):
        print("mulebox: no node is online, so nothing was looked at", file=sys.stderr)
        return 1
    while not reply.get("done"):
        time.sleep(POLL_S)
        reply = remote.call(request(MessageType.PROJECT_ORDER, group=group)).body
    return show(reply)


def show(group: dict) -> int:
    """Each node's answer; non-zero when one failed or did not answer."""
    code = 0
    for answer in group.get("answers") or ():
        if answer.get("lost"):
            print(f"{answer['node']}: did not answer in {ANSWER_MIN} minutes. Try again; "
                  "if it never answers, see its version in mulebox machine list (1.22.0 or "
                  "newer answers)")
            code = 1
            continue
        print(f"{answer['node']}:")
        for line in (answer.get("output") or "").splitlines():
            print(f"  {line}")
        code = code or (1 if answer.get("exit_code") else 0)
    return code


def _clean(args: argparse.Namespace) -> int:
    yes = ("--yes",) if args.yes else ()
    return _on_every_node({"action": "clean", "days": args.days, "yes": args.yes},
                          "clean", "--days", str(args.days), *yes)


def _reset(args: argparse.Namespace) -> int:
    extra = [*(("--branch", args.branch) if args.branch else ()),
             *(("--caches",) if args.caches else ()), *(("--yes",) if args.yes else ())]
    body = {"action": "reset", "project": args.project, "caches": args.caches, "yes": args.yes,
            **({"branch": args.branch} if args.branch else {})}
    return _on_every_node(body, "reset", args.project, *extra)


def _pause(args: argparse.Namespace) -> int:
    body = {"action": args.action, "projects": args.projects}
    if args.minutes is not None:
        body["minutes"] = args.minutes
    if args.action == "pause":
        body.update(actor.fields(args, "project " + ", ".join(args.projects)))
    reply = connect(on_node=True).call(request(MessageType.PROJECT_PAUSE, **body)).body
    paused, notes = reply["paused"], reply.get("notes") or {}
    if getattr(args, "json", False):
        print(json.dumps([{"project": p, "until": until, **(notes.get(p) or {})}
                          for p, until in sorted(paused.items())], sort_keys=True))
        return 0
    if not paused:
        print("mulebox: no project is paused", file=sys.stderr)
    for project, until in sorted(paused.items()):
        note = notes.get(project)
        print(f"{project}\tpaused until {time.strftime('%H:%M', time.localtime(until))}"
              + (f" {pause_text.describe(note)}" if note else ""))
    return 0
