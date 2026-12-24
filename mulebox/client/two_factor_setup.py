"""`mulebox 2fa setup` (M35.3; design.md, 2FA without a relay): the owner's two-factor codes turned
on from the dev machine, with no relay, service or remote entry.

It looks at the node, stages one checked script (remote_setup_script.py, the first half of
`mulebox remote setup`'s) and runs its sudo line over the owner's own ssh, at their terminal: the
script ends with the QR code and a first code, or with `--on-page` with a one-time key for the
dashboard's Settings. With no person at a terminal (an agent) nothing is run: the line comes back
for the owner. A relay set up later finds the same secret and keeps it.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import remote_pair, remote_setup, remote_setup_script, setup_rust
from mulebox.client.remote_pair import RemoteError
from mulebox.client.remote_setup import Report, Say, Step
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.common.rust_release import NoRelease

NAME = "two-factor-setup.sh"
AGAIN = "`mulebox 2fa setup`"


def listing(config: ClientConfig) -> dict[str, Any] | None:
    """What the node's gateway says; None where it does not answer (nothing set up yet)."""
    try:
        return remote_pair.listing(config)
    except RemoteError:
        return None


def step_of(said: dict[str, Any] | None) -> Step:
    said = said or {}
    if said.get("two_factor") == "set" and said.get("protected"):
        since = said.get("two_factor_since")
        day = time.strftime(", since %Y-%m-%d", time.localtime(since)) if since else ""
        return Step("two_factor", True, f"2FA is on{day}")
    if said.get("two_factor_key_until"):
        return Step("two_factor", False, "2FA waits for its one-time key",
                    "the owner types the key on the dashboard, in Settings, 2FA", "owner",
                    "remote.two_factor_owner_step")
    return Step("two_factor", False, "2FA is off", f"{AGAIN} turns it on", "owner",
                "remote.two_factor_owner_step")


def programs_step(target: str, state: dict[str, str], version: str) -> Step:
    """The node's gateway of this version, its own user's copy and the installed one."""
    want = f"mulebox-gateway {version}"
    built = setup_rust.node_target(target) or ""
    if "linux" not in built:
        return Step("programs", False, f"{target} is not a Linux node",
                    "2FA needs the queue's node to run Linux", "owner",
                    "remote.two_factor_unsupported")
    installed = state.get("running") if state.get("gateway_installed") == "yes" else want
    have = [state.get("gateway") or "none", installed or "an unknown version"]
    if have == [want, want]:
        return Step("programs", True, f"{target}'s {want}")
    return Step("programs", False, f"{target}'s gateway: {', '.join(dict.fromkeys(have))}",
                f"`mulebox setup {target}` puts version {version} in place", "agent",
                "remote.setup_programs")


def at_terminal(target: str, line: str) -> int:
    """The owner's line, run over ssh with their terminal: sudo's password and the code go there."""
    return subprocess.call(ssh.ssh_command(target, ["sh", "-c", line], setup_rust.CONNECT_S,
                                           options=["-tt"]))


def run(config: ClientConfig, say: Say, *, version: str, link: Path, on_page: bool = False,
        person: bool = False, terminal: Callable[[str, str], int] = at_terminal,
        get: Any = None, **ways: Any) -> Report:
    target = config.coordinator
    state = remote_setup.node_state(target)
    said = listing(config) if state.get("rule") == "yes" else None
    if (on := step_of(said)).done:
        return Report([on])
    programs = programs_step(target, state, version)
    if not programs.done:
        return Report([programs])
    try:
        line = remote_setup.stage_script(
            target, state, version, link, NAME,
            lambda *given: remote_setup_script.two_factor_script(*given, on_page), get, **ways)
    except NoRelease:
        return Report([programs, Step(
            "release", False, f"mulebox {version} has no signed release",
            f"run {AGAIN} from a released mulebox", "agent", "remote.setup_unsigned")])
    if not person:
        return Report([programs, on], line)
    say(f"one step on {target} as root; sudo there may ask your password for {target}")
    code = terminal(target, line)
    now = step_of(listing(config))
    if code != 0 and not now.done:
        now = Step("two_factor", False, "2FA is off", f"the step on {target} did not finish; "
                   f"{AGAIN} runs it again", "owner", "remote.two_factor_owner_step")
    return Report([programs, now])
