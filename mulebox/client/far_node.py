"""`mulebox remote add-node <ssh name>`: a node of the owner's in another place, set up from a dev
machine that reaches both it and the coordinator's node over ssh (design.md, Nodes in other places;
M27.11, step 3). Each step is said as it runs:

1. What the node is now: a new machine, a far node added before, or a node at home (refused).
2. mulebox-link goes to `~/.mulebox/bin` there and makes a key; its private half stays there.
3. The gateway signs the public half after one 2FA code, for the projects the owner picked. The
   fingerprint the gateway saw must be the key's own, and its last reply must say `node`, as an
   older gateway would have signed a dev machine: that one is revoked at once.
4. The certificate and the relay's address go to `~/.mulebox/far/` there (worker/relay_link.py).
5. mulebox is installed with `relay = true`, and the coordinator lists the node online, once nodes
   in other places are let in (`mulebox remote nodes on`).

Run again it upgrades the node, with no code while its pairing is good: a run that stopped half
way goes on where it was.
"""

from __future__ import annotations

import io
import json
import subprocess
import tarfile
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mulebox.client import far_relays, remote_pair, setup, setup_rust, setup_worker
from mulebox.client.remote_pair import RemoteError, Say
from mulebox.client.remote import request
from mulebox.common.config import ClientConfig
from mulebox.common.device_config import NAME
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType
from mulebox.version import get_version

PROGRAMS = ("mulebox-link", "mulebox-slices")
FAR = ".mulebox/far"
_LOOK = ('f="$HOME/.config/mulebox/node.toml"; if [ ! -e "$f" ]; then echo new; '
         'elif grep -Eq "^relay *= *true" "$f"; then echo far; else echo home; fi; '
         f'{setup_worker.NAME_SCRIPT}; tr -d "\\n" 2>/dev/null < "$HOME/{FAR}/pairing.json" || true')
_KEY = (f'umask 077; mkdir -p "$HOME/{FAR}" && cd "$HOME/{FAR}" && rm -f device.key.new && '
        '"$HOME/.mulebox/bin/mulebox-link" key --out device.key.new')
_NO_KEY = f'rm -f "$HOME/{FAR}/device.key.new"'
# The date and fingerprint last: until they are in place, a second run pairs again.
_KEEP = (f'set -e; umask 077; cd "$HOME/{FAR}"; mkdir -p new; tar xf - -C new; '
         'mv -f device.key.new device.key; '
         'for f in device.crt root.crt relay.json pairing.json; do mv -f "new/$f" "$f"; done; '
         'rmdir new')
Pick = Callable[[list[dict[str, Any]]], list[str]]


@dataclass(frozen=True)
class Look:
    state: str  # new, far or home
    name: str
    fingerprint: str | None  # of the pairing kept there


def look(target: str) -> Look:
    lines = setup_worker.run_there(target, _LOOK).splitlines()
    if len(lines) < 2 or lines[0] not in ("new", "far", "home"):
        raise remote_pair.error(f"{target} did not say what it is: {lines[:2]}", "setup.failed")
    try:
        kept = json.loads(lines[2]) if len(lines) > 2 else {}
    except ValueError:
        kept = {}
    return Look(lines[0], lines[1].strip(), kept.get("fingerprint"))


def _checked_name(found: Look, target: str, wanted: str | None) -> str:
    if found.state == "home":
        raise remote_pair.error(
            f"{target} is a node already, and not one in another place: its "
            "~/.config/mulebox/node.toml has no `relay = true`. To make it one, its owner moves "
            "that file away first", "setup.failed")
    if found.state == "far" and wanted and wanted != found.name:
        raise remote_pair.error(f"{target} is called {found.name} in its node.toml; add it "
                                "without --name", "remote.device_invalid")
    name = wanted or (found.name if found.state == "far" else setup_worker.marker_name(found.name))
    if not NAME.fullmatch(name):
        raise remote_pair.error(f"bad node name {name!r}: letters, digits, dots, dashes and "
                                "underscores, at most 63 (`--name`)", "remote.device_invalid")
    return name


def _not_at_home(config: ClientConfig, name: str, nodes: list[dict[str, Any]]) -> None:
    """Refused before any code is spent: a name is a home node's or a far one's, never both."""
    if any(row["name"] == name for row in nodes):
        return
    reply = setup.remote_for(config.coordinator).call(request(MessageType.MACHINES))
    if any(row.get("worker") == name for row in reply.body.get("workers", [])):
        raise remote_pair.error(f"a node at home is called {name} already; give this one another "
                                "name with --name", "remote.node_name")


def tar_of(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name, text in files.items():
            info, data = tarfile.TarInfo(name), text.encode()
            info.size, info.mode = len(data), 0o600
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def pair(config: ClientConfig, target: str, name: str, projects: list[str], code: str | None,
         read_code: Callable[[], str] | None, say: Say) -> dict[str, Any]:
    """Pairs the node's new key and puts what it needs there; the gateway's last reply."""
    made = json.loads(setup_worker.run_there(target, _KEY))
    try:
        begun = remote_pair.ask(config, {
            "command": "pair_begin", "name": name, "role": "node", "projects": projects,
            "algorithm": made["algorithm"], "public_key": made["public_key"],
            "label": config.coordinator, "setup_ok": False})
        if begun.get("role") != "node":
            raise remote_pair.error(f"the gateway on {config.coordinator} knows no nodes in other "
                                    "places yet; nothing was paired", "node.too_old")
        if begun["fingerprint"] != made["fingerprint"]:
            raise remote_pair.error("the gateway received another key than the node made: "
                                    "something between them changed it; nothing was paired",
                                    "remote.device_invalid")
        say(f"the key {name} made:      {made['short']}")
        say(f"the gateway received:  {begun['short']}")
        say(f"projects it may run:   {', '.join(projects) or 'none yet'}")
        done = remote_pair.with_code(config, {"command": "pair_finish",
                                              "pairing": begun["pairing"]},
                                     f"adding {name}", code, read_code, say)
        if done.get("role") != "node" or not done.get("certificate_ends"):
            remote_pair.ask(config, {"command": "revoke", "name": name})
            raise remote_pair.error(f"the gateway on {config.coordinator} is too old to sign a "
                                    "node; what it signed was revoked", "node.too_old")
        setup_worker.run_there(target, _KEEP, tar_of({
            "device.crt": done["certificate"], "root.crt": done["root_certificate"],
            "relay.json": json.dumps({"url": done["relay"], "token": done["relay_token"]}) + "\n",
            "pairing.json": json.dumps({
                "node": name, "fingerprint": done["fingerprint"],
                "gateway_pin": done["gateway_pin"], "root": done["root"],
                "paired_at": done["paired_at"],
                "certificate_ends": done["certificate_ends"]}, indent=2) + "\n"}))
    finally:
        try:  # moved into place already when all went well
            setup_worker.run_there(target, _NO_KEY)
        except (MuleboxError, OSError, subprocess.SubprocessError):
            pass
    say(f"{name} has its certificate, which it renews by itself")
    return done


def add(config: ClientConfig, target: str, say: Say, *, projects: list[str] | None = None,
        name: str | None = None, code: str | None = None,
        read_code: Callable[[], str] | None = None, pick: Pick | None = None,
        dev: bool = False, now: bool = False) -> dict[str, Any]:
    try:
        return _add(config, target, say, projects, name, code, read_code, pick, dev, now)
    except (RemoteError, setup.SetupError):
        raise
    except (MuleboxError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        raise remote_pair.error(f"adding {target} stopped: {exc}. Fix that and run it again: it "
                                "goes on where it was", "setup.failed") from exc


def _add(config: ClientConfig, target: str, say: Say, projects: list[str] | None,
         name: str | None, code: str | None, read_code: Callable[[], str] | None,
         pick: Pick | None, dev: bool, now: bool) -> dict[str, Any]:
    say(f"checking the login to {target}")
    setup.check_login(target)
    found = look(target)
    name = _checked_name(found, target, name)
    listed = remote_pair.ask(config, {"command": "list"})
    if "nodes" not in listed:
        raise remote_pair.error(f"the gateway on {config.coordinator} knows no nodes in other "
                                "places yet", "node.too_old")
    if not listed.get("relay"):
        raise remote_pair.error("the gateway knows no relay yet, which a node in another place "
                                "comes through", "remote.no_relay")
    switch = remote_pair.ask(config, {"command": "nodes_status"})
    let_in = bool(switch.get("nodes"))
    row = next((r for r in listed["nodes"] if r["name"] == name and r["state"] == "trusted"
                and r["fingerprint"] == found.fingerprint), None)
    if found.state == "far" and row and not let_in:
        # its upgrade is on trial until its worker reached the coordinator (services/trial.py)
        raise remote_pair.error(f"{name} cannot be upgraded while nodes in other places are not "
                                "let in", "remote.nodes_off")
    if row is None and any(r["name"] == name and r["state"] == "trusted" for r in listed["nodes"]):
        # pairing would revoke that one: another machine, or this one with its pairing lost
        raise remote_pair.error(
            f"another node in another place is called {name}: give this one another name with "
            f"--name. If it is this machine, set up anew, `mulebox remote revoke {name}` first",
            "remote.node_name")
    _not_at_home(config, name, listed["nodes"])
    if not now and (jobs := setup_worker.worker_jobs(config.coordinator, name)):
        raise remote_pair.error(f"{len(jobs)} job(s) are running on {name}, and an upgrade would "
                                "stop them. Wait for them, or add --now", "setup.failed")
    say(f"putting mulebox's programs on {target}")
    if "mulebox-link" not in setup_rust.for_node(target, say, get_version(), PROGRAMS):
        raise remote_pair.error(f"{target} has no mulebox-link, which reaches the relay; the "
                                "lines above say why", "setup.failed")
    if row is None:
        if projects is None:
            projects = pick(switch.get("node_projects") or []) if pick else []
        projects = sorted(set(projects))
        pair(config, target, name, projects, code, read_code, say)
    else:
        say(f"{name} is paired already; no code is needed")
        far_relays.give(config, target, name, str(row["fingerprint"]), say)
        if projects is not None and sorted(set(projects)) != sorted(row["projects"]):
            say(f"its projects stay as they are: `mulebox remote projects --device {name} --set "
                f"{','.join(projects)}` changes them")
        projects = row["projects"]
    say(f"installing mulebox on {target}")
    setup.install(target, {"MULEBOX_RELAY": "1", "MULEBOX_NODE_NAME": name,
                           **({"MULEBOX_DEV": "1"} if dev else {})})
    setup.find_offers(target, say)
    online = _online(config, name, let_in, dev, say)
    if not projects:
        say(f"it runs no project yet: `mulebox remote projects --device {name}` picks them")
    return {"node": name, "projects": projects, "paired": row is None, "let_in": let_in,
            "online": online}


def _online(config: ClientConfig, name: str, let_in: bool, dev: bool, say: Say) -> bool:
    if not let_in:
        say(f"{name} is ready, but nodes in other places are not let in: `mulebox remote nodes "
            "on` lets them in, with a code")
        return False
    say(f"waiting for {config.coordinator} to see {name} through the relay")
    row = setup_worker.wait_online(config.coordinator, name)
    if row is None:
        raise remote_pair.error(f"{config.coordinator} does not see {name}. On {name}, `mulebox "
                                "service logs worker` says why", "setup.failed")
    if dev and not row.get("dev"):  # a node.toml kept from before
        setup_worker.ask_dev(config.coordinator, name)
    say(f"{name} is in the queue: {row.get('slots')} slot(s), offers "
        f"{', '.join(row.get('capabilities') or []) or 'plain jobs'}")
    if dev:
        say(f"{name} is in dev mode: it takes only jobs sent with `--on {name}`; `mulebox machine "
            f"config {name} --dev off` lets it take any job of its projects")
    return True
