"""`mulebox pause|resume|first|up|down|last|boost|normal <job-id>`: steer one job.

    mulebox pause <job-id>     a waiting job keeps its place and does not start; a running one
                               is frozen on its machine, containers too, until resumed
    mulebox resume <job-id>    undo a pause
    mulebox first <job-id>     a waiting job goes to the front of the line
    mulebox up <job-id>        one place ahead in line
    mulebox down <job-id>      one place back in line
    mulebox last <job-id>      to the end of the line
    mulebox boost <job-id>     the job gets the machine's CPU and disk first, and its machine
                               takes no new job until it ends; one running job per machine is
                               boosted, so boosting a running job takes the boost from another
                               running there, and the command names it
    mulebox normal <job-id>    end the boost; the job keeps its place in line

From a dev machine's key (what an agent uses) only the jobs this dev machine sent can be
steered (`job.not_yours`), and a third `boost`, `first` or `up` in a row of one project's jobs
needs the user's 2FA code: `--code -` with the code on stdin, asked at a terminal when left out
(`boost.code_needed`; coordinator/steer_rules.py, client/owner_code.py). The dashboard is not
held to either. Before a lift the command reads the node's features, and says so first when
the node is older than these rules (owner_code.py).

Each takes `--json`: one object on stdout at the end, with `job_id`, `action`, `state`,
`position`, `paused`, `boost`, `node_rules` (false: the node is older than the rules on boosts)
and, when a boost moved, `boost_taken_from` (the jobs that lost it).
The rules are the coordinator's (coordinator/job_control.py). Pausing a whole machine is `mulebox machine pause <name>` (machine_commands.py).
"""

from __future__ import annotations

import argparse
import sys

from mulebox.client import actor, json_end, owner_code
from mulebox.client.commands import connect, guarded
from mulebox.client.remote import request
from mulebox.common.protocol import MessageType

HELP = {
    "pause": "pause a job: a waiting one does not start, a running one is frozen",
    "resume": "resume a paused job",
    "first": "move a waiting job to the front of the line",
    "up": "move a waiting job one place ahead in line",
    "down": "move a waiting job one place back in line",
    "last": "move a waiting job to the end of the line",
    "boost": "give a job the machine's CPU and disk first; the machine takes no new job",
    "normal": "end a job's boost; it keeps its place in line",
}
LIFTS = ("boost", "first", "up")  # counted in a row per project (coordinator/steer_rules.py)
DONE = {
    "pause": "paused", "resume": "resumed", "first": "moved to the front of the line",
    "up": "moved one place ahead", "down": "moved one place back", "last": "moved to the end of the line",
    "boost": "boosted", "normal": "back to normal",
}


def register(sub: argparse._SubParsersAction) -> None:
    for action, text in HELP.items():
        parser = sub.add_parser(action, help=text)
        parser.add_argument("job_id")
        if action == "pause":
            actor.add_arguments(parser)
        if action in LIFTS:
            owner_code.add(parser, "a third job of one project in a row moved ahead")
        json_end.add(parser)
        parser.set_defaults(func=guarded(_control, notices=True), action=action)


def line(job_id: str, action: str, body: dict) -> str:
    """What the command says it did, with what that means for this job now."""
    state = body.get("state", "unknown")
    if action == "pause" and state == "running":
        note = "frozen on its machine within seconds; `mulebox resume` goes on where it stopped"
    elif action == "pause":
        note = "it keeps its place and does not start"
    elif action == "boost" and state != "running":
        note = "first in line, and it gets its machine to itself once it starts"
    elif body.get("position"):
        note = f"now #{body['position']} in line"
    else:
        note = f"state {state}"
    taken = body.get("boost_taken_from") or []
    if taken:
        note += (f"; {_jobs(taken)} on its machine {'is' if len(taken) == 1 else 'are'} back to "
                 "normal, as one running job per machine is boosted")
    return f"mulebox: job {job_id} {DONE[action]}: {note}"


def _jobs(ids: list[str]) -> str:
    return ("job " if len(ids) == 1 else "jobs ") + ", ".join(ids)


def _control(args: argparse.Namespace) -> int:
    who = actor.who()  # who moved or boosted it, said on its row (coordinator/line_why.py)
    said = (actor.fields(args, f"job {args.job_id}") if args.action == "pause"
            else {"by": who} if who else {})
    remote = connect()

    def call(code: dict) -> dict:
        return remote.call(request(MessageType.JOB_CONTROL, job_id=args.job_id,
                                   action=args.action, **said, **code)).body

    if args.action in LIFTS:
        body = owner_code.send(args, call, lambda: remote.call(
            request(MessageType.QUEUE_RULES, action="get")).body)
    else:
        body = call({})
    json_end.record(job_id=args.job_id, action=args.action, state=body.get("state"),
                    position=body.get("position"), paused=bool(body.get("paused")),
                    boost=bool(body.get("boost")),
                    boost_taken_from=body.get("boost_taken_from") or None,
                    node_rules=not owner_code.older_node(body))
    print(line(args.job_id, args.action, body), file=sys.stderr)
    return 0
