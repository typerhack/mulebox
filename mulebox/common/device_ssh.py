"""The ssh options for a dev machine's device key (design.md, A key of mulebox's own).

Two things of the user's ssh config would carry a device call over the user's own login, the
key with a shell, and so make the device key change nothing:

- `IdentityFile` in the config: ssh offers every key it names, the device key first, and when
  the node refuses the device key (its line was taken off) it logs in with the next one. A key
  given with `-i` cannot take the config's keys away. So device calls read no config file
  (`-F none`); what they need of it for the node (its address, port, user, proxy, known hosts)
  is read once with `ssh -G` (local, no network) and given on the command line.
- `ControlMaster`: a request would go down the user's open connection. Device calls share a
  connection of their own instead, at a socket in ~/.mulebox/keys/ (`ControlPath`), kept a
  minute after the last call; where no socket can be made there (a sandbox, or a path too long
  for a socket), each call makes its own connection (ssh_mux.OWN_CONNECTION). The dashboard's
  tunnel makes its own connection anyway (ssh.tunnel_argv), so it gets only `tunnel`.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from mulebox.common import ssh, ssh_mux

SOCKET_FOLDER = "~/.mulebox/keys"
PERSIST_S = 60
# ssh makes the socket as `<path>.<16 random characters>` first, and macOS takes 104 bytes at
# most for a socket's path: `cm-%C` is 43 characters once ssh puts the 40-character hash in.
SOCKET_MAX = 104 - 1 - 17
# What the user's config says about reaching the node, kept for a call that reads no config.
_KEPT = ("hostname", "port", "user", "proxycommand", "proxyjump", "hostkeyalias",
         "userknownhostsfile", "globalknownhostsfile", "addressfamily", "bindaddress")
_NOT_SET = {"", "none"}


def options(key: str | None, target: str) -> list[str]:
    """Options for every call to `target` but the tunnel; none without a key (the user's own
    login, as before)."""
    if key is None:
        return []
    return [*tunnel(key, target), *_sharing()]


def tunnel(key: str | None, target: str) -> list[str]:
    if key is None:
        return []
    return [*ssh.key_options(key), "-F", "none", *_reach(ssh.SSH_BINARY, target)]


@lru_cache(maxsize=8)
def _reach(ssh_binary: str, target: str) -> tuple[str, ...]:
    """The user's config for `target`, as `-o` options; empty if ssh cannot say."""
    found = ssh_mux.settings(ssh_binary, target)
    kept: list[str] = []
    for name in _KEPT:
        value = found.get(name, "")
        if value.lower() not in _NOT_SET:
            kept += ["-o", f"{name}={value}"]
    return tuple(kept)


@lru_cache(maxsize=1)
def _sharing() -> tuple[str, ...]:
    folder = Path(os.path.expanduser(SOCKET_FOLDER))
    path = folder / "cm-%C"
    if len(str(folder)) + 1 + len("cm-") + 40 > SOCKET_MAX:  # a long home folder
        return ssh_mux.OWN_CONNECTION
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        return ssh_mux.OWN_CONNECTION
    if ssh_mux.socket_refused(str(path)):
        return ssh_mux.OWN_CONNECTION
    return ("-o", "ControlMaster=auto", "-o", f"ControlPath={path}",
            "-o", f"ControlPersist={PERSIST_S}")
