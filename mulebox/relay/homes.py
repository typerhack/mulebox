"""The homes the relay admits, one per coordinator: `mulebox relay home add|list|remove`, run
by root, which runs the relay's own program as the relay's user, so the homes file stays that
user's (crates/mulebox-relay, homes.rs; program.py). A home's token is printed once and
kept nowhere but its hash."""

from __future__ import annotations

import json

from mulebox.relay import program
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System


def add(system: System, name: str, replace: bool = False) -> str:
    """The new home's token, shown once."""
    out = program.run(system, "home", "add", name, *(["--replace"] if replace else []))
    return out.strip()


def remove(system: System, name: str) -> None:
    program.run(system, "home", "remove", name)


def listing(system: System) -> list[dict]:
    out = program.run(system, "home", "list", "--json", changes=False)
    try:
        return json.loads(out)["homes"] if out.strip() else []
    except (ValueError, KeyError, TypeError):
        raise RelayError(f"the relay's home list could not be read: {out[:200]!r}") from None
