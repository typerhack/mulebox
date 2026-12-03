"""Whether mulebox's ssh may share the user's connection, or needs one of its own.

A user's ssh config often shares one connection per host (`ControlMaster auto` with a
`ControlPath`, such as `~/.ssh/cm-%r@%h:%p`). ssh then makes a socket at that path, and where it
cannot, as in an agent's sandbox that keeps `~/.ssh` read-only (seen with Codex, 2026-12-01), it
exits 255 after it connected, so every mulebox command failed as if the node were out of reach.

So once per target and process, mulebox asks `ssh -G` (local, no network) where the socket
would go, and makes a throwaway socket in that folder. If that is refused, its ssh calls get
`ControlMaster=no` and `ControlPath=none`: a connection of their own, a fraction of a second
slower each, and nothing of the user's config changes. Where it works, the user's sharing stays.
"""

from __future__ import annotations

import os
import socket
import subprocess
from functools import lru_cache
from pathlib import Path

from mulebox.common.log import get_logger

LOG = get_logger("ssh")
OWN_CONNECTION = ("-o", "ControlMaster=no", "-o", "ControlPath=none")
_NOT_SHARING = {"no", "false"}
CONFIG_TIMEOUT_S = 5


def _settings(ssh_binary: str, target: str) -> dict[str, str]:
    """`ssh -G target`: the options ssh would use, lowercase names; empty if it cannot say."""
    try:
        done = subprocess.run([ssh_binary, "-G", target], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=CONFIG_TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError):
        return {}
    settings: dict[str, str] = {}
    for line in done.stdout.splitlines():
        name, _, value = line.partition(" ")
        settings.setdefault(name.lower(), value.strip())
    return settings


def socket_refused(path: str) -> bool:
    """Whether a socket cannot be made in the folder of `path`, as ssh would make it."""
    folder = Path(os.path.expanduser(path)).parent
    probe = folder / f".mulebox-probe-{os.getpid()}-{os.urandom(4).hex()}"
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(str(probe))
    except OSError as exc:
        LOG.info("cannot make ssh's control socket in %s (%s): using an own connection",
                 folder, exc.strerror or exc)
        return True
    finally:
        sock.close()
    try:
        probe.unlink()
    except OSError:
        pass
    return False


@lru_cache(maxsize=32)
def needs_own_connection(ssh_binary: str, target: str) -> bool:
    settings = _settings(ssh_binary, target)
    path = settings.get("controlpath", "none")
    if settings.get("controlmaster", "no") in _NOT_SHARING or path in ("", "none"):
        return False
    return socket_refused(path)


def options(ssh_binary: str, target: str) -> tuple[str, ...]:
    """The ssh options mulebox adds for `target`: an own connection where sharing would fail."""
    return OWN_CONNECTION if needs_own_connection(ssh_binary, target) else ()
