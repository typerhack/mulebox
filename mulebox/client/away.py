"""Away mode from the dev machine (design.md, Away mode, two locks; M27.9): both locks with one
command, at home.

- The gateway's lock, the one that counts: `away_on` and `away_off` to the node's gateway over
  the owner's own ssh (remote_pair.ask), as `mulebox remote` does. On needs a code of the owner's
  authenticator app; off needs none.
- The relay's: over ssh to the VPS, with the sudo rule `mulebox relay install` wrote for the
  owner (relay/sudo_rule.py), so no password: first the time the relay stops by itself
  (`mulebox-relay ... until`, the gateway's own end), then `systemctl start`. Off is
  `systemctl stop`. The relay on alone opens nothing. A relay installed in Docker takes the
  time through its image (relay/docker.py, `until_argv`), tried when the program's line is
  refused, so the dev machine need not know how the VPS runs it.

On turns the gateway on first, so a wrong code changes nothing on the VPS; a relay that will not
start turns the gateway off again. Off turns off both, whatever one of them answers, but leaves the
relay running while the owner lets in nodes in other places (far_switch.py). The VPS's
ssh name is given once (`--vps`) and kept in `~/.mulebox/remote/away.json`.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from mulebox.client import remote_pair, remote_state
from mulebox.client.remote_pair import RemoteError, Say, error
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError
from mulebox.relay import docker

FILE = "away.json"
SERVICE = "mulebox-relay.service"
RELAY_USER = "mulebox-relay"
RELAY_BIN = "/usr/local/bin/mulebox-relay"
RELAY_STATE = "/var/lib/mulebox-relay"
SSH_TIMEOUT_S = 30
CONNECT_WAIT_S = 20
Run = Callable[..., ssh.RemoteResult]
RULE_FIX = ("on the VPS, the owner runs `sudo \"$(command -v mulebox)\" relay install` again "
            "(mulebox 1.79.0 or later), which adds the rule that lets `mulebox away` switch the "
            "relay with no password")


def vps(given: str | None) -> str | None:
    """The VPS's ssh name: `given`, kept for next time, else the one kept."""
    path = remote_state.folder() / FILE
    if given:
        try:
            ssh.check_target(given)
        except ssh.SSHError as exc:
            raise error(str(exc), "usage.invalid") from None
        remote_state.write(path, json.dumps({"vps": given}) + "\n")
        return given
    try:
        found = json.loads(path.read_text(encoding="utf-8")).get("vps")
    except (FileNotFoundError, ValueError, AttributeError):
        return None
    return found if isinstance(found, str) and found else None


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


def relay_on(target: str, until: int, run: Run | None = None) -> None:
    tell(target, str(until), run)
    service(target, "start", run)


def relay_off(target: str, run: Run | None = None) -> None:
    service(target, "stop", run)


def service(target: str, act: str, run: Run | None = None) -> None:
    """One of the sudo rule's acts (relay/sudo_rule.py, ACTS) on the relay's service."""
    _sudo(target, ["systemctl", act, SERVICE], run=run)


def tell(target: str, what: str, run: Run | None = None) -> None:
    """The relay's end time, or `nodes on|off`, on its command's stdin."""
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


def turn_on(config: ClientConfig, target: str, seconds: int | None, code: str | None,
            read_code: Callable[[], str] | None, say: Say,
            run: Run | None = None) -> dict[str, Any]:
    request: dict[str, Any] = {"command": "away_on", **({"seconds": seconds} if seconds else {})}
    reply = remote_pair.with_code(config, request, "away mode", code, read_code, say)
    until = int(reply["until"])
    say(f"the gateway's lock is on until {_when(until)}")
    try:
        relay_on(target, until, run)
    except RemoteError:
        try:
            remote_pair.ask(config, {"command": "away_off"})
            say("the gateway's lock is off again, as the relay did not start")
        except MuleboxError as exc:
            say(f"the gateway's lock could not be turned off again ({exc}): `mulebox away off`")
        raise
    say(f"the relay on {target} is on, and stops by itself at the same time")
    return {"away": True, "until": until, "relay": "on", "vps": target,
            "connected": connected(config)}


def turn_off(config: ClientConfig, target: str | None, say: Say,
             run: Run | None = None) -> dict[str, Any]:
    """Both locks off; each is tried even when the other fails, an ssh that does not reach the
    node included. From away the node's ssh is out of reach: with the relay off, nothing reaches
    the node from outside, so that is a success, with a word on the gateway's lock (the user's
    choice, 2026-12-08)."""
    failed: list[MuleboxError] = []
    gateway = "off"
    try:
        remote_pair.ask(config, {"command": "away_off"})
        say("the gateway's lock is off: it holds no connection to the relay")
    except (ssh.SSHUnavailable, ssh.RemoteTimeout) as exc:
        gateway = "not reached"
        failed.append(exc)
    except MuleboxError as exc:
        gateway = "not switched"
        failed.append(exc)
    relay = "not known"
    nodes = gateway == "off" and far_nodes_on(config)
    if nodes:
        relay = relay_state(target, run) if target else relay
        say("the relay keeps running for your nodes in other places; it lets in no dev machine "
            "now (`mulebox remote nodes off` ends that too)")
    elif target:
        try:
            relay_off(target, run)
            relay = "off"
            say(f"the relay on {target} is off")
        except MuleboxError as exc:
            failed.append(exc)
    else:
        say("the VPS is not known here (`--vps <ssh name>` once), so only the gateway was "
            "switched; it alone keeps the node shut")
    away_from_home = (relay == "off" and len(failed) == 1
                      and isinstance(failed[0], (ssh.SSHUnavailable, ssh.RemoteTimeout)))
    if away_from_home:
        say("the node's own lock was not reached (away from home, its ssh is out of reach); "
            "with the relay off nothing reaches the node from outside, and the lock ends by "
            "itself at its time, or with `mulebox away off` at home; nodes in other places, if you "
            "let them in, are cut off too, until `mulebox remote nodes on` at home")
    elif failed:
        raise failed[0]
    return {"away": False, "relay": relay, "gateway": gateway, "vps": target, "nodes": nodes}


def status(config: ClientConfig, target: str | None,
           run: Run | None = None) -> dict[str, Any]:
    reply = remote_pair.ask(config, {"command": "away_status"})
    service = reply.get("service") or {}
    return {"away": bool(reply.get("away")), "until": reply.get("until"),
            "set_by": reply.get("set_by"), "connected": bool(service.get("connected")),
            "relay": relay_state(target, run) if target else "not known", "vps": target,
            "limits": reply.get("limits")}


def far_nodes_on(config: ClientConfig) -> bool:
    """Whether the gateway lets in nodes in other places; False from one that cannot say."""
    try:
        return bool(remote_pair.ask(config, {"command": "nodes_status"}).get("nodes"))
    except MuleboxError:
        return False


def connected(config: ClientConfig, wait_s: float = CONNECT_WAIT_S) -> bool:
    """Whether the gateway reached the relay within `wait_s`."""
    ends = time.monotonic() + wait_s
    while True:
        service = remote_pair.ask(config, {"command": "away_status"}).get("service") or {}
        if service.get("connected") or time.monotonic() >= ends:
            return bool(service.get("connected"))
        time.sleep(2)


def _when(at: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
