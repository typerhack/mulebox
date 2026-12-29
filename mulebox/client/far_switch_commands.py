"""`mulebox remote nodes`: the owner's nodes in other places let in or not (client/far_switch.py).

    mulebox remote nodes on [--code CODE|-] [--vps NAME] [--json]   at home, with a 2FA code
    mulebox remote nodes off [--json]                               no code: lowers exposure
    mulebox remote nodes [status] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from typing import Any

from mulebox.client import away, code_arg, far_switch, relays, remote_pair
from mulebox.client.guard import guarded
from mulebox.client.remote_pair import RemoteUsage
from mulebox.common.config import load_client_config

Say = Callable[[str], None]


def register(actions: argparse._SubParsersAction, say: Say, read_code: Callable[[], str],
             when: Callable[[Any], str]) -> None:
    p = actions.add_parser("nodes", help="let in your nodes in other places, or not: on (at home, "
                                         "with a 2FA code), off or status")
    p.add_argument("switch", nargs="?", choices=("on", "off", "status"), default="status")
    p.add_argument("--code", metavar="CODE|-", help="the code your authenticator app shows now; "
                   "`-` reads it from stdin")
    p.add_argument("--vps", help="the ssh name of the relay's VPS (kept for next time)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(lambda args: _run(args, say, read_code, when),
                                kinds=remote_pair.KINDS))


def _run(args: argparse.Namespace, say: Say, read_code: Callable[[], str],
         when: Callable[[Any], str]) -> int:
    config, target = load_client_config(), away.vps(args.vps)
    if args.switch == "on":
        if target is None and not relays.known():
            raise RemoteUsage("the relay's VPS is not known here", error_code="remote.vps_unknown")
        done = far_switch.turn_on(config, target, code_arg.read(args.code),
                                  read_code if remote_pair.interactive() else None, say)
        if not done["connected"]:
            say("the gateway has not reached the relay yet; `mulebox remote nodes` shows when it "
                "has")
    elif args.switch == "off":
        done = far_switch.turn_off(config, target, say)
    else:
        done = far_switch.status(config, target)
        if not args.json:
            reached = "reached" if done["connected"] else "not reached"
            print(f"nodes in other places are let in since {when(done['since'])}; the relay is "
                  f"{done['relay']} and {reached} by the gateway" if done["nodes"] else
                  f"nodes in other places are not let in; the relay is {done['relay']}")
    if args.json:
        sys.stdout.write(json.dumps(done, indent=2) + "\n")
    return 0
