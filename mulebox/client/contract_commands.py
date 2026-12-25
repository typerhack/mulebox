"""CLI `mulebox contract`: the project's facts and the rules, in the length asked for
(contract.py the facts, contract_text.py the text). Reading it is remembered for the agent's
session, which hears of newer rules after that (session_rules.py)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mulebox.client import (contract, contract_news, contract_text, report, session_rules,
                            skill_install)
from mulebox.client.commands import project_here
from mulebox.client.guard import UsageError, guarded
from mulebox.common.config import ProjectNotFound
from mulebox.version import get_version


def register(sub: argparse._SubParsersAction) -> None:
    terms = sub.add_parser("contract", help="print how to work in this project through "
                           "mulebox, for agents")
    how = terms.add_mutually_exclusive_group()
    how.add_argument("--json", action="store_true", help="every fact, with stable keys for tools")
    how.add_argument("--project", action="store_true",
                     help="only this project's jobs and exit codes, for an agent with the skill")
    how.add_argument("--full", action="store_true",
                     help="every fact, event, rule and error code as text")
    how.add_argument("--new", action="store_true",
                     help="only what changed in the rules since this agent's session read them")
    terms.add_argument("--since", type=int, metavar="SCHEMA",
                       help="with --new: since this contract schema instead")
    terms.set_defaults(func=guarded(_contract))


def _contract(args: argparse.Namespace) -> int:
    try:
        config = project_here()[0]
    except ProjectNotFound:
        config = None
    terms = contract.build(config, get_version())
    if args.since is not None and not args.new:
        raise UsageError("--since goes with --new")
    if stale := skill_install.stale_here():
        report.status(sys.stderr, stale)
    sys.stdout.write(json.dumps(terms, indent=2) + "\n" if args.json
                     else _contract_text(args, terms))
    read = session_rules.last_read()
    if args.since is None or (read is not None and args.since <= read):
        session_rules.was_read()  # not after a --since that may have left some out
    return 0


def _contract_text(args: argparse.Namespace, terms: dict[str, Any]) -> str:
    if args.project:
        return contract_text.render_project(terms)
    if args.full:
        return contract_text.render_full(terms)
    read = args.since if args.since is not None else session_rules.last_read()
    if not args.new or read is None:  # nothing read yet: all of it is new
        return contract_text.render(terms)
    lines = contract_news.since(read)
    head = f"mulebox's rules, schema {contract.SCHEMA}: "
    return "\n".join([f"{head}{'new' if lines else 'nothing new'} since schema {read}", *lines]) + "\n"
