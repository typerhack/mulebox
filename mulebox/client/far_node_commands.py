"""`mulebox remote add-node <ssh name>` (client/far_node.py).

    mulebox remote add-node office-1 [--projects a,b] [--name NAME] [--code CODE|-] [--dev]
                            [--now] [--json]      at home, with a 2FA code; again: upgrade it
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from mulebox.client import code_arg, far_node, json_end, remote_pair, remote_projects
from mulebox.client.guard import guarded
from mulebox.client.setup import SetupError
from mulebox.common.config import load_client_config
from mulebox.common.error_codes import FAILED

Say = Callable[[str], None]
KINDS = (((SetupError,), FAILED, "setup.failed"), *remote_pair.KINDS)


def register(actions: argparse._SubParsersAction, say: Say, read_code: Callable[[], str],
             show: Callable[[list[dict[str, Any]]], None]) -> None:
    p = actions.add_parser("add-node", help="at home: add a node of yours in another place, or "
                                            "upgrade it (adding asks a 2FA code)")
    p.add_argument("target", metavar="SSH-NAME", help="the machine, as `ssh <name>` reaches it")
    p.add_argument("--projects", metavar="A,B", help="the projects it may run (default: asked at a "
                   "terminal, else none)")
    p.add_argument("--name", help="its name in the queue (default: its host name)")
    p.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows now; "
                   "`-` reads it from stdin")
    p.add_argument("--dev", action="store_true", help="start in dev mode: it takes only jobs sent "
                   "with --on")
    p.add_argument("--now", action="store_true", help="upgrade it even while it runs jobs")
    json_end.add(p)
    p.set_defaults(func=guarded(lambda args: _run(args, say, read_code, show), kinds=KINDS))


def _run(args: argparse.Namespace, say: Say, read_code: Callable[[], str],
         show: Callable[[list[dict[str, Any]]], None]) -> int:
    person = remote_pair.interactive() and not args.json

    def pick(rows: list[dict[str, Any]]) -> list[str]:
        show([{**row, "allowed": False} for row in rows])
        try:
            return remote_projects.picked(rows, input(
                "mulebox: the numbers of the projects it may run (Enter for none yet): ")) or []
        except ValueError as exc:
            raise remote_pair.error(str(exc), "usage.invalid") from None

    projects = None
    if args.projects is not None:
        projects = [p.strip() for p in args.projects.split(",") if p.strip()]
    done = far_node.add(load_client_config(), args.target, say, projects=projects, name=args.name,
                        code=code_arg.read(args.code), read_code=read_code if person else None,
                        pick=pick if person else None, dev=args.dev, now=args.now)
    json_end.record(**done)
    return 0
