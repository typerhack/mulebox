"""The homes the relay admits, one per coordinator: `mulebox relay home add|list|remove`, run
by root, which runs the relay's own program as the relay's user, so the homes file stays that
user's (crates/mulebox-relay, homes.rs); with the relay in Docker, the image on the homes' volume
with no network (docker.py), whether the relay is on or off. A home's token is printed once and
kept nowhere but its hash."""

from __future__ import annotations

import json
import re

from mulebox.relay import docker, inspect, paths
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System, require_root

CODE = re.compile(r"\[(relay\.[a-z_]+|usage\.invalid)\]\s*$")


def _run(system: System, *args: str) -> str:
    require_root(system)
    record = inspect.installed(system) or {}
    if record.get("docker"):
        argv = docker.tool_argv(record.get("docker_path") or docker.DOCKERS[0], docker.LOCAL,
                                "home", *args)
        done = system.run(argv, changes=args[0] != "list")
    elif system.layout.at(paths.BINARY).exists():
        done = system.run([paths.BINARY, "--state", paths.STATE, "home", *args],
                          user=paths.USER, changes=args[0] != "list")
    else:
        raise RelayError("the relay is not installed here", error_code="relay.not_installed")
    if done.code != 0:
        said = done.err.strip().splitlines()[-1] if done.err.strip() else f"exit {done.code}"
        found = CODE.search(said)
        message = CODE.sub("", said).removeprefix("mulebox-relay: ").strip()
        raise RelayError(message, error_code=found.group(1) if found else "relay.failed")
    return done.out


def add(system: System, name: str, replace: bool = False) -> str:
    """The new home's token, shown once."""
    out = _run(system, "add", name, *(["--replace"] if replace else []))
    return out.strip()


def remove(system: System, name: str) -> None:
    _run(system, "remove", name)


def listing(system: System) -> list[dict]:
    out = _run(system, "list", "--json")
    try:
        return json.loads(out)["homes"] if out.strip() else []
    except (ValueError, KeyError, TypeError):
        raise RelayError(f"the relay's home list could not be read: {out[:200]!r}") from None
