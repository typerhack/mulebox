"""CLI subcommands of the coordinator package (docs/interfaces-m1.md, CLI).

`rpc`, `rpc-upload`, `rpc-download` and `coordinator serve`. They load the node config
(`--node-config` overrides the default path) and open the store under the staging root.
`ssh-gate` and `authorize-worker` are for workers on other machines (worker_keys.py);
`ssh-gate --device` and `authorize-device` for dev machines' own keys (device_gate.py);
`remote-gateway` for pairing a dev machine for remote access (gateway_admin.py).
"""

import argparse
import os
import sys
from pathlib import Path

from mulebox.common import dashboard_address, error_report
from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger, setup_logging
from mulebox.coordinator import daemon, device_gate, gateway_admin, principal, rpc, worker_keys
from mulebox.coordinator.node import open_local

EXIT_CONFIG = 2
KINDS = (((MuleboxError,), EXIT_CONFIG, "node.config"),)  # common/error_report.py


def register(sub: argparse._SubParsersAction) -> None:
    """Add this package's subcommands. Each sets func=handler(args) -> int."""
    p = sub.add_parser("rpc", help="answer one protocol request from stdin (used over ssh)")
    p.add_argument("--from-dashboard", action="store_true", help=argparse.SUPPRESS)
    _node_option(p)
    p.set_defaults(func=_rpc)

    p = sub.add_parser("rpc-upload", help="receive a job snapshot (tar.gz) on stdin")
    p.add_argument("job_id")
    p.add_argument("sha256")
    _node_option(p)
    p.set_defaults(func=_upload)

    p = sub.add_parser("rpc-upload-plan", help="say which files of a snapshot to send")
    p.add_argument("job_id")
    _node_option(p)
    p.set_defaults(func=_upload_plan)

    p = sub.add_parser("rpc-upload-delta", help="receive the changed files of a snapshot")
    p.add_argument("job_id")
    p.add_argument("sha256")
    p.add_argument("digest")
    _node_option(p)
    p.set_defaults(func=_upload_delta)

    p = sub.add_parser("rpc-download", help="write a job snapshot (tar.gz) to stdout")
    p.add_argument("job_id")
    _node_option(p)
    p.set_defaults(func=_download)

    p = sub.add_parser("rpc-upload-files", help="receive the files a job kept (tar.gz) on stdin")
    p.add_argument("job_id")
    p.add_argument("sha256")
    _node_option(p)
    p.set_defaults(func=_upload_files)

    p = sub.add_parser("rpc-download-files", help="write the files a job kept (tar.gz) to stdout")
    p.add_argument("job_id")
    _node_option(p)
    p.set_defaults(func=_download_files)

    p = sub.add_parser("ssh-gate", help=argparse.SUPPRESS)  # forced by a worker or device key
    p.add_argument("--worker", default=None, help=argparse.SUPPRESS)  # from its key line
    p.add_argument("--device", default=None, help=argparse.SUPPRESS)  # from its key line
    _node_option(p)
    p.set_defaults(func=_gate)

    p = sub.add_parser("authorize-worker",
                       help="let a worker's key (on stdin) reach this coordinator, for rpc only")
    p.add_argument("name", help="the worker's name")
    p.add_argument("--remove", action="store_true", help="take its key off instead")
    p.set_defaults(func=_authorize)
    device_gate.register(sub)
    gateway_admin.register(sub)

    p = sub.add_parser("coordinator", help="coordinator service")
    coord = p.add_subparsers(dest="coordinator_command", metavar="<command>", required=True)
    serve = coord.add_parser("serve", help="run lease sweeps (recovery first)")
    _node_option(serve)
    serve.add_argument("--log-level", default="INFO")
    serve.set_defaults(func=_serve)


def _node_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--node-config", type=Path, default=None, help=argparse.SUPPRESS)


def _with_store(args: argparse.Namespace, action) -> int:
    setup_logging("WARNING")  # stdout carries the protocol; logs go to stderr
    try:
        node = load_node_config(args.node_config)
        # the least the cluster holds; more workers add their slots (workers.cluster_limit)
        args.cluster_slots = node.slots
        args.dashboard = dashboard_address.where(node.dashboard)
        store, staging = open_local(node)
    except MuleboxError as exc:
        return error_report.report(exc, KINDS)
    try:
        return action(store, staging)
    finally:
        store.close()


def _rpc(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_rpc(
        store, staging, sys.stdin.buffer, sys.stdout.buffer, sys.stderr,
        cluster_slots=args.cluster_slots, dashboard=args.dashboard,
        caller=principal.DASHBOARD if args.from_dashboard else principal.OWNER))


def _upload(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_upload(
        store, staging, args.job_id, args.sha256, sys.stdin.buffer, sys.stdout.buffer,
        sys.stderr))


def _upload_plan(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_upload_plan(
        store, staging, args.job_id, sys.stdin.buffer, sys.stdout.buffer, sys.stderr))


def _upload_delta(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_upload_delta(
        store, staging, args.job_id, args.sha256, args.digest, sys.stdin.buffer,
        sys.stdout.buffer, sys.stderr))


def _download(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_download(
        store, staging, args.job_id, sys.stdout.buffer, sys.stderr))


def _upload_files(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_upload_files(
        store, staging, args.job_id, args.sha256, sys.stdin.buffer, sys.stdout.buffer,
        sys.stderr))


def _download_files(args: argparse.Namespace) -> int:
    return _with_store(args, lambda store, staging: rpc.run_download(
        store, staging, args.job_id, sys.stdout.buffer, sys.stderr, kept=True))


def _gate(args: argparse.Namespace) -> int:
    if args.device is not None:
        return device_gate.gate(args, _with_store)
    try:
        if args.worker is None:  # a key line from before 1.61.0: `coordinator serve` names it
            raise worker_keys.GateRefused(
                "this worker key does not name its worker yet",
                fix="restart the coordinator's service (`mulebox service restart`), which names it")
        caller = principal.worker(args.worker)
        command, job_id = worker_keys.gate_command(os.environ.get("SSH_ORIGINAL_COMMAND"))
    except worker_keys.GateRefused as exc:
        return error_report.report(exc, KINDS)
    if command == "rpc-download":
        return _with_store(args, lambda store, staging: rpc.run_download(
            store, staging, job_id, sys.stdout.buffer, sys.stderr, caller=caller))
    if command == "rpc-upload-files":
        job, sha256 = job_id.split(" ")
        return _with_store(args, lambda store, staging: rpc.run_upload_files(
            store, staging, job, sha256, sys.stdin.buffer, sys.stdout.buffer, sys.stderr,
            caller=caller))
    return _with_store(args, lambda store, staging: rpc.run_rpc(
        store, staging, sys.stdin.buffer, sys.stdout.buffer, sys.stderr,
        cluster_slots=args.cluster_slots, dashboard=args.dashboard, caller=caller))


def _authorize(args: argparse.Namespace) -> int:
    if args.remove:
        gone = worker_keys.deauthorize(args.name, Path.home())
        print(f"mulebox: {'took off' if gone else 'there was no'} key of {args.name}",
              file=sys.stderr)
        return 0
    try:
        path = worker_keys.authorize(args.name, sys.stdin.read(), Path.home())
    except (worker_keys.GateRefused, OSError) as exc:
        return error_report.report(exc, KINDS, exit_code=EXIT_CONFIG,
                                   default_code="worker.key_invalid")
    print(f"mulebox: {args.name} may now reach this coordinator, for rpc only ({path})",
          file=sys.stderr)
    return 0


def _serve(args: argparse.Namespace) -> int:
    setup_logging(args.log_level)
    try:
        node = load_node_config(args.node_config)
        _name_worker_keys()
        return daemon.serve(node)
    except MuleboxError as exc:
        return error_report.report(exc, KINDS)


def _name_worker_keys() -> None:
    """Worker key lines from before 1.61.0 get their worker's name, so the gate takes them."""
    try:
        changed = worker_keys.refresh(Path.home())
    except OSError as exc:
        get_logger(__name__).warning("could not name the worker keys: %s", exc)
        return
    if changed:
        get_logger(__name__).info("named the worker in %d worker key line(s)", changed)
