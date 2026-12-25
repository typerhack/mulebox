"""`mulebox guide [<topic>|<error code>]`: what an agent reads only when it comes up.

The rules an agent needs before it acts are in SKILL.md, once: `rules` gives those sections to
`mulebox contract` too, so a project whose own rules name the contract needs no skill loaded
(design.md, What mulebox costs an agent). Everything else is one file per topic in skill/guide/,
printed here with no network and no project. An error code prints its meaning and fix from
error_codes.py.
"""

from __future__ import annotations

import argparse
import sys
from importlib import resources
from typing import Any

from mulebox.client import skill_install
from mulebox.client.guard import UsageError, guarded
from mulebox.common import error_codes

# SKILL.md's headings: the steps, what holds only with the skill loaded, then rules for everyone.
WHERE, STEPS, SKILL_ONLY, FIRST_RULE, INDEX = (
    "- On the node", "## How to use mulebox", "## This page", "## Never", "## Topics")


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("guide", help="for agents: how to work with mulebox, by topic; "
                            "with no topic, the list of them")
    parser.add_argument("topic", nargs="?", help="a topic, or an error code such as "
                                                 "node.unreachable")
    parser.set_defaults(func=guarded(_guide))


def _folder() -> Any:
    return resources.files("mulebox.client") / "skill" / "guide"


def topics() -> list[str]:
    return sorted(item.name[:-3] for item in _folder().iterdir() if item.name.endswith(".md"))


def steps() -> str:
    """The numbered steps that alone keep an agent right; docs/agents.md's rule for a project's
    AGENTS.md has the same lines (tests/test_skill.py)."""
    text = skill_install.packaged_text()
    return text[text.index(STEPS):text.index(SKILL_ONLY)]


def rules() -> str:
    """What runs where, the steps, then SKILL.md's sections from the prohibitions to the list of topics."""
    text = skill_install.packaged_text()
    return text[text.index(WHERE):text.index(STEPS)] + steps() + text[text.index(FIRST_RULE):]


def index() -> str:
    text = skill_install.packaged_text()
    return text[text.index(INDEX):]


def text_of(name: str) -> str:
    """A topic's text or an error code's; ValueError for neither."""
    if name in topics():
        return (_folder() / f"{name}.md").read_text(encoding="utf-8")
    if code := error_codes.CODES.get(name):
        return f"{code.name} (exit {code.exit}): {code.meaning}.\nfix: {code.fix}\n"
    raise ValueError(f"no topic or error code {name!r} (topics: {', '.join(topics())})")


def _guide(args: argparse.Namespace) -> int:
    try:
        sys.stdout.write(text_of(args.topic) if args.topic else index())
    except ValueError as exc:
        raise UsageError(str(exc)) from None
    return 0
