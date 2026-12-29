"""The switch for the owner's nodes in other places, from the dev machine (design.md, Nodes in other
places; M27.11): the gateway's lock and the relay on the VPS with one command, at home.

It is apart from away mode, which lets in dev machines alone, and stays on until switched off, so
the relay then runs all the time: a mark in its state folder keeps away mode's end from stopping
it (crates/mulebox-relay/src/until.rs), and its service starts when the VPS does. The gateway goes
first, so a wrong code changes nothing on the VPS. Off leaves the relay running while away mode
is on; `away.turn_off` leaves it running while this is on. The switch is one for all relays (M36.4): it holds
each that nodes in other places use, on every VPS this machine knows.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.client import away, relay_switch, relays, remote_pair
from mulebox.client.relay_switch import Run
from mulebox.client.remote_pair import RemoteError, Say
from mulebox.common.config import ClientConfig
from mulebox.common.errors import MuleboxError

RELAY_FIX = ("on the VPS, the owner upgrades mulebox to 1.164.0 or later and runs `sudo "
             "\"$(command -v mulebox)\" relay install` again: it brings a relay that knows nodes in "
             "other places, and the rule that lets this command switch it with no password")


def _targets(config: ClientConfig, target: str | None, say: Say) -> list[str]:
    """The VPS of each relay that nodes in other places come through; `target` alone, asking nothing, where this
    machine knows no other."""
    known = relays.known()
    if not set(known.values()) - {target}:
        return [target] if target else []
    used = relays.using(relays.rows(remote_pair.ask(config, {"command": "away_status"})), "node")
    found = []
    for row in used:
        where = known.get(str(row["id"] or relays.FIRST))
        if where:
            found.append(where)
        else:
            say(f"the VPS of the relay {row['name']} is not known here: `mulebox away status --relay "
                f"{row['name']} --vps <ssh name>` once")
    return found


def turn_on(config: ClientConfig, target: str | None, code: str | None,
            read_code: Callable[[], str] | None, say: Say, run: Run | None = None) -> dict[str, Any]:
    was_on, targets = away.far_nodes_on(config), _targets(config, target, say)
    if not targets:
        raise remote_pair.error("the VPS of the relay your nodes use is not known here", "remote.vps_unknown")
    remote_pair.with_code(config, {"command": "nodes_on"}, "letting in nodes in other places", code,
                          read_code, say)
    say("the gateway lets in your nodes in other places until you switch it off")
    for n, one in enumerate(targets):
        try:
            relay_switch.tell(one, "nodes on", run)
            relay_switch.service(one, "enable", run)
            relay_switch.service(one, "start", run)
        except RemoteError as exc:
            if not was_on:  # a second `on` that fails leaves a working switch as it was
                _undo(config, targets[:n + 1], say, run)
            exc.fix = RELAY_FIX
            raise
        say(f"the relay on {one} is on, and comes back when the VPS restarts")
    return {"nodes": True, "relay": "on", "vps": targets[0], "connected": away.connected(config)}


def _undo(config: ClientConfig, targets: list[str], say: Say, run: Run | None) -> None:
    for target in targets:
        for what in (lambda: relay_switch.tell(target, "nodes off", run),
                     lambda: relay_switch.service(target, "disable", run)):
            try:
                what()
            except RemoteError:
                pass  # the relay alone opens nothing; the gateway's lock below is what counts
    try:
        remote_pair.ask(config, {"command": "nodes_off"})
        say("the gateway's switch is off again, as the relay could not be set")
    except MuleboxError as exc:
        say(f"the gateway's switch could not be turned off again ({exc}): `mulebox remote nodes "
            "off`")


def turn_off(config: ClientConfig, target: str | None, say: Say,
             run: Run | None = None) -> dict[str, Any]:
    """The gateway first: its lock alone keeps every node out, whatever a VPS answers. Every relay whose VPS is
    known here loses its mark for nodes, those that no node uses any more too."""
    remote_pair.ask(config, {"command": "nodes_off"})
    say("the gateway lets in no node in another place")
    known = relays.known()
    if target is None and not known:
        say("the VPS is not known here (`--vps <ssh name>` once), so its relay was not switched; "
            "the gateway alone keeps them out")
        return {"nodes": False, "relay": "not known", "vps": None}
    now = remote_pair.ask(config, {"command": "away_status"})
    rows, states, failed = relays.rows(now), [], None
    for one, where in ([(relays.FIRST, target)] if target else []) + [k for k in known.items() if k[1] != target]:
        row = next((r for r in rows if r["id"] in (None, one)), {})
        try:
            states.append((where, _off_there(row, where, say, run)))
        except RemoteError as exc:
            failed = failed or exc
    if failed:
        raise failed
    return {"nodes": False, "relay": states[0][1], "vps": states[0][0]}


def _off_there(row: dict[str, Any], target: str, say: Say, run: Run | None) -> str:
    is_away, always = bool(row.get("away")), bool(row.get("always"))
    if not always:  # always connected needs the relay back after a restart as well
        relay_switch.service(target, "disable", run)
    relay_switch.tell(target, "nodes off", run)
    if is_away:
        say(f"the relay on {target} stays on "
            + ("until you turn remote access off" if always else "until away mode ends"))
        return "on"
    relay_switch.service(target, "stop", run)
    say(f"the relay on {target} is off")
    return "off"


def status(config: ClientConfig, target: str | None, run: Run | None = None) -> dict[str, Any]:
    found = remote_pair.ask(config, {"command": "nodes_status"})
    service = remote_pair.ask(config, {"command": "away_status"}).get("service") or {}
    return {"nodes": bool(found.get("nodes")), "since": found.get("since"),
            "set_by": found.get("set_by"), "connected": bool(service.get("connected")),
            "relay": relay_switch.relay_state(target, run) if target else "not known", "vps": target}
