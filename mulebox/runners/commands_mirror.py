"""`mulebox runner mirror`: the node's checkout copies of isolated runners' repositories
(mirror.py, design.md, A checkout that fetches only what changed). On the node:

    mulebox runner mirror list
    mulebox runner mirror reset <runner>   (after a history rewrite, or a copy that is broken)

A reset retires the copy: a job running now keeps the one it started with, which is removed once
no container uses it, and the worker makes a fresh copy within seconds (one full download).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable

from mulebox.common.tree_size import size_of
from mulebox.runners import layout, mirror, mirror_mount
from mulebox.runners.names import RunnerUsageError

Handler = Callable[[argparse.Namespace], int]


def register(actions: argparse._SubParsersAction, guarded: Callable[[Handler], Handler]) -> None:
    copies = actions.add_parser("mirror", help="the node's copies of isolated runners' "
                                               "repositories, for fast checkouts")
    what = copies.add_subparsers(dest="mirror_command", metavar="<action>", required=True)
    listing = what.add_parser("list", help="each copy with its size")
    listing.add_argument("--config", help="node config file")
    listing.set_defaults(func=guarded(_list))
    reset = what.add_parser("reset", help="make a runner's copy again (after a history "
                                          "rewrite, or a broken copy)")
    reset.add_argument("runner", help="an isolated runner's name (see `mulebox runner list`)")
    reset.add_argument("--config", help="node config file")
    reset.set_defaults(func=guarded(_reset))


def _machine(args: argparse.Namespace):
    from mulebox.runners.commands_manage import _machine as machine

    return machine(args)


def _list(args: argparse.Namespace) -> int:
    paths = _machine(args).paths
    repos = mirror.repos(paths)
    if not repos:
        print("no checkout copies")
        return 0
    print(f"{'REPO':<48} {'SIZE':>10}  STATE")
    for repo in repos:
        copy = mirror.path(paths, repo)
        old = mirror.retired(paths, repo)
        whole = mirror.generation(paths, copy) is not None
        size = (size_of(copy) if whole else 0) + sum(size_of(p) for p in old.values())
        state = "ready" if whole else "being made, or not yet"
        if old:
            state += f"; {len(old)} retired, removed once no job uses it"
        print(f"{repo:<48} {size / 1e6:>8.1f}MB  {state}")
    return 0


def _reset(args: argparse.Namespace) -> int:
    m = _machine(args)
    meta = layout.read_meta(layout.runner_dir(m.paths, args.runner))
    if meta.get("isolated") is not True or not isinstance(meta.get("repo"), str):
        raise RunnerUsageError(f"{args.runner} is not an isolated runner on this node; only "
                               "isolated runners have a checkout copy")
    from mulebox.worker.docker import Docker

    repo = meta["repo"]
    if not mirror_mount.drop(Docker(), m.paths, repo):
        print(f"no copy of {repo} on this node yet; the worker makes one within seconds")
        return 0
    print(f"copy of {repo} retired: a job running now keeps the one it started with; the "
          "worker makes a fresh copy within seconds (one full download), and jobs check out "
          "as before until it is whole")
    return 0
