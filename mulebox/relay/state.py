"""Whether the relay is installed, on, and who is connected: `mulebox relay status`, readable
without root from installed.json, systemd and the relay's status file. And `on` and `off`,
which start and stop its service. It starts at boot only while the owner lets in nodes in other
places (`mulebox remote nodes on`); else it stays off after a restart of the VPS until switched on
again. `off` here is off for all: it ends that too."""

from __future__ import annotations

import json
import time
from pathlib import Path

from mulebox.relay import command_link, docker, inspect, paths, program
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System, require_root


def status(system: System) -> dict:
    here = system.layout.at(paths.INSTALLED)
    try:
        record = json.loads(here.read_text())
    except FileNotFoundError:
        return {"installed": False, "on": False}
    except (OSError, ValueError) as exc:
        raise RelayError(f"{paths.INSTALLED} could not be read: {exc}") from None
    active = system.run(["systemctl", "is-active", paths.SERVICE], changes=False)
    found = {"installed": True, "complete": record.get("complete", True),
             "name": record.get("name"), "cdn": record.get("cdn"), "port": record.get("port"),
             "version": record.get("version"), "docker": bool(record.get("docker")),
             "on": active.out.strip() == "active",
             "service": active.out.strip() or "unknown",
             "at_boot": system.run(["systemctl", "is-enabled", paths.SERVICE],
                                   changes=False).out.strip() == "enabled"}
    if found["on"]:
        try:
            now = json.loads(system.layout.at(paths.STATUS).read_text())
            found.update(homes_online=[h.get("name") for h in now.get("homes_online", [])],
                         connections=now.get("connections"), refused=now.get("refused"),
                         relay_version=now.get("relay"), until=now.get("until"))
        except (OSError, ValueError):
            pass  # just started: no status file yet
    return found


def switch(system: System, on: bool, seconds: int | None = None) -> int | None:
    """On (for `seconds`, else until switched off) or off; when it stops by itself, if it does."""
    require_root(system)
    if not system.layout.at(paths.INSTALLED).exists():
        raise RelayError("the relay is not installed here", error_code="relay.not_installed")
    until = None
    if on and seconds is not None:  # the end first: refused, it leaves the relay as it was
        nodes = _state_file(system, paths.NODES_FILE)
        if nodes is not None and nodes.exists():
            raise RelayError("nodes in other places keep the relay on, so no end time stops it",
                             error_code="relay.conflict",
                             fix="`mulebox relay on` with no `--for`; or first `mulebox remote nodes "
                             "off` on your dev machine, which cuts those nodes off")
        until = int(time.time()) + seconds
        program.run(system, "until", stdin=f"{until}\n")
    elif on:  # by hand: on until switched off, whatever end an earlier one left
        _forget(system, paths.UNTIL_FILE, "no end")
    else:  # off stays off: no node in another place brings it back, now or at boot
        _forget(system, paths.NODES_FILE, "nodes off")
        system.run(["systemctl", "disable", paths.SERVICE])
    done = system.run(["systemctl", "start" if on else "stop", paths.SERVICE])
    if done.code != 0:
        raise RelayError(f"the relay did not {'start' if on else 'stop'}: {done.err.strip()}",
                         fix="`journalctl -u mulebox-relay` shows why")
    return until


def _forget(system: System, name: str, word: str) -> None:
    """By the relay's own command, one step among those of other machines (until.rs). Where that cannot be done (an
    older relay does not know the word, Docker does not answer) the file is taken away here: `off` must always work."""
    try:
        program.run(system, "until", stdin=f"{word}\n")
    except RelayError:
        here = _state_file(system, name)
        if here is not None:  # else no volume yet: no end either
            here.unlink(missing_ok=True)


def _state_file(system: System, name: str) -> Path | None:
    record = inspect.installed(system) or {}
    folder = paths.STATE
    if record.get("docker"):  # in the homes' volume, which root reads where Docker keeps it
        folder = docker.volume_folder(system, record.get("docker_path") or docker.DOCKERS[0])
        if folder is None:
            return None
    return system.layout.at(f"{folder}/{name}")


def after_install(system: System, homes_found: list[str] | None) -> list[str]:
    """What install says last, for the relay as it is now: a relay that kept its homes is never
    told to add one, as a new token for a home cuts its coordinator off (M27.19)."""
    on = status(system).get("on")
    said = [f"the relay is installed and {'on' if on else 'off'}"
            + ("" if on else ": everything there answers 404")]
    sudo = command_link.sudo(system.layout)
    if homes_found:
        said.append(f"it kept its homes ({', '.join(homes_found)}), whose tokens work as before; "
                    "`relay home add` is for a new coordinator only (with `--replace` it gives "
                    "an existing one a new token and cuts it off until set there)")
    else:
        said.append(f"next: `{sudo} relay home add <home>` gives your coordinator's token, once")
    if not on:
        said.append("on and off: `mulebox away on|off` from the dev machine (no password), or "
                    f"`{sudo} relay on [--for 3h]` and `relay off` here")
    said.append("`mulebox relay check --here` checks it")
    return said


def about_decoys(watched: dict[str, str]) -> list[str]:
    """What install says of the decoy (decoy.py) to a relay that has homes: their gateways may have been
    set up before it was made. A hash is no secret."""
    if not watched:
        return []
    return ["this VPS has a decoy token: used by anyone, your dashboard says so. A home added before "
            "it was made is told its hash once: Remote access, the relay's three dots, Watch for a "
            "break-in (docs/relay.md, A decoy)",
            *(f"  the hash for {home}: {found}" for home, found in watched.items())]
