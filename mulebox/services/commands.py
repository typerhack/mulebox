"""`mulebox service`: mulebox's own services on this node, the same words on Linux and macOS.

    mulebox service install [--config FILE]   write them all, (re)start what node.toml's roles run
    mulebox service restart [--when-idle [--detach]] <name>...   (restart_wait.py)
    mulebox service stop <name>...            and keep them from starting again
    mulebox service status [<name>...]
    mulebox service logs [-f] [<name>...]     journalctl on Linux, the log files on macOS
    mulebox service trial --since T [--config FILE] [--seconds S]   an upgrade on trial (trial.py)
    mulebox service store-copy save|restore|drop [--config FILE]   the store kept for the trial

install.sh runs `install`; messages elsewhere name `restart` and `stop` rather than `systemctl`.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from pathlib import Path

from mulebox.common.config import load_node_config
from mulebox.common import error_report, off_mark
from mulebox.common.errors import MuleboxError
from mulebox.services.base import SERVICES, check_name, settled_state, wanted
from mulebox.services import store_copy_cli, trial as trial_run
from mulebox.services.manager import for_platform


def register(sub: argparse._SubParsersAction) -> None:
    service = sub.add_parser("service", help="mulebox's own services on this node")
    actions = service.add_subparsers(dest="service_command", metavar="<action>", required=True)
    install = actions.add_parser("install", help="write the services, (re)start the node's own")
    install.add_argument("--config", help="node config file (default ~/.config/mulebox/node.toml)")
    install.set_defaults(func=_install)
    for action, text in (("restart", "restart services"),
                         ("stop", "stop services and keep them stopped")):
        cmd = actions.add_parser(action, help=text)
        cmd.add_argument("names", nargs="+", choices=SERVICES, metavar="name",
                         help=", ".join(SERVICES))
        cmd.set_defaults(func=_each, action=action)
        if action == "restart":
            cmd.add_argument("--when-idle", action="store_true",
                             help="wait for the jobs running here to end; nothing new starts "
                                  "meanwhile (a plain restart of the worker interrupts them)")
            cmd.add_argument("--detach", action="store_true",
                             help="with --when-idle: put it in line and go")
    wait = actions.add_parser("restart-wait", help="a restart's waiter (run by --when-idle)")
    wait.add_argument("job_id")
    wait.add_argument("names", nargs="+", choices=SERVICES, metavar="name")
    wait.set_defaults(func=_restart_wait)
    status = actions.add_parser("status", help="whether each service runs")
    status.add_argument("names", nargs="*", metavar="name", help=", ".join(SERVICES))
    status.set_defaults(func=_status)
    logs = actions.add_parser("logs", help="the services' recent logs")
    logs.add_argument("names", nargs="*", metavar="name", help=", ".join(SERVICES))
    logs.add_argument("-f", "--follow", action="store_true", help="go on with new lines")
    logs.set_defaults(func=_logs)
    trial = actions.add_parser("trial", help="after an upgrade: do the services hold?")
    trial.add_argument("--since", type=float, required=True,
                       help="when the services were restarted, in seconds since 1970")
    trial.add_argument("--seconds", type=float, default=trial_run.TRIAL_S)
    trial.add_argument("--config", help="node config file (default ~/.config/mulebox/node.toml)")
    trial.set_defaults(func=_trial)
    store_copy_cli.register(actions, _fail)


KINDS = (((MuleboxError, OSError), 1, "service.failed"),)  # common/error_report.py


def _fail(exc: Exception) -> int:
    return error_report.report(exc, KINDS)


def _install(args: argparse.Namespace) -> int:
    try:
        off_mark.refuse_change("installing the services")
        node = load_node_config(Path(args.config) if args.config else None)
        manager = for_platform()
        runs = wanted(node.roles)
        with off_mark.changing("installing the services"):
            manager.install(node.roles, print)
        for name in runs:
            print(f"  service:  {name} ({settled_state(manager, name)})")
        print(f"Logs: mulebox service logs {' '.join(runs)}")
        note = manager.boot_note()
    except MuleboxError as exc:
        return _fail(exc)
    if note:
        print(f"\n{note}")
    return 0


def _trial(args: argparse.Namespace) -> int:
    from mulebox.version import get_version
    from mulebox.worker import contact
    from mulebox.worker.paths import NodePaths

    try:
        node = load_node_config(Path(args.config) if args.config else None)
        names = wanted(node.roles)
        paths = NodePaths.from_config(node.roots)
        heard = (lambda: contact.read(paths)) if "worker" in names else None
        print(f"Trial: {', '.join(names)} must hold for {args.seconds:.0f} s"
              + ("; the worker must reach its coordinator." if heard else "."), flush=True)
        why = trial_run.run(for_platform(), names, args.since, get_version(), heard,
                            seconds=args.seconds)
    except MuleboxError as exc:
        return _fail(exc)
    if why:
        print(f"mulebox: the upgrade did not hold: {why}", file=sys.stderr)
        return 1
    print("Trial passed.")
    return 0


def _each(args: argparse.Namespace) -> int:
    """`restart` or `stop` on each named service, in the order given."""
    if getattr(args, "detach", False) and not args.when_idle:
        print("mulebox: --detach goes with --when-idle", file=sys.stderr)
        return 2
    try:
        restart = args.action == "restart"
        if getattr(args, "when_idle", False):
            off_mark.refuse_change("restarting a service")
            from mulebox.services import restart_wait
            return restart_wait.when_idle(args.names, args.detach, _say)
        manager = for_platform()
        with off_mark.changing("restarting a service") if restart else contextlib.nullcontext():
            for name in args.names:
                getattr(manager, args.action)(name)
    except MuleboxError as exc:
        return _fail(exc)
    return 0


def _say(text: str) -> None:
    print(f"mulebox: {text}", flush=True)


def _restart_wait(args: argparse.Namespace) -> int:
    from mulebox.services import restart_wait

    try:
        return restart_wait.wait_and_restart(args.job_id, args.names)
    except MuleboxError as exc:
        return _fail(exc)


def _status(args: argparse.Namespace) -> int:
    try:
        manager = for_platform()
        for name in args.names or SERVICES:
            check_name(name)
            print(f"{name}\t{manager.state(name)}")
    except MuleboxError as exc:
        return _fail(exc)
    return 0


def _logs(args: argparse.Namespace) -> int:
    try:
        names = [check_name(name) for name in args.names] or list(SERVICES)
        argv = for_platform().logs_argv(names, args.follow)
        os.execvp(argv[0], argv)
    except (MuleboxError, OSError) as exc:
        return _fail(exc)
    return 0  # not reached: exec replaced this process
