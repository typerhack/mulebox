"""The relays of the node, as this dev machine names and switches them (design.md, Several relays):

- `rows`: what the gateway says of each. One that knows a single relay is read as having one, so whoever
  uses this asks nothing about versions.
- Which VPS each runs on: `~/.mulebox/remote/away.json`, written from a terminal alone. `vps` is the
  first relay's, as before there were several; `relays` has the others', and the names last heard, for when
  the node does not answer.
- `mine`: the relay `mulebox away on` means without a name: this machine's own.

An id goes to the gateway only when it is known, so one from before several relays is asked as always.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from mulebox.client import remote_state
from mulebox.client.remote_pair import RemoteUsage, error
from mulebox.common import relay_files, ssh

FILE = "away.json"
FIRST = "first"
_HOST = re.compile(r"^[a-z]+://|[/:].*$", re.IGNORECASE)


def _folder() -> Path:
    return Path(os.path.expanduser(remote_state.DIR))


def _read() -> dict[str, Any]:
    try:
        found = json.loads((_folder() / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _others(kept: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = kept.get("relays")
    return {i: r for i, r in rows.items() if isinstance(r, dict)} if isinstance(rows, dict) else {}


def _write(first: str | None, others: dict[str, dict[str, Any]]) -> None:
    said = {**({"vps": first} if first else {}), **({"relays": others} if others else {})}
    remote_state.write(remote_state.folder() / FILE, json.dumps(said) + "\n")


def _name(found: Any) -> str | None:
    return found if isinstance(found, str) and found else None


def vps(given: str | None = None, relay: str | None = None) -> str | None:
    """The ssh name of the VPS of `relay` (the first when None): `given`, kept for next time, else the one
    kept."""
    kept, relay = _read(), relay or FIRST
    first, others = _name(kept.get("vps")), _others(kept)
    if not given:
        return first if relay == FIRST else _name(others.get(relay, {}).get("vps"))
    try:
        ssh.check_target(given)
    except ssh.SSHError as exc:
        raise error(str(exc), "usage.invalid") from None
    if relay == FIRST:
        first = given
    else:
        others[relay] = {**others.get(relay, {}), "vps": given}
    _write(first, others)
    return given


def known() -> dict[str, str]:
    """Every relay whose VPS was named here: its id and that VPS."""
    kept = _read()
    found = {FIRST: _name(kept.get("vps")), **{i: _name(r.get("vps")) for i, r in _others(kept).items() if i != FIRST}}
    return {i: name for i, name in found.items() if name}


def every() -> list[str]:
    """The ids of all relays this machine knows of, the first first, those whose VPS nobody named here too: what
    `mulebox away off` must find shut when the node does not answer."""
    held = [str(r.get("id") or FIRST) for r in relay_files.held(_folder())]
    return sorted(dict.fromkeys([*known(), *names(), *held]), key=lambda i: i != FIRST) or [FIRST]


def names() -> dict[str, str]:
    """The name of each relay as last heard: for a node that does not answer now."""
    kept = {i: str(r["name"]) for i, r in _others(_read()).items() if _name(r.get("name"))}
    held = {str(r.get("id")): str(r["name"]) for r in relay_files.held(_folder()) if _name(r.get("name"))}
    return {**kept, **held}


def host(url: Any) -> str:
    return _HOST.sub("", _HOST.sub("", str(url or ""), count=1))


def called(row: dict[str, Any]) -> str:
    """Its name, and its address where that is another: whoever gives a code for it reads both."""
    name, there = str(row.get("name") or row.get("id")), str(row.get("host") or "")
    return f"{name}, at {there}" if there and there != name else name


def rows(away: dict[str, Any]) -> list[dict[str, Any]]:
    """The relays of an `away_status`, the first first; `id` is None from a gateway that knows one alone."""
    listed = away.get("relays")
    if isinstance(listed, list):
        return [r for r in listed if isinstance(r, dict) and r.get("id")]
    relay = away.get("relay")
    url = relay.get("url") if isinstance(relay, dict) else None
    return [{"id": None, "name": host(url), "host": host(url), "url": url, "users": [],
             **{key: away.get(key) for key in ("away", "always", "since", "until", "set_by", "service")}}]


def heard(found: list[dict[str, Any]]) -> None:
    """Keeps the names, and forgets the VPS of a relay that is gone. Nothing is written with one relay that is
    the first: away.json stays as an older mulebox wrote it."""
    if not found or found[0]["id"] is None:
        return
    kept = _read()
    others, there = _others(kept), {str(r["id"]): str(r.get("name") or "") for r in found}
    new = ({i: {**others.get(i, {}), "name": name} for i, name in there.items()}
           if set(there) != {FIRST} else {})
    first = _name(kept.get("vps")) if FIRST in there else None
    if (new, first) != (others, _name(kept.get("vps"))) and (new or first or kept):
        _write(first, new)


def named(found: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """The relay called `name`, by its name, address or id."""
    said = name.strip().lower()
    for key in ("name", "host", "id"):
        fits = [r for r in found if str(r.get(key) or "").lower() == said]
        if len(fits) == 1:
            return fits[0]
    there = ", ".join(str(r.get("name")) for r in found) or "none"
    raise RemoteUsage(f"no relay is called {name!r}; there are: {there}", error_code="usage.invalid")


def mine() -> str | None:
    """The id of this machine's own relay, where it is another than the first."""
    held, there = relay_files.held(_folder()), known()
    found = str(held[0].get("id") or FIRST) if held else FIRST
    if not held and len(there) == 1:  # not paired, and the first relay is gone: the one switched before
        found = next(iter(there))
    return None if found == FIRST else found


def here() -> list[str]:
    """The ids of the relays this machine can show or switch without asking the node: those it uses, its own first,
    then the others whose VPS it knows."""
    found = [*used_here(), *known(), *names()]
    return list(dict.fromkeys(found))


def used_here() -> list[str]:
    """The ids of the relays this machine uses, its own first."""
    return [str(r.get("id") or FIRST) for r in relay_files.held(_folder())] or [mine() or FIRST]


def using(found: list[dict[str, Any]], role: str) -> list[dict[str, Any]]:
    """The relays that machines of `role` use; the first there is while none is paired."""
    of_role = [r for r in found if any(u.get("role") == role for u in r.get("users") or [])]
    return of_role or found[:1]
