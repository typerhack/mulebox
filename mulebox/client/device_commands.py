"""`mulebox device`: this dev machine's key of mulebox's own (client/device_key.py).

    mulebox device add [--name NAME]   make it, put it on the node, use it from now on
    mulebox device list [--json]       the device keys on the node; `here` marks this one
    mulebox device remove [NAME]       take a key off the node (this dev machine's by default)

`mulebox setup` runs `add` by itself. Each talks to the node over the user's own ssh login.
"""

from __future__ import annotations

import argparse
import json
import sys

from mulebox.client import device_key
from mulebox.client.guard import guarded
from mulebox.common.config import load_client_config


def register(sub: argparse._SubParsersAction) -> None:
    device = sub.add_parser("device", help="this dev machine's own key for the node: it runs "
                                           "only mulebox's requests, never a shell")
    actions = device.add_subparsers(dest="device_command", metavar="<action>", required=True)
    add = actions.add_parser("add", help="make the key, put it on the node and use it")
    add.add_argument("--name", help="this dev machine's name on the node (default: its host name)")
    add.set_defaults(func=guarded(_add))
    listing = actions.add_parser("list", help="the device keys on the node")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=guarded(_list))
    remove = actions.add_parser("remove", help="take a device key off the node; this dev "
                                               "machine's goes back to your own ssh login")
    remove.add_argument("name", nargs="?", help="default: this dev machine's")
    remove.set_defaults(func=guarded(_remove))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _add(args: argparse.Namespace) -> int:
    device_key.add(load_client_config(), _say, args.name)
    return 0


def _remove(args: argparse.Namespace) -> int:
    device_key.remove(load_client_config(), _say, args.name)
    return 0


def _list(args: argparse.Namespace) -> int:
    rows = device_key.listing(load_client_config())
    if args.json:
        sys.stdout.write(json.dumps(rows, indent=2) + "\n")
        return 0
    if not rows:
        _say("no device key on the node; `mulebox device add` makes this dev machine's")
    for row in rows:
        mark = "  (this dev machine)" if row["here"] else ""
        port = f"dashboard port {row['port']}" if row.get("port") else "no dashboard port"
        print(f"{row['name']:<28} {row['key_type']} {row['fingerprint']}  {port}{mark}")
    return 0
