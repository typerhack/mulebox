"""The homes the relay admits, one per coordinator: `mulebox relay home add|list|remove`, run
by root, which runs the relay's own program as the relay's user, so the homes file stays that
user's (crates/mulebox-relay, homes.rs; program.py). A home's token is printed once and
kept nowhere but its hash. The hash of the decoy beside the state (decoy.py) comes in one line with
it, after another `_`, so its gateway knows both."""

from __future__ import annotations

import json

from mulebox.relay import decoy, program
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System


def add(system: System, name: str, replace: bool = False) -> str:
    """The line for the home's gateway, shown once: its token, and the decoy's hash if there is one."""
    made = program.run(system, "home", "add", name, *(["--replace"] if replace else [])).strip()
    try:
        found = decoy.hashes(system, [name]).get(name)
    except OSError:  # the home is there and its token shown only now: never lost for this
        found = None
    return f"{made}_{found}" if found else made


def remove(system: System, name: str) -> None:
    program.run(system, "home", "remove", name)
    decoy.forget(system, name)


def listing(system: System) -> list[dict]:
    out = program.run(system, "home", "list", "--json", changes=False)
    try:
        return json.loads(out)["homes"] if out.strip() else []
    except (ValueError, KeyError, TypeError):
        raise RelayError(f"the relay's home list could not be read: {out[:200]!r}") from None
