"""`mulebox gate status|on|off`: smart or standard CI for this project (M34.7, design.md, Smart
or standard; the node's side: coordinator/gate_mode.py).

    mulebox gate status [--json]       smart or standard, why, and whether the workflow asks
    mulebox gate off                   standard CI: every CI job runs (an agent may, and says so)
    mulebox gate on                    smart CI (an agent only on the user's yes)
    mulebox gate clear                 back to the node's default
    ... --default                      the node's default instead of this project's

`status` also reads `.github/workflows/` for the question step (`mulebox passed`): without it
CI never asks, whatever the switch says, and the command shows the job to add.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from mulebox.client import actor
from mulebox.client.commands import connect, guarded, project_here
from mulebox.client.remote import request
from mulebox.common.protocol import MessageType

ACTIONS = {"status": "read", "on": "smart", "off": "standard", "clear": "clear"}
QUESTION = "mulebox passed"
SKIPS = ("nothing yet: CI asks and the node records the answer (watch-only); skipping the jobs "
         "equal to a verified pass comes with M34.5")


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("gate", help="smart or standard CI for this project")
    found.add_argument("action", choices=sorted(ACTIONS), nargs="?", default="status")
    found.add_argument("--default", action="store_true", help="the node's default for every "
                                                               "project instead of this one")
    found.add_argument("--json", action="store_true", help="the answer as JSON")
    found.set_defaults(func=guarded(_gate))


def workflow_asks(root: Path) -> list[str]:
    """The workflow files under the repository's `.github/workflows` that run the question."""
    for folder in (root, *root.parents):
        flows = folder / ".github" / "workflows"
        if flows.is_dir():
            return sorted(str(p.relative_to(folder)) for p in flows.glob("*.y*ml")
                          if QUESTION in p.read_text(encoding="utf-8", errors="replace"))
        if (folder / ".git").exists():
            break
    return []


def _gate(args: argparse.Namespace) -> int:
    project, root = project_here()
    body: dict[str, Any] = {"action": ACTIONS[args.action],
                            **({"default": True} if args.default else {"project": project.project})}
    if args.action != "status":
        body["by"] = actor.who()
    reply = connect().call(request(MessageType.GATE, **body)).body
    asks = workflow_asks(root)
    found = {"project": None if args.default else project.project, "mode": reply.get("mode"),
             "from": reply.get("from"), "workflow_asks": asks,
             "skips": SKIPS if reply.get("mode") == "smart" and asks else "nothing",
             "changes": reply.get("changes") or []}
    if args.json:
        print(json.dumps(found, sort_keys=True))
        return 0
    what = "the node's default" if args.default else project.project
    sys.stderr.write(f"mulebox: {what}: {found['mode']} CI ({found['from']})\n")
    if not args.default:
        if asks:
            sys.stderr.write(f"mulebox: the workflow asks the node in {', '.join(asks)}; "
                             f"smart CI skips {found['skips']}\n")
        else:
            sys.stderr.write("mulebox: no workflow asks the node yet (`mulebox passed`), so CI "
                             "runs every job; docs/agents.md, CI asks the node, has the job to "
                             "add, with the user's yes\n")
    return 0
