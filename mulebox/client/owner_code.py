"""The user's 2FA code for what a dev machine's key may not do alone (design.md, Who may boost):
a third `boost`, `first` or `up` in a row of one project (`boost.code_needed`), a change of
the order rules (`order.code_needed`) and retiring a project whose kept files would go
(`retire.code_needed`, retire_commands.py).

- `--code -` reads the code from stdin, so it is never in the command line, where a process
  list shows it while it is still good; `--code <code>` works too. The gateway takes a code once,
  whatever it was for, so a code seen later is spent.
- At a terminal, a code the node asks for and none was given is asked for, unechoed.
- A node older than these rules (no `steer-rules` in its `features`) takes no code and counts
  nothing. Before a lift or a change of the order rules the command reads the node's features
  (`queue_rules` get, a cheap read) and says so first, then sends the request without a code.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Callable
from typing import Any

from mulebox.client.commands import UsageError
from mulebox.client.remote import CoordinatorError

NEEDED = frozenset({"boost.code_needed", "order.code_needed", "retire.code_needed"})
FEATURE = "steer-rules"  # coordinator/principal.py STEER_FEATURE


def add(parser: argparse.ArgumentParser, what: str) -> None:
    parser.add_argument("--code", default=None, metavar="CODE|-",
                        help=f"a code from your authenticator app, for {what} (one use); `-` "
                             "reads it from stdin, out of the command line")


def given(args: argparse.Namespace) -> str | None:
    """The code from the command line or, for `-`, the first line of stdin."""
    code = getattr(args, "code", None)
    if code == "-":
        code = sys.stdin.readline()
        if not code.strip():
            raise UsageError("--code - found no code on stdin")
    return code.strip() if code else None


def send(args: argparse.Namespace, call: Callable[[dict[str, Any]], dict[str, Any]],
         read: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """`call` with the code if one was given; at a terminal, again with one typed when the node
    asks for it. `read` gives the node's features first: an older node gets no code."""
    if not node_has_rules(read):
        return call({})
    code = given(args)
    try:
        return call({"code": code} if code else {})
    except CoordinatorError as exc:
        if exc.error_code not in NEEDED or code or not sys.stdin.isatty():
            raise
        print(f"mulebox: {exc}", file=sys.stderr)
        typed = getpass.getpass("code from your authenticator app: ").strip()
        if not typed:
            raise
    return call({"code": typed})


def older_node(body: dict[str, Any]) -> bool:
    return FEATURE not in (body.get("features") or ())


def node_has_rules(read: Callable[[], dict[str, Any]]) -> bool:
    """Whether the node holds dev machine keys to the rules, from a read of its features; said
    on stderr when it does not."""
    try:
        said = read()
    except CoordinatorError:  # a node older than the order rules refuses the read itself
        said = {}
    if not older_node(said):
        return True
    print("mulebox: the node's mulebox is older than the rules on boosts and the order rules: it "
          "takes no code and counts nothing; `mulebox setup <node>` upgrades it", file=sys.stderr)
    return False
