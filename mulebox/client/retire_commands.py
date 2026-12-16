"""`mulebox project retire` and `unretire` (design.md, Retired projects; M33.4).

    mulebox project retire <project> [--reason TEXT] [--yes] [--json] [--code CODE|-]
    mulebox project unretire <project> [--json]

Without `--yes`, `retire` only shows what would go and what stays, and what holds the project
now. With it, the coordinator checks again and retires it; each node removes its files with its
next contact (an offline node when it is back). An agent retires alone when all that goes can be
made again; when kept files would go the node answers `retire.code_needed`: the owner confirms
on the dashboard, or runs this at their terminal, where the code is asked unshown (owner_code.py).
A new job of a retired project brings it back by itself; `unretire` does it by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from mulebox.client import actor, owner_code
from mulebox.client.commands import connect, guarded
from mulebox.client.remote import CoordinatorError, request
from mulebox.common import units
from mulebox.common.protocol import MessageType

FEATURE = "retire"  # coordinator/retire_api.py


def register(actions: argparse._SubParsersAction) -> None:
    retire = actions.add_parser("retire", help="retire a project: it leaves the everyday lists "
                                "and its files on the nodes go; its history stays")
    retire.add_argument("project")
    retire.add_argument("--yes", action="store_true", help="really retire it")
    retire.add_argument("--json", action="store_true", help="the answer as JSON")
    actor.add_arguments(retire)
    owner_code.add(retire, "retiring a project whose kept files would go")
    retire.set_defaults(func=guarded(_retire))
    back = actions.add_parser("unretire", help="bring a retired project back; it starts cold")
    back.add_argument("project")
    back.add_argument("--json", action="store_true", help="the answer as JSON")
    back.set_defaults(func=guarded(_back))


def _call(remote: Any, **body: Any) -> dict[str, Any]:
    try:
        return remote.call(request(MessageType.RETIRE, **body)).body
    except CoordinatorError as exc:
        said = str(exc)  # an older node: its reader, or its list of requests, has no `retire`
        if "'retire' is not a request" in said or "unknown message type 'retire'" in said:
            raise CoordinatorError("the node's mulebox is older than retired projects; "
                                   "`mulebox setup <node>` upgrades it", "bad_request",
                                   error_code="node.too_old") from None
        raise


def _when(at: float | None) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at or 0))


def preview_lines(found: dict[str, Any]) -> list[str]:
    """What retiring would remove and keep, and what holds the project now."""
    lines = [f"Retiring {found['project']} would remove:"]
    for node in found.get("nodes") or ():
        size = units.size(node["bytes"]) if node.get("bytes") is not None else "size not known"
        note = ("" if node.get("supported") else ", its mulebox is too old: its files stay")
        note += "" if node.get("online") else ", offline: when it is back"
        lines.append(f"  {node['node']}: its folders and package caches, {size}{note}")
    lines.append(f"  the coordinator: its last snapshot, {units.size(found['snapshot_bytes'])}")
    packs = found.get("kept_files") or {}
    if packs.get("jobs"):
        lines.append(f"  kept files of {packs['jobs']} job(s), {units.size(packs['bytes'])}; "
                     "these cannot be made again")
    lines.append(f"Stays: its history of {found.get('jobs', 0)} jobs and their logs, its settings, "
                 "Docker images, and the shared " + (", ".join((found.get("stays") or {})
                                                                .get("shared") or ())
                                                     or "browsers and toolchains"))
    for twin in found.get("twins") or ():
        lines.append(f"Shared: {twin} differs only in case; on a case-insensitive disk (a Mac's) "
                     "its folders are the same, and go too")
    for why in found.get("blockers") or ():
        lines.append(f"Cannot retire now: {why}")
    return lines


def retirement_line(row: dict[str, Any]) -> str:
    who = (row.get("by") or {}).get("agent") or row.get("origin")
    nodes = ", ".join(f"{n['node']} {n['state']}" for n in row.get("nodes") or ())
    return (f"{row['project']}: retired {_when(row.get('at'))} by {who}"
            + (f" ({row['why']})" if row.get("why") else "")
            + f"; {units.size(row.get('freed') or 0)} freed" + (f"; {nodes}" if nodes else "")
            + "".join(f"; not removed on the coordinator: {e.get('what')}"
                      + (f" of {e['job_id']}" if e.get("job_id") else "")
                      + f" ({e.get('error')}), tried again within the hour"
                      for e in row.get("left") or ()))


def _retire(args: argparse.Namespace) -> int:
    remote = connect()
    found = _call(remote, action="preview", project=args.project)
    if not args.yes:
        if args.json:
            print(json.dumps(found, sort_keys=True))
        else:
            print("\n".join(preview_lines(found)))
            print("Nothing removed: add --yes to retire it; a new job brings it back, cold.")
        return 1 if found.get("blockers") else 0
    why = (getattr(args, "reason", None) or "").strip()
    body = {"action": "retire", "project": args.project,
            "by": actor.who(by=getattr(args, "by", None)), **({"why": why} if why else {})}
    reply = owner_code.send(args, lambda extra: _call(remote, **body, **extra), lambda: found)
    row = reply["retirement"]
    if args.json:
        print(json.dumps(row, sort_keys=True))
    else:
        print(retirement_line(row))
        print("Each node removes its files with its next contact; `mulebox projects --retired` "
              "shows how far it got.")
    return 0


def listing(args: argparse.Namespace) -> int:
    """`mulebox projects --retired`: each retirement in force, with each node's cleanup."""
    reply = _call(connect(), action="list")
    rows = reply.get("retirements") or []
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
    elif not rows:
        print("No project is retired.")
    for row in rows if not args.json else ():
        print(retirement_line(row))
    return 0


def _back(args: argparse.Namespace) -> int:
    reply = _call(connect(), action="back", project=args.project)
    row = reply.get("retirement")
    if args.json:
        print(json.dumps(row, sort_keys=True))
    elif row is None:
        print(f"mulebox: {args.project} is not retired", file=sys.stderr)
    else:
        print(f"{args.project} is back in every list; its next job starts cold.")
    return 0
