"""CLI `mulebox dashboard serve` (node) and `mulebox dashboard open` (dev machine).

`serve` reads node.toml's `[dashboard]`: `off` exits 0 with a note (so an enabled unit
does not restart in a loop), `local` serves on 127.0.0.1 only, and `lan` also serves
on `lan_address` once its setup is complete (docs/interfaces-m2.md). There is
deliberately no option to bind any other address. The store is opened read-only; the
optional cancel button goes through `mulebox rpc` (canceller.py).

`open` reads the client config and tunnels to the coordinator machine (client/tunnel.py). Away from
home this machine serves the page to itself instead (away/, `serve-away`).
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from mulebox.client import node_here, route, trust_note, tunnel
from mulebox.client.bar import page
from mulebox.client.commands import guarded
from mulebox.common.config_project import FILES_DAYS
from mulebox.common.config import DEFAULT_DASHBOARD_PORT, load_node_config
from mulebox.common import error_report
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger, setup_logging
from mulebox.dashboard import lan_commands
from mulebox.dashboard.away import running
from mulebox.dashboard.remote_route import RouteCache

BIND_HOST = "127.0.0.1"
EXIT_CONFIG = 2
KINDS = (((MuleboxError,), EXIT_CONFIG, "node.config"),)  # common/error_report.py
_log = get_logger(__name__)


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("dashboard", help="web dashboard (serve on the node, open "
                       "from the dev machine)")
    dash = p.add_subparsers(dest="dashboard_command", metavar="<command>", required=True)

    serve = dash.add_parser("serve", help="serve the dashboard (node)")
    serve.add_argument("--port", type=int, default=None, help="override node.toml's port")
    serve.add_argument("--node-config", type=Path, default=None, help=argparse.SUPPRESS)
    serve.add_argument("--log-level", default="INFO")
    serve.set_defaults(func=_serve)

    opener = dash.add_parser("open", help="open the dashboard in a browser: at home over an SSH "
                         "tunnel, away from it through the relay")
    opener.add_argument("--port", type=int, default=DEFAULT_DASHBOARD_PORT,
                        help=f"local port of the tunnel (default {DEFAULT_DASHBOARD_PORT})")
    opener.add_argument("--remote-port", type=int, default=DEFAULT_DASHBOARD_PORT,
                        help="dashboard port on the node (node.toml, default "
                        f"{DEFAULT_DASHBOARD_PORT})")
    opener.add_argument("--no-browser", action="store_true", help="only print the URL")
    which = opener.add_mutually_exclusive_group()
    which.add_argument("--job", metavar="JOB_ID", help="this job's page")
    which.add_argument("--latest-failure", action="store_true",
                      help="the page of this dev machine's newest failed job not seen yet")
    which.add_argument("--relay", action="store_true",
                       help="the relay's switch, on this dev machine's own page: works at home and away, "
                       "also while the relay is off")
    which.add_argument("--ask", metavar="ASK_ID", help="the page of a question an agent gave you: what "
                       "this dev machine may do away from home")
    opener.add_argument("--direct", action="store_true",
                        help="the dashboard's own LAN address where it has one, with no tunnel left "
                        "open (so do --job, --ask and --latest-failure)")
    opener.set_defaults(func=guarded(_open, sends=True))
    away = dash.add_parser(running.COMMAND)  # started by `open` from away, never by a person
    away.set_defaults(func=guarded(_serve_away))
    lan_commands.register(dash)


def _serve_away(args: argparse.Namespace) -> int:
    setup_logging("INFO")
    return running.serve(node_here.client_config())


def _open(args: argparse.Namespace) -> int:
    config = node_here.client_config()
    trust_note.say(config.coordinator)
    if args.relay:
        return page.open_page(config, None, args.port, args.remote_port, sys.stderr,
                              browser=not args.no_browser, relay=True)
    if (args.job or args.ask or args.latest_failure or args.direct or config.here
            or route.choose(config.coordinator).relay):
        try:
            job_id = page.latest_failure(config) if args.latest_failure else args.job
        except MuleboxError:
            if config.here or not page.relay_off():
                raise
            job_id = None  # the relay is off: its switch opens
        return page.open_page(config, job_id, args.port, args.remote_port, sys.stderr,
                              browser=not args.no_browser, ask_id=args.ask)
    return tunnel.open_dashboard(config, args.port, args.remote_port,
                                 sys.stderr, browser=not args.no_browser)


def _serve(args: argparse.Namespace) -> int:
    setup_logging(args.log_level)
    try:
        node = load_node_config(args.node_config)
    except MuleboxError as exc:
        return error_report.report(exc, KINDS)
    mode = node.dashboard.get("mode", "local")
    if mode == "off":
        print("mulebox: the dashboard is off in node.toml ([dashboard] mode)", file=sys.stderr)
        return 0
    lan = None
    if mode == "lan":
        try:
            lan = lan_commands.prepare(node.dashboard, args.node_config)
        except MuleboxError as exc:
            return error_report.report(exc, KINDS)
    port = args.port if args.port is not None else node.dashboard.get("port",
                                                                    DEFAULT_DASHBOARD_PORT)
    return run(node, port, lan, args.node_config)


def _canceller(node, access, config_path: Path | None):
    """The link the dashboard's controls write through; none with `controls = false`."""
    from mulebox.dashboard.canceller import Canceller

    if not node.dashboard.get("controls", True):
        _log.info("the dashboard's controls are off (controls = false)")
        return None
    return Canceller(config_path)


def run(node, port: int, lan=None, config_path: Path | None = None) -> int:
    """Serve until stopped (SIGTERM/SIGINT). Imports aiohttp only here."""
    from mulebox.coordinator.node import open_local
    from mulebox.dashboard.data import DashboardData
    from mulebox.dashboard.events import EventBus
    from mulebox.dashboard.hub import Hub
    from mulebox.dashboard.listeners import Listener, serve
    from mulebox.dashboard.server import build_app

    try:
        store, staging = open_local(node, readonly=True)
    except (MuleboxError, sqlite3.Error) as exc:
        return error_report.report(
            MuleboxError(f"cannot open the coordinator's store read-only: {exc}",
                         error_code="node.store",
                         fix="`mulebox service status`: the coordinator must be installed and "
                             "started first (`mulebox setup <host>` from a dev machine)"), KINDS)
    try:
        data = DashboardData(store, staging, local_name=node.name,
                             files_days=node.retention.get("files_days", FILES_DAYS),
                             cluster_slots=node.slots, route=RouteCache())
        access, tls = lan if lan else (None, None)
        hub = Hub(data, EventBus(), node.roots)
        app = build_app(data, hub, lan=access, canceller=_canceller(node, access, config_path))
        listeners = [Listener(BIND_HOST, port)]
        _log.info("dashboard on http://%s:%d", BIND_HOST, port)
        if access is not None:
            address, lan_port = access.listen
            listeners.append(Listener(address, lan_port, tls))
            _log.info("dashboard on %s://%s:%d", "https" if tls else "http", address, lan_port)
            if access.password_hash is None:
                _log.warning("no password on the LAN address: any device in lan_range may open it")
        serve(app, listeners)
    except OSError as exc:  # Wi-Fi not up yet, port busy: the unit retries
        return error_report.report(exc, exit_code=1, default_code="dashboard.listen")
    finally:
        store.close()
    return 0
