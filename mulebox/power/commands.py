"""`mulebox off [node]` and `mulebox on [node]` (design.md, Turning mulebox off). With no name this
machine, whatever it is: a dev machine, a node or both. `mulebox status` with no job is status.py's."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from typing import Any

from mulebox.client import actor, dev_machine
from mulebox.client.guard import guarded
from mulebox.common import error_codes, off_mark
from mulebox.common.config import load_node_config, node_config_path
from mulebox.common.errors import MuleboxError
from mulebox.power import machine, remote
from mulebox.power.steps import PowerError

KINDS = (((PowerError,), error_codes.FAILED, "power.failed"),
         ((off_mark.MachineOff,), error_codes.NOT_STARTED, "dev.off"))


def register(sub: argparse._SubParsersAction) -> None:
    off = sub.add_parser("off", help="stop all of mulebox on a machine, until `mulebox on`")
    _node(off)
    off.add_argument("--now", action="store_true",
                     help="do not wait for the jobs that run there; they end interrupted")
    off.add_argument("--reason", help="why, shown to everyone it holds up (required when an agent "
                                      "runs it, which it does only when its user asks)")
    off.add_argument("--by", help="who is asking, when mulebox cannot tell")
    off.set_defaults(func=guarded(_off, kinds=KINDS))
    on = sub.add_parser("on", help="start again what `mulebox off` stopped")
    _node(on)
    on.set_defaults(func=guarded(_on, kinds=KINDS))
    for cmd in (off, on):  # who asked, from the dev machine that runs it here over ssh (remote.py)
        cmd.add_argument("--told", help=argparse.SUPPRESS)


def _node(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("node", nargs="?",
                        help="a node, by the name `mulebox setup` took (at home only); this machine "
                             "when left out")


def _say(line: str) -> None:
    """Never in the way of what it tells: over a dropped ssh, or into a closed pipe, there is no one to
    read it, and stopping half-way for that would be worse. Later lines go nowhere."""
    try:
        print(f"mulebox: {line}", flush=True)
    except (OSError, ValueError):
        _nowhere(sys.stdout)
        _nowhere(sys.stderr)


def _nowhere(out: Any) -> None:
    try:
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, out.fileno())
        os.close(null)
    except (OSError, ValueError, AttributeError):
        pass


def _elsewhere(name: str | None) -> bool:
    """Whether `name` is another machine than this one."""
    if name is None:
        return False
    mine = {dev_machine.name(), dev_machine.name().split(".")[0], "localhost"}
    if node_config_path().exists():
        try:
            mine.add(load_node_config().name)
        except MuleboxError:  # told where it matters, when this machine itself is turned off
            pass
    return name not in mine


def _asked(args: argparse.Namespace) -> dict[str, Any]:
    """`by` and `why`; a person by their login's name, which a pause leaves out."""
    if args.told:
        from mulebox.coordinator import pause_notes

        try:
            said = json.loads(args.told)
        except ValueError:
            said = {}
        said = said if isinstance(said, dict) else {}
        return {"by": pause_notes.clean_by(said.get("by")), "why": pause_notes.clean_why(said.get("why"))}
    said = actor.fields(args, "a machine") if args.command == "off" else {"by": actor.who()}
    by = {k: v for k, v in said["by"].items() if k != "from"}  # a whole machine, whatever the folder
    if not by.get("agent") and (person := os.environ.get("USER")):
        by = {**by, "person": person}
    return {"by": by, "why": said.get("why")}


def _follow_the_line() -> None:
    """The dev machine holds this command's stdin open for as long as it wants it: once it closes,
    stop as at Ctrl-C (which does nothing past the wait, machine.py)."""
    def watch() -> None:
        try:
            while os.read(0, 4096):
                pass
        except OSError:
            pass
        os.kill(os.getpid(), signal.SIGINT)
    threading.Thread(target=watch, daemon=True).start()


def _there(args: argparse.Namespace, words: list[str]) -> int:
    return remote.run(args.node, words, _asked(args), lambda line: print(line, flush=True),
                      lambda text: print(text, file=sys.stderr, flush=True))


def _off(args: argparse.Namespace) -> int:
    asked = _asked(args)
    if _elsewhere(args.node):
        return _there(args, ["off", *(["--now"] if args.now else [])])
    if args.told:
        _follow_the_line()
    with off_mark.alone():
        machine.turn_off(machine.here(), asked["by"], asked["why"], _say, now=args.now)
    return 0


def _on(args: argparse.Namespace) -> int:
    if _elsewhere(args.node):
        return _there(args, ["on"])
    with off_mark.alone():
        machine.turn_on(machine.here(), _say)
    return 0
