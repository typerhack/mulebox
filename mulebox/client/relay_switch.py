"""The relay on the VPS, switched and read from the dev machine (design.md, Away mode, two locks, and The
relay, switched from the dev machine): over the user's own ssh, with the sudo rule `mulebox relay
install` wrote for them (relay/sudo_rule.py), so no password.

- On: first the time the relay stops by itself (`mulebox-relay ... until`; `no end` for until it is
  turned off), then `systemctl start`. It is back after the VPS restarts (`systemctl enable`) when it has
  no end, or while nodes in other places need it.
- Off: `systemctl stop`, and not back after a restart.
- Read: systemd's word, and the status file, which every user of the VPS may read.

A relay installed in Docker takes the time through its image (relay/docker.py, `until_argv`), tried when
the program's line is refused, so the dev machine need not know how the VPS runs it. Which VPS is
never this module's: away.py keeps its ssh name, given in a terminal.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from mulebox.client.remote_pair import RemoteError, error
from mulebox.common import ssh
from mulebox.relay import docker, paths

SERVICE = paths.SERVICE
RELAY_USER = paths.USER
RELAY_BIN = paths.BINARY
RELAY_STATE = paths.STATE
SSH_TIMEOUT_S = 30
END_WAIT_S = 8  # the relay writes its status as it starts and every 5 s: a running one says a new end by then
LOOK = f"systemctl is-active {SERVICE}; cat {paths.STATUS} 2>/dev/null"
STAYS_OFF = ("disabled", "static", "masked", "linked", "indirect", "not-found")  # systemctl is-enabled
LEFT = "somebody else switched it just now, and that was left as it is"
Run = Callable[..., ssh.RemoteResult]
RULE_FIX = ("on the VPS, the owner runs `sudo \"$(command -v mulebox)\" relay install` again "
            "(mulebox 1.79.0 or later), which adds the rule that lets `mulebox away` switch the "
            "relay with no password")
OLD_RELAY_FIX = ("this relay may be too old to run with no end: on the VPS, the owner upgrades "
                 "mulebox and runs `sudo \"$(command -v mulebox)\" relay install` again; until then, "
                 "start it for a time (`mulebox away on --for 12h`)")


def _on_vps(target: str, argv: list[str], stdin: bytes | None = None,
            run: Run | None = None) -> ssh.RemoteResult:
    try:
        return (run or ssh.run_remote)(target, argv, stdin=stdin, timeout_s=SSH_TIMEOUT_S,
                                       check=False)
    except ssh.SSHError as exc:
        raise error(f"the VPS {target} did not answer over ssh: {exc}",
                    "remote.relay_switch") from exc


def _sudo(target: str, argv: list[str], stdin: bytes | None = None,
          run: Run | None = None) -> str:
    done = _on_vps(target, ["sudo", "-n", *argv], stdin, run)
    if done.exit_code != 0:
        said = done.stderr.decode(errors="replace").strip()
        missing = "password" in said or "not allowed" in said
        failed = error(f"the relay on {target} could not be switched: "
                       f"{said or done.exit_code}", "remote.relay_switch")
        failed.fix = RULE_FIX if missing else (f"`mulebox relay check <name> --vps {target}` "
                                               "says what is wrong on the VPS")
        raise failed
    return done.stdout.decode(errors="replace")


def service(target: str, act: str, run: Run | None = None) -> None:
    """One of the sudo rule's acts (relay/sudo_rule.py, ACTS) on the relay's service."""
    _sudo(target, ["systemctl", act, SERVICE], run=run)


def tell(target: str, what: str, run: Run | None = None) -> dict[str, Any]:
    """The relay's end time, `no end`, `nodes on|off` or `back ...`, on its command's stdin; its answer."""
    told = f"{what}\n".encode()
    try:
        said = _sudo(target, ["-u", RELAY_USER, RELAY_BIN, "--state", RELAY_STATE, "until"], told, run)
    except RemoteError as first:
        try:  # sudo finds the full path of docker itself, as the rule names it
            said = _sudo(target, docker.until_argv("docker"), told, run)
        except RemoteError:
            raise first from None
    try:
        answer = json.loads(said)
    except ValueError:
        answer = None
    return answer if isinstance(answer, dict) else {}


def relay_state(target: str, run: Run | None = None) -> str:
    """`on`, `off`, or `unknown` when the VPS does not answer."""
    try:
        done = _on_vps(target, ["systemctl", "is-active", SERVICE], run=run)
    except RemoteError:
        return "unknown"
    return "on" if done.stdout.decode(errors="replace").strip() == "active" else "off"


def start(target: str, until: int | None, run: Run | None = None, must_end: bool = False) -> bool | None:
    """Starts the relay until `until`, or until it is stopped when None. Whether nodes in other places keep it on,
    so that no time stops it (None: it does not say). With `must_end` it is a success only once the relay says
    that its time stops it, and else put back as it was: `mulebox relay on --for` refuses such nodes on the VPS too
    (relay/state.py). A relay with the word `back` says so in its answer, an older one only once it runs."""
    before = look(target, run) if must_end and until is not None else None
    if before:
        if before["nodes"]:
            raise _held()
        if before["state"] == "unknown" or (before["state"] == "on" and not before["said"]):
            raise error(f"the VPS {target} did not say how the relay is, so nothing was changed: try again",
                        "remote.relay_switch")
    try:
        told = tell(target, "no end" if until is None else str(until), run)
    except RemoteError as exc:
        if until is None and exc.fix != RULE_FIX:
            exc.fix = OLD_RELAY_FIX
        raise
    knows = "back" in (told.get("can") or [])
    if before and knows:
        before["until"] = told.get("was")  # what the relay had, where its status is some seconds old
        if told.get("nodes"):  # not started for it: only the end goes back
            try:
                _back(target, until, before["until"], run)
            except RemoteError as exc:
                raise _held(f"the end asked for is still written there and counts once they are off ({exc})") from exc
            raise _held()
    try:
        service(target, "start", run)
    except RemoteError as exc:
        if not before:
            raise
        now = _put_back(target, until, before, knows, run)  # its answer may be lost, and the relay run
        failed = error(f"{exc}; {now}", exc.error_code)
        failed.fix = exc.fix
        raise failed from exc
    if knows:  # its answer comes from the files the relay goes by; the status file may be old, or stuck
        nodes: bool | None = told.get("nodes") is True
        if not _came_up(target, run):
            now = f"; {_put_back(target, until, before, knows, run)}" if before else ""
            raise error(f"the relay was told to start but does not run{now}", "remote.relay_switch")
    else:
        nodes = until is not None and _for_nodes(target, until, run)
    if before and nodes is not False:
        now = _put_back(target, until, before, knows, run)
        if nodes:
            raise _held(now)
        raise error(f"the relay did not say whether its time stops it, so its end could not be checked; {now}",
                    "remote.relay_switch")
    if until is None or nodes:
        service(target, "enable", run)
    elif nodes is False:  # an older relay does not say: left as it was
        try:
            service(target, "disable", run)
        except RemoteError:
            pass  # its end stands, also after a restart of the VPS
        if knows:
            nodes = _enabled_by_another(target, until, run)
            if before and nodes:  # let in since the relay's first answer, and its end was promised
                raise _held(_put_back(target, until, before, knows, run))
    return nodes


def _came_up(target: str, run: Run | None) -> bool:
    """Whether a relay just started runs: systemd calls it started before it has its port. Its status file is new with
    each start, written once it listens; one that cannot write it counts when it still runs after the wait."""
    ends = time.monotonic() + END_WAIT_S
    while True:
        found = look(target, run)
        if found["said"] or time.monotonic() >= ends:
            return found["state"] == "on"
        time.sleep(1)


def _enabled_by_another(target: str, until: int, run: Run | None) -> bool:
    """After `disable`: what another machine switched since needs the relay after a restart of the VPS, so that is given
    back. Whether nodes in other places need it. Putting an end back as itself only asks how things are."""
    now = _back(target, until, until, run)
    nodes = now.get("nodes") is True
    for_good = now.get("back") is False and now.get("until") is None and relay_state(target, run) == "on"
    if nodes or for_good:
        service(target, "enable", run)
    return nodes


def _held(now: str = "") -> RemoteError:
    return error("nodes in other places keep the relay on, so no time stops it" + (f"; {now}" if now else ""),
                 "remote.relay_held")


def _put_back(target: str, asked: int, before: dict[str, Any], knows: bool, run: Run | None) -> str:
    """The relay as it was before a start until `asked`, and how it is now, in words. One that `knows` the word
    does the check that nobody else switched it since and the undoing in one step (until.rs)."""
    off = before["state"] == "off"
    try:
        if not knows:
            return _put_back_old(target, asked, before, run)
        said = _back(target, asked, "off" if off else before["until"], run)
        if said.get("back") is False:
            return LEFT
        if said.get("back") is not True:
            return "it did not say whether it was put back as it was"
        if not off:
            return "it runs as before"
        if said.get("nodes"):
            return "it runs on, as nodes in other places need it now"
        ends = time.monotonic() + END_WAIT_S
        while relay_state(target, run) != "off":  # it sees its end within 5 s
            if time.monotonic() >= ends:
                return "it was told to stop, which takes some seconds"
            time.sleep(1)
        return "it is off again"
    except RemoteError as exc:
        return f"it could not be put back as it was and may run with no end ({exc})"


def _back(target: str, asked: int, before: int | str | None, run: Run | None) -> dict[str, Any]:
    return tell(target, f"back {asked} {'no end' if before is None else before}", run)


def _put_back_old(target: str, asked: int, before: dict[str, Any], run: Run | None) -> str:
    """For a relay without that word: two steps. Another machine switched it when its status says
    another end than this one asked for and than it said before (that would be an old status), or none though no
    node keeps it on. A status from before a start is gone, so of a relay that was off none is old."""
    found = look(target, run)
    old = found["until"] == asked or (before["state"] == "on" and found["until"] == before["until"])
    if not old and (found["until"] is not None or found["nodes"] is False):
        return LEFT
    if before["state"] == "off":
        service(target, "stop", run)
        return "it is off again"
    tell(target, "no end" if before["until"] is None else str(before["until"]), run)
    return "it runs as before"


def stop(target: str, run: Run | None = None) -> None:
    """Stops it, and keeps it stopped over a restart of the VPS. A mark for nodes in other places stays, so
    the next start brings them back too."""
    service(target, "stop", run)
    _not_back(target, run)


def _not_back(target: str, run: Run | None) -> None:
    """Not started when the VPS restarts. A sudo rule from before nodes in other places does not allow that: then
    systemd is asked, which needs no rule, and only a relay it says stays off passes."""
    try:
        service(target, "disable", run)
    except RemoteError as exc:
        try:
            said = _on_vps(target, ["systemctl", "is-enabled", SERVICE], run=run).stdout
        except RemoteError:
            said = b""
        if said.decode(errors="replace").strip() in STAYS_OFF:
            return
        failed = error(f"the relay on {target} is stopped now but may start again when the VPS restarts: {exc}",
                       "remote.relay_switch")
        failed.fix = exc.fix
        raise failed from exc


def _for_nodes(target: str, until: int, run: Run | None) -> bool | None:
    """Whether nodes in other places keep it on, once it was given the end `until`; None when it does not say in
    time. A relay says an end only while that stops it (crates/mulebox-relay/src/until.rs, `end`), one from before
    1.218 too, which has no word on nodes. Its status is some seconds old: only this very end counts."""
    ends = time.monotonic() + END_WAIT_S
    while True:
        found = look(target, run)
        if found["nodes"] or found["until"] == until:
            return bool(found["nodes"])
        if time.monotonic() >= ends:
            return None
        time.sleep(1)


def look(target: str, run: Run | None = None) -> dict[str, Any]:
    """The relay as it is: `state` (`on`, `off`, `unknown` when the VPS does not answer), until when
    (`until`; none while it has no end or does not say), and whether nodes in other places keep it on
    (`nodes`; none from an older relay). `said`: its status file was there to read."""
    nothing = {"state": "unknown", "until": None, "nodes": None, "said": False}
    try:
        done = _on_vps(target, ["sh", "-c", LOOK], run=run)
    except RemoteError:
        return nothing
    first, _, rest = done.stdout.decode(errors="replace").partition("\n")
    if first.strip() != "active":
        return {**nothing, "state": "off" if first.strip() else "unknown"}
    try:
        said = json.loads(rest)
    except ValueError:
        said = None
    there = isinstance(said, dict)
    said = said if there else {}
    until, nodes = said.get("until"), said.get("nodes")
    return {"state": "on", "until": until if type(until) is int else None,
            "nodes": nodes if isinstance(nodes, bool) else None, "said": there}
