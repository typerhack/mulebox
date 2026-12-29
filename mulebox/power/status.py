"""`mulebox status` with no job: this machine's mulebox, on or off, since when and by whom, and what of
it runs here with its memory; for a dev machine also its node. Nothing here waits long for something
that does not answer: a node out of reach is an answer, not an error, and the exit code is 0.

`--json` (keys are added, never changed):

    machine      name, version, roles (dev, coordinator, worker), state (on, off, turning-off,
                 turning-on), since, by, why; since, by and why null while it is on
    services     each service of this node and its state (running, stopped, missing, unknown); {} on a dev
                 machine
    runners      each GitHub runner with a service of its own, and its state; as above
    icon         where the desktop's icon stands (common/icon_state.py), or null
    processes    pid, what, memory in bytes, system (root's, which `mulebox off` leaves); null when
                 they could not be listed
    memory       the sum, without the system ones; null as above
    queue        null when it could not be read; reached (home, relay, here), node, version, running,
                 waiting, nodes (name, online, paused, busy, slots) and off, the coordinator's own
                 machine's mark, or null
    unreachable  why the queue could not be read, or null
    remote       null when remote access is not set up here; away, until, relay (on, off, unknown)
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from mulebox.common import icon_state, off_mark, ssh, units
from mulebox.common.config import client_config_path, load_client_config
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.power import machine, notes, processes, queue_link
from mulebox.version import get_version

CONNECT_S, CALL_S, WAIT_S = 5, 8.0, 14.0  # to connect, for an answer, and for all of `status` at most
ON = "on"
LOG = get_logger("power.status")


def _beside(work: Callable[[], Any]) -> Callable[[float], Any]:
    """Runs `work` on a thread of its own; its result, or None when it failed or the time is over."""
    box: list[Any] = []

    def run() -> None:
        try:
            box.append(work())
        except (MuleboxError, OSError) as exc:
            LOG.info("a part of the status could not be read: %s", exc)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def result(until: float) -> Any:
        thread.join(max(0.0, until - time.monotonic()))
        return box[0] if box else None
    return result


# --- the parts ------------------------------------------------------------------------------------

def _machine(m: machine.Machine, dev: bool) -> dict[str, Any]:
    from mulebox.client import dev_machine

    mark = off_mark.read()
    return {"name": m.node.name if m.node else dev_machine.name(), "version": get_version(),
            "roles": [*(["dev"] if dev else []), *(m.node.roles if m.node else [])],
            "state": ON if mark is None else mark.get("state", off_mark.OFF),
            **{key: (mark or {}).get(key) for key in ("since", "by", "why")}}


def _from_rows(rows: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    active = [r for r in rows if r.get("state") in queue_link.status.ACTIVE and r.get("kind") != "hold"]
    return {"running": len(active), "waiting": queue_link.waiting(rows), **more}


def asked(config: Any, connect: Callable[[Any], Any] | None = None) -> dict[str, Any]:
    """The node's queue, over whichever way answers: `{"queue"}` or `{"unreachable"}`."""
    from mulebox.client import dev_machine
    from mulebox.client.remote import Remote, request
    from mulebox.common.protocol import MessageType

    try:
        remote = (connect or Remote)(replace(config, connect_timeout_s=min(config.connect_timeout_s,
                                                                           CONNECT_S)))
        remote.call_timeout_s = CALL_S
        body = remote.call(request(MessageType.QUEUE, limit=0, bar=True, away=True,
                                   client=dev_machine.said()["client"])).body
    except (MuleboxError, OSError) as exc:
        return {"unreachable": str(exc)}
    bar = body.get("bar") if isinstance(body.get("bar"), dict) else {}
    nodes = [{"name": w.get("worker"), "online": w.get("online") is True,
              "paused": w.get("draining") is True, "busy": w.get("busy"), "slots": w.get("slots")}
             for w in bar.get("workers") or [] if isinstance(w, dict)]
    rows = [r for r in body.get("jobs") or [] if isinstance(r, dict)]
    return {"queue": _from_rows(rows, reached="relay" if remote.route.relay else "home",
                                node=config.coordinator, version=bar.get("version"), nodes=nodes,
                                off=body.get("off")),
            **{key: bar[key] for key in ("away_until", "away_open") if key in bar}}


def _relay(vps: str) -> str:
    from mulebox.client import away

    def run(target: str, argv: list[str], **options: Any) -> ssh.RemoteResult:
        return ssh.run_remote(target, argv, **{**options, "timeout_s": CALL_S,
                                               "connect_timeout_s": CONNECT_S})
    return away.relay_state(vps, run)


def _dev_part(until: float) -> dict[str, Any]:
    """The node and remote access, both asked at once."""
    from mulebox.client import relays, remote_state

    try:
        config = load_client_config()
    except MuleboxError as exc:
        return {"queue": None, "unreachable": str(exc), "remote": None}
    vps = None
    paired = remote_state.read() is not None
    if paired:
        vps = relays.vps(None, relays.mine())
    node, relay = _beside(lambda: asked(config)), _beside(lambda: _relay(vps)) if vps else None
    found = node(until) or {"unreachable": f"{config.coordinator} gave no answer in {WAIT_S:.0f} s"}
    remote = None
    if paired:
        ends = found.get("away_until")
        opened = found.get("away_open", ends is not None)  # an older node gives the end alone
        remote = {"away": None if "away_until" not in found else opened is True, "until": ends,
                  "relay": (relay(until) if relay else None) or "unknown"}
    return {"queue": found.get("queue"), "unreachable": found.get("unreachable"), "remote": remote}


def _node_part(m: machine.Machine, until: float) -> dict[str, Any]:
    from mulebox.coordinator import gateway_admin

    asks_away = m.coordinates and gateway_admin.installed()
    queue, away = _beside(m.queue.queue), _beside(lambda: [notes.away()]) if asks_away else None
    rows, off = queue(until) or (None, None)
    remote = None
    if away:
        found = away(until)
        remote = {"away": None if found is None else found[0] is not None,
                  "until": ((found or [None])[0] or {}).get("until"), "relay": "unknown"}
    return {"queue": None if rows is None else _from_rows(
                rows, reached="here" if m.coordinates else "home",
                node=m.node.name if m.coordinates else m.node.coordinator, version=None, nodes=[],
                off=off),
            "unreachable": None if rows is not None else "this node's coordinator could not be asked "
            "for the queue", "remote": remote}


def _states(names: list[str], state: Callable[[str], str]) -> Callable[[float], dict[str, str]]:
    """Each one's state, asked side by side; `unknown` for one that gave none in time."""
    asked_for = {name: _beside(lambda n=name: state(n)) for name in names}
    return lambda until: {name: said(until) or "unknown" for name, said in asked_for.items()}


def facts() -> dict[str, Any]:
    """All parts asked at once, under one deadline."""
    until = time.monotonic() + WAIT_S
    m, dev = machine.here(), client_config_path().exists()
    listing = _beside(lambda: processes.listing(m.services.paths.runners if m.services else None,
                                                 strict=True))
    services = runners = _states([], str)
    if m.services:
        from mulebox.services.base import wanted

        services = _states(wanted(m.node.roles), m.services.manager.state)
        runners = _states([f.name for f in m.services.runners()], m.services.manager.runner_state)
    rest = _node_part(m, until) if m.node else _dev_part(until)
    listed = listing(until)
    return {"machine": _machine(m, dev), "services": services(until), "runners": runners(until),
            "icon": icon_state.read(),
            "processes": None if listed is None else [p.as_json() for p in listed],
            "memory": None if listed is None else sum(p.memory for p in listed if not p.system), **rest}


# --- in words -------------------------------------------------------------------------------------

_ROLES = {"dev": "dev machine", "coordinator": "node with the queue", "worker": "node"}
_ICON = {icon_state.ON: "in the desktop's bar", icon_state.UNTIL_LOGIN: "hidden until the next login",
         icon_state.FOR_GOOD: "off"}


def _kind(roles: list[str]) -> str:
    return ", ".join(_ROLES[r] for r in roles if r in _ROLES
                     and not (r == "worker" and "coordinator" in roles)) or "not set up"


def _processes(listed: list[dict[str, Any]] | None, memory: int | None) -> list[str]:
    if listed is None:
        return ["running here: not known, as the processes could not be listed in time"]
    mine: dict[str, list[int]] = {}
    for p in listed:
        mine.setdefault(p["what"] + (" (root's)" if p["system"] else ""), []).append(p["memory"])
    if not mine:
        return ["running here: nothing"]
    lines = [f"  {what + (f' x{len(sizes)}' if len(sizes) > 1 else ''):<34} {units.size(sum(sizes)):>9}"
             for what, sizes in sorted(mine.items(), key=lambda kv: -sum(kv[1]))]
    root = all(p["system"] for p in listed)
    return ["running here: only root's services" if root else
            f"running here, about {units.size(memory)} of memory:", *lines]


def _queue(found: dict[str, Any] | None, why: str | None) -> list[str]:
    if found is None:
        return [f"the queue: not reached: {why}"]
    off = found.get("off")
    counts = f"{found['running']} running, {found['waiting']} waiting"
    if found["reached"] == "here":
        return [f"the queue, on this machine: {counts}"]
    state = f"mulebox is {off_mark.describe(off)}" if off else (
        "on" + (", reached through the relay" if found["reached"] == "relay" else ""))
    out = [f"node {found['node']}: {state}; {counts}"]
    for node in found["nodes"]:
        if len(found["nodes"]) > 1 or node["paused"] or not node["online"]:
            busy = f", {node['busy']} of {node['slots']} slots busy" if node["busy"] is not None else ""
            out.append(f"  {node['name']}: {'online' if node['online'] else 'offline'}"
                       + (", takes no new job" if node["paused"] else "") + (busy if node["online"] else ""))
    return out


def lines(said: dict[str, Any]) -> list[str]:
    here = said["machine"]
    state = "on" if here["state"] == ON else off_mark.describe(here)
    out = [f"mulebox {here['version']} on {here['name']} ({_kind(here['roles'])}): {state}"]
    if here["state"] != ON:
        out.append("turn it on: mulebox on")
    if said["services"]:
        out.append("services: " + ", ".join(f"{n} {s}" for n, s in said["services"].items()))
    if said["runners"]:
        out.append("GitHub runners: " + ", ".join(f"{n} {s}" for n, s in said["runners"].items()))
    if (icon := said["icon"]) and icon["state"] in _ICON:
        out.append(f"bar icon: {_ICON[icon['state']]}")
    out += _processes(said["processes"], said["memory"])
    out += _queue(said["queue"], said["unreachable"])
    if remote := said["remote"]:
        away = {None: "not known", False: "off"}.get(remote["away"]) or \
            f"on {notes.until(remote['until'])}"
        out.append(f"away mode: {away}" + (f"; relay: {remote['relay']}"
                                           if remote["relay"] != "unknown" else ""))
    return [*out, "one job: mulebox status <job-id>; all of them: mulebox queue"]


def run(args: argparse.Namespace) -> int:
    said = facts()
    print(json.dumps(said, indent=2, sort_keys=True) if args.json else "\n".join(lines(said)))
    return 0
