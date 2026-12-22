"""`mulebox nodes order`: the order in which nodes take jobs (coordinator/placement.py; M27.11).

    mulebox nodes order [--json]                              each system's order, from the top
    mulebox nodes order linux home-1 30s home-2 5m office-1   set it: a job goes to the first node
                                       that can run it, and to the next one when those before it
                                       cannot start it within the wait written between them
    mulebox nodes order linux --reset                         back to the order made from priorities

A wait left out is 30 seconds before a node at home, 5 minutes before one in another place. A change
that sends more source away from home takes a 2FA code (`--code -`, owner_code.py).
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from mulebox.client import owner_code
from mulebox.client.commands import UsageError, connect, guarded
from mulebox.client.remote import request
from mulebox.common import systems
from mulebox.common.protocol import MessageType

_WAIT = re.compile(r"(\d+)(s|m|h)")
_UNIT = {"s": 1, "m": 60, "h": 3600}
HOME_WAIT_S, FAR_WAIT_S = 30, 300


def register(sub: argparse._SubParsersAction) -> None:
    nodes = sub.add_parser("nodes", help="where jobs go: the order in which nodes take them")
    actions = nodes.add_subparsers(dest="nodes_command", metavar="<action>", required=True)
    order = actions.add_parser("order", help="show or set each system's order of nodes")
    order.add_argument("system", nargs="?", choices=systems.SYSTEMS)
    order.add_argument("steps", nargs="*", metavar="NODE [WAIT]",
                       help="the nodes from the top, with the wait before the next one between "
                            "them, such as: home-1 30s home-2 5m office-1")
    order.add_argument("--reset", action="store_true", help="back to the order made from the "
                       "nodes' priorities")
    order.add_argument("--json", action="store_true", help="stable keys for tools")
    owner_code.add(order, "a change that sends more source away from home")
    order.set_defaults(func=guarded(_order))


def steps_of(words: list[str], far: set[str]) -> list[dict[str, Any]]:
    """`home-1 30s home-2` as the request has it: each node with the wait before it."""
    out: list[dict[str, Any]] = []
    wait: int | None = None
    for n, word in enumerate(words):
        found = _WAIT.fullmatch(word)
        if found and n and wait is None and n + 1 < len(words):
            wait = int(found[1]) * _UNIT[found[2]]
            continue
        if found:
            raise UsageError(f"the wait {word} stands between two nodes, such as: home-1 30s home-2")
        out.append({"node": word, "wait_s": wait if wait is not None else
                    FAR_WAIT_S if word in far else HOME_WAIT_S})
        wait = None
    return out


def said(seconds: float) -> str:
    for unit, size in (("h", 3600), ("m", 60)):
        if seconds >= size and seconds % size == 0:
            return f"{seconds / size:.0f}{unit}"
    return f"{seconds:.0f}s"


def render(body: dict[str, Any]) -> list[str]:
    out = []
    for system, order in body["systems"].items():
        how = "set by you" if order["chosen"] else "made from the nodes' priorities"
        out.append(f"{system} jobs ({how}):")
        for n, step in enumerate(order["steps"], 1):
            if n > 1:
                out.append(f"       when those cannot start it within {said(step['wait_s'])}")
            about = ["in another place"] if step["far"] else []
            if step["far"]:
                about.append("runs " + (", ".join(step.get("projects") or []) or "no project yet"))
            if not step["online"]:
                about.append("offline")
            out.append(f"  {n}. {step['node']}" + (f"  ({'; '.join(about)})" if about else ""))
    return out or ["no node is known yet"]


def _order(args: argparse.Namespace) -> int:
    remote = connect()

    def send(**body: Any) -> dict[str, Any]:
        return remote.call(request(MessageType.PLACEMENT, **body)).body

    if (args.steps or args.reset) and not args.system:
        raise UsageError("name the system first: linux or macos")
    if args.steps and args.reset:
        raise UsageError("--reset goes with no nodes")
    body = send(action="get")
    if args.steps or args.reset:
        far = {s["node"] for order in body["systems"].values() for s in order["steps"] if s["far"]}
        change = ({"action": "reset"} if args.reset else
                  {"action": "set", "steps": steps_of(args.steps, far)})
        now = body
        body = owner_code.send(args, lambda code: send(**change, system=args.system, **code),
                               lambda: now)
    elif args.system:
        body = {**body, "systems": {k: v for k, v in body["systems"].items() if k == args.system}}
    print(json.dumps(body, indent=2, sort_keys=True) if args.json else "\n".join(render(body)))
    return 0
