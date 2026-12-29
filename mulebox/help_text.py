"""What `mulebox --help` and `mulebox help` say: the commands by what a person wants to do and by the
machine they are typed on, not one flat list. argparse still has each command's own options.

A new command needs a line in GROUPS, or its name in INTERNAL if only mulebox calls it
(tests/test_help.py)."""

from __future__ import annotations

import argparse
import difflib
import os
import shutil
import sys
import textwrap
from typing import NamedTuple


class Line(NamedTuple):
    usage: str        # as typed after `mulebox`
    does: str
    every_day: bool = False  # in the short list too


class Group(NamedTuple):
    key: str          # `mulebox help <key>`
    title: str
    lines: tuple[Line, ...]


GROUPS = (
    Group("start", "Set a project up", (
        Line("init", "write .mulebox.yml from this project's files", True),
        Line("doctor", "is everything ready? changes nothing", True),
        Line("warm", "download what a job needs ahead of time"),
        Line("skill install", "teach your agent mulebox"),
    )),
    Group("run", "Run something on a node", (
        Line("check [job]", "run a job from .mulebox.yml (default: check)", True),
        Line("run -- <command>", "run any command there, once", True),
        Line("hold <node>", "keep a node for yourself"),
        Line("release <id>", "give a held node back"),
    )),
    Group("follow", "See what happens", (
        Line("queue", "what runs, waits and just ended", True),
        Line("logs <id>", "a job's output", True),
        Line("status", "is mulebox on, here and on the node?", True),
        Line("status <id>", "how one job is doing"),
        Line("wait <id>", "wait for a job and end as it ends"),
        Line("events <id>", "a job's changes, one a line"),
        Line("fetch <id>", "bring the files a job kept here"),
        Line("history", "finished jobs"),
        Line("dashboard open", "all of it in the browser", True),
        Line("tray on", "an icon in this desktop's bar"),
    )),
    Group("steer", "Change a job or its place in line", (
        Line("cancel <id>", "stop a job", True),
        Line("pause <id>", "hold a job; `resume <id>` lets it go on", True),
        Line("resume <id>", "let a paused job go on"),
        Line("first <id>", "to the front of the line; also up, down, last", True),
        Line("up <id>", "one place ahead"),
        Line("down <id>", "one place back"),
        Line("last <id>", "to the end of the line"),
        Line("boost <id>", "give a job the whole machine first"),
        Line("normal <id>", "end a boost"),
        Line("ok <id>", "answer a job that asks whether it may go on"),
    )),
    Group("nodes", "Nodes: the machines that do the work", (
        Line("setup <node>", "install or upgrade mulebox on a node", True),
        Line("machine list", "every node, online or not", True),
        Line("off [node]", "stop all of mulebox there, or on this machine", True),
        Line("on [node]", "start it again as it was", True),
        Line("machine drain <node>", "finish what runs, take no new jobs"),
        Line("machine", "resume, configure, check or remove a node"),
        Line("nodes", "which node a job goes to, and in what order"),
        Line("storage", "what mulebox keeps on each node, and cleaning it"),
        Line("mirrors", "where Docker images come from"),
        Line("light", "small jobs that run beside the others"),
        Line("device", "this machine's own key for a node"),
    )),
    Group("projects", "Projects", (
        Line("projects", "every project that ran here"),
        Line("project", "pause, clean, reset or retire one"),
        Line("gate", "smart CI: skip on GitHub what already passed here"),
        Line("join", "how often branches wait with the same job"),
    )),
    Group("numbers", "Numbers", (
        Line("stats", "how long jobs took"),
        Line("usage", "the cores and memory jobs really used"),
    )),
    Group("away", "Away from home", (
        Line("away on --for 8h", "open remote access; `away off` closes it", True),
        Line("remote pair", "let this machine in from away, once, at home", True),
        Line("remote", "paired machines, their projects, setting it up"),
        Line("2fa", "codes from your phone"),
    )),
    Group("agents", "For agents", (
        Line("contract", "this project's jobs and the rules", True),
        Line("guide [topic]", "everything else, by topic", True),
        Line("agents", "whether an agent's request needs your yes"),
        Line("skill", "install, update or check the skill"),
        Line("feedback", "report what mulebox could not handle"),
    )),
    Group("on-node", "Typed on the node itself", (
        Line("service", "mulebox's own services: status, restart, stop, logs"),
        Line("runner", "GitHub Actions runners"),
        Line("toolchain", "pinned Node, Python, Go and others"),
        Line("cache", "package caches"),
        Line("data", "files a project keeps fresh"),
        Line("dashboard", "the dashboard's password, certificate and firewall"),
        Line("remote-gateway", "remote access: `away on|off|status`, `limits`"),
    )),
    Group("on-vps", "Typed on the VPS, with sudo", (
        Line("relay on --for 3h", "start the relay; `relay off` stops it"),
        Line("relay status", "is it on, until when, who is connected"),
        Line("relay", "plan, install, check or remove it"),
    )),
    Group("other", "Other", (
        Line("version", "the installed version"),
        Line("help [word]", "this; a command, a group or any word"),
    )),
)

# Only mulebox itself, its services or CI call these.
INTERNAL = frozenset({
    "rpc", "rpc-upload", "rpc-upload-plan", "rpc-upload-delta", "rpc-download", "rpc-upload-files",
    "rpc-download-files", "ssh-gate", "authorize-worker", "authorize-device", "coordinator", "worker",
    "project-home", "upgrade-queue", "upgrade-wait", "upgrade-report", "upgrade-fetch", "node-offers",
    "runner-hook", "passed",
})
SHORT_END = """\
Every command:         mulebox help all
One command:           mulebox help check     (or: mulebox check --help)
One part of these:     mulebox help steer     (run, follow, nodes, away, ...)
Find one by a word:    mulebox help docker
<id> is a job's id, as `mulebox queue` shows it; <node> is a node's name."""


def _bold(text: str) -> str:
    plain = os.environ.get("NO_COLOR") or not sys.stdout.isatty()
    return text if plain else f"\033[1m{text}\033[0m"


def _rows(lines: list[Line]) -> list[str]:
    wide, start = min(shutil.get_terminal_size().columns, 100), 30
    out = []
    for line in lines:
        said = textwrap.wrap(line.does, max(wide - start, 30))
        out.append(f"  {'mulebox ' + line.usage:<{start - 3}} {said[0]}")
        out += [" " * start + more for more in said[1:]]
    return out


def _group(group: Group, short: bool = False) -> list[str]:
    lines = [line for line in group.lines if line.every_day or not short]
    return [_bold(group.title), *_rows(lines), ""] if lines else []


def short() -> str:
    """What a person needs on most days; the rest is one command away."""
    out = ["mulebox runs builds and tests on your own machines, through one queue.", ""]
    for group in GROUPS:
        out += _group(group, short=True)
    return "\n".join([*out, SHORT_END])


def everything() -> str:
    out: list[str] = []
    for group in GROUPS:
        out += _group(group)
    return "\n".join([*out, "One command's options: mulebox help <command>"])


def commands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    """Every command's own parser, by name."""
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


def near(word: str) -> list[str]:
    """Commands a mistyped `word` may have meant."""
    named = sorted({line.usage.split()[0] for group in GROUPS for line in group.lines})
    return difflib.get_close_matches(word, named, n=3, cutoff=0.6)


def about(word: str, parser: argparse.ArgumentParser) -> tuple[str, int]:
    """`mulebox help <word>`: a group, a command, or every line with the word; and the exit code."""
    if word == "all":
        return everything(), 0
    known = commands(parser)
    group = next((g for g in GROUPS if g.key == word), None)
    if group:  # `run`, `nodes` and `away` name a command too: both are shown
        text = "\n".join(_group(group)).rstrip()
        return (f"{text}\n\n{known[word].format_help().rstrip()}" if word in known else text), 0
    if word in known:
        text = known[word].format_help().rstrip()
        mine = [line for g in GROUPS for line in g.lines if line.usage.split()[0] == word]
        # One line that only repeats the name adds nothing to the options above it.
        return text + ("\n\n" + "\n".join(["often used:", *_rows(mine)]) if len(mine) > 1 else ""), 0
    found = [line for g in GROUPS for line in g.lines if word.lower() in f"{line.usage} {line.does}".lower()]
    if found:
        return "\n".join(_rows(found)), 0
    close = near(word)
    return f"nothing about {word!r}" + (f"; did you mean {', '.join(close)}?" if close else "") + \
        "\nEvery command: mulebox help all", 2


class Parser(argparse.ArgumentParser):
    """`mulebox`'s own parser: the grouped help, and a mistyped command answered in two lines."""

    def format_help(self) -> str:
        return short() + "\n"


def unknown(argv: list[str], parser: argparse.ArgumentParser) -> str | None:
    """What to say to a command that does not exist, or None."""
    if not argv or argv[0].startswith("-") or argv[0] in commands(parser):
        return None
    close = near(argv[0])
    return f"mulebox: there is no command {argv[0]!r}" + \
        (f". Did you mean: {', '.join('mulebox ' + c for c in close)}?" if close else ".") + \
        "\nThe commands: mulebox help"
