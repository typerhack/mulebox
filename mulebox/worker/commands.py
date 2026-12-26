"""CLI subcommands of the worker package (docs/interfaces-m1.md, CLI).

    mulebox worker serve
    mulebox toolchain install <name> <version>
    mulebox toolchain list
    mulebox cache list
    mulebox cache clear <project>

`mulebox project-home`: project_commands.py. `mulebox upgrade-queue|wait|report`: upgrade_wait.py; `upgrade-fetch`: upgrade_fetch.py.
"""

from __future__ import annotations

import argparse
import signal
import sys
import threading
from pathlib import Path
from typing import Any

from mulebox.common.config import (DEFAULT_REMOTE_BIN, NodeConfig, load_node_config,
                                   node_config_path)
from mulebox.common import error_report
from mulebox.common.errors import MuleboxError
from mulebox.common.log import setup_logging
from mulebox.worker import data_commands, offers, project_commands, upgrade_fetch, upgrade_wait
from mulebox.worker.docker import Docker
from mulebox.worker.paths import NodePaths


def register(sub: argparse._SubParsersAction) -> None:
    """Add this package's subcommands. Each sets func=handler(args) -> int."""
    project_commands.register(sub)
    upgrade_wait.register(sub)
    upgrade_fetch.register(sub)
    offers.register(sub)
    data_commands.register(sub)
    worker = sub.add_parser("worker", help="run the worker on a node")
    worker_sub = worker.add_subparsers(dest="worker_command", metavar="<action>", required=True)
    serve = worker_sub.add_parser("serve", help="claim and run jobs (recovery first)")
    serve.add_argument("--config", help="node config file (default ~/.config/mulebox/node.toml)")
    serve.set_defaults(func=_serve)

    tool = sub.add_parser("toolchain", help="install or list pinned toolchains")
    tool_sub = tool.add_subparsers(dest="toolchain_command", metavar="<action>", required=True)
    install = tool_sub.add_parser("install", help="install a toolchain (node, pnpm, go, uv, python, bun)")
    install.add_argument("name", help="node, pnpm, go, uv, python or bun (python needs uv first)")
    install.add_argument("version", help="exact version, e.g. 22.22.3")
    install.add_argument("--config", help="node config file")
    install.set_defaults(func=_install)
    listing = tool_sub.add_parser("list", help="list installed toolchains")
    listing.add_argument("--config", help="node config file")
    listing.set_defaults(func=_list)

    cache = sub.add_parser("cache", help="list or clear package caches on this node")
    cache_sub = cache.add_subparsers(dest="cache_command", metavar="<action>", required=True)
    shown = cache_sub.add_parser("list", help="every project's package caches and their size")
    shown.add_argument("--config", help="node config file")
    shown.set_defaults(func=_cache_list)
    clear = cache_sub.add_parser("clear", help="remove a project's package caches")
    clear.add_argument("project")
    clear.add_argument("--config", help="node config file")
    clear.set_defaults(func=_cache_clear)


def _load(args: argparse.Namespace) -> tuple[NodeConfig, NodePaths]:
    node = load_node_config(getattr(args, "config", None))
    return node, NodePaths.from_config(node.roots)


KINDS = (((MuleboxError, ImportError), 2, "node.config"),)  # common/error_report.py


def _fail(exc: Exception) -> int:
    return error_report.report(exc, KINDS)


def _install(args: argparse.Namespace) -> int:
    from mulebox.worker import toolchains

    try:
        node, paths = _load(args)
        path = toolchains.install(paths, args.name, args.version, machine_env=node.job_env)
    except MuleboxError as exc:
        return _fail(exc)
    print(f"{args.name} {args.version}: {path}")
    return 0


def _list(args: argparse.Namespace) -> int:
    from mulebox.worker import toolchains

    try:
        _, paths = _load(args)
    except MuleboxError as exc:
        return _fail(exc)
    for name, version in toolchains.installed(paths):
        print(f"{name}\t{version}")
    return 0


def _cache_list(args: argparse.Namespace) -> int:
    from mulebox.common import units
    from mulebox.worker import caches

    try:
        _, paths = _load(args)
    except MuleboxError as exc:
        return _fail(exc)
    for project, tool, size in caches.listing(paths):
        print(f"{project}\t{tool}\t{units.size(size)}")
    return 0


def _cache_clear(args: argparse.Namespace) -> int:
    from mulebox.worker import caches

    try:
        _, paths = _load(args)
        caches.clear(paths, args.project, Docker())
    except MuleboxError as exc:
        return _fail(exc)
    print(f"cleared the package caches of {args.project}")
    return 0


def open_link(node: NodeConfig, paths: NodePaths) -> Any:
    """SSH link to a remote coordinator, one through the relay (`relay = true`), or the local link to the store on this machine.

    The local store and staging come from `coordinator.node.open_local`.
    """
    from mulebox.worker.link import LocalLink, SSHLink

    if node.coordinator is not None:
        return SSHLink(node.coordinator, DEFAULT_REMOTE_BIN, key=node.coordinator_key)
    if node.relay:
        from mulebox.worker import relay_link

        return relay_link.RelayLink(relay_link.folder(), paths.staging)
    from mulebox.coordinator.node import open_local

    store, staging = open_local(node)
    return LocalLink(store, staging, cluster_slots=node.slots)


def _executor(paths: NodePaths) -> Any:
    if sys.platform.startswith("linux"):  # a job with a slot of its own, or as before (M16.14)
        from mulebox.worker import slices_state
        from mulebox.worker.slice_exec import SliceExecutor
        from mulebox.worker.systemd import SystemdExecutor

        return SliceExecutor(SystemdExecutor(), slices_state.for_platform())
    if sys.platform == "darwin":
        from mulebox.worker.darwin_exec import for_node

        return for_node(paths.staging, paths.roots)
    from mulebox.worker.executor import SubprocessExecutor

    return SubprocessExecutor()


def _serve(args: argparse.Namespace) -> int:
    from mulebox.worker.live_config import LiveConfig
    from mulebox.worker import builder_probe
    from mulebox.worker.serve import serve

    setup_logging()
    try:
        node, paths = _load(args)
        if "worker" not in node.roles:
            raise MuleboxError(f"node {node.name} does not have the 'worker' role",
                               error_code="node.config",
                               fix="add \"worker\" to `roles` in node.toml, or run "
                                   "`mulebox setup <host>` from a dev machine")
        link = open_link(node, paths)
    except (MuleboxError, ImportError) as exc:
        return _fail(exc)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    live = LiveConfig(Path(args.config) if args.config else node_config_path())
    builder_probe.WATCH.enabled = True  # the real service proves walled builds (M27.8)
    serve(node, link, _executor(paths), paths=paths, stop=stop, docker=Docker(), live=live)
    return 0
