"""Which projects a paired device may use from away, picked by the owner at home (M27.14;
design.md, Decided, 3). The node's projects come newest first, with when each last ran and from
where; the owner ticks them at a terminal, or an agent proposes a list (`--json`, then `--set`)
for the owner to confirm with one 2FA code. Adding any project needs that code; taking projects
off needs none. Away from home, a project not on the list is added with one code
(`mulebox check --code`), once.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mulebox.client import remote_pair, remote_state
from mulebox.client.remote_pair import RemoteError, Say
from mulebox.common.config import ClientConfig


def this_device() -> str:
    """The name this dev machine was paired under."""
    mine = remote_state.read()
    if not mine or not mine.get("device"):
        raise RemoteError("this dev machine is not paired: name the device (`--device`), or "
                          "`mulebox remote pair` at home", error_code="remote.not_paired")
    return str(mine["device"])


def show(config: ClientConfig, device: str) -> dict[str, Any]:
    """The device's list, and every project of the node with whether it is on it."""
    reply = remote_pair.ask(config, {"command": "projects", "name": device})
    allowed, compose = set(reply.get("projects") or []), set(reply.get("compose") or [])
    rows = [{**row, "allowed": row["project"] in allowed, "compose": row["project"] in compose}
            for row in reply.get("node_projects") or []]
    known = {row["project"] for row in rows}
    rows += [{"project": p, "last_ran": None, "from": None, "allowed": True,
              "compose": p in compose}
             for p in sorted(allowed - known)]  # on the list, never run here (yet)
    return {"device": device, "projects": sorted(allowed), "compose": sorted(compose),
            "node_projects": rows}


def changed(now: list[str], add: list[str], remove: list[str],
            wanted: list[str] | None) -> list[str]:
    """The list after `--set`, or `--add` and `--remove` on the list as it is."""
    base = list(wanted) if wanted is not None else [p for p in now if p not in remove]
    return sorted(set(base) | set(add))


def set_list(config: ClientConfig, device: str, wanted: list[str], code: str | None,
             read_code: Callable[[], str] | None, say: Say, key: str = "set") -> dict[str, Any]:
    """Sets the list (`key` "compose": the compose projects, M27.8); asks the code only when
    it adds a project."""
    request = {"command": "projects", "name": device, key: wanted}
    if code:
        return remote_pair.ask(config, {**request, "code": code.strip()})
    try:
        return remote_pair.ask(config, request)
    except RemoteError as exc:
        if exc.error_code != "remote.code_needed":
            raise
    return remote_pair.with_code(config, request, "letting a device use more projects", None,
                                 read_code, say)


def picked(rows: list[dict[str, Any]], answer: str) -> list[str] | None:
    """The projects the numbers in `answer` name (`1,3 4`), None for an empty answer (keep the
    list); ValueError for a number not shown."""
    words = answer.replace(",", " ").split()
    if not words:
        return None
    chosen = []
    for word in words:
        if not word.isdigit() or not 1 <= int(word) <= len(rows):
            raise ValueError(f"{word!r} is not one of the numbers shown")
        chosen.append(rows[int(word) - 1]["project"])
    return chosen
