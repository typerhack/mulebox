"""`mulebox remote`: this dev machine's pairing for remote access (remote_pair.py).

    mulebox remote pair [--name NAME] [--code CODE] [--json]   at home: pair, with a 2FA code
    mulebox remote list [--json]                               the node's paired devices
    mulebox remote revoke NAME [--json]                        refuse a device from now on
    mulebox remote status [--json]                             this dev machine's pairing

Each goes over the user's own ssh login at home. Pairing and any 2FA code need the person;
list, status and revoke (which lowers exposure) an agent may run alone (design.md, Agents and
people).
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
import time
from typing import Any

from mulebox.client import json_end, remote_pair
from mulebox.client.guard import guarded
from mulebox.common.config import load_client_config


def register(sub: argparse._SubParsersAction) -> None:
    remote = sub.add_parser("remote", help="pair this dev machine for remote access, and see or "
                                           "revoke paired devices")
    actions = remote.add_subparsers(dest="remote_command", metavar="<action>", required=True)
    pair = actions.add_parser("pair", help="at home: pair this dev machine (needs your "
                                           "authenticator app; the first time, sets it up)")
    pair.add_argument("--name", help="its name on the node (default: its device name or host "
                                     "name)")
    pair.add_argument("--code", help="the code your authenticator app shows now")
    json_end.add(pair)
    pair.set_defaults(func=guarded(_pair, kinds=remote_pair.KINDS))
    listing = actions.add_parser("list", help="the devices paired with the node")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=guarded(_list, kinds=remote_pair.KINDS))
    revoke = actions.add_parser("revoke", help="refuse a paired device from now on (no code)")
    revoke.add_argument("name")
    revoke.add_argument("--json", action="store_true")
    revoke.set_defaults(func=guarded(_revoke, kinds=remote_pair.KINDS))
    status = actions.add_parser("status", help="this dev machine's pairing and its trust")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=guarded(_status, kinds=remote_pair.KINDS))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _when(at: Any) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at)) if isinstance(at, int) else "-"


def _read_code() -> str:
    return getpass.getpass("mulebox: the code your authenticator app shows: ")


def _pair(args: argparse.Namespace) -> int:
    kept = remote_pair.pair(load_client_config(), _say, args.name, args.code, _read_code)
    _say(f"paired {kept['device']} with {kept['node']}; trusted while used, until "
         f"{_when(kept['trust_ends'])} if unused (30 days unused or 90 in all, then pair again "
         "at home)")
    projects = ", ".join(kept["projects"]) or "none yet"
    _say(f"projects it may use from away: {projects}")
    json_end.record(device=kept["device"], fingerprint=kept["fingerprint"],
                    gateway_pin=kept["gateway_pin"], projects=kept["projects"],
                    trust_ends=kept["trust_ends"], protected=kept["protected"])
    return 0


def _list(args: argparse.Namespace) -> int:
    reply = remote_pair.listing(load_client_config())
    if args.json:
        sys.stdout.write(json.dumps(_public(reply), indent=2) + "\n")
        return 0
    rows = reply.get("devices", [])
    _say(f"2FA: {reply.get('two_factor')}; "
         f"{'protected' if reply.get('protected') else 'under the node user (not protected)'}")
    if reply.get("two_factor") == "none" and reply.get("protected"):
        _say("2FA is set up by the last line of the sudo step on the node (`mulebox-gateway "
             "... init`): docs/install.md, Pairing a dev machine")
    if not rows:
        _say("no device is paired; `mulebox remote pair` at home pairs this one")
    for row in rows:
        mark = "  (this dev machine)" if row.get("here") else ""
        until = (f"until {_when(row.get('trust_ends'))}" if row.get("state") == "trusted"
                 else f"since {_when(row.get('revoked_at') or row.get('trust_ends'))}")
        print(f"{row['name']:<28} {row['state']:<8} {until}  {row.get('short')}{mark}")
    return 0


def _revoke(args: argparse.Namespace) -> int:
    reply = remote_pair.revoke(load_client_config(), args.name, _say)
    if args.json:
        sys.stdout.write(json.dumps(_public(reply), indent=2) + "\n")
    return 0


def _status(args: argparse.Namespace) -> int:
    found = remote_pair.status(load_client_config())
    if args.json:
        sys.stdout.write(json.dumps(found, indent=2) + "\n")
        return 0
    if not found["paired"]:
        _say("this dev machine is not paired; `mulebox remote pair` at home pairs it")
        return 0
    print(f"{found['device']} paired with {found['node']}: {found['state']}, trust until "
          f"{_when(found.get('trust_ends'))} if unused; projects: "
          f"{', '.join(found.get('projects') or []) or 'none'}")
    return 0


def _public(reply: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in reply.items() if k != "ok"}
