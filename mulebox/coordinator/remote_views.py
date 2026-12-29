"""What a device from away reads: replies filtered to its projects (design.md, What a device may
do; principal.py, `device`).

Every list in a reply loses the entries of other projects (an object with a `project` field not
among the device's), wherever it is: the queue, the history, the projects, a machine's jobs, a
group's shards, the asks. Fields that name every project or dev machine at once (the history's
filter `choices`) and the dashboard's LAN address, both at the top of a reply, are left out; a
waiting job's `estimate.choices` stays, as it names only nodes and what a boost would give. Reads whose replies count by
project in other shapes (`stats`, `usage`, `storage`) are not open from away until they have a
filter of their own.

Why a job waits is said in words made for the owner (`waiting_for`): a paused node's with who paused it and
why, a held one's with who holds it. A device reads that the node is paused or held, and no more. So it is
with `mulebox off` (off.py), in every reply, refusals too: that mulebox is off and since when, never by whom
or why. A paused machine's note (`drain_note`) says the same, so it stays at home.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator.principal import DEVICE_ROLE, Principal

_HELD = re.compile(r" by .*?(?= until \d\d:\d\d at most )", re.S)
_OFF = re.compile(r"(mulebox is [a-z ]+ since [^,]*), by .*", re.S)  # off_mark.describe, and what follows it
_OFF_SAID = ("state", "since", "node")  # of `off` in a reply (off.field)
_LEFT_OUT = frozenset({"choices", "dashboard"})


def scrub(projects: frozenset[str], value: Any, top: bool = True) -> Any:
    """`value` with what belongs to other projects taken out."""
    if isinstance(value, dict):
        return {key: _field(projects, key, item) for key, item in value.items()
                if key != "drain_note" and not (top and key in _LEFT_OUT)}
    if isinstance(value, list):
        return [scrub(projects, item, False) for item in value if not _other(projects, item)]
    return value


def _field(projects: frozenset[str], key: str, item: Any) -> Any:
    if key == "waiting_for" and isinstance(item, str):
        return _reason(item)
    if key == "off" and isinstance(item, dict):
        return {name: item.get(name) for name in _OFF_SAID}
    return scrub(projects, item, False)


def _reason(text: str) -> str:
    if text.startswith("every node for this job is draining ("):
        return "every node for this job is paused by the owner"
    return _HELD.sub("", _OFF.sub(r"\1; it starts once the owner turns mulebox on again", text), count=1)


def _other(projects: frozenset[str], item: Any) -> bool:
    return (isinstance(item, dict) and isinstance(item.get("project"), str)
            and item["project"] not in projects)


def shape(caller: Principal, reply: Message) -> Message:
    """The reply as `caller` may read it: as it is, except for a device from away."""
    if caller.role != DEVICE_ROLE:
        return reply
    if reply.type is MessageType.ERROR:
        said = _OFF.sub(r"\1; nothing was put in line", str(reply.body.get("message", "")))
        return replace(reply, body={**reply.body, "message": said})
    return replace(reply, body=scrub(caller.projects or frozenset(), reply.body))
