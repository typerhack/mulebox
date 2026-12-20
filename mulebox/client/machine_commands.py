"""`mulebox machine`: the nodes of the queue, from the dev machine (docs/install.md).

    mulebox machine list
    mulebox machine drain <name> [--wait]    (also `machine pause`)
    mulebox machine resume <name>
    mulebox machine remove <name>
    mulebox machine check <name>     the node's health checks, run now (machine_health.py)
    mulebox machine slices status|on|off <name>   each job in a slice of its own (slices_commands.py)
    mulebox machine config <name> [--slots N] [--priority P] [--cancel] [--wait]  (machine_config.py)

`drain` lets a machine finish its jobs and take no new ones; `--wait` returns once they ended.
`remove` makes the coordinator forget a machine that is stopped and has no jobs, and takes its
key off the coordinator (coordinator/machine_api.py, coordinator/worker_keys.py).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from mulebox.client import actor, machine_config, machine_health, slices_commands
from mulebox.client.commands import connect, guarded
from mulebox.client.remote import Remote, request
from mulebox.client.setup_worker import marker_name
from mulebox.common import internet, pause_text, ssh, units
from mulebox.common.protocol import MessageType

POLL_S = 5.0
KEY_TIMEOUT_S = 30


def register(sub: argparse._SubParsersAction) -> None:
    machine = sub.add_parser("machine",
                             help="list, pause (drain), resume, configure or remove nodes")
    actions = machine.add_subparsers(dest="machine_command", metavar="<action>", required=True)
    listed = actions.add_parser("list", help="every machine, online or not")
    listed.add_argument("--json", action="store_true",
                        help="every node as the coordinator reports it, with its state")
    listed.set_defaults(func=guarded(_list))
    drain = actions.add_parser("drain", aliases=["pause"],
                               help="let a machine finish its jobs and take no new ones")
    drain.add_argument("name")
    drain.add_argument("--wait", action="store_true", help="return once its jobs have ended")
    actor.add_arguments(drain)
    drain.set_defaults(func=guarded(_drain))
    resume = actions.add_parser("resume", help="let a drained machine take jobs again")
    resume.add_argument("name")
    resume.set_defaults(func=guarded(_resume))
    remove = actions.add_parser("remove", help="forget a stopped machine and take its key off")
    remove.add_argument("name")
    remove.set_defaults(func=guarded(_remove))
    machine_config.register(actions)
    machine_health.register(actions)
    slices_commands.register(actions)


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _act(remote: Remote, name: str, action: str, **said: Any) -> list[str]:
    reply = remote.call(request(MessageType.MACHINE, worker=name, action=action, **said))
    return list(reply.body["running"])


def state(row: dict) -> str:
    if row.get("dev") and not row.get("draining"):
        return "dev" if row.get("online") else "dev, offline"
    if row.get("draining"):
        return "draining" if row.get("online") else "drained, offline"
    if not row.get("online"):
        return "offline"
    return machine_health.state(row.get("health")) or "online"


def percent(value: float | None) -> str:
    return "-" if value is None else f"{value:.0f}%"


def per_second(kib_s: float | None) -> str:
    """Network in or out over the machine's physical interfaces (common/netdev.py)."""
    return "-" if kib_s is None else units.rate_kib(kib_s)


def _list(args: argparse.Namespace) -> int:
    rows = connect().call(request(MessageType.MACHINES)).body.get("workers", [])
    if args.json:
        print(json.dumps([{**row, "state": state(row)} for row in rows], sort_keys=True))
        return 0
    if not rows:
        print("no machines yet")
        return 0
    print(f"{'NAME':<20} {'STATE':<17} {'SLOTS':>5} {'PRIORITY':<9} {'CPU':>5} {'MEM':>5} {'NET IN':>13} "
          f"{'NET OUT':>13}  {'VERSION':<9} OFFERS")
    for row in rows:
        load = row.get("load") or {}
        print(f"{row['worker']:<20} {state(row):<17} {row.get('slots') or '-':>5} "
              f"{row.get('priority') or '-':<9} "
              f"{percent(load.get('cpu_pct')):>5} {percent(load.get('mem_pct')):>5} "
              f"{per_second(load.get('net_in_kib_s')):>13} "
              f"{per_second(load.get('net_out_kib_s')):>13}  "
              f"{row.get('version') or '-':<9} {', '.join(row.get('capabilities') or []) or '-'}")
    for row in rows:  # what is wrong, and its fix, under the table
        if row.get("draining") and "drain_note" in row:
            print(f"{row['worker']}: paused {pause_text.describe(row['drain_note'])}; "
                  f"`mulebox machine resume {row['worker']}` lets it take jobs")
        if row.get("online"):
            for line in machine_health.problem_lines(row["worker"], row.get("health")):
                print(line)
            if said := internet.sentence(row["worker"], row.get("internet")):
                print(f"  {said}")
    return 0


def _drain(args: argparse.Namespace) -> int:
    said = actor.fields(args, f"machine {args.name}")
    remote = connect(owner=True)
    running = _act(remote, args.name, "drain", **said)
    _say(f"{args.name} takes no new jobs; `mulebox machine resume {args.name}` undoes it")
    told = None
    while running and args.wait:
        if len(running) != told:
            told = len(running)
            _say(f"waiting for {told} job(s) on {args.name}: {', '.join(running)}")
        time.sleep(POLL_S)
        running = _act(remote, args.name, "drain")
    if running:
        _say(f"{len(running)} job(s) still on it: {', '.join(running)}")
    else:
        _say(f"{args.name} has no jobs")
    return 0


def _resume(args: argparse.Namespace) -> int:
    _act(connect(owner=True), args.name, "resume")
    _say(f"{args.name} takes jobs again")
    return 0


def _remove(args: argparse.Namespace) -> int:
    remote = connect(owner=True)
    _act(remote, args.name, "remove")
    _say(f"{remote.target} forgot {args.name}")
    result = ssh.run_remote(remote.target, [remote.program, "authorize-worker",
                                            marker_name(args.name), "--remove"],
                            timeout_s=KEY_TIMEOUT_S, connect_timeout_s=remote.connect_timeout_s,
                            check=False)
    note = result.stderr.decode("utf-8", errors="replace").strip()
    _say(note.removeprefix("mulebox: ") if result.exit_code == 0 else
         f"its key could not be taken off ({note}); remove the line ending in "
         f"`mulebox-worker:{marker_name(args.name)}` from ~/.ssh/authorized_keys on {remote.target}")
    return 0
