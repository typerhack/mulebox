"""`mulebox tray`: mulebox's icon in the desktop's bar, on this dev machine alone (tray.py).

    mulebox tray on                    put it in the bar, now and at each login (installs it the first time)
    mulebox tray off                   take it away and stop its program, until `on`
    mulebox tray install               put it in the bar and start it at login
    mulebox tray status                whether it is there, hidden, or waits for a tray
    mulebox tray hide [--until-login]  the same as off, or only until the next login
    mulebox tray show                  bring a hidden one back, the same as on
    mulebox tray autostart on|off      whether it starts at login
    mulebox tray notify on|off         a notification for a failed job or an agent's question (Linux)
    mulebox tray count [on|off]        how many jobs run beside every machine's icon (tray_count.py)
    mulebox tray uninstall             take it away with every file of it

Nothing shows until `on` or `install`. Each takes `--json`.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from typing import Any

from mulebox.client import tray, tray_count, tray_told
from mulebox.client.guard import guarded
from mulebox.common import error_codes, off_mark
from mulebox.common.error_report import Kinds
from mulebox.common.errors import MuleboxError

KINDS = (((off_mark.MachineOff,), error_codes.NOT_STARTED, "dev.off"),  # `mulebox on` brings it back
         ((MuleboxError, OSError), 1, "tray.failed"),)
BACK = "bring it back: mulebox tray on"
State = dict[str, Any]


def register(sub: argparse._SubParsersAction) -> None:
    top = sub.add_parser("tray", help="mulebox's icon in this dev machine's desktop bar: on, off")
    actions = top.add_subparsers(dest="tray_command", metavar="<action>", required=True)

    def add(name: str, text: str, act: Callable[[argparse.Namespace], State],
            lines: Callable[[State], list[str]], kinds: Kinds = KINDS,
            sends: bool = False) -> argparse.ArgumentParser:
        cmd = actions.add_parser(name, help=text)
        cmd.add_argument("--json", action="store_true")

        def run(args: argparse.Namespace) -> int:
            state = act(args)
            print(json.dumps(state) if args.json else "\n".join(lines(state)), flush=True)
            if name not in ("status", "refresh", "count"):
                tray_told.tell()  # last: the icon's own menu waits for no node
            return 0

        cmd.set_defaults(func=guarded(run, kinds=kinds, sends=sends))
        return cmd

    add("on", "put the icon in the bar, now and at each login; installs it the first time",
        lambda _: tray.switch(True), _installed, sends=True)
    add("off", "take the icon away and stop its program, until `mulebox tray on`",
        lambda _: tray.switch(False), _hidden)
    add("install", "put the icon in the bar and start it at login",
        lambda _: tray.part().install(), _installed, sends=True)
    add("show", "bring a hidden icon back, starting at login again",
        lambda _: tray.part().show(), _shown, sends=True)
    hide = add("hide", "take the icon away; nothing changes on the node",
               lambda args: tray.part().hide(until_login=args.until_login), _hidden)
    hide.add_argument("--until-login", action="store_true",
                      help="only until you log in again (otherwise for good)")
    start = add("autostart", "whether the icon starts at login",
                lambda args: tray.part().autostart(args.switch == "on"), lambda s: [_login(s)])
    start.add_argument("switch", choices=("on", "off"))
    tell = add("notify", "a notification when a job of yours fails or an agent asks you something",
               lambda args: tray.notify(args.switch == "on"), lambda s: [_notify(s)])
    tell.add_argument("switch", choices=("on", "off"))
    shown = add("count", "whether every machine's icon shows how many jobs run, when more than one does",
                lambda args: tray_count.count(args.switch), tray_count.lines, kinds=())
    shown.add_argument("switch", nargs="?", choices=("on", "off"))
    add("refresh", "bring an installed icon to this mulebox; `mulebox setup` runs it",
        lambda _: {"refreshed": tray.refresh()},
        lambda s: ["the icon is this mulebox's now" if s["refreshed"] else "nothing to bring along"])
    add("status", "whether the icon is in the bar", lambda _: tray.part().status(), status_lines)
    add("uninstall", "take the icon away with every file of it",
        lambda _: tray.part().uninstall(), _removed)


def _login(state: State) -> str:
    return "starts at login" if state["autostart"] else "does not start at login"


def _notify(state: State) -> str:
    return ("notifications are on: a failed job of yours, an agent's question" if state["notify"]
            else "notifications are off; turn them on with `mulebox tray notify on`")


def _shown(state: State) -> list[str]:
    if not state["running"]:
        where = "the icon's program did not stay up; `mulebox tray status` says more"
    elif state.get("tray") is False:
        where = "the icon's program runs and waits: this desktop shows no tray"
    else:
        where = f"the icon is in the bar, and {_login(state)}"
    return [where, *(state.get("notes") or ()), *(state.get("tips") or ())]


def _installed(state: State) -> list[str]:
    return [*_shown(state), "take it away: mulebox tray off, or the icon's own menu"]


def _hidden(state: State) -> list[str]:
    if not state.get("installed", True):
        return ["there is no icon on this machine; `mulebox tray on` puts it in the bar"]
    until = state["hidden"] == "until-login"
    return ["hidden until you log in again" if until
            else "hidden, and no longer started at login", BACK]


def _removed(state: State) -> list[str]:
    removed = state.get("removed") or []
    return [f"removed {path}" for path in removed] or ["there was no icon to remove"]


def status_lines(state: State) -> list[str]:
    if not state["installed"]:
        return ["not installed; put it in the bar with `mulebox tray on`"]
    lines = []
    if state["hidden"]:
        until = " until you log in again" if state["hidden"] == "until-login" else ""
        lines += [f"hidden by you on this dev machine{until} ({_when(state['hidden_at'])})", BACK]
    elif not state["running"]:
        lines.append("stopped; start it with `mulebox tray on`")
    elif state.get("tray") is False:
        lines.append("running, and waiting for a tray")
    else:
        lines.append("running, in mulebox's own panel" if state.get("panel") else
                     "running; if you do not see the icon, your desktop may be hiding it")
    lines.append(_login(state))
    if "notify" in state:
        lines.append(_notify(state))
    if (has := state.get("tray")) is not None:
        lines.append(f"this desktop has a tray: {'yes' if has else 'no'}"
                     + (f" ({state['desktop']})" if state["desktop"] else ""))
    lines += [*(state.get("notes") or ()), *(state.get("tips") or ())]
    if state.get("log"):
        lines += ["its last lines:", *(f"  {line}" for line in state["log"])]
    return lines


def _when(at: Any) -> str:
    if not isinstance(at, int | float):
        return "when is not known"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
