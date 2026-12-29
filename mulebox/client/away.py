"""Away mode from the dev machine (design.md, Away mode, two locks; M27.9): both locks with one
command, at home.

- The gateway's lock, the one that counts: `away_on` and `away_off` to the node's gateway over
  the owner's own ssh (remote_pair.ask), as `mulebox remote` does. On needs a code of the owner's
  authenticator app; off needs none.
- The relay's, over ssh to the VPS with no password (relay_switch.py). The relay on alone opens
  nothing.

Both are on for a time, or until turned off (`--always`: always connected, M36.2). A node that is always
connected stays so when `away on` names no length: the relay is started and nothing more; `--for` ends it
at that time.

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

from mulebox.client import relay_switch, remote_pair, remote_state
from mulebox.client.relay_switch import Run, relay_state
from mulebox.client.remote_pair import RemoteError, Say, error
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError

FILE = "away.json"
CONNECT_WAIT_S = 20
ALWAYS = "always-v1"  # what a gateway that can be always connected names (always.rs)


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


def turn_on(config: ClientConfig, target: str, seconds: int | None, code: str | None,
            read_code: Callable[[], str] | None, say: Say,
            run: Run | None = None, always: bool = False) -> dict[str, Any]:
    """Both locks on for `seconds` (the gateway's own default when None), or `always`."""
    opened = True
    if always or seconds is None:
        now = remote_pair.ask(config, {"command": "away_status"})
        if always and ALWAYS not in (now.get("features") or []):
            raise error(f"the gateway on {config.coordinator} is too old to be always connected",
                        "remote.gateway_old")
        if now.get("always"):
            always, opened = True, False
            say("the node is always connected already, so this only starts the relay "
                "(`--for 12h` would end it at that time)")
    until = None
    if opened:
        request: dict[str, Any] = {"command": "always_on"} if always else {
            "command": "away_on", **({"seconds": seconds} if seconds else {})}
        reply = remote_pair.with_code(config, request, "always connected" if always else "away mode",
                                      code, read_code, say)
        if not always:
            until = int(reply["until"])
        say("the gateway's lock is on " + ("until you turn it off" if always
                                           else f"until {_when(int(reply['until']))}"))
        if reply.get("was_always"):
            say("the node was always connected: that ends at the same time")
    try:
        relay_switch.start(target, until, run)
    except RemoteError:
        if opened:
            _shut_again(config, say)
        raise
    say(f"the relay on {target} is on, " + ("and stops by itself at the same time" if until else
                                            "and comes back when the VPS restarts"))
    return {"away": True, "always": always, "until": until, "relay": "on", "vps": target,
            "connected": connected(config)}


def _shut_again(config: ClientConfig, say: Say) -> None:
    try:
        remote_pair.ask(config, {"command": "away_off"})
        say("the gateway's lock is off again, as the relay did not start")
    except MuleboxError as exc:
        say(f"the gateway's lock could not be turned off again ({exc}): `mulebox away off`")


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
            relay_switch.stop(target, run)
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
            "itself at its time (never, when always connected), or with `mulebox away off` at home; nodes in other places, if you "
            "let them in, are cut off too, until `mulebox remote nodes on` at home")
    elif failed:
        raise failed[0]
    return {"away": False, "relay": relay, "gateway": gateway, "vps": target, "nodes": nodes}


def status(config: ClientConfig, target: str | None,
           run: Run | None = None) -> dict[str, Any]:
    reply = remote_pair.ask(config, {"command": "away_status"})
    service = reply.get("service") or {}
    return {"away": bool(reply.get("away")), "until": reply.get("until"),
            "always": bool(reply.get("always")), "set_by": reply.get("set_by"), "connected": bool(service.get("connected")),
            "relay": relay_state(target, run) if target else "not known", "vps": target,
            "limits": reply.get("limits"),
            "relay_until": service.get("relay_until"),
            "trust_ends_soon": reply.get("trust_ends_soon") or []}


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
