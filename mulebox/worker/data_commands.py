"""`mulebox data path|list|fetch`, on a node (design.md, Data a project keeps fresh; M16.23).

`path <name>` is what a project's script or its GitHub run asks: the folder of the newest copy, on
stdout alone. It reads `data:` of the `.mulebox.yml` here, which is how the node hears of an
entry, a changed one too. With no copy it may hand out it fetches one, there and then."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

from mulebox.common import error_report, units
from mulebox.common.config import find_project_config, load_node_config, load_project_config, node_config_path
from mulebox.common.errors import MuleboxError
from mulebox.worker import data_fetch, data_store
from mulebox.worker.paths import NodePaths

IN_A_RUN_S = 1800.0
BY_THE_NODE_S = 7200.0
KINDS = (((MuleboxError, OSError), 1, "data.fetch"),)


class NotHere(MuleboxError):
    error_code = "data.not_here"


class Unknown(MuleboxError):
    error_code = "usage.invalid"


def register(sub: argparse._SubParsersAction) -> None:
    data = sub.add_parser("data", help="on a node: what a project keeps fresh there "
                          "(`data:` in .mulebox.yml), for its scripts and CI")
    actions = data.add_subparsers(dest="data_command", metavar="<action>", required=True)
    path = actions.add_parser("path", help="print the folder of the newest copy; fetches one "
                              "first when there is none, or only one that is too old")
    path.add_argument("name")
    path.set_defaults(func=_guarded(_path))
    listed = actions.add_parser("list", help="every project's, with its age and last result")
    listed.add_argument("--json", action="store_true")
    listed.set_defaults(func=_guarded(_list))
    fetch = actions.add_parser("fetch", help="fetch it now, on the node")
    fetch.add_argument("key", help="as `mulebox data list` gives it")
    fetch.add_argument("--project", required=True)
    fetch.add_argument("--if-due", action="store_true", help="only when it is time (the node's own)")
    fetch.set_defaults(func=_guarded(_fetch))


def _guarded(run):
    def go(args: argparse.Namespace) -> int:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so what it started is stopped
        try:
            return run(args)
        except (MuleboxError, OSError) as exc:
            return error_report.report(exc, KINDS)
    return go


def _node():
    if not node_config_path().exists():
        raise NotHere("this machine is no node: `mulebox data` works in a job or a CI run on one")
    node = load_node_config()
    return node, NodePaths.from_config(node.roots)


def _say(text: str) -> None:
    print(f"mulebox: {text}", file=sys.stderr, flush=True)


def _young(entry: data_store.Entry) -> bool:
    copy = entry.newest()
    return copy is not None and time.time() - copy.at <= entry.source.max_age_s


def _path(args: argparse.Namespace) -> int:
    node, paths = _node()
    project = load_project_config(find_project_config(Path.cwd()))
    source = next((one for one in project.data if one.name == args.name), None)
    if source is None:
        names = ", ".join(one.name for one in project.data) or "none"
        raise Unknown(f"`data:` in .mulebox.yml has no {args.name!r} (it has: {names})")
    entry = data_store.register(paths, project.project, source)
    copy, now = entry.newest(), time.time()
    if not _young(entry):
        why = "no copy yet" if copy is None else (
            f"the copy is {units.duration(now - copy.at)} old, over {units.duration(source.max_age_s)}")
        _say(f"{source.name}: {why}; fetching it in this run. After it the node keeps it fresh")
        copy = data_fetch.fetch(paths, entry, data_store.remover(paths, project.project, node.name),
                                IN_A_RUN_S, os.environ, _young,
                                lambda s: _say(f"{source.name}: still fetching, {units.duration(s)}"))
    failed = entry.failures()
    _say(f"{source.name}: {units.duration(max(0.0, time.time() - copy.at))} old"
         + (f"; the node's last fetch failed, it tries again: {failed['why']}" if failed else ""))
    print(copy.path)
    return 0


def _failed(tries: int) -> str:
    return "failed" if tries == 1 else f"failed {tries} times in a row"


def _list(args: argparse.Namespace) -> int:
    _, paths = _node()
    found = [data_store.said(entry) for entry in data_store.entries(paths)]
    if args.json:
        print(json.dumps({"data": found}, indent=2))
        return 0
    for one in found:
        age = ("no copy yet" if one["copy_at"] is None
               else f"{units.duration(max(0.0, time.time() - one['copy_at']))} old")
        print("\t".join((one["project"], one["key"], age, f"every {units.duration(one['every_s'])}",
                         f"{_failed(one['failed']['tries'])}: {one['failed']['why']}" if one["failed"] else "ok")))
    if not found:
        _say("no project keeps data fresh here")
    return 0


def _fetch(args: argparse.Namespace) -> int:
    node, paths = _node()
    entry = data_store.read(paths, args.project, args.key)
    if entry is None:
        raise Unknown(f"{args.project} keeps no {args.key!r} on this node; `mulebox data list` has what there is")
    copy = data_fetch.fetch(paths, entry, data_store.remover(paths, args.project, node.name),
                            BY_THE_NODE_S, os.environ, lambda one: args.if_due and one.due_at() > time.time())
    _say(f"{args.key} of {args.project}: {copy.path if copy else 'not due yet'}")
    return 0
