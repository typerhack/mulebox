"""`mulebox 2fa`: the owner's two-factor codes (two_factor_setup.py).

    mulebox 2fa setup [--on-page] [--json]   turn them on, no relay needed: the QR code here, or a
                                             one-time key for the dashboard's Settings
    mulebox 2fa status [--json]              whether they are on

`setup` needs the person at a terminal; with none it prints the line they run themselves.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mulebox.client import remote_pair, setup_rust, two_factor_setup
from mulebox.client.guard import guarded
from mulebox.client.remote_setup import Report
from mulebox.common.config import load_client_config
from mulebox.common.error_codes import CODES
from mulebox.version import get_version


def register(sub: argparse._SubParsersAction) -> None:
    top = sub.add_parser("2fa", help="two-factor codes from your phone: turn them on, or see "
                                     "whether they are on")
    actions = top.add_subparsers(dest="two_factor_command", metavar="<action>", required=True)
    setup = actions.add_parser("setup", help="at home: turn 2FA on (one sudo step on the node, "
                                             "then a QR code for your authenticator app)")
    setup.add_argument("--on-page", action="store_true",
                       help="end with a one-time key instead, and scan the QR code on the "
                            "dashboard, in Settings, 2FA")
    setup.add_argument("--json", action="store_true")
    setup.set_defaults(func=guarded(_setup, kinds=remote_pair.KINDS))
    status = actions.add_parser("status", help="whether 2FA is on")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=guarded(_status, kinds=remote_pair.KINDS))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _ended(report: Report, args: argparse.Namespace, waiting_is_fine: bool = False) -> int:
    left = report.first_left()
    if args.json:
        sys.stdout.write(json.dumps(report.as_json(), indent=2) + "\n")
        return 0 if left is None else CODES[left.code].exit
    for step in report.steps:
        print(step.line())
    if report.owner_line:
        _say("for the owner, at the node's own terminal (one sudo), then `mulebox 2fa status`:")
        print(report.owner_line)
    if left is None or waiting_is_fine:
        return 0
    raise remote_pair.error(f"{left.step}: {left.left}", left.code)


def _at_terminal() -> bool:
    return remote_pair.interactive() and sys.stdout.isatty()


def _setup(args: argparse.Namespace) -> int:
    person = _at_terminal() and not args.json
    report = two_factor_setup.run(
        load_client_config(), _say, version=get_version(), on_page=args.on_page, person=person,
        link=Path.home() / setup_rust.BIN / "mulebox-link")
    last = report.steps[-1]
    return _ended(report, args, waiting_is_fine=person and args.on_page
                  and last.found.endswith("one-time key"))


def _status(args: argparse.Namespace) -> int:
    said = remote_pair.listing(load_client_config())
    step = two_factor_setup.step_of(said)
    if args.json:
        sys.stdout.write(json.dumps({"on": step.done, "since": said.get("two_factor_since"),
                                     "key_until": said.get("two_factor_key_until")}) + "\n")
    else:
        print(step.found + (f"; {step.left}" if step.left else ""))
    return 0
