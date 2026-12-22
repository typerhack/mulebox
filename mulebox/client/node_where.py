"""`--on`, `--prefer` and `--why`: the node one job goes to, in place of the order of nodes
(coordinator/node_pick.py). An agent says why; who asks is found by itself (actor.py)."""

from __future__ import annotations

import argparse
from typing import Any

from mulebox.client import actor
from mulebox.common import pause_text

MARKS = ("on", "prefer")  # a node too old for one does not answer it back (send_job.py)


def add(parser: argparse.ArgumentParser) -> None:
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--on", metavar="NODE",
                       help="run it on this node only, as `mulebox machine list` names it")
    where.add_argument("--prefer", metavar="NODE",
                       help="this node first; by the order of nodes when it cannot start it "
                            "within 5 minutes")
    parser.add_argument("--why", metavar="TEXT",
                        help="why this node, kept with the job (an agent must say it)")


def fields(args: Any) -> dict[str, Any]:
    """The request's fields; nothing when no node is picked."""
    picked = {mark: node for mark in MARKS if (node := getattr(args, mark, None))}
    if not picked:
        return {}
    why = (getattr(args, "why", None) or "").strip()
    return {**picked, "by": actor.who(), **({"why": why} if why else {})}


def placed(body: dict[str, Any]) -> str | None:
    """`ran on office-1: no node before it could start it within 5m`, once a node took the job."""
    found = body.get("placed")
    if not isinstance(found, dict) or not found.get("why"):
        return None
    return f"{'runs' if body.get('state') != 'finished' else 'ran'} on {found.get('node')}: {found['why']}"


def text(body: dict[str, Any]) -> str | None:
    """`node: office-mac first, chosen by Claude Code: needs Safari 18`; None with no pick."""
    pick = body.get("pick")
    if not isinstance(pick, dict):
        return None
    where = f"{pick.get('node')} {'only' if pick.get('only') else 'first'}"
    why = f": {pick['why']}" if pick.get("why") else ""
    line = f"node: {where}, chosen by {pause_text.who(pick) or 'the owner'}{why}"
    if pick.get("state") == "waiting":
        line += "; your user has to agree, and until then it goes by the order of nodes"
    elif pick.get("state") == "declined":
        line += "; declined, so it goes by the order of nodes"
    return line
