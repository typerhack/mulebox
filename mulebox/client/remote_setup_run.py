"""`mulebox remote setup`'s steps in their order (remote_setup.py has each one): the node's
programs, the relay, the owner's root steps (one sudo line), the coordinator's remote entry, and
this dev machine's pairing. It stops at the first step that waits for someone else, and says who.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import remote_pair
from mulebox.client.remote_pair import RemoteError
from mulebox.client.remote_setup import (Report, Say, Step, known_relay, node_state,
                                         owner_steps, paired_here, relay_step,
                                         restart_coordinator, stage)
from mulebox.common.config import ClientConfig
from mulebox.common.rust_release import NoRelease

OWNER_LEFT = "the owner's one sudo line at the node's terminal (printed below)"


def run(config: ClientConfig, say: Say, *, version: str, link: Path, relay: str | None = None,
        code: str | None = None, name: str | None = None,
        ask_relay: Callable[[], str | None] | None = None,
        read_code: Callable[[], str] | None = None, probe: Any = None,
        get: Any = None, **ways: Any) -> Report:
    target = config.coordinator
    state = node_state(target)
    found = state.get("gateway") or "none"
    programs = Step("programs", found == f"mulebox-gateway {version}",
                    f"{target}'s mulebox-gateway: {found}", "", "agent")
    if not programs.done:
        programs.left = f"`mulebox setup {target}` puts version {version} in place"
        programs.code = "remote.setup_programs"
        return Report([programs])
    steps = [programs]
    listing = _listing(config) if state.get("rule") == "yes" else None
    relay = relay or known_relay(listing) or (ask_relay() if ask_relay else None)
    if not relay:
        steps.append(Step("relay", False, "no relay named",
                          "if a relay is set up on the VPS, `--relay <its name>`; if not, "
                          "`mulebox relay plan` starts one (docs/relay.md)", "owner",
                          "remote.no_relay"))
        return Report(steps)
    steps.append(relay_step(relay, probe))
    owners = owner_steps(state, listing)
    steps += owners
    if not all(s.done for s in owners):
        try:
            line = stage(target, state, version, link, relay, get=get, **ways)
        except NoRelease:
            steps.append(Step("release", False, f"mulebox {version} has no signed release",
                              "run it from a released mulebox (docs/releasing.md)", "agent",
                              "remote.setup_unsigned"))
            return Report(steps)
        for step in owners:
            if not step.done:
                step.left, step.who, step.code = OWNER_LEFT, "owner", "remote.setup_owner_step"
        return Report(steps, line)
    if state.get("entry") != "yes":
        say("restarting the coordinator's service, so it opens its remote entry")
        restart_coordinator(target)
        state = node_state(target)
    steps.append(Step("entry", state.get("entry") == "yes", "the coordinator's remote entry",
                      "" if state.get("entry") == "yes" else
                      "`mulebox service logs coordinator` on the node says why it did not open",
                      "agent", "" if state.get("entry") == "yes" else "remote.entry_down"))
    steps.append(_paired(config, say, name, code, read_code))
    return Report(steps)


def _listing(config: ClientConfig) -> dict[str, Any] | None:
    try:
        return remote_pair.listing(config)
    except RemoteError:
        return None


def _paired(config: ClientConfig, say: Say, name: str | None, code: str | None,
            read_code: Callable[[], str] | None) -> Step:
    target = config.coordinator
    if paired_here(target):
        return Step("paired", True, f"this dev machine is paired with {target}")
    if not (code or read_code):
        return Step("paired", False, "this dev machine is not paired",
                    "one code from the user's authenticator app: `mulebox remote setup --code "
                    "<code>` pairs it", "owner", "remote.code_needed")
    kept = remote_pair.pair(config, say, name, code, read_code)
    return Step("paired", True, f"paired as {kept['device']}; projects from away: "
                                f"{', '.join(kept['projects']) or 'none yet'} (`mulebox remote "
                                "projects` picks them)")
