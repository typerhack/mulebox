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

With several relays (M36.4; relays.py) each has both locks of its own: `relay` names one, on without a
name is this machine's own, and off without one is all of them.
"""

from __future__ import annotations

import contextlib
import shlex
import time
from collections.abc import Callable
from typing import Any

from mulebox.client import relay_switch, relays, remote_pair
from mulebox.client.relay_switch import Run, relay_state
from mulebox.client.remote_pair import RemoteError, Say, error
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError

CONNECT_WAIT_S = 20
ALWAYS = "always-v1"  # what a gateway that can be always connected names (always.rs)


vps = relays.vps


def turn_on(config: ClientConfig, target: str, seconds: int | None, code: str | None,
            read_code: Callable[[], str] | None, say: Say,
            run: Run | None = None, always: bool = False, relay: str | None = None,
            shown: str | None = None) -> dict[str, Any]:
    """Both locks on for `seconds` (the gateway's own default when None), or `always`; of `relay`, or of the
    first there is. With several, the relay's address is said beside its name before the code is asked, and goes with
    it, as a name is changed with no code: `shown` is the one a page showed already."""
    opened = True
    of = {"relay": relay} if relay else {}
    which: dict[str, str] = {}
    if always or seconds is None or relay or len(relays.names()) > 1:
        now = remote_pair.ask(config, {"command": "away_status"})
        if always and ALWAYS not in (now.get("features") or []):
            raise error(f"the gateway on {config.coordinator} is too old to be always connected",
                        "remote.gateway_old")
        which = _which(now, relay, shown, say)
        if (always or seconds is None) and _of(now, relay).get("always"):
            always, opened = True, False
            say("the node is always connected already, so this only starts the relay "
                "(`--for 12h` would end it at that time)")
    until = None
    if opened:
        request: dict[str, Any] = {"command": "always_on", **of, **which} if always else {
            "command": "away_on", **of, **which, **({"seconds": seconds} if seconds else {})}
        reply = remote_pair.with_code(config, request, "always connected" if always else "away mode",
                                      code, read_code, say)
        if reply.get("relay_id"):  # the one it opened, so a start that fails shuts that one alone
            of = {"relay": str(reply["relay_id"])}
        if not always:
            until = int(reply["until"])
        say("the gateway's lock is on " + ("until you turn it off" if always
                                           else f"until {_when(int(reply['until']))}"))
        if relay is None and reply.get("relay_id") not in (None, relays.FIRST):
            vps(target, str(reply["relay_id"]))  # the first relay is gone: the VPS is this one's
        if reply.get("was_always"):
            say("the node was always connected: that ends at the same time")
    try:
        held = relay_switch.start(target, until, run)
    except RemoteError:
        if opened:
            _shut_again(config, say, of)
        raise
    say(f"the relay on {target} is on, " + (
        "and comes back when the VPS restarts" if not until else
        "and runs on after that, as nodes in other places keep it on" if held else
        "but did not say whether it stops at the same time (`mulebox away status`)" if held is None else
        "and stops by itself at the same time"))
    return {"away": True, "always": always, "until": until, "relay": "on", "vps": target,
            "connected": connected(config, relay=relay)}


def _which(status: dict[str, Any], relay: str | None, shown: str | None, say: Say) -> dict[str, str]:
    """The relay a code is about to open, said, and what the gateway holds it to; nothing with one relay."""
    found = relays.rows(status)
    if len(found) < 2:
        return {}
    row = next((r for r in found if r["id"] == relay), None) if relay else found[0]
    if row is None:
        return {}
    say(f"the relay is {relays.called(row)}")
    url = shown or row.get("url")
    return {"relay": str(row["id"]), **({"url": str(url)} if url else {})}


def _of(status: dict[str, Any], relay: str | None) -> dict[str, Any]:
    """What an `away_status` says of `relay`; of the first there is, its top level."""
    if relay is None:
        return status
    return next((r for r in relays.rows(status) if r["id"] == relay), {})


def _shut_again(config: ClientConfig, say: Say, of: dict[str, str]) -> None:
    try:
        remote_pair.ask(config, {"command": "away_off", **of})
        say("the gateway's lock is off again, as the relay did not start")
    except MuleboxError as exc:
        say(f"the gateway's lock could not be turned off again ({exc}): `mulebox away off`")


def turn_off(config: ClientConfig, target: str | None, say: Say,
             run: Run | None = None, relay: str | None = None) -> dict[str, Any]:
    """Both locks off, of `relay` or of every relay there is; each is tried even when another fails, an ssh
    that does not reach the node included. From away the node's ssh is out of reach: with every relay known here
    off, nothing reaches the node through them, so that is a success, with a word on the gateway's lock (the
    user's choice, 2026-12-08). One that could not be stopped then is an error that names it (`_left_open`)."""
    failed: list[MuleboxError] = []
    gateway = "off"
    try:
        said = remote_pair.ask(config, {"command": "away_off", **({"relay": relay} if relay else {})})
        say("the gateway's lock is off: it holds no connection to the relay")
        with contextlib.suppress(OSError):  # a full disk here never keeps a relay from being stopped
            relays.heard(relays.rows(said))
    except (ssh.SSHUnavailable, ssh.RemoteTimeout) as exc:
        gateway = "not reached"
        failed.append(exc)
    except MuleboxError as exc:
        gateway = "not switched"
        failed.append(exc)
    nodes = gateway == "off" and far_nodes_on(config)
    asked = relay or relays.FIRST
    there = [asked] if relay else relays.every()
    if target and asked not in there:
        there = [asked, *there]
    known, called = {**relays.known(), asked: target}, relays.names()
    keep = _held_by_nodes(config) if nodes and (len(there) > 1 or relay) else set()
    switched, left = [], []
    for one in there:
        where, name = known.get(one), called.get(one)
        state, why = _stop(name if len(there) > 1 else None, where, say, run, nodes and one in (keep or {one}),
                           gateway == "off", failed)
        switched.append({"id": one, "name": name, "vps": where, "relay": state})
        if state != "off":
            left.append((switched[-1], why))
    if gateway != "off" and left:
        raise _left_open(failed[0], left, relay is not None or len(there) > 1) from failed[0]
    if gateway == "not reached" and len(failed) == 1:
        through = (f"through the relay {called.get(relay) or relay}; any other relay is as it was" if relay else
                   "through any relay this machine knows" if len(there) > 1 else "through the relay")
        say("the node's own lock was not reached (away from home, its ssh is out of reach); "
            f"nothing reaches the node from outside {through}. The lock ends by "
            "itself at its time (never, when always connected), or with `mulebox away off` at home; nodes in other places, if you "
            "let them in, are cut off too, until `mulebox remote nodes on` at home")
    elif failed:
        raise failed[0]
    return {"away": False, "relay": switched[0]["relay"], "gateway": gateway, "vps": switched[0]["vps"],
            "nodes": nodes, **({"relays": switched} if len(switched) > 1 or relay else {})}


def _left_open(gateway: MuleboxError, left: list[tuple[dict[str, Any], str]], several: bool) -> RemoteError:
    """The node's lock was not shut and neither were these relays: each named, with what shuts it."""
    def name(row: dict[str, Any]) -> str:
        return str(row["name"] or row["id"])

    failed = error(f"the node's lock was not shut ({gateway}), so machines you paired may still come in through "
                   + "; ".join(f"the relay {name(row)}: {why}" if several else f"the relay: {why}"
                               for row, why in left), "remote.relay_switch")
    commands = ["`mulebox away off" + (f" --relay {shlex.quote(name(row))}" if several and row["name"] else "")
                + ("`" if row["vps"] else " --vps <its ssh name>`") for row, _ in left]
    failed.fix = (f"stop {'each' if len(left) > 1 else 'it'}: {', '.join(commands)}, or your user runs `sudo mulebox "
                  "relay off` on its VPS; at home `mulebox away off` shuts the node's lock for all of them")
    return failed


def _held_by_nodes(config: ClientConfig) -> set[str]:
    """The relays that stay up as nodes in other places come through them; empty when it is not known."""
    try:
        found = relays.rows(remote_pair.ask(config, {"command": "away_status"}))
    except MuleboxError:
        return set()
    return {str(r["id"]) for r in relays.using(found, "node")}


def _stop(name: str | None, target: str | None, say: Say, run: Run | None, nodes: bool, shut: bool,
          failed: list[MuleboxError]) -> tuple[str, str]:
    """One relay on its VPS, once the gateway was asked (`shut`: its lock is off): `on`, `off`, `unknown` or
    `not known`, and why it is not off."""
    called = f"the relay {name}" if name else "the relay"
    if nodes:
        said = relay_state(target, run) if target else "not known"
        say(f"{called} keeps running for your nodes in other places; it lets in no dev machine "
            "now (`mulebox remote nodes off` ends that too)")
        return said, "nodes in other places use it"
    if not target:
        if shut:
            say(f"the VPS of {called} is not known here (`--vps <ssh name>` once), so only the gateway was "
                "switched; it alone keeps the node shut")
        return "not known", "its VPS is not known here"
    try:
        relay_switch.stop(target, run)
    except MuleboxError as exc:
        failed.append(exc)
        return "not known", str(exc)
    say(f"the relay on {target} is off")
    return "off", ""


def status(config: ClientConfig, target: str | None,
           run: Run | None = None) -> dict[str, Any]:
    reply = remote_pair.ask(config, {"command": "away_status"})
    service = reply.get("service") or {}
    found = relays.rows(reply)
    relays.heard(found)
    target = target or vps(None, found[0]["id"] if found else None)
    said = {"away": bool(reply.get("away")), "until": reply.get("until"),
            "always": bool(reply.get("always")), "set_by": reply.get("set_by"), "connected": bool(service.get("connected")),
            "relay": relay_state(target, run) if target else "not known", "vps": target,
            "limits": reply.get("limits"),
            "relay_until": service.get("relay_until"),
            "trust_ends_soon": reply.get("trust_ends_soon") or []}
    if len(found) > 1:
        said["relays"] = [_row(row, run) for row in found]
    return said


def _row(row: dict[str, Any], run: Run | None) -> dict[str, Any]:
    service, target = row.get("service") or {}, vps(None, str(row["id"]))
    return {"id": row["id"], "name": row.get("name"), "host": row.get("host"), "away": bool(row.get("away")),
            "always": bool(row.get("always")), "until": row.get("until"), "connected": bool(service.get("connected")),
            "relay": relay_state(target, run) if target else "not known", "vps": target,
            "relay_until": service.get("relay_until"),
            "users": [u.get("name") for u in row.get("users") or []]}


def far_nodes_on(config: ClientConfig) -> bool:
    """Whether the gateway lets in nodes in other places; False from one that cannot say."""
    try:
        return bool(remote_pair.ask(config, {"command": "nodes_status"}).get("nodes"))
    except MuleboxError:
        return False


def connected(config: ClientConfig, wait_s: float | None = None, relay: str | None = None) -> bool:
    """Whether the gateway reached the relay within `wait_s`."""
    ends = time.monotonic() + (CONNECT_WAIT_S if wait_s is None else wait_s)
    while True:
        said = _of(remote_pair.ask(config, {"command": "away_status"}), relay)
        there = bool((said.get("service") or {}).get("connected"))
        if there or time.monotonic() >= ends:
            return there
        time.sleep(2)


def _when(at: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
