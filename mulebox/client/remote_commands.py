"""`mulebox remote`: this dev machine's pairing for remote access (remote_pair.py).

    mulebox remote pair [--name NAME] [--code CODE] [--json]   at home: pair, with a 2FA code
    mulebox remote list [--json]                               the node's paired devices
    mulebox remote revoke NAME [--json]                        refuse a device from now on
    mulebox remote status [--json]                             this dev machine's pairing
    mulebox remote ask [PROJECT] [--compose] [--json]          from away: the question for the owner,
                            before a job of it is refused (remote_ask.py)
    mulebox remote setup [--relay NAME] [--code CODE] [--json]  at home: every step, the
                            owner's root steps as one sudo line, then pairing
    mulebox remote projects [--set a,b | --add P | --remove P] [--device NAME] [--code CODE]
                            [--json]                           what a device may use from away
    mulebox remote add-node SSH-NAME [--projects a,b] [--code CODE] [--dev] [--json]   at home: a
                            node in another place added, or upgraded (far_node.py)
    mulebox remote nodes [on|off|status]                         nodes in other places let in or not
    mulebox remote upgrade VERSION --code - [--node NAME] [--detach] [--json]   from away: the
                            node upgrades itself to a signed release (remote_upgrade.py)
    mulebox remote upgrade --follow JOB [--json]               follow one asked earlier

Each but `upgrade` goes over the user's own ssh login at home; `upgrade` only through the relay. Pairing and any 2FA code need the person;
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

from pathlib import Path

from mulebox.client import (code_arg, far_node_commands, far_switch_commands, json_end, relay_sync, remote_ask, remote_pair, remote_projects,
                            remote_setup_run, remote_upgrade, setup_rust)
from mulebox.client.guard import UsageError
from mulebox.client.remote import Remote
from mulebox.common.error_codes import CODES
from mulebox.version import get_version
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
    pair.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows now; `-` reads it from stdin")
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
    setup = actions.add_parser("setup", help="at home: set remote access up as far as it goes "
                               "without root; the rest as one sudo line for the owner")
    setup.add_argument("--relay", metavar="NAME", help="the relay's name, such as m.example.com")
    setup.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows now, to pair; `-` reads it from stdin")
    setup.add_argument("--name", help="this dev machine's name on the node, when it pairs")
    setup.add_argument("--json", action="store_true")
    setup.set_defaults(func=guarded(_setup, kinds=remote_pair.KINDS))
    chosen = actions.add_parser("projects", help="the projects a device may use from away: "
                                "pick them at a terminal, or set them (adding asks a 2FA code)")
    chosen.add_argument("--device", help="the paired device (default: this dev machine)")
    chosen.add_argument("--set", help="the whole list, comma-separated")
    chosen.add_argument("--add", action="append", default=[], metavar="PROJECT")
    chosen.add_argument("--remove", action="append", default=[], metavar="PROJECT")
    chosen.add_argument("--compose-on", action="append", default=[], metavar="PROJECT",
                        help="let it send this project's compose jobs from away, walled (a code)")
    chosen.add_argument("--compose-off", action="append", default=[], metavar="PROJECT")
    chosen.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows now; `-` reads it from stdin")
    chosen.add_argument("--json", action="store_true")
    chosen.set_defaults(func=guarded(_projects, kinds=remote_pair.KINDS))
    remote_ask.register(actions, remote_pair.KINDS)
    far_switch_commands.register(actions, _say, read_code, _when)
    far_node_commands.register(actions, _say, read_code, _print_rows)
    upgrade = actions.add_parser("upgrade", help="from away: the node upgrades itself to a "
                                 "signed release when idle (one 2FA code)")
    upgrade.add_argument("version", nargs="?", help="the release, such as 1.160.0")
    upgrade.add_argument("--node", help="the node to upgrade (default: the cluster's one node)")
    upgrade.add_argument("--code", metavar="CODE|-", help="the code your authenticator app "
                         "shows now; `-` reads it from stdin, out of the command line")
    upgrade.add_argument("--detach", action="store_true", help="ask, and do not follow it")
    upgrade.add_argument("--follow", metavar="JOB", help="follow an upgrade asked earlier")
    json_end.add(upgrade)
    upgrade.set_defaults(func=guarded(_upgrade))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _when(at: Any) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at)) if isinstance(at, int) else "-"


def read_code() -> str:
    return getpass.getpass("mulebox: the code your authenticator app shows: ")


def _pair(args: argparse.Namespace) -> int:
    kept = remote_pair.pair(load_client_config(), _say, args.name, code_arg.read(args.code),
                            read_code)
    _say(f"paired {kept['device']} with {kept['node']}; trusted while used, until "
         f"{_when(kept['trust_ends'])} if unused (30 days unused or 90 in all, then pair again "
         "at home)")
    projects = ", ".join(kept["projects"]) or "none yet"
    _say(f"projects it may use from away: {projects}")
    _say("`mulebox remote projects` picks them from the node's projects (adding asks a code)")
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
    nodes = [{**row, "node": True} for row in reply.get("nodes") or []]
    _say(f"2FA: {reply.get('two_factor')}; "
         f"{'protected' if reply.get('protected') else 'under the node user (not protected)'}")
    if reply.get("two_factor") == "none" and reply.get("protected"):
        _say("`mulebox 2fa setup` at your terminal turns 2FA on")
    if not rows:
        _say("no device is paired; `mulebox remote pair` at home pairs this one")
    for row in [*rows, *nodes]:
        mark = "  (this dev machine)" if row.get("here") else ""
        if row.get("node"):
            mark = f"  (node; runs {', '.join(row.get('projects') or []) or 'no project yet'})"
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
    if found.get("compose") is not None:
        print(f"compose jobs from away: {', '.join(found['compose']) or 'of no project'}")
    if "relays" in found:
        print(relay_sync.line(found["relays"], found["relay_in_use"], found["through_relay"]))
    if found["through_relay"]:
        for line in remote_ask.refused_here(found):
            _say(line)
        _say("asked through the relay; `mulebox dashboard open`, Remote access, shows and changes what "
             "this dev machine may do")
    else:
        _say("`mulebox remote projects` picks the projects it may use from away")
    return 0


def _upgrade(args: argparse.Namespace) -> int:
    remote = Remote(load_client_config())
    if args.follow:
        job_id = args.follow
    elif not args.version:
        raise UsageError("name the release (`mulebox remote upgrade 1.160.0`), or `--follow JOB`")
    else:
        node = remote_upgrade.node_named(remote, args.node)
        code = code_arg.read(args.code)
        made = remote_upgrade.ask(remote, args.version, node, code, remote_upgrade.read_code,
                                  _say)
        job_id = made["job_id"]
        _say(f"upgrade {job_id}: {node} fetches {args.version} from GitHub, checks the owner's "
             "signature and installs it when no job runs")
        json_end.record(job_id=job_id, node=node, version=args.version)
        if args.detach:
            _say(f"`mulebox remote upgrade --follow {job_id}` follows it")
            return 0
    body = remote_upgrade.follow(remote, job_id, _say)
    json_end.record(job_id=job_id, node=body.get("worker"), version=body.get("version"),
                    outcome=body.get("outcome"), why=body.get("why"), steps=body.get("steps"))
    return remote_upgrade.ended(body, _say)


def _ask_relay() -> str | None:
    said = input("mulebox: is a relay set up on your VPS? Its name (such as m.example.com), "
                 "or Enter if not: ").strip()
    return said or None


def _setup(args: argparse.Namespace) -> int:
    config = load_client_config()
    person = remote_pair.interactive() and not args.json
    report = remote_setup_run.run(
        config, _say, version=get_version(), link=Path.home() / setup_rust.BIN / "mulebox-link",
        relay=args.relay, code=code_arg.read(args.code), name=args.name,
        ask_relay=_ask_relay if person else None, read_code=read_code if person else None)
    left = report.first_left()
    if args.json:
        sys.stdout.write(json.dumps(report.as_json(), indent=2) + "\n")
        return 0 if left is None else CODES[left.code].exit if left.code in CODES else 4
    for step in report.steps:
        print(step.line())
    if report.owner_line:
        _say(f"for the owner, at {config.coordinator}'s own terminal (one sudo; it asks the "
             "relay's home token and shows a 2FA QR code), then `mulebox remote setup` again:")
        print(report.owner_line)
    if left is None:
        _say("remote access is set up; start the relay: `mulebox away on --vps <vps>`")
        return 0
    raise remote_pair.error(f"{left.step}: {left.left}", left.code or "node.refused")


def _projects(args: argparse.Namespace) -> int:
    config = load_client_config()
    device = args.device or remote_projects.this_device()
    found = remote_projects.show(config, device)
    rows = found["node_projects"]
    if args.compose_on or args.compose_off:
        if args.set is not None or args.add or args.remove:
            raise remote_pair.error("change the list and the compose projects one at a time: "
                                    "`--add` first, then `--compose-on`", "usage.invalid")
        return _compose(args, config, device, found)
    wanted = [p.strip() for p in args.set.split(",") if p.strip()] if args.set is not None else None
    if wanted is None and not (args.add or args.remove):
        if args.json or not remote_pair.interactive():
            if args.json:
                sys.stdout.write(json.dumps(found, indent=2) + "\n")
            else:
                _print_rows(rows)
            return 0
        _print_rows(rows)
        try:
            wanted = remote_projects.picked(rows, input(
                "mulebox: the numbers of the projects it may use from away (Enter keeps it): "))
        except ValueError as exc:
            raise remote_pair.error(str(exc), "usage.invalid") from None
        if wanted is None:
            return 0
    new = remote_projects.changed(found["projects"], args.add, args.remove, wanted)
    reply = remote_projects.set_list(config, device, new, code_arg.read(args.code),
                                     read_code if remote_pair.interactive() else None, _say)
    _say(f"{device} may use from away: {', '.join(reply.get('projects') or []) or 'no project'}")
    if args.json:
        sys.stdout.write(json.dumps(_public(reply), indent=2) + "\n")
    return 0


def _compose(args: argparse.Namespace, config: Any, device: str, found: dict[str, Any]) -> int:
    new = remote_projects.changed(found["compose"], args.compose_on, args.compose_off, None)
    reply = remote_projects.set_list(config, device, new, code_arg.read(args.code),
                                     read_code if remote_pair.interactive() else None, _say,
                                     key="compose")
    _say(f"{device} may send compose jobs from away, walled, of: "
         f"{', '.join(reply.get('compose') or []) or 'no project'}")
    off_list = sorted(set(args.compose_on) - set(found["projects"]))
    if off_list:
        _say(f"not on its list yet, so not usable from away: {', '.join(off_list)}; "
             f"`mulebox remote projects --add {off_list[0]}` adds it (a code)")
    if args.json:
        sys.stdout.write(json.dumps(_public(reply), indent=2) + "\n")
    return 0


def _print_rows(rows: list[dict[str, Any]]) -> None:
    if not rows:
        _say("no project has run on the node yet")
    for n, row in enumerate(rows, 1):
        mark = "[x]" if row["allowed"] else "[ ]"
        compose = "  compose" if row.get("compose") else ""
        print(f"{n:>3} {mark} {row['project']:<32} {_when(row.get('last_ran'))}  "
              f"{row.get('from') or '-'}{compose}")


def _public(reply: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in reply.items() if k != "ok"}
