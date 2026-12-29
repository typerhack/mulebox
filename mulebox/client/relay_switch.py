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

import contextlib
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
MARK_WAIT_S = 3  # the relay writes its status as it starts
LOOK = f"systemctl is-active {SERVICE}; cat {paths.STATUS} 2>/dev/null"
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


def tell(target: str, what: str, run: Run | None = None) -> None:
    """The relay's end time, `no end` or `nodes on|off`, on its command's stdin."""
    told = f"{what}\n".encode()
    try:
        _sudo(target, ["-u", RELAY_USER, RELAY_BIN, "--state", RELAY_STATE, "until"], told, run)
    except RemoteError as first:
        try:  # sudo finds the full path of docker itself, as the rule names it
            _sudo(target, docker.until_argv("docker"), told, run)
        except RemoteError:
            raise first from None


def relay_state(target: str, run: Run | None = None) -> str:
    """`on`, `off`, or `unknown` when the VPS does not answer."""
    try:
        done = _on_vps(target, ["systemctl", "is-active", SERVICE], run=run)
    except RemoteError:
        return "unknown"
    return "on" if done.stdout.decode(errors="replace").strip() == "active" else "off"


def start(target: str, until: int | None, run: Run | None = None) -> None:
    """Starts the relay until `until`, or until it is stopped when None."""
    try:
        tell(target, "no end" if until is None else str(until), run)
    except RemoteError as exc:
        if until is None and exc.fix != RULE_FIX:
            exc.fix = OLD_RELAY_FIX
        raise
    service(target, "start", run)
    back = True if until is None else _for_nodes(target, run)
    if back:
        service(target, "enable", run)
    elif back is False:  # an older relay does not say: left as it was, and its end stands
        _not_back(target, run)


def stop(target: str, run: Run | None = None) -> None:
    """Stops it, and keeps it stopped over a restart of the VPS. A mark for nodes in other places stays, so
    the next start brings them back too."""
    service(target, "stop", run)
    _not_back(target, run)


def _not_back(target: str, run: Run | None) -> None:
    """Not started when the VPS restarts. A sudo rule from before nodes in other places does not allow it, and
    then nothing here ever enabled it either."""
    with contextlib.suppress(RemoteError):
        service(target, "disable", run)


def _for_nodes(target: str, run: Run | None) -> bool | None:
    ends = time.monotonic() + MARK_WAIT_S
    while True:
        found = look(target, run)
        if found["state"] != "on" or found["said"] or time.monotonic() >= ends:
            return found["nodes"]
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
