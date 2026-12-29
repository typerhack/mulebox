"""Which way a request reaches the coordinator (design.md, Remote access through a relay, Speed):
ssh when the node answers at home, else the relay, through `mulebox-link call`.

The link takes the place of the ssh command: `mulebox-link call <stream> <word>...` gives the node's
stdout, stderr and exit code back as ssh would, so every request (`rpc`, the uploads, `rpc-download-
files`) goes either way unchanged. Only those streams are open from away (the gateway's allow.rs
and the coordinator's principal.py); anything else, the owner's commands included, is said to be
for home before anything is sent.

The choice, per process, in well under a second:
- `MULEBOX_ROUTE=ssh` or `relay` forces one; `auto` (the default) chooses.
- Not paired with this coordinator through a relay (`~/.mulebox/remote/`): ssh, as before.
- The node's ssh port answers within PROBE_S: ssh. A config that reaches it through a jump host or
  a proxy command is left to ssh too, as its address says nothing about where the node is.
  PROBE_S is over a second, as a lost connection packet is sent again after one.
- Else the relay. When it was chosen this way and fails before anything reached the node (away
  mode off, the relay out of reach), the node is tried at home once more, for RETRY_S, and the
  request goes over ssh if it answers (`retry_at_home`): a slow first answer at home must not
  leave a command at a relay that is off. Nothing else falls back.
"""

from __future__ import annotations

import json
import os
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from mulebox.client import trust_note
from mulebox.common import off_mark, rust_bins, ssh, ssh_mux
from mulebox.common.errors import MuleboxError
from mulebox.common.relay_call import RelayRefused

ENV = "MULEBOX_ROUTE"
PROBE_S = 2.0
RETRY_S = 3.0
NOTHING_SENT = frozenset({"remote.away_off", "relay.unreachable", "relay.refused"})
OPEN_FROM_AWAY = frozenset({"rpc", "rpc-upload", "rpc-upload-plan", "rpc-upload-delta",
                            "rpc-upload-resume", "rpc-upload-delta-resume",
                            "rpc-download-files", "rpc-download-resume"})
HOME_FIX = ("this command works only at home. Away, tell your user what it was for: they run it when "
            "they are back; sending and following jobs works from here (`mulebox guide away`). At "
            "home, `mulebox doctor`, and ask them to check that the node is on")
_VIA = ("proxyjump", "proxycommand")
_NOT_SET = {"", "none"}


@dataclass(frozen=True)
class Route:
    """`link` is the mulebox-link program when requests go through the relay; None for ssh."""

    link: str | None = None
    auto: bool = False  # chosen because the node did not answer at home
    here: bool = False  # this machine is the coordinator's (node_here.py): no ssh at all

    @property
    def relay(self) -> bool:
        return self.link is not None

    def command(self, argv: Sequence[str]) -> list[str] | None:
        """The command that runs `argv` (the node's program, then its words) through the relay,
        or None for ssh, where the caller builds the ssh command as always."""
        if self.here:
            return [str(Path.home() / argv[0]), *argv[1:]]  # where ssh would start it
        if self.link is None:
            return None
        op, words = (argv[1], list(argv[2:])) if len(argv) > 1 else ("", [])
        if op not in OPEN_FROM_AWAY:
            raise RelayRefused(
                f"`mulebox {op}` reaches the node only at home: it is not open from away",
                error_code="remote.not_allowed")
        return [self.link, "call", op, *words]


SSH, HERE = Route(), Route(here=True)


def remote_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".mulebox" / "remote"


def paired_node(home: Path | None = None) -> str | None:
    """The coordinator this dev machine is paired with, a relay to reach it by or not."""
    try:
        pairing = json.loads((remote_dir(home) / "pairing.json").read_text())
    except (OSError, ValueError):
        return None
    return pairing.get("node") if isinstance(pairing, dict) else None


def paired_with(target: str, home: Path | None = None) -> bool:
    """Whether this dev machine is paired with `target`'s gateway, with a relay to reach it by."""
    return paired_node(home) == target and (remote_dir(home) / "relay.json").is_file()


def choose(target: str, env: Mapping[str, str] | None = None, home: Path | None = None) -> Route:
    env = os.environ if env is None else env
    wanted = (env.get(ENV) or "auto").strip().lower()
    if wanted not in ("auto", "ssh", "relay"):
        raise RelayRefused(f"{ENV} is ssh, relay or auto, not {wanted!r}",
                           error_code="usage.invalid")
    if wanted == "ssh":
        return SSH
    paired = paired_with(target, home)
    if wanted == "relay" and not paired:
        raise RelayRefused(f"{ENV}=relay, but this dev machine is not paired with {target} "
                           "through a relay", error_code="remote.not_paired")
    if wanted == "auto" and (not paired or answers_at_home(target)):
        return SSH
    route = Route(rust_bins.find("mulebox-link", env, home), auto=wanted == "auto")
    if off_mark.read(home) is not None:
        os.environ["MULEBOX_LINK_HOLD"] = "0"  # `mulebox off` here: a read leaves no session running
    if wanted == "auto":
        _say_once(target)
    return route


@lru_cache(maxsize=8)
def _say_once(target: str) -> None:
    print(f"mulebox: {target} does not answer at home; going through the relay", file=sys.stderr)
    trust_note.say(target)


def retry_at_home(chosen: Route, target: str, error_code: str | None) -> bool:
    """Whether a request the relay failed should go over ssh after all: the relay was chosen
    by itself, it failed before anything was sent, and the node now answers at home."""
    return chosen.auto and error_code in NOTHING_SENT and at_home_after_all(target)


def home_only(exc: ssh.SSHUnavailable, target: str) -> ssh.SSHUnavailable:
    """The error of an owner's command, which goes over ssh alone, when ssh did not reach the node:
    on a paired dev machine most likely as it is away, which the fix then says."""
    if not paired_with(target):
        return exc
    return ssh.SSHUnavailable(f"{exc}; this command goes over ssh, never through the relay",
                              error_code=exc.error_code, fix=HOME_FIX)


def again(chosen: Route, target: str) -> Route:
    """The way to go on after a connection dropped: the network may have changed under a command
    that runs for long, so home is asked anew. `chosen` where the way is not auto's to choose."""
    if chosen.here or not paired_with(target) or (os.environ.get(ENV) or "auto") != "auto":
        return chosen
    answers_at_home.cache_clear()
    _say_once.cache_clear()
    try:
        return choose(target)
    except MuleboxError:
        return chosen


def at_home_after_all(target: str) -> bool:
    if not _probe(target, RETRY_S):
        return False
    print(f"mulebox: {target} answers at home after all; going over ssh", file=sys.stderr)
    return True


@lru_cache(maxsize=8)
def answers_at_home(target: str) -> bool:
    """Whether the node's ssh port takes a connection within PROBE_S (no ssh login is made)."""
    return _probe(target, PROBE_S)


def _probe(target: str, timeout_s: float) -> bool:
    found = ssh_mux.settings(ssh.SSH_BINARY, target)
    if any(found.get(name, "").lower() not in _NOT_SET for name in _VIA):
        return True
    host, port = found.get("hostname") or target, found.get("port") or "22"
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_s):
            return True
    except (OSError, ValueError):
        return False
