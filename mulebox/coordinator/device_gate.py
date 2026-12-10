"""The node's side of a dev machine's device key: `ssh-gate --device` and `authorize-device`.

`ssh-gate --device <name>` is what the device key's line forces (device_keys.py): it runs the one
request the key asked for, as the `lan-device` principal named on that line, and refuses
anything else with `device.key_refused` and exit 2. `authorize-device` writes, lists and removes
such lines; the dev machine runs it over the owner's own ssh (`mulebox device add|list|remove`).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

from mulebox.common import error_report
from mulebox.common.config import load_node_config
from mulebox.common.config_node import DEFAULT_DASHBOARD_PORT
from mulebox.common.errors import MuleboxError
from mulebox.coordinator import device_keys, principal, rpc
from mulebox.version import get_version

EXIT_USAGE = 2
KINDS = (((MuleboxError,), EXIT_USAGE, "device.key_refused"),)
WithStore = Callable[[argparse.Namespace, Callable], int]


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("authorize-device",
                       help="let a dev machine's device key (on stdin) reach this coordinator, "
                            "for mulebox's requests and the dashboard's tunnel only")
    p.add_argument("name", nargs="?", help="the dev machine's name")
    p.add_argument("--remove", action="store_true", help="take its key off instead")
    p.add_argument("--list", action="store_true", help="list the device keys here (JSON)")
    p.add_argument("--node-config", type=Path, default=None, help=argparse.SUPPRESS)
    p.set_defaults(func=_authorize)


def gate(args: argparse.Namespace, with_store: WithStore) -> int:
    """Run what a device key asked for, as that device; refuse anything else."""
    try:
        name = device_keys.checked_name(args.device)
        caller = principal.lan_device(name, device_keys.fingerprint_of(name, Path.home()))
        command, words = device_keys.gate_command(os.environ.get("SSH_ORIGINAL_COMMAND"))
    except device_keys.DeviceRefused as exc:
        return error_report.report(exc, KINDS)
    if command == "version":
        print(get_version())
        return 0
    if command == "project-list":
        from mulebox import cli  # the node's own `project-home list --json`; cli imports us

        return cli.main(["project-home", "list", "--json"])
    io = (sys.stdin.buffer, sys.stdout.buffer, sys.stderr)
    actions = {
        "rpc": lambda store, staging: rpc.run_rpc(
            store, staging, *io, cluster_slots=args.cluster_slots, dashboard=args.dashboard,
            caller=caller),
        "rpc-upload": lambda store, staging: rpc.run_upload(
            store, staging, words[0], words[1], *io, caller=caller),
        "rpc-upload-plan": lambda store, staging: rpc.run_upload_plan(
            store, staging, words[0], *io, caller=caller),
        "rpc-upload-delta": lambda store, staging: rpc.run_upload_delta(
            store, staging, words[0], words[1], words[2], *io, caller=caller),
        "rpc-download-files": lambda store, staging: rpc.run_download(
            store, staging, words[0], sys.stdout.buffer, sys.stderr, kept=True, caller=caller),
    }
    return with_store(args, actions[command])


def _authorize(args: argparse.Namespace) -> int:
    home = Path.home()
    try:
        if args.list:
            print(json.dumps([vars(found) for found in device_keys.listing(home)]))
            return 0
        if not args.name:
            raise device_keys.DeviceRefused("name the device", error_code="device.key_invalid")
        if args.remove:
            gone = device_keys.deauthorize(args.name, home)
            print(f"mulebox: {'took off' if gone else 'there was no'} device key of {args.name}",
                  file=sys.stderr)
            return 0
        path = device_keys.authorize(args.name, sys.stdin.read(), home, _dashboard_port(args))
    except (MuleboxError, OSError) as exc:
        return error_report.report(exc, KINDS, exit_code=EXIT_USAGE,
                                   default_code="device.key_invalid")
    print(f"mulebox: {args.name} may now reach this coordinator with its device key ({path})",
          file=sys.stderr)
    return 0


def _dashboard_port(args: argparse.Namespace) -> int:
    """The port the dashboard serves on 127.0.0.1 here, which the device's tunnel may reach."""
    try:
        return int(load_node_config(args.node_config).dashboard.get("port",
                                                                    DEFAULT_DASHBOARD_PORT))
    except MuleboxError:
        return DEFAULT_DASHBOARD_PORT  # no node.toml: the dashboard's default
