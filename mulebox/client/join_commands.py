"""`mulebox join status`: how often branches of this project wait with the same job (M34.9 step 1; the
node's side: coordinator/same_work.py). It only counts: mulebox joins no runs yet."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mulebox.client.commands import connect, guarded, project_here
from mulebox.client.remote import request
from mulebox.common.protocol import MessageType


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("join", help="how often branches wait with the same job")
    found.add_argument("action", choices=["status"], nargs="?", default="status")
    found.add_argument("--all", action="store_true", help="every project, not only this one")
    found.add_argument("--days", type=int, default=14, help="how far back (default 14)")
    found.add_argument("--json", action="store_true", help="the counts as JSON")
    found.set_defaults(func=guarded(_join))


def lines(reply: dict[str, Any], every: bool) -> list[str]:
    days = reply.get("days")
    jobs = reply.get("jobs") or []
    if not jobs:
        return [f"no two branches waited with the same job in the last {days} days"]
    out = [f"pairs of branches that waited with the same job, last {days} days "
           "(counted only: every branch still gets a run of its own)"]
    for job in jobs:
        name = f"{job['project']} {job['job']}" if every else str(job["job"])
        out.append(f"  {name}: {job['pairs']} pairs; both passed in {job['both_passed']} of "
                   f"{job['ended']} that ended; {job['likely']} looked likely to pass, and both did "
                   f"in {job['likely_both_passed']} of {job['likely_ended']}; no changed file in "
                   f"common in {job['no_shared_file']} of {job['files_known']}")
    return out


def _join(args: argparse.Namespace) -> int:
    body = {} if args.all else {"project": project_here()[0].project}
    reply = connect().call(request(MessageType.JOIN, days=args.days, **body)).body
    if args.json:
        print(json.dumps(reply, sort_keys=True))
        return 0
    for line in lines(reply, args.all):
        sys.stderr.write(f"mulebox: {line}\n")
    return 0
