"""`mulebox remote ask`: ask the owner, away from home, to allow this project's jobs before one is sent
(M36.5). `doctor` and `mulebox remote status` name it beside what would be refused; a refused job asks
the same by itself (permission_wait.py)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from mulebox.client import permission_wait
from mulebox.client.guard import UsageError, guarded
from mulebox.client.remote import CoordinatorError, Remote, request
from mulebox.common import away_allow
from mulebox.common.config import ProjectNotFound, find_project_config, load_client_config, load_project_config
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType


def register(actions: Any, kinds: Any) -> None:
    asks = actions.add_parser("ask", help="from away: ask your user to allow this project's jobs, before "
                              "one is refused; gives the question and the page's command")
    asks.add_argument("project", nargs="?", help="the project (default: the one here)")
    asks.add_argument("--compose", action="store_true", help="its compose jobs too (default: when "
                      "the project here has `compose:`)")
    asks.add_argument("--json", action="store_true")
    asks.set_defaults(func=guarded(_ask, kinds=kinds))


def project_here() -> tuple[str, bool] | None:
    """The project of this folder and whether its jobs need compose; None outside of one."""
    try:
        found = load_project_config(find_project_config(Path.cwd()))
    except (ProjectNotFound, MuleboxError):
        return None
    return found.project, bool(found.compose)


def missing(away: dict[str, Any], project: str, compose: bool) -> list[str]:
    """What the owner has yet to allow, in the order it is asked."""
    kinds = ["project"] if project not in (away.get("projects") or []) else []
    return kinds + (["compose"] if compose and project not in (away.get("compose") or []) else [])


def _ask(args: argparse.Namespace) -> int:
    here = project_here()
    if args.project is None and here is None:
        raise UsageError("name the project, or run it in the project's folder")
    project = args.project or here[0]
    compose = args.compose or (here is not None and here[0] == project and here[1])
    remote = Remote(load_client_config())
    away = remote.call(request(MessageType.MACHINES)).body.get("away")
    if not isinstance(away, dict):
        return _end(args, {"allowed": True}, "at home nothing of this is refused; there is nothing to ask")
    left = missing(away, project, compose)
    if not left:
        return _end(args, {"allowed": True}, f"{project} may send its jobs from away already")
    if away.get("asks") is not True:
        fix, _ = _by_hand(left[0], project, away)
        raise CoordinatorError("the node cannot keep a question yet: its mulebox or its gateway is older",
                               error_code="node.refused", fix=fix)
    found = permission_wait.ask_for(remote, left[0], project)
    if found is None:
        fix, _ = _by_hand(left[0], project, away)
        raise CoordinatorError("the node keeps no more questions of this dev machine: five wait or were "
                               "declined in the last 7 days", error_code="node.refused", fix=fix)
    fix, ask = found
    if ask["state"] == "declined":
        raise CoordinatorError(f"your user said not now to: {ask['question']}",
                               error_code="remote.ask_declined", fix=fix, ask=ask)
    if args.json:
        sys.stdout.write(json.dumps({"allowed": False, "ask": ask, "then": left[1:]}, indent=2) + "\n")
        return 0
    print(ask["question"])
    print(ask["command"])
    _say("give your user both, as they are: they answer on that page with a code from their authenticator "
         "app. Never ask for the code")
    if left[1:]:
        _say("then its compose jobs: run this again once they allowed the project")
    return 0


def _by_hand(kind: str, project: str, away: dict[str, Any]) -> away_allow.Allow:
    device, screen = str(away.get("device") or "<device>"), away.get("at_node")
    screen = screen if isinstance(screen, str) else None
    if kind == "project":
        return away_allow.use(project, device, screen)
    return away_allow.compose(project, device, screen, away.get("remote_page") is True)


def refused_here(found: dict[str, Any]) -> list[str]:
    """For `mulebox remote status` from away: what of the project here would be refused, and what to do."""
    here = project_here()
    if here is None or found.get("compose") is None:
        return []
    project, compose = here
    return [away_allow.before(kind, project, _by_hand(kind, project, found)[0], found.get("asks") is True)
            for kind in missing(found, project, compose)]


def _end(args: argparse.Namespace, said: dict[str, Any], line: str) -> int:
    if args.json:
        sys.stdout.write(json.dumps(said, indent=2) + "\n")
    else:
        _say(line)
    return 0


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)
