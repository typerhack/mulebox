"""Single entry point: `mulebox <command>`.

Commands are registered here as they are implemented (see docs/phases.md). This module only
parses arguments and dispatches; the work happens in the client, coordinator and worker
packages.
"""

import argparse
import sys
from collections.abc import Sequence

from mulebox.client import commands as client_commands
from mulebox.client import contract_commands, guide, log_commands
from mulebox.client import (
    device_commands,
    remote_commands,
    two_factor_commands,
    away_commands,
    doctor_commands,
    feedback_commands,
    init_commands,
    job_commands,
    job_controls,
    machine_commands,
    order_commands,
    project_commands,
    setup_commands,
    skill_commands,
    stats_commands,
    history_commands,
    fetch_commands,
    hold,
    storage_commands,
    asks_commands,
    usage_commands,
    passed_commands,
    gate_commands,
    join_commands,
    mirror_commands,
    light_commands,
    node_order_commands,
    tray_commands,
)
from mulebox.coordinator import commands as coordinator_commands
from mulebox.relay import commands as relay_commands
from mulebox.dashboard import commands as dashboard_commands
from mulebox.runners import commands as runner_commands
from mulebox.services import commands as service_commands
from mulebox.version import get_version
from mulebox.worker import commands as worker_commands


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mulebox",
        description="Run your agents' builds and tests on nodes through one queue.",
        epilog="Agents: `mulebox contract` has this project's jobs and the rules, `mulebox guide` "
               "everything else by topic.",
    )
    parser.add_argument("--version", action="version", version=f"mulebox {get_version()}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    sub.add_parser("version", help="print the mulebox version")
    for package in (client_commands, contract_commands, guide, log_commands, fetch_commands, hold, init_commands, job_commands, job_controls, machine_commands,
                    order_commands, project_commands, stats_commands, history_commands, passed_commands, gate_commands, join_commands, mirror_commands, light_commands, node_order_commands, usage_commands, storage_commands, asks_commands,
                    setup_commands, device_commands, remote_commands, two_factor_commands, away_commands, tray_commands, relay_commands, doctor_commands, skill_commands, feedback_commands, coordinator_commands, worker_commands, runner_commands, service_commands,
                    dashboard_commands):
        package.register(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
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
