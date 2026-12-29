"""`mulebox away`: remote access on or off, both locks at once (client/away.py).

    mulebox away on [--for 12h] [--code CODE] [--vps NAME] [--json]   at home, with a 2FA code
    mulebox away on --always [...]                 the same, until turned off: always connected
    mulebox away off [--json]                                         no code: lowers exposure
    mulebox away [status] [--json]                                    what is on, until when
    mulebox away on|off --relay NAME                with several relays: that one; without a name `on` is
                                                    this dev machine's own relay, `off` all of them

On needs the owner: a code of the authenticator app, asked at a terminal or given with `--code`.
An agent may run off and status alone, and asks its user for a code before on (design.md,
Agents and people).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from mulebox.client import away, code_arg, json_end, relays, remote_pair, trust_note
from mulebox.client.guard import guarded
from mulebox.client.remote_commands import read_code
from mulebox.client.remote_pair import RemoteUsage
from mulebox.common import ssh, units
from mulebox.common.config import ClientConfig, load_client_config


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("away", help="remote access on or off: the relay on the VPS and the "
                                    "node's gateway together")
    actions = p.add_subparsers(dest="away_command", metavar="<action>")
    on = actions.add_parser("on", help="at home: on for a time (12h unless --for), with a code "
                                       "from your authenticator app")
    on.add_argument("--for", dest="for_", metavar="TIME",
                    help="how long, such as 30m, 12h or 2d (at most 7d)")
    on.add_argument("--always", action="store_true", help="until you turn it off, after a restart of "
                    "the node or the VPS too: always connected")
    on.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows "
                    "now; `-` reads it from stdin")
    on.add_argument("--vps", help="the ssh name of the relay's VPS (kept for next time)")
    on.add_argument("--relay", metavar="NAME", help="with several relays: which one (this dev machine's "
                    "own when left out)")
    json_end.add(on)
    on.set_defaults(func=guarded(_on, kinds=remote_pair.KINDS))
    off = actions.add_parser("off", help="off now, both locks (no code)")
    off.add_argument("--vps", help="the ssh name of the relay's VPS (kept for next time)")
    off.add_argument("--relay", metavar="NAME", help="with several relays: that one alone, not all")
    off.add_argument("--json", action="store_true")
    off.set_defaults(func=guarded(_off, kinds=remote_pair.KINDS))
    status = actions.add_parser("status", help="what is on, and until when")
    status.add_argument("--vps", help="the ssh name of the relay's VPS (kept for next time)")
    status.add_argument("--relay", metavar="NAME", help="with --vps and several relays: whose VPS it is")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=guarded(_status, kinds=remote_pair.KINDS))
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(func=guarded(_status, kinds=remote_pair.KINDS), vps=None, relay=None)


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _on(args: argparse.Namespace) -> int:
    seconds = None
    if args.for_:
        seconds = units.length_s(args.for_)
        if seconds is None:
            raise RemoteUsage(f"--for takes a time such as 30m, 12h or 2d, not {args.for_!r}",
                              error_code="usage.invalid")
        if args.always:
            raise RemoteUsage("--for and --always say two lengths: give one",
                              error_code="usage.invalid")
    config = load_client_config()
    relay = _named(config, args.relay) if args.relay else relays.mine()
    target = away.vps(args.vps, relay)
    if target is None:
        if args.relay is None:
            raise RemoteUsage("the relay's VPS is not known here", error_code="remote.vps_unknown")
        raise RemoteUsage(f"the VPS of the relay {args.relay} is not known here", error_code="remote.vps_unknown",
                          fix=f"give it once: `mulebox away on --relay {args.relay} --vps <ssh name>`")
    done = away.turn_on(config, target, seconds, code_arg.read(args.code),
                        read_code if remote_pair.interactive() else None, _say,
                        always=args.always, relay=relay)
    if not done["connected"]:
        _say("the gateway has not reached the relay yet; `mulebox away status` shows when it "
             "has")
    trust_note.say(config.coordinator)
    json_end.record(**done)
    return 0


def _named(config: ClientConfig, name: str) -> str | None:
    """The id of the relay called `name`; None from a gateway that knows one alone, whose name it is. When
    the node is out of reach, the names last heard here."""
    try:
        found = relays.rows(remote_pair.ask(config, {"command": "away_status"}))
        relays.heard(found)
    except (ssh.SSHUnavailable, ssh.RemoteTimeout):
        found = [{"id": i, "name": called} for i, called in relays.names().items()]
        if not found:
            raise
    return relays.named(found, name)["id"]


def _off(args: argparse.Namespace) -> int:
    config = load_client_config()
    relay = _named(config, args.relay) if args.relay else None
    done = away.turn_off(config, away.vps(args.vps, relay), _say, relay=relay)
    if args.json:
        sys.stdout.write(json.dumps(done, indent=2) + "\n")
    return 0


def _status(args: argparse.Namespace) -> int:
    config = load_client_config()
    if args.vps:
        away.vps(args.vps, _named(config, args.relay) if args.relay else relays.mine())
    found = away.status(config, away.vps(None))
    if args.json:
        sys.stdout.write(json.dumps(found, indent=2) + "\n")
        return 0
    trust_note.say(config.coordinator)
    if "relays" in found:
        for row in found["relays"]:
            print(_line(row))
        return 0
    if not found["away"]:
        print(f"away mode is off; the relay is {found['relay']}")
        return 0
    until = "until you turn it off (always connected)" if found["always"] else "until " + _when(
        found["until"])
    reached = "reached" if found["connected"] else "not reached yet"
    print(f"away mode is on {until}; the relay is {found['relay']} and {reached} by the "
          "gateway")
    ends = found["relay_until"]
    if ends and (found["always"] or ends < found["until"]):
        print(f"the relay stops by itself at {_when(ends)}, before that")
    return 0


def _line(row: dict[str, Any]) -> str:
    """One relay of several."""
    if not row["away"]:
        return f"{row['name']}: off; the relay is {row['relay']}"
    until = "always connected" if row["always"] else f"on until {_when(row['until'])}"
    reached = "reached" if row["connected"] else "not reached yet"
    ends, sooner = row["relay_until"], ""
    if ends and (row["always"] or ends < row["until"]):
        sooner = f", and stops by itself at {_when(ends)}, before that"
    return f"{row['name']}: {until}; the relay is {row['relay']} and {reached} by the gateway{sooner}"


def _when(at: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
