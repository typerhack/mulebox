"""CLI `mulebox skill install|update|status`. An agent runs `update` when `mulebox contract`
says its skill is out of date (client/skill_install.py); `install` is a person's choice.

Without `--config-dir` they cover every Claude config folder that exists here
(client/skill_install.py). `status` changes nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

from mulebox import version
from mulebox.client import skill_install
from mulebox.client.commands import UsageError, guarded
from mulebox.client.contract import SCHEMA
from mulebox.client.skill_install import Copy
from mulebox.common import latest_release, upgrade, versions

Action = Callable[[Copy, str], str]


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("skill", help="install, update or check the agent skill")
    actions = parser.add_subparsers(dest="skill_command", metavar="<action>", required=True)
    for name, handler, text in (
        ("install", _install, "add the skill to the Claude config folders that lack it"),
        ("update", _update, "replace out-of-date copies with this mulebox's skill"),
        ("status", _status, "show each copy against this mulebox's skill; changes nothing"),
    ):
        action = actions.add_parser(name, help=text)
        action.add_argument("--config-dir", action="append", type=Path, default=[],
                            help="this folder instead of those found; may repeat")
        if name == "status":
            action.add_argument("--json", action="store_true", help="stable keys for tools")
        action.set_defaults(func=guarded(handler))


def found_folders() -> list[Path]:
    return skill_install.config_folders(os.environ, Path.home())


def _folders(args: argparse.Namespace) -> list[Path]:
    for folder in args.config_dir:
        if not folder.is_dir():
            raise UsageError(f"no such folder: {folder}")
    folders = args.config_dir or found_folders()
    if not folders:
        raise UsageError("no Claude config folder found (~/.claude, ~/.claude-work or "
                         f"{skill_install.ENV_FOLDER}); name one with --config-dir")
    return folders


def _apply(args: argparse.Namespace, action: Action) -> int:
    packaged = skill_install.packaged_text()
    try:
        for copy in skill_install.inspect_all(_folders(args), packaged):
            print(f"{copy.folder}: {action(copy, packaged)}")
    except OSError as exc:
        raise UsageError(f"cannot write the skill: {exc}") from exc
    return 0


def _install(args: argparse.Namespace) -> int:
    return _apply(args, skill_install.install)


def _update(args: argparse.Namespace) -> int:
    return _apply(args, skill_install.update)


def _status(args: argparse.Namespace) -> int:
    """Which mulebox this is, against the latest release, and which mulebox wrote each copy of
    the skill, each with what to run when it is behind."""
    packaged = skill_install.packaged_text()
    folders = args.config_dir or found_folders()
    copies = skill_install.inspect_all(folders, packaged)
    here, newest, how = version.get_version(), latest_release.latest(), upgrade.kind()
    if args.json:
        rows = [{"folder": str(c.folder), "state": c.state, "schema": c.schema,
                 "version": c.version} for c in copies]
        sys.stdout.write(json.dumps({"version": here, "latest_release": newest, "installed": how,
                                     "contract_schema": SCHEMA, "copies": rows}, indent=2) + "\n")
        return 0
    print(f"this mulebox: {here} ({_how(how)})")
    print(f"latest release: {_against(here, newest)}")
    for copy in copies:
        print(f"skill in {_short(copy.folder)}: {_copy_line(copy, here)}")
    if not copies:
        print("skill: no Claude config folder found (~/.claude, ~/.claude-work); "
              "`mulebox skill install --config-dir <folder>` puts it in another")
    return 0


def _how(kind: str) -> str:
    return {"checkout": "from a git checkout", "pipx": "installed with pipx",
            "uv": "installed with uv"}.get(kind, "installed")


def _against(here: str, newest: str | None) -> str:
    if newest is None:
        return "could not ask PyPI (offline?), so not known"
    order = versions.compare(here, newest)
    if order == 0:
        return f"{newest}, the one you have"
    if order == 1:
        return f"{newest}; yours is newer and not released yet"
    return (f"{newest}; yours is older. Upgrade: {upgrade.command()}, then "
            "`mulebox skill update`")


def _copy_line(copy: Copy, here: str) -> str:
    made = f"from mulebox {copy.version}" if copy.version else "from a mulebox before 1.55.3"
    update = ("Run `mulebox skill update`, or ask your agent to update the mulebox skill "
              f"(it then has this mulebox's, {here})")
    if copy.state == skill_install.CURRENT:
        return f"{here}, the same as this mulebox: up to date"
    if copy.state == skill_install.BEHIND:
        return f"{made}, out of date. {update}"
    if copy.state == skill_install.DIFFERS:
        return f"{made}, not the same as this mulebox's (older, or edited by hand). {update}"
    if copy.state == skill_install.AHEAD:
        return f"{made}, newer than this mulebox. Upgrade mulebox: {upgrade.command()}"
    if copy.state == skill_install.LINKED:
        return "a link: it follows the folder it points to"
    return "not installed. `mulebox skill install` adds it"


def _short(folder: Path) -> str:
    home = Path.home()
    return f"~/{folder.relative_to(home)}" if folder.is_relative_to(home) else str(folder)
