"""`mulebox light`: jobs that hardly use the node run beside its slots (design.md, The light
place, M16.18; the node's side: coordinator/light_api.py).

    mulebox light [list] [--json]       each node's light place and what each recent job's past
                                        runs say: light, still measured, or needs a slot
    mulebox light on|off <node>         a node's light place, on unless turned off
    mulebox light slot|auto <job>       a job of this folder's project (or --project NAME; a
                                        GitHub job with --workflow NAME) always takes a slot, or
                                        is left to what its own runs say again

mulebox finds the light jobs itself; these commands only make exceptions. Every change is kept
with who made it.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mulebox.client import actor
from mulebox.client.commands import connect, guarded, project_here
from mulebox.client.remote import request
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType
from mulebox.common.units import duration

ACTIONS = ("list", "on", "off", "slot", "auto")


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("light", help="jobs that hardly use the node run beside its slots")
    found.add_argument("action", choices=ACTIONS, nargs="?", default="list")
    found.add_argument("name", nargs="?", help="for on and off a node, for slot and auto a job")
    found.add_argument("--project", help="the job's project (this folder's when absent)")
    found.add_argument("--workflow", help="for a GitHub job: its workflow's name")
    found.add_argument("--json", action="store_true", help="the answer as JSON")
    found.set_defaults(func=guarded(_light))


class LightUsage(MuleboxError):
    error_code = "usage.invalid"


def body_for(args: argparse.Namespace) -> dict[str, Any]:
    """The request for `args`; LightUsage when the name does not fit the action."""
    if args.action == "list":
        if args.name:
            raise LightUsage("light list takes no name")
        return {"action": "read"}
    if not args.name:
        what = "a node" if args.action in ("on", "off") else "a job"
        raise LightUsage(f"light {args.action} takes {what}")
    by = {"by": actor.who()}
    if args.action in ("on", "off"):
        return {"action": "node", "worker": args.name, "on": args.action == "on", **by}
    return {"action": args.action, "project": args.project or project_here()[0].project,
            "job": args.name, **by,
            **({"kind": "runner", "workflow": args.workflow} if args.workflow else {"kind": "job"})}


def _job(entry: dict[str, Any]) -> str:
    where = f" (GitHub, {entry['workflow']})" if entry.get("kind") == "runner" else ""
    usual = f", usually {duration(entry['usual_s'])}" if entry.get("usual_s") else ""
    return f"{entry['project']} {entry['job']}{where}{usual}"


def _says(entry: dict[str, Any]) -> str:
    if entry.get("slot"):
        return f"always takes a slot, as set by hand (`mulebox light auto`); {entry['text']}"
    if entry.get("light"):
        return f"light, {entry['text']}"
    return f"{'not known yet' if entry.get('code') == 'counting' else 'takes a slot'}, {entry['text']}"


def lines(body: dict[str, Any]) -> list[str]:
    out = ["mulebox: light places, one per node beside its slots:"]
    for node in body.get("nodes") or []:
        state = ("on" if node.get("on") else "off") if node.get("can") else \
            "cannot have one: its jobs do not run in slices of their own, or it is in another place"
        out.append(f"  {node['name']}: {state}"
                   + (f", {node['job_id']} is in it" if node.get("job_id") else ""))
    jobs = body.get("jobs") or []
    out.append(f"mulebox: jobs of the last {body.get('days', 14)} days, by what their runs used:"
               if jobs else "mulebox: no job has run long enough to tell yet")
    return out + [f"  {_job(j)}: {_says(j)}" for j in jobs]


def _light(args: argparse.Namespace) -> int:
    reply = connect().call(request(MessageType.LIGHT, **body_for(args))).body
    if args.json:
        print(json.dumps(reply, sort_keys=True))
    else:
        sys.stderr.write("\n".join(lines(reply)) + "\n")
    return 0
