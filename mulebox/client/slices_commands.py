"""Job slices from the dev machine (M16.14; docs/design.md, A boost that reaches every part of a
job):

    mulebox setup <host> --slices [--json]      install the root service, then turn slices on
    mulebox machine slices status <name> [--json]
    mulebox machine slices on|off <name>        the node's `slices` setting, applied in seconds

`setup --slices` brings the node's programs to this version, then runs the steps of
slices_setup.py; when the owner's one sudo line is still needed it prints it and stops. Once the
service runs, it turns `slices` on. `status` reads what the worker reports (`slices` in the
machine list: the setting, the state, why it is unavailable, the service's version, the weight).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from mulebox.client import setup_rust, slices_setup
from mulebox.client.commands import connect, guarded
from mulebox.client.remote import request
from mulebox.client.remote_setup import Report, Step
from mulebox.common.protocol import MessageType
from mulebox.version import get_version

WAIT_S = 30.0


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def register(actions: argparse._SubParsersAction) -> None:
    """`mulebox machine slices ...`."""
    slices = actions.add_parser("slices", help="each job in a slice of its own: on, off, status")
    slices.add_argument("action", choices=("status", "on", "off"))
    slices.add_argument("name")
    slices.add_argument("--json", action="store_true", help="the state as JSON")
    slices.set_defaults(func=guarded(_machine))


def _row(name: str) -> dict[str, Any] | None:
    rows = connect().call(request(MessageType.MACHINES)).body.get("workers", [])
    return next((r for r in rows if r.get("worker") == name), None)


def status_line(name: str, row: dict[str, Any] | None) -> str:
    if row is None:
        return f"{name}: no such machine (`mulebox machine list` names them)"
    found = row.get("slices")
    if not isinstance(found, dict):
        return f"{name}: its mulebox ({row.get('version') or 'unknown'}) reports no slices"
    if found.get("state") == "on":
        return (f"{name}: on, every new job in a slice of its own (mulebox-slices "
                f"{found.get('version') or '?'}, jobs weigh {found.get('weight', 50)})")
    if found.get("setting") and found.get("state") == "unavailable":
        return (f"{name}: on in its settings but not in use: {found.get('why') or 'no reason'}; "
                f"jobs keep today's layout. `mulebox setup <host> --slices` installs the service")
    return f"{name}: off (`mulebox machine slices on {name}` turns it on)"


def set_slices(name: str, on: bool) -> dict[str, Any]:
    """The node's `slices` setting changed; the coordinator's settings view after it."""
    remote = connect(owner=True)
    view = remote.call(request(MessageType.NODE_SETTINGS, worker=name, slices=on)).body
    deadline = time.monotonic() + WAIT_S
    while view.get("pending") and view.get("online") and not view.get("error") \
            and time.monotonic() < deadline:
        time.sleep(1.0)
        view = remote.call(request(MessageType.NODE_SETTINGS, worker=name)).body
    return view


def _machine(args: argparse.Namespace) -> int:
    if args.action != "status":
        view = set_slices(args.name, args.action == "on")
        if view.get("error"):
            _say(f"{args.name} could not apply it: {view['error']}")
            return 1
        if view.get("pending"):
            _say(f"{args.name} applies it when it is back online")
        else:
            _say(f"slices {args.action} on {args.name}, from its next job")
    row = _row(args.name)
    if args.json:
        print(json.dumps({"worker": args.name, "slices": (row or {}).get("slices")},
                         sort_keys=True))
    else:
        print(status_line(args.name, row))
    return 0 if row is not None else 1


def setup(host: str, as_json: bool, link: Path | None = None) -> int:
    """`mulebox setup <host> --slices`."""
    version = get_version()
    link = link or Path.home() / setup_rust.BIN / "mulebox-link"
    _say(f"bringing mulebox's programs on {host} to {version}")
    setup_rust.run(host, _say, version)
    report = slices_setup.run(host, _say, version=version, link=link)
    name = slices_setup.node_name(slices_setup.node_state(host)) if report.ready else None
    if report.ready and name:
        view = set_slices(name, True)
        report.steps.append(Step("setting", not view.get("pending") and not view.get("error"),
                                 f"slices on in {name}'s settings" if not view.get("pending")
                                 else f"slices on for {name}, applied when it is online",
                                 view.get("error") or ""))
    elif report.ready:
        report.steps.append(Step("setting", False, "the node's name was not found in its "
                                 "node.toml", "`mulebox machine slices on <name>`", "agent"))
    _print(report, as_json)
    return 0 if report.ready else 3


def _print(report: Report, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report.as_json(), sort_keys=True))
        return
    for step in report.steps:
        print(step.line())
    if report.owner_line:
        print("\nThe owner runs, once, at the node's terminal:\n  " + report.owner_line)
