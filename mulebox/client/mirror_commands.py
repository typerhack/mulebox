"""`mulebox mirrors`: where the node's jobs pull Docker images from (M16.17; design.md, Docker
mirrors; the node's side: coordinator/image_sources.py).

    mulebox mirrors [list] [--json]          every node's order, and this project's when in one
    mulebox mirrors add <source> [--at N]     add a mirror (at the end unless --at, from 1)
    mulebox mirrors remove <source>
    mulebox mirrors move <source> <position>
    mulebox mirrors set <source>...           the whole list, in order
    mulebox mirrors clear                     every node back to Docker Hub alone
    ... --project [NAME]                      a project's own list instead (this one's without
                                              NAME), which goes before every node's

A source is `docker.io` (Docker Hub itself) or a mirror's address, such as mirror.example.com.
The owner and an agent on a dev machine may change both; every change is kept with who made it.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mulebox.client import actor
from mulebox.client.commands import connect, guarded, project_here
from mulebox.common import image_sources
from mulebox.common.errors import MuleboxError
from mulebox.client.remote import request
from mulebox.common.protocol import MessageType

ACTIONS = ("list", "add", "remove", "move", "set", "clear")
HERE = "."  # --project without a name: this folder's project


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("mirrors", help="where jobs pull Docker images from: Docker Hub and "
                                           "mirrors, in order")
    found.add_argument("action", choices=ACTIONS, nargs="?", default="list",
                       help="add (last in the list unless --at; a project's own list goes "
                            "before every node's), remove, move, set (the whole list), clear")
    found.add_argument("sources", nargs="*", help="a source (docker.io, or a mirror's address); "
                                                  "for move, then its new position")
    found.add_argument("--at", type=int, help="for add: the position, from 1")
    found.add_argument("--project", nargs="?", const=HERE, help="a project's own list (this "
                                                                "folder's without a name)")
    found.add_argument("--json", action="store_true", help="the answer as JSON")
    found.set_defaults(func=guarded(_mirrors))


class MirrorsUsage(MuleboxError):
    error_code = "usage.invalid"


def _project(args: argparse.Namespace) -> str | None:
    if args.project == HERE:
        return project_here()[0].project
    return args.project


def _here() -> str | None:
    try:
        return project_here()[0].project
    except MuleboxError:
        return None


def body_for(args: argparse.Namespace, project: str | None) -> dict[str, Any]:
    """The request for `args`; MirrorsUsage when the sources do not fit the action."""
    given = list(args.sources)
    want = {"list": 0, "add": 1, "remove": 1, "move": 2, "clear": 0}.get(args.action)
    if want is not None and len(given) != want or args.action == "set" and not given:
        shapes = {"add": "one source", "remove": "one source", "move": "a source and a "
                  "position", "set": "one or more sources", "list": "nothing", "clear": "nothing"}
        raise MirrorsUsage(f"mirrors {args.action} takes {shapes[args.action]}")
    body: dict[str, Any] = {"action": "read" if args.action == "list" else args.action,
                            **({"project": project} if project else {})}
    if args.action in ("add", "remove", "move"):
        body["source"] = given[0]
    if args.action == "set":
        body["sources"] = given
    if args.action == "move":
        if not given[1].isdigit() or int(given[1]) < 1:
            raise MirrorsUsage("the position is a number from 1")
        body["at"] = int(given[1])
    if args.action == "add" and args.at is not None:
        body["at"] = args.at
    if args.action != "list":
        body["by"] = actor.who()
    return body


def _named(source: str) -> str:
    return "docker.io (Docker Hub)" if source == image_sources.HUB else source


def _mirrors(args: argparse.Namespace) -> int:
    project = _project(args) if args.project else (_here() if args.action == "list" else None)
    reply = connect().call(request(MessageType.MIRRORS, **body_for(args, project))).body
    if args.json:
        print(json.dumps(reply, sort_keys=True))
        return 0
    node = reply.get("node") or []
    sys.stderr.write("mulebox: every node pulls images from, in order:\n")
    for at, source in enumerate(node, 1):
        sys.stderr.write(f"  {at}. {_named(source)}\n")
    if reply.get("project"):
        own = reply.get("own")
        name = reply["project"]
        if own:
            sys.stderr.write(f"mulebox: {name}'s own list goes first; its jobs pull from:\n")
            for at, source in enumerate(reply.get("order") or [], 1):
                sys.stderr.write(f"  {at}. {_named(source)}\n")
        else:
            sys.stderr.write(f"mulebox: {name} has no list of its own and pulls as every node "
                             f"(add one: mulebox mirrors add <mirror> --project)\n")
    if args.action in ("add", "set"):
        sys.stderr.write("mulebox: no address was tried yet; the log of the next job that needs "
                         "an image the node lacks names the source it came from\n")
    sys.stderr.write("mulebox: mirrors serve Docker Hub's images; an image of another registry "
                     "comes from where its name says\n")
    return 0
