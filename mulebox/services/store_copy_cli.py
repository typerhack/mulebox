"""`mulebox service store-copy save|restore|drop`: install.sh's side of store_copy.py."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.common.safepath import Roots
from mulebox.coordinator.staging import Staging
from mulebox.services import store_copy
from mulebox.services.manager import for_platform


def register(actions: argparse._SubParsersAction, fail) -> None:
    cmd = actions.add_parser("store-copy", help="keep the store for an upgrade's trial (install.sh)")
    cmd.add_argument("what", choices=("save", "restore", "drop"))
    cmd.add_argument("--config", help="node config file (default ~/.config/mulebox/node.toml)")
    cmd.set_defaults(func=lambda args: _run(args, fail))


def _db(config: str | None) -> Path | None:
    """The coordinator's store on this node; None on a node that runs no coordinator."""
    node = load_node_config(Path(config) if config else None)
    if "coordinator" not in node.roles:
        return None
    return Staging(Roots.from_config(node.roots), Path(node.roots["staging"])).db_path


def _run(args: argparse.Namespace, fail) -> int:
    try:
        db = _db(args.config)
        if db is None:
            return 0
        if args.what == "drop":
            store_copy.drop(db)
            return 0
        act = store_copy.save if args.what == "save" else store_copy.restore
        act(db, for_platform().halt, print)
    except (MuleboxError, OSError) as exc:
        return fail(exc)
    except sqlite3.Error as exc:  # a store SQLite cannot read: said, never a trace
        return fail(store_copy.StoreCopyError(f"the store: {exc}"))
    return 0
