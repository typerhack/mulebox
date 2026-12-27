"""Single entry point: `mulebox <command>`.

Commands are registered here as they are implemented (see docs/phases.md). This module only
parses arguments and dispatches; the work happens in the client, coordinator and worker
packages.
"""

import argparse
import sys
from collections.abc import Sequence

from mulebox.version import get_version


def _packages() -> tuple:
    """Everything that adds commands, in the order `mulebox --help` lists them."""
    from mulebox.client import (
        asks_commands, away_commands, commands, contract_commands, device_commands, doctor_commands,
        feedback_commands, fetch_commands, gate_commands, guide, history_commands, hold, init_commands,
        job_commands, job_controls, join_commands, light_commands, log_commands, machine_commands,
        mirror_commands, node_order_commands, order_commands, passed_commands, project_commands,
        remote_commands, setup_commands, skill_commands, stats_commands, storage_commands, tray_commands,
        two_factor_commands, usage_commands,
    )
    from mulebox.coordinator import commands as coordinator_commands
    from mulebox.dashboard import commands as dashboard_commands
    from mulebox.relay import commands as relay_commands
    from mulebox.runners import commands as runner_commands
    from mulebox.services import commands as service_commands
    from mulebox.worker import commands as worker_commands

    return (commands, contract_commands, guide, log_commands, fetch_commands, hold, init_commands,
            job_commands, job_controls, machine_commands, order_commands, project_commands,
            stats_commands, history_commands, passed_commands, gate_commands, join_commands,
            mirror_commands, light_commands, node_order_commands, usage_commands, storage_commands,
            asks_commands, setup_commands, device_commands, remote_commands, two_factor_commands,
            away_commands, tray_commands, relay_commands, doctor_commands, skill_commands,
            feedback_commands, coordinator_commands, worker_commands, runner_commands,
            service_commands, dashboard_commands)


def _is_node_request(argv: Sequence[str]) -> bool:
    """A request another part of mulebox sends to a node (coordinator/commands.py). Every command of a
    dev machine starts at least one there, so it loads the coordinator's part alone."""
    return bool(argv) and (argv[0].startswith("rpc") or argv[0] == "ssh-gate")


def build_parser(packages: tuple = ()) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mulebox",
        description="Run your agents' builds and tests on nodes through one queue.",
        epilog="Agents: `mulebox contract` has this project's jobs and the rules, `mulebox guide` "
               "everything else by topic.",
    )
    parser.add_argument("--version", action="version", version=f"mulebox {get_version()}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.add_parser("version", help="print the mulebox version")
    for package in packages or _packages():
        package.register(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    packages: tuple = ()
    if _is_node_request(argv):
        from mulebox.coordinator import commands as coordinator_commands
        packages = (coordinator_commands,)
    parser = build_parser(packages)
    args = parser.parse_args(argv)
    if args.command == "version":
        print(get_version())
        return 0
    handler = getattr(args, "func", None)
    if handler is not None:
        return handler(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
