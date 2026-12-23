"""`mulebox nodes order`: the order in which nodes take jobs (coordinator/placement.py; M27.11).

    mulebox nodes order [--json]                              each system's order, from the top
    mulebox nodes order linux home-1 30s home-2 5m office-1   set it: a job goes to the first node
                                       that can run it, and to the next one when those before it
                                       cannot start it within the wait written between them
    mulebox nodes order linux --reset                         back to the order made from priorities
    mulebox nodes suggest linux home-1 1m office-1 --why "..."  a change an agent would make, for
                                       the owner to answer (the Agents setting may apply it at once)
    mulebox nodes agents [allow|ask|never] [--never-pick a,b]  what an agent may pick for a job
    mulebox nodes pick <job> <node> [--only] --why "..."       a node for a job that waits
    mulebox nodes pick <job> --order                           back to the order
    mulebox nodes approve|decline <job or group>               the owner's answer, with `ask`
    mulebox nodes approve|decline linux                        and to a suggested order

A wait left out stays as it is (at first 30 seconds before a node at home, 5 minutes before one in
another place). A change
that sends more source away from home takes a 2FA code (`--code -`, owner_code.py).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

from mulebox.client import actor, json_end, node_facts, node_where, owner_code
from mulebox.client.commands import UsageError, connect, guarded
from mulebox.client.remote import request
from mulebox.common import pause_text, systems
from mulebox.common.protocol import MessageType

_WAIT = re.compile(r"(\d+)(s|m|h)")
_UNIT = {"s": 1, "m": 60, "h": 3600}


def register(sub: argparse._SubParsersAction) -> None:
    nodes = sub.add_parser("nodes", help="where jobs go: every node, and the order in which they take jobs")
    actions = nodes.add_subparsers(dest="nodes_command", metavar="<action>")
    node_facts.add(nodes, actions)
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
    suggest = actions.add_parser("suggest", help="suggest a change to a system's order of nodes")
    suggest.add_argument("system", choices=systems.SYSTEMS)
    suggest.add_argument("steps", nargs="+", metavar="NODE [WAIT]", help="as in `mulebox nodes order`")
    suggest.add_argument("--why", metavar="TEXT", required=True, help="why, in a sentence your user reads")
    suggest.add_argument("--json", action="store_true", help="stable keys for tools")
    suggest.set_defaults(func=guarded(_suggest))
    agents = actions.add_parser("agents", help="show or set which nodes an agent may pick")
    agents.add_argument("level", nargs="?", choices=("allow", "ask", "never"),
                        help="allow: with a reason; ask: once you agree; never")
    agents.add_argument("--never-pick", metavar="NODES",
                        help="nodes no agent picks, by comma; `none` for no such node")
    agents.add_argument("--json", action="store_true", help="stable keys for tools")
    owner_code.add(agents, "letting agents pick more")
    agents.set_defaults(func=guarded(_agents))
    pick = actions.add_parser("pick", help="pick the node of a job that waits")
    pick.add_argument("job_id")
    pick.add_argument("node", nargs="?")
    pick.add_argument("--only", action="store_true", help="that node alone, as --on")
    pick.add_argument("--order", action="store_true", help="back to the order of nodes")
    pick.add_argument("--why", metavar="TEXT", help="why (an agent must say it)")
    pick.set_defaults(func=guarded(_pick, notices=True))
    json_end.add(pick)
    for action in ("approve", "decline"):
        answer = actions.add_parser(action, help=f"{action} what an agent asks: a node for a job, or an order")
        answer.add_argument("job_id", metavar="JOB|SYSTEM", help="the job, or linux or macos for its suggested order")
        owner_code.add(answer, "an order that sends more source away from home")
        json_end.add(answer)
        answer.set_defaults(func=guarded(_answer, notices=True), action=action)


def steps_of(words: list[str]) -> list[dict[str, Any]]:
    """`home-1 30s home-2` as the request has it: each node, with the wait before it if written."""
    out: list[dict[str, Any]] = []
    wait: int | None = None
    for n, word in enumerate(words):
        found = _WAIT.fullmatch(word)
        if found and n and wait is None and n + 1 < len(words):
            wait = int(found[1]) * _UNIT[found[2]]
            continue
        if found:
            raise UsageError(f"the wait {word} stands between two nodes, such as: home-1 30s home-2")
        out.append({"node": word, **({} if wait is None else {"wait_s": wait})})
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
        if said_of := suggestion(body, system):
            out.append(f"  {said_of}")
    return out or ["no node is known yet"]


def suggestion(body: dict[str, Any], system: str) -> str | None:
    """`suggested by Claude Code: home-1, 1m, office-1: "why"; waits for your user`."""
    found = (body.get("suggested") or {}).get(system)
    if not found:
        return None
    words = [w for n, s in enumerate(found["steps"])
             for w in ([said(s["wait_s"])] if n else []) + [s["node"]]]
    return (f"suggested by {pause_text.who(found)}: {' '.join(words)}: \"{found['why']}\"; "
            + {"waiting": "waits for your user's answer", "approved": "approved, in force",
               "applied": "applied at once, as your user lets agents", "declined": "declined",
               "overtaken": "the order changed since, so it no longer counts"}.get(
                   found["state"], found["state"]))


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
        change = ({"action": "reset"} if args.reset else
                  {"action": "set", "steps": steps_of(args.steps)})
        now = body
        body = owner_code.send(args, lambda code: send(**change, system=args.system, **code),
                               lambda: now)
    elif args.system:
        body = {**body, "systems": {k: v for k, v in body["systems"].items() if k == args.system}}
    print(json.dumps(body, indent=2, sort_keys=True) if args.json else "\n".join(render(body)))
    return 0


def _suggest(args: argparse.Namespace) -> int:
    remote = connect()
    if "order-suggest" not in (remote.call(request(MessageType.PLACEMENT, action="get")).body
                               .get("features") or ()):
        raise UsageError("the node's mulebox is too old to take a suggestion; `mulebox setup "
                         "<node>` upgrades it")
    body = remote.call(request(MessageType.PLACEMENT, action="suggest", system=args.system,
                               steps=steps_of(args.steps), why=args.why, by=actor.who())).body
    print(json.dumps(body, indent=2, sort_keys=True) if args.json
          else suggestion(body, args.system))
    return 0


def _agents(args: argparse.Namespace) -> int:
    remote = connect()

    def send(**body: Any) -> dict[str, Any]:
        return remote.call(request(MessageType.PLACEMENT, **body)).body
    body = send(action="get")
    if args.level or args.never_pick is not None:
        named = [n.strip() for n in (args.never_pick or "").split(",") if n.strip()]
        change = {**({"level": args.level} if args.level else {}),
                  **({} if args.never_pick is None else
                     {"never": [] if named == ["none"] else named})}
        now = body
        body = owner_code.send(args, lambda code: send(action="agents", **change, **code),
                               lambda: now)
    found = body["agents"]
    if args.json:
        print(json.dumps(found, indent=2, sort_keys=True))
        return 0
    print({"allow": "an agent may pick a job's node, with a reason",
           "ask": "an agent's pick waits until you agree; the job goes by the order meanwhile",
           "never": "no agent picks a node; jobs go by the order"}[found["level"]])
    if found["never"] and found["level"] != "never":
        print(f"never picked by an agent: {', '.join(found['never'])}")
    return 0


def _pick(args: argparse.Namespace) -> int:
    if bool(args.node) == args.order:
        raise UsageError("name a node, or --order to go back to the order of nodes")
    where = argparse.Namespace(why=args.why, **{"on" if args.only else "prefer": args.node})
    said = {"by": actor.who()} if args.order else node_where.fields(where)
    return _told(args, "order" if args.order else "pick", said)


def _answer(args: argparse.Namespace) -> int:
    if args.job_id in systems.SYSTEMS:
        remote = connect(owner=True)

        def send(**body: Any) -> dict[str, Any]:
            return remote.call(request(MessageType.PLACEMENT, **body)).body
        body = owner_code.send(args, lambda code: send(
            action=args.action, system=args.job_id, by=actor.who(), **code), lambda: send(action="get"))
        json_end.record(action=args.action, system=args.job_id)
        print("\n".join(render(body)))
        return 0
    return _told(args, args.action, {"by": actor.who()}, owner=True)


def _told(args: argparse.Namespace, action: str, said: dict[str, Any],
          owner: bool = False) -> int:
    body = connect(owner=owner).call(request(MessageType.NODE_PICK, job_id=args.job_id, action=action,
                                  **said)).body
    json_end.record(job_id=args.job_id, action=action, pick=body.get("pick"))
    print(f"mulebox: job {args.job_id}: "
          f"{node_where.text(body) or 'goes by the order of nodes'}", file=sys.stderr)
    return 0
