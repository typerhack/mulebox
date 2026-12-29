"""The relay's own program run for its state folder, as the relay's user, so the files there stay
that user's; with the relay in Docker, the image on the homes' volume with no network
(docker.py). It works whether the relay is on or off."""

from __future__ import annotations

import re

from mulebox.relay import docker, inspect, paths
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System, require_root

CODE = re.compile(r"\[(relay\.[a-z_]+|usage\.invalid)\]\s*$")


def run(system: System, *args: str, stdin: str | None = None, changes: bool = True) -> str:
    """What the program printed; its refusal, with its code, as a RelayError."""
    require_root(system)
    record = inspect.installed(system) or {}
    if record.get("docker"):
        argv = docker.tool_argv(record.get("docker_path") or docker.DOCKERS[0], docker.LOCAL,
                                *args)
        done = system.run(argv, changes=changes, stdin=stdin)
    elif system.layout.at(paths.BINARY).exists():
        done = system.run([paths.BINARY, "--state", paths.STATE, *args], user=paths.USER,
                          changes=changes, stdin=stdin)
    else:
        raise RelayError("the relay is not installed here", error_code="relay.not_installed")
    if done.code != 0:
        said = done.err.strip().splitlines()[-1] if done.err.strip() else f"exit {done.code}"
        found = CODE.search(said)
        message = CODE.sub("", said).removeprefix("mulebox-relay: ").strip()
        raise RelayError(message, error_code=found.group(1) if found else "relay.failed")
    return done.out
