"""`mulebox relay`: the relay on a VPS, for remote access (docs/relay.md). plan and check only
read and need no root, so an agent runs them; install, uninstall, on, off, home and
cloudflare-ips change the VPS and need root, the owner's yes.

    mulebox relay plan [OPTIONS] [--print] [--json] [--uninstall [--purge]]
    mulebox relay install [OPTIONS] [--expect DIGEST] [--json]
        OPTIONS: --name NAME | --ip ADDRESS, --web-server nginx|caddy|other, --cdn none|cloudflare,
                 --cert F --key F, --email E, --port P, --binary F, --cloudflare-ips F,
                 --docker [--image REF]   the relay's image in Docker, not a program
    mulebox relay check [NAME] [--vps SSH_NAME] [--here] [--json]
    mulebox relay uninstall [--purge] [--json]
    mulebox relay on [--for TIME] | off       start (for a time, else until off) or stop it
    mulebox relay status [--json]             installed, on, homes connected; no root needed
    mulebox relay home add NAME [--replace] | list [--json] | remove NAME
    mulebox relay cloudflare-ips [--from F]   Cloudflare's ranges fetched again
    mulebox relay serve [--config F]          the relay in the foreground, to try it
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from mulebox.client import guard
from mulebox.common import error_codes, rust_bins, ssh, units
from mulebox.relay import check, check_here, command_link, decoy, homes, install, paths, state, sudo_rule, \
    uninstall, webserver
from mulebox.relay.errors import RelayError
from mulebox.relay.plan import describe
from mulebox.relay.system import System
from mulebox.version import get_version

MOST_S = 7 * 86_400  # the longest end time the relay takes (crates/mulebox-relay, until.rs)


def guarded(handler: guard.Handler) -> guard.Handler:
    """guard.guarded, with each relay error's exit code from the code table."""

    def run(args: argparse.Namespace) -> int:
        try:
            return handler(args)
        except RelayError as exc:
            code = error_codes.CODES.get(exc.error_code or "relay.failed")
            return guard.fail(exc, args, exit_code=code.exit if code else 1,
                              default_code="relay.failed")

    return guard.guarded(run)


def register(sub: argparse._SubParsersAction) -> None:
    relay = sub.add_parser("relay", help="the relay on a VPS for remote access: plan, install, "
                                         "check, switch")
    acts = relay.add_subparsers(dest="relay_command", metavar="<action>", required=True)
    p = acts.add_parser("plan", help="on the VPS, read-only: what it has, and every change "
                                     "install would make (no root)")
    _options(p)
    p.add_argument("--print", action="store_true",
                   help="only the web server's site for the relay, to add by hand")
    p.add_argument("--uninstall", action="store_true", help="what uninstall would take away")
    p.add_argument("--purge", action="store_true", help="with --uninstall: and the homes")
    p.set_defaults(func=guarded(_plan))
    p = acts.add_parser("install", help="on the VPS, as root: carry out the plan (the relay "
                                        "stays off until `mulebox relay on`)")
    _options(p)
    p.add_argument("--expect", metavar="DIGEST",
                   help="refuse unless the plan is still the one `plan` showed with this digest")
    p.set_defaults(func=guarded(_install))
    p = acts.add_parser("uninstall", help="on the VPS, as root: take away what install wrote")
    p.add_argument("--purge", action="store_true",
                   help="also the homes, the system user and the certificate")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_uninstall))
    p = acts.add_parser("check", help="read-only, from anywhere: DNS, HTTPS, the 404s, and with "
                                      "--vps the relay's own side")
    p.add_argument("name", nargs="?", help="the relay's name, such as m.example.com")
    p.add_argument("--vps", metavar="SSH_NAME",
                   help="also the VPS's half, over ssh (read-only, no sudo)")
    p.add_argument("--here", action="store_true", help="on the VPS: its own half")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_check))
    for word, text in (("on", "start the relay (as root)"), ("off", "stop the relay (as root): "
                                                            "all remote access ends")):
        p = acts.add_parser(word, help=text)
        if word == "on":
            p.add_argument("--for", dest="for_", metavar="TIME", help="how long, such as 30m, 3h or "
                           "2d (at most 7d); left out: until switched off")
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=guarded(_switch), on=word == "on")
    p = acts.add_parser("status", help="installed, on, and the homes connected now")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_status))
    _homes(acts)
    p = acts.add_parser("cloudflare-ips", help="fetch Cloudflare's address ranges again (as root)")
    p.add_argument("--from", dest="source", help="the ranges from a file, one per line")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_cloudflare))
    p = acts.add_parser("serve", help="run the relay in the foreground (its service does this)")
    p.add_argument("--config", default=paths.SETTINGS)
    p.set_defaults(func=guarded(_serve))


def _options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--name", help="the relay's own name, such as m.example.com")
    p.add_argument("--ip", help="with no domain: the VPS's public IPv4 address, for a name "
                                "under sslip.io (found by itself when left out)")
    p.add_argument("--web-server", choices=(*webserver.KINDS, webserver.OTHER),
                   help="the web server serving 80 and 443 (default: the one running); other: any "
                   "other one, which you set up yourself from the rules this prints")
    p.add_argument("--cdn", choices=("none", "cloudflare"), default="none",
                   help="cloudflare: the name is proxied by Cloudflare (default none)")
    p.add_argument("--cert", help="a certificate file (PEM), such as a Cloudflare origin "
                                  "certificate; default: Caddy's own, or Let's Encrypt's "
                                  "through certbot with nginx")
    p.add_argument("--key", help="the certificate's private key file (PEM)")
    p.add_argument("--email", help="Let's Encrypt's contact address, with certbot (optional)")
    p.add_argument("--port", type=int, default=paths.PORT,
                   help=f"the loopback port the relay listens on (default {paths.PORT})")
    p.add_argument("--binary", help="a mulebox-relay program to use in place of the release's")
    p.add_argument("--docker", action="store_true", help="run the release's image in Docker, "
                   "in place of a system user and program (docs/relay.md, In Docker)")
    p.add_argument("--image", help="with --docker: an image on this VPS in place of the release's")
    p.add_argument("--cloudflare-ips", help="Cloudflare's ranges from a file, not fetched")
    p.add_argument("--owner", help="the user on the VPS who may switch the relay with no "
                                   "password (`mulebox away` over ssh); default: the user who "
                                   "ran sudo")
    p.add_argument("--json", action="store_true")


def _opts(args: argparse.Namespace) -> install.Options:
    return install.Options(name=args.name, ip=args.ip, web=args.web_server, cdn=args.cdn,
                           port=args.port, cert=args.cert, key=args.key, email=args.email,
                           binary=args.binary, cloudflare_ips=args.cloudflare_ips,
                           owner=sudo_rule.owner(args.owner), docker=args.docker,
                           image=args.image)


def _homes(acts: argparse._SubParsersAction) -> None:
    home = acts.add_parser("home", help="the homes (coordinators) the relay admits (as root)")
    hacts = home.add_subparsers(dest="home_command", metavar="<action>", required=True)
    p = hacts.add_parser("add", help="a home and its token, shown once")
    p.add_argument("name")
    p.add_argument("--replace", action="store_true", help="a new token for a home that exists")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_home_add))
    p = hacts.add_parser("list", help="the homes")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_home_list))
    p = hacts.add_parser("remove", help="a home: its token stops working")
    p.add_argument("name")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=guarded(_home_remove))


def _say(line: str) -> None:
    print(f"mulebox: {line}", file=sys.stderr, flush=True)


def _out(args: argparse.Namespace, value: dict) -> None:
    if getattr(args, "json", False):
        sys.stdout.write(json.dumps(value, indent=2) + "\n")


def _plan(args: argparse.Namespace) -> int:
    system = System()
    if args.print:
        sys.stdout.write(install.print_config(_opts(args), system, get_version()))
        return 0
    if args.uninstall:
        plan = uninstall.make_plan(system, args.purge)
    else:
        plan, _ = install.make_plan(_opts(args), system, get_version())
    if args.json:
        _out(args, plan.public())
        return _exit(plan.refusals[0]["code"]) if plan.refusals else 0
    print(describe(plan.found))
    print()
    for item in plan.refusals:
        print(f"REFUSED [{item['code']}] {item['message']}\n    fix: {item['fix']}")
    for warning in plan.warnings:
        print(f"note: {warning}")
    if plan.refusals:
        return _exit(plan.refusals[0]["code"])
    print(plan.text())
    if plan.owner_does:
        print(f"\n{plan.owner_does}", end="")
    if plan.steps:
        print(f"\nplan {plan.digest}: `{command_link.sudo(system.layout)} relay {plan.action}"
              f"{' --expect ' + plan.digest if plan.action == 'install' else ''} ...` with the "
              "same options does exactly this")
    return 0


def _install(args: argparse.Namespace) -> int:
    plan = install.install(_opts(args), System(), get_version(), _say, expect=args.expect)
    try:
        kept = [row["name"] for row in homes.listing(System())]
        watched = decoy.hashes(System(), kept)
    except (RelayError, OSError):
        kept, watched = None, {}
    _out(args, {**plan.public(), "decoys": watched})
    if plan.owner_does:
        _say(plan.owner_does)
    for line in state.after_install(System(), kept) if plan.steps else []:
        _say(line)
    for line in state.about_decoys(watched):
        _say(line)
    return 0


def _uninstall(args: argparse.Namespace) -> int:
    plan = uninstall.uninstall(System(), _say, purge=args.purge)
    _out(args, plan.public())
    return 0


def _check(args: argparse.Namespace) -> int:
    if not args.here and not args.name:
        raise RelayError("give the relay's name, or `--here` on the VPS",
                         error_code="usage.invalid")
    results = check.outside(args.name) if args.name else []
    if args.here:
        results += check_here.here(System())
    if args.vps:
        results += _remote(args.vps)
    text, failed = check.report(results, args.json)
    print(text)
    return _exit("relay.check") if failed else 0


def _remote(target: str) -> list[check.Result]:
    try:
        done = ssh.run_remote(target, ["sh", "-lc", "mulebox relay check --here --json"],
                              timeout_s=60, check=False)
        body = json.loads(done.stdout.decode())
    except (ssh.SSHError, ValueError) as exc:
        return [check.Result("vps", False, f"the VPS's half could not run: {exc}",
                             f"`ssh {target} mulebox --version`: mulebox installed there "
                             "(`uv tool install mulebox`)", "relay.check")]
    return [check.Result(**{**r, "check": f"vps {r['check']}"}) for r in body["checks"]]


def _exit(code: str) -> int:
    return error_codes.CODES[code].exit


def _switch(args: argparse.Namespace) -> int:
    system = System()
    given = getattr(args, "for_", None)
    seconds = units.length_s(given) if given else None
    if given and not (seconds and seconds <= MOST_S):
        raise RelayError(f"--for takes a time such as 30m, 3h or 2d, at most 7d, not {given!r}",
                         error_code="usage.invalid", fix="`mulebox relay on --for 3h`")
    until = state.switch(system, args.on, seconds)
    _say(f"the relay is {'on' if args.on else 'off'}" + (f" until {_when(until)}" if until else ""))
    found = state.status(system)  # its file is written every few seconds: say what was just set
    _out(args, {**found, "until": until} if args.on else found)
    return 0


def _when(at: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(at))


def _status(args: argparse.Namespace) -> int:
    found = state.status(System())
    if args.json:
        _out(args, found)
        return 0
    if not found["installed"]:
        _say("the relay is not installed here; `mulebox relay install` on the VPS installs it")
        return 0
    end = f" until {_when(found['until'])}" if found.get("until") else ""
    print(f"{found['name']}: {'on' if found['on'] else 'off'}{end} ({found['service']}), "
          f"cdn {found['cdn']}, mulebox-relay {found['version']}")
    if found["on"]:
        online = ", ".join(found.get("homes_online") or []) or "none"
        print(f"homes connected: {online}; connections: {found.get('connections', 0)}")
    return 0


def _home_add(args: argparse.Namespace) -> int:
    made = homes.add(System(), args.name, args.replace)
    _say(f"the token of the home {args.name}, shown this once (keep it secret; the coordinator's "
         "gateway uses it to connect):")
    if made.count("_") > 1:
        _say("take the whole line: after the second _ comes the hash of this VPS's decoy (docs/relay.md). "
             "A node whose mulebox is older than this refuses it: give that one the part before")
    if args.json:
        _out(args, {"home": args.name, "token": made})
    else:
        print(made)
    return 0


def _home_list(args: argparse.Namespace) -> int:
    rows = homes.listing(System())
    if args.json:
        _out(args, {"homes": rows})
        return 0
    for row in rows:
        print(row["name"])
    if not rows:
        _say("no home yet; `mulebox relay home add <home>` adds one")
    return 0


def _home_remove(args: argparse.Namespace) -> int:
    homes.remove(System(), args.name)
    _say(f"the home {args.name} is removed: its token no longer works")
    _out(args, {"removed": args.name})
    return 0


def _cloudflare(args: argparse.Namespace) -> int:
    plan = install.refresh_cloudflare(System(), _say, args.source, get_version())
    _out(args, plan.public())
    return 0


def _serve(args: argparse.Namespace) -> int:
    program = paths.BINARY if os.access(paths.BINARY, os.X_OK) else rust_bins.find("mulebox-relay")
    os.execv(program, [program, "serve", "--config", args.config])
    return 0  # never reached: the relay takes this process's place
