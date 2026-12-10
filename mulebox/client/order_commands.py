"""The order rules of the line, from the dev machine (coordinator/line_rules.py).

    mulebox queue rules [--json]                          show them
    mulebox queue rules [--mode arrival|quick|custom] [--project NAME=LEVEL]...
                        [--branch PATTERN=LEVEL]... [--github LEVEL] [--workflow NAME=LEVEL]...
                        [--aging MIN] [--shortest-first on|off] [--fair-turns on|off]
                        [--quick-lane on|off] [--quick-limit SEC] [--quick-place on|off]
    mulebox queue rules --reset                           back to arrival order
    mulebox project priority <project> [LEVEL]            one project's level

A level is low, normal, high or a whole number from -3 to 3; normal (0) removes the entry. The
rules live on the coordinator, never in `.mulebox.yml`, so a project cannot raise itself. The
order mode (arrival, quick: quick jobs first, custom: the switches as set) and the quick lane's
settings go only to a coordinator that lists `modes` in its answer. A
change is the owner's: from a dev machine's key it needs the user's 2FA code (`--code -`,
owner_code.py; `order.code_needed`), or it is made on the dashboard.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from mulebox.client import owner_code
from mulebox.client.commands import UsageError, connect, guarded
from mulebox.client.remote import request
from mulebox.common import steer_text
from mulebox.common.protocol import MessageType

SWITCH = {"on": True, "off": False}
MODES = ("arrival", "quick", "custom")
MODE_WORDS = {"arrival": "Arrival: first come, first served",
              "quick": "Quick jobs first: the quick lane and the quick place",
              "custom": "Custom: the switches below as set"}
NEW_FIELDS = ("mode", "quick_lane", "quick_limit_s", "quick_place")


def register(sub: argparse._SubParsersAction) -> None:
    """`rules` under `mulebox queue` (client/commands.py), which keeps working with no action."""
    actions = sub.choices["queue"].add_subparsers(dest="queue_command", metavar="<action>")
    rules = actions.add_parser("rules", help="show or set the order rules of the line")
    rules.add_argument("--mode", choices=MODES,
                       help="arrival (default), quick (quick jobs first) or custom (the switches)")
    rules.add_argument("--project", action="append", default=[], metavar="NAME=LEVEL",
                       help="a project's level (repeat for more)")
    rules.add_argument("--branch", action="append", default=[], metavar="PATTERN=LEVEL",
                       help="a branch's level, such as main=1 or 'release/*=1' (repeat)")
    rules.add_argument("--github", metavar="LEVEL", help="the level of GitHub runs")
    rules.add_argument("--workflow", action="append", default=[], metavar="NAME=LEVEL",
                       help="a GitHub workflow's level, by its name: such as CI=1 (repeat)")
    rules.add_argument("--aging", type=int, metavar="MIN",
                       help="every MIN minutes in line add one level (0: off)")
    rules.add_argument("--shortest-first", choices=SWITCH, help="shorter usual jobs first")
    rules.add_argument("--fair-turns", choices=SWITCH, help="projects take turns")
    rules.add_argument("--quick-lane", choices=SWITCH,
                       help="custom mode: jobs that always finish quickly go ahead, once each")
    rules.add_argument("--quick-limit", type=int, metavar="SEC",
                       help="a quick job's longest recent run is under SEC (default 60)")
    rules.add_argument("--quick-place", choices=SWITCH,
                       help="one extra place per node for one quick job beside full slots")
    rules.add_argument("--reset", action="store_true", help="every rule back to its default")
    rules.add_argument("--json", action="store_true", help="stable keys for tools")
    owner_code.add(rules, "a change from this dev machine's key")
    rules.set_defaults(func=guarded(_rules))


def add_priority(actions: argparse._SubParsersAction) -> None:
    """`priority` under `mulebox project`."""
    priority = actions.add_parser("priority", help="show or set a project's level in the line")
    priority.add_argument("project", help="the name as `mulebox projects` shows it")
    priority.add_argument("level", nargs="?", help="low, normal, high or -3..3")
    owner_code.add(priority, "a change from this dev machine's key")
    priority.set_defaults(func=guarded(_priority))


def _pairs(values: list[str], what: str) -> dict[str, str]:
    out = {}
    for value in values:
        name, sep, level = value.rpartition("=")
        if not sep or not name:
            raise UsageError(f"--{what} wants NAME=LEVEL, got {value!r}")
        out[name] = level
    return out


def change_from(args: argparse.Namespace) -> dict[str, Any]:
    """The partial change the options ask for; empty when they only ask to show."""
    change: dict[str, Any] = {}
    if args.project:
        change["projects"] = _pairs(args.project, "project")
    if args.branch:
        change["branches"] = _pairs(args.branch, "branch")
    if args.workflow:
        change["workflows"] = _pairs(args.workflow, "workflow")
    if args.github is not None:
        change["github"] = args.github
    if args.aging is not None:
        change["aging_min"] = args.aging
    for name in ("shortest_first", "fair_turns", "quick_lane", "quick_place"):
        if getattr(args, name) is not None:
            change[name] = SWITCH[getattr(args, name)]
    if args.mode is not None:
        change["mode"] = args.mode
    if args.quick_limit is not None:
        change["quick_limit_s"] = args.quick_limit
    return change


def _levels(found: dict[str, int]) -> str:
    return ", ".join(f"{name} {level:+d}" for name, level in sorted(found.items())) or "none"


def _onoff(value: Any) -> str:
    return "on" if value else "off"


def render(body: dict[str, Any]) -> list[str]:
    rules = body["rules"]
    force = body.get("in_force") or rules  # an older coordinator has no modes
    aging = rules["aging_min"]
    on = bool(rules["projects"] or rules["branches"] or rules["github"]
              or rules.get("workflows") or force["shortest_first"] or force["fair_turns"]
              or force.get("quick_lane"))
    head = []
    if "modes" in body:
        head = [f"Order mode: {MODE_WORDS.get(rules['mode'], rules['mode'])}"]
    lane = []
    if "modes" in body:
        lane = [f"  2b. quick lane: {_onoff(force['quick_lane'])} (quick: 3 or more past runs, "
                f"the longest under {rules['quick_limit_s']}s; a long job is passed once), "
                f"quick place beside full slots: "
                f"{_onoff(force['quick_lane'] and rules['quick_place'])}"]
    return [
        *head,
        "The line, each step breaking the ties of the one before:",
        "  1. moves by hand (mulebox first|up|down|last), each pinning only the moved job",
        "  2. levels, higher first:",
        f"       projects       {_levels(rules['projects'])}",
        f"       branches       {_levels(rules['branches'])}",
        f"       GitHub runs    {rules['github']:+d}",
        f"       workflows      {_levels(rules.get('workflows') or {})}",
        f"       waiting        " + (f"+1 every {aging} min in line" if aging else "off"),
        *lane,
        f"  3. fair turns between projects: {_onoff(force['fair_turns'])}",
        f"  4. shortest first: {_onoff(force['shortest_first'])}",
        "  5. arrival",
        "Every rule is at its default: first come, first served." if not on else
        "`mulebox queue` and `mulebox status` say why each waiting job is where it is.",
        *steer_text.rules_line(body),
    ]


def _send(body: dict[str, Any], args: argparse.Namespace | None = None) -> dict[str, Any]:
    """A read as it is; a change with the user's code when the node asks for one (owner_code)."""
    if args is None:
        return connect().call(request(MessageType.QUEUE_RULES, **body)).body
    remote = connect()
    return owner_code.send(
        args, lambda code: remote.call(request(MessageType.QUEUE_RULES, **body, **code)).body,
        lambda: remote.call(request(MessageType.QUEUE_RULES, action="get")).body)


def _rules(args: argparse.Namespace) -> int:
    change = change_from(args)
    if args.reset and change:
        raise UsageError("--reset goes alone")
    if any(name in change for name in NEW_FIELDS):
        if "modes" not in _send({"action": "get"}):  # announced by the coordinator, never assumed
            raise UsageError("the node's mulebox is older than the order modes: upgrade it "
                             "(`mulebox setup <node>`), or set the other rules alone")
    body = (_send({"action": "reset"}, args) if args.reset else
            _send({"action": "set", "rules": change}, args) if change else
            _send({"action": "get"}))
    print(json.dumps(body, indent=2, sort_keys=True) if args.json else "\n".join(render(body)))
    return 0


def _priority(args: argparse.Namespace) -> int:
    if args.level is None:
        body = _send({"action": "get"})
    else:
        body = _send({"action": "set", "rules": {"projects": {args.project: args.level}}}, args)
    level = body["rules"]["projects"].get(args.project, 0)
    print(f"{args.project}\tlevel " + (f"{level:+d}" if level else "0 (normal)"))
    return 0
