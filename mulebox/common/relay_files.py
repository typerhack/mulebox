"""The relays a paired machine uses, as it keeps them (design.md, Several relays): a dev machine in
`~/.mulebox/remote/`, a node in another place in `~/.mulebox/far/`. The gateway says which ones, in their order,
and hands over a token where this machine holds none (relay_uses.rs); `mulebox-link` reads what is
written here (crates/mulebox-link/src/roads.rs).

- `relay.json`: this machine's own relay, alone what an older mulebox-link knows.
- `relays.json`: its own and its backup; there only with two.
- `relay-used.json`: which one is in use, written by mulebox-link; there only with two.
- `relays-asked.json`: when to ask again. Once a day; within the hour when the backup took over; at the
  next chance when a relay refused this machine or did not answer (`doubt`).

With one relay nothing but `relay.json` and the last of these is written.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from typing import Any

from mulebox.common import private_file

RELAY, RELAYS, USED, ASKED = "relay.json", "relays.json", "relay-used.json", "relays-asked.json"
FILES = (RELAYS, USED, RELAY, ASKED)  # in the order they are removed
EVERY_S, RETRY_S = 86_400, 3_600
FEATURE = "relays-v1"  # what a gateway that knows several relays names (relay_uses.rs)
MOST = 2
ID = re.compile(r"first|[0-9a-f]{16}")
# What the link says when a relay let this machine in no further: perhaps it uses another one now.
DOUBTS = frozenset({"relay.refused", "relay.unreachable", "remote.away_off", "remote.relay_not_given"})


def _read(path: Path) -> dict[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def held(folder: Path) -> list[dict[str, Any]]:
    """The relays kept here, this machine's own first, as mulebox-link reads them."""
    own = _read(folder / RELAY)
    if not own.get("token"):
        return []
    rows = _read(folder / RELAYS).get("relays")
    if isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows) and (
            rows[0].get("token") == own["token"]):
        return rows
    return [{"id": "first", **own}]


def hashes(folder: Path) -> list[str]:
    """Of every token kept here, a file left half-way included."""
    rows = [_read(folder / RELAY), *held(folder)]
    more = _read(folder / RELAYS).get("relays")
    rows += [r for r in more if isinstance(r, dict)] if isinstance(more, list) else []
    return sorted({_hash(r["token"]) for r in rows if isinstance(r.get("token"), str)})


def _hash(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def used(folder: Path) -> dict[str, Any] | None:
    """The relay in use, with `backup` when it is not this machine's own; None with one relay."""
    rows, said = held(folder), _read(folder / USED)
    if len(rows) < 2:
        return None
    row = next((r for r in rows if r.get("id") == said.get("id")), None)
    return {"id": row["id"], "name": row.get("name"), "backup": bool(said.get("backup")),
            "at": said.get("at")} if row else None


@contextlib.contextmanager
def alone(folder: Path) -> Iterator[None]:
    """Two commands that ask at once would each be given a token, and only the later one is good."""
    with open(os.open(folder / ".relays.lock", os.O_RDWR | os.O_CREAT, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def keep(folder: Path, told: Any) -> bool:
    """Takes in what the gateway said, its `relays`; whether this machine uses others now. ValueError for an answer that
    cannot be one, or that names a token this machine does not hold: nothing is changed then. `relays.json`
    goes first: until `relay.json` agrees with it, mulebox-link goes on with the relay it had."""
    if not isinstance(told, list) or len(told) > MOST:
        raise ValueError("the gateway's list of relays is not one")
    had = held(folder)
    tokens = {_hash(r["token"]): r["token"] for r in [_read(folder / RELAY), *had] if r.get("token")}
    rows = []
    for row in told:
        if not isinstance(row, dict) or not isinstance(row.get("url"), str) or not ID.fullmatch(str(row.get("id"))):
            raise ValueError("the gateway named a relay without its id or address")
        token = row.get("token") or tokens.get(str(row.get("hash")))
        if not isinstance(token, str):
            raise ValueError("the gateway named a token this machine does not hold")
        rows.append({"id": row["id"], "name": str(row.get("name") or ""), "url": row["url"], "token": token})
    if [_same(r) for r in rows] == [_same(r) for r in had]:
        return False
    if len(rows) > 1:
        private_file.write(folder / RELAYS, json.dumps({"relays": rows}, indent=2) + "\n")
    if rows:
        private_file.write(folder / RELAY, json.dumps(rows[0]) + "\n")
    else:
        (folder / RELAY).unlink(missing_ok=True)
    if len(rows) < 2:
        for name in (RELAYS, USED):
            (folder / name).unlink(missing_ok=True)
    private_file.sync_folder(folder)
    return [r["url"] for r in rows] != [r.get("url") for r in had]


def _same(row: dict[str, Any]) -> tuple[Any, ...]:
    return (row.get("id"), row.get("name"), row.get("url"), row.get("token"))


def forget(folder: Path) -> None:
    for name in FILES:
        (folder / name).unlink(missing_ok=True)


def due(folder: Path, now: float) -> bool:
    """Whether to ask the gateway which relays this machine uses."""
    said = _read(folder / ASKED)
    asked, wait = said.get("at"), said.get("wait")
    if not isinstance(asked, (int, float)) or not isinstance(wait, (int, float)) or asked > now:
        return True
    if now - asked >= wait:
        return True
    using = used(folder)
    taken = using.get("at") if using and using["backup"] else None
    return isinstance(taken, (int, float)) and taken > asked and now - asked >= RETRY_S


def asked(folder: Path, now: float, wait_s: float = EVERY_S) -> None:
    with contextlib.suppress(OSError):
        private_file.write(folder / ASKED, json.dumps({"at": int(now), "wait": int(wait_s)}) + "\n")


def doubt(folder: Path, error_code: str | None) -> None:
    """A relay let this machine in no further: asked again as soon as the gateway is reached."""
    if error_code in DOUBTS and (folder / RELAY).exists():
        (folder / ASKED).unlink(missing_ok=True)
